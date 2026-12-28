"""agy-kit's Messages reader (agy-kit.sh runs these): off until a person says so, built and sealed here, and silent to its caller."""
import json
import os
import platform
import plistlib
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
import unittest.mock
from pathlib import Path

import agy_kit_test
from agy_kit_test import KIT, ROOT, Case, snapshot

APPLE = Path("/Library/Developer/CommandLineTools")


class Reader(Case):
    reader = True

    def setUp(self):
        super().setUp()
        self.app = self.data / "Regatta Messages.app"
        self.run_ = self.app / "Contents" / "MacOS" / "regatta-messages"
        self.checked = self.state / "imessage-rig" / "checked.json"

    def record(self):
        return json.loads((self.state / "kit.json").read_text())

    def ask(self, *args, rc=0, **env):
        """The launcher's (stdout, stderr)."""
        there = {k: v for k, v in {**self.env, **env}.items() if v is not None}
        r = subprocess.run([str(self.data / "bin" / "imessage-rig"), *args], capture_output=True, text=True, env=there, stdin=subprocess.DEVNULL, cwd=self.t, timeout=120)
        self.assertEqual(r.returncode, rc, r.stdout + r.stderr)
        return r.stdout, r.stderr

    def on(self):
        self.install()
        return self.kit("messages", "on")

    def test_off_until_asked(self):
        self.assertIn("ok    Messages: the reader is off, as it starts", self.install())
        self.assertFalse(self.app.exists())
        self.assertIn("reader is off", self.kit("--check"))
        self.assertIn("messages on` builds it", self.ask("read", "--chat", "self", rc=2)[1])
        self.assertIn("nothing comes back here", self.ask("--help")[0])
        self.assertFalse((self.t / "opened").exists())
        self.assertIn("ok    Messages: the reader is off; your list", self.kit("messages", "off", rc=0))

    def test_on_and_off(self):
        said = self.on()
        self.assertIn("made  Messages: the reader's app (~/", said)
        self.assertRegex(said, "owed  Messages: Full Disk Access is yours to give, to this app alone, never to Antigravity, a terminal or Python")
        self.assertEqual(plistlib.loads((self.app / "Contents" / "Info.plist").read_bytes())["CFBundleIdentifier"], "dev.220labs.regatta-messages")
        self.assertEqual([p.stat().st_mode & 0o77 for p in (self.app, *self.app.rglob("*"))], [0] * 7)
        self.assertFalse((self.data / "tools" / "reader").exists())
        before = snapshot(self.user)
        for args in (("messages", "on"), (), ("--check",)):
            self.assertIn("ok    Messages: the reader's app", self.kit(*args))
        self.assertEqual({k: v for k, v in snapshot(self.user).items() if "spacesheep" not in k}, {k: v for k, v in before.items() if "spacesheep" not in k})
        self.assertFalse((self.t / "window").exists())
        (self.conf / "imessage-rig").mkdir()
        (self.conf / "imessage-rig" / "config.json").write_text('{"chats":[]}')
        self.checked.parent.mkdir()
        self.checked.write_text("{}")
        self.assertIn("made  Messages: the reader is off; your list of chats stays\nowed  Messages: macOS keeps its own list", self.kit("messages", "off"))
        self.assertFalse(self.app.exists() or self.checked.parent.exists())
        self.assertTrue((self.conf / "imessage-rig" / "config.json").exists())
        self.assertIn("reader is off", self.kit("--check"))

    def test_removal_takes_the_app(self):
        self.on()
        self.assertIn("take Regatta Messages out of System Settings", self.kit("remove"))
        self.assertFalse(self.app.exists())
        self.assertFalse((self.data / "bin").exists())

    def test_the_caller_gets_no_word(self):
        """Synthetic stores under the scratch home: the text is in the window, and nowhere else."""
        sys.path.insert(0, str(ROOT / "modules" / "imessage-rig" / "tests"))
        import imessage
        imessage.make_stores(self.user / "Library" / "Messages" / "chat.db", self.user / "Library" / "Application Support" / "AddressBook", 1_796_500_000)
        self.on()
        (self.t / "click").write_text("yes\n")
        window = self.t / "window"
        out, err = self.ask("read", "--chat", "self", "--last", "3", IMESSAGE_RIG_DB="/elsewhere")
        self.assertEqual((out, err), ("Regatta Messages asks in its own window, and answers there\n", ""))
        asked, shown = [json.loads(x) for x in window.read_text().splitlines()]
        self.assertEqual(asked["yes"], "Show")
        self.assertIn("(self)", shown["text"])
        words = {line.split(": ", 1)[-1] for line in shown["text"].splitlines()[2:]}
        self.assertTrue(words)
        self.assertEqual([p for p in self.user.rglob("*") if p.is_file() and "Library" not in p.parts for w in words if len(w) > 8 and w.encode() in p.read_bytes()], [])
        self.assertEqual((self.t / "opened").read_text(), "read --chat self --last 3\n")
        self.assertIn("owed  Messages: Full Disk Access", self.kit("--check"))
        window.unlink()
        self.assertEqual(self.ask("check")[0], out)
        self.assertRegex(self.kit("--check"), r"ok    Messages: its check passed on \d{4}-\d\d-\d\d; ")
        window.unlink()
        (self.t / "click").write_text("no\n")
        self.assertEqual(self.ask("read", "--chat", "self"), (out, ""))   # a no looks the same from here
        self.assertEqual(len(window.read_text().splitlines()), 1)

    def test_a_run_nobody_watches(self):
        self.on()
        for env in ({"REGATTA_UNATTENDED": "1"}, {"CLAUDE_CODE_SESSION_ATTENDED": None}, {"CLAUDE_CODE_SESSION_ATTENDED": "0"}):
            self.assertIn("nobody watches this run", self.ask("read", "--chat", "self", rc=2, **env)[1])
            self.assertIn("the Messages reader are a person's decision, and nobody watches this run", self.kit("messages", "off", rc=1, **env))
        self.assertFalse((self.t / "opened").exists())
        self.assertTrue(self.run_.exists())

    def test_an_edited_app(self):
        self.on()
        whole = self.run_.read_bytes()
        for spoil, back in ((lambda: self.run_.write_bytes(whole + b"\n"), lambda: self.run_.write_bytes(whole)),
                            (lambda: (self.app / "Contents" / "MacOS" / "more").write_text(""), (self.app / "Contents" / "MacOS" / "more").unlink)):
            spoil()
            for args in ((), ("--check",), ("messages", "on")):
                self.assertRegex(self.kit(*args, rc=1), "FAIL  Messages: .*is not as the kit built it: move")
            back()
        self.assertIn("ok    Messages: the reader's app", self.kit())
        self.app.rename(self.t / "moved")
        self.app.symlink_to(self.t / "moved")
        self.assertRegex(self.kit(rc=1), "FAIL  Messages: .*is a link")
        self.app.unlink()
        self.assertIn("owed  Messages: the reader's app is not there", self.kit("--check"))
        self.assertIn("made  Messages: the reader's app", self.kit())

    def test_a_link_in_the_place_of_the_app(self):
        """Nothing goes from the place it leads to, and the row says why."""
        moved, without = self.t / "moved", self.build("1.1.0", reader=False)
        for link in (self.app, self.app / "Contents"):
            for args in (("messages", "off"), ("--from", without), ("remove",)):
                with self.subTest(link=link.name, args=args[0]):
                    self.on()
                    link.rename(moved)
                    link.symlink_to(moved)
                    before = snapshot(moved)
                    said = self.kit(*args)
                    self.assertRegex(said, "owed  .*regatta-messages is behind a link, .*so it stays")
                    self.assertNotIn("the kit did not put it there", said)
                    self.assertEqual(snapshot(moved), before)
                    self.assertTrue(link.is_symlink())
                    link.unlink()
                    shutil.rmtree(moved)
                    shutil.rmtree(self.app, ignore_errors=True)
                    if args != ("remove",):
                        self.kit("remove", rc=0)

    def test_off_stays_off(self):
        """An edited app is the person's to delete, and deleting it is no wish to have it back."""
        self.on()
        for between in (lambda: None, self.kit, lambda: self.kit("--from", self.build("1.1.0"))):
            self.run_.write_bytes(self.run_.read_bytes() + b"\n")
            said = self.kit("messages", "off")
            self.assertIn("so it stays: delete it yourself", said)
            self.assertIn("take Regatta Messages out of System Settings", said)
            between()
            self.assertEqual([p.name for p in self.app.rglob("*") if p.is_file()], ["regatta-messages"])
            shutil.rmtree(self.app)
            self.assertIn("ok    Messages: the reader is off, as it starts", self.kit())
            self.assertFalse(self.app.exists())
            self.assertFalse([p for p in self.record()["files"] if "Messages" in p])
            self.kit("messages", "on")

    def test_an_off_that_stops_early(self):
        """It said no before it took anything out: what it left goes with the next run, and the app does not come back."""
        if not os.geteuid():
            self.skipTest("root writes there")
        for after in (lambda: self.kit(), lambda: self.kit("--from", self.build("1.1.0")), lambda: self.kit("messages", "off")):
            self.on() if not self.state.exists() else self.kit("messages", "on")
            self.run_.parent.chmod(0o500)
            self.assertIn("FAIL  Messages: Permission denied", self.kit("messages", "off", rc=1))
            self.assertIn("the Messages reader is off", self.ask("read", "--chat", "self", rc=2)[1])
            said = self.kit("--check")
            self.assertRegex(said, "regatta-messages is still there, and the Messages reader is off: run agy-kit to take it out")
            self.assertNotIn("another release's", said)
            self.run_.parent.chmod(0o700)
            self.assertIn("take Regatta Messages out of System Settings", after())
            self.assertFalse(self.app.exists())
            self.assertIn("ok    Messages: the reader is off, as it starts", self.kit())
        self.assertFalse((self.t / "opened").exists())

    def test_off_leaves_the_lock_of_the_list(self):
        """A change of the list may hold it, and the next one must wait for the same file."""
        self.on()
        lock = self.checked.with_name("lists.lock")
        lock.parent.mkdir(exist_ok=True)
        lock.write_text("")
        self.kit("messages", "off")
        self.assertTrue(lock.exists())
        self.kit("remove", rc=0)
        self.assertFalse(lock.parent.exists())

    def test_a_removal_that_stops_at_the_lock(self):
        """It has said no by then."""
        if not os.geteuid():
            self.skipTest("root writes there")
        self.on()
        lock = self.checked.with_name("lists.lock")
        lock.parent.mkdir(exist_ok=True)
        lock.write_text("")
        lock.parent.chmod(0o500)
        self.assertIn("FAIL  remove: Permission denied", self.kit("remove", rc=1))
        lock.parent.chmod(0o700)
        self.assertNotIn("reader", self.record())
        self.kit("remove")
        self.assertFalse(self.app.exists() or lock.parent.exists())

    def test_a_build_that_a_kill_left(self):
        self.on()
        for args in ((), ("messages", "off")):
            left = self.data / "tools" / "reader" / ".new-abc" / self.app.name
            shutil.copytree(self.app, left)
            self.kit(*args)
            self.assertFalse(left.parents[1].exists())

    def test_the_launcher_goes_by_the_record(self):
        self.on()
        self.run_.write_bytes(self.run_.read_bytes() + b"\n")
        self.kit("messages", "off")
        self.assertRegex(self.kit("messages", "on", rc=1), "is not as the kit built it: move .* away and run agy-kit messages on")
        for spoil in (lambda: None, lambda: (self.state / "kit.json").write_text("{"), (self.state / "kit.json").unlink):
            spoil()
            self.assertIn("the Messages reader is off", self.ask("read", "--chat", "self", rc=2)[1])
        self.assertFalse((self.t / "opened").exists())

    def test_removal_names_what_it_leaves_of_the_app(self):
        self.on()
        (self.app / "Contents" / "MacOS" / "more").write_text("")
        said = self.kit("remove")
        self.assertRegex(said, "owed  Messages: .*Regatta Messages.app is there, and the kit did not put it there")
        self.assertIn("the kit is removed", said)

    def test_a_file_that_does_not_open_for_a_moment(self):
        if not os.geteuid():
            self.skipTest("root opens it")
        self.on()
        self.run_.chmod(0)
        self.assertIn("so it stays", self.kit("messages", "off"))
        self.run_.chmod(0o700)
        self.kit()   # still the kit's, so it goes
        self.assertFalse(self.app.exists())
        self.kit("messages", "on")
        files = [p for p in self.app.rglob("*") if p.is_file()]
        for mode, turn in ((0, "off"), (0o700, "on")):   # all of them, and turned on again: the choice is the last one
            for f in files:
                f.chmod(mode)
            self.kit("messages", turn)
        self.kit()
        self.assertTrue(self.run_.exists())

    def test_a_check_before_the_app_is_out(self):
        self.on()
        text = (self.repo / KIT).read_text()
        head = "    def other_releases(self) -> None:\n"
        self.assertEqual(text.count(head), 1)
        (self.repo / KIT).write_text(text.replace(head, head + "        if not self.check:\n            raise Refused('stopped here')\n"))
        self.commit()
        said = self.kit("--from", self.build("1.1.0", reader=False), rc=1)
        self.assertIn("stopped here", said)
        self.assertNotIn("delete it yourself", said)
        said = self.kit("--check")
        self.assertIn("run agy-kit to take it out", said)
        self.assertNotIn("delete it yourself", said)

    def test_a_new_release_builds_it_again(self):
        self.on()
        old = self.run_.read_bytes()
        self.kit("--from", self.build("1.1.0"))   # the same reader: the access that was given still counts
        self.assertEqual(self.run_.read_bytes(), old)
        rig = self.repo / "modules/imessage-rig/bin/imessage-rig"
        rig.write_text(rig.read_text() + "# changed\n")
        self.commit()
        build = json.loads(json.dumps(plistlib.loads((self.app / "Contents" / "Info.plist").read_bytes())))["RegattaBuild"]
        self.checked.parent.mkdir()
        self.checked.write_text(json.dumps({"build": build, "on": "2026-12-25"}))
        self.assertIn("its check passed on 2026-12-25", self.kit("--check"))
        said = self.kit("--from", self.build("1.2.0"))
        self.assertIn("made  Messages: the reader's app", said)
        self.assertIn("owed  Messages: Full Disk Access", said)
        self.assertNotEqual(self.run_.read_bytes(), old)
        self.assertIn("made  Messages: the reader's app", self.kit("rollback"))
        self.assertEqual(self.run_.read_bytes(), old)

    def test_a_release_without_it_takes_it_out(self):
        self.on()
        self.checked.parent.mkdir()
        self.checked.write_text("{}")
        said = self.kit("--from", self.build("1.1.0", reader=False))
        self.assertIn("owed  Messages: this release has no reader", said)
        self.assertIn("take Regatta Messages out of System Settings", said)
        self.assertFalse(self.checked.parent.exists())
        self.assertFalse(self.app.exists() or (self.data / "bin" / "imessage-rig").exists())
        self.assertFalse([p for p in self.record()["files"] if "Messages" in p])
        self.assertIn("owed  Messages: this release has no reader", self.kit("messages", "on"))
        self.assertIn("reader is off, as it starts", self.kit("rollback"))

    def test_a_release_without_it_that_stops_early(self):
        """The reader is off before the first file goes."""
        if not os.geteuid():
            self.skipTest("root writes there")
        self.on()
        self.run_.parent.chmod(0o500)
        self.assertIn("Permission denied", self.kit("--from", self.build("1.1.0", reader=False), rc=1))
        self.assertNotIn("reader", self.record())
        self.ask("read", "--chat", "self", rc=2)
        self.assertFalse((self.t / "opened").exists())
        self.run_.parent.chmod(0o700)
        self.assertIn("take Regatta Messages out of System Settings", self.kit())
        self.assertFalse(self.app.exists())

    def test_a_build_that_fails(self):
        self.install()
        before = snapshot(self.user)
        for lack, why in (("no compiler", "FAIL  Messages: the reader's app did not compile on this Mac"), ("no start", "FAIL  Messages: the reader's app did not start on")):
            (self.t / lack).write_text("")
            said = self.kit("messages", "on", rc=1)
            self.assertIn(why, said)
            self.assertIn(f"if it stays\n        {lack}: these are its words", said)
            (self.t / lack).unlink()
        (self.t / "apple" / "SDKs" / "MacOSX.sdk").rmdir()
        self.assertIn("owed  Messages: Apple's command line tools are needed", self.kit("messages", "on"))
        after = snapshot(self.user)
        self.assertEqual({p for p in {*before, *after} if before.get(p, (0,) * 3)[::2] != after.get(p, (0,) * 3)[::2]}, set())

    def test_a_build_killed_halfway(self):
        """The record names the app before it is whole, so the next run mends it."""
        self.on()
        self.run_.unlink()
        self.assertIn("made  Messages: the reader's app", self.kit())
        old = self.run_.read_bytes()
        rig = self.repo / "modules/imessage-rig/bin/imessage-rig"
        rig.write_text(rig.read_text() + "# changed\n")
        self.commit()
        self.run_.parent.chmod(0o500)
        self.assertIn("FAIL  Messages: ", self.kit("--from", self.build("1.1.0"), rc=1))   # the new Info.plist is there, the program is not
        self.run_.parent.chmod(0o700)
        self.assertIn("owed  Messages: the reader's app is not there", self.kit("--check"))
        self.assertIn("made  Messages: the reader's app", self.kit())
        self.assertNotEqual(self.run_.read_bytes(), old)

    def test_an_app_that_does_not_start_in_its_place(self):
        self.install()
        (self.t / "not there").write_text("")
        for args in (("messages", "on"), (), ("--check",)):
            self.assertIn("FAIL  Messages: the reader's app does not start from its place", self.kit(*args, rc=1))
        python = self.t / "apple" / "usr" / "bin" / "python3"
        python.unlink()   # as a macOS upgrade may do
        for args in (("messages", "on"), (), ("--check",)):
            self.assertRegex(self.kit(*args), "owed  Messages: Apple's command line tools are needed, and .*python3 is not there: run `xcode-select --install`")
        python.symlink_to(sys.executable)
        (self.t / "not there").unlink()
        self.assertIn("ok    Messages: the reader's app", self.kit("--check"))

    def test_a_record_that_was_lost(self):
        """The kit's own advice for a torn one: the app is named until the person deletes it or turns the reader on again."""
        self.on()
        record = self.state / "kit.json"
        stays = "owed  Messages: .*Regatta Messages.app is there, and the kit did not put it there as far as it knows: delete it yourself"
        whole = self.run_.read_bytes()
        record.unlink()
        for args in ((), ("--check",)):
            self.assertRegex(self.kit(*args), stays)
        self.assertIn("Messages: the reader's app", self.kit("messages", "on"))   # its own bytes
        self.assertIn("ok    Messages: the reader's app", self.kit("--check"))
        record.unlink()
        self.kit()
        self.run_.write_bytes(whole + b"\n")
        self.assertIn("is there and is not the kit's: move it away", self.kit("messages", "on", rc=1))
        self.assertRegex(self.kit(), stays)
        said = self.kit("messages", "off")
        self.assertRegex(said, stays)
        self.assertIn("take Regatta Messages out of System Settings", said)
        said = self.kit("remove")
        self.assertRegex(said, stays)
        self.assertIn("take Regatta Messages out of System Settings", said)
        self.assertTrue(self.run_.exists())

    def test_the_words(self):
        self.install()
        self.kit("messages", "on")
        self.assertIn("messages unless you say", self.ask("--self-test", rc=2)[1])
        self.assertFalse((self.t / "opened").exists())
        (self.conf / "allowed_signers").unlink()
        self.assertIn("owed  Messages: no release key is pinned: run agy-kit --signer FILE first, then agy-kit messages on", self.kit("messages", "on"))
        for args in (("messages",), ("messages", "maybe"), ("rollback", "on"), ("messages", "on", "--check")):
            r = subprocess.run([str(self.data / "bin" / "agy-kit"), *args], capture_output=True, text=True, env=self.env, stdin=subprocess.DEVNULL)
            self.assertEqual(r.returncode, 2, r.stdout)


@unittest.skipUnless(sys.platform == "darwin" and (APPLE / "usr" / "bin" / "clang").exists() and int(platform.mac_ver()[0].split(".")[0]) >= 13,
                     "Apple's compiler builds it, on a Mac with macOS 13")
class Apples(unittest.TestCase):
    """The real app, compiled and signed from this checkout for a scratch home. Its self-test alone runs: no window, no store."""
    def test_the_app(self):
        with tempfile.TemporaryDirectory() as t, unittest.mock.patch.dict(os.environ, HOME=os.path.realpath(t)):
            kit = agy_kit_test.Shipped.module()
            files = {p: (ROOT / p).read_bytes() for p in (*kit.SEALED, kit.WINDOW + ".py", kit.WINDOW + ".m")}
            rel = types.SimpleNamespace(files=files)
            os.umask(0o077)
            kit.private(kit.DATA, True)
            _, program, plist = kit.sealed(rel)
            one, two = (kit.build_app(rel, program, plist) for _ in range(2))   # it verified the signature and started it
            self.assertEqual(one, two)   # the same bytes: the access a person gave outlives a second build
            for f, data, mode in one:
                f.parent.mkdir(parents=True, exist_ok=True)
                kit.write(f, data, mode)
            r = subprocess.run([str(kit.APP_RUNS), "--self-test"], capture_output=True, stdin=subprocess.DEVNULL, timeout=120)
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"", b""))
            signed = subprocess.run(["/usr/bin/codesign", "-dv", "--verbose=4", str(kit.APP)], capture_output=True, text=True).stderr
            self.assertIn("Identifier=dev.220labs.regatta-messages", signed)
            self.assertRegex(signed, r"flags=0x\w+\(adhoc,runtime\)")
            if os.environ.get("AGY_READER_WINDOW"):   # a person is there to press Cancel
                (kit.CONF / "wharf").mkdir(parents=True)
                kit.write(kit.CONF / "wharf" / "repos.json", kit.CLOSED_REGISTRY, 0o600)
                subprocess.run([kit.OPEN, "-n", "-W", str(kit.APP), "--args", "check"], check=True)
                self.assertFalse(kit.CHECKED.exists())
            body = bytearray(kit.APP_RUNS.read_bytes())   # one byte of the sealed program
            body[body.index(b"BUNDLE = ") + 20] ^= 1
            kit.APP_RUNS.write_bytes(bytes(body))
            self.assertNotEqual(subprocess.run(["/usr/bin/codesign", "--verify", str(kit.APP)], capture_output=True).returncode, 0)


if __name__ == "__main__":
    sys.exit(agy_kit_test.main(__file__, {k: v for k, v in globals().items() if k in ("Reader", "Apples")}))
