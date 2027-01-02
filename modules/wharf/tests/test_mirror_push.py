"""End-to-end cases for the transcript mirror's send (mirror-push-split S26): bin/tend and lib/mirror_push.py with the real
rsync over a stand-in ssh, whose every host is a folder of its own under the suite's scratch.

Two receivers in one round, one silent, one that answers by another's name, a link at each layer, no rsync, a node bound to
another scope; a held session and a held login keep their copies, a withdrawn one goes (beside a held login too), an empty
stage, a scan that failed, exit 23, the stamp's time, a cap, a SIGTERM mid-send, --dry-run, and no id or folder in any
line said. No network."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

MOD = Path(__file__).resolve().parents[1]
TEND = MOD / "bin" / "tend"
_scratch = tempfile.TemporaryDirectory(prefix="Mp-")
T = Path(_scratch.name).resolve()
unittest.addModuleCleanup(_scratch.cleanup)
U, CFG, FAR = T / "u", T / "cfg", T / "far"
P = U / "projects"
for _d in (P, CFG / "regatta", CFG / "wharf", CFG / "wharf-runs", CFG / "lighthouse", FAR):
    _d.mkdir(parents=True)
(T / "gitconfig").write_text("[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n"
                             "[maintenance]\n\tauto = false\n[gc]\n\tauto = 0\n")
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "REGATTA", "DISPATCH", "GIT_", "XDG_", "TEND_", "ACCOUNT"))}
ENV.update(HOME=str(U), REGATTA_CONFIG=str(CFG), REGATTA_PROJECTS=str(P), GIT_CONFIG_GLOBAL=str(T / "gitconfig"))
os.environ.clear()
os.environ.update(ENV)
sys.path[:0] = [str(MOD / "lib"), str(MOD.parent / "regatta" / "hooks"), str(MOD.parent / "regatta" / "tests")]
import own_config  # noqa: E402
own_config.own(str(T), "test_mirror_push.py")
import mirror_push  # noqa: E402

LOGS = T / "logs"
SCOPES = {"opn": {"repos": ["open"]}, "sec": {"confidential": True, "repos": ["sec"]}}
CONFIG = {"wharf-runs/host": "here", "regatta/owner": "Owner", "regatta/guarded": "", "regatta/log-dir": str(LOGS),
          "regatta/projects": str(P), "lighthouse/hosts": "here\npeer-a\npeer-b",
          "wharf/repos.json": json.dumps({"repos": {"open": {}, "sec": {}}, "scopes": SCOPES})}
for _k, _v in CONFIG.items():
    (CFG / _k).write_text(_v + "\n")
ACCOUNTS, TO = CFG / "lighthouse" / "accounts.json", CFG / "wharf" / "transcript-mirror-to"
LANES = T / "dispatch"
LANES.write_text("#!/bin/sh\ncat <<'E'\n" + json.dumps({"home": True, "bad": [], "retired": [], "hosts": {
    h: {"builds": "on"} for h in ("here", "peer-a", "peer-b")}}) + "\nE\n")
# As ssh does it: the words after the host joined into one line that the far login's shell reads, in that login's home.
SSH = T / "ssh"
SSH.write_text(f"""#!/bin/sh
printf '%s\\n' "$*" >> "{T}/ssh.log"
while [ "$1" = -o ] || [ "$1" = -l ]; do shift 2; done   # GNU rsync hands me@box over as `-l me box`
host=${{1#*@}}; shift
if [ -e "{FAR}/$host.silent" ]; then
  echo "Pseudo-terminal will not be allocated" >&2; echo "ssh: connect to host $host port 22: Operation timed out" >&2; exit 255
fi
cd "{FAR}/$host" && HOME="{FAR}/$host" && export HOME || exit 255
[ -d "{FAR}/$host.bin" ] && PATH="{FAR}/$host.bin" && export PATH
exec /bin/sh -c "$*"
""")
# The real rsync, or what a case puts in its place on the sending side.
REAL_RSYNC = shutil.which("rsync")
for _f in (LANES, SSH):
    _f.chmod(0o755)
MT = "wharf/transcripts"


def slug(at: Path) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", str(at))


OPEN, SEC = slug(P / "open"), slug(P / "sec")
GOOD = {"cwd": str(P / "open"), "t": "words"}


@unittest.skipUnless(REAL_RSYNC, "no rsync on this host")
class Send(unittest.TestCase):
    def setUp(self) -> None:
        for d in (FAR, U, LOGS):
            shutil.rmtree(d, ignore_errors=True)
        for name in ("open", "sec"):
            (P / name).mkdir(parents=True)
            subprocess.run(["git", "-C", str(P / name), "init", "-q"], check=True, capture_output=True)
        self.logins = ["", "-b"]
        for login in self.logins:
            (U / f".claude{login}" / "projects").mkdir(parents=True)
        ACCOUNTS.write_text(json.dumps({"accounts": [{"label": "acct-b", "home": str(U / ".claude-b")}]}))
        for host in ("peer-a", "peer-b"):
            self.key(host, "wharf-runs/host", host)
            (FAR / host / "wharf").mkdir()
        TO.write_text(f"peer-a:{MT}\npeer-b:{MT}\n")
        (T / "ssh.log").write_text("")

    def key(self, host: str, name: str, text: str) -> None:
        at = FAR / host / name
        at.parent.mkdir(parents=True, exist_ok=True)
        at.write_text(text + "\n")

    def session(self, sid: str, *rows: object, login: str = "", folder: str = OPEN) -> Path:
        at = U / f".claude{login}" / "projects" / folder / f"{sid}.jsonl"
        at.parent.mkdir(parents=True, exist_ok=True)
        at.write_text("".join(r if isinstance(r, str) else json.dumps(r) + "\n" for r in rows or (GOOD,)))
        return at

    def held(self, sid: str, login: str = "") -> Path:
        return self.session(sid, GOOD, "{torn\n", login=login)

    def tend(self, *args: str, rc: int = 0, **env: str) -> str:
        r = subprocess.run([sys.executable, str(TEND), "--mirror", *args], capture_output=True, text=True,
                           env={**os.environ, "TEND_SSH": str(SSH), "TEND_DISPATCH": str(LANES), **env})
        self.assertEqual((r.returncode, r.stderr), (rc, ""), r.stdout)
        # R7: no session id and no project folder in any line. Every id of this suite holds `sid`.
        for word in ("sid", OPEN, SEC):
            self.assertNotIn(word, r.stdout)
        self.assertEqual([p.name for p in LOGS.glob("mirror-stage-*")], [], "a stage is left")
        return r.stdout

    def at(self, host: str, me: str = "here") -> list[str]:
        """Each transcript HOST holds of ME, as <login>/<id>."""
        root = FAR / host / MT / me
        return sorted(f"{p.relative_to(root).parts[0]}/{p.stem}" for p in root.glob(".claude*/projects/*/*.jsonl"))

    def stamp(self, host: str) -> float:
        at = FAR / host / MT / "here.at"
        return float(at.read_text()) if at.exists() else 0.0

    def stub(self, name: str, text: str) -> str:
        at = T / name
        at.write_text("#!/bin/sh\n" + text)
        at.chmod(0o755)
        return str(at)

    def test_two_receivers_get_one_stage_and_a_second_round_changes_what_changed(self) -> None:
        a, b = self.session("sid-1"), self.session("sid-2", login="-b")
        self.session("sid-sec", folder=SEC)
        before = int(time.time())
        out = self.tend()
        for host in ("peer-a", "peer-b"):
            self.assertEqual(self.at(host), [".claude-b/sid-2", ".claude/sid-1"])
            copy = FAR / host / MT / "here" / ".claude" / "projects" / OPEN / a.name
            self.assertEqual((copy.read_bytes(), copy.stat().st_mode & 0o777, int(copy.stat().st_mtime)),
                             (a.read_bytes(), 0o600, int(a.stat().st_mtime)))
            self.assertTrue(before <= self.stamp(host) <= time.time())
            self.assertRegex(out, rf"(?m)^mirror {host}: sent whole in [\d.]+ s$")
            self.assertEqual([p.name for p in (FAR / host / MT).iterdir() if p.name.startswith(".")], [])
            for d in (FAR / host / MT, FAR / host / MT / "here"):
                self.assertEqual(d.stat().st_mode & 0o777, 0o700)
        size = a.stat().st_size + b.stat().st_size
        self.assertRegex(out.splitlines()[-1], rf"^mirror round: sent to 2 of 2, {size} bytes staged, stage [\d.]+ s \+ sends [\d.]+ s = [\d.]+ s$")
        self.assertIn("mirror peer-a: receives by peer-a", out)
        # The same size under the same time still goes (--checksum); a session that ended elsewhere is taken off.
        was = a.stat()
        a.write_text(a.read_text().replace("words", "sword"))
        os.utime(a, ns=(was.st_atime_ns, was.st_mtime_ns))
        b.unlink()
        self.tend()
        self.assertEqual(self.at("peer-b"), [".claude/sid-1"])
        self.assertIn("sword", (FAR / "peer-b" / MT / "here" / ".claude" / "projects" / OPEN / a.name).read_text())

    def test_one_that_is_silent_or_answers_by_another_name_fails_alone(self) -> None:
        self.session("sid-1")
        (FAR / "peer-a.silent").write_text("")
        out = self.tend(rc=1)
        self.assertIn("WARN mirror peer-a: open exit 255: ssh: connect to host peer-a port 22: Operation timed out — not sent to\n", out)
        self.assertEqual(self.at("peer-b"), [".claude/sid-1"])
        self.assertIn("mirror round: sent to 1 of 2,", out)
        (FAR / "peer-a.silent").unlink()
        self.key("peer-a", "wharf-runs/host", "Peer-C")
        out = self.tend(rc=1)
        self.assertIn("WARN mirror peer-a: open exit 21: another host answers there, named peer-c — not sent to\n", out)
        self.assertFalse((FAR / "peer-a" / MT).exists(), "a folder was made on the wrong host")
        # The berth is what the far side must say, never the alias; its key is read as host_name() reads it.
        (FAR / "peer-a").rename(FAR / "box")
        self.key("box", "wharf-runs/host", "\n  PEER_A  ")
        TO.write_text(f"peer-a=me@box:{MT}\n")
        self.assertIn("mirror peer-a: sent whole", self.tend())
        self.assertEqual(self.at("box"), [".claude/sid-1"])
        self.assertIn("me@box sh -c ", (T / "ssh.log").read_text())
        # No key: the system's own name, which is no berth here.
        (FAR / "box" / "wharf-runs" / "host").unlink()
        self.assertIn("open exit 21: another host answers there, named ", self.tend(rc=1))

    def test_a_far_side_that_runs_something_else_gets_nothing(self) -> None:
        self.session("sid-1")
        TO.write_text(f"peer-a:{MT}\n")
        for text in ("exit 0", "echo regatta-mirror name=peer-b; exit 0"):
            out = self.tend(rc=1, TEND_SSH=self.stub("ssh-odd", text + "\n"))
            self.assertIn("WARN mirror peer-a: open: it does not say it is peer-a — not sent to", out)

    def test_a_link_at_each_layer_a_missing_folder_no_rsync_and_a_bound_node_refuse(self) -> None:
        self.session("sid-1")
        elsewhere = T / "elsewhere"
        for layer in ("wharf", MT, f"{MT}/here", f"{MT}/here.at"):
            with self.subTest(layer=layer):
                shutil.rmtree(elsewhere, ignore_errors=True)
                elsewhere.mkdir()
                at = FAR / "peer-a" / layer
                shutil.rmtree(FAR / "peer-a" / "wharf")
                at.parent.mkdir(parents=True, exist_ok=True)
                at.symlink_to(elsewhere)
                out = self.tend(rc=1)
                self.assertIn("WARN mirror peer-a: open exit 24: a link stands in the way there — not sent to", out)
                self.assertEqual(list(elsewhere.iterdir()), [])
                at.unlink()
                (FAR / "peer-a" / "wharf").mkdir(exist_ok=True)
        self.assertEqual(self.at("peer-b"), [".claude/sid-1"])
        (FAR / "peer-a" / "wharf").rename(FAR / "peer-a" / "gone")
        self.assertIn("open exit 23: no wharf folder there", self.tend(rc=1))
        (FAR / "peer-a" / "gone").rename(FAR / "peer-a" / "wharf")
        node = "wharf-runs/node/scope"
        for scope, ok in (("sec", False), ("never-heard", False), ("opn", True), ("", True)):
            self.key("peer-a", node, scope)
            out = self.tend(rc=0 if ok else 1)
            self.assertEqual("open exit 22: its node belongs to a scope not told open here" in out, not ok, (scope, out))
        (FAR / "peer-a" / node).unlink()
        (FAR / "peer-a" / node).symlink_to(T / "no-such-target")
        self.assertIn("open exit 22:", self.tend(rc=1))
        (FAR / "peer-a" / node).unlink()
        tools = FAR / "peer-a.bin"
        tools.mkdir()
        for tool in ("sh", "sed", "tr", "uname", "mkdir", "mktemp", "mv", "rm"):
            (tools / tool).symlink_to(shutil.which(tool) or self.fail(tool))
        self.assertIn("open exit 25: no rsync there", self.tend(rc=1))

    def test_what_did_not_read_is_kept_and_what_was_withdrawn_goes(self) -> None:
        for sid in ("sid-held", "sid-gone", "sid-with", "sid-odd é"):
            self.session(sid)
        for sid in ("sid-b", "sid-with"):
            self.session(sid, login="-b")
        self.tend()
        self.assertEqual(len(self.at("peer-a")), 6)
        first = self.stamp("peer-a")
        # Held: no stage file, the last copy stays. A call that opened a confidential folder withdraws the session.
        self.held("sid-held")
        self.held("sid-odd é")
        (U / ".claude" / "projects" / OPEN / "sid-gone.jsonl").unlink()
        call = {"type": "tool_use", "name": "Read", "input": {"file_path": str(P / "sec" / "x")}}
        self.session("sid-with", {**GOOD, "message": {"content": [call]}})
        # The other login does not stand: its copies stay, but for the withdrawn session's.
        (U / ".claude-b").rename(U / "set-aside")
        self.tend()
        for host in ("peer-a", "peer-b"):
            self.assertEqual(self.at(host), [".claude-b/sid-b", ".claude/sid-held", ".claude/sid-odd é"])
        self.assertGreaterEqual(self.stamp("peer-a"), first)
        # Nothing left to send is a send too: the login back and empty, only the held stay.
        (U / "set-aside").rename(U / ".claude-b")
        shutil.rmtree(U / ".claude-b" / "projects" / OPEN)
        self.assertIn(" 0 bytes staged,", self.tend())
        self.assertEqual(self.at("peer-a"), [".claude/sid-held", ".claude/sid-odd é"])

    def test_a_scan_that_fails_reaches_no_one(self) -> None:
        self.session("sid-1")
        ACCOUNTS.write_text("{torn")
        out = self.tend(rc=1)
        self.assertIn("nothing opened", out)
        self.assertNotIn("mirror round", out)
        self.assertEqual((T / "ssh.log").read_text(), "")

    def test_only_exit_0_is_whole(self) -> None:
        self.session("sid-1")
        self.tend()
        for host in ("peer-a", "peer-b"):
            (FAR / host / MT / "here.at").write_text("5\n")
        said = "echo 'rsync: mkstemp \"/x/.sid-1.jsonl.Ab\" failed'; echo 'sid-1.jsonl: odd'"
        for rc in (23, 24, 255):
            out = self.tend(rc=1, TEND_RSYNC=self.stub("rsync-bad", f"{said}\nexit {rc}\n"))
            self.assertIn(f"WARN mirror peer-a: rsync exit {rc} — not stamped\nWARN mirror peer-b: rsync exit {rc} — not stamped\n", out)
            self.assertEqual((self.stamp("peer-a"), self.stamp("peer-b")), (5, 5))
        drop = f"{said}; echo 'Connection to peer-a closed by remote host.'; echo 'rsync error: unexplained error (code 255)'\nexit 255\n"
        self.assertIn("rsync exit 255: Connection to peer-a closed by remote host. — not stamped",
                      self.tend(rc=1, TEND_RSYNC=self.stub("rsync-bad", drop)))
        # A stamp that cannot be written: the copies are there, the receiver is not counted.
        (FAR / "peer-a" / MT / "here.at").unlink()
        (FAR / "peer-a" / MT / "here.at").mkdir()
        out = self.tend(rc=1)
        self.assertIn("WARN mirror peer-a: stamp exit 27: its stamp cannot be written — sent, not stamped", out)
        self.assertIn("mirror round: sent to 1 of 2,", out)

    def test_the_stamp_is_older_than_a_word_written_after_its_file_was_read(self) -> None:
        a = self.session("sid-1")
        late = self.stub("rsync-late", f"sleep 1.2\necho late >> {shlex.quote(str(a))}\nexec {shlex.quote(str(REAL_RSYNC))} \"$@\"\n")
        TO.write_text(f"peer-a:{MT}\n")
        self.tend(TEND_RSYNC=late)
        self.assertNotIn("late", (FAR / "peer-a" / MT / "here" / ".claude" / "projects" / OPEN / a.name).read_text())
        self.assertLess(self.stamp("peer-a"), a.stat().st_mtime - 1)

    def test_a_cap_and_a_sigterm_end_the_send_and_leave_no_stage(self) -> None:
        self.session("sid-1")
        began = T / "began"
        hang = self.stub("rsync-hang", f"echo $$ > {began}.new; mv {began}.new {began}\nexec sleep 300\n")
        out = self.tend(rc=1, TEND_RSYNC=hang, TEND_MIRROR_TIMEOUT="1")
        self.assertIn("WARN mirror peer-a: rsync no answer within 1 s — not stamped", out)
        self.assertEqual((self.stamp("peer-a"), self.stamp("peer-b")), (0, 0))
        began.unlink()
        run = subprocess.Popen([sys.executable, str(TEND), "--mirror"], stdout=subprocess.PIPE, text=True,
                               env={**os.environ, "TEND_SSH": str(SSH), "TEND_DISPATCH": str(LANES), "TEND_RSYNC": hang})
        end = time.monotonic() + 60
        while not began.exists() and time.monotonic() < end:
            time.sleep(0.05)
        self.assertEqual(len(list(LOGS.glob("mirror-stage-*"))), 1, "no send was under way")
        run.send_signal(signal.SIGTERM)
        out, _ = run.communicate(timeout=60)
        self.assertEqual(run.returncode, 143, out)
        self.assertEqual(list(LOGS.glob("mirror-stage-*")), [])
        with self.assertRaises(ProcessLookupError):
            os.kill(int(began.read_text()), 0)
        self.assertEqual(self.stamp("peer-a"), 0)

    def test_a_send_that_outlives_a_killed_tend_keeps_the_next_run_out(self) -> None:
        self.session("sid-1")
        began = T / "orphan"
        # the real rsync stays up on a far side that is slow to answer its --server call
        # (as ssh does, the stand-in closes what it inherits: rsync alone holds the lock)
        slow = self.stub("ssh-slow", f'case "$*" in *--server*) echo $PPID > {began}.new; mv {began}.new {began}; '
                                     'exec 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&-; exec sleep 300 ;; esac\n'
                                     f'exec {SSH} "$@"\n')
        run = subprocess.Popen([sys.executable, str(TEND), "--mirror"], stdout=subprocess.DEVNULL,
                               env={**os.environ, "TEND_SSH": slow, "TEND_DISPATCH": str(LANES)})
        end = time.monotonic() + 60
        while not began.exists() and time.monotonic() < end:
            time.sleep(0.05)
        rsync = int(began.read_text())
        group = os.getpgid(rsync)
        self.addCleanup(lambda: subprocess.run(["kill", "-9", f"-{group}"], capture_output=True))
        run.kill()
        run.wait()
        stage, = LOGS.glob("mirror-stage-*")
        again = [sys.executable, str(TEND), "--mirror"]
        env = {**os.environ, "TEND_SSH": str(SSH), "TEND_DISPATCH": str(LANES)}
        r = subprocess.run(again, capture_output=True, text=True, env=env)
        self.assertEqual((r.returncode, stage.exists(), self.at("peer-a")), (1, True, []), r.stdout)
        self.assertIn("stage lock is held", r.stdout)
        os.killpg(group, signal.SIGKILL)
        end = time.monotonic() + 30
        while (r := subprocess.run(again, capture_output=True, text=True, env=env)).returncode and time.monotonic() < end:
            time.sleep(0.2)   # the lock goes as the killed group is reaped
        self.assertEqual((r.returncode, stage.exists(), self.at("peer-a")), (0, False, [".claude/sid-1"]), r.stdout)

    def test_dry_run_prints_the_three_calls_and_sends_nothing(self) -> None:
        self.session("sid-1")
        TO.write_text(f"peer-a:~/{MT}\n")
        out = self.tend("--dry-run")
        calls = [line for line in out.splitlines() if line.startswith("mirror peer-a: would run ")]
        self.assertEqual(len(calls), 3, out)
        self.assertTrue(f"mirror open {MT} here peer-a " in calls[0] and f"mirror stamp {MT} here peer-a " in calls[2], calls)
        self.assertRegex(calls[1], rf"rsync -rt --checksum --delete --exclude-from=\S+/keep -e \S+ \S+/stage/ peer-a:{MT}/here/$")
        self.assertIn("mirror peer-b: no road", out)
        self.assertNotIn("umask", out)
        self.assertEqual(((T / "ssh.log").read_text(), (FAR / "peer-a" / MT).exists()), ("", False))

    def test_a_list_with_no_receiver_stages_nothing(self) -> None:
        self.session("sid-1")
        TO.write_text(f"stranger:{MT}\n")
        out = self.tend(rc=1)
        self.assertIn("WARN mirror stranger: refused by berth rule", out)
        self.assertNotIn("mirror counts", out)
        self.assertFalse(LOGS.exists())


class Words(unittest.TestCase):
    """What goes into the keep list and comes out of a failed call, with no process started."""

    def test_keep_list(self) -> None:
        hand = mirror_push.Handover(held_ids={"h-1", "a [b"}, withdrawn_ids={"w-1", "wé*"})
        self.assertEqual(mirror_push.keep_list(hand).splitlines(), [
            "+ /.claude*/projects/*/w-1.jsonl", "+ /.claude*/projects/*/w???.jsonl",
            "/.claude*/projects/*/a*b.jsonl", "/.claude*/projects/*/h-1.jsonl"])
        hand = mirror_push.Handover(held_ids={"h-1"}, withdrawn_ids={"w-1"})
        self.assertEqual(mirror_push.keep_list(hand), "/.claude*/projects/*/h-1.jsonl\n")   # no withdrawn id leaves unasked
        hand.held_logins = [".claude-b"]
        self.assertEqual(mirror_push.keep_list(hand).splitlines(), [
            "+ /.claude*/projects/*/w-1.jsonl", "/.claude*/projects/*/h-1.jsonl", "/.claude-b/projects/*/*.jsonl"])

    def test_the_default_ssh_asks_nothing_and_takes_no_new_host_key(self) -> None:
        three = mirror_push.calls("peer-a", "peer-a", MT, "here", Path("/s"), Path("/k"), 7.9, ["opn"])
        for cmd in (three.open, shlex.split(three.send[three.send.index("-e") + 1])):
            for option in ("BatchMode=yes", "ConnectTimeout=15", "StrictHostKeyChecking=yes"):
                self.assertIn(option, cmd)
        self.assertTrue(three.stamp[-1].endswith(f" mirror stamp {MT} here peer-a 7 opn"), three.stamp[-1][-80:])
        with self.assertRaises(ValueError):
            mirror_push.calls("peer-a", "peer-a", MT, "../up", Path("/s"), Path("/k"), 7, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
