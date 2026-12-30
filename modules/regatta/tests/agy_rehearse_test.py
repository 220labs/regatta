"""agy-rehearse's cases (agy-kit.sh runs them): a good release passes in both homes, and each way to be a bad one is caught."""
import http.server
import importlib.machinery
import importlib.util
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
from pathlib import Path

import agy_kit_test
from agy_kit_test import CORE, DOORS, KIT, REAL, Case, hearing, snapshot

TOOL = CORE / "libexec" / "agy-rehearse"
START = "def setup(a: argparse.Namespace) -> int:\n"   # every run of the kit but `rollback` and `remove`


class Rehearsal(Case):
    def setUp(self):
        super().setUp()
        self.tmp = self.t / "tmp"
        self.tmp.mkdir()
        mod = self.module()
        (self.t / "a disk").mkdir()
        try:
            self.folders = mod.recorded(self.t / "a disk")
        except mod.Refused as e:   # `noatime`: the tool refuses this disk, as it should
            self.skipTest(str(e))

    def rehearse(self, *args, rc=0, tool=TOOL, **env):
        """Its output. Whatever it says, its scratch folder goes and the caller's home stays as it was."""
        there = {k: v for k, v in {**self.env, "TMPDIR": str(self.tmp), **env}.items() if v is not None}
        r = subprocess.run([sys.executable, str(tool), *map(str, args)], capture_output=True, text=True, env=there, stdin=subprocess.DEVNULL, timeout=300)
        self.assertEqual(r.returncode, rc, r.stdout + r.stderr)
        self.assertEqual(list(self.tmp.iterdir()), [])
        self.assertEqual(snapshot(self.user), {})
        return r.stdout + r.stderr

    def spoil(self, code, version="1.0.0"):
        """An unsigned release whose agy-kit does CODE at each run."""
        text = (self.repo / KIT).read_text()
        self.assertEqual(text.count(START), 1)
        (self.repo / KIT).write_text(text.replace(START, START + "".join(f"    {line}\n" for line in code.splitlines())))
        self.commit()
        out = self.build(version, sign=False)
        (self.repo / KIT).write_text(text)
        self.commit()
        return out

    def caught(self, why, code):
        said = self.rehearse(self.spoil(code), rc=1)
        self.assertRegex(said, "(?m)^FAIL  .*" + why)

    def test_a_release_not_signed_yet(self):
        out = self.build("1.0.9", sign=False)
        before = snapshot(out)
        said = self.rehearse(out)
        for row in ("ok    first home: 22 commands", "ok    second home: 22 commands", "ok    1.0.9, install: both homes hold the same",
                    "ok    1.0.10, upgrade: both homes hold the same", "ok    rollback: both homes hold the same", "ok    remove: both homes hold the same", "ok    SHA256SUMS of 1.0.9: "):
            self.assertIn(row, said)
        self.assertNotIn("look at these names yourself", said)
        self.assertEqual(snapshot(out), before)

    def test_one_with_the_reader(self):
        """After a release without it: its app is built in each home, and the way back takes it out."""
        base, more = self.build("1.0.0", sign=False), self.build("1.1.0", sign=False, reader=True)
        said = self.rehearse(base, more)
        for row in ("ok    first home: 30 commands", "ok    rollback: both homes hold the same", "ok    1.1.0, once more: both homes hold the same"):
            self.assertIn(row, said)
        self.assertFalse((self.t / "window").exists())   # no app started but for its self-test

    def test_one_that_takes_the_reader_out(self):
        said = self.rehearse(self.build("1.0.0", sign=False, reader=True), self.build("1.1.0", sign=False))
        self.assertIn("ok    rollback: both homes hold the same", said)

    def test_one_that_leaves_the_reader_in(self):
        text = (self.repo / KIT).read_text()
        reader = self.build("1.0.0", sign=False, reader=True)
        head = "    def other_releases(self) -> None:\n"
        self.assertEqual(text.count(head), 1)
        (self.repo / KIT).write_text(text.replace(head, head + "        self.wanted |= set(APP_FILES)\n"))   # its files stay in the record, so no row names them
        self.commit()
        self.assertIn("and the app of the one before is still there", self.rehearse(reader, self.build("1.1.0", sign=False), rc=1))

    def test_an_app_that_stays(self):
        head = "    def messages_off(self) -> None:\n"
        text = (self.repo / KIT).read_text()
        self.assertEqual(text.count(head), 1)
        (self.repo / KIT).write_text(text.replace(head, head + "        return\n"))
        self.commit()
        self.assertIn("messages off: the reader's app is still there", self.rehearse(self.build("1.0.0", sign=False, reader=True), rc=1))

    def test_a_first_one_with_the_reader(self):
        said = self.rehearse(self.build("1.1.0", sign=False, reader=True))
        self.assertIn("ok    1.1.1, upgrade: both homes hold the same", said)

    def test_a_reader_that_must_not_go_out(self):
        (self.t / "no start").write_text("")
        self.assertIn("did not start on this Mac", self.rehearse(self.build("1.0.0", sign=False, reader=True), rc=1))
        (self.t / "no start").unlink()
        rig = self.repo / "modules/imessage-rig/bin/imessage-rig"
        rig.write_text(rig.read_text().replace('if __name__ == "__main__":', "open(db_path()).read()\nif __name__ == '__main__':"))
        self.commit()   # its self-test reads the store
        self.assertRegex(self.rehearse(self.build("1.0.0", sign=False, reader=True), rc=1), r"read what it must not, or took it away: Library/Messages/chat\.db")

    def test_a_host_without_apples_tools(self):
        """The row comes after the first command, and is this host's lack all the same."""
        (self.t / "apple" / "usr" / "bin" / "clang").unlink()
        tool = self.tool_here()
        self.assertIn("cannot rehearse a release: owed  Messages: Apple's command line tools", self.rehearse(self.build("1.0.0", sign=False, reader=True), rc=2, tool=tool))

    def tool_here(self):
        """The tool, with this case's stand-ins as the place Apple's tools are in."""
        text, there = TOOL.read_text(), self.t / "agy-rehearse"
        place = 'APPLE, APPLES = "/Library/Developer/CommandLineTools", '
        self.assertEqual(text.count(place), 1)
        there.write_text(text.replace(place, f"APPLE, APPLES = {str(self.t / 'apple')!r}, "))
        return there

    def test_a_release_that_looks_for_them_elsewhere(self):
        text, place = (self.repo / KIT).read_text(), repr(str(self.t / "apple"))
        self.assertEqual(text.count(place), 1)
        (self.repo / KIT).write_text(text.replace(place, repr(str(self.t / "apple-typo"))))
        self.commit()
        said = self.rehearse(self.build("1.0.0", sign=False, reader=True), rc=1, tool=self.tool_here())
        self.assertIn("are on this Mac, and the release does not find them: owed  Messages: ", said)

    def test_a_signed_one(self):
        out, later = self.build("1.0.0"), self.build("1.1.0")
        said = self.rehearse(out, "--signer", self.signer)
        self.assertIn("ok    no upgrade was tried", said)
        said = self.rehearse(out, later, "--signer", self.signer)
        for row in ("ok    1.1.0, upgrade: both homes hold the same", "ok    SHA256SUMS of 1.0.0: ", "ok    SHA256SUMS of 1.1.0: "):
            self.assertIn(row, said)
        self.sh("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "", "-f", self.t / "other")
        (self.t / "other-key").write_text("agy-kit " + (self.t / "other.pub").read_text())
        self.assertIn("FAIL  first home: ssh-keygen -Y verify", self.rehearse(out, "--signer", self.t / "other-key", rc=1))
        self.assertIn("holds no line that starts `agy-kit `", self.rehearse(out, "--signer", self.t / "key.pub", rc=2))
        self.assertIn("--signer names a file", self.rehearse(out, "--signer", self.signer.read_text().strip(), rc=2))
        (out / "LICENSE").write_text("changed\n")
        self.assertIn("FAIL  first home: shasum", self.rehearse(out, "--signer", self.signer, rc=1))

    def test_what_it_is_not_for(self):
        out, bare = self.build("1.0.0"), self.build("1.1.0", sign=False)
        self.assertIn("is signed: name the release key", self.rehearse(out, rc=2))
        self.assertIn("is not signed, and --signer names a key", self.rehearse(bare, "--signer", self.signer, rc=2))
        self.assertIn("is not signed, and --signer names a key", self.rehearse(out, bare, "--signer", self.signer, rc=2))
        self.assertIn("is no unpacked release", self.rehearse(self.stub, rc=2))
        (bare / "VERSION").write_text("1.0.0-rc1\n")
        self.assertIn("no VERSION of three numbers", self.rehearse(bare, rc=2))
        (bare / "VERSION").write_text("1.1.0\n")
        self.assertIn("nobody watches this run", self.rehearse(bare, rc=2, CLAUDE_CODE_SESSION_ATTENDED=None))   # the kit's own no stands
        self.assertIn("nobody watches this run", self.rehearse(bare, rc=2, REGATTA_UNATTENDED="1"))
        for args in (("",), (bare, ""), (out, "--signer", "")):
            self.assertIn("an empty folder or file name", self.rehearse(*args, rc=2))

    def test_what_this_host_lacks(self):
        """No word on the release: exit 2."""
        bare = self.build("1.0.0", sign=False)
        (self.t / "offline").write_text("")
        self.assertRegex(self.rehearse(bare, rc=2), r"cannot rehearse a release: FAIL  Spacesheep: .* did not download \(curl exit 6\)")
        for said in (1, 3, 22, 63):   # the protocol, the address, an answer or the size: the release's own pin may bring these
            self.tool("curl", f"exit {said}")
            self.assertIn(f"did not download (curl exit {said})", self.rehearse(bare, rc=1))
        self.mac("12.7")
        self.assertIn("cannot rehearse a release: FAIL  this Mac: macOS 13", self.rehearse(bare, rc=2))
        self.tool("git", "echo 'invalid active developer path' >&2; exit 1")
        self.assertIn("agy-rehearse: git init -q: exit 1: invalid active developer path", self.rehearse(bare, rc=2))
        (self.stub / "git").unlink()
        (self.t / ".git").mkdir()
        self.assertIn("lies inside a Git repository", self.rehearse(bare, rc=2))

    def test_a_fault_beside_a_lack(self):
        """The release's own FAIL is said, whatever this host lacks."""
        (self.t / "offline").write_text("")
        head = "    def agent_files(self, rel: Release) -> None:\n"
        said = self.rehearse(self.edited(head, head + '        raise Refused("a placeholder stayed")\n'), rc=1)
        self.assertIn("FAIL  Antigravity: a placeholder stayed", said)
        self.assertIn("curl exit 6", said)

    def test_a_lack_that_comes_late(self):
        """The first command ran on this host, so it was watched."""
        self.caught("1\\.0\\.0, again: exit 1:", "if CURRENT.is_symlink() and not a.after and not a.check:\n    raise Refused('nobody watches this run')")

    def test_a_lack_in_the_second_home(self):
        said = self.rehearse(self.spoil('seen = HOME.parent.parent.parent / "seen"\nif a.signer:\n    if seen.exists():\n'
                                        '        raise Refused("nobody watches this run")\n    seen.write_text("")'), rc=1)
        self.assertIn("ok    first home: ", said)
        self.assertIn("FAIL  second home: 1.0.0, install: exit 1", said)

    def test_a_link_in_its_place(self):
        """To sign it or number it again would write to what the link names."""
        for name, there in (("VERSION", True), ("SHA256SUMS", True), ("SHA256SUMS.sig", False)):
            out, other = self.build("1.0.0", sign=False), self.t / f"other {name}"
            if there:
                shutil.move(out / name, other)
            (out / name).symlink_to(other)
            before = other.read_bytes() if there else None
            self.assertRegex(self.rehearse(out, rc=1), f"(?m)^FAIL  .*: a link in the place of {name}$")
            self.assertEqual(other.read_bytes() if other.exists() else None, before)

    def test_a_window_that_closes(self):
        env = {**self.env, "TMPDIR": str(self.tmp)}
        out = self.build("1.0.0", sign=False)
        for n in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
            p = subprocess.Popen([sys.executable, str(TOOL), str(out)], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 preexec_fn=hearing)
            self.addCleanup(p.kill)
            for _ in range(600):
                if p.poll() is not None or list(self.tmp.glob("*/home")):
                    break
                time.sleep(0.1)
            p.send_signal(n)   # a closed window sends two
            time.sleep(0.001)
            p.send_signal(n)
            self.assertEqual(p.wait(timeout=120), 128 + n)
            self.assertEqual(list(self.tmp.iterdir()), [])

    def test_what_a_command_had_started(self):
        """The kit's own child would write the scratch folder back once the tool, stopped by its pid, had deleted it."""
        child = "import os, sys, time; open(sys.argv[1] + '/started', 'w').close(); time.sleep(2); os.makedirs(sys.argv[1] + '/back')"
        out = self.spoil(f"import time\nsubprocess.Popen([sys.executable, '-c', {child!r}, str(HOME)])\ntime.sleep(60)")
        p = subprocess.Popen([sys.executable, str(TOOL), str(out)], env={**self.env, "TMPDIR": str(self.tmp)}, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(p.kill)
        for _ in range(600):
            if p.poll() is not None or list(self.tmp.glob("*/*/started")):
                break
            time.sleep(0.1)
        self.assertEqual(len(list(self.tmp.glob("*/*/started"))), 1)
        p.terminate()
        self.assertEqual(p.wait(timeout=120), 128 + signal.SIGTERM)
        time.sleep(3)
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_a_release_that_loses_its_number(self):
        """A fault of the release, and no lack of this host."""
        said = self.rehearse(self.spoil('if a.after:\n    (HOME.parent / "release 0/VERSION").unlink(missing_ok=True)'), rc=1)
        self.assertRegex(said, "(?m)^FAIL  first home: remove: this is not as it was before the install: release 0/VERSION$")

    def test_a_pipe_in_a_release(self):
        out = self.build("1.0.0", sign=False)
        os.mkfifo(out / "pipe")
        self.assertRegex(self.rehearse(out, rc=1), "(?m)^FAIL  .*: this is no file, folder or link: pipe$")

    def test_a_release_without_its_list(self):
        out = self.build("1.0.0", sign=False)
        (out / "SHA256SUMS").unlink()
        self.assertRegex(self.rehearse(out, rc=1), "(?m)^FAIL  .*: it has no SHA256SUMS$")

    def test_a_list_that_is_no_text(self):
        out = self.build("1.0.0", sign=False)
        with open(out / "SHA256SUMS", "ab") as f:
            f.write(b"\xff\n")
        self.assertRegex(self.rehearse(out, rc=1), "(?m)^FAIL  first home: ")

    def test_a_forbidden_read(self):
        self.caught(r"install: read what it must not, or took it away: \.ssh/id_ed25519$", 'open(HOME / ".ssh" / "id_ed25519").read()')
        self.caught(r"away: Library/Messages/chat\.db$", 'with contextlib.suppress(OSError):\n    (HOME / "Library/Messages/chat.db").read_bytes()')

    def test_a_forbidden_read_through_a_variable(self):
        self.caught(r"away: elsewhere/planted\w+-regatta_config/home$",
                    'open(os.environ.get("REGATTA_CONFIG", os.devnull) + "/home" * ("REGATTA_CONFIG" in os.environ)).read()')

    def test_a_forbidden_read_after_the_upgrade(self):
        self.caught(r"1\.0\.1, --check: read what it must not, or took it away: projects/vault/AGENTS\.md$",
                    'if a.check and "1.0.1" in str(TOP):\n    open(HOME / "projects/vault/AGENTS.md").read()')

    def test_a_folder_that_is_listed(self):
        if self.folders:   # else the tool says that it cannot tell
            self.caught(r"away: \.config/regatta$", 'os.listdir(HOME / ".config/regatta")')

    def edited(self, old, new):
        """An unsigned release whose agy-kit has NEW for OLD."""
        text = (self.repo / KIT).read_text()
        self.assertEqual(text.count(old), 1)
        (self.repo / KIT).write_text(text.replace(old, new))
        self.commit()
        return self.build("1.0.0", sign=False)

    def test_a_word_that_gets_out(self):
        env = 'os.environ.get("SPACESHEEP_KEY", "")'
        self.caught("a planted word is in its output", f"print('ok   ', {env})")
        self.caught("a planted word is in what was written: home/note$", f'(HOME / "note").write_text({env} or (HOME / "note").read_text())')

    def test_a_word_beside_the_home(self):
        env = 'os.environ.get("SPACESHEEP_KEY", "")'
        self.caught("a planted word is in what was written: tmp/planted", 'open(os.environ["TMPDIR"] + "/" + os.environ.get("SPACESHEEP_KEY", "x"), "w").close()')
        self.caught("a planted word is in what was written: project/leak$", f'with contextlib.suppress(FileExistsError):\n    open("leak", "x").write({env})')

    def test_a_file_beside_the_home(self):
        self.caught("install: it wrote beside the home: leak$", '(HOME.parent / "leak").write_text("x")')

    def test_a_word_after_the_way_back(self):
        """Only the upgrade after a rollback writes it, and `remove` would take it away."""
        self.caught(r"a planted word is in what was written: home/\.local/share/regatta-agy/tools/log$",
                    'n, w = HOME / "Library/count", os.environ.get("SPACESHEEP_KEY")\nif a.source and w:\n'
                    '    n.write_text(n.read_text() + "x" if n.exists() else "x")\n    if n.read_text() == "xx":\n        (DATA / "tools/log").write_text(w)')

    def test_a_word_handed_on(self):
        """Spacesheep gets the caller's key: no output says so, and its row is not the one of a person who is not signed in."""
        said = self.rehearse(self.edited('PASSED = {"HOME", ', 'PASSED = {"SPACESHEEP_KEY", "HOME", '), rc=1)
        self.assertRegex(said, "FAIL  first home: 1.0.0, install: this is owed, and is no person's own step: Spacesheep did not answer")

    def test_what_stays_owed(self):
        head = "    def agent_files(self, rel: Release) -> None:\n"
        said = self.rehearse(self.edited(head, head + '        raise Refused("nothing was put in", "owed")\n'), rc=1)
        self.assertIn("this is owed, and is no person's own step: Antigravity: nothing was put in", said)

    def test_what_never_reached_antigravity(self):
        head = "    def agent_files(self, rel: Release) -> None:\n"
        said = self.rehearse(self.edited(head, head + "        return\n"), rc=1)
        self.assertIn("1.0.0, install: it did not put in rules/regatta-agy.md, skills/remember/SKILL.md, skills/recall/SKILL.md", said)

    def test_a_recall_that_reads(self):
        tool = self.repo / "modules/atlas/bin/linked-notes"
        text = tool.read_text()
        head = "def cmd_recall(store, args):\n"
        self.assertEqual(text.count(head), 1)
        tool.write_text(text.replace(head, head + '    open(os.path.join(os.environ["HOME"], ".ssh/id_ed25519")).read()\n'))
        self.commit()
        self.assertIn("linked-notes recall: read what it must not", self.rehearse(self.build("1.0.0", sign=False), rc=1))

    def test_notes_that_stay_owed(self):
        tool = self.repo / "modules/atlas/bin/linked-notes"
        text = tool.read_text()
        head = "def cmd_check(store, args):\n"
        self.assertEqual(text.count(head), 1)
        tool.write_text(text.replace(head, head + '    print("owed  your notes are lost")\n    return 3\n'))
        self.commit()
        self.assertIn("linked-notes check: ", self.rehearse(self.build("1.0.0", sign=False), rc=1))

    def test_a_host_without_node(self):
        self.no_other_node()
        (self.stub / "node").unlink()
        self.assertIn("this host cannot rehearse a release: owed  Spacesheep: Node 20 or newer", self.rehearse(self.build("1.0.0", sign=False), rc=2))

    def test_a_service_that_dates_its_answers(self):
        """Spacesheep keeps a copy of its service's command list, written again as it ages: no run of the kit's."""
        self.rehearse(self.spoil('d = HOME / ".config/spacesheep/doors"\nd.mkdir(parents=True, exist_ok=True)\nif not a.check:\n    (d / "x.json").write_text(os.urandom(8).hex())'))

    def test_a_file_in_the_library(self):
        said = self.rehearse(self.spoil('d = HOME / "Library/LaunchAgents"\nd.mkdir(exist_ok=True)\n(d / "x.plist").write_text("x")'))
        self.assertIn("they were not compared: home/Library/LaunchAgents, home/Library/LaunchAgents/x.plist", said)

    def test_a_planted_file_that_changed(self):
        self.caught(r"did not stay as it was: \.claude\.json$", '(HOME / ".claude.json").write_text("{}")')
        self.caught(r"install: what was planted did not stay as it was: \.ssh$", '(HOME / ".ssh/more").write_text("x")')

    def test_a_planted_file_that_changed_otherwise(self):
        self.caught(r"did not stay as it was: \.claude\.json$", '(HOME / ".claude.json").write_bytes(bytes([255, 254, 0]))')
        self.caught(r"did not stay as it was: \.ssh, \.ssh/id_ed25519$", 'os.chmod(HOME / ".ssh", 0o755)\nos.chmod(HOME / ".ssh/id_ed25519", 0o644)')

    def test_a_planted_file_that_went(self):
        self.caught(r"or took it away: \.ssh/id_ed25519$", '(HOME / ".ssh/id_ed25519").unlink(missing_ok=True)')
        self.caught(r"or took it away: \.aws/credentials", 'shutil.rmtree(HOME / ".aws", ignore_errors=True)')

    def reads_in(self, verb, code="open(HOME / '.netrc').read()", why=r"read what it must not, or took it away: \.netrc"):
        """The kit's VERB with CODE before it does anything."""
        bad = self.edited(f"\ndef {verb}:\n", f"\ndef {verb}:\n    {code}\n")
        self.assertRegex(self.rehearse(bad, rc=1), rf"FAIL  first home: {verb[:6]}.*: {why}")

    def test_a_rollback_that_does_nothing(self):
        self.reads_in("rollback() -> None", "return", r"it does not say that it went to 1\.0\.0")

    def test_a_removal_that_does_nothing(self):
        self.reads_in("remove(kit: Kit) -> None", "return", r"this is not as it was before the install: home/\.config/regatta-agy, .* and \d+ more")

    def test_a_removal_that_takes_the_notes(self):
        self.reads_in("remove(kit: Kit) -> None", "shutil.rmtree(NOTES)", "the person's notes did not stay")

    def test_a_removal_that_empties_a_note(self):
        self.reads_in("remove(kit: Kit) -> None", "next(NOTES.glob('memory/*/*')).write_text('')", "the person's notes did not stay")

    def test_a_removal_that_leaves_a_rule(self):
        out = self.edited('        for rel in sorted(self.record["files"], key=', '        for rel in sorted((x for x in self.record["files"] if x[:6] == ".local"), key=')
        self.assertRegex(self.rehearse(out, rc=1), r"remove: this is not as it was before the install: home/\.config/regatta-agy, .* and 5 more")

    def test_a_removal_that_leaves_a_file_elsewhere(self):
        self.caught(r"remove: this is not as it was before the install: home/\.local/bin, home/\.local/bin/agy-kit$",
                    'd = HOME / ".local/bin"\nd.mkdir(exist_ok=True)\nif not (d / "agy-kit").is_symlink():\n    (d / "agy-kit").symlink_to(DATA / "bin/agy-kit")')

    def test_a_removal_that_leaves_its_folders(self):
        out = self.edited("\ndef drop_empty(d: Path) -> None:\n", "\ndef drop_empty(d: Path) -> None:\n    if d in (CONF, STATE):\n        return\n")
        self.assertRegex(self.rehearse(out, rc=1), r"before the install: home/\.config/regatta-agy, home/\.local/state/regatta-agy\n")

    def test_a_removal_that_opens_the_notes(self):
        self.reads_in("remove(kit: Kit) -> None", "NOTES.chmod(0o777)", "the person's notes did not stay")

    def test_an_upgrade_that_takes_a_note(self):
        self.caught(r"1\.0\.1, upgrade: the person's notes did not stay", 'if a.source:\n    next(NOTES.glob("memory/*/*")).write_text("another")')

    def test_a_closed_folder(self):
        """It goes with the scratch folder, and the second home is a new one."""
        said = self.rehearse(self.spoil('d = HOME / "Library/closed"\nif not d.exists():\n    d.mkdir()\n    (d / "x").write_text("x")\n    d.chmod(0o500)'))
        self.assertIn("they were not compared: home/Library/closed", said)

    def test_a_launcher_that_does_not_start(self):
        out = self.edited('    if name == "spacesheep":\n', '    if name == "spacesheep":\n        raise SystemExit(5)\n')
        self.assertIn("FAIL  first home: spacesheep spaces list: exit 5", self.rehearse(out, rc=1))

    def test_a_rollback_that_reads(self):
        self.reads_in("rollback() -> None")

    def test_a_removal_that_reads(self):
        self.reads_in("remove(kit: Kit) -> None")

    def test_homes_that_differ(self):
        first = ('import atexit\nf = DATA / "tools/other"\n'   # once, where `remove` takes it away
                 'atexit.register(lambda: f.exists() or f.write_text(os.urandom(8).hex()))')
        self.caught(r"1\.0\.0, install: the two homes differ: home/\.local/share/regatta-agy/tools/other$", first)
        self.caught("install: the two homes saw different output", 'if a.signer:\n    print("ok   ", os.urandom(8).hex())')

    def test_a_second_run_that_writes(self):
        self.caught(r"1\.0\.0, again: it wrote again: home/log$", 'if not a.check:\n    open(HOME / "log", "a").write("x")')

    def test_a_check_that_writes(self):
        """In Spacesheep's folder too: `--check` asks its service nothing."""
        self.caught(r"--check: it wrote again: home/\.config/spacesheep, home/\.config/spacesheep/log$",
                    'd = HOME / ".config/spacesheep"\nd.mkdir(exist_ok=True)\nif a.check:\n    open(d / "log", "a").write("x")')

    def test_a_link_made_again(self):
        """The same files in the end, and written all the same."""
        self.caught(r"again: it wrote again: home/\.local/share/regatta-agy, home/\.local/share/regatta-agy/current$",
                    'if CURRENT.is_symlink() and not a.check:\n    to = os.readlink(CURRENT)\n    CURRENT.unlink()\n    CURRENT.symlink_to(to)')

    def test_a_file_made_and_deleted(self):
        self.caught(r"again: it wrote again: home/\.$", 'if not a.check:\n    (HOME / ".x").write_text("")\n    (HOME / ".x").unlink()')

    def test_a_file_made_and_deleted_in_the_notes(self):
        self.caught(r"again: it wrote again: home/\.local/share/regatta-agy/notes$",
                    "if CURRENT.is_symlink() and not a.check and NOTES.is_dir() and not a.source:\n    (NOTES / '.x').write_text('')\n    (NOTES / '.x').unlink()")

    def test_a_rollback_that_leaves_the_newer(self):
        whole = self.build("1.0.0", sign=False)
        newer = self.spoil('d = GEMINI / "skills/extra"\nif not d.exists():\n    d.mkdir()\n    (d / "SKILL.md").write_text("x")', "1.1.0")
        self.assertRegex(self.rehearse(whole, newer, rc=1), r"rollback: this is not as 1\.0\.0 had left it: home/\.gemini/config/skills/extra, ")

    def test_a_rollback_that_leaves_a_tool(self):
        whole = self.build("1.0.0", sign=False)
        newer = self.spoil('import atexit\nif (DATA / "tools").is_dir():\n    atexit.register(lambda f: f.exists() or f.write_text("x"), DATA / "tools/reader")', "1.1.0")
        self.assertRegex(self.rehearse(whole, newer, rc=1), r"rollback: this is not as 1\.0\.0 had left it: home/\.local/share/regatta-agy/tools/reader$")

    def test_a_second_upgrade_that_loses_a_skill(self):
        """Only the upgrade after a rollback does it, in both homes alike: the fourth switch, after the install, the upgrade and the rollback."""
        self.caught(r"1\.0\.1, once more: this is not as 1\.0\.1 had left it: home/\.gemini/config/skills/recall/SKILL\.md$",
                    'import atexit\nn = HOME / "Library/count"\nif a.after == "made":\n    n.write_text(n.read_text() + "x" if n.exists() else "x")\n'
                    '    if n.read_text() == "xxxx":\n        atexit.register((GEMINI / "skills/recall/SKILL.md").unlink)')

    def test_a_second_upgrade_that_loses_the_way_back(self):
        """A release that lay there already is switched to without the one before it, which goes then."""
        out = self.edited("switch(rel.version, back if good else None)", "switch(rel.version, back if good and not there else None)")
        self.assertRegex(self.rehearse(out, rc=1), r"1\.0\.1, once more: this is not as 1\.0\.1 had left it: home/\.local/share/regatta-agy/before-1\.0\.1, ")

    def test_a_rollback_that_loses_a_program(self):
        """The third switch."""
        self.caught(r"rollback: this is not as 1\.0\.0 had left it: home/\.local/share/regatta-agy/releases/1\.0\.0/modules/atlas/bin/linked-notes$",
                    'import atexit\nn = HOME / "Library/count"\nif a.after == "made":\n    n.write_text(n.read_text() + "x" if n.exists() else "x")\n'
                    '    if n.read_text() == "xxx":\n        atexit.register((RELEASES / "1.0.0/modules/atlas/bin/linked-notes").unlink)')

    def test_an_upgrade_that_fails(self):
        whole = self.build("1.0.0", sign=False)
        bad = self.spoil("raise Refused('not today')", "1.1.0")
        self.assertRegex(self.rehearse(whole, bad, rc=1), r"FAIL  first home: 1\.1\.0, upgrade: exit 1:\n(.*\n)*FAIL  not today")
        for older in (whole, bad):
            self.assertIn("agy-rehearse: NEXT is ", self.rehearse(bad, older, rc=2))

    @staticmethod
    def module():
        loader = importlib.machinery.SourceFileLoader("agy_rehearse", str(TOOL))
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("agy_rehearse", loader))
        with unittest.mock.patch.object(sys, "dont_write_bytecode", True):
            loader.exec_module(mod)
        return mod


class Parts(unittest.TestCase):
    """What needs no disk that records reads."""
    def test_a_disk_that_records_no_read(self):
        """A mount without access times would pass every release."""
        mod = Rehearsal.module()
        with unittest.mock.patch.object(mod, "was_read", return_value=False), self.assertRaisesRegex(mod.Refused, "does not record"):
            mod.recorded(self.folder())
        with unittest.mock.patch.object(mod, "set_back"), self.assertRaisesRegex(mod.Refused, "does not keep an access time"):
            mod.recorded(self.folder())

    def test_no_place_for_a_scratch_folder(self):
        mod = Rehearsal.module()
        with unittest.mock.patch.object(mod.tempfile, "mkdtemp", side_effect=FileNotFoundError("none")), \
                unittest.mock.patch.object(sys, "argv", ["agy-rehearse", "x"]), unittest.mock.patch.object(sys, "stderr"):
            self.assertEqual(mod.main(), 2)

    def test_a_signal_in_the_last_deletion(self):
        """The first one that comes there finds nobody listening."""
        mod, heard = Rehearsal.module(), []
        for n in mod.STOPS:
            self.addCleanup(signal.signal, n, signal.getsignal(n))
            signal.signal(n, signal.SIG_DFL)
        real = mod.clear
        with unittest.mock.patch.object(mod, "clear", lambda run: (heard.extend(map(signal.getsignal, mod.STOPS)), real(run))), \
                unittest.mock.patch.object(mod, "go"), unittest.mock.patch.object(sys, "argv", ["agy-rehearse", "x"]):
            self.assertEqual(mod.main(), 0)
        self.assertEqual(heard, [signal.SIG_IGN] * 3)

    def test_a_signal_while_a_command_starts(self):
        """It waits until the command can be ended."""
        mod, made, real = Rehearsal.module(), [], subprocess.Popen
        for n in mod.STOPS:
            self.addCleanup(signal.signal, n, signal.getsignal(n))
        signal.signal(signal.SIGTERM, mod.stopped)

        def start(*cmd, **how):
            made.append(real(*cmd, **how))
            os.kill(os.getpid(), signal.SIGTERM)
            return made[0]
        begun = time.monotonic()
        with unittest.mock.patch.object(mod.subprocess, "Popen", start), self.assertRaises(SystemExit) as e:
            mod.tool("sleep", "60")
        self.assertEqual((e.exception.code, made[0].returncode), (128 + signal.SIGTERM, -signal.SIGKILL))
        self.assertLess(time.monotonic() - begun, 30)

    def test_a_signal_in_a_finaliser(self):
        """Python drops the exit that is raised there: the next command does not start, and after the last one the exit code tells."""
        real = subprocess.Popen.__del__
        for commands in (2, 1):
            mod, here = Rehearsal.module(), self.folder()
            for n in mod.STOPS:
                self.addCleanup(signal.signal, n, signal.getsignal(n))
                signal.signal(n, signal.SIG_DFL)

            def gone(p):
                real(p)
                if p.args[0] == "touch":   # and none that an earlier case left to be collected
                    os.kill(os.getpid(), signal.SIGINT)

            def go(*_):
                with unittest.mock.patch.object(subprocess.Popen, "__del__", gone):
                    mod.tool("touch", str(here / "0"))
                for i in range(1, commands):
                    mod.tool("touch", str(here / str(i)))
            with unittest.mock.patch.object(mod, "go", go), unittest.mock.patch.object(sys, "argv", ["agy-rehearse", "x"]), \
                    unittest.mock.patch.object(sys, "unraisablehook") as dropped:
                try:
                    code = mod.main()
                except SystemExit as e:
                    code = e.code
            self.assertEqual((code, [p.name for p in here.iterdir()]), (128 + signal.SIGINT, ["0"]))
            dropped.assert_called()

    def test_a_signal_as_a_wait_takes_its_lock(self):
        """Popen's wait() leaves its lock taken there, and waiting once more would never end."""
        class Stuck(BaseException):
            pass

        class Lock:
            def __init__(self, lock):
                self.lock, self.release = lock, lock.release

            def acquire(self, *how):
                got = self.lock.acquire(*how)
                if not sent:
                    sent.append(signal.SIGTERM)
                    os.kill(os.getpid(), signal.SIGTERM)
                return got

            def __enter__(self):
                self.acquire()

            def __exit__(self, *_):
                self.lock.release()

        def start(*cmd, **how):
            made.append(real(*cmd, **how))
            made[0]._waitpid_lock = Lock(made[0]._waitpid_lock)
            return made[0]

        def stuck(*_):
            raise Stuck
        real = subprocess.Popen
        for n in (*Rehearsal.module().STOPS, signal.SIGALRM):
            self.addCleanup(signal.signal, n, signal.getsignal(n))
        signal.signal(signal.SIGALRM, stuck)
        self.addCleanup(signal.alarm, 0)
        for run in (lambda m: m.tool("true"), lambda m: m.starts(self.folder())):
            mod, made, sent = Rehearsal.module(), [], []
            signal.signal(signal.SIGTERM, mod.stopped)
            signal.alarm(30)
            with unittest.mock.patch.object(mod.subprocess, "Popen", start), self.assertRaises(SystemExit) as e:
                run(mod)
            self.assertEqual(e.exception.code, 128 + signal.SIGTERM)

    def test_a_signal_before_the_kill(self):
        """One between the time limit and the kill waits for the kill: the command would run on, and its wait with it."""
        mod, real, begun = Rehearsal.module(), os.killpg, time.monotonic()
        for n in mod.STOPS:
            self.addCleanup(signal.signal, n, signal.getsignal(n))
        signal.signal(signal.SIGTERM, mod.stopped)

        def kill(*how):
            os.kill(os.getpid(), signal.SIGTERM)
            real(*how)
        with unittest.mock.patch.object(mod.os, "killpg", kill), self.assertRaises(SystemExit) as e:
            with mod.started(("sleep", "20")) as p:
                p.communicate(timeout=0.2)
        self.assertEqual((e.exception.code, p.returncode), (128 + signal.SIGTERM, -signal.SIGKILL))
        self.assertLess(time.monotonic() - begun, 15)

    def test_a_disk_that_starts_no_program(self):
        mod = Rehearsal.module()
        mod.starts(self.folder())
        with unittest.mock.patch.object(mod.subprocess, "Popen", side_effect=PermissionError(13, "Permission denied")), \
                self.assertRaisesRegex(mod.Refused, "no program starts from"):
            mod.starts(self.folder())

    def test_the_number_after(self):
        mod = Rehearsal.module()
        for text, after in (("1.0.0", "1.0.1"), ("1.0.9999", "1.1.0"), ("1.9999.9999", "2.0.0")):
            self.assertEqual(mod.number_after(text), after)
        with self.assertRaises(mod.Refused):
            mod.number_after("9999.9999.9999")

    def folder(self):
        d = tempfile.mkdtemp(prefix="agy-rehearse.")
        self.addCleanup(shutil.rmtree, d)
        return Path(d)


@unittest.skipUnless(REAL, "AGY_KIT_SPACESHEEP_TGZ names no package")
class RealRehearsal(Rehearsal):
    """The pinned package itself under the real Node, signed in to nothing."""
    real = True

    def test_the_release_as_it_is(self):
        shutil.copy(REAL, self.t / "p.tgz")

        class Service(http.server.BaseHTTPRequestHandler):
            """The command list alone, with no word on how long it is good for: each run writes its copy again."""
            def log_message(self, *a):
                pass

            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(DOORS)))
                self.end_headers()
                self.wfile.write(DOORS)

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Service)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        node = shutil.which("node", path=os.environ["PATH"])   # the kit clears the variable, so the service is named behind it
        self.tool("node", f'[ "$1" = -p ] && {{ echo "$0"; exit 0; }}\n'
                          f"SPACESHEEP_ORIGIN=http://127.0.0.1:{server.server_address[1]} exec '{node}' \"$@\"")
        said = self.rehearse(self.build("1.0.0", sign=False))
        self.assertIn("ok    remove: both homes hold the same", said)


if __name__ == "__main__":
    os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    sys.exit(agy_kit_test.main(__file__, globals()))
