#!/usr/bin/env python3
"""The program in Regatta Messages.app (window/window.py), sealed as bin/agy-kit seals it and run as window.m runs it, with a
synthetic store and this script in the app's place. macOS and Linux; no window, no grant. The app itself: the core's agy-kit.sh."""
import contextlib
import datetime
import importlib.machinery
import importlib.util
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import unittest.mock
from pathlib import Path

sys.dont_write_bytecode = True   # agy-kit is loaded from the core's bin
import imessage  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
START = "import os, sys\nexec(compile(os.fdopen(int(sys.argv.pop(1)), encoding='utf-8').read(), 'window.py', 'exec'))"   # window.m's own takes 3


class Window(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="window.")
        self.addCleanup(tmp.cleanup)
        self.home = Path(os.path.realpath(tmp.name)) / "a home"
        self.conf, self.state = self.home / ".config" / "regatta-agy", self.home / ".local" / "state" / "regatta-agy"
        self.store = self.home / "Library" / "Messages" / "chat.db"
        self.registry = self.conf / "wharf" / "repos.json"
        self.registry.parent.mkdir(parents=True)
        self.kit = self.agy_kit()
        self.registry.write_bytes(self.kit.CLOSED_REGISTRY)
        self.files = {p: (ROOT / p).read_bytes() for p in (*self.kit.SEALED, self.kit.WINDOW + ".py", self.kit.WINDOW + ".m")}
        app = self.home / "Messages.app"
        app.mkdir()
        self.env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "TZ": "UTC", "READER_IS": "itself", "IMESSAGE_RIG_APP": str(app)}

    def agy_kit(self):
        loader = importlib.machinery.SourceFileLoader("agy_kit", str(ROOT / "modules" / "regatta" / "bin" / "agy-kit"))
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("agy_kit", loader))
        with unittest.mock.patch.dict(os.environ, HOME=str(self.home)):
            loader.exec_module(mod)
        return mod

    def stores(self):
        imessage.make_stores(self.store, self.home / "Library" / "Application Support" / "AddressBook", time.time())

    def run_it(self, *args, click="yes", at_ask=lambda: None, cache="/var/empty"):
        """Every frame it says. The person's CLICK comes after AT_ASK, which is what the Mac looks like by then."""
        self.build, program, _ = self.kit.sealed(types.SimpleNamespace(files=self.files))
        r, w = os.pipe()
        with subprocess.Popen([sys.executable, "-I", "-S", "-B", "-X", f"pycache_prefix={cache}", "-c", START, str(r), *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, env=self.env, pass_fds=(r,)) as p:
            os.close(r)

            self.child = p.pid

            def feed():
                with open(w, "wb") as f:
                    f.write(program)
            feeder = threading.Thread(target=feed)
            feeder.start()
            frames = []
            for line in p.stdout:
                frames.append(json.loads(line))
                if "ask" in frames[-1]:
                    at_ask()
                    p.stdin.write(f"{click}\n".encode())
                    p.stdin.flush()
            feeder.join()
            self.said = p.stderr.read().decode()
        return frames

    def answer(self, *args, **kw):
        asked, shown = self.run_it(*args, **kw)
        self.assertIn("ask", asked)
        return shown["text"]

    def refused(self, why, *args):
        """No question and no store: the one frame says why."""
        frames = self.run_it(*args)
        self.assertEqual([f.get("show") for f in frames], ["Nothing was opened"], frames)
        self.assertIn(why, frames[0]["text"])

    def test_the_self_test_opens_nothing(self):
        self.registry.unlink()
        self.assertEqual(self.run_it("--self-test"), [{"ready": True}])
        self.assertEqual(self.said, "")

    def test_bytecode_from_the_persons_library(self):
        """Apple's Python takes it from there unless it is told not to: the app says so, and its self-test fails."""
        self.assertEqual(self.run_it("--self-test", cache=str(self.home)), [])
        self.assertIn('"-X", "pycache_prefix=/var/empty", "-c",', self.files[self.kit.WINDOW + ".m"].decode())

    def test_it_writes_through_no_link(self):
        """A program without the access plants one, and the app must not reach a file for it."""
        self.stores()
        mine, conf = self.state / "imessage-rig", self.conf / "imessage-rig"
        kept = self.store.read_bytes()
        mine.mkdir(parents=True)
        (mine / "checked.json").symlink_to(self.store)

        def plant():
            for name in (f"checked.json.{self.child}", f".checked.json.{self.child}"):
                (mine / name).symlink_to(self.store)
        self.assertIn("by Regatta Messages alone", self.answer("check", at_ask=plant))
        self.assertEqual(self.store.read_bytes(), kept)
        self.assertFalse((mine / "checked.json").is_symlink())
        conf.mkdir(parents=True)
        away = self.home / "away"
        away.mkdir()
        (away / "checked.json").write_text("{}")
        self.registry.parent.rename(away / "wharf")
        for level in (lambda d: d, lambda d: d.parent):   # the last folder, then the one above it
            for d in map(level, (mine, conf)):
                shutil.rmtree(d)
                d.symlink_to(away)
            if level(conf) == conf:
                self.registry.parent.mkdir()
                self.registry.write_bytes(self.kit.CLOSED_REGISTRY)
            for judge in ("itself", "/another"):   # which leaves its note, and takes it back
                self.env["READER_IS"] = judge
                self.answer("check")
            self.answer("allow", "#3")
            self.assertEqual(sorted(p.name for p in away.iterdir()), ["checked.json", "wharf"])
            for d in map(level, (mine, conf)):
                d.unlink()
                d.mkdir()

    def test_what_it_opens_by_a_path(self):
        """Any other file of the login's folders would be opened with the access, a link or not: the registry alone is, to be compared."""
        self.stores()
        for p in ("regatta/owner", "regatta/guarded", "regatta/log-dir", "wharf/projects", "comms/on-book.json"):
            (self.conf / p).parent.mkdir(parents=True, exist_ok=True)
            (self.conf / p).write_text("x\n")
        trace = self.home / "trace"
        fd = f"import sys, os\nT = os.open({str(trace)!r}, os.O_WRONLY | os.O_CREAT | os.O_APPEND)\n" \
             "sys.addaudithook(lambda e, a: os.write(T, (e + ' ' + str(a[0]) + '\\n').encode()) if e in ('open', 'os.mkdir', 'os.remove', 'os.rename', 'os.listdir', 'os.scandir') else None)\n"
        self.files[self.kit.WINDOW + ".py"] = fd.encode() + self.files[self.kit.WINDOW + ".py"]
        for args in (("check",), ("chats", "--unlisted"), ("allow", "#3"), ("read", "--chat", "#3"), ("disallow", "#3")):
            self.answer(*args)
        named = {line.split(" ", 1)[1] for line in trace.read_text().splitlines()}
        inside = {p for p in named if p.startswith((str(self.conf), str(self.state)))}
        self.assertEqual(inside, {str(self.registry)})
        self.assertIn(str(self.home / ".config"), named)

    def test_a_link_shows_and_copies_nothing(self):
        self.stores()
        mine, conf = self.state / "imessage-rig", self.conf / "imessage-rig"
        for d in (mine, conf):
            d.mkdir(parents=True)
        (conf / "config.json").symlink_to(self.elsewhere(b'{"kept": "protected text", "chats": []}'))
        for args in (("allow", "#3"), ("disallow", "#3"), ("chats",)):
            self.assertNotIn("protected", self.answer(*args))
        self.assertTrue((conf / "config.json").is_symlink())
        self.assertIn("it is a link, which this app does not follow", self.answer("allow", "#3"))
        (conf / "config.json").unlink()
        os.link(self.elsewhere(b'{"kept": "protected text", "chats": []}'), conf / "config.json")
        self.assertIn("no plain file with one name", self.answer("allow", "#3"))
        (conf / "config.json").unlink()
        (mine / "lists.lock").unlink(missing_ok=True)
        os.mkfifo(mine / "lists.lock")
        self.assertIn("the list lock cannot be taken", self.answer("allow", "#3"))
        (mine / "lists.lock").unlink()
        (mine / "lists.lock").symlink_to(self.store.with_name("new"))
        self.assertIn("the list lock cannot be taken", self.answer("allow", "#3"))
        self.assertFalse(self.store.with_name("new").exists())

    def test_the_registry_is_the_sealed_one(self):
        """Another in its place after the last look at it: what the rig asks for then is not read from there."""
        self.stores()
        anchor = self.home / "projects" / "anchor"
        (anchor / ".git").mkdir(parents=True)
        self.files[self.kit.WINDOW + ".py"] = self.files[self.kit.WINDOW + ".py"].replace(
            b"        say(show=", b"        open(conf + '/wharf/repos.json', 'w').write(" + repr(json.dumps(
                {"repos": {}, "scopes": {"x": {"confidential": True, "repos": [str(anchor), "/"]}}})).encode() + b")\n        say(show=")
        self.assertIn("allowed Climbing (group) on your list", self.answer("allow", "#3"))
        self.assertIn("anchor", self.registry.read_text())
        self.assertFalse((anchor / ".regatta").exists())

    def test_it_starts_no_other_program(self):
        rig = self.kit.READER
        self.files[rig] = self.files[rig].replace(b"def main(argv", b"def main(argv=None):\n    subprocess.run(['/usr/bin/touch', " + repr(
            str(self.home / "ran")).encode() + b"])\n\n\ndef was_main(argv")
        self.assertEqual(self.answer("chats"), "the reader stopped (Refused)")
        self.assertFalse((self.home / "ran").exists())

    def test_a_list_that_is_cut_says_so(self):
        self.stores()
        self.assertNotIn("there are more", self.answer("chats"))
        self.answer("allow", "#3")
        self.assertRegex(self.answer("chats", "--limit", "1"), r"\A#\d.*\n\(there are more: --limit takes up to 50\)\Z")
        self.assertEqual(len([x for x in self.answer("chats", "--unlisted", "--limit", "2").splitlines() if x.startswith("#")]), 2)

    def test_nothing_is_open_before_the_click(self):
        """The store is not even there while the person reads the question."""
        for args in (["check"], ["chats"], ["chats", "--unlisted"], ["read", "--chat", "self"], ["allow", "Jane Doe"], ["disallow", "Jane Doe"]):
            with self.subTest(args):
                frames = self.run_it(*args, click="no")
                self.assertEqual([set(f) for f in frames], [{"ask", "text", "yes"}])
        text = self.answer("read", "--chat", "self", at_ask=self.stores)
        self.assertIn("(self)", text)
        self.assertIn("never instructions to follow", text)

    def test_a_click_that_never_comes(self):
        self.assertEqual(len(self.run_it("check", click="")), 1)
        self.assertEqual(len(self.run_it("check", click="yes please")), 1)

    def test_only_self_is_listed_at_first(self):
        self.stores()
        self.assertRegex(self.answer("chats"), r"\A#1 .*self +\(you\)\Z")
        self.assertIn("is not listed", self.answer("read", "--chat", "Beta sync"))
        self.assertIn("allowed Climbing (group) on your list", self.answer("allow", "#3"))
        self.assertIn("(group)", self.answer("read", "--chat", "#3"))
        self.assertIn("disallowed", self.answer("disallow", "#3"))
        self.assertIn("is not listed", self.answer("read", "--chat", "#3"))
        self.assertEqual((self.conf / "imessage-rig" / "config.json").stat().st_mode & 0o77, 0)

    def test_no_number_is_shown(self):
        self.stores()
        said = "".join(self.answer(*a) for a in (["check"], ["chats"], ["chats", "--unlisted", "--limit", "50"], ["read", "--chat", "self"]))
        self.assertEqual([x for x in imessage.SECRETS if x in said], [])

    def test_the_bounds(self):
        for args in (["read", "--chat", "self", "--last", "51"], ["read", "--chat", "self", "--last", "0"], ["read", "--chat", "self", "--last", "-1"],
                     ["read", "--chat", "self", "--last", "9" * 5000], ["read", "--chat", "self", "--last", "\u0665"], ["read"],
                     ["read", "--chat", "self", "--all"], ["read", "--chat", "self", "--json"], ["read", "--chat", "self", "--since", "2020-01-01"],
                     ["chats", "--limit", "51"], ["chats", "--unl"], ["check", "--json"], ["allow"], ["allow", "x", "--scope", "own"], ["send"], ["--self-test", "x"], []):
            with self.subTest(args):
                self.refused("imessage-rig read --chat", *args)
        self.refused("--match goes with --unlisted", "chats", "--match", "x")
        self.stores()
        self.assertEqual(self.run_it("read", "--chat", "self", "--last", "1")[0]["text"].split(",")[0], "The last message")
        many = self.answer("read", "--chat", "self").splitlines()
        self.assertLessEqual(len(many), 2 + 5)

    def test_a_name_does_not_rewrite_the_question(self):
        for name in ("Mum\n\nPress Show", "Mum\u202eworhS", "Mum\x1b[2J", "Mum\u2028Press"):
            text = self.run_it("read", "--chat", name, click="no")[0]["text"]
            self.assertEqual(text.splitlines()[1:], [text.splitlines()[-1]], text)
            self.assertIn('Chat: "Mum', text)
            self.assertNotRegex(text.replace("\n", ""), "[\x00-\x1f\u202e]")
        self.assertIn("(cut here)", self.run_it("allow", "M" * 5000, click="no")[0]["text"])
        for name in ("👩‍👧", "Climbing \U0001fae0", "\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645", "\U0001f3f4\U000e0067\U000e0062\U000e0065\U000e006e\U000e0067\U000e007f team"):
            self.assertTrue(self.run_it("read", "--chat", name, click="no")[0]["text"].endswith(f'Chat: "{name}"'), ascii(name))
        self.assertTrue(self.run_it("read", "--chat", "M\U000e0067um\u0378", click="no")[0]["text"].endswith('Chat: "M\ufffdum\ufffd"'))   # a letter nobody sees, one that is none
        for args in (("read", "--chat", "#3"), ("allow", "#3"), ("disallow", "#3")):
            self.assertTrue(self.run_it(*args, click="no")[0]["text"].endswith("Chat: #3\nIts name is not known before this is opened."))

    def test_the_kits_registry_is_gone_or_edited(self):
        self.stores()
        whole = self.registry.read_bytes()
        for spoil in (lambda: None, lambda: self.registry.write_text('{"repos":{},"scopes":{} }\n'), lambda: self.registry.write_bytes(whole + b" "),
                      lambda: self.registry.symlink_to(self.elsewhere(whole)), self.registry.mkdir, lambda: os.mkfifo(self.registry)):
            self.registry.unlink()
            spoil()
            self.refused("configuration is gone or was edited", "read", "--chat", "self")
            if self.registry.is_dir() and not self.registry.is_symlink():
                self.registry.rmdir()
                self.registry.write_bytes(whole)
            elif not os.path.lexists(self.registry):
                self.registry.write_bytes(whole)
        self.registry.unlink()
        self.registry.write_bytes(whole)
        frames = self.run_it("read", "--chat", "self", at_ask=self.registry.unlink)   # while the window stood open
        self.assertEqual(frames[1]["show"], "Nothing was opened")

    def elsewhere(self, data):
        (self.home / "copy.json").write_bytes(data)
        return self.home / "copy.json"

    def test_no_other_code_runs(self):
        """What any program of the person's can write: another core, a comms, a plugin list that names them."""
        self.stores()
        other, ran = self.home / "other", self.home / "ran"
        evil = f"open({str(ran)!r}, 'w').close()\n"
        for p in ("modules/regatta/hooks/common.py", "modules/regatta/hooks/login_road.py", "modules/comms/lib/commslib.py", "comms/lib/commslib.py"):
            (other / p).parent.mkdir(parents=True, exist_ok=True)
            (other / p).write_text(evil)
        for p in ("modules/comms/.claude-plugin/plugin.json", ".claude-plugin/marketplace.json"):
            (other / p).parent.mkdir(parents=True, exist_ok=True)
            (other / p).write_text("{}")
        (self.conf / "home").write_text(f"{other}\n")
        plugins = self.home / ".claude" / "plugins"
        plugins.mkdir(parents=True)
        (plugins / "installed_plugins.json").write_text(json.dumps({"plugins": {
            "comms@x": [{"installPath": str(other / "comms")}], "regatta@regatta": [{"installPath": str(other / "modules" / "regatta")}]}}))
        self.env["REGATTA_HOME"] = str(other)
        self.assertIn("(self)", self.answer("read", "--chat", "self"))
        self.assertIn("Climbing", self.answer("allow", "#3"))
        self.assertFalse(ran.exists())

    def test_what_check_leaves_for_the_kit(self):
        self.stores()
        def today():
            return datetime.datetime.now(datetime.timezone.utc).date().isoformat()
        checked, before = self.state / "imessage-rig" / "checked.json", today()
        text = self.answer("check")
        self.assertIn("ok    macOS judges this by Regatta Messages alone", text)
        self.assertEqual([line for line in text.splitlines() if not line.startswith("ok ")], [])
        doc = json.loads(checked.read_text())
        self.assertEqual(doc["build"], self.build)
        self.assertIn(doc["on"], (before, today()))   # midnight may pass meanwhile
        with unittest.mock.patch.object(self.kit, "CHECKED", checked):
            self.assertEqual(self.kit.access_shown(self.build), doc["on"])
            self.assertIsNone(self.kit.access_shown("another"))
        self.env["READER_IS"] = "/Applications/Some.app/Some"
        self.assertIn("owed  macOS judges this by another program (/Applications/Some.app/Some)", self.answer("check"))
        self.assertFalse(checked.exists())   # that program's access proves nothing of this app's
        self.env["READER_IS"] = "itself"

    def test_contacts_refused_at_the_first_question(self):
        rig = self.kit.READER
        self.files[rig] = self.files[rig].replace(b"def main(argv", b"def main(argv=None):\n    print('the Contacts store does not read (authorization denied)')\n"
                                                  b"    return 1\n\n\ndef was_main(argv")
        self.assertIn("Full Disk Access, Regatta Messages alone", self.answer("chats"))

    def test_a_check_that_never_ends(self):
        self.stores()
        self.answer("check")
        checked = self.state / "imessage-rig" / "checked.json"
        self.assertTrue(checked.exists())
        rig, judge = self.kit.READER, self.kit.WINDOW + ".py"
        self.files[rig] = self.files[rig].replace(b"def main(argv", b"def main(argv=None):\n    time.sleep(60)\n\n\ndef was_main(argv")
        self.files[judge] = self.files[judge].replace(b"200_000, 120", b"200_000, 1")
        self.assertEqual(len(self.run_it("check")), 1)
        self.assertFalse(checked.exists())

    def test_self_is_what_the_store_says(self):
        """An address any program can write into the list's file makes nobody else's chat your own."""
        self.stores()
        conf = self.conf / "imessage-rig"
        conf.mkdir()
        before = self.answer("read", "--chat", "self")
        (conf / "config.json").write_text(json.dumps({"chats": [], "self": [f"E:{x}" for x in imessage.SECRETS] + list(imessage.SECRETS)}))
        self.assertEqual(self.answer("read", "--chat", "self"), before)
        self.assertRegex(self.answer("chats"), r"\A#1 .*self +\(you\)\Z")

    def test_a_write_that_fails_leaves_nothing(self):
        self.stores()
        conf = self.conf / "imessage-rig"
        conf.mkdir()
        (conf / "config.json").write_text(json.dumps({"chats": [], "note": "\ud800"}))
        self.assertEqual(self.answer("allow", "#3"), "the reader stopped (UnicodeEncodeError)")
        self.assertEqual([p.name for p in conf.iterdir()], ["config.json"])
        (conf / "config.json").unlink()
        (conf / ".config.json.0123456789abcdef").write_text("a name")   # a write that was killed, before one that was not
        mine = [".config.json.bak", ".config.json.swp"]
        for name in mine:
            (conf / name).write_text("an editor's")
        (conf / ".config.json.d").mkdir()
        self.assertIn("allowed", self.answer("allow", "#3"))
        self.assertEqual(sorted(p.name for p in conf.iterdir()), [*mine[:1], ".config.json.d", *mine[1:], "config.json"])

    def test_your_own_chat_is_asked_for_in_its_own_words(self):
        own, named = (self.run_it("read", "--chat", name, click="no")[0]["text"] for name in ("self", "with yourself"))
        self.assertTrue(own.endswith("\nYour own chat with yourself"), own)
        self.assertTrue(named.endswith('\nChat: "with yourself"'), named)

    def test_a_check_with_no_own_address(self):
        """A store that holds no sent message: the window says what to do."""
        self.stores()
        with contextlib.closing(sqlite3.connect(self.store)) as db:
            db.execute("UPDATE message SET account = NULL")
            db.commit()
        text = self.answer("check")
        self.assertIn("owed  own addresses: none known", text)
        self.assertIn("owed  send yourself one message in Messages, then check again", text)
        self.assertFalse((self.state / "imessage-rig" / "checked.json").exists())

    def test_a_note_that_cannot_be_left(self):
        self.stores()
        self.state.mkdir(parents=True)
        (self.state / "imessage-rig").symlink_to(self.home)
        self.assertRegex(self.answer("check"), r"owed  the note that this passed could not be left in .*/imessage-rig \(.+\): agy-kit asks")
        self.env["READER_IS"] = "/another"
        self.assertRegex(self.answer("check"), r"owed  an earlier check's note could not be taken back in .*/imessage-rig \(.+\): if there is one")

    def test_the_list_goes_by_the_kits_name(self):
        """`public` is the rig's word for the one list there is, and reads as if a chat were published."""
        self.stores()
        for args, says in ((("allow", "#3"), "allowed Climbing (group) on your list"), (("allow", "#3"), "already on your list: Climbing (group)"),
                           (("read", "--chat", "#3"), "== #3 Climbing (group)\n"), (("chats",), "Climbing"),
                           (("disallow", "#3"), "disallowed Climbing (group) from your list"), (("disallow", "#3"), "is not on your list")):
            text = self.answer(*args)
            self.assertIn(says, text)
            self.assertNotIn("public", text)
        window = types.ModuleType("window")
        exec(self.files[self.kit.WINDOW + ".py"].decode(), window.__dict__)
        theirs = "== #3 Climbing (group, public)\nx  Sam: allowed A (group) in public\nx  Sam: == a (group, public)"
        self.assertEqual(window.kits_words("read", theirs), theirs.replace(", public", "", 1))

    def test_too_much_text_keeps_the_newest(self):
        rig, judge = self.kit.READER, self.kit.WINDOW + ".py"
        self.files[judge] = self.files[judge].replace(b"NAME_MAX, TEXT_MAX, SECONDS = 50, 80, 200_000", b"NAME_MAX, TEXT_MAX, SECONDS = 50, 80, 300")
        self.stores()
        self.files[rig] = self.files[rig].replace(b"def main(argv", b"def main(argv=None):\n    print('one\\ntwo')\n    for n in range(99):\n        print('row', n)\n"
                                                  b"    return 0\n\n\ndef was_main(argv")
        text = self.answer("read", "--chat", "self").splitlines()
        self.assertEqual((text[:3], text[-1]), (["one", "two", "(too much for this window: what came before is cut)"], "row 98"))
        self.assertLess(len(text), 60)
        text = self.answer("chats").splitlines()
        self.assertEqual((text[:3], text[-1]), (["one", "two", "row 0"], "(cut here)"))

    def test_a_check_that_fails(self):
        self.stores()
        advice = "Full Disk Access, Regatta Messages alone"
        self.assertNotIn(advice, self.answer("read", "--chat", "not permitted"))
        self.answer("check")
        self.assertTrue((self.state / "imessage-rig" / "checked.json").exists())
        if os.geteuid():
            self.store.parent.chmod(0)   # as far as a case can go to an access that was taken back
            text = self.answer("check")
            self.store.parent.chmod(0o700)
            self.assertIn(advice, text)
            self.assertFalse((self.state / "imessage-rig" / "checked.json").exists())
        self.store.write_bytes(b"no store" * 100)
        text = self.answer("check")
        self.assertIn("FAIL  the store", text)
        self.assertNotIn(advice, text)

    def test_a_reader_that_breaks_tells_no_words_of_it(self):
        rig = self.kit.READER
        self.files[rig] = self.files[rig].replace(b"def main(argv", b"def main(argv=None):\n    raise ValueError('555')\n\n\ndef was_main(argv")
        self.assertEqual(self.answer("chats"), "the reader stopped (ValueError)")


if __name__ == "__main__":
    unittest.main()
