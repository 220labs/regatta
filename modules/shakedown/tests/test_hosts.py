"""S32: the environment's hosts over its ledger, and the env target, on a cloud of files (host_stub.py) and test_build's GitHub."""
import base64
import contextlib
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest import mock

import test_build as TB   # its world, its T from argv, and its ownership of the config

HERE, ROOT, B, ORG = TB.HERE, TB.ROOT, TB.B, TB.ORG
import shakedown_hosts as H  # noqa: E402 — on the path test_build set
PART, PARTS_RUN = TB.PART, TB.PARTS_RUN
KEY = base64.b64encode(json.dumps(dict(type="service_account", project_id="qz-env-project")).encode()).decode()
ONE = "qz-env-1"
# The command itself, its polls counted as minutes: an answer that never comes right is red at once, not in five minutes.
SIMULATED = """import runpy, sys
sys.path.insert(0, sys.argv.pop(1))
import shakedown_runner as R
real = R.run_scenarios_under_term
R.run_scenarios_under_term = lambda *a, **kw: real(*a, **dict(kw, poll_seconds=0))
sys.argv[0] = sys.path[0] + "/shakedown"
runpy.run_path(sys.argv[0], run_name="__main__")"""


class HostTests(TB.LedgerTests):
    def setUp(self):
        super().setUp()
        base = self.state.parent
        self.cloud = base / "cloud"
        self.cloud.mkdir()
        (self.cloud / "world.json").write_text(json.dumps(dict(instances={}, guests={}, where={}, calls=[])))
        for face in ("gcloud", "yard_node", "ssh"):
            tool = base / "path" / face
            tool.write_text('#!/bin/sh\nexec "%s" "%s" %s "$@"\n' % (sys.executable, HERE / "host_stub.py", face))
            tool.chmod(0o755)
        self.env.update(HOST_STUB=str(self.cloud), HOST_STUB_STATE=str(self.state), SHAKEDOWN_YARD_NODE=str(base / "path/yard_node"),
                        GOOGLE_APPLICATION_CREDENTIALS="/production", CLOUDSDK_CORE_ACCOUNT="production", SHAKEDOWN_POLL_SECONDS="0.01",
                        ACCOUNTS_FILE="/production", CLOUDSDK_PYTHON="/a/python")
        for key, text in {
                "shakedown/env-project": "qz-env-project", "shakedown/env-controller": "198.51.100.9/32",
                "regatta/secrets/shakedown-env.env": "GH_TOKEN=org-tok\nPROJECT_KEY=" + KEY,
                "regatta/secrets/logins.env": "ONE=tok-one\nTWO=tok-two",
                "lighthouse/accounts.json": json.dumps({"accounts": [
                    dict(label="acct-" + x, provider="claude", token_secret=at) for x, at in (("a", "logins.env:ONE"), ("b", "logins.env:TWO"))]}),
                }.items():
            self.key(key, text)

    def knobs(self, **change):
        path = self.cloud / "world.json"
        state = {**(json.loads(path.read_text()) if path.exists() else {}), **change}
        path.write_text(json.dumps(state))
        return state

    def asked(self, face):
        return [c.split(" ", 1)[1] for c in self.knobs()["calls"] if c.startswith(face + " ")]

    def over(self, count="1", **kw):
        said = self.env_verb("build", "--hosts", count, **kw)
        for token in ("tok-one", "tok-two", KEY):
            self.assertNotIn(token, said)
        return said

    def run_env(self, *args, want=0, **env):
        r = subprocess.run([sys.executable, "-c", SIMULATED, str(self.ctl / "modules/shakedown/bin"), "run", "--target", "env", *args,
                            "--state-dir", str(self.state)], env={**self.env, **env}, stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, timeout=90)
        self.assertEqual(r.returncode, want, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def test_a_host_is_built_read_back_run_on_and_dropped(self):
        self.built()
        said = self.over()
        self.assertIn("made  2 hosts     qz-env-1", said)
        self.assertIn("made  3 up        qz-env-1", said)
        self.assertIn("ok    4 logins    2 on each of 1", said)
        self.assertIn("twins proven: 18 of the 18", said)
        self.assertRegex(said, r"\d+ rows green, 1 owed")
        self.assertIn("owed    host       qz-env-1: builder-host check codex: FAIL   no sign-in", said)   # shown, never red
        world = self.knobs()
        self.assertFalse(Path(world["key_path"]).exists())
        self.assertEqual(world["guests"][ONE]["GH_TOKEN"], hashlib.sha256(b"org-tok").hexdigest())
        self.assertEqual([c.split()[0] for c in self.asked("yard_node")], ["add", "launch", "up"])
        self.assertEqual(self.held()["hosts"][ONE]["state"], "up")
        self.assertFalse((self.cfg / "wharf-runs/nodes").exists())   # the controller's own config holds no trace of it
        self.over()   # everything stands: nothing is made, dropped or brought up twice
        self.assertEqual(len(self.asked("yard_node")), 3)
        self.assertIn("twins proven: 18 of the 18", self.env_verb("check", CLAUDE_UNATTENDED="1"))

        self.knobs(settings=self.wired())
        ran = self.run_env()
        self.assertIn("3 green, 0 red, 0 blocked", ran)
        self.assertIn("Status: `shakedown/env`", ran)
        self.assertEqual([c.split()[0] for c in self.asked("yard_node")][3:], ["up"])   # a run launches and drops nothing
        self.assertEqual(self.knobs()["lane"], "host on --lane builds")
        self.assertEqual(self.knobs()["instances"], {ONE: "RUNNING"})
        self.assertTrue(list((self.state / "targets/env/runs").iterdir()))
        self.assertIn("host: qz-env-1 of qz-env", self.run_env("--dry-run", CLAUDE_UNATTENDED="1"))
        self.run_env("--dry-run", "--tree", "main")   # still the commit it was built from
        TB.git("commit", "-q", "--allow-empty", "-m", "main moves on", cwd=self.ctl)
        for args in (("--tree", "main"), ("--tree", "main", "--dry-run")):   # typed, it is judged as any other ref
            self.assertIn("the environment runs commit " + self.commit[:9], self.run_env(*args, want=2))
        self.run_env("--dry-run")
        self.knobs(check=1)
        self.assertIn("1 red", self.run_env("--only", "install,provision", want=1))
        self.knobs(instances={ONE: "TERMINATED"})
        self.assertIn("1 red", self.run_env("--only", "provision", want=1))
        self.knobs(instances={ONE: "RUNNING"})
        for args in (("--keep",), ("--reuse",), ("--node", "other")):
            self.assertIn("do not apply", self.run_env(*args, want=2))

        self.assertIn("would drop the host qz-env-1 (up)", self.env_verb("drop", "--dry-run"))
        said = self.env_verb("drop")
        self.assertIn("dropped qz-env-1; its sign-in disk, if one was made, is kept: qz-env-1-signins in qz-env-project, us-central1-a", said)
        self.assertLess(said.index("dropped qz-env-1"), said.index("dropped qz-env/regatta"))
        self.assertEqual((self.knobs()["instances"], self.made()), ({}, []))
        kept = json.loads(next((self.state / "env-ledgers").iterdir()).read_text())
        self.assertEqual((kept["hosts"][ONE]["state"], kept["hosts"][ONE]["disks"]),
                         ("dropped", ["qz-env-1-signins in qz-env-project, us-central1-a"]))
        self.assertIn("ledger is absent", self.run_env(want=2))

    def wired(self):
        import shakedown_runner as R
        return dict(hooks={"Stop": [dict(hooks=[dict(type="command", command="python3 /x/" + h) for h in
                                                R.discover_tree_hooks(self.ctl, ref=self.commit)])]})

    def test_a_cut_launch_is_dropped_by_its_own_marks_and_made_again(self):
        self.built()
        self.knobs(cut_launch=ONE)
        said = self.over(want=3)
        self.assertIn("FAIL  2 hosts", said)
        self.assertIn("run env build --hosts 1 again to resume", said)   # a bare one would make a second host
        self.assertEqual(self.held()["hosts"][ONE]["state"], "making")
        self.assertIn("not up in the ledger", self.run_env(want=2))
        self.key("shakedown/env-zone", "europe-west1-b")
        for _ in range(2):   # the failed launch's disk stands in the first zone: said before a launch, its guest already gone
            said = self.over(want=3)
            self.assertIn("owed  2 hosts     qz-env-1's sign-in disk stands in us-central1-a", said)
            self.assertIn("gcloud compute disks delete qz-env-1-signins --project=qz-env-project --zone=us-central1-a", said)
            self.assertEqual((self.knobs()["instances"], self.held()["hosts"][ONE]["state"]), ({}, "making"))
        self.assertIn("yard nodes: qz-env-1: it is gone", self.env_verb("check", want=1))   # still asked about, not left out
        self.knobs(disks=[])   # deleted by hand: what the owner corrected is what the next launch takes
        self.knobs(up_fails="clone vault: missing")
        self.assertIn("up ends with 1 FAIL, first: FAIL   clone vault: missing", self.over(want=1))
        self.assertEqual([c.split()[0] for c in self.asked("yard_node")], ["add", "launch", "drop", "drop", "drop", "add", "launch", "up"])
        row = self.held()["hosts"][ONE]
        self.assertEqual((row["cloud"]["gcp-zone"], row["disks"]), ("europe-west1-b", ["qz-env-1-signins in qz-env-project, europe-west1-b"]))
        self.knobs(up_fails="")
        self.over()   # the guest that stands is brought up again, never launched twice
        self.assertEqual([c.split()[0] for c in self.asked("yard_node")][8:], ["up"])
        for word in ("REPAIRING", "STAGING"):   # it comes up by itself: no advice to delete it
            self.knobs(instances={ONE: word})
            said = self.over(want=3)
            self.assertIn("qz-env-1 is still %s: build again shortly" % word, said)
            self.assertNotIn("delete the instance", said)
        self.knobs(instances={ONE: "TERMINATED"})
        self.assertIn("qz-env-1 is TERMINATED", self.over(want=3))
        self.knobs(instances={}, guests={})   # deleted by hand
        self.assertIn("gone from the project; it is made again", self.over())
        self.assertEqual(self.knobs()["instances"], {ONE: "RUNNING"})

    def test_a_zone_that_is_none_is_refused_before_a_host_has_a_row(self):
        self.built()
        self.key("shakedown/env-zone", "us-centrl9-a")
        self.assertIn("shakedown/env-zone names no zone qz-env-project can use: us-centrl9-a", self.over(want=2))
        self.assertEqual((self.held().get("hosts") or {}, self.asked("yard_node")), ({}, []))
        self.key("shakedown/env-zone", "us-central1-a")
        self.over()
        self.key("shakedown/env-zone", "us-centrl9-a")   # mistyped later: a drop goes by the row's own zone
        self.env_verb("drop")
        self.assertEqual((self.knobs()["instances"], self.made()), ({}, []))

    def test_a_drop_tries_each_host_past_a_controller_that_cannot_write(self):
        hosts, tried = object.__new__(H.Hosts), []
        hosts.ledger = mock.Mock(path="the ledger")
        hosts.data = dict(hosts={n: dict(state="up", cloud={"gcp-project": "qz"}, disks=[]) for n in ("a", "b", "c")})
        errors = dict(a=OSError(28, "No space left on device"), b=subprocess.CalledProcessError(1, "ssh-keygen"))

        def let_go(name):
            tried.append(name)
            if name in errors:
                raise errors[name]
        said = io.StringIO()
        with mock.patch.multiple(hosts, create=True, activate=lambda: None, instances=lambda p: {}, let_go=let_go), \
                contextlib.redirect_stdout(said):
            self.assertEqual(hosts.drop(), 3)
        self.assertEqual(tried, ["a", "b", "c"])
        self.assertIn("owed  a: [Errno 28] No space left on device; its repositories stay", said.getvalue())

    def test_a_host_the_ledger_lacks_is_never_taken_nor_dropped(self):
        self.built()
        self.knobs(instances={ONE: "RUNNING"})
        self.assertIn("qz-env-1 stands in the project and this ledger did not make it; nothing touched", self.over(want=1))
        self.assertEqual((self.held()["hosts"], self.asked("yard_node")), ({}, []))
        self.knobs(instances={})
        self.over("2")
        led = self.held()
        self.assertEqual(sorted(led["hosts"]), [ONE, "qz-env-2"])
        del led["hosts"]["qz-env-2"]
        self.ledger.write_text(json.dumps(led))
        self.assertIn("qz-env-2 stands in the project and this ledger did not make it", self.env_verb("drop"))
        self.assertEqual(self.knobs()["instances"], {"qz-env-2": "RUNNING"})

    def test_a_host_that_does_not_drop_keeps_the_rest(self):
        self.built()
        self.over()
        self.knobs(no_drops=True)
        self.assertIn("its repositories stay until it is gone", self.env_verb("drop", want=1))
        self.assertEqual((len(self.made()), self.held()["hosts"][ONE]["state"]), (6, "up"))
        self.knobs(cloud_silent=True)   # yard-node ends 2 for a silent provider too: that is owed, never red
        said = self.env_verb("drop", want=3)
        self.assertIn("no answer", said)
        self.assertIn("if its cloud project itself is gone, set the host's state to \"dropped\" in %s by hand" % self.ledger, said)
        self.assertEqual(len(self.made()), 6)
        self.knobs(cloud_silent=False, no_drops=False)
        self.over("2")
        self.knobs(no_drops=ONE)
        said = self.env_verb("drop", want=1)   # the second is tried all the same, and the first is no stranger's
        self.assertIn("FAIL  qz-env-1: ", said)
        self.assertIn("dropped qz-env-2; ", said)
        self.assertNotIn("this ledger did not make it", said)
        self.assertEqual((self.knobs()["instances"], len(self.made())), ({ONE: "RUNNING"}, 6))
        self.knobs(no_drops=False)
        self.key("regatta/secrets/shakedown-env.env", "PROJECT_KEY=" + KEY)   # the organization's token is gone
        self.assertIn("dropped qz-env-1; ", self.env_verb("drop", want=3))
        self.assertEqual((self.knobs()["instances"], len(self.made())), ({}, 6))
        self.key("regatta/secrets/shakedown-env.env", "GH_TOKEN=org-tok\nPROJECT_KEY=" + KEY)
        self.env_verb("drop")
        self.assertEqual(self.made(), [])

    def test_a_drop_lets_the_hosts_go_before_it_asks_whose_the_repositories_are(self):
        self.built()
        self.over()
        registry = self.cfg / "wharf/repos.json"
        held = registry.read_text()
        self.key("wharf/repos.json", "{")
        self.assertIn("registry does not read", self.env_verb("drop", want=3))
        self.assertEqual((self.knobs()["instances"], len(self.made())), ({}, 6))
        self.key("wharf/repos.json", held)
        self.env_verb("drop")
        self.assertEqual(self.made(), [])

    def test_a_project_gone_for_good_is_let_go_by_hand(self):
        self.built()
        self.over()
        self.key("shakedown/env-project", "qz-env-other")
        self.knobs(cloud_silent="qz-env-project")   # its key signs in for the other one now
        said = self.env_verb("drop", want=3)
        self.assertIn("a host stands in qz-env-project, and shakedown/env-project-secret signs in for shakedown/env-project, now "
                      "qz-env-other: to read or drop it, set both back", said)
        led = self.held()
        led["hosts"][ONE]["state"] = "dropped"   # as the line says
        self.ledger.write_text(json.dumps(led))
        self.env_verb("drop")
        self.assertEqual(self.made(), [])

    def test_a_build_that_asks_for_no_host_lets_go_of_one_never_brought_up(self):
        self.built()
        self.knobs(cut_launch=ONE)
        self.over(want=3)
        said = self.over("0")
        self.assertIn("dropped qz-env-1; its sign-in disk, if one was made, is kept", said)
        self.assertIn("ok    2 hosts     0 stand", said)
        self.assertEqual((self.knobs()["instances"], self.held()["hosts"][ONE]["state"]), ({}, "dropped"))
        self.assertNotIn("2 hosts", self.over("0"))   # none left: the namespace alone
        self.over()
        self.assertIn("ok    2 hosts     1 stand", self.over("0"))   # one that is up stays, and is read

    def test_a_second_host_that_failed_is_let_go_and_two_projects_are_read(self):
        self.built()
        self.knobs(cut_launch="qz-env-2")
        self.over("2", want=3)
        gone = "dropped qz-env-2; its sign-in disk, if one was made, is kept: qz-env-2-signins in qz-env-project, us-central1-a"
        self.assertIn(gone, self.over("1"))   # one is enough after all
        self.assertEqual({n: r["state"] for n, r in self.held()["hosts"].items()}, {ONE: "up", "qz-env-2": "dropped"})
        self.assertIn("would keep qz-env-2's sign-in disk, if one was made: qz-env-2-signins in qz-env-project", self.env_verb("drop", "--dry-run"))
        self.key("shakedown/env-project", "qz-env-other")
        self.knobs(up_fails="clone vault: missing", up_fails_on="qz-env-2")
        self.over("2", want=1)   # launched, never brought up
        self.assertEqual((self.knobs()["where"]["qz-env-2"], self.held()["hosts"]["qz-env-2"]["state"]), ("qz-env-other", "made"))
        said = self.over("1")
        self.assertIn(gone + "; qz-env-2-signins in qz-env-other, us-central1-a", said)
        self.assertIn("ok    2 hosts     1 stand", said)
        self.knobs(up_fails="")
        self.over("2")
        self.assertEqual(sorted(self.knobs()["instances"]), [ONE, "qz-env-2"])
        self.over("1")   # one that is up stays
        self.assertEqual(sorted(self.knobs()["instances"]), [ONE, "qz-env-2"])
        self.knobs(ssh_silent="qz-env-2")
        self.assertIn("FAIL  4 logins    qz-env-2: node preparation: ssh", self.over("1", want=3))
        self.knobs(ssh_silent="", instances={ONE: "RUNNING", "qz-env-2": "TERMINATED"})
        self.assertIn("FAIL  2 hosts     qz-env-2 is TERMINATED", self.over("1", want=3))   # said by name, as for one asked for
        self.knobs(instances={ONE: "RUNNING"}, guests={ONE: self.knobs()["guests"][ONE]})   # deleted by hand
        self.over("1")
        self.assertIn("kept  qz-env-2's sign-in disk, if one was made: qz-env-2-signins in qz-env-project", self.env_verb("drop"))
        self.assertEqual(self.knobs()["instances"], {})

    def test_a_changed_cloud_setting_is_named_for_a_host_that_stands(self):
        self.built()
        self.assertNotIn("keeps the cloud settings", self.over("2") + self.over("2"))
        launched = self.held()["hosts"][ONE]["cloud"]
        self.key("shakedown/env-machine", "n2-standard-2")
        said = self.over("1")   # a warning: the build goes on, and the second host, kept though not asked for, is named too
        for name in (ONE, "qz-env-2"):
            self.assertIn("%s keeps the cloud settings it was launched with: shakedown/env-machine is n2-standard-2, the host has "
                          "e2-standard-4. Set it back, or delete the instance and build, or `env drop`\n" % name, said)
        self.assertIn("ok    2 hosts     2 stand", said)
        self.key("shakedown/env-boot", "80GB")
        self.key("shakedown/env-zone", "europe-west1-b")
        self.key("shakedown/env-controller", "198.51.100.10/32")
        self.knobs(ssh_silent=ONE)   # as the old firewall rule makes it for a controller that moved
        said = self.over("1", want=3)
        self.assertLess(said.index("shakedown/env-controller is 198.51.100.10/32, the host has 198.51.100.9/32; shakedown/env-zone is "
                                   "europe-west1-b, the host has us-central1-a; shakedown/env-machine is n2-standard-2, the host has "
                                   "e2-standard-4; shakedown/env-boot is 80GB, the host has 50GB. Set them back, or delete the instance "
                                   "and build, or `env drop`. Its sign-in disk qz-env-1-signins stays in us-central1-a either way, and "
                                   "this host is not made in europe-west1-b while it does: where no sign-in on it is wanted, delete "
                                   "that by hand too\n"),
                        said.index("FAIL  4 logins    qz-env-1: "))
        self.assertEqual((self.held()["hosts"][ONE]["cloud"], sorted(self.knobs()["instances"])), (launched, [ONE, "qz-env-2"]))
        said = self.over("0", want=3)   # its verdict asks the hosts too
        self.assertLess(said.index("shakedown/env-controller is 198.51.100.10/32"), said.index("FAIL  7 verdict"))
        self.key("shakedown/env-controller", "")   # asked for none, a build needs no cloud key set
        self.key("shakedown/env-project", "qz-env-other")   # which holds no disk of that name
        said = self.over("0", want=3)
        self.assertIn("keeps the cloud settings it was launched with: shakedown/env-project is qz-env-other, ", said)
        self.assertNotIn("stays in us-central1-a either way", said)
        self.key("shakedown/env-project", "qz-env-project")
        for key, text in (("controller", "198.51.100.9/32"), ("zone", "us-central1-a"), ("machine", "e2-standard-4")):   # set back
            self.key("shakedown/env-" + key, text)
        self.knobs(ssh_silent="", instances={"qz-env-2": "RUNNING"})   # the way out the line names: deleted by hand
        said = self.over("1")
        self.assertNotIn("qz-env-1 keeps", said)
        self.assertEqual((self.held()["hosts"][ONE]["cloud"]["gcp-boot"], self.knobs()["instances"][ONE]), ("80GB", "RUNNING"))

    def test_a_namesake_in_another_zone_is_not_the_ledgers_host(self):
        self.built()
        self.over()
        self.knobs(by_hand=[[ONE, "europe-west1-b", "TERMINATED"]])
        self.assertIn("ok    2 hosts     1 stand", self.over())   # the build, then its verdict's row
        said = self.env_verb("drop")
        self.assertIn("dropped qz-env-1; ", said)
        self.assertIn("left  qz-env-1 stands in the project and this ledger did not make it", said)
        self.assertEqual((self.knobs()["instances"], self.made()), ({}, []))

    def test_a_launch_no_ssh_reached_names_the_controllers_address(self):
        self.built()
        self.knobs(no_ssh_yet=ONE)
        said = self.over(want=1)
        self.assertIn("did not answer within 300 s", said)
        self.assertIn("lets in shakedown/env-controller alone, 198.51.100.9/32 at this launch", said)

    def test_a_refused_launch_keeps_its_reason_when_the_provider_falls_silent(self):
        self.built()
        self.knobs(quota=ONE)
        said = self.over(want=3)
        self.assertIn("Quota 'CPUS' exceeded", said)
        self.assertIn("no answer", said)

    def test_a_state_folder_no_host_is_reached_from_is_refused_first(self):
        self.state = self.state.parent / "my st"
        self.assertIn("my st holds ' ', and no host is reached or dropped from such a path", self.over(want=2))
        self.assertEqual((self.state.exists(), self.made()), (False, []))

    def test_the_bill_prices_no_machine_it_holds_no_price_for(self):
        self.assertIn("a day standing", self.env_verb("build", "--dry-run"))
        self.key("shakedown/env-machine", "n2-standard-32")
        said = self.env_verb("build", "--dry-run")
        self.assertIn("a price is kept for e2-standard-4 alone, and shakedown/env-machine is n2-standard-32", said)
        self.assertNotIn("a day standing", said)

    def test_a_drop_without_the_projects_key_names_the_way_past_a_project_that_is_gone(self):
        self.built()
        self.over()
        self.key("regatta/secrets/shakedown-env.env", "GH_TOKEN=org-tok")
        self.assertIn('if its cloud project itself is gone, set the host\'s state to "dropped" in ', self.env_verb("drop", want=3))
        self.assertEqual((self.knobs()["instances"], len(self.made())), ({ONE: "RUNNING"}, 6))

    def test_a_drop_that_leaves_its_guest_standing_lets_nothing_go(self):
        self.built()
        self.knobs(cut_launch="qz-env-2")
        self.over("2", want=3)
        self.knobs(drops_nothing=True)
        self.assertIn("qz-env-2 still stands after its drop", self.over("1", want=3))
        self.assertEqual(self.held()["hosts"]["qz-env-2"]["state"], "making")

    def test_a_dry_run_prints_the_ceiling_a_run_takes(self):
        self.built()
        self.over()
        for keys, said in (({}, "$30.00"), ({"shakedown/night-max": "4"}, "$4.00"), ({"shakedown/env-max": "2"}, "$2.00")):
            for key, text in keys.items():
                self.key(key, text)
            self.assertIn("night_max=" + said, self.run_env("--dry-run"))
        self.assertIn("night_max=$1.00", self.run_env("--dry-run", "--night-max", "1"))
        import shakedown_runner as R
        target = R.load_target("env")
        ledger = mock.Mock(data=json.loads(self.ledger.read_text()))
        args = mock.Mock(node=None, keep=False, reuse=False, night_max=None, tree=None)
        with mock.patch.object(target.B, "standing", return_value=ledger):
            target.first_host(args, self.state, mock.Mock(Refused=ValueError, **{"read_positive_float.return_value": None}))
        self.assertEqual(args.night_max, 30)   # the run's own road, with neither key set

    def test_a_token_renewed_in_the_vault_reaches_a_host_that_is_up(self):
        self.built()
        self.over()
        world = self.knobs()
        world["guests"][ONE]["GH_TOKEN"] = "an older one"
        self.knobs(**world)
        self.over()
        self.assertEqual(self.knobs()["guests"][ONE]["GH_TOKEN"], hashlib.sha256(b"org-tok").hexdigest())

    def test_a_gcloud_that_is_absent_slow_or_partial_is_no_answer(self):
        hosts = H.Hosts(mock.Mock(**{"read_config_key.return_value": "qz-env-project"}), mock.Mock(base=self.state / "env", data={}), None)
        partial = subprocess.CompletedProcess([], 0, "[]", "WARNING: Some requests did not succeed.")
        for got in (FileNotFoundError(), subprocess.TimeoutExpired("gcloud", 1), partial):
            with mock.patch.object(H.subprocess, "run", side_effect=[got]), self.assertRaises(H.R.Transport):
                hosts.instances("qz-env-project")

    def test_logins_changed_after_the_first_build_are_refused_by_name(self):
        self.built()
        self.key("shakedown/logins", "acct-b acct-a")   # the same ones, in another order
        self.over()
        self.key("shakedown/logins", "acct-a acct-c")
        self.assertIn("the ledger holds the logins acct-a acct-b, and shakedown/logins says acct-a acct-c", self.over(want=2))

    def test_a_run_tells_a_refusal_from_a_silence_and_from_its_own_error(self):
        E = H.R.load_target("env")
        self.built()
        self.over()
        self.key("regatta/secrets/shakedown-env.env", "PROJECT_KEY=" + KEY)   # the organization's token is gone: a hand step
        self.assertIn("shakedown: env: ", self.run_env(want=3))
        ledger = self.held()
        for hosts in (2, [ONE]):
            self.ledger.write_text(json.dumps({**ledger, "hosts": hosts}))
            said = self.run_env("--dry-run", want=2)
            self.assertIn("the ledger's hosts do not read as this version writes them", said)
            self.assertNotIn("Traceback", said)

        class Refused(Exception):
            pass
        cli = mock.Mock(Refused=Refused)
        broken = UnicodeEncodeError("latin-1", "\u2014", 0, 1, "no such character")
        with mock.patch.multiple(E, first_host=mock.Mock(), run_locked=mock.Mock(side_effect=broken)):
            with self.assertRaises(UnicodeEncodeError):
                E.run(None, [], self.state, cli)
            with B.locked(self.state), self.assertRaises(Refused):
                E.run(None, [], self.state, cli)

    def test_no_token_goes_to_a_host_nothing_vouches_for(self):
        self.built()
        self.knobs(unpinned=True)
        self.assertIn("no host key pinned", self.over(want=3))
        self.assertEqual(self.knobs()["guests"], {ONE: {}})

    def test_what_a_host_needs_is_asked_before_anything_is_made(self):
        for key, text, said, want in (
                ("shakedown/env-controller", "", "shakedown/env-controller is unset", 3),
                ("shakedown/env-controller", "198.51.100.0/24", "does not read as a gcp-controller", 2),
                ("shakedown/env-controller", "127.0.0.1/32", "must be this machine's public IPv4 address", 2),
                ("shakedown/env-controller", "999.1.1.1/32", "must be this machine's public IPv4 address", 2),
                ("shakedown/logins", "acct-a acct-c", "acct-c must name one enabled", 3),
                ("lighthouse/accounts.json", "[]", "step 5: a login the ledger names", 3),
                ("lighthouse/accounts.json", '{"accounts": ["acct-a"]}', "step 5: a login the ledger names", 3),
                ("wharf-runs/nodes/prod/gcp-project", "qz-env-project", "the project of production's node prod", 2),
                ("wharf-runs/nodes/prod/gcp-project", "\ufeff\nqz-env-project\nnever touch\n", "the project of production's node prod", 2),
                ("regatta/secrets/shakedown-env.env", "GH_TOKEN=org-tok\nPROJECT_KEY=eyJhIjoxfQ==", "holds no service account key", 3)):
            path = self.cfg / key
            old = path.read_text() if path.exists() else None
            self.key(key, text)
            self.assertIn(said, self.over(want=want), key)
            path.write_text(old) if old is not None else path.unlink()
            self.ledger.unlink(missing_ok=True)
        self.key("wharf-runs/gcp-nodes/nodes", "prod")
        for key in ("wharf-runs/gcp-nodes/project", "wharf-runs/gcp-state/project"):
            self.key(key, "qz-env-project")
            self.assertIn("the project of production's build nodes (%s)" % key, self.over(want=2))
            (self.cfg / key).unlink()
            self.ledger.unlink(missing_ok=True)
        (self.cfg / "wharf-runs/gcp-nodes/nodes").unlink()
        self.key("shakedown/env-node", "7up")
        self.assertIn("name starts with a letter", self.over(want=2))
        self.assertFalse(self.ledger.exists())
        self.assertEqual((self.made(), self.asked("yard_node")), ([], []))
        self.assertIn("read there", self.env_verb("check", "--owed", want=3))   # step 3 alone is owed: pages want it
        steps = json.loads(self.env_verb("check", "--owed", "--json", want=3))
        self.assertEqual([s["state"] for s in steps], ["ok", "ok", "owed", "ok", "owed", "host"])

    def test_a_hosts_rows_are_red_by_what_it_answers_and_blocked_by_silence(self):
        self.built()
        self.over()
        for read, surface, why in ((dict(check=1), "the config dir on every host", "regatta check exits 1"),
                                   (dict(host="other"), "the config dir on every host", "its host row is other"),
                                   (dict(credentials={"GH_TOKEN": "x"}), "secrets", "other credentials"),
                                   (dict(vault=True), "secrets", "other credentials"),
                                   (dict(queue="git@example:qz-prod/queue"), "the dispatch host and the ops host", "its queue's home is"),
                                   (dict(tidy="inactive"), "the tidy pass", "yard-tidy.timer is inactive"),
                                   (dict(repositories=["qz-env/skiff", "qz-prod/framework"]), "the tidy pass", "it works on qz-prod/framework"),
                                   (dict(repositories=["qz-prod/framework"], unread={"repositories": "TimeoutExpired"}), "the tidy pass", "it works on"),
                                   (dict(repositories=[]), "the tidy pass", "it names no repository")):
            self.knobs(read=read)
            rows = {r["what"]: (r["verdict"], r["got"]) for r in self.rows_read(1)}
            self.assertEqual(rows[surface][0], "red", read)
            self.assertIn(why, rows[surface][1])
        for key, value, surface in (("check", None, "the config dir on every host"), ("queue", "no answer (TimeoutExpired)", "the dispatch host and the ops host"),
                                    ("tidy", "no answer (TimeoutExpired)", "the tidy pass"), ("repositories", [], "the tidy pass")):
            self.knobs(read={key: value, "unread": {key: "TimeoutExpired"}})   # one command cut: its own row alone, never red
            self.assertEqual({r["what"]: r["got"] for r in self.rows_read(3) if r["verdict"] != "green" and r["group"] == "twin"},
                             {surface: "qz-env-1: its %s did not answer (TimeoutExpired)" % key})
        self.knobs(read=dict(builders={v: [None, "no answer (TimeoutExpired)"] for v in H.VENDORS}, unread={"builders": "TimeoutExpired"}))
        self.assertEqual([r["verdict"] for r in self.rows_read(0) if r["group"] == "host"], ["owed", "owed"])
        world = self.knobs(read={})
        world["guests"][ONE]["logins"]["qz-env-login-2"] = "drifted"
        self.knobs(**world)
        self.assertEqual({r["what"] for r in self.rows_read(1) if r["verdict"] == "red"}, {"Claude logins"})
        self.over()   # the logins phase delivers it again
        self.knobs(ssh_silent=ONE)
        self.assertEqual({r["what"] for r in self.rows_read(3) if r["verdict"] == "blocked"}, self.surfaces() - {"yard nodes"})

    def test_a_red_host_is_named_past_one_that_does_not_answer(self):
        self.built()
        self.over()
        self.key("shakedown/env-project", "qz-env-other")
        self.over("2")
        world = self.knobs(ssh_silent=ONE)
        world["guests"]["qz-env-2"]["logins"]["qz-env-login-2"] = "drifted"
        self.knobs(**world)
        rows = {r["what"]: (r["verdict"], r["got"]) for r in self.rows_read(1)}
        self.assertEqual(rows["Claude logins"], ("red", "qz-env-2: the sign-in for qz-env-login-2 is not as delivered"))
        self.over("2", want=3)   # the logins phase stops at the silent one, by name
        self.knobs(ssh_silent="")
        self.over("2")
        self.knobs(ssh_silent=ONE, cloud_silent="qz-env-project", instances={ONE: "RUNNING", "qz-env-2": "TERMINATED"})
        rows = {r["what"]: (r["verdict"], r["got"]) for r in self.rows_read(1)}
        self.assertEqual(rows["yard nodes"], ("red", "qz-env-2: it is TERMINATED"))
        self.assertEqual(rows["Claude logins"][0], "blocked")
        self.assertIn("qz-env-1: node preparation: ssh", rows["Claude logins"][1])
        self.knobs(instances={ONE: "RUNNING", "qz-env-2": "RUNNING"})
        rows = {r["what"]: (r["verdict"], r["got"]) for r in self.rows_read(3)}
        self.assertEqual(rows["yard nodes"][0], "blocked")
        self.assertIn("qz-env-1: gcloud compute: ", rows["yard nodes"][1])

    def rows_read(self, want):
        r = subprocess.run([sys.executable, str(self.ctl / "modules/shakedown/bin/shakedown"), "env", "check", "--json",
                            "--state-dir", str(self.state)], env=self.env, capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, want, r.stdout + r.stderr)
        return json.loads(r.stdout)

    def surfaces(self):
        """The surface map's rows this step makes."""
        path = ROOT / "docs/test-env-environment-2026-12-05/fixtures/surfaces-map.csv"
        if not path.exists():
            self.skipTest("private surface map is absent on the twin")
        with path.open() as stream:
            return {r["production's surface"] for r in csv.DictReader(stream) if r["from step"] == "S32"}

    def test_the_hosts_names(self):
        def names(node, count):
            return H.names(dict(spec=dict(node=node)), count)
        self.assertEqual(names("qz-env-1-agent", 3), [ONE, "qz-env-2", "qz-env-3"])
        self.assertEqual(names("deck-agent", 2), ["deck", "deck-2"])
        self.assertEqual(names("qz-env-1", 0), [])
        for node in ("qz-env-1", "7up-1-agent"):   # an overlay S21 rendered; a name no cloud host may have
            with self.assertRaises(ValueError):
                names(node, 1)
        for text in ("qz-env-1-agent", "qz-env-1-agent-codex", "qz-env-2:al"):
            self.assertEqual(B.naming([text], ORG, ONE, "qz-env-2"), [text])

    def test_what_a_host_answers_holds_no_credential(self):
        home = self.state.parent / "guest"
        cfg, core = home / ".config/regatta", home / "projects/regatta"
        for path, text in {cfg / "regatta/.env": "GH_TOKEN=org-tok\n", cfg / "home": str(core) + "\n", cfg / "wharf-runs/host": "x-agent\n",
                           cfg / "wharf-runs/queue-repo": "qz-env/logbook\n",
                           cfg / "wharf/repos.json": json.dumps({"repos": {"skiff": {"github": "qz-env/skiff"}}}),
                           core / "modules/regatta/bin/regatta": "#!/bin/sh\nexit 1\n",
                           core / "modules/wharf-runs/bin/dispatch-queue": "#!/bin/sh\necho \"home $GH_TOKEN\" | cut -c1-6\necho a warning >&2\n",
                           core / "modules/wharf-runs/bin/builder-host": "#!/bin/sh\necho ok\nprintf '\\377\\n'\necho FAIL no clone\necho end\nexit 1\n"}.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
            path.chmod(0o755)
        TB.git("init", "-q", str(core))
        TB.git("remote", "add", "origin", "https://github.com/qz-prod/framework.git", cwd=core)
        r = subprocess.run([sys.executable, "-c", H.READ], input=json.dumps(dict(vendors=["codex"])), env=dict(self.env, HOME=str(home)),
                           capture_output=True, text=True, timeout=60)
        got = json.loads(r.stdout)
        self.assertNotIn("org-tok", r.stdout + r.stderr)
        self.assertEqual(got["credentials"], {"GH_TOKEN": hashlib.sha256(b"org-tok").hexdigest()})
        self.assertEqual((got["host"], got["check"], got["queue"], got["vault"]), ("x-agent", 1, "home o", False))
        self.assertEqual(got["builders"], {"codex": [1, "FAIL no clone"]})
        (core / "modules/wharf-runs/bin/builder-host").unlink()   # one tool absent costs its own answer alone
        r = subprocess.run([sys.executable, "-c", H.READ], input=json.dumps(dict(vendors=["codex"])), env=dict(self.env, HOME=str(home)),
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(json.loads(r.stdout), {**got, "builders": {"codex": [127, "FileNotFoundError"]}})
        self.assertEqual((got["repositories"], got["unread"]), (["qz-env/logbook", "qz-env/skiff", "qz-prod/framework"], {}))
        for tool in ("regatta/bin/regatta", "wharf-runs/bin/dispatch-queue"):   # one that hangs, one that cannot start
            (core / "modules" / tool).write_text("#!/bin/sh\nexec sleep 30\n")
        (core / "modules/wharf-runs/bin/dispatch-queue").chmod(0o644)
        self.assertEqual(H.READ.count("timeout=300"), 1)
        r = subprocess.run([sys.executable, "-c", H.READ.replace("timeout=300", "timeout=3")], input=json.dumps(dict(vendors=[])),
                           env=dict(self.env, HOME=str(home)), capture_output=True, text=True, timeout=60)
        cut = json.loads(r.stdout)
        self.assertEqual((cut["check"], cut["unread"]), (None, {"check": "TimeoutExpired", "queue": "PermissionError"}))

    def test_the_real_yard_node_takes_the_folder(self):
        """`add --role` and a dry `launch` of the real tool over the config dir this writes; the dry run calls no provider."""
        real = ROOT / "modules/wharf-runs/bin/yard-node"
        if not real.is_file():
            self.skipTest("wharf-runs is absent on the twin")
        denied = next(x for x in real.read_text(encoding="utf-8").splitlines() if x.startswith("R18_DENY_V4 = "))
        for text in json.loads("[" + denied.split("(", 1)[1].rstrip(")") + "]"):   # what the launch refuses is refused here first
            self.assertFalse(H.public(text.split("/")[0] + "/32"), text)
        self.assertTrue(H.public("8.8.8.8/32") and H.public("198.51.100.9/32"))
        base = self.state / "env"
        data = dict(org=ORG, spec=dict(node="qz-env-1-agent"), logins={"qz-env-login-1": "acct-a", "qz-env-login-2": "acct-b"}, hosts={
            ONE: dict(state="making", cloud={"gcp-project": "qz-env-project", "gcp-controller": "198.51.100.9/32", "gcp-zone": "us-central1-a",
                                             "gcp-machine": "e2-standard-4", "gcp-boot": "50GB"})})
        cli = mock.Mock(**{"module_root.return_value": ROOT / "modules/shakedown", "find_yard_node.return_value": str(real)})
        hosts = H.Hosts(cli, mock.Mock(base=base, data=data), None)
        with mock.patch.dict(os.environ, self.env, clear=True), contextlib.redirect_stdout(io.StringIO()):
            hosts.folder(ONE)
            hosts.folder(ONE)   # whole: not made again
            said = H.Node(hosts, ONE).sh("yard-node launch --node %s --dry-run" % ONE)
            rendered = H.Node(hosts, ONE).sh("yard-node render agent --node " + ONE)
        self.assertIn("would: gcloud project qz-env-project, zone us-central1-a, qz-env-1 (e2-standard-4, 50GB)", said)
        for line in ("regatta qz-env/regatta", "overlay qz-env/overlay", "vault qz-env/vault", "skiff qz-env/skiff", "qz-env-login-2"):
            self.assertIn(line, rendered)
        self.assertNotIn("origin/regatta.git", rendered)
        self.assertEqual(self.asked("yard_node") + self.asked("gcloud"), [])


def load_tests(loader, _suite, _pattern):
    own = [n for n in loader.getTestCaseNames(HostTests) if n in vars(HostTests)]
    return unittest.TestSuite(HostTests(n) for i, n in enumerate(own) if i % PARTS_RUN == PART - 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
