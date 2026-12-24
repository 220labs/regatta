"""S21: the environment's ledger over a namespace, on a GitHub of folders (forge_stub.py) and wharf's real github-repo."""
import csv
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / "bin"))
sys.path.insert(0, str(ROOT / "modules/regatta/tests"))
import own_config  # noqa: E402 — the suite's ownership helper
import shakedown_build as B  # noqa: E402 — standalone tool beside the CLI

T = Path(sys.argv.pop(1)).resolve()
own_config.own(T, "check.sh")
PART, PARTS_RUN = (int(n) for n in os.environ.get("TEST_BUILD_PART", "1/1").split("/"))   # check.sh runs them side by side
ORG = "qz-env"
NAMES = ["regatta", "overlay", "vault", "skiff", "logbook", "twin"]
# What a build runs or renders, and no more: a small checkout keeps each push and pack short.
PARTS = ("shakedown/bin", "shakedown/overlay", "shakedown/vault", "shakedown/skiff", "shakedown/settings",
         "shakedown/scenarios", "shakedown/targets", "atlas/hooks",
         "helloworld/bin", "helloworld/lib", "regatta/hooks", "regatta/lib", "regatta/settings", "lighthouse/lib",
         "lighthouse/bin/account-tokens", "wharf/bin/github-repo", "wharf/lib", "wharf/templates/code/git-hooks")


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, timeout=120).stdout.strip()


class LedgerTests(unittest.TestCase):
    whole = None   # one built world, copied into each case that starts from a standing environment

    @classmethod
    def setUpClass(cls):
        """The controller's checkout, committed here, so the suite needs no history of its own."""
        cls.home = Path(tempfile.mkdtemp(dir=T))
        cls.ctl = cls.home / "controller"
        for name in PARTS:
            src, dest = ROOT / "modules" / name, cls.ctl / "modules" / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                shutil.copytree(src, dest, symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
            elif src.exists():
                shutil.copy2(src, dest)
        git("init", "-q", cwd=cls.ctl)
        git("add", "-A", "-f", cwd=cls.ctl)
        git("commit", "-q", "-m", "controller", cwd=cls.ctl)
        git("remote", "add", "origin", "https://github.com/qz-prod/framework.git", cwd=cls.ctl)
        cls.commit = git("rev-parse", "HEAD", cwd=cls.ctl)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=T)
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.cfg, self.state, self.forge, home = (base / n for n in ("conf", "st", "forge", "hm"))
        self.ledger = self.state / "env/ledger.json"
        for key, text in {
                "shakedown/env-org": ORG, "shakedown/logins": "acct-a acct-b", "wharf-runs/queue-repo": "qz-prod/queue",
                "helm/logbook-repo": "qz-prod/queue", "wharf/hosts": "qz-host-1", "lighthouse/hosts": "qz-host-1",
                "helloworld/wordlist.txt": "qz-private-owner\nacct-a\nacct-b",
                "wharf/repos.json": json.dumps({"repos": {"framework": {"github": "qz-prod/framework"}}}),
                "regatta/secrets/shakedown-env.env": "GH_TOKEN=org-tok"}.items():
            self.key(key, text)
        self.forge.mkdir()
        self.world(next=10, repos={"qz-prod/" + n: dict(id=i, private=True, created_at="2020-01-01T00:00:00Z")
                                   for i, n in enumerate(("queue", "framework"), 1)})
        self.enqueue({"repo": "framework", "branch": "claude/x/2026-12-22-other"})
        home.mkdir()
        (home / ".gitconfig").write_text('[url "file://%s/git/"]\n\tinsteadOf = https://github.com/\n' % self.forge)
        tools = base / "path"
        tools.mkdir()
        (tools / "gh").write_text('#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, HERE / "forge_stub.py"))
        (tools / "gh").chmod(0o755)
        self.env = dict(os.environ, HOME=str(home), REGATTA_CONFIG=str(self.cfg), FORGE_STUB=str(self.forge),
                        PATH=str(tools) + os.pathsep + os.environ["PATH"], SHAKEDOWN_GITHUB_REPO=str(HERE / "forge_stub.py"),
                        REAL_GITHUB_REPO=str(self.ctl / "modules/wharf/bin/github-repo"))
        # Each case starts the core dozens of times: its bytecode is kept, under the suite's own folder.
        self.env["PYTHONPYCACHEPREFIX"] = str(T / "bytecode")
        for name in ("GH_TOKEN", "GITHUB_TOKEN", "CLAUDE_HOOK_NO_GITHUB", "PYTHONDONTWRITEBYTECODE"):
            self.env.pop(name, None)

    def key(self, name, text):
        path = self.cfg / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n")

    def world(self, **change):
        path = self.forge / "state.json"
        state = json.loads(path.read_text()) if path.exists() else {}
        path.write_text(json.dumps({**state, **change}))
        return {**state, **change}

    def enqueue(self, entry):
        """Production's queue ref, holding ENTRY alone."""
        bare, work = self.forge / "git/qz-prod/queue.git", self.forge / "work"
        shutil.rmtree(work, ignore_errors=True)
        shutil.rmtree(bare, ignore_errors=True)
        git("init", "-q", "--bare", str(bare))
        git("init", "-q", str(work))
        (work / "queue").mkdir()
        (work / "queue/one.json").write_text(json.dumps(entry))
        git("add", ".", cwd=work)
        git("commit", "-q", "-m", "queue", cwd=work)
        git("fetch", "-q", str(work), "HEAD:refs/regatta/queue", cwd=bare)

    def env_verb(self, *args, want=0, **env):
        r = subprocess.run([sys.executable, str(self.ctl / "modules/shakedown/bin/shakedown"), "env", *args,
                            "--state-dir", str(self.state)], env={**self.env, **env}, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, want, r.stdout + r.stderr)
        self.assertNotIn("org-tok", r.stdout + r.stderr)
        return r.stdout + r.stderr

    def build(self, *args, **kw):
        return self.env_verb("build", "--hosts", "0", *args, **kw)

    def built(self):
        cls = type(self)
        if cls.whole is None:
            self.build()
            cls.whole = cls.home / "whole"
            for name in ("st", "forge"):
                shutil.copytree(self.state.parent / name, cls.whole / name)
            return
        shutil.rmtree(self.forge)
        shutil.rmtree(self.state, ignore_errors=True)   # a refused build leaves its lock's folder
        for name in ("st", "forge"):
            shutil.copytree(cls.whole / name, self.state.parent / name)

    def held(self):
        return json.loads(self.ledger.read_text())

    def made(self):
        return sorted(s.split("/")[1] for s in self.world()["repos"] if s.startswith(ORG + "/"))

    def calls(self, start):
        path = self.forge / "calls"
        return [ln for ln in path.read_text().splitlines() if ln.startswith(start)] if path.exists() else []

    def head(self, name):
        return git("--git-dir=" + str(self.forge / "git" / ORG / (name + ".git")), "rev-parse", "main")

    def test_build_check_and_drop_the_whole_namespace(self):
        said = self.build()
        self.assertIn("twins proven: 12 of the 12", said)
        # github-repo's own warnings, each under its repository; it asks for none on the vault, whose main is written in place
        self.assertEqual([n for n in NAMES if "⚠ qz-env/%s: main protection refused" % n in said],
                         [n for n in NAMES if n != "vault"], said)
        self.assertNotIn("bin/repos", said)
        self.assertIn("host lists name nothing of it: read lighthouse/hosts, wharf/hosts", said)
        self.assertIn("refused on production's this checkout's origin: HTTP 404", said)   # under an insteadOf too
        led = self.held()
        self.assertEqual([led["phases"][p]["state"] for p in ("preflight", "namespace", "verdict")], ["ok", "made", "ok"])
        self.assertEqual({n: r["head"] for n, r in led["repos"].items()}, {n: self.head(n) for n in NAMES})
        self.assertEqual(self.head("regatta"), self.commit)
        # The render carries labels of its own; the controller's stay in the ledger (its word list holds them).
        self.assertEqual(led["logins"], {"qz-env-login-1": "acct-a", "qz-env-login-2": "acct-b"})
        self.assertTrue(all(r["private"] for s, r in self.world()["repos"].items()))
        again = self.build()   # everything stands: nothing is made twice
        self.assertIn("ok    1 namespace", again)
        self.assertEqual(len(self.calls("org POST orgs/")), 6)
        self.assertEqual(self.calls("controller POST") + self.calls("controller DELETE") + self.calls("controller PATCH"), [])
        self.assertIn("twins proven: 12 of the 12", self.env_verb("check", CLAUDE_UNATTENDED="1"))   # a read
        self.assertIn("would delete qz-env/regatta (made)", self.env_verb("drop", "--dry-run", CLAUDE_UNATTENDED="1"))
        self.assertEqual(self.made(), sorted(NAMES))
        self.key("shakedown/env-org", "qz-other")   # a drop reads the ledger, never today's key
        self.env_verb("drop")
        self.assertEqual(self.made(), [])
        self.assertFalse((self.state / "env").exists())
        kept = list((self.state / "env-ledgers").iterdir())
        self.assertEqual([r["state"] for r in json.loads(kept[0].read_text())["repos"].values()], ["dropped"] * 6)
        self.env_verb("drop", want=2)
        self.env_verb("check", want=2)

    def test_a_cut_build_resumes_and_makes_nothing_twice(self):
        self.world(fail_create="skiff")
        self.assertIn("FAIL  1 namespace", self.build(want=3))   # GitHub silent: 3, and the same line resumes
        self.assertEqual(self.made(), ["overlay", "regatta", "vault"])
        led = self.held()
        self.assertEqual((led["phases"]["namespace"]["state"], led["repos"]["skiff"]["state"]), ("FAIL", "making"))
        # Cut after GitHub made one and before the ledger learnt its id, once with its main pushed, once without.
        del led["repos"]["vault"]["id"], led["repos"]["overlay"]["id"]
        led["repos"]["vault"]["state"] = led["repos"]["overlay"]["state"] = "making"
        del led["repos"]["vault"]["settled"]   # and before github-repo's last steps
        self.ledger.write_text(json.dumps(led))
        git("--git-dir=" + str(self.forge / "git" / ORG / "overlay.git"), "update-ref", "-d", "refs/heads/main")
        heads = {n: r["head"] for n, r in led["repos"].items()}
        for name in ("vault", "skiff", "regatta"):   # a lost folder makes the same commit again, the mirror first
            shutil.rmtree(self.state / "env/repos" / name)
        said = self.build()
        self.assertIn("qz-env/vault: the pass that pushed it was cut before github-repo finished", said)
        self.assertEqual(said.count("was cut before"), 1)
        self.assertEqual(self.made(), sorted(NAMES))
        self.assertEqual(len(self.calls("org POST orgs/")), 7)   # six, and the refused one
        self.assertEqual({n: self.head(n) for n in heads}, heads)
        self.assertIn("another organization", self.with_key("shakedown/env-org", "qz-other", want=2))
        git("commit", "-q", "--allow-empty", "-m", "moved", cwd=self.ctl)
        self.addCleanup(git, "reset", "-q", "--hard", self.commit, cwd=self.ctl)
        self.build()   # main moved: a resume keeps the ledger's commit
        self.assertEqual(self.held()["commit"], self.commit)
        self.assertIn("leave --tree out", self.build("--tree", "HEAD", want=2))

    def with_key(self, name, text, **kw):
        old = (self.cfg / name).read_text().strip()
        self.key(name, text)
        try:
            return self.build(**kw)
        finally:
            self.key(name, old)

    def stranger(self, name, created_at="2020-01-01T00:00:00Z"):
        """A repository of that name, made by hand."""
        state = self.world()
        state["repos"][ORG + "/" + name] = dict(id=99, private=True, created_at=created_at)
        self.world(repos=state["repos"])
        git("init", "-q", "--bare", "-b", "main", str(self.forge / "git" / ORG / (name + ".git")))

    def test_a_repository_the_ledger_lacks_is_never_taken_nor_dropped(self):
        self.stranger("vault")
        self.assertIn("this ledger did not make it; nothing touched", self.build(want=1))
        self.assertEqual(self.made(), ["overlay", "regatta", "vault"])
        self.env_verb("drop")
        self.assertEqual(self.made(), ["vault"])
        self.world(repos={s: r for s, r in self.world()["repos"].items() if s != ORG + "/vault"})
        shutil.rmtree(self.forge / "git" / ORG / "vault.git")
        self.build()
        led = self.held()
        del led["repos"]["twin"]   # a ledger that lacks a repository
        led["repos"]["skiff"]["id"] = 7   # and one whose name another now holds
        self.ledger.write_text(json.dumps(led))
        self.assertIn("FAIL    repository qz-env/twin", self.env_verb("check", want=1))
        self.assertIn("qz-env/skiff is not the one the ledger made: left", self.env_verb("drop", want=1))
        self.assertEqual(self.made(), ["skiff", "twin"])
        self.assertTrue(self.ledger.exists())

    def test_a_refused_delete_is_owed_and_a_404_alone_proves_nothing(self):
        self.built()
        self.world(no_deletes=True)
        self.assertIn("owed  qz-env/regatta", self.env_verb("drop", want=3))
        self.assertEqual({r["state"] for r in self.held()["repos"].values()}, {"made"})
        self.world(no_deletes=False, repos={s: r for s, r in self.world()["repos"].items() if s.startswith("qz-prod/")})
        led = self.held()
        for word in ("made", "making", "dropping"):   # any of them may stand behind a token that reads nothing
            for row in led["repos"].values():
                row["state"] = "dropped"
            led["repos"]["vault"]["state"] = word
            self.ledger.write_text(json.dumps(led))
            self.assertIn("nothing else shows the token still reads", self.env_verb("drop", want=3))
            self.assertTrue(self.ledger.exists())
        led["hosts"] = ["qz-env-1"]
        self.ledger.write_text(json.dumps(led))
        self.assertIn("nothing touched", self.env_verb("drop", want=2))

    def test_a_drop_reads_each_delete_back_and_names_what_it_only_read_as_gone(self):
        self.built()
        self.world(delete_lies=ORG + "/vault")   # a delete answered 404 while it stands
        self.assertIn("owed  qz-env/vault: its delete answered HTTP 404 and it still reads", self.env_verb("drop", want=3))
        self.assertEqual((self.made(), self.held()["repos"]["vault"]["state"]), (["vault"], "made"))
        led = self.held()
        del led["repos"]["twin"]["state"]   # never made
        self.ledger.write_text(json.dumps(led))
        said = self.env_verb("drop", "--dry-run")
        self.assertEqual([ln.split()[2] for ln in said.splitlines() if "would delete" in ln], ["qz-env/vault"])
        led["repos"]["skiff"]["state"] = "made"   # deleted by hand, while the token still reads another
        self.ledger.write_text(json.dumps(led))
        self.world(delete_lies="")
        said = self.env_verb("drop")
        self.assertIn("gone  qz-env/skiff reads 404", said)
        self.assertIn("only read as gone: qz-env/skiff)", said)
        self.assertEqual(self.made(), [])

    def test_a_check_calls_what_it_could_not_read_blocked_never_red(self):
        self.built()
        self.world(silent=[ORG + "/overlay"])   # one unanswered read, and every row that rests on it
        said = self.env_verb("check", want=3)
        self.assertNotIn("FAIL", said)
        self.assertIn("overlay did not read", said)
        self.world(silent=[], blind=[ORG + "/" + n for n in NAMES])   # a token that lost the organization
        said = self.env_verb("check", want=3)
        self.assertNotIn("FAIL", said)
        self.assertIn("or the token no longer reads the organization", said)
        self.assertIn("or the token no longer reads the organization", self.build(want=3))
        self.world(blind=[ORG + "/twin"])   # one missing among readable ones is absent
        said = self.env_verb("check", want=1)
        self.assertIn("FAIL    repository qz-env/twin: absent", said)
        self.assertNotIn("holds no Administration", said)   # its own row says it
        self.world(blind=[])
        # The vault moved after the build: today's key says where, and the ledger still says what.
        kept = self.cfg / "regatta/secrets"
        (kept / "shakedown-env.env").rename(kept / "moved.env")
        self.key("shakedown/env-token-secret", "moved.env:GH_TOKEN")
        self.env_verb("check")

    def test_a_check_before_any_build_passed_preflight_prints_its_rows(self):
        kept = self.cfg / "regatta/secrets/shakedown-env.env"
        kept.rename(kept.with_name("away"))
        self.build(want=3)
        kept.with_name("away").rename(kept)
        self.assertIn("no build has passed preflight yet", self.env_verb("check", want=1))

    def test_a_token_in_its_places_key_is_refused_unprinted_and_kept_nowhere(self):
        word = "gh" + "p_qzqz"
        for typed in (word, "github" + "_pat_qzqz", "GH_TOKEN=" + word, "shakedown-env.env:" + word, "qzkey-Abc123"):
            self.key("shakedown/env-token-secret", typed)
            for args in (("build", "--hosts", "0"), ("check", "--owed", "--hosts", "0")):
                said = self.env_verb(*args, want=3)
                self.assertIn("shakedown/env-token-secret holds no place in the vault", said)
                self.assertNotIn(typed, said)
                self.assertNotIn(word, said)
        self.assertFalse(self.ledger.exists())
        self.key("shakedown/env-token-secret", "shakedown-env.env:GH_TOKEN")
        for typed, shown in (("qzkey_Abc123", "holds no place"), ("shakedown-env.env:qzkey_Abc123", "<its KEY>")):
            for key in ("env-space-secret", "env-project-secret"):   # the same for each, planned or read
                self.key("shakedown/" + key, typed)
                for args, want in ((("build", "--dry-run"), 0), (("check", "--owed"), 3)):
                    said = self.env_verb(*args, want=want)
                    self.assertNotIn("qzkey", said)
                    self.assertIn(shown, said)

    def test_the_hand_steps_read_as_rows_and_take_an_encoded_key(self):
        self.key("regatta/secrets/shakedown-env.env", "GH_TOKEN=org-tok\nPROJECT_KEY=eyJ0eXBlIjogIngifQ==")
        rows = json.loads(self.env_verb("check", "--owed", "--json", "--hosts", "2", want=3))
        self.assertEqual([r["n"] for r in rows], [1, 2, 3, 4, 5, 6])
        self.assertEqual((rows[3]["state"], rows[2]["state"]), ("ok", "owed"))
        self.assertIn("base64", rows[3]["what"])
        self.assertIn("--hosts goes with --owed", self.env_verb("check", "--hosts", "0", want=2))

    def test_a_push_never_leaves_by_the_logins_own_road(self):
        with mock.patch.dict(os.environ, GIT_SSH="x", GIT_SSH_COMMAND="ssh -i x"):
            self.assertEqual({"GIT_SSH", "GIT_SSH_COMMAND"} & set(B.Forge("t").env), set())
            self.assertIn("GIT_SSH_COMMAND", B.Forge().env)   # the controller's own side keeps its road
        conf = Path(self.env["HOME"]) / ".gitconfig"
        plain = conf.read_text()
        for rule in ("pushInsteadOf", "insteadOf"):
            conf.write_text((plain if rule == "pushInsteadOf" else "") + '[url "gh-work:"]\n\t%s = https://github.com/\n' % rule)
            self.assertIn("past the organization's token", self.build(want=3))
            self.assertNotIn("state", self.held()["repos"]["regatta"])
        address, word = "https://me:qzpat%sgithub.com/" % "@", "qzpat"   # each road may hold a credential: none is shown
        rc = conf.with_name(".netrc")
        for text, login, says in (('[url "%s"]\n\tinsteadOf = https://github.com/\n' % address, None, "insteadOf"),
                                  (plain + '[http "https://github.com/"]\n\textraHeader = X: %s\n' % word, None, "http.extraHeader"),
                                  (plain, "machine github.com login me password %s\n" % word, ".netrc"),
                                  (plain, "default login me password %s\n" % word, ".netrc"),
                                  (plain, "machine %s oddly\n" % word, ".netrc")):
            conf.write_text(text)
            if login:
                rc.write_text(login)
            said = self.build(want=3)
            self.assertIn(says, said)
            self.assertIn("past the organization's token", said)
            self.assertNotIn(word, said + self.ledger.read_text())
        self.assertEqual((self.made(), self.calls("org POST")), ([], []))

    def test_a_refused_create_claims_nothing_made_later(self):
        self.world(fail_create="overlay", fail_code=403)
        said = self.build(want=3)
        self.assertIn("owed  1 namespace", said)
        self.assertEqual({"state", "since"} & set(self.held()["repos"]["overlay"]), set())
        self.stranger("overlay", created_at=B.now())   # empty, and made by hand just after
        self.assertIn("this ledger did not make it; nothing touched", self.build(want=1))
        self.env_verb("drop")
        self.assertEqual(self.made(), ["overlay"])

    def test_a_relayed_warning_never_sends_its_reader_to_productions_tool(self):
        for said, kept in ((" x NOT set: y — then /a/m/bin/repos --github --apply", " x NOT set: y"),
                           (" policy not confirmed (a) — bin/repos --github --apply", " policy not confirmed (a)"),
                           (" update the core, then /a/m/bin/repos --github --apply", " update the core"),
                           (" main protection refused — the pre-push guard", " main protection refused — the pre-push guard")):
            self.assertEqual(B.ADVICE.sub("", said), kept)

    def test_a_render_that_is_refused_makes_nothing(self):
        (self.cfg / "helloworld/wordlist.txt").rename(self.cfg / "away")
        self.assertIn("FAIL  1 namespace the render", self.build(want=1))
        self.assertEqual((self.made(), self.calls("org POST")), ([], []))
        (self.cfg / "away").rename(self.cfg / "helloworld/wordlist.txt")
        self.key("shakedown/env-org", "qz-other")   # nothing was made, so another organization may be named
        self.assertIn("no organization of that name reads", self.build(want=3))

    def test_a_repository_with_commits_and_no_main_is_never_taken_as_empty(self):
        self.world(fail_create="vault")   # unanswered, so the claim stands
        self.build(want=3)
        self.stranger("vault", created_at=B.now())
        work = self.forge / "hand"
        git("init", "-q", "-b", "other", str(work))
        git("commit", "-q", "--allow-empty", "-m", "by hand", cwd=work)
        git("--git-dir=" + str(self.forge / "git" / ORG / "vault.git"), "fetch", "-q", str(work), "other:other")
        self.assertIn("this ledger did not make it; nothing touched", self.build(want=1))
        self.assertIn("qz-env/vault is not the one the ledger made: left", self.env_verb("drop", want=1))
        self.assertEqual(self.made(), ["vault"])

    def test_what_github_repo_refused_says_whether_to_resume(self):
        said = "github-repo: GitHub refused to create qz-env/vault (HTTP %d: None)"
        for lines, error, kept in (([said % 0], B.R.Transport, True), ([said % 429], B.R.Transport, True),
                                   ([said % 500], B.R.Transport, True), ([said % 401], B.Owed, False),
                                   ([said % 404], B.Red, False), ([said % 422], B.Red, True),
                                   (["github-repo: qz-env/vault exists, origin set, but the push failed: x", "y"], B.R.Transport, True),
                                   (["github-repo: GitHub refused to create qz-env/vault (HTTP 403: a secondary Rate limit)"],
                                    B.R.Transport, True),
                                   (["github-repo: this machine's GitHub token is missing, not qz: a repo"], B.R.Transport, True),
                                   (["github-repo: this machine's GitHub token is qz-b, not qz: a repo"], B.Red, True),
                                   (["github-repo: qz-env/vault already exists with content"], B.Red, True)):
            row = dict(state="making", since=1)
            with self.subTest(lines), self.assertRaises(error):
                B.Build.refused(SimpleNamespace(ledger=SimpleNamespace(save=lambda: None)), "vault", row, lines)
            self.assertEqual("state" in row and "since" in row, kept)

    def test_a_push_that_never_ends_is_resumed_not_red(self):
        real, stub = shutil.which("git"), self.state.parent / "path/git"
        stub.write_text('#!/bin/sh\ncase " $* " in *" push "*) exec sleep 60;; esac\nexec "%s" "$@"\n' % real)
        stub.chmod(0o755)
        self.assertIn("but the push failed: no end after 2 s", self.build(want=3, STUB_PUSH_S="2"))
        self.assertEqual(self.held()["repos"]["regatta"]["state"], "making")

    def test_an_empty_repository_is_ours_only_as_young_as_its_create(self):
        env = B.Environment(None, SimpleNamespace(data=dict(org=ORG)))
        since = 1800000000
        for after, ours in ((-B.CLOCK_SKEW_S - 60, False), (0, True), (B.PUSH_TIMEOUT_S, True), (14 * 86400, False)):
            stamp = B.dt.datetime.fromtimestamp(since + after, B.dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            found = dict(full_name=ORG + "/vault", id=9, created_at=stamp)
            self.assertEqual(env.ours(dict(name="vault", since=since, head="a"), found, None), ours, after)

    def test_a_relative_state_folder_is_the_same_folder(self):
        self.world(fail_create="overlay")   # far enough: regatta is made, pushed and read back
        r = subprocess.run([sys.executable, str(self.ctl / "modules/shakedown/bin/shakedown"), "env", "build", "--hosts", "0",
                            "--state-dir", "st"], env=self.env, cwd=self.state.parent, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=300)
        self.assertEqual((r.returncode, self.made()), (3, ["regatta"]), r.stdout + r.stderr)

    def test_a_registry_that_does_not_read_is_the_environments_drift(self):
        env = B.Environment(None, SimpleNamespace(data=dict(org=ORG)))
        for text in ("{", '{"x":1}', '{"repos":[]}', '{"repos":{"skiff":"x"}}', "[]", "\\"):
            content = B.base64.b64encode(text.encode()).decode()
            env.forge = SimpleNamespace(api=lambda path: (200, dict(content=content)))
            self.assertEqual(env.registry_twin(), (False, "repos.json does not read"), text)

    def test_a_host_is_named_bare_under_a_domain_or_as_a_builder_row(self):
        for text, hit in (("qz-env-1", True), ("qz-env-1:al", True), ("qz-env-1.tail.example", True), ("qz-env-1-codex:al", True),
                          ("qz-env-1-gpt", True), ("qz-env-10", False), ("qz-env-1-2", False), ("my-qz-env-1", False),
                          ("qz-env-1-codex2", False), ("QZ-env/skiff", True)):
            self.assertEqual(B.naming([text], ORG, "qz-env-1"), [text] if hit else [], text)

    def test_marked_callers_and_hosts_are_refused_and_a_dry_run_reaches_nothing(self):
        for marker in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED"):
            for verb in (("build", "--hosts", "0"), ("drop",)):
                self.assertIn(marker, self.env_verb(*verb, want=2, **{marker: "1"}))
        none = self.env_verb("build", "--hosts", "0", "--dry-run", CLAUDE_UNATTENDED="1")
        self.assertIn("phases: 3; minutes to a verdict, planned: 10", none)
        self.assertIn("later 6", none)
        two = self.env_verb("build", "--dry-run")
        self.assertIn("phases: 8; minutes to a verdict, planned: 40", two)
        self.assertRegex(two, r"a build, three roads and a drop +0\.47 USD")
        self.assertIn("shakedown/env-project, shakedown/env-controller, shakedown/env-space", two)
        self.env_verb("check", "--owed", "--hosts", "0")
        (self.cfg / "regatta/secrets/shakedown-env.env").unlink()
        self.assertIn("missing: shakedown/env-token-secret", self.env_verb("check", "--owed", "--hosts", "0", want=3))
        self.assertIn("owed  0 preflight", self.build(want=3))
        self.assertEqual(self.held()["phases"]["preflight"]["state"], "owed")
        self.assertEqual(self.calls(""), [])

    def test_a_bare_build_asks_for_hosts_and_makes_nothing_until_their_keys_are_set(self):
        self.assertIn("shakedown/env-project is unset", self.env_verb("build", want=3))
        self.assertEqual(self.made(), [])

    def test_the_fence_stops_a_build_before_it_makes_anything(self):
        self.world(wide=True)   # a token that reads production
        self.assertIn("it reads it", self.build(want=1))
        self.world(wide=False, limited=True)   # a rate limit is a 403 too, and no refusal
        self.assertIn("rate limit", self.build(want=3))
        self.world(limited=False)
        self.assertIn("names an owner production uses", self.with_key("shakedown/env-org", "qz-prod", want=2))
        rows = self.cfg / "wharf/repos.json"   # absent, then a link to nothing: an owner it alone names would pass
        kept = rows.read_text()
        rows.unlink()
        self.assertIn("production's registry does not read", self.build(want=3))
        rows.symlink_to(self.cfg / "nowhere")
        self.assertIn("production's registry does not read", self.build(want=3))
        rows.unlink()
        rows.write_text(kept)
        self.key("wharf-runs/queue-repo", "qz-prod/typo")   # nobody reads it, so its 404 proves nothing
        self.assertIn("proves nothing", self.build(want=3))
        self.assertEqual(self.made(), [])
        self.assertEqual(self.calls("org POST"), [])

    def test_the_fence_says_which_production_repository_it_did_not_ask_about(self):
        self.addCleanup(git, "remote", "set-url", "origin", "https://github.com/qz-prod/framework.git", cwd=self.ctl)
        git("remote", "set-url", "origin", "gh-work:qz-prod/framework", cwd=self.ctl)
        self.assertIn("production's this checkout's origin does not say which repository", self.build(want=2))
        self.assertEqual(self.calls(""), [])
        git("remote", "set-url", "origin", "ssh://ssh.github.com:443/qz-prod/framework.git", cwd=self.ctl)
        self.built()
        self.key("helm/logbook-repo", "gh-work:qz-prod/queue")
        said = self.env_verb("check", want=3)
        self.assertIn("refused on production's helm/logbook-repo: its address is not one of github.com's", said)
        self.assertIn("refused on production's this checkout's origin: HTTP 404", said)
        away = self.cfg / "helm/logbook-repo"
        away.unlink()
        away.symlink_to(self.cfg / "nowhere")   # one that does not read is a blocked row, and the rest are printed
        said = self.env_verb("check", want=3)
        self.assertRegex(said, r"blocked fence +the token is refused on production's helm/logbook-repo")
        self.assertIn("twins proven: 12 of the 12", said)
        self.assertIn("no repository touched", self.build(want=2))
        away.unlink()
        self.key("helm/logbook-repo", "qz-prod/queue")
        repos = self.world()["repos"]
        repos["qz-prod/framework"]["private"] = False   # a public checkout has nothing to refuse
        self.world(repos=repos)
        self.assertNotIn("this checkout's origin", self.env_verb("check"))
        repos["qz-prod/queue"]["private"] = False
        self.world(repos=repos)
        self.assertIn("so nothing was proven", self.env_verb("check", want=3))

    def test_check_reads_production_and_the_twins_from_the_ground(self):
        self.built()
        self.enqueue({"repo": "skiff", "github": ORG + "/skiff"})
        self.key("lighthouse/hosts", "qz-host-1\nqz-env-1")
        said = self.env_verb("check", want=1)
        self.assertIn("FAIL    fence      production's queue names nothing of it: qz-env/skiff", said)
        self.assertIn("lighthouse/hosts: qz-env-1", said)
        for name in ("lighthouse/hosts", "wharf/hosts"):
            (self.cfg / name).unlink()
        self.assertIn("no host list is set, so nothing was read", self.env_verb("check", want=1))
        self.key("wharf/repos.json", "{")
        work = self.forge / "edit"
        git("clone", "-q", str(self.forge / "git" / ORG / "overlay.git"), str(work))
        (work / "tenants.json").unlink()
        rows = json.loads((work / "repos.json").read_text())
        rows["repos"]["skiff"]["github"] = "qz-prod/framework"
        (work / "repos.json").write_text(json.dumps(rows))
        git("commit", "-qam", "drift", cwd=work)
        git("--git-dir=" + str(self.forge / "git" / ORG / "overlay.git"), "fetch", "-q", str(work), "main:main")
        r = subprocess.run([sys.executable, str(self.ctl / "modules/shakedown/bin/shakedown"), "env", "check", "--json",
                            "--state-dir", str(self.state)], env=self.env, capture_output=True, text=True, timeout=300)
        got = {x["what"]: (x["verdict"], x["got"]) for x in json.loads(r.stdout)}
        self.assertEqual(got["tenants and week budgets"], ("red", "absent: tenants.json"))
        self.assertEqual(got["the registry of repositories and scopes"], ("red", "names qz-prod/framework"))
        self.assertEqual(got["production's registry names nothing of it"][0], "blocked")
        self.assertEqual((r.returncode, got["the tree"][0]), (1, "green"))

    def test_a_phase_the_disk_stops_is_in_the_ledger_and_the_owners_git_hooks_never_run(self):
        hooks = self.state.parent / "hooks"
        hooks.mkdir()
        for name in ("pre-commit", "pre-push"):
            (hooks / name).write_text("#!/bin/sh\nexit 1\n")
            (hooks / name).chmod(0o755)
        with open(Path(self.env["HOME"]) / ".gitconfig", "a") as f:
            f.write("[core]\n\thooksPath = %s\n" % hooks)
        (self.state / "env").mkdir(parents=True)
        (self.state / "env/render").write_text("")   # a file where the render's folder goes
        self.build(want=3)
        self.assertEqual(self.held()["phases"]["namespace"]["state"], "FAIL")
        self.assertEqual(self.made(), [])
        (self.state / "env/render").unlink()
        self.build()

    def test_two_builds_never_share_a_ledger(self):
        self.state.mkdir()
        with B.locked(self.state):
            self.assertIn("another env build, env drop or run --target env is running", self.build(want=2))
        self.assertFalse((self.state / "env").exists())

    def test_the_twins_are_the_surface_maps(self):
        path = ROOT / "docs/test-env-environment-2026-12-05/fixtures/surfaces-map.csv"
        if not path.exists():
            self.skipTest("private surface map is absent on the twin")
        with path.open() as stream:
            rows = [r for r in csv.DictReader(stream) if r["group"] != "bridge" and r["made in phase"]]
        mine = {r["production's surface"] for r in rows if r["from step"] in ("S19", "S20", "S21")}
        self.built()
        said = self.env_verb("check", "--json")
        proven = {x["what"] for x in json.loads(said) if x["group"] == "twin" and x["verdict"] == "green"}
        self.assertEqual((proven, len(mine)), (mine, 12))


def load_tests(loader, _suite, _pattern):
    names = loader.getTestCaseNames(LedgerTests)
    return unittest.TestSuite(LedgerTests(n) for i, n in enumerate(names) if i % PARTS_RUN == PART - 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
