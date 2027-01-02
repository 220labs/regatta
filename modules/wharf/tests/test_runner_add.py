"""Offline regressions for runner inventory, parent capacity, identities and token guards."""
import contextlib
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import pwd
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

MOD = Path(__file__).resolve().parents[1]


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class RunnerAdd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory(prefix="runner-add-")
        cls.T = Path(cls.scratch.name)
        cls.environment = patch.dict(os.environ, {
            "HOME": str(cls.T / "client"), "REGATTA_CONFIG": str(cls.T / "config"),
            "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
        })
        cls.environment.start()
        # an attended caller: `--runner add` refuses an unattended one, which its own case sets (patch.dict
        # restores these at stop)
        for marker in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED"):
            os.environ.pop(marker, None)
        Path(os.environ["HOME"]).mkdir()
        Path(os.environ["REGATTA_CONFIG"]).mkdir()
        sys.path.insert(0, str(MOD.parent / "regatta/tests"))
        import own_config
        own_config.own(str(cls.T), "test_runner_add.py")
        cls.cp = load("runner_add_cases", MOD / "bin/ci-provider")
        cls.r = cls.cp.runner_add
        sys.path.insert(0, str(MOD / "hooks"))
        cls.hook = load("runner_add_guard_cases", MOD / "hooks/checkpoint.py")

    @classmethod
    def tearDownClass(cls):
        cls.environment.stop()
        cls.scratch.cleanup()

    def setUp(self):
        self.case = Path(tempfile.mkdtemp(dir=self.T))
        self.cfg = self.case / "ssh-config"
        self.alias_env = patch.dict(os.environ, {"REGATTA_SSH_CONFIG": str(self.cfg)})
        self.alias_env.start()
        self.addCleanup(self.alias_env.stop)
        self.routes = self.cp.common.CONFIG / "wharf/ci-runner-hosts.json"
        self.routes.unlink(missing_ok=True)
        self.addCleanup(lambda: self.routes.unlink(missing_ok=True))
        # an add registers by capabilities (the finish review): the fixtures' hosts have a caps row
        self.caps = self.cp.common.CONFIG / "wharf" / self.cp.CAPS_KEY
        self.caps.parent.mkdir(parents=True, exist_ok=True)
        self.caps.write_text(json.dumps({"buildbox": ["linux-share"], "laptop-ci": ["linux-share"]}))
        self.addCleanup(lambda: self.caps.unlink(missing_ok=True))
        self.host_limits = self.cp.common.CONFIG / "wharf" / self.cp.HOST_LIMITS_KEY
        self.addCleanup(lambda: self.host_limits.unlink(missing_ok=True))

    def test_host_policy_is_exact_and_keeps_global_default(self):
        self.host_limits.write_text("# dedicated host\nbuildbox:units=12,cpus=2.5,memory=1g\n")
        self.assertEqual(self.cp.runner_policy("buildbox"), (("2.5", "1g"), 12))
        self.assertEqual(self.cp.runner_policy("laptop-ci"), (("3", "12g"), None))
        self.assertEqual(self.cp.runner_limits(), ("3", "12g"))
        self.host_limits.unlink()
        self.assertEqual(self.cp.runner_policy("buildbox"), (("3", "12g"), None))

    def test_host_policy_work_dir_in_ram_only_where_listed(self):
        # `,work=` puts the job work dir in a tmpfs of that size; the caps and ceiling read as without it, and a host
        # with no `work=` (or no line) keeps the work dir on disk: there is no global default
        self.host_limits.write_text("buildbox:units=12,cpus=2.5,memory=4g,work=3g\n"
                                    "laptop-ci:units=2,cpus=1,memory=1g\nedge-ci:units=1,cpus=1,memory=1g,work=256m\n")
        self.assertEqual(self.cp.runner_policy("buildbox"), (("2.5", "4g"), 12))
        self.assertEqual(self.cp.runner_work("buildbox"), "3g")
        self.assertEqual(self.cp.runner_work("edge-ci"), "256m")
        self.assertIsNone(self.cp.runner_work("laptop-ci"))
        self.assertIsNone(self.cp.runner_work("unlisted"))
        self.host_limits.unlink()
        self.assertIsNone(self.cp.runner_work("buildbox"))
        plain = self.cp.linux_files("acme/demo", "buildbox", ("2.5", "4g"))[2]
        ram = self.cp.linux_files("acme/demo", "buildbox", ("2.5", "4g"), work="3g")[2]
        self.assertNotIn("Tmpfs", plain)
        self.assertIn("--memory-swap=4g\n\n[Service]", plain)
        # the one line, in [Container] right after the caps, and nothing else changed
        self.assertEqual(ram, plain.replace(
            "--memory-swap=4g\n", "--memory-swap=4g\n"
            "Tmpfs=/runner/actions-runner/_work:rw,exec,nosuid,nodev,size=3g,mode=1777\n"))

    def test_host_policy_work_dir_bounds_fail_closed(self):
        good = "buildbox:units=12,cpus=3,memory=1g"
        for work in ("1g", "1024m", "2g", "255m", "0m", "1G", "", "512", "512m,extra=1"):
            with self.subTest(work=work):
                self.host_limits.write_text(good + ",work=" + work)
                with self.assertRaisesRegex(self.cp.Refusal, "ci-runner-host-limits.*work 256m at least and below"):
                    self.cp.runner_work("buildbox")
                with self.assertRaisesRegex(self.cp.Refusal, "ci-runner-host-limits"):
                    self.cp.runner_policy("unlisted")
        self.host_limits.write_text(good.replace(",cpus=3", ",work=512m,cpus=3"))
        with self.assertRaisesRegex(self.cp.Refusal, "ci-runner-host-limits"):
            self.cp.runner_policy("buildbox")
        self.host_limits.write_text(good + ",work=1023m")
        self.assertEqual(self.cp.runner_work("buildbox"), "1023m")

    def test_malformed_host_policies_fail_closed(self):
        good = "buildbox:units=12,cpus=3,memory=1g"
        bad_lines = ["buildbox", "*:units=12,cpus=3,memory=1g", good + ",extra=1", good + "\n" + good,
                     good.replace("units=12", "units=0"), good.replace("units=12", "units=-1"),
                     good.replace("units=12", "units=1.5"), good.replace("units=12", "units=10000"),
                     good.replace("units=12,", ""), good.replace("cpus=3,", ""), good.replace(",memory=1g", ""),
                     good.replace("cpus=3", "cpus=0.00"), good.replace("cpus=3", "cpus=nan"),
                     good.replace("memory=1g", "memory=511m"), good.replace("memory=1g", "memory=1G"),
                     good.replace("memory=1g", "memory=0g"), good + "\nlaptop-ci:broken"]
        for line in bad_lines:
            with self.subTest(line=line):
                self.host_limits.write_text(line)
                with self.assertRaisesRegex(self.cp.Refusal, "ci-runner-host-limits"):
                    self.cp.runner_policy("buildbox")
                with self.assertRaisesRegex(self.cp.Refusal, "ci-runner-host-limits"):
                    self.cp.runner_policy("unlisted")
        self.host_limits.write_bytes(b"\xff")
        with self.assertRaisesRegex(self.cp.Refusal, "unreadable"):
            self.cp.runner_policy("buildbox")
        self.host_limits.unlink()
        self.host_limits.symlink_to(self.case / "missing")
        with self.assertRaisesRegex(self.cp.Refusal, "unreadable"):
            self.cp.runner_policy("buildbox")

    def test_host_policy_add_and_listing_fit_twelve_units_on_six_cores(self):
        self.host_limits.write_text("buildbox:units=12,cpus=3,memory=1g\n")
        _, slots, install = self.add_context(self.fleet([(1005, "old", 12)]), units=1, cores=6, ram=23.5)
        preview = io.StringIO()
        with contextlib.redirect_stdout(preview):
            self.cp.add_on_host(".", "acme/demo", "buildbox", 12, True, _check_trust=False)
        self.assertIn("host runner limit of 12 units (3/1g, RAM - 2 GB)", preview.getvalue())
        self.assertIn("only as far as the host runner limit allows", preview.getvalue())
        install.assert_not_called()
        with contextlib.redirect_stdout(io.StringIO()):
            self.cp.add_on_host(".", "acme/demo", "buildbox", 9, False, _check_trust=False)
        self.assertEqual(install.call_count, 9)
        self.assertEqual(install.call_args.args[3], ("3", "1g"))
        # Existing units retain their installed caps: 12 + 10 is above the usable 21.5 GiB.
        with self.assertRaisesRegex(self.cp.Refusal, "12 GB installed.*10 × 1g.*RAM less 2 GB"):
            self.cp.add_on_host(".", "acme/demo", "buildbox", 10, False, _check_trust=False)
        inv = self.fleet([(1005, "r%d" % i, 1) for i in range(11)])
        with patch.object(self.cp, "aggregate_inventory", return_value=inv), contextlib.redirect_stdout(io.StringIO()):
            self.cp.add_on_host(".", "acme/demo", "buildbox", 1, False, _check_trust=False)
        self.assertEqual(install.call_count, 10)
        self.assertEqual(slots.call_count, 4)
        output = io.StringIO()
        with patch.object(self.r, "hosts_from_slots", return_value=["buildbox"]), \
                patch.object(self.cp, "aggregate_inventory", return_value=inv), contextlib.redirect_stdout(output):
            self.cp.add_list(".", "acme/demo", 1)
        self.assertIn("free=1 cap=12 (at 3c/1g)", output.getvalue())
        self.assertIn("--runner add 1 --host buildbox", output.getvalue())
        with patch.object(self.cp, "aggregate_inventory", return_value=inv):
            with self.assertRaisesRegex(self.cp.Refusal, "13 runner units exceed its configured 12 units"):
                self.cp.add_on_host(".", "acme/demo", "buildbox", 2, False, _check_trust=False)

    def test_host_policy_cannot_relax_parent_or_unread_hardware(self):
        self.host_limits.write_text("buildbox:units=12,cpus=3,memory=1g\n")
        self.save_mac_route()
        _, slots, install = self.add_context(self.fleet([(1005, "r%d" % i, 1) for i in range(6)]),
                                             units=6, cores=6, ram=24)
        with patch.object(self.r, "ssh_parent_hardware", return_value={
                "system": "Darwin", "phys_cpus": 6, "mem_bytes": 64 * self.r.GB}):
            with self.assertRaisesRegex(self.cp.Refusal, "laptop: 7 runner units exceed its 6 physical core"):
                self.cp.add_on_host(".", "acme/demo", "buildbox", 1, False, _check_trust=False)
        slots.assert_not_called()
        install.assert_not_called()
        for cores, ram in ((None, 24 * self.r.GB), (6, None)):
            self.assertIn("unreadable", self.r.r6_check("buildbox", 12, cores, ram, "1g", unit_cap=12)[1])

    def test_host_policy_new_linux_uses_runner_alias_before_provisioning(self):
        self.host_limits.write_text("buildbox-ci:units=12,cpus=3,memory=1g\n")
        probe = self.cp.Probe(False, "x86_64", "Linux", None, phys_cpus=6, mem_bytes=24 * self.r.GB, units=0)
        with patch.dict(self.cp.PARENT_OVERRIDE, {}, clear=True):
            provision, _ = self.new_linux("buildbox", 12, {"buildbox": 0}, probe)
        provision.assert_called_once()

    def test_host_policy_reinstall_can_reduce_memory_on_an_overfull_host(self):
        inv = self.fleet([(1005, "r%d" % i, 2) for i in range(12)])
        self.cp.capacity_check("buildbox", inv, 6, 24 * self.r.GB, 1, "1g", replace_name="r0", unit_cap=12)
        with self.assertRaisesRegex(self.cp.Refusal, "RAM less 2 GB"):
            self.cp.capacity_check("buildbox", inv, 6, 24 * self.r.GB, 1, "3g", replace_name="r0", unit_cap=12)

    def executable(self, folder, name, text):
        path = folder / name
        path.write_text("#!/bin/sh\n" + text)
        path.chmod(0o755)

    def fleet(self, specs=(), current_uid=1005):
        return {"current_uid": current_uid, "runners": [
            {"uid": uid, "name": name, "memory": memory * self.r.GB} for uid, name, memory in specs]}

    def collect(self, homes, current_uid=1005):
        namespace = {"__name__": "inventory_fixture"}
        exec(self.r.HOST_INVENTORY_PY, namespace)
        home = homes[0][1]
        return namespace["collect"](homes, current_uid, str(home), str(Path(home) / ".config/containers/systemd"))

    def unit(self, home, name, memory="12g"):
        qdir = home / ".config/containers/systemd"
        qdir.mkdir(parents=True, exist_ok=True)
        (qdir / ("ci-runner-" + name + ".container")).write_text("[Container]\nPodmanArgs=--cpus=3 --memory=" + memory + "\n")
        return qdir

    def inventory(self, failure="", absent=False, linked=None):
        host, bins = self.case / "host", self.case / "bin"
        host.mkdir()
        bins.mkdir()
        units = host / ".config/containers/systemd"
        registrations = host / "actions-runners"
        if not absent:
            units.mkdir(parents=True)
            registrations.mkdir()
            (units / "ci-runner-existing.container").touch()
            repo = registrations / "acme/demo"
            repo.mkdir(parents=True)
            (repo / ".runner").write_text(json.dumps({"agentName": "existing", "gitHubUrl": "https://github.com/acme/demo"}))
            if linked:
                path = host / linked
                destination = host / "linked-source"
                path.rename(destination)
                path.symlink_to(destination, target_is_directory=True)
        self.executable(bins, "uname", "echo Linux\n")
        self.executable(bins, "nproc", "echo 4\n")
        self.executable(bins, "lscpu", "printf '0,0\\n1,0\\n2,0\\n3,0\\n'\n")
        self.executable(bins, "free", "echo 'Mem: 68719476736 0 0'\n")
        self.executable(bins, "podman", "exit 1\n")
        self.executable(bins, "loginctl", "echo yes\n")
        self.executable(bins, "systemctl", "exit 0\n")
        self.executable(bins, "slirp4netns", "exit 0\n")
        self.executable(bins, "find", '''case "$FAIL_FIND:$1" in
both:*|units:*/containers/systemd|registrations:*/actions-runners) exit 1 ;;
esac
exec /usr/bin/find "$@"
''')
        env = dict(os.environ, HOME=str(host), PATH=str(bins) + ":" + os.environ["PATH"], FAIL_FIND=failure)
        env.pop("XDG_CONFIG_HOME", None)
        args = ["probe", "acme/demo", "actions-runners/acme/demo", "actions-runners/acme-demo",
                "https://example.invalid/runner", "0", "unused", "buildbox", "self-hosted,Linux"]
        result = subprocess.run(["bash", "-c", self.cp.RUNNER_SH, "runner-probe", *args], env=env,
                                text=True, capture_output=True, timeout=10, check=True)
        return result.stdout

    def test_failed_inventory_scans_never_count_as_zero(self):
        for mode in ("both", "units", "registrations"):
            with self.subTest(mode=mode):
                self.case = Path(tempfile.mkdtemp(dir=self.T))
                output = self.inventory(mode)
                self.assertIn("units_unread\n", output)
                self.assertNotIn("\nunits 0\n", output)
                with patch.object(self.cp, "ssh_runner", return_value=(0, output)):
                    # the probe still reads (remove and seed add no load); R6 refuses where it is judged
                    probe = self.cp.configured("acme/demo", self.cp.Target("buildbox", ["self-hosted", "Linux"], name="buildbox"))
                self.assertFalse(probe.units_read)
                with self.assertRaisesRegex(self.cp.Refusal, "inventory unreadable"):
                    self.cp.need_units("buildbox", probe)
                with self.assertRaisesRegex(self.cp.Refusal, "inventory unreadable"):
                    self.cp.check_runner_capacity("buildbox", probe, 1, "4g")

    def test_absent_inventory_directories_are_empty(self):
        self.assertIn("\nunits 0\n", self.inventory("both", absent=True))

    def test_complete_inventory_counts_units(self):
        self.assertIn("\nunits 1\n", self.inventory())

    def test_guest_inventory_refuses_non_directory_and_dangling_paths(self):
        bins = self.case / "bin"
        bins.mkdir()
        self.executable(bins, "id", '''case "$*" in
ci) exit 0 ;;
"-u ci") echo 1005 ;;
"-u") echo 0 ;;
*) exit 1 ;;
esac
''')
        for relative in (".config", ".config/containers", ".config/containers/systemd", "actions-runners"):
            for kind in ("file", "dangling", "valid"):
                with self.subTest(path=relative, kind=kind):
                    guest = Path(tempfile.mkdtemp(dir=self.case))
                    path = guest / relative
                    path.parent.mkdir(parents=True, exist_ok=True)
                    if kind == "file":
                        path.touch(mode=0o700)
                    else:
                        target = guest / "target"
                        if kind == "valid":
                            target.mkdir()
                        path.symlink_to(target)
                    script = self.r._GUEST_PROBE_SH.replace("/home/ci", str(guest))
                    result = subprocess.run(["bash", "-c", script],
                                            env=dict(os.environ, PATH=str(bins) + ":" + os.environ["PATH"]),
                                            capture_output=True, text=True, timeout=10, check=True)
                    self.assertIn("guest_units_unread 1\n", result.stdout)
                    self.assertNotIn("\nguest_units 0\n", result.stdout)
                    with patch.object(self.r.subprocess, "run", return_value=result):
                        info = self.r.ssh_probe_guest("buildbox")
                    with self.assertRaisesRegex(ValueError, "R6 refused fail-closed"):
                        self.r.guest_units(info, "buildbox")

    def test_local_inventory_refuses_valid_directory_links(self):
        for path in (".config", ".config/containers/systemd", "actions-runners",
                     "actions-runners/acme", "actions-runners/acme/demo"):
            with self.subTest(path=path):
                self.case = Path(tempfile.mkdtemp(dir=self.T))
                output = self.inventory(linked=path)
                self.assertIn("units_unread\n", output)
                self.assertNotIn("\nunits 0\n", output)

    def test_aggregate_inventory_counts_other_logins_and_installed_caps(self):
        first, second = self.case / "acct-a", self.case / "acct-b"
        self.unit(first, "same", "12g")
        self.unit(second, "same", "4g")
        data = self.collect([(1005, first), (1006, second)])
        self.assertEqual(len(data["runners"]), 2)
        self.assertEqual(sum(row["memory"] for row in data["runners"]), 16 * self.r.GB)
        self.assertEqual(self.r.host_inventory({"host_inventory": json.dumps(data)}, "buildbox"), data)

    def test_unrelated_bin_account_is_skipped_before_home_validation(self):
        home = self.case / "acct-a"
        self.unit(home, "existing")
        try:
            account = pwd.getpwnam("bin")
            system = (account.pw_uid, account.pw_dir)
        except KeyError:
            system = (2, "/bin")
        self.assertEqual(len(self.collect([(1005, home), system])["runners"]), 1)
        linked = self.case / "bin-home"
        linked.symlink_to(home, target_is_directory=True)
        self.assertEqual(len(self.collect([(1005, home), (2, linked)])["runners"]), 1)
        # A selected runner's low UID never exempts its own inventory from validation.
        with self.assertRaisesRegex(ValueError, "linked runner"):
            self.collect([(2, linked)], current_uid=2)

    def test_low_uid_runner_logins_count_toward_r6(self):
        # Review round 3, items 2 and 4: runners under other accounts below UID_MIN (900, 998) were
        # dropped, so R6 saw one runner and 4 GiB where four and 16 GiB were installed.
        selected, low_a, low_b = self.case / "acct-a", self.case / "acct-low-a", self.case / "acct-low-b"
        self.unit(selected, "one", "4g")
        for name in ("two", "three"):
            self.unit(low_a, name, "4g")
        self.unit(low_b, "four", "4g")
        bare = self.case / "acct-service"
        (bare / ".config").mkdir(parents=True)
        try:
            account = pwd.getpwnam("bin")
            system = (account.pw_uid, account.pw_dir)
        except KeyError:
            system = (2, "/bin")
        data = self.collect([(1005, selected), (900, low_a), (998, low_b), (999, bare), system])
        self.assertEqual(sorted(row["name"] for row in data["runners"]), ["four", "one", "three", "two"])
        self.assertEqual(sum(row["memory"] for row in data["runners"]), 16 * self.r.GB)
        # A low-UID registration alone, its unit gone, still reserves its name.
        reserved = self.case / "acct-low-c"
        (reserved / "actions-runners/acme/demo").mkdir(parents=True)
        (reserved / "actions-runners/acme/demo/.runner").write_text('{"agentName": "five"}')
        data = self.collect([(1005, selected), (901, reserved)])
        self.assertIn({"uid": 901, "name": "five", "memory": 0, "reservation": True}, data["runners"])
        # A low-UID runner home that is a link nobody else owns is refused, never skipped.
        target = self.case / "acct-low-target"
        self.unit(target, "six", "4g")
        lone = self.case / "acct-low-link"
        lone.symlink_to(target, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "linked runner"):
            self.collect([(1005, selected), (902, lone)])

    def test_aggregate_inventory_refuses_linked_directories_and_unknown_caps(self):
        for relative in (".config", ".config/containers/systemd", "actions-runners/acme",
                         "actions-runners/acme/demo"):
            with self.subTest(path=relative):
                home = Path(tempfile.mkdtemp(dir=self.case))
                self.unit(home, "existing")
                (home / "actions-runners/acme/demo").mkdir(parents=True)
                path, target = home / relative, home / "linked-source"
                path.rename(target)
                path.symlink_to(target, target_is_directory=True)
                with self.assertRaisesRegex(ValueError, "linked runner"):
                    self.collect([(1005, home)])
        for memory in ("0", "", "unlimited"):
            home = Path(tempfile.mkdtemp(dir=self.case))
            self.unit(home, "existing", memory)
            with self.assertRaisesRegex(ValueError, "memory limit"):
                self.collect([(1005, home)])

    def test_aggregate_inventory_refuses_unreadable_other_login(self):
        first, second = self.case / "acct-a", self.case / "acct-b"
        self.unit(first, "one")
        self.unit(second, "two")
        namespace = {"__name__": "inventory_fixture"}
        exec(self.r.HOST_INVENTORY_PY, namespace)
        access = os.access
        with patch.object(os, "access", side_effect=lambda path, mode: False if Path(path) == second else access(path, mode)):
            with self.assertRaisesRegex(ValueError, "unreadable runner inventory"):
                namespace["collect"]([(1005, str(first)), (1006, str(second))], 1005, str(first),
                                     str(first / ".config/containers/systemd"))

    def test_guest_fence_keeps_other_tables_and_precedes_runner_manager(self):
        # The host's live ruleset holds tables no file names (a VPN's, a NAT table a service added at run time)
        # and a persistent nftables.conf that starts with `flush ruleset`, carrying an include an earlier
        # version of this script added. Provisioning loads only cifence's own table, drops that include
        # without reloading the file, and never touches nftables.service (review round 3, items 3 and 5).
        etc, home, bins = self.case / "etc", self.case / "ci", self.case / "bin"
        etc.mkdir()
        home.mkdir()
        bins.mkdir()
        conf = etc / "nftables.conf"
        include = 'include "' + str(etc / "cifence.nft") + '"\n'   # the script's /etc/ is rewritten to etc
        conf_text = 'flush ruleset\n' + include + 'table inet owner {}\n'
        conf.write_text(conf_text)
        live = etc / "live"
        live.write_text("inet owner\ninet vpn_runtime\nip nat_runtime\n")
        self.executable(bins, "uname", "echo Linux\n")
        self.executable(bins, "id", '''case "$*" in
"-u") echo 0 ;; "-u ci") echo 1005 ;; "-nG ci") echo ci ;; *) exit 1 ;; esac
''')
        self.executable(bins, "getent", "exit 0\n")
        self.executable(bins, "dpkg-query", "echo 'install ok installed'\n")
        self.executable(bins, "chown", "exit 0\n")
        self.executable(bins, "install", 'for last; do :; done\nmkdir -p "$last"\n')
        # ci's key is written as ci: runuser runs it here as the test's login, stat says ci owns its home
        self.executable(bins, "runuser", '[ "$1 $2 $3" = "-u ci --" ] || exit 9\nshift 3\nexec "$@"\n')
        self.executable(bins, "stat", '[ "$1 $2" = "-c %U" ] && { echo ci; exit 0; }\nexec /usr/bin/stat "$@"\n')
        self.executable(bins, "loginctl", '''grep -qx 'inet cifence' "$GUEST_ETC/live" || exit 9
grep -qx 'skuid ci' "$GUEST_ETC/live" || exit 9
echo linger >> "$GUEST_ETC/events"
''')
        self.executable(bins, "systemctl", '''echo "$*" >> "$GUEST_ETC/events"
case "$*" in
"reload-or-restart cifence.service") nft -f "$GUEST_ETC/cifence.nft" || exit $? ;;
esac
''')
        # A live ruleset as a list of tables: `flush ruleset` empties it, `delete table` drops one, `table`
        # adds one, an include is read in place; a cifence body adds its skuid marker.
        nft = bins / "nft"
        nft.write_text('''#!/usr/bin/python3
import os, pathlib, re, sys
live = pathlib.Path(os.environ["GUEST_ETC"], "live")
state = [x for x in live.read_text().splitlines() if x]
def load(path):
    for raw in pathlib.Path(path).read_text().splitlines():
        line = raw.strip()
        if line == "flush ruleset":
            state.clear()
        elif line.startswith("include "):
            load(re.fullmatch(r'include "([^"]+)"', line)[1].replace("/etc/", os.environ["GUEST_ETC"] + "/"))
        elif m := re.match(r"delete table (\\S+) (\\S+)", line):
            name = m[1] + " " + m[2]
            state[:] = [x for x in state if x != name and not (name == "inet cifence" and x == "skuid ci")]
        elif m := re.match(r"table (\\S+) (\\w+)", line):
            if m[1] + " " + m[2] not in state:
                state.append(m[1] + " " + m[2])
        elif 'meta skuid "ci"' in line and "skuid ci" not in state:
            state.append("skuid ci")
load(sys.argv[-1])
if "-c" not in sys.argv:
    live.write_text("\\n".join(state) + "\\n")
''')
        nft.chmod(0o755)
        script = self.r.read_template_file("guest-provision.sh").replace("/etc/", str(etc) + "/").replace("/home/ci", str(home))
        env = dict(os.environ, PATH=str(bins) + ":" + os.environ["PATH"], GUEST_ETC=str(etc))
        fence = self.r.read_template_file("cifence.nft")
        for _ in range(2):
            subprocess.run(["bash", "-c", script, "guest-provision", "ssh-ed25519 AAAA"],
                           input=fence, env=env, capture_output=True, text=True, timeout=10, check=True)
            tables = live.read_text().splitlines()
            for kept in ("inet owner", "inet vpn_runtime", "ip nat_runtime", "inet cifence", "skuid ci"):
                self.assertIn(kept, tables)
            self.assertEqual(tables.count("inet cifence"), 1)
        self.assertIn("100.64.0.0/10", (etc / "cifence.nft").read_text())
        self.assertEqual(conf.read_text(), conf_text.replace(include, ""))
        unit = (etc / "systemd/system/cifence.service").read_text()
        for line in ("After=nftables.service", "PartOf=nftables.service", "ReloadPropagatedFrom=nftables.service",
                     "Type=oneshot", "RemainAfterExit=yes", "ExecStart=/usr/sbin/nft -f " + str(etc) + "/cifence.nft",
                     "ExecReload=/usr/sbin/nft -f " + str(etc) + "/cifence.nft", "WantedBy=multi-user.target"):
            self.assertIn(line, unit.splitlines())
        dependency = (etc / "systemd/system/user@1005.service.d/cifence.conf").read_text()
        self.assertIn("Requires=cifence.service", dependency)
        self.assertIn("After=cifence.service", dependency)
        events = (etc / "events").read_text().splitlines()
        self.assertFalse([e for e in events if "nftables.service" in e])
        self.assertLess(events.index("reload-or-restart cifence.service"), events.index("linger"))
        # never a plain restart: user@<ci uid> Requires= the fence, so it would cut every running job
        self.assertNotIn("restart cifence.service", events)
        self.assertLess(events.index("enable cifence.service"), events.index("linger"))
        self.assertIn("ssh-ed25519 AAAA", (home / ".ssh/authorized_keys").read_text().splitlines())
        # a link ci left in its home is refused before root or ci writes through it (runner-add's landing review)
        target = self.case / "shadow"
        target.write_text("root:x\n")
        (home / ".ssh/authorized_keys").unlink()
        (home / ".ssh/authorized_keys").symlink_to(target)
        res = subprocess.run(["bash", "-c", script, "guest-provision", "ssh-ed25519 BBBB"],
                             input=fence, env=env, capture_output=True, text=True, timeout=10)
        self.assertEqual(res.returncode, 2, res.stderr)
        self.assertIn("is a link: refused", res.stderr)
        self.assertEqual(target.read_text(), "root:x\n")

    def add_context(self, inventory, runners=(), units=0, ram=32, cores=4):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        probe = self.cp.Probe(False, "x86_64", "Linux", None, phys_cpus=cores,
                              mem_bytes=int(ram * self.r.GB), units=units)
        stack.enter_context(patch.object(self.cp, "configured", return_value=probe))
        stack.enter_context(patch.object(self.cp, "aggregate_inventory", return_value=inventory))
        stack.enter_context(patch.object(self.cp, "runner_limits", return_value=("3", "4g")))
        listed = stack.enter_context(patch.object(self.cp, "runners_of", return_value=(list(runners), None)))
        slots = stack.enter_context(patch.object(self.r, "upsert_slots", return_value=(1, 4, "slots recorded")))
        install = stack.enter_context(patch.object(self.cp, "_install_linux_unit"))
        return listed, slots, install

    def test_add_excludes_repository_runner_names_on_other_hosts(self):
        listed, _, install = self.add_context(self.fleet(), runners=[{"name": "BUILDBOX"}, {"name": "buildbox-2"}])
        with contextlib.redirect_stdout(io.StringIO()):
            self.cp.add_on_host(".", "acme/demo", "buildbox", 1, False, _check_trust=False)
        listed.assert_called_once_with("acme/demo", complete=True)
        self.assertEqual(install.call_args.args[2].name, "buildbox-3")

    def test_add_refuses_unreadable_repository_inventory_before_writes(self):
        listed, slots, install = self.add_context(self.fleet())
        listed.return_value = (None, "incomplete page")
        with self.assertRaisesRegex(self.cp.Refusal, "repository runner inventory unreadable"):
            self.cp.add_on_host(".", "acme/demo", "buildbox", 1, False, _check_trust=False)
        slots.assert_not_called()
        install.assert_not_called()

    def test_complete_repository_inventory_refuses_truncated_or_changing_pages(self):
        for pages in (
            [(True, {"total_count": 2, "runners": [{"name": "one"}]}), (True, {"total_count": 2, "runners": []})],
            [(True, {"total_count": 2, "runners": [{"name": "one"}]}), (True, {"total_count": 3, "runners": [{"name": "two"}]})],
            [(True, {"total_count": 2, "runners": [{"name": "one"}, {"name": "ONE"}]})],
            [(True, {"runners": []})],
        ):
            with self.subTest(pages=pages), patch.object(self.cp, "gh_read", side_effect=pages):
                self.assertIsNone(self.cp.runners_of("acme/demo", complete=True)[0])
        pages = [(True, {"total_count": 101, "runners": [{"name": "runner-%d" % i} for i in range(100)]}),
                 (True, {"total_count": 101, "runners": [{"name": "last"}]})]
        with patch.object(self.cp, "gh_read", side_effect=pages) as read:
            self.assertEqual(len(self.cp.runners_of("acme/demo", complete=True)[0]), 101)
        self.assertIn("page=2", read.call_args.args[0])

    def test_add_uses_installed_memory_instead_of_the_new_default(self):
        home = self.case / "acct-a"
        self.unit(home, "one", "12g")
        self.unit(home, "two", "12g")
        _, slots, install = self.add_context(self.collect([(1005, home)]), units=2)
        with self.assertRaisesRegex(self.cp.Refusal, "24 GB installed.*2 × 4g.*RAM less 2 GB"):
            self.cp.add_on_host(".", "acme/demo", "buildbox", 2, False, _check_trust=False)
        slots.assert_not_called()
        install.assert_not_called()

    def test_add_counts_other_logins_after_a_valid_first_add(self):
        admin, ci = self.case / "admin", self.case / "ci"
        ci.mkdir()
        for name in ("admin-one", "admin-two", "admin-three"):
            self.unit(admin, name, "4g")
        accounts = [(1006, admin), (1005, ci)]
        self.cp.capacity_check("buildbox", self.collect(accounts), 4, 32 * self.r.GB, 1, "4g")
        self.unit(ci, "ci-one", "4g")
        _, slots, install = self.add_context(self.collect(accounts), units=1)
        with self.assertRaisesRegex(self.cp.Refusal, "5 runner units exceed its 4 physical core"):
            self.cp.add_on_host(".", "acme/demo", "buildbox", 1, False, _check_trust=False)
        slots.assert_not_called()
        install.assert_not_called()

    def test_listing_recommends_only_aggregate_installed_headroom(self):
        self.add_context(self.fleet([(1005, "one", 12), (1006, "two", 12)]), units=1)
        output = io.StringIO()
        with patch.object(self.r, "hosts_from_slots", return_value=["buildbox"]), contextlib.redirect_stdout(output):
            self.cp.add_list(".", "acme/demo", 2)
        self.assertIn("units=2", output.getvalue())
        self.assertIn("free=1", output.getvalue())
        self.assertNotIn("next: ci-provider", output.getvalue())

    def save_mac_route(self):
        self.r.save_inventory_route(str(self.routes), "buildbox", {
            "kind": "lima", "host": "laptop", "limactl": "/approved/limactl", "user": "ci"})

    def test_later_add_enforces_saved_parent_physical_capacity(self):
        self.save_mac_route()
        _, slots, install = self.add_context(self.fleet([(1005, "r%d" % i, 4) for i in range(4)]),
                                             units=4, cores=16, ram=128)
        with patch.object(self.r, "ssh_parent_hardware", return_value={
                "system": "Darwin", "phys_cpus": 4, "mem_bytes": 128 * self.r.GB}) as parent:
            with self.assertRaisesRegex(self.cp.Refusal, "laptop: 5 runner units exceed its 4 physical core"):
                self.cp.add_on_host(".", "acme/demo", "buildbox", 1, False, _check_trust=False)
        parent.assert_called_once_with("laptop")
        slots.assert_not_called()
        install.assert_not_called()

    def test_later_listing_uses_parent_capacity_and_refuses_an_unread_parent(self):
        self.save_mac_route()
        self.add_context(self.fleet([(1005, "r%d" % i, 4) for i in range(4)]), units=4, cores=16, ram=128)
        for info in ({"system": "Darwin", "phys_cpus": 4, "mem_bytes": 128 * self.r.GB},
                     {"error": "offline"}, {"system": "Darwin", "phys_cpus": 0}):
            output = io.StringIO()
            with self.subTest(info=info), patch.object(self.r, "hosts_from_slots", return_value=["buildbox"]), \
                    patch.object(self.r, "ssh_parent_hardware", return_value=info), contextlib.redirect_stdout(output):
                self.cp.add_list(".", "acme/demo", 1)
            self.assertNotIn("next: ci-provider", output.getvalue())
            if info.get("phys_cpus") == 4:
                self.assertIn("free=0 cap=4", output.getvalue())

    def test_mac_guest_without_a_recorded_parent_is_refused(self):
        # Review round 3, item 1: a hand-made Lima guest (no saved route) read only its own 16 vCPUs.
        self.add_context(self.fleet([(1005, "r%d" % i, 4) for i in range(4)]), units=4, cores=16, ram=128)
        guest = self.cp.Probe(False, "arm64", "Linux", None, phys_cpus=16, mem_bytes=128 * self.r.GB,
                              units=4, mac_guest=True)
        _, slots, install = self.add_context(self.fleet([(1005, "r%d" % i, 4) for i in range(4)]),
                                             units=4, cores=16, ram=128)
        with patch.object(self.cp, "configured", return_value=guest), \
                patch.object(self.r, "ssh_parent_hardware") as parent:
            with self.assertRaisesRegex(self.cp.Refusal, "VM \\(a Lima guest\\) and no parent host is recorded.*--parent"):
                self.cp.add_on_host(".", "acme/demo", "buildbox", 1, False, _check_trust=False)
            output = io.StringIO()
            with patch.object(self.r, "hosts_from_slots", return_value=["buildbox"]), contextlib.redirect_stdout(output):
                self.cp.add_list(".", "acme/demo", 1)
        parent.assert_not_called()
        slots.assert_not_called()
        install.assert_not_called()
        self.assertNotIn("next: ci-provider", output.getvalue())
        self.assertIn("no parent host", output.getvalue())

    def test_probe_reads_a_mac_guest(self):
        with patch.object(self.cp, "ssh_runner", return_value=(0, "absent arm64 Linux\nphys_cpus 16\nunits 0\nmac_guest\n")):
            self.assertTrue(self.cp.configured("acme/demo", self.cp.Target("buildbox", [], name="buildbox")).mac_guest)
        with patch.object(self.cp, "ssh_runner", return_value=(0, "absent x86_64 Linux\nphys_cpus 4\nunits 0\n")):
            self.assertFalse(self.cp.configured("acme/demo", self.cp.Target("buildbox", [], name="buildbox")).mac_guest)

    def test_parent_flag_records_the_mac_and_bounds_the_guest(self):
        guest = self.cp.Probe(False, "arm64", "Linux", None, phys_cpus=16, mem_bytes=128 * self.r.GB,
                              units=4, mac_guest=True)
        mac = {"system": "Darwin", "phys_cpus": 4, "mem_bytes": 128 * self.r.GB}
        self.addCleanup(self.cp.PARENT_OVERRIDE.clear)
        for dry in (True, False):
            with self.subTest(dry=dry):
                self.cp.PARENT_OVERRIDE.clear()
                if self.routes.exists():
                    self.routes.unlink()
                _, slots, install = self.add_context(self.fleet([(1005, "r%d" % i, 4) for i in range(4)]),
                                                     units=4, cores=16, ram=128)
                with patch.object(self.cp, "configured", return_value=guest), \
                        patch.object(self.r, "ssh_parent_hardware", return_value=mac) as parent, \
                        patch.object(self.cp, "slug", return_value="acme/demo"), \
                        patch.object(self.cp, "refuse_forks"), patch.object(self.cp, "warn_writers"), \
                        contextlib.redirect_stdout(io.StringIO()) as output:
                    if dry:   # a dry run probes no host: it names the parent it would record
                        self.cp.runner_add_cmd(".", 1, dry, host="buildbox", parent="laptop")
                    else:
                        with self.assertRaisesRegex(self.cp.Refusal, "laptop: 5 runner units exceed its 4 physical core"):
                            self.cp.runner_add_cmd(".", 1, dry, host="buildbox", parent="laptop")
                self.assertIn(unittest.mock.call("laptop"), parent.call_args_list)
                install.assert_not_called()
                if dry:
                    self.assertIn("would: record laptop as buildbox's parent", output.getvalue())
                    self.assertFalse(self.routes.exists())
                else:
                    self.assertEqual(self.cp.inventory_route("buildbox"),
                                     {"kind": "linux", "host": "buildbox", "parent": "laptop"})
        # a later add, with no flag, holds the recorded Mac's bound
        self.cp.PARENT_OVERRIDE.clear()
        self.add_context(self.fleet([(1005, "r%d" % i, 4) for i in range(4)]), units=4, cores=16, ram=128)
        with patch.object(self.cp, "configured", return_value=guest), \
                patch.object(self.r, "ssh_parent_hardware", return_value=mac) as parent:
            with self.assertRaisesRegex(self.cp.Refusal, "laptop: 5 runner units"):
                self.cp.add_on_host(".", "acme/demo", "buildbox", 1, False, _check_trust=False)
        parent.assert_called_once_with("laptop")
        # a parent that is no readable Mac or Linux host records nothing
        self.routes.unlink()
        with patch.object(self.r, "ssh_parent_hardware", return_value={"system": "FreeBSD"}), \
                patch.object(self.cp, "slug", return_value="acme/demo"):
            with self.assertRaisesRegex(self.cp.Refusal, "not a readable Mac or Linux host"):
                self.cp.runner_add_cmd(".", 1, False, host="buildbox", parent="laptop")
        self.assertFalse(self.routes.exists())
        self.routes.write_text('{"buildbox": {"kind": "linux", "host": "buildbox", "parent": "a b"}}')
        with self.assertRaises(self.cp.Refusal):
            self.cp.inventory_route("buildbox")
        self.routes.unlink()

    def test_later_reinstall_uses_admin_inventory_but_replaces_only_runner_login(self):
        self.r.save_inventory_route(str(self.routes), "buildbox", {"kind": "linux", "host": "buildbox-admin", "user": "ci"})
        data = self.fleet([(1005, "same", 12), (1006, "same", 12)])
        probe = self.cp.Probe(True, "x86_64", "Linux", None, phys_cpus=2, mem_bytes=32 * self.r.GB)
        with patch.object(self.r, "ssh_host_inventory", return_value=data) as read:
            self.cp.check_runner_capacity("buildbox", probe, 1, "4g", replace_name="same")
        read.assert_called_once_with("buildbox-admin", runner_user="ci")

    # --- the landing review's fixes (finish of runner-add) ---------------------------------------
    def test_runner_file_with_a_bom_reads(self):
        home = self.case / "bomhome"
        repo = home / "actions-runners/acme/demo"
        repo.mkdir(parents=True)
        # actions/runner writes .runner as UTF-8 with its BOM (IOUtil.SaveObject)
        (repo / ".runner").write_text(json.dumps({"agentName": "bommed"}), encoding="utf-8-sig")
        self.assertTrue((repo / ".runner").read_bytes().startswith(b"\xef\xbb\xbf"))
        data = self.collect([(1005, str(home))])
        self.assertEqual([r["name"] for r in data["runners"]], ["bommed"])

    def test_unreadable_inventory_without_a_route_names_admin(self):
        with patch.object(self.r, "ssh_host_inventory",
                          side_effect=ValueError("aggregate inventory on buildbox unreadable")) as read:
            with self.assertRaisesRegex(self.cp.Refusal, "--admin <ssh alias with sudo>"):
                self.cp.aggregate_inventory("buildbox")
        read.assert_called_once_with("buildbox", runner_user=None)

    def test_admin_records_a_sudo_login_with_the_runner_login_read_from_the_host(self):
        mid = "0123456789abcdef0123456789abcdef"
        # an admin alias that reaches another machine (a typo) records nothing (finish review round 2)
        with patch.object(self.r, "ssh_login_name", return_value="ci2"), \
                patch.object(self.r, "ssh_machine_id", side_effect=lambda a: mid if a == "buildbox" else "f" * 32):
            with self.assertRaisesRegex(self.cp.Refusal, "are not one machine"):
                self.cp.record_admin("buildbox", "otherbox", False)
        self.assertFalse(self.routes.exists())
        machine = patch.object(self.r, "ssh_machine_id", return_value=mid)
        machine.start()
        self.addCleanup(machine.stop)
        with patch.object(self.r, "ssh_login_name", return_value="ci2") as who, \
                contextlib.redirect_stdout(io.StringIO()):
            self.cp.record_admin("buildbox", "buildbox-admin", True)
            self.assertFalse(self.routes.exists())   # a dry run names it only
            self.cp.record_admin("buildbox", "buildbox-admin", False)
        who.assert_called_with("buildbox")
        self.assertEqual(self.cp.inventory_route("buildbox"),
                         {"kind": "linux", "host": "buildbox-admin", "user": "ci2"})
        with patch.object(self.r, "ssh_host_inventory", return_value=self.fleet()) as read:
            self.cp.aggregate_inventory("buildbox")
        read.assert_called_once_with("buildbox-admin", runner_user="ci2")
        with patch.object(self.r, "ssh_login_name", return_value=None):
            self.routes.unlink()
            with self.assertRaisesRegex(self.cp.Refusal, "runner login on buildbox is unreadable"):
                self.cp.record_admin("buildbox", "buildbox-admin", False)
        self.assertFalse(self.routes.exists())

    # --- the landing's review round 2 -------------------------------------------------------------

    def test_a_negative_count_is_refused_not_skipped(self):
        with self.assertRaisesRegex(ValueError, "must be 1 or more"):
            self.r.parse_add_args([".", "--runner", "add", "-2", "--host", "h"], [], None)

    def test_a_slots_file_that_is_not_utf8_reads_as_none(self):
        bad = self.case / "slots"
        bad.write_bytes(b"box:\xff\n")
        self.assertEqual(self.r.read_slots_entries(str(bad)), [])

    def test_a_reservation_holds_the_unit_size_it_will_run_at(self):
        inv = {"current_uid": 1005, "runners": [{"uid": 1005, "name": "r1", "memory": 0, "reservation": True}]}
        # 16 GB, 14 usable: the reservation's 12g and one more 12g do not fit
        with self.assertRaisesRegex(self.cp.Refusal, "exceeds RAM less 2 GB"):
            self.cp.capacity_check("h", inv, 2, 16 * self.r.GB, 1, "12g")
        self.cp.capacity_check("h", inv, 2, 32 * self.r.GB, 1, "12g")

    def test_an_uncapped_unit_is_refused_unless_it_is_the_one_reinstalled(self):
        inv = {"current_uid": 1005, "runners": [{"uid": 1005, "name": "old", "memory": 0, "uncapped": True}]}
        self.assertEqual(self.r.host_inventory({"host_inventory": inv}, "h"), inv)
        with self.assertRaisesRegex(self.cp.Refusal, "old carry no memory cap"):
            self.cp.capacity_check("h", inv, 4, 32 * self.r.GB, 1, "4g")
        self.cp.capacity_check("h", inv, 4, 32 * self.r.GB, 1, "4g", replace_name="old")
        unit = self.case / "ci-runner-old.container"
        unit.write_text("[Container]\nImage=x\n")
        scope = {"__name__": "inventory_cases"}
        exec(self.r.HOST_INVENTORY_PY, scope)
        self.assertIsNone(scope["memory_bytes"](unit))

    def test_one_caps_row_rule_for_add_install_and_caps(self):
        # round 3: an added instance `<base>-N` read its base's row, which install and caps did not
        table = {"box": ["linux-share"], "lonely": []}
        self.assertEqual(self.cp.caps_key(table, "box-2"), "box")
        self.assertIsNone(self.cp.caps_key(table, "foo-3", "box"))      # no host row (2026-12-06)
        self.assertEqual(self.cp.caps_key(table, "lonely"), "lonely")   # listed, no capabilities
        self.assertIsNone(self.cp.caps_key(table, "lonely-2"))         # an empty base row is no fallback
        self.assertIsNone(self.cp.caps_key(table, "other"))
        self.assertEqual(self.cp.capped_labels("box-2", ["self-hosted", "Linux"], table),
                         ("self-hosted", "Linux", "linux-share"))

    def test_install_reads_an_instance_by_its_base_or_host_row(self):
        # the landing review of 2026-12-06: install indexed the caps table by the instance's own name, so an
        # added instance listed only through its base or its host crashed with a KeyError
        slots = self.cp.common.CONFIG / "wharf/linux-runner-slots"
        self.addCleanup(lambda: slots.unlink(missing_ok=True))
        slots.write_text("box:3\n")
        self.caps.write_text(json.dumps({"box": ["linux-share"]}))
        for name in ("box",):   # its base's row
            with self.subTest(name=name):
                with patch.object(self.cp, "slug", return_value="acme/demo"), \
                        patch.object(self.cp, "workflows", return_value=[]), \
                        patch.object(self.cp, "variable", return_value=(None, None)), \
                        patch.object(self.cp, "refuse_forks", side_effect=self.cp.Refusal("reached forks")):
                    with self.assertRaisesRegex(self.cp.Refusal, "reached forks"):
                        self.cp.runner(".", "install", True, host="box", labels=["self-hosted", "Linux"],
                                       name=name, instance=2)
        # a host's row is no runner's row: caps reads GitHub's list, which names no host (2026-12-06)
        with patch.object(self.cp, "slug", return_value="acme/demo"), \
                patch.object(self.cp, "workflows", return_value=[]), \
                patch.object(self.cp, "variable", return_value=(None, None)):
            with self.assertRaisesRegex(self.cp.Refusal, "list other-2 in"):
                self.cp.runner(".", "install", True, host="box", labels=["self-hosted", "Linux"],
                               name="other", instance=2)

    def test_reinstall_on_a_host_past_r6_adds_no_unit(self):
        # the landing review of 2026-12-06: a reinstall was judged as one unit more, so no runner on a host
        # already past R6 could be reinstalled; a fresh name beside an uncapped unit is still refused
        inv = {"current_uid": 1005, "runners": [{"uid": 1005, "name": "r%d" % i, "memory": 4 * self.r.GB}
                                               for i in range(5)]}
        self.cp.capacity_check("h", inv, 4, 32 * self.r.GB, 1, "4g", replace_name="r0")
        with self.assertRaisesRegex(self.cp.Refusal, "exceed its 4 physical core"):
            self.cp.capacity_check("h", inv, 4, 32 * self.r.GB, 1, "4g", replace_name="fresh")
        with self.assertRaisesRegex(self.cp.Refusal, "exceeds RAM less 2 GB"):
            self.cp.capacity_check("h", inv, 8, 22 * self.r.GB, 1, "8g", replace_name="r0")
        old = {"current_uid": 1005, "runners": [{"uid": 1005, "name": "old", "memory": 0, "uncapped": True}]}
        with self.assertRaisesRegex(self.cp.Refusal, "old carry no memory cap"):
            self.cp.capacity_check("h", old, 4, 32 * self.r.GB, 1, "4g", replace_name="fresh")

    def test_parent_bound_counts_every_guest_under_that_parent(self):
        # the landing review of 2026-12-06: each guest's own inventory passed a parent the guests overcommit
        for guest in ("a-ci", "b-ci"):
            self.r.save_inventory_route(str(self.routes), guest, {
                "kind": "lima", "host": "mac-m", "limactl": "/approved/limactl", "user": "ci"})
        six = self.fleet([(1005, "r%d" % i, 4) for i in range(6)])
        probe = self.cp.Probe(False, "x86_64", "Linux", None, phys_cpus=16, mem_bytes=128 * self.r.GB, units=0)
        with patch.object(self.cp, "aggregate_inventory",
                          side_effect=lambda h: six if h == "a-ci" else self.fleet()), \
                patch.object(self.r, "ssh_parent_hardware", return_value={
                    "system": "Darwin", "phys_cpus": 8, "mem_bytes": 128 * self.r.GB}):
            self.cp.check_runner_capacity("b-ci", probe, 2, "4g")
            with self.assertRaisesRegex(self.cp.Refusal, "mac-m: 9 runner units exceed its 8 physical core"):
                self.cp.check_runner_capacity("b-ci", probe, 3, "4g")

    def test_a_linux_parent_counts_its_own_runners_and_its_guests(self):
        # the landing review of 2026-12-06: a Linux parent that runs runners itself (route p-ci, machine p) and
        # a guest recorded under p each passed the bound they overcommit together
        self.r.save_inventory_route(str(self.routes), "p-ci", {"kind": "linux", "host": "p", "user": "ci"})
        self.r.save_inventory_route(str(self.routes), "g-ci", {"kind": "linux", "host": "g", "user": "ci",
                                                               "parent": "p"})
        six = self.fleet([(1005, "r%d" % i, 4) for i in range(6)])
        probe = self.cp.Probe(False, "x86_64", "Linux", None, phys_cpus=8, mem_bytes=128 * self.r.GB, units=0)
        with patch.object(self.cp, "aggregate_inventory", side_effect=lambda h: six), \
                patch.object(self.r, "ssh_parent_hardware", return_value={
                    "system": "Linux", "phys_cpus": 8, "mem_bytes": 128 * self.r.GB}):
            big = self.cp.Probe(False, "x86_64", "Linux", None, phys_cpus=16, mem_bytes=128 * self.r.GB, units=0)
            with self.assertRaisesRegex(self.cp.Refusal, "p: 15 runner units exceed its 8 physical core"):
                self.cp.check_runner_capacity("g-ci", big, 3, "4g")
            with self.assertRaisesRegex(self.cp.Refusal, "13 runner units exceed its 8 physical core"):
                self.cp.check_runner_capacity("p-ci", probe, 1, "4g")

    def test_a_machine_another_route_reads_takes_no_second_route(self):
        self.r.save_inventory_route(str(self.routes), "n-ci", {"kind": "linux", "host": "n", "user": "ci",
                                                               "parent": "m1"})
        with self.assertRaisesRegex(self.cp.Refusal, "record its parent there: `--runner add --host n-ci"):
            self.cp.record_parent("n", "m1", False)
        self.assertEqual(sorted(self.r.inventory_routes(str(self.routes))), ["n-ci"])

    def test_admin_route_reads_the_runner_login_home(self):
        self.assertIn('getent passwd "$CI_INVENTORY_USER"', self.r.HOST_INVENTORY_SH)
        self.assertIn('"$uid" "$home" "$qdir"', self.r.HOST_INVENTORY_SH)

    def test_ssh_alias_write_replaces_the_config_whole(self):
        self.cfg.write_text("Host other\n    HostName other.invalid\n")
        before = sorted(p.name for p in self.cfg.parent.iterdir())
        with patch.object(self.r, "_check_ssh_alias", side_effect=ValueError("bad candidate")):
            with self.assertRaisesRegex(ValueError, "bad candidate"):
                self.r.ensure_ssh_alias("box-ci", "box.invalid", dry=False)
        self.assertEqual(self.cfg.read_text(), "Host other\n    HostName other.invalid\n")
        self.assertEqual(sorted(p.name for p in self.cfg.parent.iterdir()), before)

    def test_a_person_with_linked_dotfiles_does_not_refuse_the_host(self):
        # the landing review of 2026-12-06: a regular account's linked .config refused every add
        selected, person = self.case / "acct-a", self.case / "acct-person"
        self.unit(selected, "one", "4g")
        dot = self.case / "dotfiles-config"
        dot.mkdir()
        person.mkdir()
        (person / ".config").symlink_to(dot, target_is_directory=True)
        self.assertEqual([r["name"] for r in self.collect([(1005, selected), (1001, person)])["runners"]], ["one"])
        # a linked .config that holds runner units is still refused
        (dot / "containers/systemd").mkdir(parents=True)
        (dot / "containers/systemd/ci-runner-two.container").write_text("[Container]\nPodmanArgs=--memory=4g\n")
        with self.assertRaisesRegex(ValueError, "linked runner"):
            self.collect([(1005, selected), (1001, person)])

    def test_add_raises_slots_to_the_highest_instance_and_refuses_an_empty_base_row(self):
        _, slots, install = self.add_context(self.fleet(), runners=[{"name": "lnx"}, {"name": "lnx-2"}])
        self.caps.write_text(json.dumps({"buildbox": ["linux-share"], "lnx": ["linux-share"]}))
        with contextlib.redirect_stdout(io.StringIO()):
            self.cp.add_on_host(".", "acme/demo", "buildbox", 2, False, name="lnx", _check_trust=False)
        self.assertEqual([c.args[2].instance for c in install.call_args_list], [3, 4])
        self.assertEqual([c.args[2] for c in slots.call_args_list], [4, 4])
        self.caps.write_text(json.dumps({"buildbox": ["linux-share"], "lnx": []}))
        with self.assertRaisesRegex(self.cp.Refusal, "lnx with no capabilities"):
            self.cp._validate_add_caps_and_labels("buildbox", None, "lnx")

    def test_add_reads_no_abbreviated_flag(self):
        with patch.object(self.cp, "runner_add_cmd") as add, contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                self.cp.main([".", "--runner", "add", "2", "--new", "linux", "--par", "box"])
        add.assert_not_called()

    def test_uncapped_units_are_capped_one_reinstall_at_a_time(self):
        inv = {"current_uid": 1005, "runners": [{"uid": 1005, "name": n, "memory": 0, "uncapped": True}
                                               for n in ("a", "b")]}
        self.cp.capacity_check("h", inv, 4, 32 * self.r.GB, 1, "4g", replace_name="a")
        self.cp.capacity_check("h", inv, 4, 32 * self.r.GB, 1, "4g", replace_name="b")
        with self.assertRaisesRegex(self.cp.Refusal, "a, b carry no memory cap"):
            self.cp.capacity_check("h", inv, 4, 32 * self.r.GB, 1, "4g")

    def test_a_slots_file_that_does_not_read_refuses_an_add_write(self):
        bad = self.case / "slots"
        bad.write_bytes(b"box:2\n\xff\n")
        with self.assertRaisesRegex(ValueError, "unreadable"):
            self.r.upsert_slots(str(bad), "box", 3, dry=True)

    def test_guard_overflow_needs_the_endpoint_words(self):
        hosts = " ".join("n%d" % i for i in range(23))
        listing = 'for h in %s; do ssh "$h" "echo $h; ls ~ci/actions-runners"; done' % hosts
        self.assertIsNone(self.hook.runner_token_cmd(listing))
        tuple_call = ('python3 -c \'import subprocess; subprocess.run(("gh", "api", "-X", "POST", '
                      '"repos/o/r/actions/runners/registration-token"))\'')
        self.assertTrue(self.hook.runner_token_cmd(tuple_call))
        self.assertTrue(self.hook.runner_token_cmd("n=$((1<<2)); gh api -X POST repos/o/r/actions/runners/remove-token"))

    def test_add_labels_come_from_the_caps_row_never_own_labels(self):
        table = {"box": ["linux-share"]}
        with self.assertRaisesRegex(self.cp.Refusal, "never by --labels"):
            self.cp._add_labels_for("box", "box", "box", ["self-hosted", "Linux", "box"], table)
        self.assertEqual(self.cp._add_labels_for("box", "box", "box", ["self-hosted", "Linux"], table),
                         ["self-hosted", "Linux", "linux-share"])

    def test_add_refuses_an_unattended_caller_but_lists_and_dry_runs(self):
        with patch.object(self.cp, "slug", return_value="acme/demo"), \
                patch.object(self.cp, "add_on_host") as add, patch.object(self.cp, "add_list") as listing, \
                patch.dict(os.environ, {"CLAUDE_UNATTENDED": "1"}):
            for kw in ({"host": "buildbox"}, {"new_kind": "linux", "new_alias": "box"}):
                with self.assertRaisesRegex(self.cp.Refusal, "an unattended caller is refused it"):
                    self.cp.runner_add_cmd(".", 1, False, **kw)
            self.cp.runner_add_cmd(".", 1, True, host="buildbox")
            self.cp.runner_add_cmd(".", None, False)
        add.assert_called_once()
        listing.assert_called_once()

    def test_admin_or_parent_without_a_count_records_only(self):
        with patch.object(self.cp, "slug", return_value="acme/demo"), \
                patch.object(self.cp, "record_admin") as admin, patch.object(self.cp, "record_parent") as parent, \
                patch.object(self.cp, "add_on_host") as add:
            self.cp.runner_add_cmd(".", None, False, host="buildbox", admin="buildbox-admin")
            self.cp.runner_add_cmd(".", None, False, host="buildbox", parent="laptop")
            add.assert_not_called()
            self.cp.runner_add_cmd(".", 2, False, host="buildbox", admin="buildbox-admin")
            add.assert_called_once()
        self.assertEqual(admin.call_count, 2)
        parent.assert_called_once()

    def test_a_provisioning_timeout_is_a_refusal_naming_the_half_done_state(self):
        with patch.object(self.r.subprocess, "run", side_effect=subprocess.TimeoutExpired("ssh", 1)):
            rc, _, err = self.r.provision_via_ssh("box", "true", "")
        self.assertEqual(rc, 124)
        self.assertIn("dpkg --configure -a", err)

    def test_new_mac_refuses_a_stopped_vm_before_provisioning(self):
        info = {"system": "Darwin", "phys_cpus": 8, "mem_bytes": 64 * self.r.GB,
                "vm_status": "Stopped", "vm_ssh_port": 60022}
        with patch.object(self.r, "ssh_alias_conflict", return_value=None), \
                patch.object(self.r, "ssh_probe_mac", return_value=info), \
                patch.object(self.cp, "config_key", return_value=[]):
            with self.assertRaisesRegex(self.cp.Refusal, "is Stopped: start it there"):
                self.cp._preflight_new_mac("acme/demo", "mac", "mac-ci", 1, 60022, ("3", "4g"))

    def test_new_linux_on_a_vm_with_no_parent_refuses_before_provisioning(self):
        guest = self.cp.Probe(False, "arm64", "Linux", None, phys_cpus=8, mem_bytes=32 * self.r.GB,
                              units=0, mac_guest=True)
        ep = {"hostname": "box", "port": 22, "proxy_jump": None, "identity_files": []}
        self.caps.write_text(json.dumps({"box-ci": ["linux-share"]}))
        with patch.object(self.r, "read_local_pubkey_info", return_value=("ssh-ed25519 AAAA", None)), \
                patch.object(self.r, "resolve_ssh_endpoint", return_value=ep), \
                patch.object(self.r, "ssh_alias_conflict", return_value=None), \
                patch.object(self.cp, "configured", return_value=guest), \
                patch.object(self.r, "ssh_probe_guest", return_value={"guest_units": 0, "guest_login_is_ci": 1}), \
                patch.object(self.cp, "aggregate_inventory", return_value=self.fleet()), \
                patch.object(self.cp, "runner_limits", return_value=("3", "4g")), \
                patch.object(self.cp, "refuse_forks"), patch.object(self.cp, "warn_writers"), \
                patch.object(self.r, "provision_via_ssh") as prov:
            with self.assertRaisesRegex(self.cp.Refusal, "no parent host is recorded"):
                self.cp.add_new_linux(".", "acme/demo", "box", 1, False)
        prov.assert_not_called()

    def test_parent_and_admin_take_the_space_form(self):
        for flag in ("--parent", "--admin"):
            with self.subTest(flag=flag):
                self.assertEqual(self.r.parse_add_args(
                    [".", "--runner", "add", "2", "--host", "g", flag, "mac"], [], None), (".", 2, None))

    def test_recorded_parent_keeps_the_route_login(self):
        with patch.object(self.r, "ssh_parent_hardware",
                          return_value={"system": "Linux", "phys_cpus": 8, "mem_bytes": 64 * self.r.GB}), \
                contextlib.redirect_stdout(io.StringIO()):
            self.cp.record_parent("buildbox", "bigbox", False)
        self.cp.PARENT_OVERRIDE.clear()
        self.assertNotIn("user", self.cp.inventory_route("buildbox"))
        with patch.object(self.r, "ssh_host_inventory", return_value=self.fleet()) as read:
            self.cp.aggregate_inventory("buildbox")
        read.assert_called_once_with("buildbox", runner_user=None)

    def test_add_without_a_caps_row_refuses_before_any_probe(self):
        self.caps.write_text(json.dumps({"other": ["linux-share"], "buildbox": []}))
        _, slots, install = self.add_context(self.fleet())
        with self.assertRaisesRegex(self.cp.Refusal, "registers by its capabilities|buildbox with no capabilities"):
            self.cp.add_on_host(".", "acme/demo", "buildbox", 1, False, _check_trust=False)
        self.cp.configured.assert_not_called()
        slots.assert_not_called()
        install.assert_not_called()

    def test_new_guest_alias_is_checked_before_provisioning(self):
        for fn in (self.cp.add_new_mac, self.cp.add_new_linux):
            with self.subTest(fn=fn.__name__), patch.object(self.cp, "refuse_forks") as forks:
                with self.assertRaisesRegex(self.cp.Refusal, "invalid guest ssh alias"):
                    fn(".", "acme/demo", "studio", 1, False, host_override="ci@guest")
                forks.assert_not_called()

    def test_saved_lima_route_uses_admin_guest_connection(self):
        self.save_mac_route()
        with patch.object(self.r, "ssh_lima_inventory", return_value=self.fleet()) as read, \
                patch.object(self.r, "ssh_host_inventory") as isolated:
            self.cp.aggregate_inventory("buildbox")
        read.assert_called_once_with("laptop", "/approved/limactl", runner_user="ci")
        isolated.assert_not_called()
        self.assertEqual(self.routes.stat().st_mode & 0o777, 0o600)

    def test_damaged_saved_routes_refuse_instead_of_losing_parent_limits(self):
        self.routes.parent.mkdir(parents=True, exist_ok=True)
        for raw in ("{", "[]", '{"buildbox": {"kind": "lima", "host": "laptop"}}'):
            self.routes.write_text(raw)
            with self.subTest(raw=raw), self.assertRaises(self.cp.Refusal):
                self.cp.aggregate_inventory("buildbox")

    def test_incomplete_inventory_refuses_before_installing(self):
        for tail in ("", "units broken\n", "units 0\nunits_unread\n"):
            with self.subTest(tail=tail), patch.object(self.cp, "ssh_runner", return_value=(0, "absent x86_64 Linux\n" + tail)), \
                    patch.object(self.cp, "_install_linux_unit") as install, patch.object(self.r, "upsert_slots") as slots:
                with self.assertRaisesRegex(self.cp.Refusal, "inventory unreadable"):
                    self.cp.add_on_host(".", "acme/demo", "buildbox", 1, False, _check_trust=False)
                install.assert_not_called()
                slots.assert_not_called()

    def mac_preflight(self, units, count, alias_exists):
        info = {"system": "Darwin", "phys_cpus": 4, "mem_bytes": 128 * self.r.GB,
                "vm_status": "Running", "vm_cpus": 16, "vm_mem_gb": 100,
                "guest_units": units, "guest_phys_cpus": 16, "guest_mem_bytes": 100 * self.r.GB,
                "host_inventory": self.fleet([(1005, "runner-%d" % i, 12) for i in range(units)])}
        probe = self.cp.Probe(False, "arm64", "Linux", None, phys_cpus=16,
                              mem_bytes=100 * self.r.GB, units=units)
        with patch.object(self.r, "ssh_alias_conflict", return_value=None), \
                patch.object(self.r, "ssh_probe_mac", return_value=info), \
                patch.object(self.r, "parse_ssh_alias_block", return_value={} if alias_exists else None), \
                patch.object(self.cp, "configured", return_value=probe):
            return self.cp._preflight_new_mac("acme/demo", "laptop", "laptop-ci", count, 60022, ("3", "12g"))

    def test_existing_vm_must_fit_parent_physical_cores(self):
        for alias_exists in (False, True):
            with self.subTest(alias_exists=alias_exists), self.assertRaisesRegex(self.cp.Refusal, "5 runner units exceed its 4 physical core"):
                self.mac_preflight(3, 2, alias_exists)

    def test_new_mac_counts_the_macs_other_guests_before_provisioning(self):
        # the landing review of 2026-12-06: a Mac another recorded guest fills was provisioned first
        self.r.save_inventory_route(str(self.routes), "hand-vm", {"kind": "linux", "host": "hand-vm",
                                                                  "user": "ci", "parent": "laptop"})
        info = {"system": "Darwin", "phys_cpus": 4, "mem_bytes": 128 * self.r.GB}
        with patch.object(self.r, "ssh_alias_conflict", return_value=None), \
                patch.object(self.r, "ssh_probe_mac", return_value=info), \
                patch.object(self.cp, "aggregate_inventory",
                             return_value=self.fleet([(1005, "r%d" % i, 4) for i in range(3)])):
            with self.assertRaisesRegex(self.cp.Refusal, "laptop: 5 runner units exceed its 4 physical core"):
                self.cp._preflight_new_mac("acme/demo", "laptop", "laptop-ci", 2, 60022, ("3", "4g"))
            self.cp._preflight_new_mac("acme/demo", "laptop", "laptop-ci", 1, 60022, ("3", "4g"))

    def test_existing_vm_at_parent_core_limit_fits(self):
        for alias_exists in (False, True):
            with self.subTest(alias_exists=alias_exists):
                self.mac_preflight(3, 1, alias_exists)

    def test_started_vm_is_checked_against_parent_before_install(self):
        info = {"arch": "arm64", "phys_cpus": 4, "mem_bytes": 128 * self.r.GB,
                "limactl": "limactl", "vm_status": "Stopped"}
        guest = self.cp.Probe(False, "arm64", "Linux", None, phys_cpus=16,
                              mem_bytes=100 * self.r.GB, units=3)
        with contextlib.ExitStack() as stack:
            for name, value in (("_validate_add_caps_and_labels", None), ("refuse_forks", None), ("warn_writers", None),
                                ("_preflight_new_mac", (info, 16, 100)), ("configured", guest)):
                stack.enter_context(patch.object(self.cp, name, return_value=value))
            install = stack.enter_context(patch.object(self.cp, "add_on_host"))
            stack.enter_context(patch.object(self.r, "read_local_pubkey_info", return_value=("ssh-ed25519 AAAA", None)))
            stack.enter_context(patch.object(self.r, "provision_via_ssh", return_value=(0, "LIMACTL /verified/limactl\n", "")))
            stack.enter_context(patch.object(self.r, "ensure_ssh_alias", return_value=(True, "wrote alias")))
            stack.enter_context(patch.object(self.r, "ensure_known_hosts", return_value=0))
            stack.enter_context(patch.object(self.cp, "aggregate_inventory", return_value=self.fleet([
                (1005, "runner-%d" % i, 12) for i in range(3)])))
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(self.cp.Refusal, "5 runner units exceed its 4 physical core"):
                self.cp.add_new_mac(".", "acme/demo", "laptop", 2, False)
            install.assert_not_called()

    def test_linux_alias_keeps_selected_private_identity(self):
        selected, admin = str(self.case / "ci-key"), str(self.case / "admin-key")
        public = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITestKey"
        probe = self.cp.Probe(False, "x86_64", "Linux", None, phys_cpus=8, mem_bytes=128 * self.r.GB)
        with contextlib.ExitStack() as stack:
            for name, value in (("_validate_add_caps_and_labels", None), ("refuse_forks", None), ("warn_writers", None),
                                ("configured", probe), ("add_on_host", None)):
                stack.enter_context(patch.object(self.cp, name, return_value=value))
            stack.enter_context(patch.object(self.r, "read_local_pubkey_info", return_value=(public, selected)))
            stack.enter_context(patch.object(self.r, "resolve_ssh_endpoint", return_value={
                "hostname": "example.invalid", "port": 2222, "proxy_jump": None, "identity_files": [admin]}))
            stack.enter_context(patch.object(self.r, "ssh_alias_conflict", return_value=None))
            stack.enter_context(patch.object(self.r, "ssh_probe_guest", return_value={"guest_units": 0, "guest_login_is_ci": 0}))
            stack.enter_context(patch.object(self.r, "parse_ssh_alias_block", return_value=None))
            stack.enter_context(patch.object(self.cp, "aggregate_inventory", return_value=self.fleet()))
            provision = stack.enter_context(patch.object(self.r, "provision_via_ssh", return_value=(0, "", "")))
            alias = stack.enter_context(patch.object(self.r, "ensure_ssh_alias", return_value=(True, "wrote alias")))
            with contextlib.redirect_stdout(io.StringIO()):
                self.cp.add_new_linux(".", "acme/demo", "buildbox", 1, False)
        self.assertIn(public, provision.call_args.args[1])
        self.assertEqual(alias.call_args.kwargs["identity_files"], [selected, admin])
        self.assertEqual(self.cp.inventory_route("buildbox-ci"), {"kind": "linux", "host": "buildbox", "user": "ci"})

    def new_linux(self, alias, count, inv, probe, hw=None):
        """add_new_linux with every host read stubbed: `inv` maps a host to its runner count (4 GB caps)."""
        fleet = {h: self.fleet([(1005, "%s-r%d" % (h, i), 4) for i in range(n)]) for h, n in inv.items()}
        with contextlib.ExitStack() as stack:
            for name, value in (("_validate_add_caps_and_labels", None), ("refuse_forks", None), ("warn_writers", None),
                                ("configured", probe), ("add_on_host", None)):
                stack.enter_context(patch.object(self.cp, name, return_value=value))
            stack.enter_context(patch.object(self.r, "read_local_pubkey_info", return_value=("ssh-ed25519 AAAA", None)))
            stack.enter_context(patch.object(self.r, "resolve_ssh_endpoint", return_value={
                "hostname": "example.invalid", "port": 22, "proxy_jump": None, "identity_files": []}))
            stack.enter_context(patch.object(self.r, "ssh_alias_conflict", return_value=None))
            stack.enter_context(patch.object(self.r, "ssh_probe_guest", return_value={"guest_units": 0, "guest_login_is_ci": 0}))
            stack.enter_context(patch.object(self.r, "parse_ssh_alias_block", return_value=None))
            stack.enter_context(patch.object(self.r, "ssh_parent_hardware", return_value=hw or {
                "system": "Linux", "phys_cpus": 8, "mem_bytes": 128 * self.r.GB}))
            reads = []
            stack.enter_context(patch.object(self.cp, "aggregate_inventory", side_effect=lambda h: (
                reads.append(h), fleet.get(h, self.fleet()))[1]))
            provision = stack.enter_context(patch.object(self.r, "provision_via_ssh", return_value=(0, "", "")))
            stack.enter_context(patch.object(self.r, "ensure_ssh_alias", return_value=(True, "wrote alias")))
            with contextlib.redirect_stdout(io.StringIO()):
                self.cp.add_new_linux(".", "acme/demo", alias, count, False)
        return provision, reads

    def test_new_linux_vm_hint_names_new_linux_and_its_route_is_read_once(self):
        # the landing review of 2026-12-06: the hint said `--host n`, the route it saved counted n twice, and a
        # route by another name on n made the hints loop
        vm = self.cp.Probe(False, "x86_64", "Linux", None, phys_cpus=8, mem_bytes=128 * self.r.GB, mac_guest=True)
        with self.assertRaisesRegex(self.cp.Refusal, "record it with `--runner add 1 --new linux n --parent"):
            self.new_linux("n", 1, {"n": 4}, vm)
        self.r.save_inventory_route(str(self.routes), "n-run", {"kind": "linux", "host": "n", "user": "runner",
                                                                "parent": "m1"})
        provision, reads = self.new_linux("n", 1, {"n": 4}, vm)     # 5 of 8 at m1: n read once
        provision.assert_called_once()
        self.assertEqual(reads.count("n") + reads.count("n-run"), 1)
        self.assertEqual(self.cp.inventory_route("n-ci").get("parent"), "m1")

    def test_new_linux_counts_an_unrouted_linux_parent(self):
        self.r.save_inventory_route(str(self.routes), "g-ci", {"kind": "linux", "host": "g", "user": "ci",
                                                               "parent": "p"})
        six = self.fleet([(1005, "p-r%d" % i, 4) for i in range(6)])
        two = self.fleet([(1005, "g-r%d" % i, 4) for i in range(2)])
        probe = self.cp.Probe(False, "x86_64", "Linux", None, phys_cpus=16, mem_bytes=128 * self.r.GB, units=0)
        with patch.object(self.cp, "aggregate_inventory", side_effect=lambda h: {"p": six, "g-ci": two}[h]), \
                patch.object(self.r, "ssh_parent_hardware", return_value={
                    "system": "Linux", "phys_cpus": 8, "mem_bytes": 128 * self.r.GB}):
            with self.assertRaisesRegex(self.cp.Refusal, "p: 10 runner units exceed its 8 physical core"):
                self.cp.check_runner_capacity("g-ci", probe, 2, "4g")
        # an `--admin` route p {host p-admin}: its guest under `--parent p` counts it too, from either side
        self.r.save_inventory_route(str(self.routes), "p", {"kind": "linux", "host": "p-admin", "user": "ci"})
        with patch.object(self.cp, "aggregate_inventory", side_effect=lambda h: {"p": six, "g-ci": two}[h]), \
                patch.object(self.r, "ssh_parent_hardware", return_value={
                    "system": "Linux", "phys_cpus": 8, "mem_bytes": 128 * self.r.GB}):
            with self.assertRaisesRegex(self.cp.Refusal, "p: 10 runner units exceed its 8 physical core"):
                self.cp.check_runner_capacity("g-ci", probe, 2, "4g")
            small = self.cp.Probe(False, "x86_64", "Linux", None, phys_cpus=8, mem_bytes=128 * self.r.GB, units=0)
            with self.assertRaisesRegex(self.cp.Refusal, "9 runner units exceed its 8 physical core"):
                self.cp.check_runner_capacity("p", small, 1, "4g")

    def test_new_linux_on_a_machine_another_route_reads_counts_it_once(self):
        self.r.save_inventory_route(str(self.routes), "box-run", {"kind": "linux", "host": "box", "user": "runner"})
        probe = self.cp.Probe(False, "x86_64", "Linux", None, phys_cpus=6, mem_bytes=128 * self.r.GB, units=3)
        provision, _ = self.new_linux("box", 1, {"box": 3, "box-run": 3}, probe)   # 4 of 6, not 7
        provision.assert_called_once()

    def test_selected_default_private_key_is_retained(self):
        keys = self.case / ".ssh"
        keys.mkdir()
        private = keys / "id_ed25519"
        private.touch()
        public = keys / "id_ed25519.pub"
        public.write_text("ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITestKey\n")
        with patch.dict(os.environ, {"HOME": str(self.case), "REGATTA_CI_SSH_KEY": str(public)}):
            self.assertEqual(self.r.read_local_pubkey_info()[1], str(private))

    def effective(self, alias):
        result = subprocess.run(["ssh", "-G", "-F", str(self.cfg), alias], stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, timeout=10, check=True)
        return dict(line.split(None, 1) for line in result.stdout.splitlines() if len(line.split(None, 1)) == 2)

    def test_generated_alias_precedes_wildcard_and_global_defaults(self):
        for defaults in ("Host *\n    User admin\n    Port 2222\n    ProxyJump jump\n", "User admin\nPort 2222\nHost *\n"):
            with self.subTest(defaults=defaults):
                self.cfg.write_text(defaults)
                before = self.effective("other")
                self.r.ensure_ssh_alias("buildbox-ci", "example.invalid")
                actual = self.effective("buildbox-ci")
                self.assertEqual([actual[k] for k in ("hostname", "user", "port")], ["example.invalid", "ci", "22"])
                self.assertEqual(actual.get("proxyjump", "none"), "none")
                self.assertFalse(self.r.ensure_ssh_alias("buildbox-ci", "example.invalid")[0])
                after = self.effective("other")
                self.assertEqual([before[k] for k in ("hostname", "user", "port")], [after[k] for k in ("hostname", "user", "port")])
                self.assertEqual(before.get("proxyjump"), after.get("proxyjump"))

    def test_generated_alias_validates_proxyjump_and_nondefault_port(self):
        self.cfg.write_text("Host *\n    User admin\n    Port 2222\n    ProxyJump old-jump\n")
        self.r.ensure_ssh_alias("laptop-ci", "127.0.0.1", port=60022, proxy_jump="laptop")
        actual = self.effective("laptop-ci")
        self.assertEqual((actual["hostname"], actual["user"], actual["port"], actual["proxyjump"]),
                         ("127.0.0.1", "ci", "60022", "laptop"))
        self.assertFalse(self.r.ensure_ssh_alias("laptop-ci", "127.0.0.1", port=60022, proxy_jump="laptop")[0])

    def test_shadowed_existing_alias_refuses(self):
        self.cfg.write_text("Host *\n    User admin\n    Port 2222\nHost buildbox-ci\n    HostName example.invalid\n    User ci\n    Port 22\n")
        with self.assertRaisesRegex(ValueError, "effective user"):
            self.r.ensure_ssh_alias("buildbox-ci", "example.invalid")

    def test_existing_alias_gains_the_selected_identity(self):
        selected, admin = str(self.case / "ci-key"), str(self.case / "admin-key")
        self.cfg.write_text("Host buildbox-ci\n    HostName example.invalid\n    User ci\n    Port 22\n    IdentityFile " + admin + "\n")
        self.assertTrue(self.r.ensure_ssh_alias("buildbox-ci", "example.invalid", identity_files=[selected, admin])[0])
        actual = self.r._check_ssh_alias("buildbox-ci", str(self.cfg), "example.invalid", "ci", None, None)
        self.assertEqual(actual[0], selected)
        self.assertIn(admin, actual)
        self.assertFalse(self.r.ensure_ssh_alias("buildbox-ci", "example.invalid", identity_files=[selected, admin])[0])

    def test_invalid_effective_config_is_not_written(self):
        self.cfg.write_text("Host *\n    User admin\n")
        before = self.cfg.read_text()
        with patch.object(self.r.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "", "bad config")):
            with self.assertRaisesRegex(ValueError, "could not validate"):
                self.r.ensure_ssh_alias("buildbox-ci", "example.invalid")
        self.assertEqual(self.cfg.read_text(), before)

    def test_reader_heredoc_substitutions_are_executable(self):
        bins = self.case / "bin"
        bins.mkdir()
        marker = self.case / "called"
        self.executable(bins, "gh", 'echo called >> "$MARKER"\n')
        endpoint = "gh api repos/o/r/actions/runners/registration-token"
        command = "cat <<EOF\n$(" + endpoint + ")\nEOF\n"
        env = dict(os.environ, PATH=str(bins) + ":" + os.environ["PATH"], MARKER=str(marker))
        subprocess.run(["bash", "-c", command], env=env, capture_output=True, timeout=10, check=True)
        self.assertTrue(marker.is_file())
        self.assertIsNotNone(self.hook.runner_token_cmd(command))

    def test_reader_heredoc_guard_text_forms(self):
        endpoint = "gh api repos/o/r/actions/runners/remove-token"
        for substitution in ("$(" + endpoint + ")", "`" + endpoint + "`", "$(echo \"$(" + endpoint + ")\")", "'$(" + endpoint + ")'"):
            for reader in ("cat", "grep x"):
                with self.subTest(reader=reader, substitution=substitution):
                    self.assertIsNotNone(self.hook.runner_token_cmd(reader + " <<EOF\n" + substitution + "\nEOF\n"))

    def test_quoted_reader_heredocs_remain_literal(self):
        body = "$(gh api repos/o/r/actions/runners/registration-token)"
        for delimiter in ("'EOF'", '"EOF"', r"\EOF"):
            with self.subTest(delimiter=delimiter):
                self.assertIsNone(self.hook.runner_token_cmd("cat <<" + delimiter + "\n" + body + "\nEOF\n"))

    def test_quoted_heredoc_mentions_do_not_hide_later_commands(self):
        endpoint = "gh api repos/o/r/actions/runners/registration-token"
        for header in (r"echo 'literal <<\EOF'", r'echo "literal <<\EOF"', r"# literal <<\EOF"):
            with self.subTest(header=header):
                self.assertIsNotNone(self.hook.runner_token_cmd(header + "\n" + endpoint))

    def test_commands_after_heredocs_are_still_inspected(self):
        endpoint = "gh api repos/o/r/actions/runners/registration-token"
        for delimiter in ("EOF", "'EOF'", r"\EOF"):
            with self.subTest(delimiter=delimiter):
                command = "cat <<" + delimiter + "\nliteral text\nEOF\n" + endpoint
                self.assertIsNotNone(self.hook.runner_token_cmd(command))

    def test_guard_retains_reassigned_values_including_nested_shells(self):
        suffix = "repos/o/r/actions/runners/$E"
        for command in (
            "E=registration-token; gh api -X POST " + suffix + "; E=unrelated",
            "E=unrelated; E=remove-token; gh api " + suffix + "; E=other",
            "for E in registration-token remove-token; do gh api " + suffix + "; done; E=other",
            "E=registration-token; export E; bash -c 'gh api " + suffix + "; E=unrelated'",
            "; ".join("E=unused%d" % i for i in range(20)) + "; E=registration-token; gh api " + suffix + "; E=last",
            "; ".join("E=unused%d" % i for i in range(513)) + "; E=registration-token; gh api " + suffix + "; E=last",
        ):
            with self.subTest(command=command):
                self.assertIsNotNone(self.hook.runner_token_cmd(command))
        for command in ("git commit -m 'E=registration-token; E=unrelated'", "echo 'E=registration-token'", "gh api repos/o/r/actions/runners"):
            self.assertIsNone(self.hook.runner_token_cmd(command))

    def test_reassigned_guard_case_really_requests_the_token(self):
        bins = self.case / "bin"
        bins.mkdir()
        called = self.case / "called"
        self.executable(bins, "gh", 'printf "%s\\n" "$*" >> "$CALLED"\n')
        command = "E=registration-token; gh api -X POST repos/o/r/actions/runners/$E; E=unrelated"
        subprocess.run(["bash", "-c", command], env=dict(os.environ, CALLED=str(called), PATH=str(bins) + ":" + os.environ["PATH"]),
                       capture_output=True, text=True, timeout=10, check=True)
        self.assertIn("actions/runners/registration-token", called.read_text())
        self.assertIsNotNone(self.hook.runner_token_cmd(command))

    def lima_fixture(self):
        bins = self.case / "bin"
        bins.mkdir()
        pinned = self.case / "pinned"
        pinned.write_text("#!/bin/sh\necho pinned\n")
        pinned.chmod(0o755)
        archive = self.case / "release.tar.gz"
        with tarfile.open(archive, "w:gz") as out:
            out.add(pinned, arcname="bin/limactl")
        sha = hashlib.sha256(archive.read_bytes()).hexdigest()
        sums = self.case / "SHA256SUMS"
        sums.write_text(sha + "  lima-2.3.0-Darwin-arm64.tar.gz\n")
        self.executable(bins, "curl", '''while [ $# -gt 0 ]; do
  case "$1" in -o) output=$2; shift 2 ;; --retry) shift 2 ;; -*) shift ;; *) url=$1; shift ;; esac
done
case "$url" in */SHA256SUMS) cp "$SUMS" "$output" ;; *) cp "$ARCHIVE" "$output" ;; esac
echo download >> "$DOWNLOADS"
''')
        env = dict(os.environ, HOME=str(self.case / "client"), PATH=str(bins) + ":" + os.environ["PATH"],
                   SUMS=str(sums), ARCHIVE=str(archive), DOWNLOADS=str(self.case / "downloads"))
        tpl = self.r.load_lima_template()
        tpl["sha256"]["arm64"] = sha
        return tpl, env

    def run_lima(self, script, env):
        # This checks integrity and fallback, not speed: several shasum/tar processes share a busy CI host.
        return subprocess.run(["bash", "-euo", "pipefail", "-c", script + '\n"$limactl" --version\n'],
                              env=env, capture_output=True, text=True, timeout=60, check=True).stdout

    def test_unknown_lima_and_modified_managed_binary_use_verified_fallback(self):
        tpl, env = self.lima_fixture()
        unknown = self.case / "unrelated-limactl"
        unknown.write_text("#!/bin/sh\necho unrelated\n")
        unknown.chmod(0o755)
        script = self.r.remote_lima_install_script("arm64", tpl, str(unknown))
        self.assertEqual(self.run_lima(script, env).strip(), "pinned")
        managed = Path(env["HOME"]) / ".local/lima/bin/limactl"
        managed.write_text("#!/bin/sh\necho changed\n")
        before = (self.case / "downloads").read_text()
        self.assertEqual(self.run_lima(script, env).strip(), "pinned")
        self.assertEqual((self.case / "downloads").read_text(), before)

    def test_balloon_lima_requires_a_matching_pin_at_use_time(self):
        tpl, env = self.lima_fixture()
        balloon = self.case / "balloon-limactl"
        balloon.write_text("#!/bin/sh\necho balloon\n")
        balloon.chmod(0o755)
        sha = hashlib.sha256(balloon.read_bytes()).hexdigest()
        script = self.r.remote_lima_install_script("arm64", tpl, str(balloon), balloon_sha256=sha)
        self.assertEqual(self.run_lima(script, env).strip(), "balloon")
        self.assertFalse((self.case / "downloads").exists())
        balloon.write_text("#!/bin/sh\necho replaced\n")
        self.assertEqual(self.run_lima(script, env).strip(), "pinned")


class RunnerSlotsResolver(unittest.TestCase):
    """Focused S6 regressions for read-only `wharf/linux-runner-slots` resolution."""

    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory(prefix="runner-slots-")
        cls.T = Path(cls.scratch.name)
        cls.environment = patch.dict(os.environ, {
            "HOME": str(cls.T / "client"),
            "REGATTA_CONFIG": str(cls.T / "config"),
            "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
        })
        cls.environment.start()
        Path(os.environ["HOME"]).mkdir()
        Path(os.environ["REGATTA_CONFIG"]).mkdir()
        sys.path.insert(0, str(MOD.parent / "regatta/tests"))
        import own_config
        own_config.own(str(cls.T), "test_runner_add.py")
        cls.cp = load("runner_slots_cases", MOD / "bin/ci-provider")
        cls.r = cls.cp.runner_add
        cls.cfg_patch = patch.object(cls.cp.common, "CONFIG", cls.T / "config")
        cls.cfg_patch.start()

    @classmethod
    def tearDownClass(cls):
        cls.cfg_patch.stop()
        cls.environment.stop()
        cls.scratch.cleanup()

    def setUp(self):
        self.cfg = Path(tempfile.mkdtemp(dir=self.T))

    def write(self, rel, text):
        path = self.cfg / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def resolve(self, alias, fleet_host="box"):
        return self.r.resolve_slots(str(self.cfg), alias, fleet_host=fleet_host)

    def test_both_spellings_mixed_case_and_fleet_normalization(self):
        self.write("wharf/ci-runner-local", "Box-CI\n")
        self.write("wharf/linux-runner-slots", "BOX-CI:3\n")
        self.write("live/wharf/linux-runner-slots", "Box-01:0\n")
        for query in ("box-01", "BOX-01", "box-ci", "Box-CI"):
            res = self.resolve(query, fleet_host="Box_01")
            self.assertEqual(res.count, 0)
            self.assertEqual(res.source, "live")
            self.assertEqual(res.winner.key, "Box-01")
            self.assertEqual(res.base_entry.key, "BOX-CI")
            self.assertEqual(res.base_entry.count, 3)
            self.assertEqual(res.local_alias, "Box-CI")
            self.assertEqual(res.fleet_host, "box-01")

        # Reverse direction: live positive over base zero via the local SSH alias spelling.
        self.write("wharf/linux-runner-slots", "box-01:0\n")
        self.write("live/wharf/linux-runner-slots", "box-ci:4\n")
        for query in ("box-01", "box-ci"):
            res = self.resolve(query, fleet_host="Box.01")
            self.assertEqual(res.count, 4)
            self.assertEqual(res.source, "live")
            self.assertEqual(res.base_entry.count, 0)

    def test_duplicates_first_match_wins_per_layer(self):
        self.write("wharf/ci-runner-local", "box-ci\n")
        self.write("wharf/linux-runner-slots", "Box-CI:2\nbox:5\nbox-ci:bad\n")
        res = self.resolve("box")
        self.assertEqual(res.count, 2)
        self.assertEqual(res.source, "base")
        self.assertEqual(res.winner.key, "Box-CI")

        self.write("live/wharf/linux-runner-slots", "box:0\nbox-ci:7\n")
        res = self.resolve("box-ci")
        self.assertEqual(res.count, 0)
        self.assertEqual(res.source, "live")
        self.assertEqual(res.winner.key, "box")

        # Malformed first match in live faults instead of falling through to second match or base.
        self.write("live/wharf/linux-runner-slots", "box:oops\nbox-ci:2\n")
        with self.assertRaises(self.r.SlotsError) as ctx:
            self.resolve("box-ci")
        self.assertEqual(ctx.exception.kind, "malformed")

    def test_unrelated_hosts_and_missing_local_mapping(self):
        # Without wharf/ci-runner-local, suffix -ci is never inferred.
        self.write("wharf/linux-runner-slots", "box-ci:3\nother-ci:2\nbroken-ci:nope\n")
        self.write("live/wharf/linux-runner-slots", "box:0\n")
        self.assertEqual(self.resolve("box").count, 0)
        self.assertIsNone(self.resolve("box").base_entry)
        self.assertEqual(self.resolve("box-ci").count, 3)
        self.assertEqual(self.resolve("box-ci").source, "base")
        self.assertEqual(self.resolve("other-ci").count, 2)
        self.assertEqual(self.resolve("absent-ci").count, 1)
        self.assertEqual(self.resolve("absent-ci").source, "default")

        # Comment-only wharf/ci-runner-local acts as missing, not ambiguous.
        self.write("wharf/ci-runner-local", "# no runner login here\n\n")
        self.assertEqual(self.resolve("box-ci").count, 3)

    def test_ambiguous_local_mapping_refuses_only_concerned_names(self):
        self.write("wharf/linux-runner-slots", "box-ci:3\nalt-ci:4\nunrelated-ci:2\n")
        for bad_local, concerned in (
            ("box-ci\nalt-ci\n", ("box", "box-ci", "alt-ci")),
            ("box-ci alt-ci\n", ("box", "box-ci", "alt-ci")),
            ("box-ci # inline note\n", ("box", "box-ci")),
            ("box-ci(local)\n", ("box", "box-ci")),
            ('"box-ci"\n', ("box", "box-ci")),
            ("box-ci/alt-ci\n", ("box", "box-ci", "alt-ci")),
            ("-box-ci\n", ("box",)),
        ):
            with self.subTest(bad_local=bad_local):
                self.write("wharf/ci-runner-local", bad_local)
                for name in concerned:
                    with self.assertRaises(self.r.SlotsError) as ctx:
                        self.resolve(name)
                    self.assertEqual(ctx.exception.kind, "local_mapping")
                    self.assertIn("wharf/ci-runner-local", str(ctx.exception))
                # Unrelated aliases still answer normally.
                res = self.resolve("unrelated-ci")
                self.assertEqual(res.count, 2)
                self.assertEqual(res.source, "base")
                self.assertEqual(self.resolve("absent-ci").count, 1)

        # Unreadable wharf/ci-runner-local fails closed for every query.
        local = self.cfg / "wharf/ci-runner-local"
        local.unlink()
        local.symlink_to(self.cfg / "missing-target")
        with self.assertRaises(self.r.SlotsError) as ctx:
            self.resolve("unrelated-ci")
        self.assertEqual(ctx.exception.kind, "unreadable")

    def test_spaced_entries_not_stolen_by_later_leading_colon_or_stray_tokens(self):
        # Findings 1 & 5: lookahead must not steal a spaced entry's value across newlines or comments.
        for text in (
            "box: 0\n:stray\n",
            "box : 0\n:stray\n",
            "box: 0\n# comment\n:stray\n",
            "box:\n0\n#\n:paused\n",
            "box: 0\n: 1\n",
            "box: 0\n# comment\n: 1\n",
        ):
            with self.subTest(text=text):
                self.write("wharf/linux-runner-slots", text)
                res = self.resolve("box", fleet_host="other")
                self.assertEqual(res.count, 0)
                self.assertEqual(res.source, "base")

        # Synthesized phantom key from `other: box\n: 2\n` or trailing tokens on valued lines must never bypass `box: 0`.
        for text in (
            "other: box\n: 2\nbox: 0\n",
            "other: 1 box\n: 2\nbox: 0\n",
            "other:1 box\n:2\nbox:0\n",
            "other:1 box\n: 2\nbox: 0\n",
            "other: 1\n2 box\n: 3\nbox: 0\n",
        ):
            with self.subTest(text=text):
                self.write("wharf/linux-runner-slots", text)
                self.assertEqual(self.resolve("box", fleet_host="other").count, 0)
                with self.assertRaises(self.r.SlotsError) as ctx:
                    self.resolve("other", fleet_host="other")
                self.assertEqual(ctx.exception.kind, "malformed")

        for text in ("box: 1 2\n: 3\n", "box:1 2\n:stray\n", "box: 3 bad\n:stray\n", "box:\n1 2\n:stray\n"):
            with self.subTest(text=text):
                self.write("wharf/linux-runner-slots", text)
                parsed = self.r.parse_slots_text(text, "base", "f")
                self.assertEqual([(e.key, e.count) for e in parsed], [("box", None)])
                with self.assertRaises(self.r.SlotsError) as ctx:
                    self.resolve("box", fleet_host="other")
                self.assertEqual(ctx.exception.kind, "malformed")

        # Standalone key on its own line still forms a valid split entry after a valued entry.
        self.write("wharf/linux-runner-slots", "other: 1\nbox\n: 2\n")
        self.assertEqual(self.resolve("other", fleet_host="none").count, 1)
        self.assertEqual(self.resolve("box", fleet_host="none").count, 2)

        # Finding 6: stray tokens on colon-bearing lines fault continuations and mark lines non-writable.
        entries = self.r.parse_slots_text("box:1\n2 other:3\n", "base", "f")
        self.assertEqual([(e.key, e.raw_value, e.count, e.inline_shared, e.writable) for e in entries], [
            ("box", "1 2", None, True, False),
            ("other", "3", 3, True, False),
        ])
        for text, key in (("stray other:3\n", "other"), (":1 other:3\n", "other"), ("stray box:2\n", "box")):
            with self.subTest(text=text):
                parsed = self.r.parse_slots_text(text, "base", "f")
                self.assertEqual(len(parsed), 1)
                self.assertEqual(parsed[0].key, key)
                self.assertTrue(parsed[0].inline_shared)
                self.assertFalse(parsed[0].writable)

    def test_dangling_ancestor_config_symlinks_fail_closed(self):
        # Finding 3: dangling live, live/wharf, or wharf symlinks must raise unreadable, never fall back.
        self.write("wharf/linux-runner-slots", "box:3\n")
        live_dir = self.cfg / "live"
        live_dir.symlink_to(self.cfg / "missing-live")
        with self.assertRaises(self.r.SlotsError) as ctx:
            self.resolve("box", fleet_host="other")
        self.assertEqual(ctx.exception.kind, "unreadable")
        live_dir.unlink()

        live_dir.mkdir()
        (live_dir / "wharf").symlink_to(self.cfg / "missing-live-wharf")
        with self.assertRaises(self.r.SlotsError) as ctx:
            self.resolve("box", fleet_host="other")
        self.assertEqual(ctx.exception.kind, "unreadable")
        (live_dir / "wharf").unlink()

        (self.cfg / "wharf/linux-runner-slots").unlink()
        (self.cfg / "wharf").rmdir()
        (self.cfg / "wharf").symlink_to(self.cfg / "missing-wharf")
        with self.assertRaises(self.r.SlotsError) as ctx:
            self.resolve("box", fleet_host="other")
        self.assertEqual(ctx.exception.kind, "unreadable")
        (self.cfg / "wharf").unlink()

        # Dangling ancestor above config_dir, trailing-slash config_dir, external/unnormalized live_dir,
        # and default read_slots_layer calls all fail closed.
        broken_parent = self.cfg / "broken-parent"
        broken_parent.symlink_to(self.cfg / "missing-parent")
        with self.assertRaises(self.r.SlotsError) as ctx:
            self.r.resolve_slots(str(broken_parent / "regatta"), "box", fleet_host="other")
        self.assertEqual(ctx.exception.kind, "unreadable")

        dangling_cfg = self.cfg / "dangling-cfg"
        dangling_cfg.symlink_to(self.cfg / "missing-cfg")
        with self.assertRaises(self.r.SlotsError) as ctx:
            self.r.resolve_slots(f"{dangling_cfg}/", "box", fleet_host="other")
        self.assertEqual(ctx.exception.kind, "unreadable")

        self.write("wharf/linux-runner-slots", "box:3\n")
        (self.cfg / "live").rmdir()
        (self.cfg / "live").symlink_to(self.cfg / "missing-live")
        with self.assertRaises(self.r.SlotsError) as ctx:
            self.r.read_slots_layer(str(self.cfg / "live/wharf/linux-runner-slots"), "live")
        self.assertEqual(ctx.exception.kind, "unreadable")
        (self.cfg / "live").unlink()

        dangling_ext_live = self.cfg / "ext-live"
        dangling_ext_live.symlink_to(self.cfg / "missing-ext-live")
        with self.assertRaises(self.r.SlotsError) as ctx:
            self.r.resolve_slots(str(self.cfg), "box", fleet_host="other", live_dir=str(dangling_ext_live))
        self.assertEqual(ctx.exception.kind, "unreadable")

        self.write("live/wharf/linux-runner-slots", "box:2\n")
        (self.cfg / "dangling").symlink_to(self.cfg / "missing-rel")
        with self.assertRaises(self.r.SlotsError) as ctx:
            self.r.resolve_slots(str(self.cfg), "box", fleet_host="other", live_dir="dangling/../live")
        self.assertEqual(ctx.exception.kind, "unreadable")

        old_cwd = os.getcwd()
        try:
            os.chdir(self.cfg)
            with self.assertRaises(self.r.SlotsError) as ctx:
                self.r.read_slots_layer("dangling/../live/wharf/linux-runner-slots", "live")
            self.assertEqual(ctx.exception.kind, "unreadable")
        finally:
            os.chdir(old_cwd)

    def test_comments_split_values_and_spaced_entries(self):
        self.write("wharf/linux-runner-slots", "\n".join([
            "# header box-a:9",
            "box-a:3 # dedicated vm",
            "box-b : 0 (paused by owner)",
            "box-c:",
            "0",
            "box-d",
            ":",
            "4",
            "box-e",
            ":2",
            "box-f:",
            "# note before split value",
            "5",
            "box-g: 3",
            "# note closes valued entry",
            "stray",
        ]) + "\n")
        expected = [("box-a", 3, False), ("box-b", 0, False), ("box-c", 0, True),
                    ("box-d", 4, True), ("box-e", 2, True), ("box-f", 5, True), ("box-g", 3, False)]
        for alias, count, is_split in expected:
            with self.subTest(alias=alias):
                res = self.resolve(alias)
                self.assertEqual(res.count, count)
                self.assertEqual(res.winner.split, is_split)
                self.assertEqual(res.winner.writable, not is_split)
        self.assertEqual(self.resolve("box-a").winner.note, "# dedicated vm")
        self.assertEqual(self.resolve("box-b").winner.note, "(paused by owner)")

    def test_base_spaced_entry_survives_live_override_of_previous_host(self):
        base = self.write("wharf/linux-runner-slots", "a:1\nbox : 0\n")
        live = self.write("live/wharf/linux-runner-slots", "a:0\n")
        res_box = self.resolve("box", fleet_host="other")
        self.assertEqual(res_box.count, 0)
        self.assertEqual(res_box.source, "base")
        self.assertEqual(res_box.winner.key, "box")
        self.assertEqual(res_box.winner.line_index, 1)

        res_a = self.resolve("a", fleet_host="other")
        self.assertEqual(res_a.count, 0)
        self.assertEqual(res_a.source, "live")
        self.assertEqual(res_a.base_entry.key, "a")
        self.assertEqual(res_a.base_entry.count, 1)
        self.assertEqual(base.read_text(encoding="utf-8"), "a:1\nbox : 0\n")
        self.assertEqual(live.read_text(encoding="utf-8"), "a:0\n")

    def test_selected_base_entry_retained_under_live_override_without_touching_files(self):
        self.write("wharf/ci-runner-local", "box-ci\n")
        base = self.write("wharf/linux-runner-slots", "other:2\nbox:1 # keep note\n")
        live = self.write("live/wharf/linux-runner-slots", "box:3\n")
        base_before, live_before = base.read_bytes(), live.read_bytes()

        res = self.resolve("box-ci", fleet_host="box")
        self.assertEqual(res.count, 3)
        self.assertEqual(res.source, "live")
        self.assertEqual(res.winner.key, "box")
        self.assertIsNotNone(res.base_entry)
        self.assertEqual(res.base_entry.key, "box")
        self.assertEqual(res.base_entry.count, 1)
        self.assertEqual(res.base_entry.line_index, 1)
        self.assertEqual(res.base_entry.note, "# keep note")
        self.assertTrue(res.base_entry.writable)
        self.assertEqual(base.read_bytes(), base_before)
        self.assertEqual(live.read_bytes(), live_before)

    def test_malformed_counts_and_unreadable_files_fault(self):
        for bad in ("box:", "box:abc", "box:-1", "box:+1", "box:00", "box:01", "box:1.5",
                    "box:1 2", "box:1\n2", "box: # note\n3", "box:\u0663"):
            with self.subTest(bad=bad):
                self.write("wharf/linux-runner-slots", bad + "\nother:2\n")
                with self.assertRaises(self.r.SlotsError) as ctx:
                    self.resolve("box", fleet_host="other")
                self.assertEqual(ctx.exception.kind, "malformed")
                self.assertIn("wharf/linux-runner-slots", str(ctx.exception))
                # Unrelated valid host still reads.
                self.assertEqual(self.resolve("other", fleet_host="other").count, 2)

        # Valid live wins over malformed base and retains the malformed base entry.
        self.write("wharf/linux-runner-slots", "box:bad\n")
        self.write("live/wharf/linux-runner-slots", "box:0\n")
        res = self.resolve("box", fleet_host="other")
        self.assertEqual(res.count, 0)
        self.assertEqual(res.source, "live")
        self.assertIsNone(res.base_entry.count)
        self.assertEqual(res.base_entry.raw_value, "bad")

        # Unreadable live or base file fails closed.
        live = self.cfg / "live/wharf/linux-runner-slots"
        live.write_bytes(b"\xff")
        with self.assertRaises(self.r.SlotsError) as ctx:
            self.resolve("other", fleet_host="other")
        self.assertEqual(ctx.exception.kind, "unreadable")
        live.unlink()
        base = self.cfg / "wharf/linux-runner-slots"
        base.unlink()
        base.symlink_to(self.cfg / "missing-base")
        with self.assertRaises(self.r.SlotsError) as ctx:
            self.resolve("other", fleet_host="other")
        self.assertEqual(ctx.exception.kind, "unreadable")

    def test_ci_provider_wrapper_translates_faults_to_refusal(self):
        self.write("wharf/ci-runner-local", "box-ci\n")
        self.write("wharf/linux-runner-slots", "box-ci:3\n")
        self.write("live/wharf/linux-runner-slots", "box:0\n")
        with patch.object(self.cp.common, "CONFIG", self.cfg), \
                patch.object(self.cp.common, "host_name", return_value="box"):
            self.assertEqual(self.cp.resolve_linux_slots("box-ci").count, 0)
            self.write("live/wharf/linux-runner-slots", "box:bad\n")
            with self.assertRaisesRegex(self.cp.Refusal, "wharf/linux-runner-slots"):
                self.cp.resolve_linux_slots("box-ci")


if __name__ == "__main__":
    unittest.main()
