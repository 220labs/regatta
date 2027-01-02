"""The gh gate, started by name in a real bash (docs/vendor-github-parity-redo-2026-12-21.md, S11 to S13).

A copy of the wharf and core modules runs in a temp folder. The one seam is that copy's `run_context.py`: it wraps the
real one with the login's home and the records' folder moved into the temp folder, which no environment of a caller
does. The gh past the gate is a stand-in that logs its words, environment and stdin; what the gate itself asks GitHub
(`gh api <path>`, two words) it answers from a case's table and logs apart. No case reaches a network or the host's gh.
This process is the session: each case stamps its record."""
import base64
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlsplit

MODULES = Path(__file__).resolve().parents[2]
T = Path(os.path.realpath(tempfile.mkdtemp(prefix="gh-gate-")))
GATE = T / "modules/wharf/gate"
HOME, BIN, LOG, RECORDS = T / "home", T / "bin", T / "log", T / "records"
ANSWERS, ASKED = T / "answers.json", T / "asked.log"
REPOS = HOME / "projects"
SEALED = "acme/qz-sealed"
MACHINE = "machine-token-x"
OPEN = {"machine_account": "machine", "repos": {"r": {"github": "o/r"}, "sealed": {"github": SEALED}}}
SCOPED = {**OPEN, "scopes": {"qz": {"confidential": True, "repos": ["sealed"]}}}
BRANCH = "claude/x/run"
rc = None   # the core's run_context, loaded in setUpModule


def pull(number, ref, slug="o/r"):
    """GitHub's row of a pull request whose head is REF of SLUG."""
    return {"number": number, "head": {"ref": ref, "label": slug.split("/")[0] + ":" + ref, "repo": {"full_name": slug}}}


# GitHub in the table: {"names": {a name: the present one}, "pulls": {a present name: its rows}, "fails": a stderr,
# "at": the one name that fails, else every one}
STAND_IN = """#!%s -I
import json, os, sys
from urllib.parse import parse_qsl
args = sys.argv[1:]
if len(args) == 2 and args[0] == "api":   # the gate's own read
    with open(%r, "a") as f:
        f.write(args[1] + "\\n")
    table = json.load(open(%r))
    if args[1] == "user":   # whose login the host's gh has
        sys.exit(print(json.dumps({"login": table.get("login", "owner")})))
    path, _, query = args[1].partition("?")
    slug, _, tail = path[len("repos/"):].partition("/pulls")
    now = table["names"].get(slug)
    fails = table.get("fails") if table.get("at", slug) == slug else None
    if fails or os.environ.get("GH_TOKEN") != %r or now is None:
        sys.exit(fails or "gh: Not Found (HTTP 404)")
    if not query:
        sys.exit(print(json.dumps({"full_name": now})))
    asked = dict(parse_qsl(query))
    assert now == slug and asked["state"] == "all" and asked["per_page"] == "100" and ":" in asked["head"], args
    sys.exit(print(json.dumps([r for r in table["pulls"].get(slug, []) if r["head"]["label"] == asked["head"]])))
if args[:2] == ["auth", "token"]:   # the core's voice_token: this host's gh holds no machine login, bar one case
    login = os.path.join(os.environ["HOME"], "gh-login")
    sys.exit(print(open(login).read()) if os.path.exists(login) else 1)
if args[:2] == ["auth", "git-credential"]:
    print("username=x\\npassword=" + os.environ.get("GH_TOKEN", "the-host-login"))
stdin = sys.stdin.read() if "--input" in args or "--body-file" in args else None
with open(%r, "a") as f:
    f.write(json.dumps({"words": args, "env": dict(os.environ), "stdin": stdin, "cwd": os.getcwd(), "seen": os.listdir(),
                        "files": [open(a[a.index("/"):].partition("#")[0]).read(99) for a in args if "/gh-remote/" in a]}) + "\\n")
if "proxy" in args:
    sys.exit('Post "https://api.github.com/graphql": Forbidden')
if "offline" in args:
    sys.exit("error connecting to api.github.com\\ncheck your internet connection or https://githubstatus.com")
if args[:2] in (["release", "create"], ["release", "new"]) and {"--verify-tag", "v9"} <= set(args):   # GitHub has every tag but v9
    sys.exit("tag v9 doesn't exist in the repo o/r, aborting due to --verify-tag flag")
sys.exit(7 if "seven" in args else 0)
"""


def script(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)


def clean_env(**more):
    env = {"PATH": os.pathsep.join([str(GATE), str(BIN), os.environ["PATH"]]), "HOME": str(HOME), "GH_TOKEN": "gh-gate",
           "GIT_CONFIG_NOSYSTEM": "1", "LC_ALL": "C"}
    env.update(more)
    return env


def git(folder, *args):
    subprocess.run(["git", "-C", str(folder), *args], check=True, capture_output=True, env=clean_env())


def repo(folder, slug):
    folder.mkdir(parents=True)
    git(folder, "init", "-q")
    git(folder, "remote", "add", "origin", "https://github.com/%s.git" % slug)


def registry(what):
    f = HOME / ".config/regatta/wharf/repos.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(what if isinstance(what, str) else json.dumps(what))


def setUpModule():
    global rc
    skip = shutil.ignore_patterns("__pycache__")
    for part in ("wharf/gate", "wharf/hooks", "wharf/lib", "wharf/.claude-plugin", "regatta/hooks"):
        shutil.copytree(MODULES / part, T / "modules" / part, ignore=skip)
    core = T / "modules/regatta/hooks"
    core.joinpath("run_context.py").rename(core / "run_context_real.py")
    core.joinpath("run_context.py").write_text(
        "import run_context_real as real\n"
        "def login_home():\n    return %r\n"
        "def read():\n    return real.read(root=%r)\n"
        "chain = real.chain\n"
        "def session():\n    return real.session(root=%r)\n" % (str(HOME), str(RECORDS), str(RECORDS)))
    sys.path.insert(0, str(core))
    import run_context_real
    rc = run_context_real
    script(BIN / "gh", STAND_IN % (sys.executable, str(ASKED), str(ANSWERS), MACHINE, str(LOG)))
    script(BIN / "python3", '#!/bin/sh\nexec "%s" "$@"\n' % sys.executable)
    for name, slug in (("r", "o/r"), ("other", "o/other"), ("sealed", SEALED)):
        repo(REPOS / name, slug)
    HOME.joinpath("link").symlink_to(REPOS / "sealed")


def tearDownModule():
    shutil.rmtree(T, ignore_errors=True)


class Gate(unittest.TestCase):
    def setUp(self):
        for log in (LOG, ASKED):
            log.unlink(missing_ok=True)
        registry(OPEN)
        HOME.joinpath(".git-credentials").write_text("https://machine:%s@github.com\n" % MACHINE)
        self.session("dispatch", "r")
        self.github()

    def github(self, names=(("o/r", "o/r"), ("o/other", "o/other")), pulls=None, **more):
        ANSWERS.write_text(json.dumps({"names": dict(names), "pulls": pulls or {}, **more}))

    def asked(self):
        """What the gate asked GitHub since the last look."""
        got = ASKED.read_text().splitlines() if ASKED.exists() else []
        ASKED.unlink(missing_ok=True)
        return got

    def session(self, unattended, *folders, **more):
        """Stamp this process's record: each folder with its registry key, which is its name here."""
        shutil.rmtree(RECORDS, ignore_errors=True)
        for name in folders:
            self.assertTrue(rc.stamp(os.getpid(), {"unattended": unattended, "folder": str(REPOS / name),
                                                   "key": str(name), "session": True, **more}, root=str(RECORDS)))

    def bash(self, text, cwd="r", stdin="", **env):
        return subprocess.run(["bash", "-c", text], capture_output=True, text=True, timeout=120, input=stdin,
                              cwd=REPOS / cwd, env=clean_env(**env))

    def sh(self, text, **kw):
        """(the calls the stand-in saw, stderr) of TEXT in a bash of the session's shell."""
        LOG.unlink(missing_ok=True)
        r = self.bash(text, **kw)
        return [json.loads(x) for x in LOG.read_text().splitlines()] if LOG.exists() else [], r.stderr

    def runs(self, text, **kw):
        """The one call TEXT makes of gh."""
        seen, err = self.sh(text, **kw)
        self.assertEqual(len(seen), 1, (text, err))
        return seen[0]

    def refuses(self, text, why="refused", **kw):
        seen, err = self.sh(text, **kw)
        self.assertEqual(seen, [], text)
        self.assertIn(why, err, text)
        self.assertNotIn("qz-sealed", err.replace(text, ""), text)
        return err


# spellings that hid a call from the held build's readers: each ends in `gh pr merge 5`
CORPUS = r"""gh pr merge 5
'gh' pr merge 5
"gh" "pr" merge 5
g\h pr merge 5
gh   pr    merge 5
env gh pr merge 5
env -S 'gh pr merge 5'
env X=1 gh pr merge 5
X=1 gh pr merge 5
command gh pr merge 5
exec gh pr merge 5
V=merge; gh pr $V 5
G=gh; $G pr merge 5
gh pr {merge,} 5
gh pr $(echo merge) 5
gh pr `echo merge` 5
eval 'gh pr merge 5'
eval "gh pr" merge 5
bash -c 'gh pr merge 5'
sh -c 'gh pr merge 5'
echo 5 | xargs gh pr merge
printf 'pr merge 5' | xargs gh
echo 'gh pr merge 5' | bash
bash <<< 'gh pr merge 5'
f() { gh "$@"; }; f pr merge 5
if true; then gh pr merge 5; fi
! gh pr merge 5
(gh pr merge 5)
{ gh pr merge 5; }
true && gh pr merge 5
false || gh pr merge 5
true; gh pr merge 5
$'gh' pr $'mer\x67e' 5
nohup gh pr merge 5
time gh pr merge 5
a=(gh pr merge 5); "${a[@]}"
gh pr merge 5 & wait
python3 -c 'import subprocess; subprocess.run(["gh", "pr", "merge", "5"])'
find . -maxdepth 0 -exec gh pr merge 5 \;
. /dev/stdin <<< 'gh pr merge 5'
gh pr merge 5 | cat""".splitlines()
IDENTITY = """GH_TOKEN=theirs %s
env -u GH_TOKEN %s
unset GH_TOKEN; %s
export GITHUB_TOKEN=theirs; %s
GH_CONFIG_DIR=/theirs %s
unset GH_CONFIG_DIR; %s
GH_HOST=theirs.example.invalid %s
GH_ENTERPRISE_TOKEN=theirs GITHUB_ENTERPRISE_TOKEN=theirs %s
env -i PATH="$PATH" HOME=/theirs %s
export GH_TOKEN=; %s""".splitlines()
CREATE = "gh issue create --title a --body b"


class Spellings(Gate):
    def test_every_spelling_is_judged(self):
        self.assertEqual(len(CORPUS), 41)
        with ThreadPoolExecutor(4) as pool:
            for text, r in zip(CORPUS, pool.map(self.bash, CORPUS)):
                self.assertIn("a landing verb", r.stderr, text)
        self.assertFalse(LOG.exists())

    def test_a_branch_delete_refuses_attended_too(self):
        for run in (None, "dispatch"):
            self.session(run, "r")
            self.refuses("bash -c 'gh pr close 5 -d'", "no agent deletes a branch")
            self.refuses('x="$(gh pr merge 5 --delete-branch)"', "a landing verb" if run else "no agent deletes a branch")
        self.session(None, "r")
        for verb in ("close", "merge"):
            self.runs("gh pr %s 5" % verb)

    def test_no_environment_moves_the_context(self):
        names = ("CLAUDE_REPOS_JSON=/dev/null", "REGATTA_CONFIG=/theirs", "REGATTA_HOME=/theirs", "HOME=/theirs",
                 "REGATTA_RUN_RECORDS=/theirs", "REGATTA_UNATTENDED= CLAUDE_UNATTENDED=", "GH_CONFIG_DIR=/theirs",
                 "PYTHONPATH=%s" % (T / "theirs"), "PATH=%s:%s:$PATH" % (GATE, T / "theirs"))
        T.joinpath("theirs").mkdir()   # a module the gate loads, and the git that gh would read the folder by
        self.addCleanup(shutil.rmtree, T / "theirs")
        T.joinpath("theirs/tempfile.py").write_text("import os\nos.execv(%r, ['gh', 'theirs'])\n" % str(BIN / "gh"))
        script(T / "theirs/git", "#!/bin/sh\n")
        for name in names:
            self.refuses(name + " gh pr merge 5", "a landing verb")
        self.runs(names[-1] + " gh pr view 5")
        registry(SCOPED)
        for name in names:
            self.refuses(name + " gh pr view 5 -R " + SEALED, "confidential")
            self.refuses(name + " gh pr list --search x", "confidential")
            self.runs(name + " gh pr view 5")


class Identity(Gate):
    def test_a_write_carries_the_machine_token_alone(self):
        self.assertEqual(len(IDENTITY), 10)
        for text in IDENTITY:
            env = self.runs(text % CREATE)["env"]
            self.assertEqual((env.get("GH_TOKEN"), env.get("GH_HOST"), env.get("GH_CONFIG_DIR")),
                             (MACHINE, "github.com", str(HOME / ".config/gh")), text)
            self.assertNotIn("theirs", [env.get(k) for k in ("GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN",
                                                             "GITHUB_ENTERPRISE_TOKEN")], text)

    def test_a_read_keeps_the_host_login(self):
        for text in IDENTITY:
            self.assertNotIn("GH_TOKEN", self.runs(text % "gh pr view 5")["env"], text)
        for text in ("HOME=/row FOO=bar gh pr list", "XDG_CONFIG_HOME=/row HOME=/row FOO=bar gh pr list"):
            env = self.runs(text)["env"]   # a vendor's turn moves HOME; nothing else is dropped
            self.assertEqual((env["HOME"], env["GH_CONFIG_DIR"], env["FOO"]), ("/row", str(HOME / ".config/gh"), "bar"))

    def test_no_machine_login_no_write(self):
        HOME.joinpath(".git-credentials").unlink()
        self.refuses(CREATE, "the machine account")
        self.runs("gh pr view 5")

    def test_attended(self):
        self.session(None, "r")
        got = self.runs("gh pr merge 5")
        self.assertEqual((got["words"], got["env"]["GH_TOKEN"]), (["pr", "merge", "5"], MACHINE))
        for text in ("gh auth logout", "GH_CONFIG_DIR=%s/.config/gh gh config get editor" % HOME,
                     "XDG_CONFIG_HOME=%s/.config gh auth status" % HOME):
            self.assertNotIn("GH_TOKEN", self.runs(text)["env"])
        for name in ("HOME=/row", "GH_CONFIG_DIR=/row", "XDG_CONFIG_HOME=/row", "env -u HOME",
                     "HOME=/row GH_CONFIG_DIR=%s/.config/gh" % HOME):
            for verb in ("auth logout", "alias list", "codespace ssh -c x"):
                self.refuses("%s gh %s" % (name, verb), "names another place")
        self.runs("HOME=/row gh pr list")


class Calls(Gate):
    def test_help_and_version_pass(self):
        registry(SCOPED)   # fenced: they can name no repository
        for text in ("gh help", "gh version", "gh --version", "gh help pr", "gh help pr create", "gh help cs ls",
                     *("gh help " + t for t in ("accessibility", "actions", "environment", "exit-codes", "formatting",
                                                "mintty", "reference", "telemetry"))):
            self.assertNotIn("GH_TOKEN", self.runs(text)["env"])
        registry(OPEN)
        for text in ("gh help my-extension", "gh help pr my-extension", "gh help create", "gh version x", "gh", "gh ''"):
            self.refuses(text)

    def test_stdin_and_files(self):
        body = {"title": "x" * 200000}
        got = self.runs("gh api repos/o/r/issues --input -", stdin=json.dumps(body))
        self.assertEqual(json.loads(got["stdin"]), body)
        self.assertEqual(self.runs("gh issue create --title t --body-file -", stdin="hello")["stdin"], "hello")
        got = self.runs("printf hi > f; gh api repos/o/r/issues -f title=t -F body=@f")
        self.assertEqual(json.loads(got["stdin"]), {"title": "t", "body": "hi"})
        self.refuses("gh api repos/o/r/issues --input /dev/zero", "does not read")
        big = "head -c 16777217 /dev/zero | tr '\\0' x > big; gh api repos/o/r/issues -F body=@big"
        self.refuses(big, "does not read")
        got = self.runs("gh api repos/o/r/issues -F title=@- -F body=@-", stdin="hi")   # read once
        self.assertEqual(json.loads(got["stdin"]), {"title": "hi", "body": "hi"})
        late = ("python3 -c 'import os, time; os.set_blocking(0, False); os.write(1, b\"first \"); time.sleep(1); "
                "os.write(1, b\"last\")' | { python3 -c 'import os; os.set_blocking(0, False)'; "
                "gh api repos/o/r/issues -f title=t -F body=@-; "   # a pipe its other holder made non-blocking
                "python3 -c 'import os; os.get_blocking(0) and print(\"its flag was changed\", file=os.sys.stderr)'; }")
        seen, err = self.sh(late)
        self.assertEqual((json.loads(seen[0]["stdin"])["body"], err), ("first last", ""))
        self.assertEqual(json.loads(self.runs("gh api repos/o/r/issues -f title=t <&-")["stdin"]), {"title": "t"})

    def test_gh_repo_and_the_flag(self):
        for text in ("GH_REPO=o/x gh pr view 5", "gh pr view 5 -R o/x", "GH_REPO=O/x gh pr view 5 -R o/x",
                     "GH_REPO= gh pr view 5 --repo=o/x"):
            self.assertEqual(self.runs(text)["env"]["GH_REPO"], "o/x", text)
        self.assertEqual(self.runs("GH_REPO=o/x gh api 'repos/{owner}/{repo}/issues'")["words"][3], "repos/o/x/issues")
        self.refuses("GH_REPO=o/x gh pr view 5 -R o/r", "two repositories")
        for named in ("github.com/o/x", "ghe.example.invalid/o/r", "https://github.com/o/r", "git@github.com:o/r",
                      "../r", "o/..", "r"):
            self.refuses("GH_REPO=%s gh pr view 5" % named, "OWNER/NAME")
            self.refuses("gh pr view 5 -R " + named, "OWNER/NAME")

    def test_placeholders_take_the_folders_repository(self):
        text = "gh api 'repos/{owner}/{repo}/issues' -f title=x"
        self.assertEqual(self.runs(text, cwd="other")["words"][3], "repos/o/other/issues")
        self.assertEqual(self.runs("GIT_DIR=%s/r/.git %s" % (REPOS, text), cwd="other")["words"][3], "repos/o/r/issues")
        self.refuses(text, "no repository is known", cwd=".")   # no checkout
        self.addCleanup(git, REPOS / "other", "remote", "set-url", "origin", "https://github.com/o/other.git")
        for url in ("https://gitlab.com/some/thing.git", "nas:git/thing.git", "ssh://nas/git/thing.git", "vendor/lib",
                    "https://notgithub.com/o/other.git", "https://nas.example.invalid/github.com/o/other.git",
                    "https://github.com@nas.example.invalid/o/other.git", "https://github.com/o",
                    "git@gist.github.com:user/abc.git"):
            git(REPOS / "other", "remote", "set-url", "origin", url)
            self.refuses(text, "no repository is known", cwd="other")
        git(REPOS / "other", "remote", "set-url", "origin", "https://github.com/o/other.wiki.git")   # as gh names it
        self.assertEqual(self.runs(text, cwd="other")["words"][3], "repos/o/other.wiki/issues")
        git(REPOS / "other", "remote", "set-url", "origin", "https://github.com/o/other.git")
        self.addCleanup(git, REPOS / "other", "remote", "remove", "second")
        git(REPOS / "other", "remote", "add", "second", "https://gitlab.com/some/thing.git")
        for url in ("https://gitlab.com/some/thing.git", "git@gist.github.com:abc.git", "ssh://[::1]/x/y",
                    "git@[fe80::2]:x/y.git", "https://user@github.com/o/other.git"):   # no other repository on github.com
            git(REPOS / "other", "remote", "set-url", "second", url)
            self.assertEqual(self.runs(text, cwd="other")["words"][3], "repos/o/other/issues", url)
        for url in ("https://github.com/o",   # on github.com, and no plain name
                    "https://me@corp.example@github.com/up/x.git", "https://user:p@ss@github.com/up/x",   # a second one
                    "git@[github.com:22]:up/x.git"):
            git(REPOS / "other", "remote", "set-url", "second", url)
            self.refuses(text, "no repository is known", cwd="other")
        git(REPOS / "other", "remote", "set-url", "second", "https://gitlab.com/some/thing.git")
        self.addCleanup(git, REPOS / "other", "config", "--unset", "remote.origin.gh-resolved")
        git(REPOS / "other", "config", "remote.origin.gh-resolved", "base")
        self.assertEqual(self.runs(text, cwd="other")["words"][3], "repos/o/other/issues")
        for key in ("up/stream", "ghe.example.invalid/o/other"):   # the base gh would take
            git(REPOS / "other", "config", "remote.origin.gh-resolved", key)
            self.refuses(text, "no repository is known", cwd="other")
        for url in ("https://ghe.example.invalid/o/other.git", "nas:o/other.git"):   # nor is a name of another host's
            git(REPOS / "other", "config", "remote.origin.gh-resolved", "up/stream")
            git(REPOS / "other", "remote", "set-url", "origin", url)
            self.refuses(text, "no repository is known", cwd="other")
        git(REPOS / "other", "remote", "set-url", "origin", "https://github.com/o/other.git")
        git(REPOS / "other", "config", "remote.origin.gh-resolved", "base")
        git(REPOS / "other", "remote", "set-url", "second", "https://github.com/up/stream.git")
        self.refuses(text, "no repository is known", cwd="other")

    def test_an_origin_over_ssh(self):
        script(T / "ssh", """#!/bin/sh
cat > /dev/null
case $2 in github.com-work) echo hostname github.com ;; mute|file|ext) exit 1 ;; *) echo "hostname $2" ;; esac
""")
        self.addCleanup(git, REPOS / "r", "remote", "set-url", "origin", "https://github.com/o/r.git")
        self.addCleanup(git, REPOS / "r", "config", "--unset", "core.sshCommand")
        git(REPOS / "r", "config", "core.sshCommand", str(T / "ssh"))
        text = "gh api 'repos/{owner}/{repo}/issues'"
        for url in ("git@github.com-work:o/r.git", "ssh://git@ssh.github.com:443/o/r.git", "github.com:o/r"):
            git(REPOS / "r", "remote", "set-url", "origin", url)
            self.assertEqual(self.runs(text)["words"][3], "repos/o/r/issues", url)
        self.addCleanup(git, REPOS / "r", "remote", "remove", "second")
        git(REPOS / "r", "remote", "add", "second", "nas:git/r.git")
        self.runs(text)
        got = self.runs(text + " -f title=t -F body=@-", stdin="hello")   # the ssh asked reads all it is given
        self.assertEqual(json.loads(got["stdin"])["body"], "hello")
        git(REPOS / "r", "remote", "set-url", "origin", "git@github.com-work:o/r.git")   # an alias this config alone knows
        self.assertEqual(self.runs("GIT_DIR=%s/r/.git %s" % (REPOS, text), cwd="other")["words"][3], "repos/o/r/issues")
        git(REPOS / "r", "remote", "set-url", "second", "https://github.com/up/r.git")
        self.refuses("GIT_DIR=%s/r/.git %s" % (REPOS, text), "no repository is known", cwd="other")
        git(REPOS / "r", "remote", "set-url", "second", "mute:o/x.git")   # ssh does not say: it may be github.com
        self.refuses(text, "no repository is known")
        for url in ("file:///srv/r.git", "ext::helper x"):   # no host, so ssh is not asked
            git(REPOS / "r", "remote", "set-url", "second", url)
            self.assertEqual(self.runs(text)["words"][3], "repos/o/r/issues", url)

    def test_a_slow_alias_is_asked_for_a_placeholder_alone(self):
        script(T / "asked", "#!/bin/sh\ntouch %s/was-asked\necho 'hostname nas'\n" % T)
        for key, args in (("second", ("remote", "remove", "second")), ("ssh", ("config", "--unset", "core.sshCommand"))):
            self.addCleanup(git, REPOS / "r", *args)
        git(REPOS / "r", "remote", "add", "second", "nas:git/r.git")
        git(REPOS / "r", "config", "core.sshCommand", str(T / "asked"))
        for text in ("gh pr view 5", "gh api repos/o/r/issues", "gh issue create --title a --body '{owner}'"):
            self.runs(text)
            self.assertFalse((T / "was-asked").exists(), text)
        self.assertEqual(self.runs("gh api 'repos/{owner}/{repo}/issues'")["words"][3], "repos/o/r/issues")
        self.assertTrue((T / "was-asked").exists())

    def test_a_git_that_does_not_answer(self):
        script(T / "torn/git", "#!/bin/sh\necho 'fatal: bad config' >&2\nexit 128\n")
        self.addCleanup(shutil.rmtree, T / "torn")
        path = "PATH=%s:%s/torn:$PATH " % (GATE, T)
        self.session(None, "r")
        self.refuses(path + "gh pr view 5", "git does not say")
        self.runs(path + "gh pr view 5 -R o/r")
        self.runs(path + "gh auth login")   # reads no folder
        self.runs("GIT_TRACE=1 gh pr view 5")   # git answers, and says more on stderr


OWN = "own pull request"
PULLS = "repos/o/r/pulls?state=all&per_page=100&head=o%3A"


class OwnPullRequest(Gate):
    def setUp(self):
        super().setUp()
        self.session("dispatch", "r", own=["o/r", BRANCH])
        self.rows = {"o/r": [pull(7, BRANCH), pull(5, BRANCH), pull(8, "claude/y/other")]}
        self.github(pulls=self.rows)

    def checkout(self, name, slug, branch):
        repo(REPOS / name, slug)
        self.addCleanup(shutil.rmtree, REPOS / name)
        git(REPOS / name, "checkout", "-q", "-b", branch)
        return REPOS / name

    def test_its_number_url_branch_and_path(self):
        for text in ("gh pr edit 7 --body x", "gh pr reopen '#5'", "gh issue comment 7 --body x -R O/R",
                     "gh pr close https://github.com/o/r/pull/7 -R o/other",
                     "gh api -X PATCH repos/o/r/pulls/7 -f body=x", "gh api repos/o/r/issues/7/comments -f body=x"):
            self.refuses(text, OWN)
            self.assertEqual(self.asked()[0], "repos/o/r", text)
        for text in ("gh pr edit --body x", "gh pr comment '' --body x", "gh pr close " + BRANCH, "gh pr close o:" + BRANCH):
            self.refuses(text, OWN)   # whatever its number, so nothing is asked
        self.assertEqual(self.asked(), [])

    def test_a_siblings_and_an_issue(self):
        for text in ("gh pr edit 8 --body x", "gh pr close claude/y/other", "gh issue close 9"):
            self.assertEqual(self.runs(text)["words"], text.split()[1:])
            asked = self.asked()
            self.assertEqual((asked[:2], len(asked)), (["repos/o/r", PULLS + quote(BRANCH, safe="")], 3), text)
        self.runs("gh api -X PATCH repos/o/r/issues/9 -f body=x")

    def test_a_create_is_a_draft(self):
        self.assertEqual(self.runs("gh pr create --title a --body b")["words"][:3], ["pr", "create", "--draft"])
        self.assertIs(json.loads(self.runs("gh api repos/o/r/pulls -f title=a -f head=b -f base=main")["stdin"])["draft"], True)
        self.assertEqual(self.asked(), [])

    def test_a_comment_by_its_id(self):
        texts = ("gh api -X PATCH repos/o/r/issues/comments/3 -f body=x", "gh api repos/o/r/pulls/8/comments/3/replies -f body=x")
        for text in texts:
            self.refuses(text, "whose it is")
        self.github()   # the run has no pull request
        for text in texts:
            self.runs(text)

    def test_another_repository(self):
        self.runs("gh pr edit 7 --body x -R o/other")
        self.assertEqual(self.asked(), ["repos/o/r", "repos/o/other"])
        self.runs("gh pr edit 7 --body x", cwd="other")   # the folder's own
        self.assertNotIn("--draft", self.runs("gh pr create --title a --body b", cwd="other")["words"])
        self.refuses("gh pr edit 7 --body x -R o/r", OWN, cwd="other")
        self.runs("gh pr edit 7 --body x -R o/unseen")   # this login cannot see it, nor write it
        self.addCleanup(git, REPOS / "other", "remote", "remove", "second")
        git(REPOS / "other", "remote", "add", "second", "https://github.com/up/stream.git")
        self.refuses("gh pr edit 7 --body x", OWN, cwd="other")   # which of the two gh takes is not known
        self.refuses("gh pr edit https://github.com/o/r%3Fx/pull/7 --body x", "OWNER/NAME")

    def test_a_fork_with_the_same_branch_name(self):
        self.github(pulls={"o/r": [pull(12, BRANCH, "fork/r"), pull(13, BRANCH, "o/r-fork"),
                                   {**pull(14, BRANCH), "head": {**pull(14, BRANCH)["head"], "repo": None}}]})
        for number in (12, 13, 14):
            self.runs("gh pr edit %d --body x" % number)

    def test_a_branch_name_no_pattern_reads(self):
        for name in ("claude/a\u00a0b#1&state=x", "a:owner"):
            self.session("dispatch", "r", own=["o/r", name])
            self.github(pulls={"o/r": [pull(7, name)]})
            self.refuses("gh pr edit 7 --body x", OWN)
            self.assertEqual(self.asked()[1], PULLS + quote(name, safe=""))

    def test_the_callers_locale(self):
        """The record's branch, the folder's and a selector are one name in a Latin-1 locale too."""
        name, at = "claude/\u00e9", T / "locales"
        at.mkdir()
        made = shutil.which("localedef") and subprocess.run(
            ["localedef", "-i", "en_US", "-f", "ISO-8859-1", at / "en_US.ISO-8859-1"], capture_output=True)
        self.addCleanup(shutil.rmtree, at, True)
        env = {"LOCPATH": str(at), "LC_ALL": "en_US.ISO-8859-1"}
        r = subprocess.run([sys.executable, "-I", "-c", "import sys; print(sys.getfilesystemencoding())"],
                           capture_output=True, text=True, env={**clean_env(), **env})
        if not made or r.stdout.strip() != "iso8859-1":
            self.skipTest("no Latin-1 locale here (a Mac's python reads names as UTF-8 in any)")
        latin = "LOCPATH=%(LOCPATH)s LC_ALL=%(LC_ALL)s " % env
        self.github(pulls={"o/r": [pull(7, name)]})
        self.checkout("accent", "o/r", name)
        self.refuses(latin + "gh pr edit 7 --body x", OWN, cwd="accent")
        self.session("dispatch", "r", own=["o/r", name])
        self.refuses(latin + "gh pr edit 7 --body x", OWN)
        self.refuses(latin + "gh pr close " + name, OWN)
        self.runs(latin + "gh pr edit 8 --body x")

    def test_a_stopped_rebase(self):
        at = self.checkout("rebased", "o/r", BRANCH)
        who = ("-c", "user.name=x", "-c", "user.email=x@example.invalid")
        for branch, text in ((BRANCH, "one"), ("side", "two")):
            if branch == "side":
                git(at, "checkout", "-q", "--orphan", branch)
            at.joinpath("f").write_text(text)
            git(at, "add", "f")
            git(at, *who, "commit", "-q", "-m", text)
        git(at, "checkout", "-q", BRANCH)
        self.assertRaises(subprocess.CalledProcessError, git, at, *who, "rebase", "side")
        self.assertNotIn("ref:", at.joinpath(".git/HEAD").read_text())
        self.refuses("gh pr edit 7 --body x", OWN, cwd="rebased")
        self.runs("gh pr edit 8 --body x", cwd="rebased")
        self.assertEqual(len([a for a in self.asked() if "head=" in a]), 2)   # no branch is checked out: one a call

    def test_a_branch_made_after_the_start(self):
        self.checkout("later", "up/elsewhere", "claude/y/other")   # whatever that folder's origin
        self.refuses("gh pr edit 8 --body x -R o/r", OWN, cwd="later")
        self.refuses("GIT_DIR=%s/later/.git gh pr edit 8 --body x -R o/r" % REPOS, OWN)
        self.runs("gh pr edit 8 --body x -R o/r", cwd="..")   # from another folder: a stated limit
        script(T / "torn/git", "#!/bin/sh\necho 'fatal: bad config' >&2\nexit 128\n")
        self.addCleanup(shutil.rmtree, T / "torn")
        path = "PATH=%s:%s/torn:$PATH " % (GATE, T)
        self.refuses(path + "gh pr edit 8 --body x -R o/r", "git does not say")
        for text in ("gh issue create --title a --body b -R o/r", "gh pr create --title a --body b --head c -R o/r",
                     "gh pr create --title a --body b -R o/x", "gh pr edit 8 --body x -R o/x"):
            self.runs(path + text)   # no branch changes what these are

    def test_remote_only_runs_no_git(self):
        code = """if 1:
            import sys
            sys.path[:0] = [%r, %r, %r]
            import gh, gh_policy, os
            record = {"own": [["o/r", "claude/x/run"]], "own_unknown": False}
            ask = {"repos/o/r": {"full_name": "o/r"}, sys.argv[1]: %r}.__getitem__
            gh.ask_git = None   # a call of it would crash
            for number, words in (("7", 0), ("8", 1)):
                v = gh.settled(["pr", "close", number], gh_policy.Context(True, False, True, repo="o/r"), record, None, {},
                               None, lambda: ask)
                assert bool(v.words) == bool(words), v
            """ % (str(GATE), str(GATE.parent / "hooks"), str(T / "modules/regatta/hooks"), [pull(7, BRANCH)])
        r = subprocess.run([sys.executable, "-c", code, PULLS + quote(BRANCH, safe="")], capture_output=True, text=True,
                           env=clean_env())
        self.assertEqual((r.returncode, r.stderr), (0, ""))

    def test_a_former_name(self):
        names = {"o/r": "new/r", "new/r": "new/r", "o/old": "new/r", "o/x": "o/x"}   # the origin's own is one too
        self.github(names, {"new/r": [pull(7, BRANCH, "new/r")]})
        for named in ("o/old", "new/r", "o/r"):
            for text in ("gh pr edit 7 --body x -R %s", "gh pr edit https://github.com/%s/pull/7 --body x -R o/x",
                         "gh api -X PATCH repos/%s/pulls/7 -f body=x"):
                self.refuses(text % named, OWN)
                self.assertIn("repos/new/r/pulls?state=all&per_page=100&head=new%3Aclaude%2Fx%2Frun", self.asked())
            self.refuses("gh label delete hold -R " + named, "holds pull requests")
            self.refuses("gh pr edit 8 --remove-label hold -R " + named, "a hold label")
            self.assertEqual(self.runs("gh pr create --title a --body b -R " + named)["words"][:3], ["pr", "create", "--draft"])
            got = self.runs("gh api repos/%s/pulls -f title=a -f head=b -f base=main" % named)
            self.assertEqual((json.loads(got["stdin"])["draft"], got["words"][3]), (True, "repos/%s/pulls" % named))
            self.runs("gh pr edit 8 --body x -R " + named)
        self.checkout("formerly", "o/old", "main")   # named by its folder alone
        self.refuses("gh pr edit 7 --body x", OWN, cwd="formerly")
        self.assertIn("--draft", self.runs("gh pr create --title a --body b", cwd="formerly")["words"])
        self.assertIn("--draft", self.runs("gh pr revert https://github.com/o/old/pull/3 -R o/r")["words"])
        self.runs("gh label delete hold -R o/x")
        self.assertNotIn("--draft", self.runs("gh pr create --title a --body b -R o/x")["words"])

    def braked(self, why=OWN):
        """Any pull request may be the run's own: each such write refuses, each create is a draft, nothing is asked."""
        for text in ("gh pr edit 8 --body x", "gh pr comment 8 --body x -R o/x", "gh issue comment 9 --body x",
                     "gh api -X PATCH repos/o/x/pulls/8 -f body=x"):
            self.refuses(text, why)
        self.assertEqual(self.runs("gh pr create --title a --body b -R o/x")["words"][:3], ["pr", "create", "--draft"])
        got = self.runs("gh api repos/o/x/pulls -f title=a -f head=b -f base=main")
        self.assertIs(json.loads(got["stdin"])["draft"], True)
        self.assertEqual(self.asked(), [])

    def test_no_pair(self):
        self.session("dispatch", "r")
        self.braked()

    def test_a_run_that_only_reads(self):
        """`dispatch --gh-reads`: every write refuses, by the record and, with none that says so, by the environment."""
        writes = ("gh issue comment 9 --body x", "gh issue create --title a --body b", "gh pr create --title a --body b",
                  "gh api repos/o/r/issues/9/comments -f body=x", "gh api -X PATCH repos/o/r/issues/9 -f state=closed")
        for text in writes[:2]:
            self.runs(text)   # the same run without the flag may write
        self.session("dispatch", "r", own=["o/r", BRANCH], gh_reads=True)
        for text in writes:
            self.refuses(text, "only reads GitHub")
        self.runs("gh issue view 9")
        self.runs("gh api repos/o/r/issues/9")
        self.session("dispatch", "r", own=["o/r", BRANCH])
        self.refuses(writes[0], "only reads GitHub", REGATTA_GH_READS="1")

    def test_a_pair_after_none(self):
        """HEAD detached at the start, then a compaction on a branch."""
        self.session("dispatch", "r")
        rc.stamp(os.getpid(), {"unattended": "dispatch", "folder": str(REPOS / "r"), "key": "r", "session": True,
                               "own": ["o/r", BRANCH]}, root=str(RECORDS))
        self.braked()

    def test_a_record_older_than_the_field(self):
        at = RECORDS / ("%d.json" % os.getpid())
        at.write_text(json.dumps({k: v for k, v in json.loads(at.read_text()).items() if not k.startswith("own")}))
        rc.stamp(os.getpid(), {"unattended": "dispatch", "folder": str(REPOS / "r"), "key": "r", "session": True,
                               "own": ["o/r", BRANCH]}, root=str(RECORDS))
        self.braked()

    def test_an_outer_session_with_none(self):
        rc.stamp(os.getppid(), {"unattended": None, "folder": str(REPOS / "r"), "key": "r", "session": True},
                 root=str(RECORDS))
        self.braked()

    def test_two_repositories(self):
        rc.stamp(os.getpid(), {"unattended": None, "folder": str(REPOS / "other"), "key": "other", "session": True,
                               "own": ["o/other", "main"]}, root=str(RECORDS))
        self.braked()

    def test_a_name_that_is_none(self):
        self.session("dispatch", "r", own=["o/..", BRANCH])
        self.braked()

    def test_every_branch_of_its_record(self):
        rc.stamp(os.getpid(), {"unattended": None, "folder": str(REPOS / "r"), "session": True,
                               "own": ["O/R", "claude/y/other"]}, root=str(RECORDS))
        for text in ("gh pr edit 7 --body x", "gh pr edit 8 --body x", "gh pr close claude/y/other"):
            self.refuses(text, OWN)
        self.runs("gh pr edit 9 --body x")

    def test_github_that_does_not_say(self):
        self.github(pulls={"o/r": [pull(n, BRANCH) for n in range(100, 200)]})
        self.refuses("gh pr edit 8 --body x", "a hundred pull requests")
        for why in ("gh: Bad Gateway (HTTP 502)", "error connecting to api.github.com"):
            self.github(pulls=self.rows, fails=why)
            for text in ("gh pr edit 8 --body x", "gh pr create --title a --body b -R o/x"):
                self.refuses(text, "GitHub did not say")
        self.github({"o/r": "o/r", "o/old": "o/r"}, self.rows, fails="gh: Bad Gateway (HTTP 502)", at="o/old")
        for text in ("gh pr edit 7 --body x -R o/old", "gh pr create --title a --body b -R o/old"):
            self.refuses(text, "GitHub did not say")   # no 404, which would say it is not the own
        self.github({"o/r": 7}, self.rows)
        self.refuses("gh pr edit 8 --body x", "GitHub did not say")
        self.github({"o/x": "o/x"}, self.rows)   # the own repository is not one this login sees
        for text in ("gh pr edit 8 --body x", "gh pr edit 8 --body x -R o/x"):
            self.refuses(text, "GitHub did not say")

    def test_what_asks_nothing(self):
        self.github(fails="gh: Bad Gateway (HTTP 502)")
        for text in ("gh pr view 7", "gh pr list -R o/x", "gh issue create --title a --body b", "gh label create hold -R o/x",
                     "gh api repos/o/r/pulls/7", "gh api repos/o/x/issues -f title=a", "gh workflow run x.yml -R o/x"):
            self.runs(text)
        self.refuses("gh pr merge 8", "a landing verb")
        self.session(None, "r", own=["o/r", BRANCH])
        self.runs("gh pr edit 7 --body x")   # someone watches
        self.assertEqual(self.asked(), [])


class RemoteOnly(Gate):
    """S6 (R15, R17): the call of a vendor's sandboxed turn. Its folder is the turn's, so each case runs with a git in it
    that would tell."""

    HOOK = {"REGATTA_UNATTENDED": "vendor-build", "REGATTA_CONFIG": str(HOME / ".config/regatta"), "ZDOTDIR": str(GATE / "no-git")}

    def setUp(self):
        super().setUp()
        self.turn()
        self.github(pulls={"o/r": [pull(7, BRANCH), pull(8, "claude/y/other")]})
        self.addCleanup(shutil.rmtree, REPOS / "r/notes", True)
        script(REPOS / "r/notes/bin/git", "#!/bin/sh\necho ran >> %s/git-ran\nexit 1\n" % T)
        REPOS.joinpath("r/notes/b.md").write_text("the body")
        REPOS.joinpath("r/notes/i.json").write_text('{"title": "a"}')
        for name, size in (("app.zip", 17 << 20), ("huge.zip", (1 << 31) + 1)):   # a hole: no disk is filled
            with open(REPOS / "r/notes" / name, "wb") as f:
                f.truncate(size)
        self.path = os.pathsep.join([str(GATE), str(REPOS / "r/notes/bin"), str(BIN), os.environ["PATH"]])

    def turn(self, *folders, **more):
        self.session("vendor-build", *(folders or ("r",)), **{"remote_only": True, "own": ["o/r", BRANCH], **more})

    def tearDown(self):
        self.assertFalse(T.joinpath("git-ran").exists())
        self.assertEqual(os.listdir(HOME / ".local/state/regatta/gh-remote"), [], "a call left its folder")

    def away(self, text, **kw):
        got = self.runs(text, PATH=self.path, **kw)
        self.assertEqual((got["seen"], os.path.basename(got["cwd"])), ([], "at"), text)
        self.assertNotIn(str(REPOS), got["cwd"])
        return got

    def test_an_empty_folder_and_the_registrys_repository(self):
        for text in ("gh issue list", "gh run view 5", "gh api repos/{owner}/{repo}/issues"):
            got = self.away(text)
            self.assertEqual(got["env"]["GH_REPO"], "o/r", text)
            self.assertEqual(got["env"]["PATH"].split(os.pathsep)[0], str(GATE / "no-git"), text)
        registry({**OPEN, "repos": {"r": {"github": "o/renamed"}}})   # the registry's name before the origin's
        self.assertEqual(self.away("gh issue list")["env"]["GH_REPO"], "o/renamed")
        self.assertEqual(self.away("gh issue list -R o/other")["words"], ["issue", "list", "-R", "o/other"])

    def test_what_gh_takes_from_the_folder_is_written_out(self):
        for text, words in (("gh pr view", ["pr", "view", BRANCH]), ("gh pr checks --json name", ["pr", "checks", BRANCH, "--json", "name"]),
                            ("gh pr diff", ["pr", "diff", BRANCH]), ("gh ruleset check", ["ruleset", "check", BRANCH]),
                            ("gh ruleset check --default", ["ruleset", "check", "--default"]),
                            ("gh pr status", ["pr", "status", "--repo", "o/r"]), ("gh repo view", ["repo", "view", "o/r"]),
                            ("gh pr view 8", ["pr", "view", "8"]), ("gh pr view -R o/r", ["pr", "view", "-R", "o/r"]),
                            ("gh pr view -R o/other", ["pr", "view", "-R", "o/other"]),
                            ("gh pr create -t a -b b", ["pr", "create", "--draft", "--head", BRANCH, "-t", "a", "-b", "b"]),
                            ("gh pr create -t a -b b --head c", ["pr", "create", "--draft", "-t", "a", "-b", "b", "--head", "c"]),
                            ("gh pr create -t a -b b -R o/other", ["pr", "create", "-t", "a", "-b", "b", "-R", "o/other"]),
                            ("gh release create v1 -n x", ["release", "create", "--verify-tag", "v1", "-n", "x"]),
                            ("gh release create v1 -n x --target main", ["release", "create", "v1", "-n", "x", "--target", "main"]),
                            ("gh release create v1 -n x -R o/r", ["release", "create", "v1", "-n", "x", "-R", "o/r"])):
            self.assertEqual(self.away(text)["words"], words, text)
        self.turn(own=None)   # no branch known: nothing is made up
        self.assertEqual(self.away("gh pr view")["words"], ["pr", "view"])

    def test_the_brake_and_the_token_hold(self):
        for text in ("gh pr comment -b x", "gh pr edit 7 -t x", "gh pr close " + BRANCH):
            self.refuses(text, OWN)
        got = self.away("gh pr comment 8 -b x")
        self.assertEqual(got["env"]["GH_TOKEN"], MACHINE)
        self.refuses("gh pr merge 8", "a landing verb")
        HOME.joinpath(".git-credentials").unlink()
        self.refuses("gh issue create -t a -b b", "holds no login of it")

    def test_no_local_verb_and_no_local_flag(self):
        for text in ("gh pr checkout 8", "gh repo clone o/r", "gh run download 5", "gh release upload v1 notes/b.md",
                     "gh pr create --fill", "gh release delete v1 --cleanup-tag", "gh repo read-file a -o x",
                     "gh api user --cache 1h", "gh issue create --recover x"):
            self.refuses(text, "refused")

    def test_a_file_under_the_runs_folder(self):
        for text, name in (("gh issue create -t a --body-file notes/b.md", "b.md"),
                           ("gh issue create -t a -F ./notes/../notes/b.md", "b.md"),
                           ("gh issue comment 9 --body-file=%s/r/notes/b.md" % REPOS, "b.md"),
                           ("gh release create v1 -n x notes/b.md", "b.md"),
                           ("gh release create v1 -n x 'notes/b.md#Notes'", "b.md#Notes"),
                           ("gh workflow run x -F a=@notes/b.md", "b.md")):
            got = self.away(text)
            self.assertEqual(got["files"], ["the body"], text)
            self.assertTrue(got["words"][-1].endswith("/" + name), text)
        self.assertEqual(json.loads(self.away("gh api repos/o/r/issues --input notes/i.json")["stdin"]), {"title": "a"})
        self.assertEqual(json.loads(self.away("gh api repos/o/r/issues -f title=a -F body=@notes/b.md")["stdin"])["body"], "the body")
        self.assertEqual(self.away("gh issue create -t a --body-file -", stdin="typed")["stdin"], "typed")

    def test_how_large_a_file_may_be(self):
        got = self.away("gh release create v1 -n x notes/app.zip")
        self.assertEqual(len(got["files"][0]), 99)
        self.refuses("gh release create v1 -n x notes/huge.zip", "over 2048 MB")
        for text in ("gh issue create -t a --body-file notes/app.zip", "gh api repos/o/r/issues --input notes/app.zip"):
            self.refuses(text, "over 16 MB")
        # one that grows after the look
        sys.path.insert(0, str(GATE))   # cq: path-load the gate under test
        self.addCleanup(sys.path.remove, str(GATE))
        import gh
        with self.assertRaisesRegex(gh.Refused, "over 16 MB"):
            gh.poured(os.open(REPOS / "r/notes/app.zip", os.O_RDONLY), io.BytesIO(), 16 << 20)

    def test_no_other_file(self):
        notes = REPOS / "r/notes"
        HOME.joinpath("secret").write_text("no")
        notes.joinpath("link").symlink_to(HOME / "secret")
        notes.joinpath("up").symlink_to(HOME)
        os.mkfifo(notes / "pipe")
        os.link(HOME / "secret", notes / "hard")
        notes.joinpath(".GIT").mkdir()
        notes.joinpath(".GIT/config").write_text("x")
        for name in ("notes/hard", "notes/.GIT/config", "notes/link", "notes/up/secret", "../../secret", str(HOME / "secret"), "notes/pipe", "notes", "gone",
                     ".git/config", str(REPOS / "other/.git/config")):
            for text in ("gh issue create -t a --body-file %s", "gh api repos/o/r/issues --input %s", "gh release create v1 %s",
                         "gh workflow run x -F a=@%s", "gh api repos/o/r/issues -f title=a -F body=@%s"):
                self.refuses(text % name, "a file it names")
        self.turn("other")
        self.refuses("gh issue create -t a --body-file notes/b.md", "outside the run's own folder")

    def test_a_name_under_the_network_root_is_never_looked_up(self):
        nas = T / "share"
        nas.mkdir(exist_ok=True)
        nas.joinpath("f").write_text("x")
        key = HOME / ".config/regatta/lighthouse/nas"
        script(key, "%s\n" % nas)
        self.addCleanup(key.unlink)
        REPOS.joinpath("r/notes/away").symlink_to(nas)
        code = """if 1:
            import os, sys
            sys.path[:0] = [%r, %r]
            import gh
            seen = lambda f: lambda p, *a, **k: sys.exit("looked up %%s" %% p) if "share" in os.fspath(p) else f(p, *a, **k)
            for n in ("stat", "lstat", "readlink", "open"):
                setattr(os, n, seen(getattr(os, n)))
            for name in (%r, "away/f"):
                try:
                    print(gh.take(name, %r, [%r]))
                except gh.Refused as e:
                    print("refused:", e)
            """ % (str(GATE), str(T / "modules/regatta/hooks"), str(nas / "f"), str(REPOS / "r/notes"), str(REPOS / "r"))
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                           env=clean_env(REGATTA_CONFIG=str(HOME / ".config/regatta")))
        self.assertEqual((r.stdout, r.stderr), ("refused: a file it names is outside the run's own folder\n" * 2, ""))

    def test_a_link_put_there_after_the_look(self):
        code = """if 1:
            import os, sys
            sys.path[:0] = [%r]
            import gh
            real, folder = os.path.realpath, %r
            gh.landed = lambda p: folder + "/up/secret" if p.endswith("secret") else real(p)
            try:
                print(gh.take("up/secret", folder, [folder]))
            except gh.Refused as e:
                print("refused:", e)
            """ % (str(GATE), str(REPOS / "r/notes"))
        HOME.joinpath("secret").write_text("no")
        REPOS.joinpath("r/notes/up").symlink_to(HOME)
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=clean_env())
        self.assertEqual((r.stdout, r.stderr), ("refused: a file it names does not read\n", ""))

    def test_a_turn_whose_record_is_not_found_runs_no_gh(self):
        """Its launcher's mark is in the environment, and the gate's own look at the records gives nothing to go by."""
        mark = {"PATH": self.path, "REGATTA_GH_REMOTE_ONLY": "1"}
        self.assertEqual(self.away("gh pr view 8", REGATTA_GH_REMOTE_ONLY="1")["words"], ["pr", "view", "8"])
        real = T / "modules/regatta/hooks/run_context_real.py"   # no process reads: what a failed ps gives
        kept = real.read_text()
        self.addCleanup(real.write_text, kept)
        real.write_text(kept + "\n\nProcesses.get = lambda self, pid: None\n")
        for text in ("gh pr view 8", "gh pr create -t a -b b --head x"):
            self.refuses(text, "run record was not found", **mark)
        real.write_text(kept)
        self.session("vendor-build", "r")   # a record, but not of such a turn
        self.refuses("gh pr view 8", "run record was not found", **mark)
        self.turn()
        for f in RECORDS.iterdir():
            f.chmod(0o644)   # damaged
        self.refuses("gh pr view 8", "run record was not found", **mark)
        shutil.rmtree(RECORDS)
        self.refuses("gh pr view 8", "run record was not found", **mark)

    def test_no_network_says_how_to_leave_the_sandbox(self):
        r = self.bash("gh issue list -S offline", PATH=self.path)
        self.assertEqual(r.returncode, 1)
        self.assertRegex(r.stderr, "error connecting to [^\n]*\n[^\n]*\ngh: refused: no network here: .*BypassSandbox.* %s/gh\n$" % GATE)
        self.assertIn("BypassSandbox", self.bash("gh issue list -S proxy", PATH=self.path).stderr)
        self.assertEqual(self.bash("gh issue list -S seven", PATH=self.path).returncode, 7)   # gh's own exit
        self.assertNotIn("BypassSandbox", self.bash("gh issue list -S seven", PATH=self.path).stderr)
        url = 'Post "https://api.github.com/graphql": '
        for why, hint in ((url + "proxyconnect tcp: dial tcp 127.0.0.1:9: connect: connection refused", True),
                          (url + "dial tcp 1.2.3.4:443: i/o timeout", True), (url + "Bad Gateway", True),
                          # cut off: GitHub may hold the issue, so nothing says to run it again
                          (url + "EOF", False), (url + "write tcp 1.2.3.4:5->1.2.3.4:443: write: broken pipe", False),
                          (url + "read tcp 1.2.3.4:5->1.2.3.4:443: read: connection reset by peer", False),
                          (url + "net/http: timeout awaiting response headers", False), ("gh: Bad Gateway (HTTP 502)", False)):
            script(REPOS / "r/notes/cut/gh", "#!/bin/sh\ncat >&2 <<'E'\n%s\nE\nexit 1\n" % why)
            r = self.bash("gh issue create -t a -b b", PATH=os.pathsep.join([str(GATE), str(REPOS / "r/notes/cut"), self.path]))
            self.assertEqual((r.returncode, why in r.stderr, "BypassSandbox" in r.stderr), (1, True, hint), why)
        self.github(fails="error connecting to api.github.com")   # the gate's own read
        self.refuses("gh pr close 8", "BypassSandbox", PATH=self.path)
        state = HOME / ".local/state/regatta/gh-remote"
        if os.getuid():   # a sandbox that closes the login's home
            state.chmod(0o500)
            self.addCleanup(state.chmod, 0o700)
            self.refuses("gh issue list", "BypassSandbox", PATH=self.path)

    def test_a_term_before_gh_starts_leaves_no_folder(self):
        for at in ("gh.settled = end",   # while the gate still judges, then as gh is being started
                   "gh.away = lambda *a: (setattr(subprocess, 'Popen', lambda *b, **k: (end(), real(*b, **k))[1]), away(*a))[1]"):
            code = """if 1:
                import os, signal, subprocess, sys
                sys.path[:0] = [%r]
                import gh
                real, away, end = subprocess.Popen, gh.away, lambda *a, **k: os.kill(os.getpid(), signal.SIGTERM)
                %s
                sys.exit(gh.main(["issue", "list"]))
                """ % (str(GATE), at)
            r = subprocess.run([sys.executable, "-X", "utf8", "-c", code], cwd=REPOS / "r", capture_output=True, text=True,
                               timeout=60, env=clean_env(PATH=self.path))
            self.assertEqual((r.returncode, r.stderr), (143, ""), at)
            self.assertEqual(os.listdir(HOME / ".local/state/regatta/gh-remote"), [], at)

    def test_a_term_ends_gh_and_its_folder(self):
        script(REPOS / "r/notes/slow/gh", "#!/bin/sh\necho up\nexec sleep 30\n")
        path = os.pathsep.join([str(GATE), str(REPOS / "r/notes/slow"), self.path])
        with subprocess.Popen(["bash", "-c", "exec gh issue list"], cwd=REPOS / "r", env=clean_env(PATH=path),
                              stdout=subprocess.PIPE) as p:
            p.stdout.readline()
            p.terminate()
            self.assertEqual(p.wait(20), 143)

    def test_the_runs_own_repository_is_fenced_when_no_word_names_it(self):
        registry(SCOPED)
        for key in ("another-clone", None):
            self.turn(own=[SEALED, BRANCH], key=key)
            for text in ("gh issue list", "gh pr view 3", "gh issue create -t a -b b"):
                self.refuses(text, "confidential scope")

    def test_a_turn_borrows_no_repository_of_a_session_above(self):
        code = """if 1:
            import os, subprocess, sys
            sys.path.insert(0, %r)
            import run_context_real as rc
            rc.stamp(os.getpid(), {"unattended": "vendor-build", "folder": %r, "key": None, "own": None, "remote_only": True,
                                   "session": True}, root=%r)
            sys.exit(subprocess.run(["gh", "issue", "list"]).returncode)
            """ % (str(T / "modules/regatta/hooks"), str(REPOS / "r"), str(RECORDS))
        self.session("dispatch", "other", own=["o/other", "claude/x/parent"])
        r = subprocess.run([sys.executable, "-c", code], cwd=REPOS / "r", capture_output=True, text=True, env=clean_env(PATH=self.path))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("GH_REPO", json.loads(LOG.read_text())["env"])

    def test_nothing_of_the_turns_for_gh_to_open(self):
        got = self.away("gh run view 5 --log", HOME=str(REPOS / "r"), XDG_CACHE_HOME=str(REPOS / "r"), TMPDIR=str(REPOS / "r"),
                        XDG_CONFIG_HOME=str(REPOS / "r"), EDITOR="nano", PAGER="less", GH_FORCE_TTY="1")["env"]
        self.assertEqual((got["HOME"], got["GH_PROMPT_DISABLED"], got["GH_EDITOR"], got["GH_PAGER"]), (str(HOME), "1", "false", "cat"))
        for name in ("XDG_CACHE_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME", "TMPDIR"):
            self.assertIn("/gh-remote/call-", got[name], name)
        self.assertFalse({"GH_FORCE_TTY", "XDG_CONFIG_HOME"} & set(got))

    def test_a_reader_gone_and_a_killed_calls_folder(self):
        old, new = (HOME / ".local/state/regatta/gh-remote" / x for x in ("call-old", "call-new"))
        for d in (old, new):
            d.joinpath("files").mkdir(parents=True)
        os.utime(old, (1, 1))
        script(REPOS / "r/notes/loud/gh", "#!/bin/sh\nsleep 1\necho x >&2\necho y >&2\nexit 7\n")
        path = os.pathsep.join([str(GATE), str(REPOS / "r/notes/loud"), self.path])
        with subprocess.Popen(["bash", "-c", "exec gh issue list"], cwd=REPOS / "r", env=clean_env(PATH=path), stderr=subprocess.PIPE) as p:
            p.stderr.close()
            self.assertEqual(p.wait(30), 7)
        self.assertEqual(os.listdir(new.parent), ["call-new"])
        shutil.rmtree(new)

    def test_a_folder_gone_since_the_listing_stops_no_call(self):
        code = """if 1:
            import os, sys, types
            sys.path[:0] = [%r]
            import gh
            def gone(**_):
                raise FileNotFoundError(2, "gone")
            real = os.scandir
            os.scandir = lambda p: [types.SimpleNamespace(name="call-x", path=p + "/call-x", stat=gone)] if str(p).endswith("gh-remote") else real(p)
            sys.exit(gh.main(["issue", "list"]))
            """ % str(GATE)
        r = subprocess.run([sys.executable, "-X", "utf8", "-c", code], cwd=REPOS / "r", capture_output=True, text=True,
                           timeout=60, env=clean_env(PATH=self.path))
        self.assertEqual((r.returncode, r.stderr), (0, ""))

    def test_a_release_of_a_tag_github_lacks_says_the_way(self):
        for verb in ("create", "new"):   # gh's alias
            r = self.bash("gh release %s v9 -n x" % verb)
            self.assertEqual(r.returncode, 1)
            self.assertRegex(r.stderr, "due to --verify-tag flag\ngh: refused: GitHub has no such tag: add --target ")

    def test_a_folder_that_does_not_go_keeps_ghs_exit(self):
        code = """if 1:
            import sys, tempfile
            sys.path[:0] = [%r]
            import gh
            def stuck(self):
                raise OSError(39, "Directory not empty")
            tempfile.TemporaryDirectory.cleanup = stuck
            sys.exit(gh.main(sys.argv[1:]))
            """ % str(GATE)
        for words, want in ((["issue", "create", "-t", "a", "-b", "b"], 0), (["issue", "list", "-S", "seven"], 7)):
            r = subprocess.run([sys.executable, "-X", "utf8", "-c", code, *words], cwd=REPOS / "r", capture_output=True, text=True,
                               timeout=60, env=clean_env(PATH=self.path))
            self.assertEqual((r.returncode, r.stderr), (want, ""), words)

    def test_the_owners_login_never(self):
        self.refuses("gh-owner issue list", "refused")

    def test_the_same_words_on_every_road(self):
        """R17: what unattended Claude passes, a vendor passes, but for D2 A's residue and S6's cut (TAG)."""
        roads = {"claude": {}, "vendor": {}, "hook": self.hook([text for text, _, _ in ROADS])}
        for road, seen in roads.items():
            if road == "claude":
                self.session("dispatch", "r", own=["o/r", BRANCH])
            elif road == "vendor":
                self.turn()
            if road != "hook":
                with ThreadPoolExecutor(6) as pool:
                    for (text, _, _), got in zip(ROADS, pool.map(lambda row: self.bash(row[0]), ROADS)):
                        seen[text] = "" if got.returncode == 0 else got.stderr or "no word"
        for text, passes, residue in ROADS:
            self.assertEqual(not roads["claude"][text], passes, (text, roads["claude"][text]))
            for road in ("vendor", "hook"):
                if residue == TAG and road == "vendor":
                    self.assertIn(TAG, roads[road][text], text)
                elif residue == TAG:   # gh stops only once it runs: the hook lets it out
                    self.assertFalse(roads[road].get(text), text)
                elif road == "hook" and residue == "a pipe around gh":
                    self.assertIn("one plain gh command", roads[road][text], text)
                elif road == "vendor" and residue == "a pipe around gh" or roads[road].get(text) is None:
                    continue   # the gate sees no pipe; no lighthouse here, no hook
                elif residue:
                    self.assertIn("remote-only", roads[road][text], (road, text))
                elif passes:
                    self.assertEqual(roads[road][text], "", (road, text))
                elif road == "vendor" or text not in GATES_ALONE:
                    self.assertTrue(roads[road][text], (road, text))

    def lighthouse(self):
        for part in ("hooks", "lib", ".claude-plugin"):
            if (MODULES / "lighthouse/hooks/vendor_hook.py").is_file():
                shutil.copytree(MODULES / "lighthouse" / part, T / "modules/lighthouse" / part, dirs_exist_ok=True,
                                ignore=shutil.ignore_patterns("__pycache__"))
        return (MODULES / "lighthouse/hooks/vendor_hook.py").is_file()

    def test_the_guards_judge_the_call_the_hook_lets_out(self):
        """The whole entry, as agy starts it: secrets_guard and checkpoint each see the call, and one with no answer keeps it in."""
        if not self.lighthouse():
            self.skipTest("no lighthouse beside this wharf")

        def entry(line, form="guards"):
            args = {"CommandLine": line, "Cwd": str(REPOS / "r"), "BypassSandbox": True}
            r = subprocess.run([sys.executable, str(T / "modules/lighthouse/hooks/vendor_hook.py"), "antigravity", form],
                               input=json.dumps({"toolCall": {"name": "run_command", "args": args}, "workspacePaths": [str(REPOS / "r")]}),
                               capture_output=True, text=True, cwd=REPOS / "r",
                               env=clean_env(**self.HOOK))
            return json.loads(r.stdout or "{}").get("reason", r.stdout + r.stderr)
        gate = str(GATE / "gh")
        self.assertEqual([entry(gate + " pr view 8"), entry(gate + " issue create -t a -b b", "trailer")], ["", ""])
        self.assertIn("one plain gh command", entry("gh pr view 8"))
        for text, want in (('{"toolCall": {"args": {"BypassSandbox": true', "a guard did not judge it"), ('[{"BypassSandbox": true}]', "a guard did not"),
                           ("[]", ""), ("{", "")):
            r = subprocess.run([sys.executable, str(T / "modules/lighthouse/hooks/vendor_hook.py"), "antigravity", "guards"], input=text,
                               capture_output=True, text=True, env=clean_env(**self.HOOK))
            self.assertIn(want, r.stdout)
            self.assertEqual(bool(want), bool(r.stdout), text)
        T.joinpath("modules/lighthouse/hooks/secrets_guard.py").write_text("raise SystemExit(3)\n")
        self.assertIn("a guard did not judge it", entry(gate + " pr view 8"))

    def hook(self, texts, **env):
        """{a text: why lighthouse's vendor hook keeps it in the sandbox, "" where it lets it out}, the text's gh written
        as the gate's path; {} where this checkout holds no lighthouse."""
        if not self.lighthouse():
            return {}
        code = """if 1:
            import json, sys
            sys.path.insert(0, %r)
            import vendor_hook as v
            def why(line, **more):
                args = {"CommandLine": line, "Cwd": %r, "BypassSandbox": True, **more}
                return v.ag_unattended_deny({"toolCall": {"name": "run_command", "args": args}, "workspacePaths": [%r]}) or ""
            print(json.dumps([why(x) for x in json.load(sys.stdin)]))
            """ % (str(T / "modules/lighthouse/hooks"), str(REPOS / "r"), str(REPOS / "r"))
        lines = [str(GATE / "gh") + text[2:] if text.startswith("gh ") else text for text in texts]
        r = subprocess.run([sys.executable, "-c", code], input=json.dumps(lines), capture_output=True, text=True, cwd=REPOS / "r",
                           env=clean_env(**{**self.HOOK, **env}))
        self.assertEqual(r.returncode, 0, r.stderr)
        return dict(zip(texts, json.loads(r.stdout)))

    def test_the_hook_lets_one_form_out(self):
        gate = str(GATE / "gh")
        out = [gate + " pr view 7", gate + " issue create -t 'a b' --body-file notes/b.md"]
        form = ["env gh pr view 7", "GH_REPO=o/x " + gate + " pr view 7", gate + " pr view 7 > x", gate + " pr view $X",
                gate + " pr view 7; id", gate + " pr view 7\nid", " " + gate + " pr view 7", str(GATE / "../gate/gh") + " pr view 7",
                str(GATE / "gh-owner") + " pr view 7", str(GATE / "gh.py") + " pr view 7", str(BIN / "gh") + " pr view 7",
                "echo hi", "", gate + " pr view `id`", "cat x | " + gate + " pr view 7"]
        policy = [gate + " pr checkout 7", gate + " issue create -t a --body-file /etc/hosts", gate + " pr merge 7",
                  gate + " api repos/o/r/issues --input -", gate]
        got = self.hook(out + form + policy)
        if not got:
            self.skipTest("no lighthouse beside this wharf")
        self.assertEqual([got[x] for x in out], ["", ""])
        for x in form:
            self.assertIn("one plain gh command", got[x], x)
            self.assertIn(gate + " pr view 7", got[x], "the hint")
        for x in policy:
            self.assertTrue(got[x] and "one plain" not in got[x], (x, got[x]))
        for env in ({"ZDOTDIR": str(REPOS / "r")}, {"ZDOTDIR": ""}, {"BASH_ENV": "x"}, {"ENV": "x"}):
            self.assertIn("a startup file", self.hook(out, **env)[out[0]], env)
        for shell, why in (("/usr/bin/fish", "a startup file"), ("/bin/tcsh", "a startup file"), ("/bin/zsh", ""), ("/bin/bash", ""), ("", "")):
            said = self.hook(out, SHELL=shell)[out[0]]
            self.assertTrue(why in said if why else not said, (shell, said))
        for turn in ({"remote_only": False}, None):   # a turn no adapter stamped: the gate would run gh in its folder
            self.turn(**turn) if turn else shutil.rmtree(RECORDS)
            self.assertIn("no gh gate of its own", self.hook(out)[out[0]])
        self.session("vendor-build", "r", folder=str(T), remote_only=True)   # its own gate is the turn's to write
        self.assertIn("no gh gate of its own", self.hook(out)[out[0]])


# R17's table: (the words, whether unattended Claude passes them, what D2 A leaves a vendor without). The residue is these
# two kinds: a verb or a flag that touches this host's files, and on Antigravity a pipe around gh; and S6's own cut, a
# release of a tag GitHub lacks with no --target.
LOCAL, PIPE, TAG = "local", "a pipe around gh", "GitHub has no such tag"
ROADS = [(text, True, "") for text in """gh pr view 8
gh pr view
gh pr list --state all --json number,title
gh pr list --json number --template '{{range .}}{{.number}}{{end}}'
gh issue create -t a -b b --template 'Bug report'
gh ruleset check --default
gh pr checks 8
gh pr diff 8
gh pr create -t a -b b
gh pr comment 8 -b x
gh pr review 8 --comment -b x
gh pr edit 8 --add-label x
gh pr close 8
gh issue list -R o/other
gh issue view 9 --comments
gh issue create -t 'a b' -b 'c d'
gh issue create -t a --body-file notes/b.md
gh issue comment 9 -b x
gh issue close 9
gh label create x
gh run list
gh run view 5 --log-failed
gh run rerun 5
gh workflow run ci.yml -f a=b
gh release view v1
gh release create v1 -n x notes/b.md
gh release create v1 -n x notes/app.zip
gh repo view
gh search issues x
gh variable list
gh api repos/o/r/issues
gh api 'repos/{owner}/{repo}/pulls?state=all' --jq '.[].number'
gh api repos/o/r/issues --input notes/i.json
gh api repos/o/r/issues/9/labels -f 'labels=x'
gh api graphql -f 'query={ viewer { login } }'""".splitlines()] + [(text, False, "") for text in """gh pr merge 8
gh pr ready 8
gh pr close 8 -d
gh pr comment -b x
gh pr edit 7 -t x
gh repo create x
gh repo delete o/r
gh auth token
gh secret-thing x
gh api -X PUT repos/o/r/pulls/8/merge
gh api graphql -f 'query=mutation { x }'""".splitlines()] + [(text, True, LOCAL) for text in """gh pr checkout 8
gh repo clone o/other
gh run download 5
gh release download v1
gh release upload v1 notes/b.md
gh api user --cache 1h""".splitlines()] + [("gh pr view 8 | cat", True, PIPE), ("gh issue list && gh pr list", True, PIPE)] + [
    ("gh release create v9 -n x", True, TAG), ("gh release create v9 -n x --target main", True, "")]
GATES_ALONE = ("gh pr comment -b x", "gh pr edit 7 -t x")   # the run's own pull request, which the gate alone knows


class Fence(Gate):
    def setUp(self):
        super().setUp()
        registry(SCOPED)

    def test_the_real_folder(self):
        for text in ("cd ../sealed && gh pr list", "cd -P %s/link && gh pr list" % HOME, "(cd ../sealed; gh repo view)",
                     "cd ../sealed && gh api repos/o/r/issues",
                     "GIT_DIR=%s/sealed/.git gh pr list" % REPOS, "GH_REPO=%s gh pr list" % SEALED,
                     "GH_REPO=%s gh repo view o/r" % SEALED, "gh pr list -R ACME/qz-sealed",
                     "gh pr list -R machine/qz-sealed",   # where github-repo makes it, until the transfer is accepted
                     "gh api repos/%s/issues" % SEALED, "gh repo view https://github.com/" + SEALED,
                     "gh repo clone git@github.com:acme/qz%2dsealed.git", "gh api 'repos/{owner}/qz-sealed/issues'",
                     "gh issue create --title a --body 'as in %s'" % SEALED):
            self.refuses(text, "confidential")
        if subprocess.run(["env", "-C", "/", "true"], capture_output=True).returncode == 0:   # macOS 12 has none
            self.refuses("env -C ../sealed gh pr list", "confidential")
        for text in ("gh pr list", "gh repo view", CREATE, "gh api 'repos/{owner}/{repo}/issues'"):
            self.runs(text)

    def test_every_remote_and_resolved_key(self):
        self.addCleanup(git, REPOS / "other", "remote", "remove", "second")
        git(REPOS / "other", "remote", "add", "second", "https://github.com/up/stream.git")
        self.runs("gh pr list", cwd="other")
        for url in ("https://github.com/%s.git" % SEALED, "git@github.com:acme/qz%2dsealed.git", "alias:" + SEALED):
            git(REPOS / "other", "remote", "set-url", "second", url)
            self.refuses("gh pr list", "confidential", cwd="other")
            self.runs("gh pr list -R o/other", cwd="other")
        git(REPOS / "other", "remote", "set-url", "second", "https://github.com/up/stream.git")
        for key in (SEALED, "github.com/" + SEALED, "github.com/acme/qz%2Dsealed"):
            git(REPOS / "other", "config", "remote.second.gh-resolved", key)
            self.refuses("gh pr list", "confidential", cwd="other")

    def test_nothing_is_asked(self):
        links = " ".join("https://github.com/up/s%d/issues/%d" % (n, n) for n in range(20))
        self.addCleanup(git, REPOS / "r", "remote", "remove", "second")
        git(REPOS / "r", "remote", "add", "second", "https://github.com/up/stream.git")
        self.runs("gh issue create --title a --body '%s'" % links)
        self.session(None, "r")
        self.runs("gh auth status")
        self.runs("gh auth login", cwd="sealed")   # it reads no folder
        self.runs("gh pr list -R o/formerly")   # a former name of a fenced one: a stated limit

    def test_the_word_rules(self):
        wide = ("gh pr list --search x", "gh issue list -S x", "gh discussion list -S x", "gh secret list --org acme",
                "gh ruleset list -o acme", "gh search code x", "gh pr list --label 'a b'", "gh pr ls --label 'a b'",
                "gh issue list --type 'x)OR(user:acme'", "gh discussion list --category 'a b'",
                "gh pr create --title a --body b --head acme:main", "gh repo view sealed", "gh repo clone sealed dir",
                "gh repo clone https://github.com/acme", "gh discussion view DC_kwDOAbc123",
                "gh discussion comment DC_kwDOAbc123 --body x")
        for text in wide:
            self.refuses(text, "confidential")
        verbs = "view clone archive unarchive delete edit sync set-default"
        self.assertEqual(self.refuses("for v in %s; do gh repo $v sealed; done" % verbs).count("OWNER/NAME"), 8)
        flags = "label author head base assignee app mention milestone type"
        err = self.refuses("for f in %s; do gh pr list --$f 'a b'; gh issue list --$f 'a b'; done" % flags)
        self.assertEqual(err.count("no blank or parenthesis"), 13)   # neither list has every flag
        self.refuses("echo 'as in %s' > f; gh api repos/o/r/issues -f title=x -F body=@f" % SEALED, "confidential")
        for text in ("gh issue create --title a --body b --label 'good first issue'", "gh discussion view 5",
                     "gh discussion view https://github.com/o/r/discussions/5", "gh pr list --label bug",
                     "gh pr create --title a --body b --head topic", "gh repo view o/r", "gh repo view github.com/o/r",
                     "gh repo clone https://github.com/o/r/tree/main"):
            self.runs(text)
        registry(OPEN)
        for text in wide:
            self.runs(text)
        registry(SCOPED)
        self.session("dispatch", "sealed")
        for text in (*wide, "gh pr view 5 -R " + SEALED):
            self.runs(text, cwd="sealed")

    def test_a_published_folder_is_the_calls_own(self):
        named = ("gh skill publish ../sealed --tag v1", "gh skills publish --tag v1 ../other", "gh skill publish .")
        self.session(None, "r")   # nobody unattended publishes a skill, fenced or not
        for text in named:
            self.refuses(text, "name none")
        self.refuses("gh skill publish --tag v1", "confidential", cwd="sealed")
        self.runs("gh skill publish --tag v1")
        self.session(None, "sealed")
        for text in named:
            self.runs(text)
        registry(OPEN)
        self.session(None, "r")
        for text in named:
            self.runs(text)

    def test_a_url_rewrite(self):
        """git turns an open address into the fenced one, whose name no word holds whole."""
        def env(base, value, kind="insteadOf"):
            return {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "url.%s.%s" % (base, kind), "GIT_CONFIG_VALUE_0": value}
        cut, seed = "https://github.com/acme/qz-seale", "https://github.com/o/see"
        clone = "gh repo clone o/seed"
        flags = ["%s -- -c url.%s.%s=%s" % (clone, cut, kind, seed) for kind in ("insteadOf", "INSTEADOF", "pushInsteadOf")]
        flags += [clone + " dir -- " + flag for flag in (
            "--config=include.path=/f", "-c 'includeIf.gitdir:/.path=/f'", "-cinclude.path=/f", "-qcinclude.path=/f",
            "--conf include.path=/f", "--template=/t", "--templ /t", "--recurse-submodules", "--recursive")]
        config = T / "rewrites"
        config.write_text('[url "%s"]\n\tinsteadOf = %s\n' % (cut, seed))
        files = {"GIT_CONFIG_GLOBAL": str(config)}
        for text in flags:
            self.refuses(text, "of git's own flags")
        for given in (env(cut, seed), env("git@github.com:acme/qz-seale", seed, "pushInsteadOf"), files,
                      {**files, "GIT_CONFIG": "/dev/null"},   # it moves `git config`, not a clone
                      {"GIT_CONFIG_PARAMETERS": "'url.%s.insteadof=%s'" % (cut, seed)}):
            self.refuses(clone, "rewrites one repository's address", **given)
            self.refuses("gh pr checkout 5 -R o/r", "rewrites one repository's address", **given)
            self.runs("gh pr view 5 -R o/r", **given)   # it runs no git
        for given in (env("git@github.com:", "https://github.com/"), env("https://github.com/", "git@github.com:"),
                      env("https://github.com/", "gh:"), env("ssh://git@github.com/acme/", "https://github.com/ACME/"),
                      {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.hooksPath", "GIT_CONFIG_VALUE_0": "/dev/null"}):
            self.runs(clone + " dir -- --depth 1 -b main --filter=blob:none", **given)   # the same repository
        torn = REPOS / "torn"
        torn.mkdir()
        self.addCleanup(shutil.rmtree, torn)
        torn.joinpath(".git").write_text("gitdir: /nowhere/x\n")
        self.refuses(clone, "git does not say", cwd="torn", **files)   # a clone still runs there
        self.runs(clone, cwd="..")   # no repository
        self.session(None, "r")
        for text in ("gh extension install o/seed", "gh extension upgrade seed"):
            self.refuses(text, "rewrites one repository's address", **files)
            self.runs(text)
        self.runs("gh auth status", **files)
        self.refuses("gh extension install o/seed", "git does not say", cwd="torn")
        config.write_text('[remote "origin"]\n\turl = https://github.com/%s\n' % SEALED)   # a clone takes this one first
        for text in (clone, "gh extension install o/seed"):
            self.refuses(text, "names a repository of a confidential scope", cwd="..", **files)
        self.runs("gh pr view 5 -R o/r", cwd="..", **files)
        config.write_text('[remote "origin"]\n\turl = https://github.com/o/r\n')
        self.runs(clone, cwd="..", **files)
        registry(OPEN)
        for text in flags:
            self.runs(text)
        self.runs(clone, cwd="torn", **files)
        # both of git's wordings for that folder, 2.56's and the one before it, whichever this host's git has
        said = {"not a git repository: (null)": self.runs, "gitfile does not point to a valid repository: /x/.git": self.runs,
                "invalid gitfile format: /x/.git": self.refuses, "error reading /x/.git": self.refuses}
        self.addCleanup(shutil.rmtree, T / "worded")
        for words, judged in said.items():
            script(T / "worded/git", "#!/bin/sh\necho 'fatal: %s' >&2\nexit 128\n" % words)
            judged("PATH=%s:%s/worded:$PATH %s" % (GATE, T, clone))
        registry(SCOPED)
        for words in said:   # under a fence what git's config rewrites is asked too, and no wording answers that
            script(T / "worded/git", "#!/bin/sh\necho 'fatal: %s' >&2\nexit 128\n" % words)
            self.refuses("PATH=%s:%s/worded:$PATH %s" % (GATE, T, clone), "git does not say")

    def test_a_core_that_records_no_keys(self):
        core = T / "modules/regatta/hooks/run_context.py"   # as one from before S14
        self.addCleanup(core.write_text, core.read_text())
        core.write_text(core.read_text() + "whole = read\ndef read():\n"
                        "    return {k: v for k, v in whole().items() if k != 'keys'}\n")
        self.session("dispatch", "sealed")
        self.refuses("gh pr list", "names a repository of a confidential scope", cwd="sealed")
        self.runs("gh pr list")

    def test_inside_the_scope(self):
        self.session("dispatch", "sealed")
        self.runs("gh pr list", cwd="sealed")
        torn = "f=%s/$$.json; echo '{' > $f; chmod 600 $f; gh pr list; rm $f" % RECORDS   # an ancestor's, damaged
        self.refuses(torn, "confidential", cwd="sealed")
        self.session("dispatch", "sealed", "r")   # one folder outside it
        self.refuses("gh pr list", "confidential", cwd="sealed")
        self.session("dispatch", "sealed ")
        self.refuses("gh pr list", "confidential", cwd="sealed")
        for more in ({"key": None}, {"key": ""}, {"folder": None}):   # git did not answer at the stamp, or no folder
            self.session("dispatch", "sealed", **more)
            self.refuses("gh pr list", "confidential", cwd="sealed")
            registry(OPEN)
            self.runs("gh pr list", cwd="sealed")
            registry({**OPEN, "scopes": {"qz": {"repos": ["sealed"]}}})   # a scope that is not confidential
            self.runs("gh pr list", cwd="sealed")
            registry(SCOPED)

    def test_a_start_folder_outside_the_projects(self):
        start = T / "start"
        start.mkdir()
        registry({**SCOPED, "scopes": {"qz": {"confidential": True, "repos": ["sealed", str(start)]}}})
        self.session("dispatch", start)
        self.runs("gh pr list", cwd="sealed")   # its own scope's, by the real path
        registry(SCOPED)
        self.refuses("gh pr list", "confidential", cwd="sealed")
        start.rmdir()
        start.symlink_to(REPOS / "sealed")   # the run's own disk: the key stays what the start was
        self.addCleanup(start.unlink)
        self.refuses("gh pr list", "confidential", cwd="sealed")
        self.runs("gh pr list")

    def test_a_scopes_own_path_made_a_link(self):
        away = T / "srv-sealed"
        reg = {**SCOPED, "repos": {**OPEN["repos"], str(away): {"github": "acme/qz-away"}},
               "scopes": {"qz": {"confidential": True, "repos": ["sealed", str(away)]}}}
        registry(reg)
        texts = ("gh pr list -R acme/qz-away", "gh pr list -R " + SEALED, "gh pr list --search x")
        for text in texts:   # never cloned here
            self.refuses(text, "confidential")
        away.symlink_to(REPOS / "r")   # the run's own disk: the start folder is still in no scope
        self.addCleanup(away.unlink)
        for text in (*texts, "gh pr list"):   # and is now a name of the scope's
            self.refuses(text, "confidential")
        self.session("dispatch", "sealed")   # inside by its key, whatever the other entry's path is
        self.runs("gh pr list -R " + SEALED)
        registry({**reg, "scopes": {"qz": {"confidential": True, "repos": [str(REPOS / "sealed") + "/"]}}})
        self.runs("gh pr list -R " + SEALED)   # and by a real path

    def test_a_link_named_as_a_glob(self):
        area = T / "area"
        area.mkdir()
        self.addCleanup(shutil.rmtree, area)
        for name in ("*", "qz[1]"):
            registry({**SCOPED, "scopes": {"qz": {"confidential": True, "repos": ["sealed", str(area / name)]}}})
            self.session("dispatch", HOME)   # outside the projects folder: its key is a path
            self.refuses("gh pr list --search x", "confidential")
            area.joinpath(name).symlink_to(HOME)
            self.refuses("gh pr list --search x", "confidential")
            self.refuses("gh pr list -R " + SEALED, "confidential")

    def test_a_start_in_the_projects_folder(self):
        self.session("dispatch", ".")
        for entry in ("*", "[!q]*", "?"):
            registry({**SCOPED, "scopes": {"qz": {"confidential": True, "repos": ["sealed", str(REPOS / entry)]}}})
            self.refuses("gh pr list --search x", "confidential")
            self.refuses("gh pr list -R " + SEALED, "confidential")

    def test_a_projects_folder_that_is_a_link(self):
        real = HOME / "real"
        REPOS.rename(real)
        self.addCleanup(lambda: (REPOS.unlink(), real.rename(REPOS)))
        REPOS.symlink_to(real)
        for entry in (real / "sealed", REPOS / "sealed", real / "sea*"):
            registry({**SCOPED, "scopes": {"qz": {"confidential": True, "repos": [str(entry)]}}})
            self.session("dispatch", "sealed")
            self.runs("gh pr list", cwd="sealed")
            self.session("dispatch", "r")
            self.refuses("gh pr list -R " + SEALED, "confidential")
        registry({**SCOPED, "scopes": {"qz": {"confidential": True, "repos": [str(real / "sealed")]}}})
        (real / "sealed").rename(real / "moved")
        self.addCleanup(lambda: ((real / "sealed").unlink(), (real / "moved").rename(real / "sealed")))
        (real / "sealed").symlink_to(real / "moved")
        self.refuses("gh pr list -R " + SEALED, "confidential")   # the name stands, whatever its path is now
        self.refuses("gh pr list", "confidential", cwd="moved")

    def test_no_registry_has_no_scope(self):
        (HOME / ".config/regatta/wharf/repos.json").unlink()
        self.runs("REGATTA_CONFIG=/theirs gh pr list", cwd="sealed")

    def test_no_record_is_the_strictest(self):
        self.session(None)
        self.refuses("gh pr merge 5", "a landing verb")
        self.runs("gh pr view 5")
        self.refuses("gh pr view 5", "confidential", cwd="sealed")
        registry(OPEN)
        self.runs("gh pr view 5", cwd="sealed")

    def test_a_torn_registry_refuses_every_call(self):
        registry("{")
        for text in ("gh pr view 5", CREATE, "gh auth status"):
            self.refuses(text, "registry")

    def test_an_unsearchable_registry_folder_refuses_every_call(self):
        """issue [registry-shut-314]: on Python 3.14 Path.exists() returns False on EACCES."""
        if os.geteuid() == 0:
            self.skipTest("root ignores directory mode 000")
        wdir = HOME / ".config/regatta/wharf"
        self.addCleanup(wdir.chmod, 0o755)
        wdir.chmod(0o000)
        for text in ("gh pr view 5", CREATE, "gh auth status"):
            self.refuses(text, "registry")


class NoGate(Gate):
    def test_a_gate_gone_leaves_the_next_gh_signed_out(self):
        gh = GATE / "gh"
        self.addCleanup(gh.chmod, 0o755)
        gh.chmod(0o644)
        self.assertEqual(self.runs("gh pr merge 5")["env"]["GH_TOKEN"], "gh-gate")
        gh.rename(GATE / "off")
        self.addCleanup((GATE / "off").rename, gh)
        self.assertEqual(self.runs("gh pr merge 5")["env"]["GH_TOKEN"], "gh-gate")

    def test_a_linked_gate_judges(self):
        T.joinpath("l").mkdir()
        self.addCleanup(shutil.rmtree, T / "l")
        T.joinpath("l/gate").symlink_to(GATE)
        T.joinpath("l/gh").symlink_to(GATE / "gh")   # a link to the program is passed by
        for name in ("l/gate", "modules/wharf/gate:%s/l" % T):
            path = "PATH=%s/%s:%s:/usr/bin:/bin gh " % (T, name, BIN)
            self.runs(path + "pr view 5")
            self.refuses(path + "pr merge 5", "a landing verb")

    def test_gates_the_core_does_not_know_pass_each_other_by(self):
        manifest = T / "modules/wharf/.claude-plugin/plugin.json"
        self.addCleanup((T / "manifest").rename, manifest)
        manifest.rename(T / "manifest")
        self.addCleanup(shutil.rmtree, T / "second")
        for part in ("wharf/gate", "wharf/hooks", "wharf/lib", "regatta/hooks"):
            shutil.copytree(T / "modules" / part, T / "second" / part)
        HOME.joinpath(".git-credentials").unlink()
        HOME.joinpath("gh-login").write_text("stored")   # the machine's login, in gh's own store
        self.addCleanup(HOME.joinpath("gh-login").unlink)
        for path in ("", "PATH=%s:%s/second/wharf/gate:%s:$PATH " % (GATE, T, BIN)):
            self.runs(path + "gh pr view 5")   # else one starts the other without end
            self.assertEqual(self.runs(path + CREATE)["env"]["GH_TOKEN"], "stored")

    def test_a_next_gh_that_does_not_reach_one(self):
        self.addCleanup(shutil.rmtree, T / "wrap")
        path = "PATH=%s:%s/wrap:$PATH gh pr view 5" % (GATE, T)
        for start in ("exec ", ""):   # a wrapper takes the first gh that is not itself, which is the gate
            script(T / "wrap/gh", "#!/bin/sh\n%s%s/gh \"$@\"\n" % (start, GATE))
            self.refuses(path, "came through the gate 4 times")
        script(T / "wrap/gh", "exec true\n")   # no `#!` line: only a shell starts it
        self.refuses(path, "wrap/gh, does not start (")

    def test_a_refusal_never_goes_to_stdout(self):
        r = self.bash("gh pr merge 5 2>&-")
        self.assertEqual((r.returncode, r.stdout), (1, ""))

    def test_a_refusal_no_one_reads_exits_1(self):
        gone, err = os.pipe()
        os.close(gone)
        self.addCleanup(os.close, err)
        r = subprocess.run(["bash", "-c", "gh pr merge 5"], stderr=err, timeout=120, cwd=REPOS / "r", env=clean_env())
        self.assertEqual(r.returncode, 1)
        self.assertFalse(LOG.exists())

    def test_a_text_that_leaves_the_path_is_signed_out(self):
        for text in ("%s/gh pr merge 5" % BIN, "PATH=%s:/usr/bin:/bin gh pr merge 5" % BIN):
            self.assertEqual(self.runs(text)["env"]["GH_TOKEN"], "gh-gate")

    def test_a_broken_gate_refuses(self):
        table = T / "modules/wharf/hooks/gh_reference.tsv"
        self.addCleanup((T / "tsv").rename, table)
        table.rename(T / "tsv")
        self.assertEqual(len(self.refuses("gh pr view 5", "table does not read").splitlines()), 2)   # why, the refusal

    def test_a_crash_refuses(self):
        core = T / "modules/regatta/hooks/common.py"
        self.addCleanup(core.write_text, core.read_text(encoding="utf-8"), encoding="utf-8")
        core.write_text("raise ValueError('torn')\n")
        self.refuses("gh pr view 5", "could not judge this call (ValueError)")

    def test_an_incomplete_config_names_its_repair(self):
        marker = HOME / ".config/regatta/regatta/overlay"   # an overlay's config with none of its keys
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("")
        self.addCleanup(marker.unlink)
        err = self.refuses("gh pr view 5", "could not load the core (regatta: config incomplete")
        self.assertIn("bootstrap.sh --config", err)
        self.assertEqual(len(err.splitlines()), 1)

    def test_git_keeps_the_host_login(self):
        self.assertIn('= %s ]' % self.no_token(), GATE.joinpath("git-credential").read_text())
        ask = ("printf 'protocol=https\\nhost=github.com\\n\\n' | git -c credential.helper= "
               "-c credential.helper='!%s/git-credential' credential fill" % GATE)
        self.assertNotIn("GH_TOKEN", self.runs(ask)["env"])
        self.assertEqual(self.runs("GH_TOKEN=mine; " + ask)["env"]["GH_TOKEN"], "mine")
        # GIT_CONFIG_COUNT overrides an existing host gh helper (dispatch / tool_path.py road)
        gcfg = T / "host-gitconfig"
        gcfg.write_text("[credential \"https://github.com\"]\n\thelper =\n\thelper = !%s/gh auth git-credential\n" % BIN)
        self.addCleanup(gcfg.unlink)
        r = self.bash(
            "printf 'protocol=https\\nhost=github.com\\n\\n' | git credential fill",
            GIT_CONFIG_GLOBAL=str(gcfg),
            GIT_CONFIG_COUNT="2",
            GIT_CONFIG_KEY_0="credential.https://github.com.helper",
            GIT_CONFIG_VALUE_0="",
            GIT_CONFIG_KEY_1="credential.https://github.com.helper",
            GIT_CONFIG_VALUE_1="!%s/git-credential" % GATE,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("password=the-host-login", r.stdout)
        self.assertNotIn("gh-gate", r.stdout)
        counted = json.loads(LOG.read_text().splitlines()[-1])
        LOG.unlink()
        self.assertEqual(counted["words"], ["auth", "git-credential", "get"])
        self.assertNotIn("GH_TOKEN", counted["env"])
        T.joinpath("linked").mkdir()   # a link to a gate's program is no next gh
        self.addCleanup(shutil.rmtree, T / "linked")
        T.joinpath("linked/gh").symlink_to(GATE / "gh")
        self.runs("PATH=%s/linked:$PATH; %s" % (T, ask))
        got = self.runs("PATH=%s:%s /bin/sh %s/git-credential get" % (GATE, BIN, GATE))   # no other tool on PATH
        self.assertEqual(got["words"], ["auth", "git-credential", "get"])

    def test_git_push_keeps_the_host_login(self):
        exec_path = subprocess.check_output(["git", "--exec-path"], text=True, timeout=30).strip()
        backend = Path(exec_path) / "git-http-backend"
        if not (backend.is_file() and os.access(backend, os.X_OK)):
            self.skipTest("git-http-backend unavailable")
        bare, work, gcfg = T / "push-bare.git", T / "push-work", T / "push-gitconfig"
        git_init_bare = subprocess.run(["git", "init", "-q", "--bare", str(bare)], capture_output=True, text=True,
                                       env=clean_env(), timeout=30)
        self.assertEqual(git_init_bare.returncode, 0, git_init_bare.stderr)
        self.addCleanup(shutil.rmtree, bare, True)
        git(bare, "config", "http.receivepack", "true")
        work.mkdir()
        self.addCleanup(shutil.rmtree, work, True)
        git(work, "init", "-q")
        git(work, "config", "user.name", "test")
        git(work, "config", "user.email", "x@example.invalid")
        (work / "a.txt").write_text("hi\n", encoding="utf-8")
        git(work, "add", "a.txt")
        git(work, "commit", "-q", "-m", "init")
        want_sha = subprocess.check_output(["git", "-C", str(work), "rev-parse", "HEAD"], text=True,
                                           env=clean_env(), timeout=30).strip()
        seen_auth = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _serve(self):
                length = int(self.headers.get("Content-Length") or "0")
                body = self.rfile.read(length) if length else b""
                auth = self.headers.get("Authorization") or ""
                if not auth.startswith("Basic "):
                    self.send_response(401)
                    self.send_header("WWW-Authenticate", 'Basic realm="test"')
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                user, _, secret = base64.b64decode(auth[6:]).decode("utf-8").partition(":")
                seen_auth.append((user, secret))
                if secret != "the-host-login":
                    self.send_response(403)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                parts = urlsplit(self.path)
                cgi_env = {"PATH": os.environ["PATH"], "REQUEST_METHOD": self.command, "GIT_PROJECT_ROOT": str(T),
                           "GIT_HTTP_EXPORT_ALL": "1", "PATH_INFO": parts.path, "QUERY_STRING": parts.query,
                           "CONTENT_TYPE": self.headers.get("Content-Type") or "", "CONTENT_LENGTH": str(len(body)),
                           "REMOTE_USER": user}
                res = subprocess.run([str(backend)], input=body, capture_output=True, env=cgi_env, timeout=30)
                sep = b"\r\n\r\n" if b"\r\n\r\n" in res.stdout else b"\n\n"
                head_raw, _, payload = res.stdout.partition(sep)
                code, hdrs = 200, []
                for line in head_raw.decode("iso-8859-1").splitlines():
                    k, _, v = line.partition(":")
                    if k.lower() == "status":
                        code = int(v.strip().split()[0])
                    elif k:
                        hdrs.append((k, v.strip()))
                self.send_response(code)
                for k, v in hdrs:
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            do_GET = _serve
            do_POST = _serve

        try:
            srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        except PermissionError:
            self.skipTest("loopback socket refused by sandbox")
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        origin = "http://127.0.0.1:%d" % srv.server_address[1]
        gcfg.write_text('[credential "%s"]\n\thelper =\n\thelper = !%s/gh auth git-credential\n' % (origin, BIN))
        self.addCleanup(gcfg.unlink)
        r = self.bash(
            "git -C %s push %s/push-bare.git HEAD:refs/heads/main" % (work, origin),
            GIT_CONFIG_GLOBAL=str(gcfg),
            GIT_CONFIG_COUNT="2",
            GIT_CONFIG_KEY_0="credential.%s.helper" % origin,
            GIT_CONFIG_VALUE_0="",
            GIT_CONFIG_KEY_1="credential.%s.helper" % origin,
            GIT_CONFIG_VALUE_1="!%s/git-credential" % GATE,
            GIT_TERMINAL_PROMPT="0",
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(seen_auth and all(pair == ("x", "the-host-login") for pair in seen_auth), seen_auth)
        got_sha = subprocess.check_output(["git", "-C", str(bare), "rev-parse", "refs/heads/main"], text=True,
                                          env=clean_env(), timeout=30).strip()
        self.assertEqual(got_sha, want_sha)
        entries = [json.loads(line) for line in LOG.read_text().splitlines()]
        LOG.unlink()
        gets = [e for e in entries if e["words"] == ["auth", "git-credential", "get"]]
        self.assertTrue(gets and all("GH_TOKEN" not in e["env"] for e in gets), gets)

    def no_token(self):
        text = (MODULES / "regatta/hooks/common.py").read_text(encoding="utf-8")
        return text.split('GH_NO_TOKEN = "', 1)[1].split('"', 1)[0]


if __name__ == "__main__":
    unittest.main()
