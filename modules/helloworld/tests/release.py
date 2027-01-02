#!/usr/bin/env python3
"""Tests for helloworld nightly store releases (lib/store_release.py + bin/helloworld nightly).

Stubs both `gh` and the public store HTTP APIs (Marketplace gallery extensionquery, Open VSX
/api/<ns>/<name>) over byte streams — no network, no loopback sockets, nothing outside a scratch dir.
"""
import contextlib
import http.client
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import urllib.error

MOD = Path(__file__).resolve().parents[1]
BIN = MOD / "bin" / "helloworld"
LIB = MOD / "lib" / "store_release.py"
TEST_EMAIL = "maker" + "@" + "example.org"


class HttpStream:
    """Socket stand-in backed by bytes so http.client.HTTPResponse parses raw HTTP without sockets."""

    def __init__(self, raw):
        self.buf = io.BytesIO(raw)

    def makefile(self, *args):
        return self.buf


def make_http_response(status, reason, body_bytes, content_type="application/json"):
    head = (
        f"HTTP/1.1 {status} {reason}\r\n"
        f"Content-Type: {content_type}\r\n"
        f"Content-Length: {len(body_bytes)}\r\n\r\n"
    ).encode("ascii")
    resp = http.client.HTTPResponse(HttpStream(head + body_bytes))
    resp.begin()
    return resp


def load_module(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class StoreStub:
    """In-memory stand-in for VS Code Marketplace extensionquery and Open VSX /api/<ns>/<name>."""

    def __init__(self):
        self.mp_queue = []
        self.ovsx_queue = []
        self.mp_default = ("ok", "0.11.2")
        self.ovsx_default = ("ok", "0.11.2")
        self.calls = []
        self.events = None

    def _next(self, queue, default):
        return queue.pop(0) if queue else default

    def _emit_mp(self, ext_id, spec):
        kind = spec[0]
        if kind == "error":
            raise urllib.error.URLError(spec[1])
        if kind == "http":
            code = spec[1]
            body = spec[2] if len(spec) > 2 else b""
            raise urllib.error.HTTPError("https://marketplace.visualstudio.com/", code, "err", {}, io.BytesIO(body))
        if kind == "raw":
            return make_http_response(200, "OK", spec[1])
        if kind == "absent":
            payload = {"results": [{"extensions": []}]}
            return make_http_response(200, "OK", json.dumps(payload).encode("utf-8"))
        pub, _, name = ext_id.partition(".")
        versions = [{"version": v} if isinstance(v, str) else v for v in (spec[1] if isinstance(spec[1], list) else [spec[1]])]
        payload = {"results": [{"extensions": [{"publisher": {"publisherName": pub}, "extensionName": name, "versions": versions}]}]}
        return make_http_response(200, "OK", json.dumps(payload).encode("utf-8"))

    def _emit_ovsx(self, ns, name, spec):
        kind = spec[0]
        if kind == "error":
            raise urllib.error.URLError(spec[1])
        if kind == "http":
            code = spec[1]
            body = spec[2] if len(spec) > 2 else b""
            raise urllib.error.HTTPError("https://open-vsx.org/", code, "err", {}, io.BytesIO(body))
        if kind == "raw":
            return make_http_response(200, "OK", spec[1])
        if kind == "absent":
            body = json.dumps({"error": f"Extension not found: {ns}.{name}"}).encode("utf-8")
            raise urllib.error.HTTPError("https://open-vsx.org/", 404, "Not Found", {}, io.BytesIO(body))
        payload = {"namespace": ns, "name": name, "version": spec[1]}
        return make_http_response(200, "OK", json.dumps(payload).encode("utf-8"))

    def urlopen(self, request, timeout=None):
        url = request.full_url
        method = request.get_method()
        headers = {k.lower(): v for k, v in request.header_items()}
        body = request.data
        self.calls.append((method, url, headers, body))
        if "extensionquery" in url:
            assert method == "POST", f"expected POST for marketplace, got {method}"
            q = json.loads(body.decode("utf-8"))
            ext_id = q["filters"][0]["criteria"][0]["value"]
            spec = self._next(self.mp_queue, self.mp_default)
            if self.events is not None:
                self.events.append(f"store:mp:{spec[0]}:{spec[1] if len(spec) > 1 else ''}")
            return self._emit_mp(ext_id, spec)
        if "/api/" in url:
            assert method == "GET", f"expected GET for open-vsx, got {method}"
            tail = url.split("/api/", 1)[1].strip("/")
            ns, _, name = tail.partition("/")
            spec = self._next(self.ovsx_queue, self.ovsx_default)
            if self.events is not None:
                self.events.append(f"store:ovsx:{spec[0]}:{spec[1] if len(spec) > 1 else ''}")
            return self._emit_ovsx(ns, name, spec)
        raise AssertionError(f"unexpected URL {url}")


class GhStub:
    """In-process stand-in for `gh` covering PR, logbook and workflow release commands."""

    def __init__(self, pub_repo, store_stub):
        self.pub_repo = pub_repo
        self.store = store_stub
        self.calls = []
        self.events = []
        self.store.events = self.events
        self.merged = False
        self.pr_conclusion = "SUCCESS"
        self.pr_branch = None
        self.pr_url = "https://github.com/acme/ext/pull/4"
        self.open_issues = []
        self.created_issues = []
        self.commented_issues = []
        self.closed_issues = []
        self.runs = {}            # wf -> list[dict]
        self.run_views = {}       # run_id -> list[dict] (popped per view)
        self.run_actions = {}     # wf -> callable(main_sha) -> dict or int (rc)
        self.next_id = 500
        self.wf_run_fail = {}     # wf -> stderr text

    def _git(self, *args):
        return subprocess.run(
            ["git", "-C", str(self.pub_repo), *args],
            capture_output=True, text=True, check=False, timeout=30,
        ).stdout.strip()

    def _tip(self):
        out = self._git("for-each-ref", "--format=%(objectname)", "refs/heads/claude/publish")
        return (out.splitlines() or [""])[-1]

    def _main_sha(self):
        return self._git("rev-parse", "refs/heads/main")

    def _ok(self, out=""):
        return subprocess.CompletedProcess(["gh"], 0, out, "")

    def _fail(self, err, rc=1):
        return subprocess.CompletedProcess(["gh"], rc, "", err)

    def __call__(self, *args, cwd=None):
        self.calls.append(args)
        if args[:2] == ("api", "user"):
            return self._ok("acme-bot\tAcme Bot\n" if "@tsv" in args else "acme-bot\n")
        if args[:2] == ("api", "repos/acme/ext"):
            return self._ok("admin,push\n" if any("permissions" in a for a in args) else "false false\n")
        if args[:2] == ("api", "-X"):
            return self._ok("")
        if args[:2] == ("pr", "list"):
            return self._ok("")
        if args[:2] == ("pr", "create"):
            if "--head" in args:
                self.pr_branch = args[args.index("--head") + 1]
            self.events.append("gh:pr:create")
            return self._ok(self.pr_url + "\n")
        if args[:2] == ("pr", "view"):
            st = "MERGED" if self.merged else "OPEN"
            payload = {
                "state": st,
                "headRefOid": self._tip(),
                "statusCheckRollup": [{"__typename": "CheckRun", "name": "check", "status": "COMPLETED", "conclusion": self.pr_conclusion}],
            }
            return self._ok(json.dumps(payload))
        if args[:2] == ("pr", "merge"):
            tip = self._tip()
            subprocess.run(["git", "-C", str(self.pub_repo), "update-ref", "refs/heads/main", tip], check=True, timeout=30)
            self.merged = True
            self.events.append("gh:pr:merge")
            return self._ok("")
        if args[:2] == ("workflow", "run"):
            wf = args[2]
            self.events.append(f"gh:workflow:run:{wf}")
            if wf in self.wf_run_fail:
                return self._fail(self.wf_run_fail[wf])
            action = self.run_actions.get(wf)
            if action:
                action(self._main_sha())
            return self._ok("")
        if args[:2] == ("run", "list"):
            wf = args[args.index("--workflow") + 1]
            return self._ok(json.dumps(self.runs.get(wf, [])))
        if args[:2] == ("run", "view"):
            rid = int(args[2])
            q = self.run_views.get(rid)
            if q:
                item = q.pop(0) if len(q) > 1 else q[0]
                if item == "err":
                    return self._fail("gh: HTTP 502")
                if callable(item):
                    item = item()
                return self._ok(json.dumps(item))
            for items in self.runs.values():
                for it in items:
                    if it.get("databaseId") == rid:
                        return self._ok(json.dumps(it))
            return self._fail("run not found")
        if args[:2] == ("issue", "list"):
            return self._ok(json.dumps(self.open_issues))
        if args[:2] == ("issue", "create"):
            title = args[args.index("--title") + 1]
            body = Path(args[args.index("--body-file") + 1]).read_text()
            self.created_issues.append((title, body))
            url = f"https://github.com/acme/logbook/issues/{len(self.created_issues) + 10}"
            self.open_issues.append({"number": len(self.created_issues) + 10, "title": title, "url": url})
            self.events.append("gh:issue:create")
            return self._ok(url + "\n")
        if args[:2] == ("issue", "comment"):
            num = int(args[2])
            body = Path(args[args.index("--body-file") + 1]).read_text()
            self.commented_issues.append((num, body))
            self.events.append(f"gh:issue:comment:{num}")
            return self._ok("")
        if args[:2] == ("issue", "close"):
            num = int(args[2])
            comment = args[args.index("--comment") + 1]
            self.closed_issues.append((num, comment))
            self.open_issues = [i for i in self.open_issues if i.get("number") != num]
            self.events.append(f"gh:issue:close:{num}")
            return self._ok("")
        return self._fail(f"stub gh: unexpected {args}")


class ReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._td = tempfile.TemporaryDirectory()
        cls.root = Path(cls._td.name).resolve()
        cls.cfg = cls.root / "cfg"
        cls.cfg.mkdir()
        (cls.cfg / "helm").mkdir()
        (cls.cfg / "helm" / "logbook-repo").write_text("acme/logbook\n")
        cls.wl = cls.root / "words.txt"
        cls.wl.write_text("Harbourview\nzq-machine\n")
        cls.gitconfig = cls.root / "gitconfig"
        cls.gitconfig.write_text(
            f"[user]\n\tname = Film Maker\n\temail = {TEST_EMAIL}\n"
            "[init]\n\tdefaultBranch = main\n[commit]\n\tgpgsign = false\n"
        )
        cls._saved_env = dict(os.environ)
        for k in list(os.environ):
            if k.startswith(("REGATTA", "HELLOWORLD", "OPENSOURCE", "CLAUDE", "DISPATCH_")):
                os.environ.pop(k, None)
        for k in ("CI", "GITHUB_ACTIONS", "CIRCLECI", "CLAUDECODE", "CLAUDE_UNATTENDED",
                  "REGATTA_UNATTENDED", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"):
            os.environ.pop(k, None)
        os.environ["HOME"] = str(cls.root / "u")
        (cls.root / "u").mkdir()
        os.environ["REGATTA_CONFIG"] = str(cls.cfg)
        os.environ["HELLOWORLD_WORDLIST"] = str(cls.wl)
        os.environ["HELLOWORLD_NIGHTLY_POLL"] = "0"
        os.environ["GIT_CONFIG_GLOBAL"] = str(cls.gitconfig)
        os.environ["GIT_CONFIG_NOSYSTEM"] = "1"
        cls.hw = load_module("helloworld_test", BIN)
        cls.sr = cls.hw.store_release

    @classmethod
    def tearDownClass(cls):
        os.environ.clear()
        os.environ.update(cls._saved_env)
        cls._td.cleanup()

    def _make_pair(self, name, pkg_ver="0.11.2", nightly_lines=None):
        base = self.root / name
        base.mkdir()
        orig = base / "origin.git"
        pub = base / "public.git"
        repo = base / "priv"
        for bare in (orig, pub):
            subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True, timeout=30)
        subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True, timeout=30)
        subprocess.run(["git", "-C", str(repo), "remote", "add", "origin", "https://github.com/acme/ext-private.git"], check=True, timeout=30)
        self.gitconfig.write_text(
            self.gitconfig.read_text().split("# pair-rewrite")[0]
            + f"# pair-rewrite\n[url \"{pub}\"]\n\tinsteadOf = https://github.com/acme/ext.git\n"
            + f"[url \"{orig}\"]\n\tinsteadOf = https://github.com/acme/ext-private.git\n"
        )
        (repo / ".helloworld").mkdir()
        (repo / "package.json").write_text(json.dumps({"name": "ext", "publisher": "acme", "version": pkg_ver}) + "\n")
        (repo / "README.md").write_text("# Ext\n")
        (repo / ".helloworld" / "allowlist.txt").write_text("README.md\npackage.json\n")
        (repo / ".helloworld" / "remote").write_text("https://github.com/acme/ext.git\n")
        if nightly_lines is None:
            nightly_lines = [
                "mode: on-green",
                "twin-check: check",
                "release-version: package.json",
                "release: marketplace.yml vscode-marketplace:acme.ext",
                "release: openvsx.yml open-vsx:acme/ext",
            ]
        (repo / ".helloworld" / "nightly").write_text("\n".join(nightly_lines) + "\n")
        self._commit_push(repo, "Initial extension")
        # Seed public main with the initial allowlisted tree.
        seed = base / "seed"
        subprocess.run(["git", "clone", "-q", str(pub), str(seed)], check=True, timeout=30)
        (seed / "README.md").write_text("# Ext\n")
        (seed / "package.json").write_text(json.dumps({"name": "ext", "publisher": "acme", "version": pkg_ver}) + "\n")
        subprocess.run(["git", "-C", str(seed), "add", "-A"], check=True, timeout=30)
        subprocess.run(["git", "-C", str(seed), "commit", "-q", "-m", f"Initial extension\n\nSigned-off-by: Film Maker <{TEST_EMAIL}>"], check=True, timeout=30)
        subprocess.run(["git", "-C", str(seed), "push", "-q", "origin", "main"], check=True, timeout=30)
        return repo, pub

    def _commit_push(self, repo, msg):
        subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True, timeout=30)
        subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", msg], check=True, timeout=30)
        subprocess.run(["git", "-C", str(repo), "push", "-q", "origin", "main"], check=True, timeout=30)

    def _run_nightly(self, repo, gh_stub, store_stub, extra_args=()):
        buf = io.StringIO()
        with patch.object(self.hw, "gh", gh_stub), \
             patch.object(self.sr.urllib.request, "urlopen", store_stub.urlopen), \
             contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            rc = self.hw.main(["nightly", str(repo), *extra_args])
        return rc, buf.getvalue()

    def test_config_parsing(self):
        c = self.hw.nightly_conf(
            "mode: on-green\n"
            "twin-check: check\n"
            "release-version: modules/helm/vscode/package.json  # version file\n"
            "release: marketplace.yml vscode-marketplace:220labs.regatta\n"
            "release: openvsx.yml open-vsx:220labs/regatta  # second\n",
            "x",
        )
        self.assertEqual(c["release_version"], "modules/helm/vscode/package.json")
        self.assertEqual(c["releases"], [
            {"workflow": "marketplace.yml", "store": "vscode-marketplace", "id": "220labs.regatta"},
            {"workflow": "openvsx.yml", "store": "open-vsx", "id": "220labs/regatta"},
        ])
        # release-version alone is allowed (repo may omit Open VSX or all release lines temporarily)
        c2 = self.hw.nightly_conf("mode: on-green\nrelease-version: package.json\n", "x")
        self.assertEqual(c2["releases"], [])
        bad_cases = [
            "mode: on-green\nrelease: marketplace.yml vscode-marketplace:220labs.regatta\n",
            "mode: on-green\nrelease-version: a.json\nrelease-version: b.json\n",
            "mode: on-green\nrelease-version: /etc/passwd\n",
            "mode: on-green\nrelease-version: ../package.json\n",
            "mode: on-green\nrelease-version: .helloworld/remote\n",
            "mode: on-green\nrelease-version: p.json\nrelease: marketplace.yml\n",
            "mode: on-green\nrelease-version: p.json\nrelease: ../m.yml vscode-marketplace:a.b\n",
            "mode: on-green\nrelease-version: p.json\nrelease: m.sh vscode-marketplace:a.b\n",
            "mode: on-green\nrelease-version: p.json\nrelease: m.yml npm:foo\n",
            "mode: on-green\nrelease-version: p.json\nrelease: m.yml vscode-marketplace:nodot\n",
            "mode: on-green\nrelease-version: p.json\nrelease: o.yml open-vsx:noslash\n",
            "mode: on-green\nrelease-version: p.json\nrelease: m.yml vscode-marketplace:a.b\nrelease: n.yml vscode-marketplace:A.B\n",
            "mode: on-green\nrelease-version: p.json\nrelease: m.yml vscode-marketplace:a.b\nrelease: m.yml open-vsx:a/b\n",
        ]
        for text in bad_cases:
            with self.subTest(text=text):
                with self.assertRaises(self.hw.Refused):
                    self.hw.nightly_conf(text, "x")

    def test_semver_and_store_readers(self):
        cmp = self.sr.compare_versions
        self.assertEqual(cmp("0.9.0", "0.10.0"), -1)
        self.assertEqual(cmp("0.11.2", "0.13.0"), -1)
        self.assertEqual(cmp("0.13.0", "0.13.0"), 0)
        self.assertEqual(cmp("0.14.0", "0.13.0"), 1)
        self.assertEqual(cmp("1.0.0-alpha.1", "1.0.0-alpha.2"), -1)
        self.assertEqual(cmp("1.0.0-beta", "1.0.0"), -1)
        self.assertIsNone(cmp("01.0.0", "1.0.0"))
        self.assertIsNone(cmp("bad", "1.0.0"))

        stub = StoreStub()
        # Marketplace ignores prerelease entries and picks highest stable
        stub.mp_queue = [("ok", [
            {"version": "0.14.0", "properties": [{"key": "Microsoft.VisualStudio.Code.PreRelease", "value": "true"}]},
            {"version": "0.11.2"},
            {"version": "0.12.0"},
        ])]
        with patch.object(self.sr.urllib.request, "urlopen", stub.urlopen):
            self.assertEqual(self.sr.read_store("vscode-marketplace", "acme.ext"), ("ok", "0.12.0", None))
        # The live latest-only answer when the newest version is a pre-release: every entry (one per target
        # platform) is that pre-release, and a stable release may sit behind it, so it is unreadable, never absent
        pre = {"key": "Microsoft.VisualStudio.Code.PreRelease", "value": "true"}
        stub.mp_queue = [("ok", [{"version": "0.14.0", "properties": [pre]}, {"version": "0.14.0", "properties": [pre]}])]
        with patch.object(self.sr.urllib.request, "urlopen", stub.urlopen):
            st, ver, why = self.sr.read_store("vscode-marketplace", "acme.ext")
        self.assertEqual((st, ver), ("unreadable", None))
        self.assertIn("pre-release", why)
        # Verify Marketplace request headers and payload
        method, url, headers, body = stub.calls[-1]
        self.assertEqual(method, "POST")
        self.assertIn("extensionquery", url)
        self.assertEqual(headers.get("accept"), "application/json;api-version=3.0-preview.1")
        req_json = json.loads(body.decode("utf-8"))
        self.assertEqual(req_json["filters"][0]["criteria"][0], {"filterType": 7, "value": "acme.ext"})
        # Open VSX HTML 404 is unreadable, NOT absent; JSON 404 with "not found" IS absent; a pre-release latest is
        # unreadable (it hides any stable one), never absent
        stub.ovsx_queue = [
            ("http", 404, b"<html>Not Found</html>"),
            ("absent",),
            ("raw", json.dumps({"error": "Namespace broken"}).encode("utf-8")),
            ("raw", json.dumps({"namespace": "acme", "name": "ext", "version": "0.14.0", "preRelease": True}).encode("utf-8")),
        ]
        with patch.object(self.sr.urllib.request, "urlopen", stub.urlopen):
            self.assertEqual(self.sr.read_store("open-vsx", "acme/ext")[0], "unreadable")
            self.assertEqual(self.sr.read_store("open-vsx", "acme/ext"), ("absent", None, None))
            self.assertEqual(self.sr.read_store("open-vsx", "acme/ext")[0], "unreadable")
            st, ver, why = self.sr.read_store("open-vsx", "acme/ext")
            self.assertEqual((st, ver), ("unreadable", None))
            self.assertIn("pre-release", why)
        # read_version_json ignores unrelated keys (including preRelease) and returns a 2-tuple
        self.assertEqual(self.sr.read_version_json(b'{"version": "0.1.1", "preRelease": true}', "pkg"), ("0.1.1", None))

    def test_release_both_in_order_after_merge(self):
        repo, pub = self._make_pair("both", pkg_ver="0.11.2")
        (repo / "package.json").write_text(json.dumps({"name": "ext", "publisher": "acme", "version": "0.13.0"}) + "\n")
        self._commit_push(repo, "Bump version to 0.13.0")

        store = StoreStub()
        # Initial reads: 0.11.2; after marketplace workflow, lags 1 poll then reads back 0.13.0
        store.mp_queue = [("ok", "0.11.2")]
        store.ovsx_queue = [("ok", "0.11.2")]
        gh = GhStub(pub, store)
        gh.open_issues = [{"number": 3, "title": "helloworld nightly: acme/ext held", "url": "https://github.com/acme/logbook/issues/3"}]
        # Prior old failed run must be ignored
        gh.runs["marketplace.yml"] = [{"databaseId": 100, "headSha": "oldsha", "status": "completed", "conclusion": "failure", "url": "https://github.com/acme/ext/actions/runs/100"}]

        def on_mp(sha):
            rid = 501
            gh.runs["marketplace.yml"].insert(0, {"databaseId": rid, "headSha": sha, "status": "queued", "conclusion": None, "url": f"https://github.com/acme/ext/actions/runs/{rid}"})
            def finish():
                store.mp_queue = [("ok", "0.11.2"), ("ok", "0.13.0")]
                return {"status": "completed", "conclusion": "success", "url": f"https://github.com/acme/ext/actions/runs/{rid}"}
            gh.run_views[rid] = [{"status": "in_progress", "conclusion": None, "url": f"https://github.com/acme/ext/actions/runs/{rid}"}, finish]

        def on_ovsx(sha):
            rid = 502
            gh.runs["openvsx.yml"] = [{"databaseId": rid, "headSha": sha, "status": "completed", "conclusion": "success", "url": f"https://github.com/acme/ext/actions/runs/{rid}"}]
            store.ovsx_queue = [("ok", "0.13.0")]

        gh.run_actions["marketplace.yml"] = on_mp
        gh.run_actions["openvsx.yml"] = on_ovsx

        rc, out = self._run_nightly(repo, gh, store)
        self.assertEqual(rc, 0, out)
        self.assertIn("merged on green:", out)
        self.assertIn("released vscode-marketplace:acme.ext (marketplace.yml): 0.13.0", out)
        self.assertIn("released open-vsx:acme/ext (openvsx.yml): 0.13.0", out)
        self.assertEqual(len(gh.closed_issues), 1)
        # Verify strict ordering: merge -> mp workflow -> mp readback 0.13.0 -> ovsx workflow -> ovsx readback -> close issue
        ev = gh.events
        self.assertLess(ev.index("gh:pr:merge"), ev.index("gh:workflow:run:marketplace.yml"))
        self.assertLess(ev.index("gh:workflow:run:marketplace.yml"), ev.index("store:mp:ok:0.13.0"))
        self.assertLess(ev.index("store:mp:ok:0.13.0"), ev.index("gh:workflow:run:openvsx.yml"))
        self.assertLess(ev.index("gh:workflow:run:openvsx.yml"), ev.index("store:ovsx:ok:0.13.0"))
        self.assertLess(ev.index("store:ovsx:ok:0.13.0"), ev.index("gh:issue:close:3"))

    def test_first_release_from_absent_stores(self):
        repo, pub = self._make_pair("absent", pkg_ver="0.1.1")
        store = StoreStub()
        store.mp_queue = [("absent",)]
        store.ovsx_queue = [("absent",)]
        gh = GhStub(pub, store)

        def on_mp(sha):
            gh.runs["marketplace.yml"] = [{"databaseId": 601, "headSha": sha, "status": "completed", "conclusion": "success", "url": "https://github.com/acme/ext/actions/runs/601"}]
            store.mp_queue = [("ok", "0.1.1")]

        def on_ovsx(sha):
            gh.runs["openvsx.yml"] = [{"databaseId": 602, "headSha": sha, "status": "completed", "conclusion": "success", "url": "https://github.com/acme/ext/actions/runs/602"}]
            store.ovsx_queue = [("ok", "0.1.1")]

        gh.run_actions["marketplace.yml"] = on_mp
        gh.run_actions["openvsx.yml"] = on_ovsx

        rc, out = self._run_nightly(repo, gh, store)
        self.assertEqual(rc, 0, out)
        self.assertIn("not on store -> 0.1.1; starting marketplace.yml", out)
        self.assertIn("not on store -> 0.1.1; starting openvsx.yml", out)
        self.assertIn("released vscode-marketplace:acme.ext (marketplace.yml): 0.1.1", out)
        self.assertIn("released open-vsx:acme/ext (openvsx.yml): 0.1.1", out)

    def test_already_out(self):
        repo, pub = self._make_pair("already", pkg_ver="0.13.0")
        store = StoreStub()
        store.mp_default = ("ok", "0.13.0")
        store.ovsx_default = ("ok", "0.14.0")
        gh = GhStub(pub, store)

        rc, out = self._run_nightly(repo, gh, store)
        self.assertEqual(rc, 0, out)
        self.assertIn("already at 0.13.0", out)
        self.assertIn("store is ahead (0.14.0 > 0.13.0); skipped", out)
        self.assertFalse(any(c[:2] == ("workflow", "run") for c in gh.calls))

    def test_red_marketplace_stops_before_openvsx(self):
        repo, pub = self._make_pair("redmp", pkg_ver="0.11.2")
        (repo / "package.json").write_text(json.dumps({"name": "ext", "publisher": "acme", "version": "0.13.0"}) + "\n")
        self._commit_push(repo, "Bump version to 0.13.0")

        store = StoreStub()
        store.mp_default = ("ok", "0.11.2")
        store.ovsx_default = ("ok", "0.11.2")
        gh = GhStub(pub, store)

        def on_mp(sha):
            gh.runs["marketplace.yml"] = [{"databaseId": 701, "headSha": sha, "status": "completed", "conclusion": "failure", "url": "https://github.com/acme/ext/actions/runs/701"}]

        gh.run_actions["marketplace.yml"] = on_mp
        rc, out = self._run_nightly(repo, gh, store)
        self.assertEqual(rc, 1, out)
        self.assertIn("held: release vscode-marketplace:acme.ext (marketplace.yml): workflow failure", out)
        # Open VSX must NOT be queried or started
        self.assertFalse(any("/api/" in u for _, u, _, _ in store.calls))
        self.assertFalse(any(c[:3] == ("workflow", "run", "openvsx.yml") for c in gh.calls))
        # Logbook issue filed naming the release, without "Nothing was merged"
        self.assertEqual(len(gh.created_issues), 1)
        title, body = gh.created_issues[0]
        self.assertEqual(title, "helloworld nightly: acme/ext held")
        self.assertIn("vscode-marketplace:acme.ext (marketplace.yml)", body)
        self.assertIn("The twin's main is up to date", body)
        self.assertNotIn("Nothing was merged", body)

    def test_run_that_never_ends(self):
        repo, pub = self._make_pair("hang", pkg_ver="0.13.0")
        store = StoreStub()
        store.mp_default = ("ok", "0.11.2")
        gh = GhStub(pub, store)

        def on_mp(sha):
            gh.runs["marketplace.yml"] = [{"databaseId": 801, "headSha": sha, "status": "in_progress", "conclusion": None, "url": "https://github.com/acme/ext/actions/runs/801"}]

        gh.run_actions["marketplace.yml"] = on_mp
        # --wait 0 leaves no time to watch a run, so nothing is dispatched: give the run a 3 s window it outlasts
        with patch.dict(os.environ, {"HELLOWORLD_NIGHTLY_POLL": "0.2"}):
            rc, out = self._run_nightly(repo, gh, store, extra_args=("--wait", "0.05"))
        self.assertEqual(rc, 1, out)
        self.assertIn("did not finish within 0.05 min (status in_progress)", out)
        self.assertFalse(any(c[:3] == ("workflow", "run", "openvsx.yml") for c in gh.calls))
        self.assertEqual(len(gh.created_issues), 1)

    def test_unreadable_store_waited_never_older(self):
        repo, pub = self._make_pair("unreadable", pkg_ver="0.13.0")
        store = StoreStub()
        store.mp_default = ("http", 503, b"service unavailable")
        gh = GhStub(pub, store)

        rc, out = self._run_nightly(repo, gh, store, extra_args=("--wait", "0"))
        self.assertEqual(rc, 1, out)
        self.assertIn("store unreadable within 0 min (HTTP 503)", out)
        # Crucially: an unreadable store is NEVER read as older, so no workflow runs
        self.assertFalse(any(c[:2] == ("workflow", "run") for c in gh.calls))
        self.assertEqual(len(gh.created_issues), 1)

        # Transient unreadable recovers on second poll
        store.mp_queue = [("http", 503, b""), ("ok", "0.13.0")]
        store.mp_default = ("ok", "0.13.0")
        store.ovsx_default = ("ok", "0.13.0")
        gh2 = GhStub(pub, store)
        rc2, out2 = self._run_nightly(repo, gh2, store, extra_args=("--wait", "1"))
        self.assertEqual(rc2, 0, out2)
        self.assertIn("already at 0.13.0", out2)
        self.assertFalse(any(c[:2] == ("workflow", "run") for c in gh2.calls))

    def test_readback_timeout_holds_before_openvsx(self):
        repo, pub = self._make_pair("readback", pkg_ver="0.13.0")
        store = StoreStub()
        store.mp_default = ("ok", "0.11.2")
        gh = GhStub(pub, store)

        def on_mp(sha):
            gh.runs["marketplace.yml"] = [{"databaseId": 811, "headSha": sha, "status": "completed", "conclusion": "success", "url": "https://github.com/acme/ext/actions/runs/811"}]

        gh.run_actions["marketplace.yml"] = on_mp
        # --wait 0 leaves no time to watch a run, so nothing is dispatched: give the run a 3 s window it outlasts
        with patch.dict(os.environ, {"HELLOWORLD_NIGHTLY_POLL": "0.2"}):
            rc, out = self._run_nightly(repo, gh, store, extra_args=("--wait", "0.05"))
        self.assertEqual(rc, 1, out)
        self.assertIn("store still reads 0.11.2, not 0.13.0", out)
        self.assertFalse(any(c[:3] == ("workflow", "run", "openvsx.yml") for c in gh.calls))

    def test_dry_run_prints_planned_releases_starts_none(self):
        repo, pub = self._make_pair("dry", pkg_ver="0.11.2")
        (repo / "package.json").write_text(json.dumps({"name": "ext", "publisher": "acme", "version": "0.13.0"}) + "\n")
        self._commit_push(repo, "Bump version to 0.13.0")

        store = StoreStub()
        store.mp_default = ("ok", "0.11.2")
        store.ovsx_default = ("absent",)
        gh = GhStub(pub, store)

        rc, out = self._run_nightly(repo, gh, store, extra_args=("--dry-run",))
        self.assertEqual(rc, 0, out)
        self.assertIn("release target: 0.13.0 (from package.json; twin main at 0.11.2)", out)
        self.assertIn("would run marketplace.yml on acme/ext main (store 0.11.2 < 0.13.0)", out)
        self.assertIn("would run openvsx.yml on acme/ext main (not on store yet -> 0.13.0)", out)
        self.assertIn("dry run: nothing was pushed, merged, released or filed", out)
        self.assertFalse(any(c[:2] in (("workflow", "run"), ("pr", "create"), ("pr", "merge"), ("issue", "create")) for c in gh.calls))

        # Unlisted release-version fails dry-run
        (repo / ".helloworld" / "nightly").write_text(
            "mode: on-green\nrelease-version: unlisted.json\nrelease: marketplace.yml vscode-marketplace:acme.ext\n"
        )
        self._commit_push(repo, "Point release-version at unlisted file")
        rc2, out2 = self._run_nightly(repo, gh, store, extra_args=("--dry-run",))
        self.assertEqual(rc2, 1, out2)
        self.assertIn("unlisted.json is not in .helloworld/allowlist.txt", out2)

    def test_retry_night_nothing_to_merge_releases_lagging_store(self):
        repo, pub = self._make_pair("retry", pkg_ver="0.13.0")
        store = StoreStub()
        store.mp_default = ("ok", "0.13.0")
        store.ovsx_queue = [("ok", "0.11.2")]
        gh = GhStub(pub, store)
        gh.open_issues = [{"number": 9, "title": "helloworld nightly: acme/ext held", "url": "https://github.com/acme/logbook/issues/9"}]

        def on_ovsx(sha):
            gh.runs["openvsx.yml"] = [{"databaseId": 901, "headSha": sha, "status": "completed", "conclusion": "success", "url": "https://github.com/acme/ext/actions/runs/901"}]
            store.ovsx_queue = [("ok", "0.13.0")]

        gh.run_actions["openvsx.yml"] = on_ovsx

        rc, out = self._run_nightly(repo, gh, store)
        self.assertEqual(rc, 0, out)
        self.assertIn("nothing to publish: the twin's main has this tree", out)
        self.assertIn("release vscode-marketplace:acme.ext (marketplace.yml): already at 0.13.0", out)
        self.assertIn("released open-vsx:acme/ext (openvsx.yml): 0.13.0", out)
        self.assertFalse(any(c[:2] in (("pr", "create"), ("pr", "merge")) for c in gh.calls))
        self.assertFalse(any(c[:3] == ("workflow", "run", "marketplace.yml") for c in gh.calls))
        self.assertEqual(len(gh.closed_issues), 1)
        self.assertEqual(gh.closed_issues[0][0], 9)
        held = lambda: json.loads(self.hw.log_path(repo).with_name("nightly-state.json").read_text())["held"]
        self.assertEqual(held(), 0)

        # Retry night still failing keeps held issue open (comments, never closes)
        store.ovsx_queue = [("ok", "0.11.2")]
        gh2 = GhStub(pub, store)
        gh2.open_issues = [{"number": 9, "title": "helloworld nightly: acme/ext held", "url": "https://github.com/acme/logbook/issues/9"}]
        gh2.wf_run_fail["openvsx.yml"] = "HTTP 404: workflow openvsx.yml not found"
        rc2, out2 = self._run_nightly(repo, gh2, store)
        self.assertEqual(rc2, 1, out2)
        self.assertEqual(len(gh2.closed_issues), 0)
        self.assertEqual(len(gh2.commented_issues), 1)
        self.assertEqual(gh2.commented_issues[0][0], 9)
        self.assertEqual(held(), 1, "a current twin with a store behind is no recovery")

    def test_red_pr_check_and_pr_mode_never_release(self):
        repo, pub = self._make_pair("redpr", pkg_ver="0.11.2")
        (repo / "package.json").write_text(json.dumps({"name": "ext", "publisher": "acme", "version": "0.13.0"}) + "\n")
        self._commit_push(repo, "Bump version to 0.13.0")

        store = StoreStub()
        store.mp_default = ("ok", "0.11.2")
        gh = GhStub(pub, store)
        gh.pr_conclusion = "FAILURE"
        rc, out = self._run_nightly(repo, gh, store)
        self.assertEqual(rc, 1, out)
        self.assertIn("held: red: the twin PR's check", out)
        self.assertEqual(store.calls, [])
        self.assertFalse(any(c[:2] == ("workflow", "run") for c in gh.calls))

        # mode: pr never starts store releases even on a quiet night
        repo2, pub2 = self._make_pair("modepr", pkg_ver="0.13.0", nightly_lines=[
            "mode: pr",
            "release-version: package.json",
            "release: marketplace.yml vscode-marketplace:acme.ext",
        ])
        store2 = StoreStub()
        gh2 = GhStub(pub2, store2)
        rc2, out2 = self._run_nightly(repo2, gh2, store2)
        self.assertEqual(rc2, 0, out2)
        self.assertEqual(store2.calls, [])
        self.assertFalse(any(c[:2] == ("workflow", "run") for c in gh2.calls))
        rc3, out3 = self._run_nightly(repo2, gh2, store2, extra_args=("--dry-run",))
        self.assertEqual(rc3, 0, out3)
        self.assertIn("runs only under mode on-green", out3)

    def test_read_twin_main_tree_types_fetch_and_errors(self):
        repo, pub = self._make_pair("treetypes", pkg_ver="0.13.0")
        seed = self.root / "treetypes" / "seed"
        # Add a directory `pkg/child.json`, a tree symlink `sym.json` whose target is JSON,
        # a gitlink `submod` (160000), and a leading-colon file `:pkg.json`.
        (seed / "pkg").mkdir()
        (seed / "pkg" / "child.json").write_text('{"version": "0.13.0"}\n')
        (seed / ":pkg.json").write_text('{"version": "0.13.1"}\n')
        subprocess.run(["git", "-C", str(seed), "add", "-A"], check=True, timeout=30)
        sym_blob = subprocess.run(
            ["git", "-C", str(seed), "hash-object", "-w", "--stdin"],
            input='{"version": "9.9.9"}', capture_output=True, text=True, check=True, timeout=30,
        ).stdout.strip()
        sub_sha = subprocess.run(
            ["git", "-C", str(seed), "rev-parse", "HEAD"],
            capture_output=True, text=True, check=True, timeout=30,
        ).stdout.strip()
        subprocess.run(
            ["git", "-C", str(seed), "update-index", "--add", "--cacheinfo", f"120000,{sym_blob},sym.json"],
            check=True, timeout=30,
        )
        subprocess.run(
            ["git", "-C", str(seed), "update-index", "--add", "--cacheinfo", f"160000,{sub_sha},submod"],
            check=True, timeout=30,
        )
        tree_sha = subprocess.run(
            ["git", "-C", str(seed), "write-tree"],
            capture_output=True, text=True, check=True, timeout=30,
        ).stdout.strip()
        commit_a = subprocess.run(
            ["git", "-C", str(seed), "commit-tree", tree_sha, "-p", sub_sha, "-m",
             f"Add special entries\n\nSigned-off-by: Film Maker <{TEST_EMAIL}>"],
            capture_output=True, text=True, check=True, timeout=30,
        ).stdout.strip()
        subprocess.run(["git", "-C", str(seed), "push", "-q", "origin", f"{commit_a}:refs/heads/main"], check=True, timeout=30)

        # Directory, symlink (120000), and gitlink (160000) must all be refused cleanly (no CalledProcessError).
        for bad_path, want_mode in (("pkg", "040000"), ("sym.json", "120000"), ("submod", "160000")):
            with self.subTest(bad_path=bad_path):
                sha, ver, err = self.sr.read_twin_main(repo, "https://github.com/acme/ext.git", bad_path, self.hw.git, self.hw.blob)
                self.assertIsNone(sha)
                self.assertIsNone(ver)
                self.assertIn("not a plain file", err or "")
                self.assertIn(want_mode, err or "")

        # Leading-colon filename is resolved literally via --literal-pathspecs.
        sha_c, ver_c, err_c = self.sr.read_twin_main(repo, "https://github.com/acme/ext.git", ":pkg.json", self.hw.git, self.hw.blob)
        self.assertIsNone(err_c)
        self.assertEqual(sha_c, commit_a)
        self.assertEqual(ver_c, "0.13.1")

        # blob_fn raising CalledProcessError returns an error tuple instead of crashing.
        def boom(_repo, _sha):
            raise subprocess.CalledProcessError(128, ["git", "cat-file"])
        sha_e, ver_e, err_e = self.sr.read_twin_main(repo, "https://github.com/acme/ext.git", "package.json", self.hw.git, boom)
        self.assertIsNone(sha_e)
        self.assertIsNone(ver_e)
        self.assertIn("cannot read package.json", err_e or "")

        # ls-remote + --no-write-fetch-head fetch + cat-file -e: twin main advancing (FF) between ls-remote
        # and fetch still inspects the ls-remote SHA and its matching version consistently.
        git_cmds = []
        pushed = []
        real_git = self.hw.git

        def racing_git(r, *args, **kw):
            git_cmds.append(args)
            if args and args[0] == "fetch" and not pushed:
                pushed.append(True)
                (seed / "package.json").write_text(json.dumps({"name": "ext", "publisher": "acme", "version": "0.14.0"}) + "\n")
                subprocess.run(["git", "-C", str(seed), "add", "package.json"], check=True, timeout=30)
                t2 = subprocess.run(["git", "-C", str(seed), "write-tree"], capture_output=True, text=True, check=True, timeout=30).stdout.strip()
                c2 = subprocess.run(
                    ["git", "-C", str(seed), "commit-tree", t2, "-p", commit_a, "-m",
                     f"Bump to 0.14.0\n\nSigned-off-by: Film Maker <{TEST_EMAIL}>"],
                    capture_output=True, text=True, check=True, timeout=30,
                ).stdout.strip()
                subprocess.run(["git", "-C", str(seed), "push", "-q", "origin", f"{c2}:refs/heads/main"], check=True, timeout=30)
                pushed.append(c2)
            return real_git(r, *args, **kw)

        sha_r, ver_r, err_r = self.sr.read_twin_main(repo, "https://github.com/acme/ext.git", "package.json", racing_git, self.hw.blob)
        self.assertIsNone(err_r)
        self.assertEqual(sha_r, commit_a)
        self.assertEqual(ver_r, "0.13.0")
        self.assertTrue(any(a[:1] == ("ls-remote",) for a in git_cmds))
        fetch_calls = [a for a in git_cmds if a and a[0] == "fetch"]
        self.assertEqual(len(fetch_calls), 1)
        self.assertIn("--no-write-fetch-head", fetch_calls[0])
        self.assertIn("--no-tags", fetch_calls[0])
        self.assertIn("--refmap=", fetch_calls[0])
        self.assertTrue(any(a[:2] == ("cat-file", "-e") and a[2] == f"{commit_a}^{{commit}}" for a in git_cmds))
        self.assertFalse(any("FETCH_HEAD" in " ".join(a) for a in git_cmds))

        # Non-FF rewrite between ls-remote and fetch: cat-file -e fails cleanly when the ls-remote commit is absent.
        fake_missing = "a" * 40
        def rewrite_git(r, *args, **kw):
            if args and args[0] == "ls-remote":
                return subprocess.CompletedProcess(["git"], 0, f"{fake_missing}\trefs/heads/main\n", "")
            return real_git(r, *args, **kw)
        sha_m, ver_m, err_m = self.sr.read_twin_main(repo, "https://github.com/acme/ext.git", "package.json", rewrite_git, self.hw.blob)
        self.assertIsNone(sha_m)
        self.assertIsNone(ver_m)
        self.assertIn("is missing after fetch", err_m or "")

        # End-to-end: directory at release-version on twin main does NOT crash --dry-run (rc=0)
        # and holds cleanly on a real night (rc=1, twin main up to date — never rc=2 / "Nothing was merged").
        (repo / "pkg").write_text(json.dumps({"version": "0.15.0"}) + "\n")
        (repo / ".helloworld" / "allowlist.txt").write_text("README.md\npackage.json\npkg\n")
        (repo / ".helloworld" / "nightly").write_text(
            "mode: on-green\ntwin-check: check\nrelease-version: pkg\nrelease: marketplace.yml vscode-marketplace:acme.ext\n"
        )
        self._commit_push(repo, "Point release-version at pkg file while twin main has pkg dir")
        store = StoreStub()
        store.mp_default = ("ok", "0.14.0")
        gh = GhStub(pub, store)
        rc_dry, out_dry = self._run_nightly(repo, gh, store, extra_args=("--dry-run",))
        self.assertEqual(rc_dry, 0, out_dry)
        self.assertIn("release target: 0.15.0 (from pkg)", out_dry)

        # Retry night where twin main holds `pkg` directory (state none): held rc=1, not crash rc=2.
        repo_dir, pub_dir = self._make_pair("dirhold", pkg_ver="0.13.0", nightly_lines=[
            "mode: on-green",
            "twin-check: check",
            "release-version: pkg",
            "release: marketplace.yml vscode-marketplace:acme.ext",
        ])
        (repo_dir / "pkg").mkdir()
        (repo_dir / "pkg" / "a.txt").write_text("hi\n")
        (repo_dir / ".helloworld" / "allowlist.txt").write_text("README.md\npackage.json\npkg/a.txt\n")
        self._commit_push(repo_dir, "Add pkg dir")
        seed_d = self.root / "dirhold" / "seed"
        (seed_d / "pkg").mkdir()
        (seed_d / "pkg" / "a.txt").write_text("hi\n")
        subprocess.run(["git", "-C", str(seed_d), "add", "-A"], check=True, timeout=30)
        subprocess.run(["git", "-C", str(seed_d), "commit", "-q", "-m",
                        f"Add pkg dir\n\nSigned-off-by: Film Maker <{TEST_EMAIL}>"], check=True, timeout=30)
        subprocess.run(["git", "-C", str(seed_d), "push", "-q", "origin", "main"], check=True, timeout=30)
        gh_d = GhStub(pub_dir, store)
        rc_d, out_d = self._run_nightly(repo_dir, gh_d, store)
        self.assertEqual(rc_d, 1, out_d)
        self.assertIn("held: release version: pkg is not a plain file on twin main", out_d)
        self.assertEqual(len(gh_d.created_issues), 1)
        self.assertEqual(gh_d.created_issues[0][0], "helloworld nightly: acme/ext held")
        self.assertIn("The twin's main is up to date", gh_d.created_issues[0][1])
        self.assertNotIn("Nothing was merged", gh_d.created_issues[0][1])

    def test_read_twin_main_ignores_and_preserves_fetch_head(self):
        repo, pub = self._make_pair("fetchhead", pkg_ver="0.11.2")
        seed = self.root / "fetchhead" / "seed"
        # Advance twin main to 0.13.0 while priv HEAD stays at 0.11.2.
        (seed / "package.json").write_text(json.dumps({"name": "ext", "publisher": "acme", "version": "0.13.0"}) + "\n")
        subprocess.run(["git", "-C", str(seed), "add", "package.json"], check=True, timeout=30)
        subprocess.run(["git", "-C", str(seed), "commit", "-q", "-m",
                        f"Bump twin to 0.13.0\n\nSigned-off-by: Film Maker <{TEST_EMAIL}>"], check=True, timeout=30)
        subprocess.run(["git", "-C", str(seed), "push", "-q", "origin", "main"], check=True, timeout=30)
        twin_sha = subprocess.run(
            ["git", "-C", str(pub), "rev-parse", "refs/heads/main"],
            capture_output=True, text=True, check=True, timeout=30,
        ).stdout.strip()
        priv_sha = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "HEAD"],
            capture_output=True, text=True, check=True, timeout=30,
        ).stdout.strip()
        self.assertNotEqual(twin_sha, priv_sha)

        fetch_head = repo / ".git" / "FETCH_HEAD"
        sentinel = f"{priv_sha}\t\tbranch 'main' of https://github.com/acme/ext-private.git\n"
        fetch_head.write_text(sentinel)

        # Plain read_twin_main leaves pre-existing FETCH_HEAD untouched (--no-write-fetch-head).
        sha0, ver0, err0 = self.sr.read_twin_main(repo, "https://github.com/acme/ext.git", "package.json", self.hw.git, self.hw.blob)
        self.assertIsNone(err0)
        self.assertEqual(sha0, twin_sha)
        self.assertEqual(ver0, "0.13.0")
        self.assertEqual(fetch_head.read_text(), sentinel)

        # Clobber FETCH_HEAD with an unrelated commit between fetch and cat-file, then empty it before ls-tree.
        real_git = self.hw.git
        def clobber_git(r, *args, **kw):
            res = real_git(r, *args, **kw)
            if args and args[0] == "fetch":
                fetch_head.write_text(f"{priv_sha}\tnot-for-merge\tbranch 'other' of origin\n")
            elif args and args[0] == "cat-file":
                fetch_head.write_text("")
            return res

        sha1, ver1, err1 = self.sr.read_twin_main(repo, "https://github.com/acme/ext.git", "package.json", clobber_git, self.hw.blob)
        self.assertIsNone(err1)
        self.assertEqual(sha1, twin_sha)
        self.assertEqual(ver1, "0.13.0")

        # Also survives FETCH_HEAD being removed right after fetch.
        def unlink_git(r, *args, **kw):
            res = real_git(r, *args, **kw)
            if args and args[0] == "fetch":
                fetch_head.unlink(missing_ok=True)
            return res

        sha2, ver2, err2 = self.sr.read_twin_main(repo, "https://github.com/acme/ext.git", "package.json", unlink_git, self.hw.blob)
        self.assertIsNone(err2)
        self.assertEqual(sha2, twin_sha)
        self.assertEqual(ver2, "0.13.0")

    def test_no_dispatch_once_the_deadline_passed(self):
        # An earlier line spent the shared budget: every read below answers at once, but no public publish starts
        # with no time left to watch it and read it back.
        calls = []

        def gh_fn(*a):
            calls.append(a)
            return subprocess.CompletedProcess(["gh"], 0, "", "")

        def gh_json_fn(*a):
            calls.append(a)
            return ([], None) if a[:2] == ("run", "list") else (None, "unexpected call")

        def git_fn(repo, *a, check=False):
            return subprocess.CompletedProcess(["git"], 0, "a" * 40 + "\trefs/heads/main\n", "")

        rel = {"workflow": "openvsx.yml", "store": "open-vsx", "id": "acme/ext"}
        with patch.object(self.sr, "read_store", lambda store, ext: ("ok", "0.1.0", None)):
            tag, why = self.sr._release_one(
                rel, None, "origin", "acme/twin", "0.1.1", time.time() - 1, 0.01, 90, gh_fn, gh_json_fn, git_fn,
            )
        self.assertIsNone(tag)
        self.assertIn("no time left", why)
        self.assertIn("openvsx.yml not started", why)
        self.assertFalse([c for c in calls if c[:2] == ("workflow", "run")], calls)

    def test_main_moves_between_release_lines(self):
        repo, pub = self._make_pair("mainmoves", pkg_ver="0.11.2")
        (repo / "package.json").write_text(json.dumps({"name": "ext", "publisher": "acme", "version": "0.13.0"}) + "\n")
        self._commit_push(repo, "Bump version to 0.13.0")

        store = StoreStub()
        store.mp_queue = [("ok", "0.11.2")]
        store.ovsx_queue = [("ok", "0.11.2")]
        gh = GhStub(pub, store)
        seen_shas = {}

        def advance_twin_main(msg):
            cur = subprocess.run(
                ["git", "-C", str(pub), "rev-parse", "refs/heads/main"],
                capture_output=True, text=True, check=True, timeout=30,
            ).stdout.strip()
            tree = subprocess.run(
                ["git", "-C", str(pub), "rev-parse", f"{cur}^{{tree}}"],
                capture_output=True, text=True, check=True, timeout=30,
            ).stdout.strip()
            nxt = subprocess.run(
                ["git", "-C", str(pub), "commit-tree", tree, "-p", cur, "-m", msg],
                capture_output=True, text=True, check=True, timeout=30,
            ).stdout.strip()
            subprocess.run(["git", "-C", str(pub), "update-ref", "refs/heads/main", nxt], check=True, timeout=30)
            return nxt

        def on_mp(sha):
            seen_shas["mp"] = sha
            gh.runs["marketplace.yml"] = [{
                "databaseId": 951, "headSha": sha, "status": "completed", "conclusion": "success",
                "url": "https://github.com/acme/ext/actions/runs/951",
            }]
            store.mp_queue = [("ok", "0.13.0")]
            # Twin main moves after marketplace.yml finishes, before openvsx.yml dispatches.
            seen_shas["moved_to"] = advance_twin_main(f"Docs update on twin\n\nSigned-off-by: Film Maker <{TEST_EMAIL}>")

        def on_ovsx(sha):
            seen_shas["ovsx"] = sha
            # An older run at the stale pre-move SHA must not be matched; only the moved SHA matches.
            gh.runs["openvsx.yml"] = [
                {
                    "databaseId": 952, "headSha": sha, "status": "completed", "conclusion": "success",
                    "url": "https://github.com/acme/ext/actions/runs/952",
                },
                {
                    "databaseId": 950, "headSha": seen_shas["mp"], "status": "completed", "conclusion": "failure",
                    "url": "https://github.com/acme/ext/actions/runs/950",
                },
            ]
            store.ovsx_queue = [("ok", "0.13.0")]

        gh.run_actions["marketplace.yml"] = on_mp
        gh.run_actions["openvsx.yml"] = on_ovsx

        rc, out = self._run_nightly(repo, gh, store, extra_args=("--wait", "1"))
        self.assertEqual(rc, 0, out)
        self.assertNotEqual(seen_shas["mp"], seen_shas["moved_to"])
        self.assertEqual(seen_shas["ovsx"], seen_shas["moved_to"])
        self.assertIn("released vscode-marketplace:acme.ext (marketplace.yml): 0.13.0", out)
        self.assertIn("released open-vsx:acme/ext (openvsx.yml): 0.13.0", out)

        # If ls-remote fails right before dispatch, the line holds cleanly without starting a workflow.
        real_git = self.hw.git
        ls_calls = [0]
        def flaky_ls(r, *args, **kw):
            if args and args[0] == "ls-remote":
                ls_calls[0] += 1
                # First ls-remote is read_twin_main; fail the pre-dispatch re-read.
                if ls_calls[0] >= 2:
                    return subprocess.CompletedProcess(["git"], 128, "", "fatal: could not read from remote")
            return real_git(r, *args, **kw)

        store2 = StoreStub()
        store2.mp_default = ("ok", "0.11.2")
        gh2 = GhStub(pub, store2)
        with patch.object(self.sr.urllib.request, "urlopen", store2.urlopen), \
             contextlib.redirect_stdout(io.StringIO()):
            ok, detail, released = self.sr.run_releases(
                repo, "https://github.com/acme/ext.git", "acme/ext",
                {"release_version": "package.json", "releases": [
                    {"workflow": "marketplace.yml", "store": "vscode-marketplace", "id": "acme.ext"},
                ]},
                0, 0, gh2, lambda *a: (json.loads(gh2(*a).stdout), None), flaky_ls, self.hw.blob,
            )
        self.assertFalse(ok)
        self.assertEqual(released, [])
        self.assertIn("twin main unreadable before dispatch", detail)
        self.assertFalse(any(c[:2] == ("workflow", "run") for c in gh2.calls))


if __name__ == "__main__":
    unittest.main(verbosity=2)
