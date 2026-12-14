"""Image contexts and fallback ticks: real seed bundles, offline command stand-ins, no fleet writes."""
import base64
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import pwd
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import test_garm as pools_suite

MOD, fixture = pools_suite.MOD, pools_suite.fixture

sys.path.insert(0, str(MOD / "lib"))
import garm_floor as floor  # noqa: E402
import garm_images  # noqa: E402
import shutil  # noqa: E402


class Images(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pools_suite.Garm.setUpClass()
        cls.cp = pools_suite.Garm.cp

    @classmethod
    def tearDownClass(cls):
        pools_suite.Garm.tearDownClass()

    def test_contexts_and_dry_steps(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            repo.mkdir()
            def git(*args):
                return subprocess.check_output(["git", "-C", str(repo), *args], text=True,
                                               stderr=subprocess.PIPE)
            git("init", "-q")
            (repo / "file").write_text("seed")
            git("add", "file")
            git("-c", "user.name=Suite", "-c", "user.email=suite@example.invalid", "commit", "-qm", "seed")
            git("update-ref", self.cp.SEED_REF, "HEAD")
            pools = root / "pools.json"
            doc = fixture()
            doc["pools"][2]["image"] = "projects/image-a/global/images/family/ci-runner-arm64"
            pools.write_text(json.dumps(doc))
            for name, arch in (("fixed", "aarch64"), ("slow", "x86_64"), ("rent-a", "aarch64")):
                out = root / name
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(self.cp.main([str(repo), "--garm", "image", name, "--pools", str(pools),
                                                   "--out", str(out), "--dry-run"]), 0)
                    self.assertEqual(self.cp.garm_cmd(str(repo), "image", str(pools), str(out), name, True), 0)
                    self.assertFalse(out.exists())
                    self.assertEqual(self.cp.garm_cmd(str(repo), "image", str(pools), str(out), name, False), 0)
                self.assertEqual(json.loads((out / "metadata.yaml").read_text())["architecture"], arch)
                for script in ("image.sh", "prepare.sh", "packages.sh", "entry.sh"):
                    subprocess.run(["bash", "-n", str(out / script)], check=True)
                plan = subprocess.check_output(["bash", str(out / "image.sh")], text=True)
                self.assertIn("plan: verify runner", plan)
                refused = subprocess.run(["bash", str(out / "image.sh"), "--apply"],
                                         env=dict(os.environ, CLAUDE_UNATTENDED="1"), capture_output=True)
                self.assertEqual(refused.returncode, 2)
                self.assertEqual((out / "seed.tip").read_text().strip(), git("rev-parse", "HEAD").strip())
                self.assertIn("OnBootSec=75min", (out / "garm-poweroff.timer").read_text())
                # Incus renders these with pongo2, whose strings take no escape but \" and \\.
                for tpl in (out / "templates").iterdir():
                    self.assertNotRegex(tpl.read_text(), r'\\[^"\\]', tpl.name)
                seed = json.loads((out / "metadata.yaml").read_text())["templates"]
                self.assertEqual(seed["/var/lib/cloud/seed/nocloud-net/user-data"]["properties"]["default"],
                                 "#cloud-config\n{}\n")
                prepare = (out / "prepare.sh").read_text()
                self.assertLess(prepare.index("rm -rf /opt/garm-runner"), prepare.index("tar -xf cache.tar"))
                self.assertIn("systemctl enable garm-poweroff.timer", (out / "prepare.sh").read_text())
                specs = json.loads((out / "extra-specs.json").read_text())
                self.assertTrue(specs["disable_updates"])
                self.assertEqual(base64.b64decode(specs["runner_install_template"]),
                                 (out / "runner-install.sh.tmpl").read_bytes())
                # Only a GCE bake reads the builder's values; systemd fails a unit whose file is missing.
                unit = (out / ("image-rebuild-%s.service" % name)).read_text()
                self.assertEqual("EnvironmentFile=/etc/garm-images.env" in unit, name == "rent-a")
                self.bake_with_stubs(out, "aarch64" if arch == "aarch64" else "x86_64", root)
            # A pool whose Incus provider runs virtual machines gets no container bake.
            host = doc["pools"][0]["host"]
            doc["providers"][doc["hosts"][host]["provider"]]["instance_type"] = "virtual-machine"
            pools.write_text(json.dumps(doc))
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertNotEqual(self.cp.main([str(repo), "--garm", "image", "fixed", "--pools", str(pools),
                                                  "--out", str(root / "vm"), "--dry-run"]), 0)

    def bake_with_stubs(self, out, arch, root):
        stubs = root / "bin"
        stubs.mkdir(exist_ok=True)
        script = '''#!/bin/bash
set -eu
printf '%s %s\\n' "${0##*/}" "$*" >> "$GARM_BAKE_LOG"
case ${0##*/} in
  uname) echo "$GARM_BAKE_ARCH" ;;
  curl) while [ "$1" != -o ]; do shift; done; printf runner > "$2" ;;
  sha256sum) read -r digest file
    python3 -c 'import hashlib,sys; assert hashlib.sha256(open(sys.argv[2],"rb").read()).hexdigest()==sys.argv[1]' "$digest" "$file" ;;
  podman) case $1 in create) echo stub ;; export) touch rootfs.tar ;; cp) mkdir -p "$3" opt/garm-runner ;;
    run) echo /usr/local/lib/python3.12/dist-packages ;; esac ;;
  incus)
    # Refuse what the real CLI refuses: `image info` has no --format, `query` takes no --project.
    case " $* " in *' image info '*--format*|' query '*--project*) echo 'unknown flag' >&2; exit 1 ;; esac
    if [ "$1" = query ]; then
      case $* in
        *'aliases?project='*) echo '[]' ;;
        *'-X PUT'*) ;;
        *'aliases/'*-20[0-9][0-9]*) echo '{"target":"abc"}' ;;
        *) exit 1 ;;  # the pool alias does not exist yet
      esac
    fi ;;
  jq) cat >/dev/null
    case $* in *'recursion'*|*'[0-9]{14}'*) echo 'old-candidate fp-old' ;; *) echo abc ;; esac ;;
  gcloud) case $* in *'images list'*) printf 'img-3\nimg-2\nimg-1\n' ;; esac ;;
esac
'''
        for tool in ("uname", "curl", "sha256sum", "podman", "incus", "gcloud", "jq", "flock"):
            path = stubs / tool
            path.write_text(script)
            path.chmod(0o755)
        envfile = out / "image.env"
        envfile.write_text(re.sub(r"(?m)^runner_sha=.*$", "runner_sha=" + hashlib.sha256(b"runner").hexdigest(),
                                  envfile.read_text()))
        log = root / (out.name + ".calls")
        env = dict(os.environ, PATH=str(stubs) + os.pathsep + os.environ["PATH"], GARM_BAKE_ARCH=arch,
                   GARM_BAKE_LOG=str(log), GCE_BUILDER="builder", GCE_IMAGE_PROJECT="image-a", GCE_ZONE="zone-a",
                   GARM_BAKE_LOCK_DIR=str(root / "locks"))
        for key in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED", "CODEX_THREAD_ID"):
            env.pop(key, None)
        subprocess.run(["bash", str(out / "image.sh"), "--apply"], env=env, check=True, capture_output=True)
        calls = log.read_text()
        self.assertLess(calls.index("sha256sum"), calls.index("podman build"))
        self.assertNotIn("compute instances create", calls)
        if out.name == "rent-a":
            self.assertIn("--architecture ARM64", calls)
            self.assertIn("--family ci-runner-arm64", calls)
            self.assertLess(calls.index("compute instances start"), calls.index("compute scp"))
            # One builder serves every GCE pool: each bake waits for it (blocking), then starts it.
            self.assertTrue((root / "locks" / "builder-builder.lock").exists())
            self.assertLess(calls.index("flock 8\n"), calls.index("compute instances start"))
            self.assertIn("cache.tar site.tar prepare.sh", calls)
            # The builder's host keys change at each start (cloud-init clean): never pinned, waited for.
            self.assertLess(calls.index("compute ssh"), calls.index("compute scp"))
            self.assertTrue(all("--strict-host-key-checking=no" in line for line in calls.splitlines()
                                if "compute ssh" in line or "compute scp" in line))
            self.assertIn("podman cp stub:/usr/local/lib/python3.12/dist-packages/websockets", calls)
            self.assertIn("compute images delete img-1", calls)
            self.assertNotIn("compute images delete img-2", calls)
            self.assertIn("tar -xf site.tar -C /", (out / "prepare.sh").read_text())
        else:
            self.assertIn("incus image import", calls)
            self.assertRegex(calls, r"incus image alias create ci-runner-\w+ abc --project")
            self.assertIn("incus image alias delete old-candidate", calls)
            self.assertIn("incus image delete fp-old", calls)
        # Each week's build untags the last: the dangling runner images in root's store go.
        self.assertIn("podman image prune -f --filter label=ci-provider.runner", calls)

    @unittest.skipUnless(shutil.which("jq"), "jq absent")
    def test_incus_prune_keeps_two_and_spares_other_images(self):
        expr = re.search(r"jq -r --arg p \"\$image-\" '([^']+)'", garm_images.BUILD)[1]
        aliases = [{"name": n, "target": n.upper()} for n in (
            "ci-runner", "ci-runner-20261128000000", "ci-runner-20261205000000", "ci-runner-20261212000000",
            "ci-runner-arm64", "ci-runner-arm64-20261204000000", "ci-runner-arm64-20261211000000")]
        out = subprocess.run(["jq", "-r", "--arg", "p", "ci-runner-", expr], input=json.dumps(aliases),
                             capture_output=True, text=True, check=True).stdout
        self.assertEqual(out, "ci-runner-20261128000000 CI-RUNNER-20261128000000\n")

    def test_template_renders_as_shell_and_revokes_before_start(self):
        raw = (MOD / "templates/runner/garm-install.sh.tmpl").read_text()
        raw = re.sub(r"{{ if not .UseJITConfig }}.*?{{ end }}", "", raw)
        values = dict(RunnerUsername="runner", RunnerGroup="runner", MetadataURL="https://example.invalid/meta",
                      CallbackToken="stub", FileName="runner.tar.gz", DownloadURL="https://example.invalid/runner",
                      CallbackURL="https://example.invalid/status", TempDownloadToken="", UseJITConfig="true")
        rendered = re.sub(r"{{ \.(\w+) }}", lambda m: values[m[1]], raw)
        subprocess.run(["bash", "-n"], input=rendered, text=True, check=True)
        self.assertNotIn("{{", rendered)
        self.assertLess(rendered.index('exec sudo -n /bin/bash "$0"'), rendered.index('cp -a /opt/garm-runner'))
        self.assertLess(rendered.index("rm -f /etc/sudoers"), rendered.index("systemctl start"))
        self.assertIn('cp -a /opt/garm-runner/. "$dir/"', rendered)
        self.assertIn('systemd/unit-file?runAsUser=$user', rendered)
        self.assertIn("ExecStopPost=+/usr/bin/systemctl --no-block poweroff", rendered)

    def test_template_failure_reports_failed_and_powers_off(self):
        raw = (MOD / "templates/runner/garm-install.sh.tmpl").read_text()
        values = dict(RunnerUsername="runner", RunnerGroup="runner", MetadataURL="https://example.invalid/meta",
                      CallbackToken="stub", FileName="runner.tar.gz", DownloadURL="https://example.invalid/runner",
                      CallbackURL="https://example.invalid/cb/status", TempDownloadToken="", UseJITConfig="true")
        rendered = re.sub(r"{{ \.(\w+) }}", lambda m: values[m[1]], raw)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            # Run it off the guest's paths: the runner tree in tmp, the cached archive matching.
            rendered = (rendered.replace('dir="/home/$user/actions-runner"', 'dir="%s/runner"' % tmp)
                        .replace("cp -a /opt/garm-runner/. ", "true ")
                        .replace("$(cat /opt/garm-runner-archive)", "runner.tar.gz"))
            stubs = tmp / "bin"
            stubs.mkdir()
            log = tmp / "calls"
            for name, body in (("id", 'echo 0'),
                               # The metadata fetch fails inside get(): only errtrace's ERR trap sees it.
                               ("curl", 'echo "curl $*" >> "%s"; case "$*" in *example.invalid/meta/*) exit 22;; esac' % log),
                               ("systemctl", 'echo "systemctl $*" >> "%s"' % log)):
                (stubs / name).write_text("#!/bin/bash\n%s\n" % body)
                (stubs / name).chmod(0o755)
            script = tmp / "install.sh"
            script.write_text(rendered)
            run = subprocess.run(["bash", str(script)], capture_output=True, text=True, timeout=30,
                                 env=dict(os.environ, PATH="%s:/usr/bin:/bin" % stubs), stdin=subprocess.DEVNULL)
            calls = log.read_text()
        self.assertNotEqual(run.returncode, 0)
        self.assertIn('"status":"failed"', calls)
        self.assertIn("https://example.invalid/cb/status", calls)
        self.assertIn("systemctl --no-block poweroff", calls)
        self.assertNotIn("systemctl start", calls)

    def test_template_callbacks_after_start_are_best_effort(self):
        raw = (MOD / "templates/runner/garm-install.sh.tmpl").read_text()
        values = dict(RunnerUsername="runner", RunnerGroup="runner", MetadataURL="https://example.invalid/meta",
                      CallbackToken="stub", FileName="runner.tar.gz", DownloadURL="https://example.invalid/runner",
                      CallbackURL="https://example.invalid/cb/status", TempDownloadToken="", UseJITConfig="true")
        rendered = re.sub(r"{{ \.(\w+) }}", lambda m: values[m[1]], raw)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            # Off the guest's paths: every root-only step before the start is a stand-in here.
            rendered = (rendered.replace('dir="/home/$user/actions-runner"', 'dir="%s/runner"' % tmp)
                        .replace("cp -a /opt/garm-runner/. ", "true ")
                        .replace("$(cat /opt/garm-runner-archive)", "runner.tar.gz")
                        .replace('"/etc/systemd/system/$svc"', '"%s/unit"' % tmp)
                        .replace('"/etc/systemd/system/$svc.d"', '"%s/unit.d"' % tmp)
                        .replace('"/etc/systemd/system/$svc.d/cache.conf"', '"%s/unit.d/cache.conf"' % tmp)
                        .replace("rm -f /etc/sudoers", "true /etc/sudoers"))
            (tmp / "runner" / "bin").mkdir(parents=True)
            (tmp / "runner" / "bin" / "runsvc.sh").write_text("")  # the cached runner's own
            stubs = tmp / "bin"
            stubs.mkdir()
            log = tmp / "calls"
            curl = ('echo "curl $*" >> "%s"\n'
                    'while [ $# -gt 0 ]; do [ "$1" = -o ] && { echo svc > "$2"; }; shift; done\n'
                    'case "$(tail -1 "%s")" in *cb/status*|*cb/system-info*) exit 22;; esac') % (log, log)
            for name, body in (("id", "echo 0"), ("curl", curl), ("chown", "true"), ("gpasswd", "true"),
                               ("systemctl", 'echo "systemctl $*" >> "%s"' % log)):
                (stubs / name).write_text("#!/bin/bash\n%s\n" % body)
                (stubs / name).chmod(0o755)
            script = tmp / "install.sh"
            script.write_text(rendered)
            run = subprocess.run(["bash", str(script)], capture_output=True, text=True, timeout=30,
                                 env=dict(os.environ, PATH="%s:/usr/bin:/bin" % stubs), stdin=subprocess.DEVNULL)
            calls = log.read_text()
        self.assertIn("systemctl start svc.service", calls, run.stderr)
        self.assertIn("cb/system-info", calls)
        self.assertNotIn('"status":"failed"', calls)
        self.assertNotIn("poweroff", calls.replace("ExecStopPost", ""))


class Floor(unittest.TestCase):
    def row(self, busy=False, online=False):
        return {"busy": busy, "status": "online" if online else "offline"}

    def test_threshold_counts_busy_and_recovery(self):
        runners = {"floor-%d" % i: self.row() for i in range(12)}
        state = {"seen": dict.fromkeys(runners, 900), "low_since": 700, "low": True}
        self.assertEqual(floor.decide(12, 0, 0, [], runners, state, 999, 12)[0], [])
        # One slot stays GARM's, so a recovered controller can show a new listener (capacity == max).
        self.assertEqual(len(floor.decide(12, 0, 0, [], runners, state, 1000, 12)[0]), 11)
        # Incus residents reserve physical capacity even when not listening or not running yet.
        self.assertEqual(len(floor.decide(12, 3, 7, [], runners, state, 1000, 12)[0]), 4)
        self.assertEqual(floor.decide(12, 6, 6, [], runners, state, 1000, 12)[0], [])
        runners["floor-0"] = self.row(busy=True, online=True)
        runners["floor-1"] = self.row(online=True)
        self.assertEqual(floor.decide(12, 2, 2, list(runners), runners, state, 1000, 14)[1], [])
        starts, stops, _ = floor.decide(12, 2, 2, list(runners), runners, state, 1000, 14, recovered=True)
        self.assertEqual((starts, stops), ([], ["floor-1"]))

    def test_unit_active_but_never_online_is_stopped(self):
        runners = {"floor-0": self.row(), "floor-1": self.row(online=True), "floor-2": self.row()}
        state = {"seen": {"floor-1": 990}, "low": True, "low_since": 0, "started": {"floor-2": 800}}
        # floor-0 (started long ago, never online) stops; floor-2, five minutes not yet up, waits.
        _, stops, after = floor.decide(12, 0, 0, list(runners), runners, state, 1000, 12)
        self.assertEqual(stops, ["floor-0"])
        self.assertTrue(after["low"])  # a stuck unit's stop is no recovery
        _, stops, _ = floor.decide(12, 0, 0, list(runners), runners, state, 1101, 12)
        self.assertEqual(stops, ["floor-0", "floor-2"])
        starts, _, after = floor.decide(12, 0, 0, [], runners, state, 1000, 12)
        self.assertEqual(after["started"], dict(state["started"], **dict.fromkeys(starts, 1000)))

    def test_capacity_equal_to_max_recovers(self):
        runners = {"floor-%d" % i: self.row() for i in range(12)}
        state = {"seen": dict.fromkeys(runners, 900), "low_since": 0, "low": True}
        starts, _, state = floor.decide(12, 0, 0, [], runners, state, 1000, 12)
        self.assertEqual(len(starts), 11)  # the reservation leaves limits.containers at 1
        for n in starts:
            runners[n] = self.row(online=True)
        runners["floor-0"] = self.row(busy=True, online=True)
        # GARM's new listener in its one slot proves recovery: idle units stop, none start.
        starts, stops, state = floor.decide(12, 1, 1, list(starts), runners, state, 1100, 12, recovered=True)
        self.assertEqual(starts, [])
        self.assertEqual(len(stops), 10)
        self.assertFalse(state["low"])

    def test_recovered_starts_nothing_with_every_unit_busy(self):
        runners = {"floor-%d" % i: self.row(busy=i < 4, online=i < 4) for i in range(12)}
        state = {"seen": dict.fromkeys(runners, 900), "low_since": 0, "low": True}
        starts, stops, _ = floor.decide(12, 1, 1, ["floor-%d" % i for i in range(4)], runners, state, 1000, 12,
                                        recovered=True)
        self.assertEqual((starts, stops), ([], []))

    def test_recovery_latches_for_the_outage(self):
        doc = fixture()
        doc["outside_garm"] = [{"prefix": "floor-", "pool": "fixed"}]
        units = {"floor-%d" % i: "floor-%d.service" % i for i in range(6)}
        tags = doc["pools"][0]["tags"] + ["ARM64"]
        def labelled(status, busy):
            return {"status": status, "busy": busy, "labels": [{"name": x} for x in tags]}
        guest = {"type": "container", "config": {"user.runner-pool-id": "stub"}}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pools = root / "pools.json"
            pools.write_text(json.dumps(doc))
            config = {"pool": "fixed", "pools_file": str(pools), "login": pwd.getpwuid(os.getuid()).pw_name,
                      "units": units}
            state = root / "state.json"
            state.write_text(json.dumps({"boot": "stub", "low": True, "low_mono": 0,
                                         "outage_instances": ["fixed-old"], "seen": {}}))
            runners = {n: labelled("online", True) if int(n[-1]) < 4 else labelled("offline", False) for n in units}
            instances = [dict(guest, name="fixed-old", status="Stopped")]
            calls = []
            def stub(argv):
                calls.append(argv)
                if argv[0] == "gh":
                    rows = [dict(r, name=n, id=i) for i, (n, r) in enumerate(runners.items())]
                    return json.dumps([{"total_count": len(rows), "runners": rows}])
                if argv[:2] == ["incus", "list"]:
                    return json.dumps(instances)
                if "show" in argv:
                    return "active\n" if int(argv[-3].split(".")[0][-1]) < 4 else "inactive\n"
                return ""
            with patch.object(floor, "run", side_effect=stub), patch.object(floor, "boot_id", return_value="stub"), \
                    patch.object(floor, "guarded", return_value=True), patch.object(floor, "RUNTIME_DIR", root / "p"), \
                    patch.object(floor.time, "time", return_value=10000), \
                    patch.object(floor.time, "monotonic", return_value=600), \
                    contextlib.redirect_stdout(io.StringIO()):
                # GARM's new listener shows recovery: no floor unit starts.
                runners["fixed-n1"] = labelled("online", False)
                instances.append(dict(guest, name="fixed-n1", status="Running"))
                floor.tick(config, state, True)
                self.assertFalse(any("start" in c for c in calls))
                self.assertTrue(json.loads(state.read_text())["recovered"])
                # It ran its one job and powered off before the next listens: still recovered.
                runners["fixed-n1"] = labelled("offline", False)
                instances[-1]["status"] = "Stopped"
                calls.clear()
                floor.tick(config, state, True)
                self.assertFalse(any("start" in c for c in calls))
                # GARM came back and died again: five silent minutes past its last new listener,
                # the latch is spent and the floor carries the pool again.
                calls.clear()
                with patch.object(floor.time, "monotonic", return_value=899):
                    floor.tick(config, state, True)
                self.assertFalse(any("start" in c for c in calls))
                calls.clear()
                with patch.object(floor.time, "monotonic", return_value=901):
                    floor.tick(config, state, True)
                self.assertEqual(sorted(c[-1] for c in calls if "start" in c), ["floor-4.service", "floor-5.service"])
                self.assertFalse(json.loads(state.read_text())["recovered"])

    def test_first_low_observation_starts_five_minute_period(self):
        runners = {"floor-0": self.row()}
        state = {"seen": {"floor-0": 950}, "low_since": 700, "low": False}
        starts, _, state = floor.decide(12, 0, 0, [], runners, state, 1000, 12)
        self.assertEqual(starts, [])
        self.assertEqual(floor.decide(12, 0, 0, [], runners, state, 1299, 12)[0], [])
        self.assertEqual(floor.decide(12, 0, 0, [], runners, state, 1300, 12)[0], ["floor-0"])

    def test_weekly_touch_and_only_online_resets_seen(self):
        runners = {"floor-0": self.row(), "floor-1": self.row()}
        state = {"seen": {"floor-0": 5, "floor-1": 7}}
        self.assertEqual(floor.decide(12, 12, 12, [], runners, state, floor.WEEK + 6, 14)[0], ["floor-0"])
        self.assertEqual(floor.decide(12, 12, 12, [], runners, state, floor.WEEK + 6, 12)[0], [])
        # GARM holds every slot (min_idle == max == capacity): a keepalive runs only on a quiet pool.
        self.assertEqual(floor.decide(12, 12, 12, [], runners, state, floor.WEEK + 6, 12, quiet=True)[0],
                         ["floor-0"])
        self.assertEqual(floor.decide(12, 4, 12, [], runners, state, floor.WEEK + 6, 12, quiet=True)[0], [])
        runners["floor-0"] = self.row(online=True)
        starts, stops, after = floor.decide(12, 12, 12, ["floor-0"], runners, state, floor.WEEK + 8, 14)
        self.assertEqual((starts, stops), ([], ["floor-0"]))
        self.assertEqual(after["seen"]["floor-0"], floor.WEEK + 8)

    def test_incus_and_systemd_reservation_before_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc = fixture()
            doc["outside_garm"] = [{"prefix": "floor-", "pool": "fixed"}]
            pools = root / "pools.json"
            pools.write_text(json.dumps(doc))
            config = {"pool": "fixed", "pools_file": str(pools), "login": pwd.getpwuid(os.getuid()).pw_name,
                      "units": {"floor-0": "floor-0.service", "floor-1": "floor-1.service"}}
            state = root / "state.json"
            state.write_text(json.dumps({"boot": "stub", "low_mono": 0, "low": True,
                                         "seen": {"floor-0": 950, "floor-1": 950}}))
            calls = []
            instances = []
            pages = [{"total_count": 2, "runners": [dict(self.row(), name=n, id=i,
                       labels=[{"name": t} for t in doc["pools"][0]["tags"] + ["ARM64"]])
                       for i, n in enumerate(config["units"])]}]
            def stub(argv):
                calls.append(argv)
                if argv[0] == "gh":
                    return json.dumps(pages)
                if argv[:2] == ["incus", "list"]:
                    return json.dumps(instances)
                if "show" in argv:
                    return "inactive\n"
                return ""
            with patch.object(floor, "run", side_effect=stub), patch.object(floor, "boot_id", return_value="stub"), \
                    patch.object(floor, "guarded", return_value=True), patch.object(floor, "RUNTIME_DIR", root / "permits"), \
                    patch.object(floor.time, "time", return_value=1000), patch.object(floor.time, "monotonic", return_value=300), \
                    contextlib.redirect_stdout(io.StringIO()):
                floor.tick(config, state, True)
                mutations = [c for c in calls if "start" in c or c[:3] == ["incus", "project", "set"]]
                self.assertEqual(mutations[0][-1], "limits.containers=12")  # 14 physical cores minus two floor units
                self.assertEqual(len(mutations), 3)
                self.assertTrue(all((floor.RUNTIME_DIR / u).exists() for u in config["units"].values()))
                calls.clear()
                def quota_refused(argv):
                    if argv[:3] == ["incus", "project", "set"]:
                        calls.append(argv)
                        raise subprocess.CalledProcessError(1, argv)
                    return stub(argv)
                with patch.object(floor, "run", side_effect=quota_refused):
                    with self.assertRaises(subprocess.CalledProcessError):
                        floor.tick(config, state, True)
                self.assertFalse(any("start" in c for c in calls))
                self.assertEqual(list(floor.RUNTIME_DIR.iterdir()), [])
                garm_guest = {"type": "container", "config": {"user.runner-pool-id": "stub"}, "status": "Stopped"}
                instances.append(dict(garm_guest, name="fixed-done", created_at="1970-01-01T00:00:00.5Z"))
                # One GARM may have just created and not yet started, and one of unknown age: never reaped.
                instances.append(dict(garm_guest, name="fixed-new", created_at="1970-01-01T00:15:00Z"))
                instances.append(dict(garm_guest, name="fixed-unknown"))
                calls.clear()
                before = state.read_text()
                floor.tick(config, state)
                self.assertEqual(state.read_text(), before)
                self.assertFalse(any("start" in c or "delete" in c or "set" in c for c in calls))
                calls.clear()
                floor.tick(config, state, True)
                moves = [c for c in calls if c[:2] == ["incus", "delete"] or "start" in c or "set" in c]
                self.assertEqual(moves[0], ["incus", "delete", "local:fixed-done", "--project", "ci"])
                self.assertNotIn("--force", moves[0])
                self.assertEqual([c for c in calls if c[:2] == ["incus", "delete"]], moves[:1])
                # A guest Incus will not delete stays a resident: the reservation and starts go on.
                def delete_refused(argv):
                    if argv[:2] == ["incus", "delete"]:
                        calls.append(argv)
                        raise subprocess.CalledProcessError(1, argv)
                    return stub(argv)
                calls.clear()
                with patch.object(floor, "run", side_effect=delete_refused), \
                        contextlib.redirect_stderr(io.StringIO()) as err:
                    floor.tick(config, state, True)
                self.assertIn("kept fixed-done", err.getvalue())
                self.assertTrue(any(c[:3] == ["incus", "project", "set"] for c in calls))
                self.assertTrue(any("start" in c for c in calls))
                # A gap of failed ticks after a pool that was not low is no outage: nothing is reaped.
                state.write_text(json.dumps(dict(json.loads(state.read_text()), low=False, low_mono=0)))
                calls.clear()
                floor.tick(config, state, True)
                self.assertFalse(any(c[:2] == ["incus", "delete"] for c in calls))
                # GitHub's read-only labels stay once the architecture tags leave the pools file (S9 move 7).
                doc["pools"][0]["arch_tags"] = None
                pools.write_text(json.dumps(doc))
                for r in pages[0]["runners"]:
                    r["labels"] = [{"name": t, "type": "custom"} for t in doc["pools"][0]["tags"]] + [
                        {"name": t, "type": "read-only"} for t in ("self-hosted", "Linux", "ARM64")]
                floor.tick(config, state)
                # A drifting registration loses its start alone; the tick still plans the rest.
                pages[0]["runners"][0]["labels"].append({"name": "stray", "type": "custom"})
                plan = io.StringIO()
                with contextlib.redirect_stdout(plan):
                    floor.tick(config, state)
                plan = json.loads(plan.getvalue())
                self.assertEqual(plan["refused"], ["floor-0"])
                self.assertNotIn("floor-0", plan["starts"])
                pages[0]["runners"][0]["labels"].pop()
                calls.clear()
                pages[0]["total_count"] = 3
                with self.assertRaisesRegex(ValueError, "partial"):
                    floor.tick(config, state, True)
                self.assertFalse(any("start" in c or "set" in c for c in calls))
                calls.clear()
                with patch.object(floor, "guarded", return_value=False):
                    with self.assertRaisesRegex(ValueError, "boot guard"):
                        floor.tick(config, state, True)
                self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
