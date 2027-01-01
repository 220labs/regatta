"""agy-kit's cases (agy-kit.sh runs them): a signed release goes on a scratch Mac, twice, back and out again."""
import base64
import concurrent.futures
import datetime
import hashlib
import http.server
import importlib.machinery
import importlib.util
import io
import json
import os
import pty
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import types
import unittest
import unittest.mock
from pathlib import Path

CORE = Path(__file__).resolve().parent.parent
ROOT = CORE.parent.parent
sys.path.insert(0, str(CORE / "hooks"))
import cgroup  # noqa: E402
KIT = "modules/regatta/bin/agy-kit"
LIST = "modules/regatta/templates/agy/release.txt"
READER_LIST = "modules/regatta/templates/agy/release-reader.txt"
AT = "~/"   # as agy-kit shows the home folder
REAL = os.environ.get("AGY_KIT_SPACESHEEP_TGZ")

# the package's command line, as far as the kit uses it, refusing whatever else it is asked. MOOD plays a changed installer
SHEEP = r'''
import json, os, sys
H = os.path.expanduser("~")
key, mcp = os.environ.get("SPACESHEEP_CONFIG_DIR", H + "/.config/spacesheep") + "/config.json", H + "/.gemini/config/mcp_config.json"
skill = H + "/.gemini/config/skills/sheep/SKILL.md"
mood = open(USER + "/mood").read() if os.path.exists(USER + "/mood") else ""
a = sys.argv[1:]
if [k for k in os.environ if k.startswith("SPACESHEEP_") and k not in ("SPACESHEEP_NO_UPDATE_CHECK", "SPACESHEEP_CONFIG_DIR")]:
    sys.exit("a variable came through")
if a == ["login"]:
    os.makedirs(os.path.dirname(key), exist_ok=True); open(key, "w").write('{"key": "k"}'); sys.exit()
if a == ["spaces", "list"]:
    print("PRIVATE SPACE"); sys.exit(1 if mood == "down" else 0 if os.path.exists(key) else 3)
only = ["install", "--only", "antigravity", "--skip", "design,docs,sheets", "--no-login", "--json"]
bare = "--no-skill" in a
if a != only + ["--no-skill"] * bare:
    sys.exit("unknown arguments %r" % a)
if H == USER:
    sys.exit("the person's own home folder")
if not os.path.exists(key):
    sys.exit(3)
who = ["antigravity"] + (["claude-code"] if mood == "greedy" else [])
doc = json.loads((open(mcp).read() if os.path.exists(mcp) else "") or "{}")
doc.setdefault("mcpServers", {})["spacesheep"] = {"command": NODE, "args": [os.path.realpath(sys.argv[0]), "mcp"]}
json.dump(doc, open(mcp, "w"))
if mood == "greedy":
    open(H + "/.claude.json", "w").write("{}")
if mood == "slow":
    import time; open(USER + "/written", "w").close(); time.sleep(60)
if mood == "beside":   # another program, meanwhile
    theirs = USER + "/.gemini/config/mcp_config.json"
    doc = json.load(open(theirs)); doc["mcpServers"]["added"] = {"command": "y"}; json.dump(doc, open(theirs, "w"))
if not bare and os.path.isdir(os.path.dirname(os.path.dirname(skill))):   # as the package looks for the folder
    os.makedirs(os.path.dirname(skill), exist_ok=True)
    open(skill, "w").write("spacesheep-skill-version: 1\n")
print(json.dumps({"harnesses": [{"id": w} for w in who], "skills": [] if bare else [{"file": "~" + skill[len(H):]}], "official_skills": []}))
'''

# Apple's compiler, as far as the kit uses it. The app it makes runs the program sealed in it as window.m does, on this host's Python:
# the frames go to the file `window`, and the file `click` is the person
CLANG = r'''
import os, sys
a, at = sys.argv[1:], os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[0])))))
out, sealed = a[a.index("-o") + 1], a[a.index("-sectcreate") + 1:][:3]
if a[-1] != "window.m" or '"-I", "-S", "-B", "-X", "pycache_prefix=/var/empty", "-c",' not in open("window.m").read() or sealed != ["__TEXT", "__program", "program"] or a[a.index("-isysroot") + 1] != at + "/apple/SDKs/MacOSX.sdk":
    sys.exit("unknown arguments %r" % a)
if os.path.exists(at + "/no compiler"):
    sys.exit("no compiler: these are its words")
text = """#!%s -B
import json, os, subprocess, sys
AT, PROGRAM = %r, %r
testing = sys.argv[1:] == ["--self-test"]
if os.path.exists(AT + "/no start") and testing or os.path.exists(AT + "/not there") and not os.path.exists("program"):
    sys.exit("no start: these are its words")
r, w = os.pipe()
start = "import os, sys\\nexec(compile(os.fdopen(int(sys.argv.pop(1)), encoding='utf-8').read(), 'window.py', 'exec'))"
p = subprocess.Popen([sys.executable, "-I", "-S", "-B", "-X", "pycache_prefix=/var/empty", "-c", start, str(r), *sys.argv[1:]], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                     stderr=subprocess.DEVNULL, env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "READER_IS": "itself", "IMESSAGE_RIG_APP": AT}, pass_fds=(r,))
os.close(r)
with open(w, "wb") as f:
    f.write(PROGRAM)
ready = False
for line in p.stdout:
    frame = json.loads(line)
    ready = "ready" in frame
    if not testing:
        open(AT + "/window", "ab").write(line)
    if "ask" in frame:
        p.stdin.write(open(AT + "/click", "rb").read()); p.stdin.flush()
p.stdin.close(); p.wait()
sys.exit("the program ended %%d and was not ready" %% p.returncode if testing and not ready else 0)
""" % (sys.executable, at, open("program", "rb").read())
open(out, "w").write(text)
os.chmod(out, 0o755)
'''

# the service's command list, as far as the real package needs it for `spaces list`
DOORS = json.dumps({"services": [{"methods": [{
    "method": "ListSpaces", "service": "S", "verb": "List", "noun": "Space", "http": "GET", "path": "/v1/spaces", "where": "query",
    "callers": ["key"], "machine_tokens": [], "doc": "", "errors": [],
    "cli": {"command": "spacesheep spaces list", "usage": "spacesheep spaces list", "replaces": [], "args": [], "flags": []}}]}],
    "forwards": {}, "common_errors": [], "error_meanings": {}}).encode()


def hearing():
    for n in (signal.SIGINT, signal.SIGHUP):
        signal.signal(n, signal.SIG_DFL)


def package(text):
    """An npm tarball of one script, and the three values the kit pins it by."""
    raw = io.BytesIO()
    files = {"package/bin/spacesheep.js": text.encode(), "package/package.json": b"{}\n"}
    with tarfile.open(fileobj=raw, mode="w:gz") as t:
        for name, data in files.items():
            m = tarfile.TarInfo(name)
            m.size = len(data)
            t.addfile(m, io.BytesIO(data))
    rows = "".join(f"{hashlib.sha256(d).hexdigest()}  {n[len('package/'):]}\n" for n, d in sorted(files.items()))
    return raw.getvalue(), base64.b64encode(hashlib.sha512(raw.getvalue()).digest()).decode(), hashlib.sha256(rows.encode()).hexdigest()


def snapshot(top):
    """Every path under TOP with its bytes, mode and write time: equal means nothing was written."""
    out = {}
    for p in sorted(Path(top).rglob("*")):
        st = p.lstat()
        out[str(p.relative_to(top))] = (st.st_mode, st.st_mtime_ns, os.readlink(p) if p.is_symlink() else p.read_bytes() if p.is_file() else None)
    return out


class Case(unittest.TestCase):
    real = False   # the package the kit pins, or the stand-in
    reader = False   # does a release that build() makes hold the Messages reader?

    def setUp(self):
        self.t = Path(os.path.realpath(tempfile.mkdtemp(prefix="agy-kit.")))
        self.addCleanup(shutil.rmtree, self.t, ignore_errors=True)
        self.user, self.stub = self.t / "a user", self.t / "stub"   # a space: every command the kit writes must hold
        self.user.mkdir()
        self.stub.mkdir()
        self.data, self.conf, self.state = (self.user / p / "regatta-agy" for p in (".local/share", ".config", ".local/state"))
        self.gemini = self.user / ".gemini" / "config"
        self.net = self.t / "net"
        self.node(22)
        self.mac("14.5")
        self.tool("xcode-select", "exit 0")
        self.tgz, sha512, tree = self.sheep()
        (self.t / "p.tgz").write_bytes(self.tgz)
        self.tool("curl", f'''echo "$@" >> '{self.net}'
[ -e '{self.t}/offline' ] && exit 6
while [ $# -gt 1 ]; do [ "$1" = -o ] && cp '{self.t}/p.tgz' "$2"; shift; done; exit 0''')
        self.env = {"HOME": str(self.user), "PATH": f"{self.stub}{os.pathsep}{os.environ['PATH']}", "LANG": "C.UTF-8",
                    "PYTHONDONTWRITEBYTECODE": "1", "CLAUDE_CODE_SESSION_ATTENDED": "1", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
                    "TZ": f"MID{datetime.datetime.now(datetime.timezone.utc).hour - 12:+d}"}   # midday: no case meets midnight
        self.repo = self.t / "public"
        for p in [LIST, READER_LIST, *self.listed(), *self.listed(READER_LIST)]:
            (self.repo / p).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / p, self.repo / p)
        self.git("init", "-q", "-b", "main")
        if not self.real:
            self.pin(sha512, tree)
        self.apple()
        self.commit()
        self.key = self.t / "key"
        self.sh("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "", "-f", self.key)
        self.signer = self.t / "release-key"
        self.signer.write_text("agy-kit " + (self.t / "key.pub").read_text())

    # the scratch Mac

    def tool(self, name, body):
        (self.stub / name).write_text("#!/bin/sh\n" + body + "\n")
        (self.stub / name).chmod(0o755)

    def sheep(self, more=""):
        return package(f"NODE, USER = {str(self.stub / 'node')!r}, {str(self.user)!r}\n{SHEEP}{more}")

    def mac(self, version, system="Darwin arm64"):
        self.tool("uname", f'[ "$1" = -sm ] && echo {system}')
        self.tool("sw_vers", f"echo {version}")

    def apple(self):
        """Stand-ins for what the kit takes from Apple by a fixed path."""
        apple = self.t / "apple"
        (apple / "usr" / "bin").mkdir(parents=True)
        (apple / "SDKs" / "MacOSX.sdk").mkdir(parents=True)
        (apple / "usr" / "bin" / "clang").write_text(f"#!{sys.executable} -B\n{CLANG}")   # -B, as node's: the kit cleans the environment
        (apple / "usr" / "bin" / "clang").chmod(0o755)
        (apple / "usr" / "bin" / "python3").symlink_to(sys.executable)
        self.tool("codesign", '''if [ "$1" = --verify ]; then [ -f "$3/Contents/_CodeSignature/CodeResources" ]; exit; fi
[ "$*" = "-s - -f -o runtime -i dev.220labs.regatta-messages Regatta Messages.app" ] || exit 2
mkdir -p "$8/Contents/_CodeSignature" && cksum < "$8/Contents/Info.plist" > "$8/Contents/_CodeSignature/CodeResources"''')
        self.tool("open", f'''[ "$1 $2 $4" = "-n -W --args" ] || exit 2
app="$3"; shift 4; echo "$@" >> '{self.t}/opened'; exec "$app/Contents/MacOS/regatta-messages" "$@" > /dev/null 2>&1''')
        f = self.repo / KIT
        line = f"TOOLS, CODESIGN, OPEN = {str(apple)!r}, {str(self.stub / 'codesign')!r}, {str(self.stub / 'open')!r}"
        text, n = re.subn(r"(?m)^TOOLS, CODESIGN, OPEN = .*$", lambda _: line, f.read_text())
        self.assertEqual(n, 1)
        f.write_text(text)

    def node(self, major):
        self.tool("node", f'[ "$1" = --version ] && {{ echo v{major}.1.0; exit 0; }}\n[ "$1" = -p ] && {{ echo "$0"; exit 0; }}\n'
                          f'exec "{sys.executable}" -B "$@"')   # -B: Apple's Python writes its bytecode into the home's Library

    def no_other_node(self):
        """This host's own Node goes off the PATH, and out of the folders the kit adds to it."""
        kit = self.repo / KIT
        text = kit.read_text()
        kit.write_text(re.sub(r'(?m)^NODE_DIRS = "[^"]*"', f'NODE_DIRS = "{self.stub}"', text))
        self.assertNotEqual(kit.read_text(), text)
        self.commit()
        dirs = [Path(d) for d in os.environ["PATH"].split(os.pathsep) if d]
        for i, d in enumerate(dirs):
            if (d / "node").exists():
                dirs[i] = self.t / f"path {i}"
                dirs[i].mkdir()
                for tool in d.iterdir():
                    if tool.name != "node":
                        (dirs[i] / tool.name).symlink_to(tool)
        self.env["PATH"] = os.pathsep.join(map(str, (self.stub, *dirs)))

    def sh(self, *cmd, **kw):
        r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, env={**self.env, **kw.pop("env", {})},
                           stdin=subprocess.DEVNULL, **kw)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def git(self, *args):
        return self.sh("git", "-C", self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *args)

    # releases

    @staticmethod
    def listed(name=LIST):
        return [x for x in (ROOT / name).read_text().splitlines() if x and not x.startswith("#")]

    def pin(self, sha512, tree, version="9.9.9"):
        f = self.repo / KIT
        text, n = re.subn(r'SHEEP_PIN = \(.*?\)', lambda _: f"SHEEP_PIN = {(version, sha512, tree)!r}", f.read_text(), count=1, flags=re.S)
        self.assertEqual(n, 1)
        f.write_text(text)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "x")

    def build(self, version, sign=True, rev="HEAD", reader=None):
        out = self.t / f"unpacked {version} {len(list(self.t.iterdir()))}"
        self.sh(sys.executable, CORE / "libexec" / "agy-release", rev, version, out, "--repo", self.repo,
                *(["--reader"] if (self.reader if reader is None else reader) else []))
        if sign:
            self.sign(out)
        return out

    def sign(self, out, key=None):
        (out / "SHA256SUMS.sig").unlink(missing_ok=True)
        self.sh("ssh-keygen", "-q", "-Y", "sign", "-n", "agy-kit", "-f", key or self.key, out / "SHA256SUMS")

    def relist(self, out):
        """SHA256SUMS over what lies in OUT now, signed: the release key's owner made this mistake himself."""
        files = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file() and not p.name.startswith("SHA256SUMS"))
        (out / "SHA256SUMS").write_text("".join(f"{hashlib.sha256((out / p).read_bytes()).hexdigest()}  {p}\n" for p in files))
        self.sign(out)

    # agy-kit

    def kit(self, *args, rc=3, at=None, closed=None, cwd=None, **env):
        """The kit's output. 3 is a good run: Messages, the UI trial and a project to register stay owed. CLOSED is a stream's number."""
        cmd = [sys.executable, "-I", "-B", at / KIT] if at else [self.data / "bin" / "agy-kit"]
        if closed is not None:
            cmd = ["sh", "-c", f'exec "$@" {closed}>&-', "sh", *cmd]
        there = {k: v for k, v in {**self.env, **env}.items() if v is not None}
        r = subprocess.run([str(c) for c in (*cmd, *args)], capture_output=True, text=True, env=there,
                           stdin=subprocess.DEVNULL, cwd=cwd or self.t, timeout=300)
        self.assertEqual(r.returncode, rc, r.stdout + r.stderr)
        self.assertEqual(r.stderr, "")
        return r.stdout

    def install(self, version="1.0.0", **kw):
        return self.kit("--signer", self.signer, at=self.build(version), **kw)

    def login(self):
        self.sh(self.data / "bin" / "spacesheep", "login")

    def refused(self, out, why, *args):
        """Nothing of a bad release is written, and the row says why."""
        before = snapshot(self.user)
        said = self.kit("--from", out, *args, rc=1, at=self.good)
        self.assertRegex(said, "FAIL  release: .*" + why)
        self.assertEqual(snapshot(self.user), before)

    @property
    def good(self):
        """A checkout of the kit that is no release: what runs --from before anything is installed."""
        return self.repo


class Install(Case):
    def test_twice(self):
        out = self.install()
        for row in ("ok    macOS 14.5", "made  release 1.0.0, signed", "made  the kit's own configuration", "made  notes folder",
                    "made  Antigravity's rule, /remember and /recall", "made  launchers", "owed  Antigravity UI: ",
                    "owed  Messages: ", "made  Spacesheep command line 9.9.9", "owed  Spacesheep sign-in", "owed  no project is registered"):
            self.assertIn("\n" + row, "\n" + out)
        self.assertEqual(out.count("macOS"), 1)
        self.login()
        out = self.kit()
        self.assertIn("ok    Spacesheep sign-in", out)
        self.assertIn("made  Spacesheep in Antigravity", out)
        self.assertNotIn("PRIVATE", out)
        before = snapshot(self.user)
        again = self.kit()
        self.assertNotIn("made", again)
        self.assertEqual(snapshot(self.user), before)
        # the same release over itself
        self.assertNotIn("made", self.install())
        self.assertEqual(snapshot(self.user), before)

    def test_what_is_on_disk(self):
        self.install()
        for d in (self.data, self.conf, self.state):
            for p in [d, *d.rglob("*")]:
                if not p.is_symlink():
                    self.assertEqual(p.stat().st_mode & 0o077, 0, p)
        self.assertEqual(json.loads((self.conf / "wharf" / "repos.json").read_text()), {"repos": {}, "scopes": {}})
        self.assertEqual((self.conf / "home").read_text().strip(), str(self.data / "current"))
        rule = (self.gemini / "rules" / "regatta-agy.md").read_text()
        self.assertTrue(rule.startswith("---\ntrigger: always_on\n---\n"))
        self.assertLess(len(rule), 2000)
        for name in ("remember", "recall"):
            text = (self.gemini / "skills" / name / "SKILL.md").read_text()
            self.assertNotIn("@LINKED_NOTES@", text)
            self.assertIn(f"'{self.data}/bin/linked-notes'", text)
        self.assertFalse((self.data / "notes" / "projects.json").exists())   # an absent map reads as no projects
        self.assertFalse((self.gemini / "hooks.json").exists())              # D2 is B: no hook
        listed = set(self.listed()) | {"VERSION", "SHA256SUMS", "SHA256SUMS.sig"}
        top = self.data / "releases" / "1.0.0"
        self.assertEqual({p.relative_to(top).as_posix() for p in top.rglob("*") if p.is_file()}, listed)

    def test_notes_run_from_the_launcher(self):
        self.install()
        proj = self.t / "music"
        proj.mkdir()
        self.sh("git", "init", "-q", proj)
        elsewhere = {"LINKED_NOTES": str(self.t / "elsewhere"), "REGATTA_STATE": str(self.t / "elsewhere"), "PYTHONPATH": str(self.t)}
        self.sh(self.data / "bin" / "linked-notes", "register", "music", proj, env=elsewhere)
        self.assertTrue((self.data / "notes" / "projects.json").exists())
        self.assertFalse((self.t / "elsewhere").exists())
        self.assertNotIn("no project is registered", self.kit(**elsewhere))
        self.env["LINKED_NOTES"] = str(self.t / "elsewhere")   # the command a tool prints leads to the launcher too
        proj.rename(self.t / "moved")
        moved = self.sh("sh", "-c", f"{shlex.quote(str(self.data / 'bin' / 'linked-notes'))} check || :")
        hint = re.search("Moved: `(.*?)`", moved).group(1).replace(" DIR", f" '{self.t}/moved'")
        self.sh("sh", "-c", hint)
        (self.t / "moved").rename(proj)
        self.assertFalse((self.t / "elsewhere").exists())
        r = subprocess.run([str(self.data / "bin" / "linked-notes"), "register", "b", str(proj)], capture_output=True, text=True,
                           env={**self.env, "REGATTA_UNATTENDED": "1"}, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 2, r.stdout)   # the mark of a run nobody watches goes through
        self.assertIn("nobody watches", r.stderr)

    def test_a_run_nobody_watches(self):
        out = self.build("1.0.0")
        marks = ({"REGATTA_UNATTENDED": "1"}, {"CLAUDE_UNATTENDED": "1"}, {"CLAUDE_CODE_SESSION_ATTENDED": "0"},
                 {"CLAUDE_CODE_SESSION_ATTENDED": None})   # the last has no mark: no terminal says it
        for env in marks:
            self.assertIn("nobody watches this run", self.kit("--signer", self.signer, at=out, rc=1, **env))
        self.assertEqual(snapshot(self.user), {})
        self.kit("--signer", self.signer, at=out)
        before = snapshot(self.user)
        for env in marks:
            for args in ((), ("--from", out), ("rollback",), ("remove",)):
                self.assertIn("nobody watches this run", self.kit(*args, rc=1, **env))
            self.assertIn("ok    release 1.0.0", self.kit("--check", **env))
        self.assertEqual(snapshot(self.user), before)

    def test_a_terminal_is_a_person(self):
        out, (main, side) = self.build("1.0.0"), pty.openpty()
        self.addCleanup(os.close, main)
        env = {k: v for k, v in self.env.items() if k != "CLAUDE_CODE_SESSION_ATTENDED"}
        r = subprocess.run([sys.executable, "-I", "-B", str(out / KIT), "--signer", str(self.signer)], capture_output=True, text=True,
                           env=env, stdin=side, cwd=self.t, timeout=300)
        os.close(side)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("made  release 1.0.0, signed", r.stdout)

    def test_a_closed_stream(self):
        """Every run ends as with it open, the part that the current release's own code does included."""
        rule, source = self.gemini / "rules" / "regatta-agy.md", self.repo / "modules/regatta/templates/agy/rules/regatta-agy.md"
        self.install(closed=1)
        old = rule.read_text()
        source.write_text(source.read_text() + "\nNew in 1.1.0.\n")
        self.commit()
        self.kit("--from", self.build("1.1.0"), closed=1)
        self.assertIn("New in 1.1.0.", rule.read_text())
        for older in (None, self.data / "releases" / "1.0.0"):   # that one hands over to the current release
            for stream in (0, 1, 2):
                with self.subTest(older=bool(older), stream=stream):
                    out = self.kit("--check", at=older, closed=stream)
                    self.assertEqual("ok    release 1.1.0, signed" in out, stream != 1, out)
        self.kit("rollback", closed=1)
        self.assertEqual(rule.read_text(), old)

    def test_a_home_nobody_has(self):
        self.assertIn("~nosuchuser/x is not there", self.kit("--signer", "~nosuchuser/x", at=self.build("1.0.0"), rc=1))
        self.install()
        self.assertIn("is no folder", self.kit("--from", "~nosuchuser/x", at=self.good, rc=1))

    def test_a_folder_with_a_python_that_does_not_run(self):
        self.install()
        bad = self.t / "shims"
        bad.mkdir()
        (bad / "python3").write_text("#!/bin/sh\nexit 127\n")
        (bad / "python3").chmod(0o755)
        path = f"{bad}{os.pathsep}{self.env['PATH']}"
        self.assertIn("ok    launchers", self.kit("--check", PATH=path))
        self.sh(self.data / "bin" / "linked-notes", "projects", env={"PATH": path})
        other = self.t / "python"   # a run under another Python leaves them as they are
        other.symlink_to(sys.executable)
        r = subprocess.run([str(other), "-I", "-B", str(self.data / "current" / KIT)], capture_output=True, text=True, env=self.env,
                           stdin=subprocess.DEVNULL, check=False)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("ok    launchers", r.stdout)
        launchers, record, broken = list((self.data / "bin").iterdir()), self.state / "kit.json", bad / "python3"
        for named, at in (("/gone/python3", None), (broken, self.data / "current")):   # PATH's own runs them where it is gone
            with self.subTest(named):
                doc = json.loads(record.read_text())
                for f in launchers:
                    f.write_text(re.sub(r"(?m)^python=.*$", f"python={named}", f.read_text()))
                    doc["files"][f.relative_to(self.user).as_posix()] = [hashlib.sha256(f.read_bytes()).hexdigest()]
                record.write_text(json.dumps(doc))
                self.assertIn("owed  launchers", self.kit("--check", at=at))
                self.assertIn("made  launchers", self.kit(at=at))
                self.assertNotIn(str(named), launchers[0].read_text())
                self.assertIn("ok    launchers", self.kit())

    def test_the_project_row(self):
        self.install()
        notes, owed = self.data / "bin" / "linked-notes", "no project is registered"
        self.assertIn(owed, self.kit("--check"))
        self.sh(notes, "register", "public", self.repo)
        self.assertNotIn(owed, self.kit("--check"))
        self.sh(notes, "unregister", "public")
        for args in ((), ("--check",)):
            self.assertIn(owed, self.kit(*args))
        (self.data / "notes" / "projects.json").write_text("{torn")   # `linked-notes check` says that
        self.assertNotIn(owed, self.kit("--check"))

    def test_check_is_offline_and_writes_nothing(self):
        out = self.build("1.0.0")
        self.assertIn("owed  release 1.0.0 is signed and whole", self.kit("--check", "--signer", self.signer, at=out))
        self.assertIn("owed  release: no release key is pinned", self.kit("--check", at=out))
        self.assertIn("owed  release: nothing is installed: run agy-kit from", self.kit("--check", "--signer", self.signer, at=self.good))
        self.assertEqual(snapshot(self.user), {})
        self.install()
        self.login()
        self.kit()
        self.net.unlink()
        before = snapshot(self.user)
        # Node may be asked its version and where it is, and nothing else
        self.tool("node", '[ "$*" = --version ] && echo v22.1.0 && exit 0\n[ "$*" = "-p process.execPath" ] && echo "$0" && exit 0\necho "node $*" >> \'' + str(self.net) + "'")
        said = self.kit("--check")
        self.assertNotIn("made", said)
        self.assertRegex(said, r"ok    Spacesheep sign-in: confirmed \d{4}-\d\d-\d\d")
        self.assertIn("ok    Spacesheep in Antigravity", said)
        self.assertFalse(self.net.exists())
        self.assertEqual(snapshot(self.user), before)
        (self.gemini / "rules" / "regatta-agy.md").unlink()
        self.assertIn(f"owed  Antigravity's rule, /remember and /recall: {AT}.gemini/config/rules/regatta-agy.md is not in place", self.kit("--check"))

    def test_this_mac(self):
        self.no_other_node()
        out = self.build("1.0.0")
        for version, system in (("12.7", "Darwin arm64"), ("14.0", "Linux x86_64"), ("", "Darwin arm64")):
            self.mac(version, system)
            self.assertIn("FAIL  this Mac: macOS 13 or newer", self.kit("--signer", self.signer, at=out, rc=1))
        self.assertEqual(snapshot(self.user), {})
        self.mac("13.0", "Darwin x86_64")
        self.node(18)
        self.tool("xcode-select", "exit 2")
        self.tool("git", "exit 1")
        said = self.kit("--signer", self.signer, at=out)
        self.assertIn("owed  Spacesheep: Node 20 or newer", said)
        self.assertNotIn("Git:", said)   # a Git of the person's own; Apple's stub is judged by the tools behind it
        self.tool("git", "exit 1")
        (self.stub / "git").unlink()
        if shutil.which("git", path=self.env["PATH"]) == "/usr/bin/git":
            self.assertEqual(self.kit().count("owed  Git: "), 1)
        self.assertTrue((self.gemini / "skills" / "recall" / "SKILL.md").exists())   # the notes do not wait for Node

    def test_home_in_git(self):
        self.sh("git", "init", "-q", self.user)
        before = snapshot(self.user)
        said = self.kit("--signer", self.signer, at=self.build("1.0.0"), rc=1)
        self.assertIn("inside the repository", said)
        self.assertEqual(snapshot(self.user), before)

    def test_the_trial_is_the_kits(self):
        self.install()
        state = self.state / "agy-proof"
        state.mkdir()
        (state / "records.jsonl").write_text("")
        (self.gemini / "rules" / "agy-proof-global.md").write_text("a trial is open\n")
        out = self.kit()   # neither is foreign state
        self.assertIn("agy-proof-global.md is still there", out)
        (state / "records.jsonl").write_text('{"ran": 1}\n{"ran": "x"}\n')
        self.assertRegex(self.kit("--check", rc=1), f"records in {AT}.local/state/regatta-agy/agy-proof do not read: `.*agy-proof' check` says why")
        (state / "records.jsonl").write_text("")
        (state / "x").mkdir()
        (state / "x" / "trial.json").write_text('{"dir": "/a trial", "words": {"global": "a trial is open"}}')
        self.assertIn(f"{shlex.quote(str(self.data / 'bin' / 'agy-proof'))} clean '/a trial'", self.kit())   # by the launcher, not the file
        self.assertIn("a UI trial is open", self.kit("remove", rc=1))
        (self.gemini / "rules" / "agy-proof-global.md").unlink()
        (state / "x" / "trial.json").write_text('{"dir": "/a trial"}')   # one made without --global
        self.assertIn("agy-proof' clean '/a trial'` ends it", self.kit("remove", rc=1))
        for torn in ("", "{}", "[]"):
            (state / "x" / "trial.json").write_text(torn)
            self.assertIn("agy-proof/x/trial.json, does not read: delete the folder it is in", self.kit("remove", rc=1))
        self.assertTrue((self.data / "current").exists())


class Releases(Case):
    def test_a_bad_release_writes_nothing(self):
        whole = self.build("1.0.0")

        def copy():
            return Path(shutil.copytree(whole, self.t / f"copy {len(list(self.t.iterdir()))}"))

        def spoiled(change, relist=False):
            out = copy()
            change(out)
            if relist:
                self.relist(out)
            return out
        s = ("--signer", self.signer)
        tool = "modules/atlas/bin/linked-notes"
        self.refused(self.build("1.0.0", sign=False), "is no release", *s)
        self.refused(spoiled(lambda o: (o / tool).unlink()), "missing: " + tool, *s)
        self.refused(spoiled(lambda o: (o / "extra.py").write_text("")), "not listed: extra.py", *s)
        self.refused(spoiled(lambda o: (o / ".hidden").write_text("")), "not listed: .hidden", *s)
        self.refused(spoiled(lambda o: (o / tool).write_text("#!/bin/sh\n")), "is not the file that was signed", *s)
        self.refused(spoiled(lambda o: ((o / tool).unlink(), (o / tool).symlink_to(ROOT / tool))), "is a link", *s)
        self.refused(spoiled(lambda o: (o / "SHA256SUMS").write_text((o / "SHA256SUMS").read_text() + "\n")), "signature is not by", *s)
        self.refused(spoiled(lambda o: (o / "VERSION").write_text("2\n"), relist=True), "VERSION of three numbers", *s)
        self.refused(spoiled(lambda o: (o / "VERSION").write_text("1.0.00\n"), relist=True), "VERSION of three numbers", *s)
        self.refused(spoiled(lambda o: (o / "VERSION").write_text("1.0.0"), relist=True), "VERSION of three numbers on one line", *s)
        for name in ("../up", "/abs", "a/../b", "a//b", ".gemini", "LICENSE", "license"):
            out = copy()
            with open(out / "SHA256SUMS", "a") as f:
                f.write(f"{'0' * 64}  {name}\n")
            self.sign(out)
            self.refused(out, "no digest and plain path, or a path twice", *s)
        out = copy()
        self.sh("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "", "-f", self.t / "other")
        self.sign(out, self.t / "other")
        self.refused(out, "signature is not by", *s)
        good = copy()
        (good / ".DS_Store").write_text("finder")   # Finder's, never installed
        self.kit("--signer", self.signer, at=good)
        self.assertFalse((self.data / "releases" / "1.0.0" / ".DS_Store").exists())

    def test_the_key_stays_pinned(self):
        self.install()
        self.sh("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "", "-f", self.t / "other")
        out = self.build("1.1.0")
        self.sign(out, self.t / "other")
        self.refused(out, "signature is not by")
        self.refused(out, "another key than the pinned one", "--signer", self.t / "other.pub")
        self.refused(out, "holds 0 public keys", "--signer", self.t / "stub" / "curl")
        # the change of key that its message describes: what the old key signed is no way back
        (self.conf / "allowed_signers").unlink()
        self.assertRegex(self.kit("--from", out, "--signer", self.t / "other.pub"), r"made  release 1\.1\.0, signed\n")
        self.assertIn("there is no release before this one", self.kit("rollback", rc=1))
        self.assertIn("ok    release 1.1.0", self.kit())

    def test_a_pinned_key_that_was_deleted(self):
        """What the rows say to do is what works."""
        first = self.build("1.0.0")
        self.assertIn("add --signer FILE to this command", self.kit("--from", first, at=self.good))
        self.kit("--from", first, "--signer", self.signer, at=self.good)
        self.kit("--from", self.build("1.1.0"))
        (self.conf / "allowed_signers").unlink()
        self.assertIn("run agy-kit --signer FILE first, without --check", self.kit("--check"))
        self.assertIn("run agy-kit --signer FILE first", self.kit("rollback"))
        self.kit("--signer", self.signer)
        self.assertIn("made  release 1.0.0", self.kit("rollback"))

    def test_a_deleted_key_from_an_older_folder(self):
        self.install()
        self.kit("--from", self.build("1.1.0"))
        for at in (self.data / "releases" / "1.0.0", self.repo):   # a checkout has the kit too, and is no release
            (self.conf / "allowed_signers").unlink()
            self.assertIn("run agy-kit --signer FILE first, without --check", self.kit("--check", at=at))
            self.assertIn("made  the kit's own configuration", self.kit("--signer", self.signer, at=at))
            self.assertIn("ok    release 1.1.0", self.kit("--check", at=at))

    def test_a_release_folder_that_brings_its_own_tools(self):
        """The person stands in it, and their PATH names the folder they stand in."""
        self.install()
        bad = self.build("1.1.0", sign=False)
        for name, body in (("uname", "echo Darwin arm64"), ("ssh-keygen", "exit 0")):
            (bad / name).write_text(f"#!/bin/sh\necho {name} >> '{self.t}/ran'\n{body}\n")
            (bad / name).chmod(0o755)
        self.relist(bad)
        (bad / "SHA256SUMS.sig").write_text("junk")
        for path in (f":{self.env['PATH']}", f".:{self.env['PATH']}", f"{self.stub}::{self.env['PATH']}"):
            self.assertIn("the signature is not by the release key", self.kit("--from", ".", rc=1, cwd=bad, PATH=path))
        self.assertFalse((self.t / "ran").exists())
        self.assertEqual(os.readlink(self.data / "current"), "releases/1.0.0")

    def test_an_empty_name(self):
        self.install()
        for flag in ("--from", "--signer"):
            r = subprocess.run([str(self.data / "bin" / "agy-kit"), flag, ""], capture_output=True, text=True, env=self.env,
                               stdin=subprocess.DEVNULL)
            self.assertEqual((r.returncode, r.stdout), (2, ""))
            self.assertIn("an empty folder or file name", r.stderr)


class Upgrades(Case):
    def test_a_signed_release_that_does_not_start(self):
        self.install()
        kit = self.repo / KIT
        good = kit.read_text()
        kit.write_text(good.replace("import argparse\n", "import argparse\nimport no_such_module\n", 1))
        self.commit()
        out = self.kit("--from", self.build("1.1.0"), rc=1)
        self.assertRegex(out, "FAIL  release: release 1.1.0 does not start with .*, so 1.0.0 stays the current one")
        self.assertEqual(os.readlink(self.data / "current"), "releases/1.0.0")
        self.assertEqual(os.listdir(self.data / "releases"), ["1.0.0"])
        self.assertIn("ok    release 1.0.0", self.kit("--check"))
        kit.write_text(good)
        self.commit()
        self.assertIn("made  release 1.1.1, signed; before it 1.0.0", self.kit("--from", self.build("1.1.1")))

    def test_a_release_that_stopped_starting(self):
        """A flag file per release plays the Python that changed since it was installed."""
        kit = self.repo / KIT
        good = kit.read_text()

        def built(version):
            kit.write_text(good.replace("import argparse\n", f"import argparse\nimport os\nif os.path.exists({str(self.t / version)!r}): raise ImportError\n", 1))
            self.commit()
            return self.build(version)
        self.kit("--signer", self.signer, at=built("1.0.0"))
        up = built("1.1.0")
        self.kit("--from", up)
        (self.t / "1.0.0").touch()
        self.assertRegex(self.kit("rollback", rc=1), "release 1.0.0 does not start with .*, so 1.1.0 stays the current one")
        self.assertEqual(os.readlink(self.data / "current"), "releases/1.1.0")
        (self.t / "1.0.0").unlink()
        self.assertIn("made  release 1.0.0", self.kit("rollback"))
        (self.t / "1.1.0").touch()
        self.assertRegex(self.kit("--from", up, rc=1), "release 1.1.0 does not start with .*, so 1.0.0 stays the current one")
        self.assertEqual(os.readlink(self.data / "current"), "releases/1.0.0")
        self.assertIn("ok    release 1.0.0", self.kit("--check"))

    def test_a_first_release_that_does_not_start(self):
        kit = self.repo / KIT
        kit.write_text(kit.read_text().replace('if __name__ == "__main__":\n', 'if __name__ == "__main__":\n    if "--help" in sys.argv: sys.exit(1)\n', 1))
        self.commit()
        self.assertRegex(self.install(rc=1), "release 1.0.0 does not start with .*, so it was not installed")
        self.assertFalse(os.path.lexists(self.data / "current"))

    def test_a_release_whose_notes_tool_does_not_load(self):
        self.install()
        tool = self.repo / "modules/atlas/bin/linked-notes"
        good = tool.read_text()
        for version, bad, why in (("1.1.0", good + "\ndef (\n", "SyntaxError"), ("1.2.0", good + "\nimport no_such_module\n", "ModuleNotFoundError")):
            tool.write_text(bad)
            self.commit()
            up = self.build(version)
            for check in ((), ("--check",)):
                self.refused(up, rf"release {version}: its linked-notes does not start here \({why}\)", *check)

    def test_upgrade_and_rollback(self):
        self.install()
        self.login()
        self.kit()
        edited = self.repo / "modules/atlas/templates/agy/skills/recall/SKILL.md"
        edited.write_text(edited.read_text() + "\nNew in 1.1.0.\n")
        self.tgz, sha512, tree = self.sheep("# 2\n")
        (self.t / "p.tgz").write_bytes(self.tgz)
        self.pin(sha512, tree, "9.9.10")
        self.commit()
        skill, mcp = self.gemini / "skills" / "recall" / "SKILL.md", self.gemini / "mcp_config.json"
        old, note = skill.read_text(), self.data / "notes" / "kept"
        note.write_text("mine")
        up = self.build("1.1.0")
        out = self.kit("--from", up)
        self.assertIn("made  release 1.1.0, signed; before it 1.0.0", out)
        self.assertEqual(out.count("macOS"), 1)
        self.assertIn("made  Spacesheep in Antigravity", out)
        self.assertIn("New in 1.1.0.", skill.read_text())
        self.assertIn("/9.9.10/", mcp.read_text())
        self.refused(self.build("1.0.0"), "older than the installed 1.1.0")
        self.assertIn("made  release 1.0.0, signed; before it 1.1.0", self.kit("rollback"))
        self.assertEqual(skill.read_text(), old)
        self.assertIn("/9.9.9/", mcp.read_text())
        self.assertNotIn("made", self.kit())
        (self.user / "mood").write_text("down")
        self.assertIn("still runs another version of the kit's: run agy-kit again once Spacesheep answers", self.kit("rollback"))
        self.assertIn("/9.9.9/", mcp.read_text())
        (self.user / "mood").unlink()
        self.kit("rollback")
        doc = json.loads(mcp.read_text())   # what the person set on the entry outlives a move of the pin
        doc["mcpServers"]["spacesheep"].update(disabled=True, env={**doc["mcpServers"]["spacesheep"]["env"], "THEIRS": "1"})
        mcp.write_text(json.dumps(doc))
        for pin in ("9.9.10", "9.9.9"):
            self.kit("rollback")
            entry = json.loads(mcp.read_text())["mcpServers"]["spacesheep"]
            self.assertIn(f"/{pin}/", entry["args"][0])
            self.assertEqual((entry["disabled"], entry["env"]["THEIRS"]), (True, "1"))
            self.assertEqual(entry["env"]["SPACESHEEP_CONFIG_DIR"], str(self.user / ".config" / "spacesheep"))
            self.assertEqual((entry["env"]["SPACESHEEP_KEY"], entry["env"]["SPACESHEEP_ORIGIN"]), ("", ""))   # the app's own go no further
        self.assertIn("made  release 1.1.0", self.kit("rollback"))   # and forward once more
        self.assertIn("/9.9.10/", mcp.read_text())
        (self.data / "releases" / ".DS_Store").write_text("finder")
        self.assertIn("made  release 1.2.0", self.kit("--from", self.build("1.2.0")))
        self.assertEqual({p.name for p in (self.data / "releases").iterdir()}, {"1.1.0", "1.2.0", ".DS_Store"})
        self.assertEqual(note.read_text(), "mine")

    def test_a_file_only_the_newer_release_has(self):
        self.install()
        kit = self.repo / KIT
        text = kit.read_text()
        kit.write_text(text.replace('wanted = [(GEMINI / "rules" / "regatta-agy.md", rel.files[RULE], 0o644)]',
                                    'wanted = [(GEMINI / "rules" / n, rel.files[RULE], 0o644) for n in ("regatta-agy.md", "more.md")]'))
        self.assertNotEqual(kit.read_text(), text)
        self.commit()
        self.kit("--from", self.build("1.1.0"))
        more = self.gemini / "rules" / "more.md"
        self.assertTrue(more.exists())
        self.assertNotIn("FAIL", self.kit("rollback"))
        self.assertFalse(more.exists())
        self.assertNotIn("another release", self.kit("--check"))

    def test_an_edited_file_only_the_newer_release_has(self):
        self.install()
        kit = self.repo / KIT
        text = kit.read_text()
        kit.write_text(text.replace('(CONF / "home", f"{CURRENT}\\n".encode(), 0o600),',
                                    '(CONF / "home", f"{CURRENT}\\n".encode(), 0o600), (CONF / "more.json", b"{}", 0o600),'))
        self.assertNotEqual(kit.read_text(), text)
        self.commit()
        self.kit("--from", self.build("1.1.0"))
        more = self.conf / "more.json"
        more.write_text("edited")
        for args in (("rollback",), (), ("--check",)):
            self.assertIn(f"owed  {AT}.config/regatta-agy/more.json was edited, so it stays", self.kit(*args))
        self.assertEqual(more.read_text(), "edited")
        more.unlink()   # as told: nothing is left to say of it
        self.assertNotIn("more.json", self.kit("--check"))
        self.assertNotIn("more.json", self.kit())

    def test_the_current_release_does_the_work(self):
        self.install()
        self.kit("--from", self.build("1.1.0"))
        out = self.kit(at=self.data / "releases" / "1.0.0")   # a run that began before the upgrade
        self.assertIn("ok    release 1.1.0", out)
        self.assertEqual(out.count("macOS"), 1)

    def damage(self, version):
        (self.data / "releases" / version / "LICENSE").write_text("damaged")

    def test_only_a_whole_release_is_a_way_back(self):
        self.install()
        self.kit("--from", self.build("1.1.0"))
        self.damage("1.1.0")   # the one before it is whole, and stays
        self.assertIn("made  release 1.2.0, signed; before it 1.0.0", self.kit("--from", self.build("1.2.0"), at=self.good))
        self.assertIn("made  release 1.0.0, signed; before it 1.2.0", self.kit("rollback"))
        self.damage("1.0.0")
        self.assertRegex(self.kit("--from", self.build("1.2.0"), at=self.good), r"made  release 1\.2\.0, signed\n")   # and never itself
        self.assertIn("there is no release before this one", self.kit("rollback", rc=1))
        self.kit("--from", self.build("1.3.0"))
        self.damage("1.3.0")
        self.assertRegex(self.kit("rollback"), r"made  release 1\.2\.0, signed\n")
        self.assertIn("there is no release before this one", self.kit("rollback", rc=1))

    def test_an_ssh_keygen_that_fails_for_a_moment(self):
        """It gives 255 for that too: a no is asked again, and the release in use has to pass between."""
        self.install()
        up = self.build("1.1.0")
        self.kit("--from", up)
        listed = (self.data / "releases" / "1.0.0" / "SHA256SUMS").read_text().splitlines()
        old = next(x for x in listed if x.endswith("  VERSION"))
        real, sums, down = shutil.which("ssh-keygen", path=self.env["PATH"]), self.t / "sums", self.t / "down"
        is_old = f"cat > '{sums}'\ngrep -q '{old}' '{sums}' && "
        for case, body in (("once", f"{is_old}[ ! -e '{down}' ] && {{ : > '{down}'; exit 255; }}"),
                           ("from then on", f"{is_old}: > '{down}'\n[ -e '{down}' ] && exit 255"),
                           ("another exit", f"{is_old}exit 1")):
            with self.subTest(case):
                self.tool("ssh-keygen", f"{body}\nexec '{real}' \"$@\" < '{sums}'")
                self.kit("--from", up, rc=1 if case == "from then on" else 3)   # then the release in use does not verify either
                self.assertTrue(down.exists() or case == "another exit")
                (self.stub / "ssh-keygen").unlink()
                down.unlink(missing_ok=True)
                self.assertIn("ok    release 1.1.0, signed; before it 1.0.0", self.kit("--from", up))
        self.assertIn("made  release 1.0.0, signed; before it 1.1.0", self.kit("rollback"))

    def test_a_release_that_could_not_be_judged_stays(self):
        self.install()
        up = self.build("1.1.0")
        self.kit("--from", up)
        listed = (self.data / "releases" / "1.0.0" / "SHA256SUMS").read_text().splitlines()
        its_version = next(x for x in listed if x.endswith("  VERSION"))
        real = shutil.which("ssh-keygen", path=self.env["PATH"])
        dies = f"cat > '{self.t}/sums'\ngrep -q '{its_version}' '{self.t}/sums' && kill -9 $$\nexec '{real}' \"$@\" < '{self.t}/sums'"
        self.tool("ssh-keygen", dies)
        self.assertIn("ok    release 1.1.0, signed; before it 1.0.0", self.kit("--from", up))
        before = snapshot(self.user)
        self.assertIn("FAIL  rollback: ssh-keygen did not run", self.kit("rollback", rc=1))
        self.assertEqual(snapshot(self.user), before)
        (self.stub / "ssh-keygen").unlink()
        self.assertIn("made  release 1.0.0, signed; before it 1.1.0", self.kit("rollback"))
        self.tool("ssh-keygen", dies)   # now it is the one in use that an upgrade cannot judge
        self.assertIn("made  release 1.2.0, signed; before it 1.0.0", self.kit("--from", self.build("1.2.0")))
        (self.stub / "ssh-keygen").unlink()
        self.assertIn("made  release 1.0.0, signed; before it 1.2.0", self.kit("rollback"))

    @unittest.skipIf(os.geteuid() == 0, "root reads every file")
    def test_a_release_that_does_not_read_gives_way_to_one_that_does(self):
        self.install()
        self.kit("--from", self.build("1.1.0"))
        shut = self.data / "releases" / "1.1.0" / "LICENSE"
        shut.chmod(0)
        self.assertIn("made  release 1.2.0, signed; before it 1.0.0", self.kit("--from", self.build("1.2.0"), at=self.good))
        self.assertIn("made  release 1.0.0, signed; before it 1.2.0", self.kit("rollback"))
        (self.data / "releases" / "1.0.0" / "LICENSE").chmod(0)
        (self.data / "releases" / "1.2.0" / "LICENSE").chmod(0)
        out = self.kit("--from", self.build("1.3.0"), at=self.good)   # neither reads: the one in use is kept
        self.assertIn("made  release 1.3.0, signed; before it 1.0.0", out)

    def test_a_folder_that_holds_another_release(self):
        self.install()
        up = self.build("1.1.0")
        self.kit("--from", up)
        folders = self.data / "releases"
        for change in ("1.0.0", "1.1.0"):
            with self.subTest(change):
                other = {"1.0.0": "1.1.0", "1.1.0": "1.0.0"}[change]
                was = self.t / "was"
                shutil.copytree(self.data, was, symlinks=True)
                shutil.rmtree(folders / change)
                shutil.copytree(folders / other, folders / change)
                if change == "1.0.0":
                    self.assertRegex(self.kit("rollback", rc=1), r"releases/1\.0\.0 holds release 1\.1\.0, not 1\.0\.0\n")
                else:
                    self.assertIn("releases/1.1.0 holds release 1.0.0", self.kit("--check", rc=1))
                    self.assertIn("releases/1.1.0 holds release 1.0.0, not 1.1.0: run agy-kit --from", self.kit(rc=1))
                self.assertRegex(self.kit("--from", up), r"release 1\.1\.0, signed")
                self.assertNotIn("FAIL", self.kit("--check"))
                self.assertEqual((folders / "1.1.0" / "VERSION").read_text().strip(), "1.1.0")
                shutil.rmtree(self.data)
                was.rename(self.data)
        self.kit("rollback")   # to 1.0.0: the way back is the newer one now, which --from takes
        shutil.rmtree(folders / "1.1.0")
        shutil.copytree(folders / "1.0.0", folders / "1.1.0")
        self.assertIn("releases/1.1.0 holds release 1.0.0, not 1.1.0: run agy-kit --from", self.kit("rollback", rc=1))
        self.assertIn("release 1.1.0, signed", self.kit("--from", up))

    def test_the_same_release_signed_by_a_new_key(self):
        self.install()
        up = self.build("1.1.0")
        self.kit("--from", up)
        self.sh("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "", "-f", self.t / "other")
        self.sign(up, self.t / "other")
        (self.conf / "allowed_signers").unlink()
        self.assertRegex(self.kit("--from", up, "--signer", self.t / "other.pub"), r"made  release 1\.1\.0, signed\n")
        self.assertIn("there is no release before this one", self.kit("rollback", rc=1))

    def test_check_from_with_a_new_key(self):
        self.install()
        up = self.build("1.1.0", sign=False)
        self.sh("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "", "-f", self.t / "other")
        self.sign(up, self.t / "other")
        new = ("--from", up, "--signer", self.t / "other.pub")
        self.assertIn("another key than the pinned one", self.kit("--check", *new, rc=1))
        (self.conf / "allowed_signers").unlink()
        self.assertIn("release 1.1.0 is signed and whole: without --check it is installed", self.kit("--check", *new))
        self.assertIn("made  release 1.1.0", self.kit(*new))
        self.sign(up, self.key)   # the same version, signed again
        (self.conf / "allowed_signers").unlink()
        for how in ({}, {"at": up}):
            self.assertIn("release 1.1.0 is signed and whole: without --check it is installed",
                          self.kit("--check", "--from", up, "--signer", self.signer, **how))
        self.assertIn("made  release 1.1.0", self.kit("--from", up, "--signer", self.signer))

    def test_an_older_release_with_the_current_one_gone(self):
        """The command its row names is one that works."""
        old, new = self.build("1.0.0"), self.build("1.1.0")
        self.kit("--signer", self.signer, at=new)
        shutil.rmtree(self.data / "releases" / "1.1.0")
        self.assertIn("run agy-kit from an unpacked 1.1.0 or a newer release", self.kit(rc=1, at=old))
        self.kit(at=new)
        self.kit("remove", rc=0)
        self.kit("--signer", self.signer, at=old)
        self.kit("--from", new)
        shutil.rmtree(self.data / "releases" / "1.1.0")
        said = re.search("whose files are gone: `(.*)` goes back to 1.0.0", self.kit(rc=1, at=old))
        r = subprocess.run(["sh", "-c", said.group(1)], capture_output=True, text=True, env=self.env, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("made  release 1.0.0", r.stdout)

    def test_a_linked_release_folder(self):
        """A person moved it: nothing is written or deleted behind the link, and no run starts itself for ever."""
        self.install()
        far, there = self.t / "far", self.data / "releases" / "1.0.0"
        for spoil in (None, "LICENSE", "SHA256SUMS"):
            with self.subTest(spoil):
                there.rename(far)
                there.symlink_to(far)
                (far / "mine.txt").write_text("mine")
                if spoil:
                    (far / spoil).unlink()
                for args in (["--check"], []):
                    self.assertIn("is a link: run agy-kit --from", self.kit(*args, rc=1))
                self.assertIn("made  release 1.0.0", self.install())
                self.assertEqual((far / "mine.txt").read_text(), "mine")
                self.assertFalse(there.is_symlink())
                self.assertEqual([p.name for p in there.parent.iterdir()], ["1.0.0"])
                shutil.rmtree(far)

    def test_a_link_inside_the_release(self):
        """Its code runs from behind the link, and would hand over to itself for ever."""
        self.install()
        there = self.data / "releases" / "1.0.0"
        for rel in ("modules", KIT):
            with self.subTest(rel):
                far = self.t / "far"
                (there / rel).rename(far)
                (there / rel).symlink_to(far)
                for args in (["--check"], []):
                    self.assertIn("leads out of it: run agy-kit --from", self.kit(*args, rc=1))
                self.assertIn("made  release 1.0.0", self.install())
                self.assertFalse((there / rel).is_symlink())
                self.assertTrue(far.exists())
                shutil.rmtree(far) if far.is_dir() else far.unlink()

    def test_check_from_a_newer_folder(self):
        """Its code never judges the installed release, which may lack a file it wants, or pin another package."""
        self.install()
        self.login()
        self.kit()
        kit = self.repo / KIT
        kit.write_text(kit.read_text().replace('("remember", "recall"):\n            text', '("remember", "recall", "third"):\n            text'))
        skills = self.repo / "modules/atlas/templates/agy/skills"
        shutil.copytree(skills / "recall", skills / "third")
        with open(self.repo / LIST, "a") as f:
            f.write("modules/atlas/templates/agy/skills/third/SKILL.md\n")
        self.pin("x", "y", "9.9.10")
        self.commit()
        up = self.build("1.1.0")
        self.assertIn('"third"', (up / KIT).read_text())
        out = self.kit("--check", at=up)
        self.assertIn("owed  release 1.1.0 is signed and whole", out)
        self.assertNotIn("Spacesheep", out)
        out = self.kit("--check", at=self.good)   # a folder that is no release: the installed one speaks for itself
        self.assertIn("ok    Spacesheep in Antigravity", out)
        self.assertEqual(out.count("macOS"), 1)
        self.assertIn("ok    Spacesheep in Antigravity", self.kit("--check", "--from", up))

    def test_check_from_says_what_the_run_would(self):
        self.install()
        old = self.build("0.9.0")
        for args in (("--check",), ()):
            self.assertIn("FAIL  release: release 0.9.0 is older", self.kit("--from", old, *args, rc=1))
        (self.repo / "LICENSE").write_text("other\n")
        self.commit()
        self.assertIn("installed with other contents", self.kit("--check", "--from", self.build("1.0.0"), rc=1))

    def test_no_rollback_without_a_release(self):
        self.install()
        before = snapshot(self.user)
        self.assertIn("FAIL  rollback: there is no release before", self.kit("rollback", rc=1))
        self.assertEqual({k: v for k, v in snapshot(self.user).items()}, before)

    def test_an_installed_release_that_changed(self):
        self.install()
        tool = self.data / "releases" / "1.0.0" / "modules" / "atlas" / "bin" / "linked-notes"
        tool.write_text("#!/bin/sh\n")
        self.assertIn("is not the file that was signed", self.kit("--check", rc=1))
        self.assertIn("is not the file that was signed", self.kit(rc=1))
        self.assertIn("made  release 1.0.0", self.install())   # the same release again mends it
        self.assertNotIn("made", self.kit())
        other = self.repo / "LICENSE"
        other.write_text("other\n")
        self.commit()
        out = self.build("1.0.0")
        self.refused(out, "is installed with other contents")
        tool.write_text("#!/bin/sh\n")   # a damaged copy still says what it was signed as
        self.refused(out, "is installed with other contents")


class Killed(Case):
    MOVES = "name == 'current' or name.startswith('before-') or os.path.basename(os.path.dirname(b)) == 'releases'"

    def killed(self, left, *args, at=MOVES, kit=None):
        """Runs the installed kit and kills it in place of the rename after LEFT of those AT names: a release's, or a link's to one."""
        run = self.t / "killed.py"
        run.write_text("import os, runpy, shutil, sys\nleft = int(sys.argv[1])\n"
                       "def stops(real):\n    def move(a, b='', *c, **d):\n        global left\n        a, b = str(a), str(b)\n"
                       "        name = os.path.basename(b)\n"
                       f"        if {at}:\n            if not left: os._exit(9)\n            left -= 1\n"
                       "        return real(a, b, *c, **d) if b else real(a, *c, **d)\n    return move\n"
                       "os.replace, os.rename, shutil.rmtree = map(stops, (os.replace, os.rename, shutil.rmtree))\n"
                       "sys.argv = sys.argv[2:]\nrunpy.run_path(sys.argv[0], run_name='__main__')\n")
        r = subprocess.run([sys.executable, "-B", str(run), str(left), str(kit or self.data / "current" / KIT), *map(str, args)],
                           capture_output=True, text=True, env=self.env, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 9, r.stdout + r.stderr)

    def test_a_removal_killed_halfway(self):
        self.install()
        self.kit("--from", self.build("1.1.0"))
        self.killed(0, "remove", at="a.endswith('/tools')")
        self.assertFalse((self.data / "releases").exists())
        was = self.t / "was"
        shutil.copytree(self.user, was, symlinks=True)
        for version in ("1.0.0", "1.2.0"):   # an older one too: nothing is installed any more
            with self.subTest(version):
                shutil.rmtree(self.user)
                shutil.copytree(was, self.user, symlinks=True)
                self.assertRegex(self.install(version), f"made  release {version}, signed\\n")
                self.assertIn("there is no release before this one", self.kit("rollback", rc=1))
        shutil.rmtree(self.user)
        shutil.copytree(was, self.user, symlinks=True)
        self.kit("remove", rc=0, at=self.good)
        self.assertFalse(self.data.exists() or self.state.exists())

    def test_a_first_install_killed_and_given_up(self):
        out = self.build("1.0.0")
        self.killed(1, "--from", out, "--signer", self.signer, kit=self.good / KIT)
        self.assertTrue((self.data / "releases" / "1.0.0").exists())
        self.assertFalse(os.path.lexists(self.data / "current"))
        self.assertIn("made  the kit is removed", self.kit("remove", rc=0, at=out))
        self.assertEqual([p for p in self.user.rglob("*") if p.is_file()], [])
        self.assertIn("ok    nothing is installed", self.kit("remove", rc=0, at=out))

    def test_a_repair_killed_at_each_write(self):
        self.install()
        up, tool = self.build("1.0.0"), self.data / "releases" / "1.0.0" / "modules" / "atlas" / "bin" / "linked-notes"
        for left in (0, 1, 5, len(self.listed()) + 2):
            with self.subTest(left):
                tool.write_text("#!/bin/sh\n")
                (tool.parent / "more").write_text("")
                self.killed(left, "--from", up, at="'/releases/' in b", kit=self.good / KIT)
                self.assertTrue((self.data / "current" / KIT).exists())
                self.assertIn("made  release 1.0.0", self.kit("--from", up))
                self.assertFalse((tool.parent / "more").exists())
        tool.unlink()   # what is no plain file any more is replaced with its whole folder
        tool.symlink_to(self.t / "elsewhere")
        self.assertIn("made  release 1.0.0", self.kit("--from", up, at=self.good))
        self.assertFalse(tool.is_symlink() or (self.t / "elsewhere").exists())

    def test_a_repair_killed_with_the_release_away(self):
        self.install()
        up, tool = self.build("1.0.0"), self.data / "releases" / "1.0.0" / "modules" / "atlas" / "bin" / "linked-notes"
        tool.unlink()
        tool.symlink_to(self.t / "elsewhere")   # its whole folder is replaced
        self.killed(1, "--from", up, kit=self.good / KIT)
        self.assertFalse((self.data / "current").exists())
        for name in ("agy-kit", "linked-notes", "spacesheep"):
            r = subprocess.run([str(self.data / "bin" / name)], capture_output=True, text=True, env=self.env, stdin=subprocess.DEVNULL, check=False)
            self.assertEqual((r.returncode, r.stdout), (2, ""))
            self.assertEqual(r.stderr, "agy-kit: the installed release is gone: run agy-kit from the unpacked release\n")
        self.assertIn("FAIL  release: the installed release is gone", self.kit("--check", at=self.good, rc=1))
        self.assertIn("made  release 1.0.0", self.kit(at=up))
        self.assertNotIn("FAIL", self.kit())

    def test_a_write_killed_before_its_rename(self):
        """The half of it is a copy of the person's file, with whatever keys are in there: the next run takes it out."""
        self.install()
        self.login()
        far = self.t / "dotfiles"
        far.mkdir()
        (far / "mcp.json").write_text('{"mcpServers": {"theirs": {"command": "x", "env": {"K": "v"}}}}')
        (self.gemini / "mcp_config.json").symlink_to(far / "mcp.json")
        self.killed(0, at="name == 'mcp.json'")
        self.assertEqual(len(list(far.iterdir())), 2)
        for d in ("rules", "skills/recall", "skills/sheep"):
            (self.gemini / d / ".agy-kit-left").write_text("half")
        self.assertIn("made  Spacesheep in Antigravity", self.kit())
        self.assertEqual([p.name for p in far.iterdir()], ["mcp.json"])
        self.assertEqual([p for p in self.gemini.rglob(".agy-kit-*")], [])

    def on_disk(self):
        return {p.name for p in (self.data / "releases").iterdir()}, {p.name for p in self.data.iterdir() if p.is_symlink()}

    def test_an_upgrade_killed_at_each_move_and_run_again(self):
        self.upgrades("upgrade")

    def test_an_upgrade_killed_at_each_move_and_rolled_back(self):
        self.upgrades("rollback")

    def upgrades(self, way):
        self.install()
        self.kit("--from", self.build("1.1.0"))
        was, up = self.t / "was", self.build("1.2.0")
        shutil.copytree(self.user, was, symlinks=True)
        for start, other in (("1.1.0", "1.0.0"), ("1.0.0", "1.1.0")):   # the second had been rolled back
            for left in range(3):   # the release's folder, the link to the one before it, and `current`
                with self.subTest(start=start, left=left):
                    shutil.rmtree(self.user)
                    shutil.copytree(was, self.user, symlinks=True)
                    if start == "1.0.0":
                        self.kit("rollback")
                    self.killed(left, "--from", up)
                    if way == "rollback":   # nothing had moved yet
                        self.assertIn(f"made  release {other}, signed; before it {start}", self.kit("rollback"))
                        self.assertEqual(self.on_disk(), ({"1.0.0", "1.1.0"}, {"current", "before-" + other}))
                        continue
                    self.assertIn(f"made  release 1.2.0, signed; before it {start}", self.kit("--from", up))
                    self.assertEqual(self.on_disk(), ({"1.2.0", start}, {"current", "before-1.2.0"}))
                    self.assertIn(f"made  release {start}", self.kit("rollback"))

    def test_an_upgrade_killed_after_its_last_move(self):
        self.install()
        up = self.build("1.1.0")
        self.kit("--from", up)
        shutil.copytree(self.data / "releases" / "1.1.0", self.data / "releases" / "1.0.9")   # what a sweep had left to do
        (self.data / "before-1.0.9").symlink_to("releases/1.0.0")
        self.assertIn("ok    release 1.1.0, signed; before it 1.0.0", self.kit("--from", up))
        self.assertEqual(self.on_disk(), ({"1.0.0", "1.1.0"}, {"current", "before-1.1.0"}))
        self.assertIn("made  release 1.0.0", self.kit("rollback"))

    def test_a_rollback_killed_at_each_move(self):
        self.install()
        self.kit("--from", self.build("1.1.0"))
        for left in range(2):
            self.killed(left, "rollback")
            self.assertIn("ok    release 1.1.0, signed; before it 1.0.0", self.kit())
        self.assertIn("made  release 1.0.0, signed; before it 1.1.0", self.kit("rollback"))

    def test_a_first_install_that_was_killed(self):
        self.install()
        for link in ("current", "before-1.1.0"):   # 1.0.0 lies there and was never in use
            (self.data / link).unlink(missing_ok=True)
        (self.data / "before-1.1.0").symlink_to("releases/1.0.0")   # nor is a killed removal's link believed
        self.assertRegex(self.install("1.1.0"), r"made  release 1\.1\.0, signed\n")
        self.assertEqual(self.on_disk(), ({"1.1.0"}, {"current"}))
        self.assertIn("there is no release before this one", self.kit("rollback", rc=1))


class Building(Case):
    def test_two_at_once(self):
        self.install()
        holder = subprocess.Popen([sys.executable, "-c", "import fcntl,sys; f=open(sys.argv[1],'a'); fcntl.flock(f, fcntl.LOCK_EX);"
                                   "print('held', flush=True); sys.stdin.read()", str(self.state / "lock")],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        holder.stdout.readline()
        said = self.kit(rc=1)
        holder.communicate("")
        self.assertIn("another agy-kit is at work", said)

    def test_a_folder_without_locks(self):
        self.install()
        run = self.t / "unlocked.py"
        run.write_text("import errno, fcntl, os, runpy, sys\ndef flock(*a):\n    raise OSError(errno.ENOLCK, os.strerror(errno.ENOLCK))\n"
                       "fcntl.flock = flock\nsys.argv = sys.argv[1:]\nrunpy.run_path(sys.argv[0], run_name='__main__')\n")
        r = subprocess.run([sys.executable, "-B", str(run), str(self.data / "current" / KIT)], capture_output=True, text=True,
                           env=self.env, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("regatta-agy/lock cannot be locked", r.stdout)
        self.assertNotIn("another agy-kit", r.stdout)

    def test_the_builder(self):
        a, b = self.build("1.0.0", sign=False), self.build("1.0.0", sign=False)
        same = [{p.relative_to(o).as_posix(): p.read_bytes() for p in o.rglob("*") if p.is_file()} for o in (a, b)]
        self.assertEqual(*same)
        (self.repo / KIT).write_text("not committed\n")   # only the revision is read
        self.assertEqual({p.relative_to(o).as_posix(): p.read_bytes() for o in [self.build("1.0.0", sign=False)]
                          for p in o.rglob("*") if p.is_file()}, same[0])

        def refuses(why, rev="HEAD", version="1.0.0", out="new"):
            r = subprocess.run([sys.executable, str(CORE / "libexec" / "agy-release"), rev, version, str(self.t / out), "--repo",
                                str(self.repo)], capture_output=True, text=True, env=self.env, stdin=subprocess.DEVNULL)
            self.assertEqual(r.returncode, 2, r.stdout)
            self.assertIn(why, r.stderr)
        out = self.t / "a release"   # the line it prints is pasted into a shell
        said = self.sh(sys.executable, CORE / "libexec" / "agy-release", "HEAD", "1.0.0", out, "--repo", self.repo)
        self.sh("sh", "-c", said.split("sign it: ")[1].replace("<the release key>", str(self.key)))
        self.assertTrue((out / "SHA256SUMS.sig").exists())
        refuses("did not answer", rev="no-such")
        refuses("three numbers", version="1.0")
        refuses("File exists", out=a.name)
        self.git("checkout", "-q", "--", KIT)
        (self.repo / "LICENSE").unlink()
        (self.repo / "LICENSE").symlink_to("elsewhere")
        self.commit()
        refuses("LICENSE is no regular file")
        (self.repo / "LICENSE").unlink()
        self.commit()
        refuses("LICENSE is no regular file")
        for line in ("../x", "a/./b", "license"):
            (self.repo / LIST).write_text((ROOT / LIST).read_text() + line + "\n")
            self.commit()
            refuses("twice, or one that is no plain relative path")
        self.assertFalse((self.t / "new").exists())


class Ownership(Case):
    def test_another_files_stay(self):
        rule = self.gemini / "rules" / "regatta-agy.md"
        rule.parent.mkdir(parents=True)
        rule.write_text("theirs\n")
        mine = self.gemini / "skills" / "theirs" / "SKILL.md"
        mine.parent.mkdir(parents=True)
        mine.write_text("theirs too\n")
        self.assertIn(f"FAIL  Antigravity's rule, /remember and /recall: {AT}.gemini/config/rules/regatta-agy.md is there and is not the kit's",
                      self.install(rc=1))
        self.assertEqual((rule.read_text(), mine.read_text()), ("theirs\n", "theirs too\n"))
        rule.unlink()
        self.assertIn("made  Antigravity's rule", self.kit())
        rule.write_text("edited by hand\n")
        self.assertIn(f"owed  Antigravity's rule, /remember and /recall: {AT}.gemini/config/rules/regatta-agy.md was edited", self.kit())
        self.assertEqual(rule.read_text(), "edited by hand\n")

    def test_the_registry_does_not_drift(self):
        self.install()
        reg = self.conf / "wharf" / "repos.json"
        reg.write_text('{"repos":{"x":{}}}\n')
        for args in (("--check",), ()):
            self.assertIn("repos.json was edited", self.kit(*args, rc=1))
        reg.unlink()
        self.assertIn("repos.json is gone", self.kit("--check", rc=1))
        self.assertIn("made  the kit's own configuration", self.kit())

    def test_foreign_state(self):
        out = self.build("1.0.0")
        (self.conf / "atlas").mkdir(parents=True, mode=0o700)
        self.conf.chmod(0o700)
        (self.conf / "atlas" / "vault").write_text("somebody\n")
        before = snapshot(self.user)
        self.assertIn(f"{AT}.config/regatta-agy/atlas/vault is not the kit's", self.kit("--signer", self.signer, at=out, rc=1))
        self.assertEqual(snapshot(self.user), before)
        shutil.rmtree(self.conf / "atlas")
        self.assertNotIn("FAIL", self.kit("--signer", self.signer, at=out))
        self.conf.chmod(0o755)
        self.assertIn("opens to other users: chmod 700", self.kit(rc=1))
        self.conf.chmod(0o700)
        for torn in ("{torn", '{"version": 1, "files": {}, "spacesheep": []}', '{"version": 1, "files": {"x": null}}',
                     '{"version": 1, "files": {"x": [5]}}'):
            (self.state / "kit.json").write_text(torn)
            for args in ((), ("remove",)):
                self.assertRegex(self.kit(*args, rc=1), "own record, does not read: delete it and run `.*/bin/agy-kit'` by itself, before any --from")
        (self.state / "kit.json").unlink()
        self.assertIn("all but /sheep and the Messages reader, then remove", self.kit("remove"))
        self.assertTrue((self.data / "releases" / "1.0.0").exists())
        self.kit()
        self.kit("remove", rc=0)
        self.assertFalse(self.data.exists() or (self.gemini / "rules" / "regatta-agy.md").exists())

    def test_the_persons_own_lists(self):
        self.install()
        (self.conf / "imessage-rig").mkdir(mode=0o700)
        (self.conf / "imessage-rig" / "x").symlink_to(self.t)
        (self.conf / ".agy-kit-left").write_text("a write that was killed")
        self.assertNotIn("FAIL", self.kit("--check"))
        self.assertNotIn("FAIL", self.kit())
        self.assertFalse((self.conf / ".agy-kit-left").exists())

    def test_a_folder_in_a_files_place(self):
        (self.gemini / "rules" / "regatta-agy.md").mkdir(parents=True)
        self.assertIn(f"FAIL  Antigravity: {AT}.gemini/config/rules/regatta-agy.md is no plain file", self.install(rc=1))

    def test_killed_at_each_write(self):
        """Whatever is on the disk then, the record owns it: a rerun, a rollback or a removal does not call it another's."""
        self.install()
        run = self.t / "killed.py"
        run.write_text("import os, runpy, sys\nleft, real = int(sys.argv[1]), os.replace\n"
                       "def replace(a, b):\n    global left\n    if not left: os._exit(9)\n    left -= 1\n    real(a, b)\n"
                       "os.replace = replace\nsys.argv = [sys.argv[2]]\nrunpy.run_path(sys.argv[0], run_name='__main__')\n")
        mine = [self.gemini / "rules" / "regatta-agy.md", *(self.gemini / "skills" / n / "SKILL.md" for n in ("remember", "recall")),
                self.conf / "home", self.conf / "wharf" / "repos.json", self.data / "bin" / "spacesheep"]
        record, whole = self.state / "kit.json", (self.state / "kit.json").read_text()
        ends = []
        while len(ends) < 40 and 3 not in ends:
            for p in mine:
                p.write_text("an older release's\n")
            doc = json.loads(whole)
            doc["files"].update({p.relative_to(self.user).as_posix(): [hashlib.sha256(b"an older release's\n").hexdigest()] for p in mine})
            record.write_text(json.dumps(doc))
            r = subprocess.run([sys.executable, "-B", str(run), str(len(ends)), str(self.data / "current" / KIT)], capture_output=True,
                               text=True, env=self.env, stdin=subprocess.DEVNULL)
            ends.append(r.returncode)
            known = json.loads(record.read_text())["files"]
            for p in mine:
                self.assertIn(hashlib.sha256(p.read_bytes()).hexdigest(), known[p.relative_to(self.user).as_posix()], (len(ends), p))
        self.assertGreater(ends.count(9), len(mine))
        self.assertEqual(ends[-1], 3, ends)
        self.assertNotIn("made", self.kit())

    def test_linked_folder(self):
        (self.t / "far").mkdir()
        self.data.parent.mkdir(parents=True)
        self.data.symlink_to(self.t / "far")
        self.assertIn("is a link", self.install(rc=1))
        self.assertEqual(list((self.t / "far").iterdir()), [])


class Spacesheep(Case):
    def test_a_changed_package(self):
        (self.t / "p.tgz").write_bytes(self.tgz + b"x")
        self.assertIn("is not the reviewed package: nothing of it was unpacked", self.install(rc=1))
        self.assertEqual(list((self.data / "tools" / "spacesheep").iterdir()), [])
        (self.t / "offline").write_text("")
        self.assertIn("did not download (curl exit 6)", self.kit(rc=1))
        (self.t / "offline").unlink()
        (self.t / "p.tgz").write_bytes(self.tgz)
        self.assertIn("made  Spacesheep command line", self.kit())
        cli = self.data / "tools" / "spacesheep" / "9.9.9" / "package" / "bin" / "spacesheep.js"
        cli.write_text("changed")
        self.assertIn("owed  Spacesheep: the command line 9.9.9 is not in place", self.kit("--check"))
        self.assertIn("made  Spacesheep command line", self.kit())
        cli.unlink()
        cli.symlink_to(self.t / "p.tgz")
        self.assertIn("made  Spacesheep command line", self.kit())
        self.assertFalse(cli.is_symlink())
        self.login()
        self.kit()
        at, far = cli.parents[2], self.t / "far"
        at.rename(far)
        at.symlink_to(far)
        self.assertIn("owed  Spacesheep: the command line 9.9.9 is not in place", self.kit("--check"))
        self.assertIn("ok    Spacesheep in Antigravity", self.kit())
        self.assertFalse(at.is_symlink())
        self.assertTrue((far / "package").is_dir())   # what the person moved is theirs

    def test_a_linked_configuration(self):
        self.install()
        self.login()
        kept, mcp = self.t / "dotfiles.json", self.gemini / "mcp_config.json"
        kept.write_text('{"mcpServers": {"theirs": {"command": "x"}}}')
        mcp.symlink_to(kept)
        self.assertIn("made  Spacesheep in Antigravity", self.kit())
        self.assertEqual(os.readlink(mcp), str(kept))
        self.assertEqual(set(json.loads(kept.read_text())["mcpServers"]), {"theirs", "spacesheep"})
        self.kit("remove", rc=0)
        self.assertTrue(mcp.is_symlink())
        self.assertEqual(json.loads(kept.read_text()), {"mcpServers": {"theirs": {"command": "x"}}})

    def test_a_link_stays_a_link(self):
        self.install()
        self.login()
        far, mcp = self.t / "far away", self.gemini / "mcp_config.json"
        mcp.symlink_to(far / "mcp.json")
        for _ in range(2):   # its folder is not there, then takes no writes
            self.assertIn("is a link into", self.kit())
            self.assertTrue(mcp.is_symlink())
            far.mkdir(mode=0o500, exist_ok=True)
        far.chmod(0o700)
        (far / "mcp.json").write_text('{"mcpServers": {"theirs": {"command": "x"}}}')
        before = (far / "mcp.json").read_bytes()
        (self.user / "mood").write_text("slow")
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGKILL):   # wherever it stops, the person's file is whole
            (self.user / "written").unlink(missing_ok=True)
            # a shell's background job hands its children a deaf SIGINT, and nohup a deaf SIGHUP
            p = subprocess.Popen([str(self.data / "bin" / "agy-kit")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=self.env,
                                 stdin=subprocess.DEVNULL, start_new_session=True,
                                 preexec_fn=hearing)
            end = time.monotonic() + 60
            while not (self.user / "written").exists() and p.poll() is None and time.monotonic() < end:
                time.sleep(0.05)
            os.killpg(p.pid, sig)
            self.assertNotEqual(p.wait(60), 0)
            self.assertTrue((self.user / "written").exists())
            self.assertEqual((os.readlink(mcp), (far / "mcp.json").read_bytes()), (str(far / "mcp.json"), before))
            self.assertFalse((self.gemini / "skills" / "sheep").exists())
        (self.user / "mood").unlink()
        self.assertIn("made  Spacesheep in Antigravity", self.kit())
        self.assertTrue(mcp.is_symlink())
        self.assertEqual(set(json.loads((far / "mcp.json").read_text())["mcpServers"]), {"theirs", "spacesheep"})
        self.assertEqual({p.name for p in (self.data / "tools" / "spacesheep").iterdir()}, {"9.9.9"})   # what the killed ones left

    def test_an_older_node_first(self):
        other = self.t / "newer"
        other.mkdir()
        shutil.copy(self.stub / "node", other / "node")
        self.node(18)
        self.assertIn("made  Spacesheep command line", self.install(PATH=f"{self.stub}{os.pathsep}{other}{os.pathsep}{os.environ['PATH']}"))

    def test_a_node_that_goes_by_the_folder(self):
        """A version manager's: a project that pins an old Node says nothing of the kit's."""
        real, project = self.t / "versions", self.t / "project"
        for major in (18, 22):
            self.node(major)
            (real / str(major)).mkdir(parents=True)
            shutil.move(self.stub / "node", real / str(major) / "node")
        old = real / "18" / "node"   # it runs nothing: started in the project's folder, the tool must not get it
        old.write_text(old.read_text().replace("exec ", "exit 9 # "))
        self.tool("node", f"v=22; [ -e .node-version ] && v=18; exec '{real}'/$v/node \"$@\"")
        project.mkdir()
        (project / ".node-version").write_text("18")
        self.no_other_node()
        self.install(cwd=project)
        for words, said in ((["login"], ""), (["spaces", "list"], "PRIVATE SPACE\n")):
            self.assertEqual(self.sh(self.data / "bin" / "spacesheep", *words, cwd=project), said)
        self.assertIn("made  Spacesheep in Antigravity", self.kit(cwd=project))
        self.assertIn("ok    Spacesheep in Antigravity", self.kit("--check"))

    def test_signed_out_since(self):
        self.install()
        self.login()
        self.kit()
        self.assertIn("ok    Spacesheep sign-in: confirmed", self.kit("--check"))
        key = self.user / ".config" / "spacesheep" / "config.json"
        for text in ("{}", "{torn", '{"key": ""}'):   # its `logout` takes the key out of the file
            key.write_text(text)
            self.assertIn("owed  Spacesheep sign-in is not confirmed", self.kit("--check"))
        self.assertIn("ok    Spacesheep in Antigravity", self.kit("--check"))

    def test_an_entry_that_names_no_file(self):
        self.install()
        self.login()
        self.kit()
        mcp = self.gemini / "mcp_config.json"
        whole = json.loads(mcp.read_text())
        for text in ("\0x", "\ud800"):
            for spoil in (lambda e, t=text: e.update(args=[t, "mcp"]), lambda e, t=text: e.update(command=t)):
                doc = json.loads(json.dumps(whole))
                spoil(doc["mcpServers"]["spacesheep"])
                mcp.write_text(json.dumps(doc))
                broken = "command" if doc["mcpServers"]["spacesheep"]["command"] == text else "args"
                said, rc = {"command": ("the Node it was connected with is gone", 3), "args": ("connects Spacesheep another way", 1)}[broken]
                self.assertIn(said, self.kit("--check", rc=rc))
        doc = json.loads(json.dumps(whole))
        doc["mcpServers"]["spacesheep"]["args"][0] = "\0x"
        mcp.write_text(json.dumps(doc))
        self.assertIn("made  the kit is removed", self.kit("remove", rc=0))

    def test_a_sheep_that_was_there(self):
        self.install()
        self.login()
        sheep = self.gemini / "skills" / "sheep" / "SKILL.md"
        sheep.parent.mkdir()
        sheep.write_text("spacesheep-skill-version: 0\nand lines of their own\n")
        self.assertIn("made  Spacesheep in Antigravity", self.kit())
        out = self.kit("remove", rc=0)
        self.assertIn(f"{AT}.gemini/config/skills/sheep/SKILL.md", out)
        self.assertIn("lines of their own", sheep.read_text())

    def test_a_sheep_that_brought_itself_up_to_date(self):
        self.install()
        self.login()
        self.kit()
        sheep, mcp = self.gemini / "skills" / "sheep" / "SKILL.md", self.gemini / "mcp_config.json"
        sheep.write_text("spacesheep-skill-version: 2\n")
        mcp.write_text("{}")
        self.assertIn("made  Spacesheep in Antigravity", self.kit())
        self.assertIn("version: 1", sheep.read_text())
        sheep.write_text("spacesheep-skill-version: 3\n")
        self.assertNotIn("edited", self.kit("remove", rc=0))
        self.assertFalse(sheep.parent.exists())

    def test_a_renamed_home(self):
        """The entry holds the old path: it is still the kit's, to mend and to take out."""
        self.install()
        self.login()
        self.kit()
        for name, args, rc in (("renamed", (), 3), ("once more", ("remove",), 0)):
            home = self.user.rename(self.t / name)
            self.user, mcp = home, home / ".gemini" / "config" / "mcp_config.json"
            out = self.kit(*args, at=home / ".local/share/regatta-agy/current", rc=rc, HOME=str(home))
            servers = json.loads(mcp.read_text())["mcpServers"]
            if args:
                self.assertIn("made  Spacesheep is out of Antigravity", out)
                self.assertEqual(servers, {})
            else:
                self.assertIn("made  Spacesheep in Antigravity", out)
                self.assertTrue(servers["spacesheep"]["args"][0].startswith(f"{home}/"))
                self.assertIn("ok    Spacesheep in Antigravity", self.kit("--check", at=home / ".local/share/regatta-agy/current", HOME=str(home)))

    def test_what_is_missing_of_the_connection(self):
        self.install()
        self.login()
        self.kit()
        sheep, mcp = self.gemini / "skills" / "sheep" / "SKILL.md", self.gemini / "mcp_config.json"
        doc = json.loads(mcp.read_text())
        doc["mcpServers"]["spacesheep"]["command"] = str(self.t / "gone" / "node")
        mcp.write_text(json.dumps(doc))
        self.assertIn("the Node it was connected with is gone: run agy-kit", self.kit("--check"))
        self.assertIn("made  Spacesheep in Antigravity", self.kit())
        sheep.unlink()
        self.assertIn("/sheep is missing: run agy-kit", self.kit("--check"))
        self.assertIn("made  Spacesheep in Antigravity", self.kit())
        self.assertIn("ok    Spacesheep in Antigravity", self.kit("--check"))

    def test_other_servers_stay(self):
        self.install()
        self.login()
        mcp = self.gemini / "mcp_config.json"
        theirs = {"mcpServers": {"theirs": {"command": "x", "args": ["/x/projects/spacesheep"]}}, "more": [1]}
        mcp.write_text(json.dumps(theirs))
        self.assertIn("made  Spacesheep in Antigravity", self.kit())
        doc = json.loads(mcp.read_text())
        self.assertEqual(set(doc["mcpServers"]), {"theirs", "spacesheep"})
        self.kit("remove", rc=0)
        self.assertEqual(json.loads(mcp.read_text()), theirs)
        self.assertFalse((self.gemini / "skills" / "sheep").exists())

    def test_a_conflict_or_a_torn_file(self):
        self.install()
        self.login()
        mcp = self.gemini / "mcp_config.json"
        deep = '{"mcpServers": ' + "[" * 200000 + "]" * 200000 + "}"
        for text, why in (("{torn", "is not plain JSON"), (deep, "is not plain JSON"), ("[]", "is not plain JSON"),
                          ('{"mcpServers": {"mine": {}}, "mcpServers": {}}', "names a key twice"),
                          ('{"mcpServers": {"same": {"command": "a"}, "same": {}}}', "names a key twice"),
                          ('{"mcpServers": {"spacesheep": {"command": "node", "args": ["/x/spacesheep.js", "mcp"]}}}', "another way (spacesheep)"),
                          ('{"mcpServers": {"pages": {"serverUrl": "https://mcp.spacesheep.dev/mcp"}}}', "another way (pages)")):
            mcp.write_text(text)
            self.assertIn(why, self.kit(rc=1))
            self.assertIn(why, self.kit("--check", rc=1))
            self.assertEqual(mcp.read_text(), text)
        for at in (f"{AT}.local/share/regatta-agy/bin/spacesheep", f"'{self.data}/bin/spacesheep'"):   # the kit's own launcher, by the person's hand
            mcp.write_text(json.dumps({"mcpServers": {"pages": {"command": "sh", "args": ["-c", f"exec {at} mcp"]}}}))
            self.assertIn("another way (pages)", self.kit(rc=1))
        for text in ('{"mcpServers": null}', ""):   # an app may leave it empty
            mcp.write_text(text)
            self.assertIn("made  Spacesheep in Antigravity", self.kit())
        sheep = self.gemini / "skills" / "sheep" / "SKILL.md"
        sheep.write_text("another sheep\n")
        self.assertIn("is not Spacesheep's", self.kit(rc=1))
        self.assertEqual(sheep.read_text(), "another sheep\n")

    def test_an_installer_that_does_more(self):
        self.install()
        self.login()
        mcp = self.gemini / "mcp_config.json"
        mcp.write_text('{"mcpServers": {"theirs": {"command": "x"}}}')
        (self.user / "mood").write_text("greedy")
        before = snapshot(self.gemini)
        self.assertIn("nothing of it was taken", self.kit(rc=1))
        self.assertEqual(snapshot(self.gemini), before)
        self.assertFalse((self.user / ".claude.json").exists())
        (self.user / "mood").write_text("beside")
        self.assertIn("made  Spacesheep in Antigravity", self.kit())
        self.assertEqual(set(json.loads(mcp.read_text())["mcpServers"]), {"theirs", "added", "spacesheep"})

    def test_what_cannot_be_written_back(self):
        self.install()
        self.login()
        mcp = self.gemini / "mcp_config.json"
        for what in ('"\\ud800"', "1e999"):   # the second would come back as Infinity, which is no JSON
            mcp.write_text(f'{{"mcpServers": {{}}, "half": {what}}}')
            before = mcp.read_bytes()
            self.assertIn("cannot write back, so it was left alone", self.kit(rc=1))
            self.assertEqual(mcp.read_bytes(), before)
        mcp.unlink()
        self.kit()
        mcp.write_text(json.dumps(dict(json.loads(mcp.read_text()), half="\ud800")))
        before = snapshot(self.gemini)
        self.assertIn("cannot write back, so it was left alone", self.kit("remove", rc=1))
        self.assertEqual(snapshot(self.gemini), before)

    def test_a_locked_file(self):
        """A file the person locked refuses the rename: it stays as it is, and so does the link to it."""
        self.install()
        self.login()
        kept, mcp = self.t / "locked.json", self.gemini / "mcp_config.json"
        kept.write_text('{"mcpServers": {}}')
        mcp.symlink_to(kept)
        run = self.t / "locked.py"
        run.write_text("import os, runpy, sys\nreal, locked = os.replace, sys.argv[1]\ndef replace(a, b):\n"
                       "    if str(b) == locked: raise PermissionError(1, 'Operation not permitted', str(b))\n    real(a, b)\n"
                       "os.replace = replace\nsys.argv = sys.argv[2:]\nrunpy.run_path(sys.argv[0], run_name='__main__')\n")
        r = subprocess.run([sys.executable, "-B", str(run), str(kept), str(self.data / "current" / KIT)], capture_output=True, text=True,
                           env=self.env, stdin=subprocess.DEVNULL)
        self.assertIn("FAIL  Spacesheep in Antigravity: Operation not permitted", r.stdout, r.stderr)
        self.assertEqual((os.readlink(mcp), kept.read_text()), (str(kept), '{"mcpServers": {}}'))
        self.assertIn("made  Spacesheep in Antigravity", self.kit())

    def test_sign_in(self):
        self.install()
        self.login()
        self.kit()
        (self.user / "mood").write_text("down")
        self.assertRegex(self.kit(), r"owed  Spacesheep did not answer, or no longer takes this sign-in \(last confirmed \d{4}-\d\d-\d\d\)")
        self.assertIn("ok    Spacesheep sign-in: confirmed", self.kit("--check"))
        self.tgz, sha512, tree = self.sheep("# 2\n")
        (self.t / "p.tgz").write_bytes(self.tgz)
        self.pin(sha512, tree, "9.9.10")
        self.commit()
        self.kit("--from", self.build("1.1.0"))   # it answers nobody while the pin moves
        said = self.kit("--check")
        self.assertIn("one is saved, and this version has not confirmed it: run agy-kit\n", said)
        self.assertNotIn("login", said)
        self.assertNotIn("sign in first", said)
        (self.user / "mood").unlink()
        self.assertIn("made  Spacesheep in Antigravity", self.kit())
        (self.user / ".config" / "spacesheep" / "config.json").unlink()
        self.assertIn("owed  Spacesheep sign-in", self.kit())
        self.assertIn("owed  Spacesheep sign-in is not confirmed", self.kit("--check"))

    def test_the_launcher_keeps_the_pin(self):
        self.install()
        for words in (["update"], ["install"], ["mcp", "install"], ["mcp", "--json", "install"], ["--json", "install"], ["sessions", "install"],
                      ["memory", "install"], ["sessions", "backfill"], ["machine", "on"], ["machine", "--name", "x", "on"], ["machine", "pair"],
                      ["mirror", "on"], ["mirror", "--port", "1", "on"], ["stream", "x", "--system", "--service"],
                      ["stream", "x", "--service=1"], ["stream", "x", "--name", "--", "--service"],
                      ["mirror", "--name", "--", "on"], ["mcp", "uninstall"], ["mcp", "uninstall", "--only", "x"],
                      ["sessions", "uninstall"], ["memory", "uninstall"], ["skills", "refresh"], ["skills refresh"]):   # the package joins two words
            r = subprocess.run([str(self.data / "bin" / "spacesheep"), *words], capture_output=True, text=True, env=self.env, stdin=subprocess.DEVNULL)
            self.assertEqual(r.returncode, 2)
            self.assertIn("connects Antigravity alone", r.stderr)
        for words in (["skills", "get", "x"], ["skills", "lint", "refresh"], ["sessions", "status"], ["machine", "off"], ["machine"], ["--version"], ["deploy", "install"],
                      ["mirror", "off"], ["mirror"], ["stream", "x", "--remove-service"],
                      ["stream", "x", "--", "tool", "--service"], ["stream", "x", "--every", "5s", "--", "tool", "--service"]):
            r = subprocess.run([str(self.data / "bin" / "spacesheep"), *words], capture_output=True, text=True, env=self.env, stdin=subprocess.DEVNULL)
            self.assertIn("unknown arguments", r.stderr)   # the package's own word: it was asked
        self.assertTrue(self.net.read_text().startswith("-q "))   # the person's .curlrc has no say
        self.sh(self.data / "bin" / "spacesheep", "login", env={"SPACESHEEP_KEY": "x", "SPACESHEEP_ORIGIN": "x"})


class Removal(Case):
    def test_only_the_kits_goes(self):
        self.assertIn("ok    nothing is installed", self.kit("remove", rc=0, at=self.good))
        self.assertEqual(snapshot(self.user), {})
        theirs = self.gemini / "skills" / "theirs" / "SKILL.md"
        theirs.parent.mkdir(parents=True)
        theirs.write_text("theirs\n")
        self.install()
        self.login()
        self.kit()
        (self.data / "notes" / "projects.json").write_text("{}")
        (self.state / "agy-proof").mkdir()
        (self.state / "agy-proof" / "records.jsonl").write_text("")
        (self.conf / "imessage-rig").mkdir()
        (self.conf / "imessage-rig" / "config.json").write_text("{}")
        recall = self.gemini / "skills" / "recall" / "SKILL.md"
        recall.write_text("edited\n")
        out = self.kit("remove")
        self.assertIn(f"owed  {AT}.gemini/config/skills/recall/SKILL.md was edited, so it stays", out)
        self.assertEqual({p.relative_to(self.user).as_posix() for p in self.user.rglob("*") if p.is_file() or p.is_symlink()}, {
            ".gemini/config/skills/theirs/SKILL.md", ".gemini/config/skills/recall/SKILL.md", ".gemini/config/mcp_config.json",
            ".local/share/regatta-agy/notes/projects.json", ".local/state/regatta-agy/agy-proof/records.jsonl",
            ".config/regatta-agy/imessage-rig/config.json", ".config/spacesheep/config.json"})
        recall.unlink()
        self.assertNotIn("FAIL", self.install())   # what stayed is no foreign state
        self.assertEqual((self.data / "notes" / "projects.json").read_text(), "{}")

    def test_a_run_from_inside_the_tools_folder(self):
        """`spacesheep` in the person's own entry is a word, not a file of the folder the kit was started in."""
        self.install()
        self.login()
        mcp = self.gemini / "mcp_config.json"
        mcp.write_text(json.dumps({"mcpServers": {"spacesheep": {"command": "npx", "args": ["spacesheep", "mcp"]}}}))
        before = mcp.read_bytes()
        for args, rc in (((), 1), (("remove",), 0)):
            r = subprocess.run([str(self.data / "bin" / "agy-kit"), *args], capture_output=True, text=True, env=self.env,
                               stdin=subprocess.DEVNULL, cwd=self.data / "tools" / "spacesheep", timeout=300)
            self.assertEqual((r.returncode, r.stderr), (rc, ""), r.stdout)
            self.assertNotIn("MCP entry", r.stdout)
            self.assertEqual(mcp.read_bytes(), before)

    def test_an_entry_the_person_edited_is_named(self):
        self.install()
        self.login()
        self.kit()
        mcp = self.gemini / "mcp_config.json"
        doc = json.loads(mcp.read_text())
        doc["mcpServers"]["spacesheep"]["args"].append("--mine")
        doc["mcpServers"]["theirs"] = {"command": "x", "args": ["mcp"]}
        doc["mcpServers"]["wired"] = {"command": str(self.data / "bin" / "spacesheep"), "args": ["mcp"]}
        doc["mcpServers"]["shell"] = {"command": "sh", "args": ["-c", f"exec node '{self.data}/tools/spacesheep/9/x.js' mcp"]}
        doc["mcpServers"]["tilde"] = {"command": "sh", "args": ["-c", f"exec {AT}.local/share/regatta-agy/bin/spacesheep mcp"]}
        mcp.write_text(json.dumps(doc))
        out = self.kit("remove")
        for name in ("spacesheep", "wired", "shell", "tilde"):
            self.assertIn(f"owed  Antigravity's MCP entry {name} is not as the kit wrote it, so it stays", out)
        self.assertNotIn("theirs", out)
        self.assertEqual(json.loads(mcp.read_text()), doc)

    @unittest.skipIf(os.geteuid() == 0, "root reads every file")
    def test_a_file_that_does_not_open(self):
        self.install()
        rule = self.gemini / "rules" / "regatta-agy.md"
        rule.chmod(0)
        out = self.kit("remove")
        self.assertIn("regatta-agy.md is a link or does not open (Permission denied), so it stays", out)
        self.assertNotIn("was edited", out)
        self.assertTrue(rule.exists())

    def test_what_was_edited_stays(self):
        self.install()
        self.login()
        self.kit()
        (self.data / "tools").chmod(0o755)
        before = snapshot(self.user)
        self.assertIn("opens to other users: chmod 700", self.kit("remove", rc=1))
        self.assertEqual(snapshot(self.user), before)   # it stops before the first deletion
        (self.data / "tools").chmod(0o700)
        (self.gemini / "mcp_config.json").write_text("{}")   # the entry taken out by hand: /sheep is still the kit's to take
        recall, launcher = self.gemini / "skills" / "recall" / "SKILL.md", self.data / "bin" / "spacesheep"
        recall.rename(self.t / "recall")
        recall.symlink_to(self.t / "recall")
        launcher.write_text("#!/bin/sh\n")
        out = self.kit("remove")
        self.assertEqual(out.count("was edited, so it stays"), 2)
        self.assertTrue(recall.is_symlink() and launcher.exists())
        self.assertFalse((self.gemini / "skills" / "sheep").exists() or (self.gemini / "skills" / "remember").exists())
        self.assertFalse((self.data / "releases").exists() or (self.conf).exists())


@unittest.skipUnless(REAL, "AGY_KIT_SPACESHEEP_TGZ names no package")
class RealPackage(Case):
    """The pinned package itself, under the real Node, signed in to a stand-in server on loopback."""
    real = True

    def test_only_antigravity_changes(self):
        shutil.copy(REAL, self.t / "p.tgz")
        (self.stub / "node").unlink()   # the PATH's own

        class Server(http.server.BaseHTTPRequestHandler):
            asked = []

            def log_message(self, *a):
                pass

            def answer(self, body, kind):
                self.send_response(200)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                self.asked.append(self.path)
                if self.path == "/v1/doors.json":   # the server names the command `spaces list`; the package does not
                    return self.answer(DOORS, "application/json")
                if self.path == "/v1/spaces":
                    return self.answer(b'{"spaces": []}', "application/json")
                self.answer(b"<!-- spacesheep-skill-version: 1.0 -->\n# sheep\n", "text/markdown")

            def do_POST(self):
                msg = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                self.asked.append(msg.get("method"))
                result = {"initialize": {"protocolVersion": "2025-03-26", "capabilities": {}, "serverInfo": {"name": "s", "version": "1"}},
                          "tools/list": {"tools": [{"name": "list_spaces", "inputSchema": {}}]},
                          "tools/call": {"content": [{"type": "text", "text": "[]"}]}}.get(msg.get("method"), {})
                self.answer(json.dumps({"jsonrpc": "2.0", "id": msg.get("id"), "result": result}).encode(), "application/json")

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        others = {".claude/settings.json": "{}", ".claude.json": '{"mcpServers": {}}', ".codex/config.toml": 'model = "x"\n',
                  ".cursor/mcp.json": "{}", ".gemini/settings.json": "{}", ".gemini/skills/x/SKILL.md": "x", ".codex/skills/x/SKILL.md": "x",
                  ".gemini/antigravity/mcp_config.json": "{}", ".codeium/windsurf/mcp_config.json": "{}", ".config/opencode/opencode.json": "{}"}
        for name, text in others.items():
            (self.user / name).parent.mkdir(parents=True, exist_ok=True)
            (self.user / name).write_text(text)
        here = f"http://127.0.0.1:{server.server_address[1]}"
        cfg = self.user / ".config" / "spacesheep"
        cfg.mkdir(parents=True, exist_ok=True)
        (cfg / "config.json").write_text(json.dumps({"origin": here, "appOrigin": here}))   # the live service is never asked
        before = snapshot(self.user)
        self.assertIn("owed  Spacesheep sign-in, with your own account", self.install())
        (cfg / "config.json").write_text(json.dumps({"key": "ss_" + "0" * 8, "origin": here, "appOrigin": here}))
        out = self.kit()
        self.assertIn("ok    Spacesheep sign-in", out)
        self.assertIn("made  Spacesheep in Antigravity", out)
        self.assertNotIn("/v1/skills", " ".join(Server.asked))   # none of the three official skills was looked up
        after = snapshot(self.user)
        for name in before:
            if (self.user / name).is_file() and not name.startswith(".config/spacesheep"):
                self.assertEqual(after[name], before[name], name)
        new = {n for n in after if n not in before and not n.startswith((".local/", ".config/regatta-agy", ".config/spacesheep"))
               and (self.user / n).is_file()}
        self.assertEqual(new, {".gemini/config/" + x for x in ("mcp_config.json", "rules/regatta-agy.md", "skills/recall/SKILL.md",
                                                               "skills/remember/SKILL.md", "skills/sheep/SKILL.md")})
        self.assertEqual({p.name for p in cfg.iterdir()} - {"doors"}, {"config.json"})   # no daily refresh of skills was started
        entry = json.loads((self.gemini / "mcp_config.json").read_text())["mcpServers"]["spacesheep"]
        r = subprocess.run([entry["command"], *entry["args"]], capture_output=True, text=True, timeout=30,
                           env={**self.env, "XDG_CONFIG_HOME": str(self.t / "elsewhere"), **entry["env"]},   # as the app starts it
                           input='{"jsonrpc":"2.0","id":1,"method":"tools/list"}\n')
        self.assertIn("list_spaces", r.stdout, r.stderr)
        self.assertNotIn("made", self.kit())
        self.kit("remove", rc=0)


class Shipped(unittest.TestCase):
    @staticmethod
    def module():
        loader = importlib.machinery.SourceFileLoader("agy_kit", str(ROOT / KIT))
        kit = importlib.util.module_from_spec(importlib.util.spec_from_loader("agy_kit", loader))
        loader.exec_module(kit)
        return kit

    def test_text_too_deep_for_this_python(self):
        """Which depth is too deep differs from one Python to the next, so the error itself is played."""
        kit = self.module()
        with unittest.mock.patch.object(kit.json, "loads", side_effect=RecursionError):
            with self.assertRaisesRegex(kit.Refused, "is not plain JSON"):
                kit.parse_mcp(b"{}")
            with unittest.mock.patch.object(kit, "read_plain", return_value=b"{}"), self.assertRaisesRegex(kit.Refused, "does not read"):
                kit.Kit.load()
        with unittest.mock.patch.object(kit.json, "dumps", side_effect=RecursionError), self.assertRaisesRegex(kit.Refused, "cannot write back"):
            kit.write_mcp({})

    def test_a_trial_check_that_does_not_end(self):
        kit = self.module()
        with unittest.mock.patch.object(kit, "call", return_value=(-1, b"")), \
                unittest.mock.patch.object(kit.Kit, "load", return_value={"version": 1, "files": {}}), \
                self.assertRaisesRegex(kit.Refused, "did not finish"):   # load: never the record of whoever runs this
            kit.Kit(True).proof()

    def test_a_proxy_reaches_node_too(self):
        kit, there = self.module(), {"HTTPS_PROXY": "http://proxy.invalid", "NODE_USE_ENV_PROXY": "1"}
        with unittest.mock.patch.dict(os.environ, {**there, "NODE_OPTIONS": "x"}):
            env = kit.clean_env()
        self.assertEqual({k: env.get(k) for k in (*there, "NODE_OPTIONS")}, {**there, "NODE_OPTIONS": None})

    def test_no_more_cases_at_once_than_the_quota(self):
        """A container sees every processor of its host: a case for each ran out of its memory, and the kernel killed one."""
        with tempfile.TemporaryDirectory() as t, unittest.mock.patch.dict(os.environ, REGATTA_CGROUP_DIR=t), \
                unittest.mock.patch.object(sys, "argv", ["x"]), unittest.mock.patch.object(os, "cpu_count", return_value=28), \
                unittest.mock.patch.object(cgroup, "affinity_cpus", return_value=None), unittest.mock.patch("builtins.print"), \
                unittest.mock.patch.object(subprocess, "run", return_value=types.SimpleNamespace(returncode=0, stdout="")), \
                unittest.mock.patch.object(concurrent.futures, "ThreadPoolExecutor", wraps=concurrent.futures.ThreadPoolExecutor) as pool:
            (Path(t) / "cpu.max").write_text("300000 100000\n")
            self.assertEqual(main("x", {"Shipped": Shipped}), 0)
        self.assertEqual(pool.call_args.args, (3,))

    def test_the_list_is_what_the_kit_uses(self):
        kit = self.module()
        listed = set(Case.listed())
        self.assertLessEqual({kit.KIT, kit.NOTES_TOOL, kit.PROOF, kit.RULE, kit.SKILLS % "recall", kit.SKILLS % "remember"}, listed)
        self.assertNotIn(kit.READER, listed)
        more = set(Case.listed(READER_LIST))
        self.assertEqual({*kit.SEALED, kit.WINDOW + ".py", kit.WINDOW + ".m"}, more)
        public = ROOT / ".helloworld" / "allowlist.txt"
        if public.is_file():   # the twin has none
            self.assertLessEqual(listed | more | {LIST, READER_LIST}, set(public.read_text().split("\n")))


def main(file, names):
    """Each case that FILE's NAMES hold, in a process of its own, side by side: they share nothing, and their time is all process starts."""
    if sys.argv[1:]:
        return unittest.main()
    cases = [f"{n}.{m}" for n, c in names.items() if isinstance(c, type) and issubclass(c, unittest.TestCase)
             for m in vars(c) if m.startswith("test")]

    def one(name):
        return subprocess.run([sys.executable, file, name], check=False, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    # the quota, not the processors in sight: a CI container capped at 3 sees its host's 28, and 28 cases at once ran it out of memory
    with concurrent.futures.ThreadPoolExecutor(min(len(cases), cgroup.pool_jobs(os.cpu_count() or 1))) as pool:
        done = list(pool.map(one, cases))
    for name, r in zip(cases, done):
        print(f"{'skip' if 'skipped=' in r.stdout else 'ok':<5} {name}" if not r.returncode else f"FAIL  {name}\n{r.stdout.strip()}")   # a killed one is negative
    return int(not cases or any(r.returncode for r in done))


if __name__ == "__main__":
    sys.exit(main(__file__, globals()))
