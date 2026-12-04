#!/usr/bin/env python3
"""A retirement's tailnet step (retire-tailnet, 2026-11-25): `dispatch-queue retire HOST` also deletes HOST's offline
machines from the tailnet, by its hostname and its `-<n>` twins, through Tailscale's API with the OAuth client in the
config dir's regatta/secrets/regatta.env. An online match, one seen within the retire floor and a device that does
not match are kept; no credential is one `owed:` line and never a failure; the dry run deletes nothing; a host retired
already runs the tailnet step alone. Run by test_queue.sh. A scratch bare repo is the queue home and a stub on
127.0.0.1 the API: it answers only the fields the code reads and refuses what the real API would (a call without the
token it issued, a token exchange with another client). No launchd, ps or real network; every name is synthetic."""
import argparse
import contextlib
import http.server
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse

HOST = "laptop"
GONE = "buildbox"
DROP = ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED", "CLAUDE_CODE_SESSION_ID",
        "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS")
CID, SEC, TOK = "cid-1", "sec-1", "tk-1"   # under 8 characters: the publish gate's credential scan
# the stub is plain http on 127.0.0.1, which urllib would send through a proxy the caller's shell names
PROXIES = ("http_proxy", "https_proxy", "all_proxy", "no_proxy")


def stamp(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


class Api(http.server.BaseHTTPRequestHandler):
    """Tailscale's API as the step calls it. `self.server.tn` holds the devices, the calls made and the knobs."""

    def log_message(self, *args):
        pass

    def answer(self, code, body=None):
        data = json.dumps(body).encode() if body is not None else b""
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def authed(self):
        return self.headers.get("Authorization") == "Bearer " + TOK

    def do_POST(self):
        tn = self.server.tn
        n = int(self.headers.get("Content-Length") or 0)
        form = urllib.parse.parse_qs(self.rfile.read(n).decode())
        tn["calls"].append(("POST", self.path))
        if self.path != "/api/v2/oauth/token":
            return self.answer(404, {"message": "not found"})
        if tn.get("refuse_token") or form.get("client_id") != [CID] or form.get("client_secret") != [SEC]:
            # the real refusal may name what it was sent: the step never prints it
            return self.answer(401, {"message": "%sinvalid client %s %s" % (tn.get("pad", ""), form.get("client_id", ["?"])[0],
                                                                           form.get("client_secret", ["?"])[0])})
        return self.answer(200, {"access_token": TOK})

    def do_GET(self):
        tn = self.server.tn
        tn["calls"].append(("GET", self.path))
        if not self.authed():
            return self.answer(401, {"message": "unauthorized"})
        if self.path != "/api/v2/tailnet/-/devices":
            return self.answer(404, {"message": "not found"})
        if tn.get("short_body"):
            # a body cut short: Content-Length promises more than is sent (http.client's IncompleteRead)
            self.send_response(200)
            self.send_header("Content-Length", "500")
            self.end_headers()
            self.wfile.write(b'{"devices": [')
            self.close_connection = True
            return None
        keep = ("nodeId", "hostname", "name", "lastSeen", "connectedToControl", "isExternal")
        return self.answer(200, {"devices": [{k: d[k] for k in keep if k in d} for d in tn["devices"]]})

    def do_DELETE(self):
        tn = self.server.tn
        tn["calls"].append(("DELETE", self.path))
        if not self.authed():
            return self.answer(401, {"message": "unauthorized"})
        dev = self.path[len("/api/v2/device/"):] if self.path.startswith("/api/v2/device/") else None
        if dev in tn.get("fail_delete", ()):
            return self.answer(500, {"message": "try later"})
        if not dev or not any(d["nodeId"] == dev for d in tn["devices"]):
            return self.answer(404, {"message": "not found"})
        tn["devices"] = [d for d in tn["devices"] if d["nodeId"] != dev]
        tn["deleted"].append(dev)
        return self.answer(200)


class RetireTailnet(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for k in list(os.environ):
            if k in DROP or k.startswith(("DISPATCH_", "TAILSCALE_")) or k.lower() in PROXIES:
                os.environ.pop(k)
        # a set no_proxy keeps urllib off a Mac's system proxy settings, which need not exempt the stub
        os.environ["no_proxy"] = "127.0.0.1,localhost"
        cls.top = tempfile.TemporaryDirectory()
        cls.root = Path(__file__).resolve().parents[3]
        cls.bin = cls.root / "modules/wharf-runs/bin"
        sys.path.insert(0, str(cls.root / "modules/regatta/tests"))
        gc = Path(cls.top.name) / "gitconfig"
        gc.write_text("[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n")
        os.environ["GIT_CONFIG_GLOBAL"] = str(gc)
        config = Path(cls.top.name) / "config"
        config.mkdir()
        (config / "home").write_text(str(cls.root) + "\n")
        os.environ.update(REGATTA_CONFIG=str(config), HOME=cls.top.name, DISPATCH_HOST=HOST)
        import own_config
        own_config.own(cls.top.name, "test_retire_tailnet.py")
        loader = importlib.machinery.SourceFileLoader("retire_tailnet_queue", str(cls.bin / "dispatch-queue"))
        cls.q = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(cls.q)
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Api)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.q.TAILNET_API = "http://127.0.0.1:%d/api/v2" % cls.srv.server_address[1]
        cls.q.TAILNET_TIMEOUT = 10

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.top.cleanup()

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory(dir=self.top.name)
        self.addCleanup(self.scratch.cleanup)
        self.dir = Path(self.scratch.name)
        self.bare = self.dir / "qhome.git"
        subprocess.run(["git", "init", "-q", "--bare", str(self.bare)], check=True)
        self.config = self.dir / "config"
        (self.config / "wharf-runs").mkdir(parents=True)
        (self.config / "home").write_text(str(self.root) + "\n")
        (self.config / "wharf-runs/queue-repo").write_text(str(self.bare) + "\n")
        (self.config / "wharf-runs/hosts-sample").write_text("off\n")
        os.environ.update(REGATTA_CONFIG=str(self.config), HOME=str(self.dir), DISPATCH_HOST=HOST)
        self.q.common.CONFIG = self.config
        self.q._DOWN.clear()
        self.q._FRESH.clear()
        self.t = self.q.now()
        old = self.t - self.q.RETIRE_FLOOR - 60
        url = str(self.bare)
        self.q.Hosts(url).put(GONE, self.row(GONE, old), refresh=True)
        # a fleet host whose name reads as the gone host's twin: never deleted as one
        self.q.Hosts(url).put(GONE + "-7", self.row(GONE + "-7", self.t), refresh=True)
        day = 24 * 3600
        self.srv.tn = {"calls": [], "deleted": [], "devices": [
            self.dev("n1", GONE, GONE, self.t - 2 * day, False),
            # the second registration of one hostname: MagicDNS names it -1
            self.dev("n2", GONE, GONE + "-1", self.t - 3 * day, False),
            self.dev("n3", GONE, GONE + "-2", self.t - 3 * day, True),
            self.dev("n4", GONE, GONE + "-3", self.t - 3600, False),
            # another machine whose own hostname reads as a twin, with no hosts row
            self.dev("n5", GONE + "-4", GONE + "-4", self.t - 3 * day, False),
            # a device carrying the gone host's name beside a live fleet host's
            self.dev("n8", GONE, GONE + "-7", self.t - 3 * day, False),
            # another machine renamed to the gone host's name: its own hostname reads as a twin
            self.dev("n13", GONE + "-9", GONE, self.t - 3 * day, False),
            # another machine renamed to the gone host's name in the console: its own hostname is unrelated
            self.dev("n14", "skiff", GONE + "-11", self.t - 3 * day, False),
            dict(self.dev("n10", GONE, GONE + "-5", self.t - 3 * day, False), isExternal=True),
            {k: v for k, v in self.dev("n11", GONE, GONE + "-6", self.t - 3 * day, False).items()
             if k != "connectedToControl"},
            dict(self.dev("n12", GONE, GONE + "-8", self.t, False), lastSeen="0001-01-01T00:00:00Z"),
            self.dev("n6", "skiff", "skiff", self.t - 3 * day, False),
            self.dev("n7", GONE + "er", GONE + "er", self.t - 3 * day, False),
        ]}

    @staticmethod
    def row(h, at):
        return {"host": h, "at": at, "load": {}, "mem": {}, "limits": {}, "headroom": {}, "slots": {}, "runs": []}

    @staticmethod
    def dev(node, hostname, machine, seen, online):
        return {"nodeId": node, "hostname": hostname, "name": machine + ".tail-x.ts.net", "lastSeen": stamp(seen),
                "connectedToControl": online}

    def credential(self, cid=CID, sec=SEC):
        p = self.config / "regatta/secrets/regatta.env"
        p.parent.mkdir(parents=True, exist_ok=True)
        lines = []
        if cid is not None:
            lines.append("TAILSCALE_OAUTH_CLIENT_ID=%s" % cid)
        if sec is not None:
            lines.append('TAILSCALE_OAUTH_CLIENT_SECRET="%s"' % sec)
        p.write_text("\n".join(lines) + "\n")

    def retire(self, dry_run=False):
        self.q._FRESH.clear()
        out = io.StringIO()
        a = argparse.Namespace(verb="retire", name=GONE, why="machine reclaimed", dry_run=dry_run)
        with contextlib.redirect_stdout(out):
            rc = self.q.cmd_retire(a, a)
        return rc, out.getvalue()

    def queue_tip(self):
        r = subprocess.run(["git", "--git-dir=%s" % self.bare, "rev-parse", "-q", "--verify", self.q.REF],
                           capture_output=True, text=True)
        return r.stdout.strip()

    def retired(self):
        self.q._FRESH.clear()
        s = self.q.Fleet(str(self.bare))
        s.entries()
        return GONE in self.q.active_retirements(s.retirements)

    # ---- the cases ----

    def test_an_offline_match_is_deleted_and_the_rest_kept(self):
        self.credential()
        rc, out = self.retire()
        self.assertEqual(rc, 0, out)
        self.assertTrue(self.retired(), out)
        self.assertEqual(sorted(self.srv.tn["deleted"]), ["n1", "n2"], out)
        self.assertIn("tailnet: deleted %s: last seen" % GONE, out)
        self.assertIn("tailnet: deleted %s-1: last seen" % GONE, out)
        self.assertIn("tailnet: keeps %s-2: online" % GONE, out)
        self.assertIn("tailnet: keeps %s-3: seen within 6 hours" % GONE, out)
        self.assertIn("tailnet: keeps %s-7: %s-7 is a fleet host of its own" % (GONE, GONE), out)
        self.assertIn("tailnet: keeps %s (hostname %s-9): its own hostname is %s-9" % (GONE, GONE, GONE), out)
        self.assertIn("tailnet: keeps %s-4: its own hostname is %s-4" % (GONE, GONE), out)
        self.assertIn("tailnet: keeps %s-5: shared in from another tailnet" % GONE, out)
        self.assertIn("tailnet: keeps %s-6: its online state did not read" % GONE, out)
        self.assertIn("tailnet: keeps %s-8: no last-seen time" % GONE, out)
        self.assertIn("tailnet: keeps %s-11 (hostname skiff): its own hostname is skiff" % GONE, out)
        self.assertNotIn("skiff:", out)
        self.assertNotIn(GONE + "er", out)
        self.assertNotIn("owed:", out)
        for secret in (CID, SEC, TOK):
            self.assertNotIn(secret, out)

    def test_no_credential_is_one_owed_line_and_the_queue_part_still_runs(self):
        rc, out = self.retire()
        self.assertEqual(rc, 0, out)
        self.assertTrue(self.retired(), out)
        owed = [x for x in out.splitlines() if x.startswith("owed:")]
        self.assertEqual(len(owed), 1, out)
        for word in (GONE, GONE + "-<n>", "TAILSCALE_OAUTH_CLIENT_ID", "TAILSCALE_OAUTH_CLIENT_SECRET"):
            self.assertIn(word, owed[0])
        self.assertEqual(self.srv.tn["calls"], [])

    def test_a_credential_missing_its_secret_names_the_key_it_lacks(self):
        self.credential(sec=None)
        rc, out = self.retire()
        self.assertEqual(rc, 0, out)
        self.assertIn("lacks TAILSCALE_OAUTH_CLIENT_SECRET", out)
        self.assertNotIn(CID, out)
        self.assertEqual(self.srv.tn["calls"], [])

    def test_the_dry_run_deletes_nothing_and_writes_no_queue(self):
        self.credential()
        before = self.queue_tip()
        rc, out = self.retire(dry_run=True)
        self.assertEqual(rc, 0, out)
        self.assertIn("would retire %s" % GONE, out)
        self.assertIn("tailnet: would delete %s: last seen" % GONE, out)
        self.assertIn("tailnet: would delete %s-1: last seen" % GONE, out)
        self.assertIn("tailnet: keeps %s-2: online" % GONE, out)
        self.assertEqual(self.srv.tn["deleted"], [])
        self.assertNotIn("DELETE", [m for m, _ in self.srv.tn["calls"]])
        self.assertEqual(self.queue_tip(), before)
        self.assertFalse(self.retired())

    def test_a_host_retired_already_runs_the_tailnet_step_alone(self):
        rc, out = self.retire()
        self.assertEqual(rc, 0, out)
        self.assertIn("owed:", out)
        before = self.queue_tip()
        self.credential()
        # the owner's first road: a dry run of a host retired already lists and deletes nothing
        rc, out = self.retire(dry_run=True)
        self.assertEqual(rc, 0, out)
        self.assertIn("host %s: retired already" % GONE, out)
        self.assertIn("tailnet: would delete %s-1: last seen" % GONE, out)
        self.assertEqual(self.srv.tn["deleted"], [])
        self.assertNotIn("DELETE", [m for m, _ in self.srv.tn["calls"]])
        rc, out = self.retire()
        self.assertEqual(rc, 0, out)
        self.assertIn("host %s: retired already" % GONE, out)
        self.assertEqual(sorted(self.srv.tn["deleted"]), ["n1", "n2"], out)
        self.assertEqual(self.queue_tip(), before)
        # and again: nothing left to delete, nothing written
        rc, out = self.retire()
        self.assertEqual(rc, 0, out)
        self.assertEqual(sorted(self.srv.tn["deleted"]), ["n1", "n2"], out)
        self.assertNotIn("tailnet: deleted", out)
        self.assertEqual(self.queue_tip(), before)

    def test_unretire_never_calls_the_api(self):
        self.credential()
        rc, out = self.retire()
        self.assertEqual(rc, 0, out)
        self.srv.tn["calls"] = []
        a = argparse.Namespace(verb="unretire", name=GONE, why="restored", dry_run=False)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.q.cmd_retire(a, a), 0)
        self.assertEqual(self.srv.tn["calls"], [])
        self.assertFalse(self.retired())

    def test_a_body_cut_short_is_said_and_exits_4(self):
        self.credential()
        self.srv.tn["short_body"] = True
        rc, out = self.retire()
        self.assertEqual(rc, 4, out)
        self.assertTrue(self.retired(), out)
        self.assertIn("tailnet: GET /tailnet/-/devices:", out)
        owed = [x for x in out.splitlines() if x.startswith("owed:")]
        self.assertEqual(len(owed), 1, out)
        self.assertIn("(the API did not answer)", owed[0])
        self.assertNotIn("put TAILSCALE", owed[0])

    def test_a_percent_in_the_config_path_is_text(self):
        cfg = self.dir / "cfg%1"
        cfg.mkdir()
        self.q.common.CONFIG = cfg
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = self.q.tailnet_step(GONE, str(self.bare), {}, False)
        self.assertEqual(rc, 0, out.getvalue())
        self.assertIn(str(cfg / "regatta/secrets/regatta.env"), out.getvalue())

    def test_a_secret_holding_the_client_id_is_hidden_whole(self):
        sec = CID + "-zz"
        self.credential(sec=sec)
        self.srv.tn["refuse_token"] = True
        rc, out = self.retire()
        self.assertEqual(rc, 4, out)
        self.assertIn("HTTP 401", out)
        self.assertNotIn(CID, out)
        self.assertNotIn("-zz", out)

    def test_a_refused_token_exchange_never_prints_the_credential(self):
        self.credential()
        self.srv.tn["refuse_token"] = True
        rc, out = self.retire()
        self.assertEqual(rc, 4, out)
        self.assertTrue(self.retired(), out)
        self.assertIn("HTTP 401", out)
        self.assertIn("owed:", out)
        self.assertNotIn(CID, out)
        self.assertNotIn(SEC, out)
        self.assertEqual(self.srv.tn["deleted"], [])

    def test_a_refusal_cut_across_the_secret_never_prints_its_head(self):
        # the refusal's message is cut to 200 characters: a secret the cut splits is masked before it
        self.srv.tn["pad"] = "x" * 175
        sec = "q" * 40
        with self.assertRaises(self.q.TailnetError) as e:
            self.q.tailnet_token((CID, sec))
        self.assertIn("HTTP 401", str(e.exception))
        self.assertNotIn("q", str(e.exception))
        self.assertNotIn(CID, str(e.exception))

    def test_a_failed_delete_is_said_and_the_rest_go_on(self):
        self.credential()
        self.srv.tn["fail_delete"] = ("n1",)
        rc, out = self.retire()
        self.assertEqual(rc, 4, out)
        self.assertEqual(self.srv.tn["deleted"], ["n2"], out)
        self.assertIn("tailnet: %s not deleted: DELETE /device/n1: HTTP 500 try later" % GONE, out)
        self.assertIn("owed:", out)

    def test_a_builder_row_on_the_machine_keeps_its_device(self):
        self.credential()
        self.q.Hosts(str(self.bare)).put(GONE + "-codex", self.row(GONE + "-codex", self.t), refresh=True)
        rc, out = self.retire()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.srv.tn["deleted"], [], out)
        self.assertIn("tailnet: keeps %s: %s-codex is a fleet host on this machine" % (GONE, GONE), out)
        self.assertIn("tailnet: keeps %s-1: %s-codex is a fleet host on this machine" % (GONE, GONE), out)
        owed = [x for x in out.splitlines() if x.startswith("owed:")]
        self.assertEqual(len(owed), 1, out)
        self.assertIn("%s-codex still on the fleet" % GONE, owed[0])

    def test_a_row_renamed_to_its_agent_name_keeps_the_machine(self):
        # a row renamed to H-agent runs on the machine whose tailnet hostname is still H (a runner, 2026-11-14): that
        # row, or a builder row of it, keeps the devices even offline past the floor, and owes nothing
        self.credential()
        self.q.Hosts(str(self.bare)).put(GONE + "-agent-codex", self.row(GONE + "-agent-codex", self.t), refresh=True)
        rc, out = self.retire()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.srv.tn["deleted"], [], out)
        self.assertIn("tailnet: keeps %s: %s-agent-codex may be this machine under its fleet name" % (GONE, GONE), out)
        self.assertIn("tailnet: keeps %s-1: %s-agent-codex may be this machine under its fleet name" % (GONE, GONE), out)
        self.assertNotIn("owed:", out)

    def test_the_plain_renamed_row_keeps_the_machine(self):
        # the renamed row itself, `H-agent` with no builder row: switch_base reads no vendor in it, so it is matched by name
        self.credential()
        self.q.Hosts(str(self.bare)).put(GONE + "-agent", self.row(GONE + "-agent", self.t), refresh=True)
        rc, out = self.retire()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.srv.tn["deleted"], [], out)
        self.assertIn("tailnet: keeps %s: %s-agent may be this machine under its fleet name" % (GONE, GONE), out)
        self.assertIn("tailnet: keeps %s-1: %s-agent may be this machine under its fleet name" % (GONE, GONE), out)
        self.assertNotIn("owed:", out)

    def test_another_host_named_after_it_holds_nothing(self):
        # a fleet host whose name only starts with the gone host's is no builder of its machine
        self.credential()
        self.q.Hosts(str(self.bare)).put(GONE + "-mini", self.row(GONE + "-mini", self.t), refresh=True)
        rc, out = self.retire()
        self.assertEqual(rc, 0, out)
        self.assertEqual(sorted(self.srv.tn["deleted"]), ["n1", "n2"], out)
        self.assertNotIn("owed:", out)

    def test_an_unread_host_list_keeps_every_device_and_owes_the_step(self):
        self.credential()
        self.addCleanup(setattr, self.q, "tailnet_others", self.q.tailnet_others)
        self.q.tailnet_others = lambda *a: None
        rc, out = self.retire()
        self.assertEqual(rc, 4, out)
        self.assertEqual(self.srv.tn["deleted"], [], out)
        self.assertIn("tailnet: keeps %s: the fleet's host list did not read" % GONE, out)
        owed = [x for x in out.splitlines() if x.startswith("owed:")]
        self.assertEqual(len(owed), 1, out)
        self.assertIn("(the fleet's host list did not read)", owed[0])

    def test_a_machine_name_alone_never_matches(self):
        old = self.t - 3 * 24 * 3600
        for host in ("skiff", "", GONE + "-4"):
            d = self.dev("n9", host, GONE, old, False)
            self.assertEqual(self.q.tailnet_judge(d, GONE, set(), self.t),
                             (False, "its own hostname is %s" % (host or "unread")), host)
        self.assertEqual(self.q.tailnet_label(self.dev("n9", "skiff", GONE, old, False)), "%s (hostname skiff)" % GONE)
        # a hostname H device under an unrelated machine name is H's, and its line names the hostname
        d = self.dev("n9", GONE, "zz", old, False)
        self.assertTrue(self.q.tailnet_judge(d, GONE, set(), self.t)[0])
        self.assertEqual(self.q.tailnet_label(d), "zz (hostname %s)" % GONE)

    def test_every_device_kept_when_the_fleet_list_does_not_read(self):
        d = self.dev("n9", GONE, GONE + "-4", self.t - 3 * 24 * 3600, False)
        self.assertEqual(self.q.tailnet_judge(d, GONE, None, self.t), (False, "the fleet's host list did not read"))
        self.assertTrue(self.q.tailnet_judge(d, GONE, set(), self.t)[0])
        self.assertEqual(self.q.tailnet_judge(dict(d, name=GONE + ".tail-x.ts.net"), GONE, None, self.t),
                         (False, "the fleet's host list did not read"))
        # a home with no hosts ref: the fleet's names are unknown, never "no hosts"
        empty = self.dir / "nohosts.git"
        subprocess.run(["git", "init", "-q", "--bare", str(empty)], check=True)
        self.assertIsNone(self.q.tailnet_others(str(empty), GONE, {}))
        self.assertIsNone(self.q.tailnet_judge(self.dev("n9", "x", GONE + "-a", self.t - 9e5, False), GONE, set(), self.t))
        self.assertEqual(self.q.tailnet_judge(dict(d, lastSeen="soon"), GONE, set(), self.t), (False, "no last-seen time"))
        self.assertEqual(self.q.tailnet_seen({"lastSeen": "2026-11-01T02:00:00.123456789+02:00"}),
                         self.q.tailnet_seen({"lastSeen": "2026-11-01T00:00:00Z"}))


if __name__ == "__main__":
    unittest.main(verbosity=1)
