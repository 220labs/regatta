"""gh_policy, the gh gate's verb and flag table and its `gh api` as a request
(docs/vendor-github-parity-redo-2026-12-21.md, S1 and S2).

Pure cases: words and a context in, a verdict out. The snapshot is held to gh's reference where the gh on PATH is the
snapshot's version; a newer gh's differences print as a note, never a failure. Nothing here writes outside its own
temp folder or reaches a network."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[1] / "hooks"
sys.path.insert(0, str(HOOKS))
CONFIG = tempfile.mkdtemp(prefix="gh-policy-config-")   # checkpoint loads the core, which reads the caller's otherwise
unittest.addModuleCleanup(shutil.rmtree, CONFIG, True)
os.environ["REGATTA_CONFIG"] = CONFIG
import checkpoint  # noqa: E402
import gh_policy as g  # noqa: E402
import run_gh  # noqa: E402

VERBS, ALIASES = g.load()
# a run in its own repository o/r, on its branch, its pull request #7, no confidential scope outside it
OWN = g.Context(unattended=True, fenced=False, own_repo="o/r", repo="o/r", branch="claude/x/run", own_pr=7)
ELSEWHERE = OWN._replace(repo="o/other")
ATTENDED = g.Context(unattended=False, fenced=False)
OWN_REFUSAL = "the run's own pull request"


def p(text):
    return tuple(text.split())


class Snapshot(unittest.TestCase):
    def test_counts_and_kinds(self):
        self.assertEqual(len(VERBS), 208)   # `codespace ports` runs on its own
        self.assertEqual(len(ALIASES), 59)   # `co` is gh's config alias, never a row
        kinds = {kd for flags in VERBS.values() for _, kd in flags.values()}
        self.assertEqual(kinds, {"b", "v", "f", "o"})
        self.assertEqual(VERBS[p("browse")]["commit"], ("c", "o"))
        self.assertEqual(VERBS[p("pr create")]["body-file"], ("F", "f"))
        for path in ("pr view", "issue view", "run view", "release list", "label list", "repo deploy-key list",
                     "browse", "repo read-file", "repo rename", "agent-task view", "codespace ports forward"):
            self.assertEqual(VERBS[p(path)]["repo"], ("R", "v"), path)   # the group's flag, inherited
        self.assertTrue(all(flags["help"] == ("", "b") for flags in VERBS.values()))
        self.assertIn("json", VERBS[p("codespace ports")])
        self.assertNotIn("json", VERBS[p("codespace ports forward")])   # the group's own output flag
        self.assertNotIn(p("codespace"), VERBS)

    def test_every_alias_reaches_a_verb_or_group(self):
        known = set(VERBS) | {v[:k] for v in VERBS for k in range(1, len(v))}
        for a, target in ALIASES.items():
            self.assertIn(target, known, a)
        self.assertEqual(g.expand(p("cs ls"), ALIASES), p("codespace list"))
        self.assertEqual(g.expand(p("co"), ALIASES), p("co"))
        self.assertEqual(g.expand(p("extensions uninstall"), ALIASES), p("extension remove"))

    def test_every_row_names_a_verb_or_group(self):
        known = set(VERBS) | {v[:k] for v in VERBS for k in range(1, len(v))}
        for name, col in (("READS", g.READS), ("UNATTENDED", g.UNATTENDED), ("ALWAYS", g.ALWAYS),
                          ("WIDE", g.WIDE), ("REMOTE_SAFE", g.REMOTE_SAFE), ("BRAKE", g.BRAKE),
                          ("HOST_ONLY", g.HOST_ONLY), ("UNATTENDED_FLAGS", g.UNATTENDED_FLAGS),
                          ("ALWAYS_FLAGS", g.ALWAYS_FLAGS)):
            stale = sorted(" ".join(x) for x in col if x not in known)
            self.assertEqual(stale, [], name)
        self.assertTrue(set(g.BRAKE) <= set(VERBS))
        for path, (flags, _) in (*g.UNATTENDED_FLAGS.items(), *g.ALWAYS_FLAGS.items()):
            self.assertEqual([f for f in flags if f not in VERBS[path]], [], path)
        every = {f for flags in VERBS.values() for f in flags}
        self.assertEqual(sorted(g.LOCAL_FLAGS - every), [])

    def test_regenerated_from_the_gh_on_path(self):
        gh = shutil.which("gh")
        if not gh:
            print("  note: no gh on PATH: the snapshot is not compared with gh's reference")
            return
        version = subprocess.run([gh, "version"], capture_output=True, text=True, timeout=60,
                                 stdin=subprocess.DEVNULL).stdout.split()[2]
        text = g.snapshot(g.reference(gh), version)   # under a scratch config: the host's aliases stay out
        if version == "2.108.0":
            self.assertEqual(text, Path(g.SNAPSHOT).read_text(encoding="utf-8"))
            return
        with tempfile.TemporaryDirectory() as t:
            Path(t, "s.tsv").write_text(text, encoding="utf-8")
            verbs, aliases = g.load(str(Path(t, "s.tsv")))
        new = sorted(" ".join(v) for v in set(verbs) - set(VERBS))
        gone = sorted(" ".join(v) for v in set(VERBS) - set(verbs))
        flags = sorted(" ".join(v) for v in set(verbs) & set(VERBS) if verbs[v] != VERBS[v])
        if new or gone or flags or aliases != ALIASES:
            print(f"  note: gh {version} differs from the snapshot (2.108.0): new {new}, gone {gone}, "
                  f"flags changed on {flags}; regenerate gh_reference.tsv and look over the rows")

    def test_unreadable_snapshot_refuses(self):
        with tempfile.TemporaryDirectory() as t:
            for body in ("verb\tpr view\n", "", "nonsense\tx\ty\n", "verb\tpr view\tjson\n",
                         "verb\tpr view\tdraft,d,\n"):
                Path(t, "s.tsv").write_text(body, encoding="utf-8")
                old, g.SNAPSHOT, g._TABLE = g.SNAPSHOT, str(Path(t, "s.tsv")), None
                try:
                    v = g.judge(["pr", "view"], ATTENDED)
                finally:
                    g.SNAPSHOT, g._TABLE = old, None
                self.assertIsNone(v.words, body)
                self.assertIn("does not read", v.why)


class FileWords(unittest.TestCase):
    def test_the_names_of_files_only_read(self):
        for text, want in (("pr create -F b.md -t x", ["b.md"]), ("pr create --body-file=b.md", ["b.md"]),
                           ("pr create -dFb.md", []), ("pr create -F -", []), ("pr create -b b.md", []),
                           ("release create v1 a.zip#A b.zip", ["a.zip", "b.zip"]), ("release create v1", []),
                           ("api x -F a=@f -f b=@g -F c=d", ["f"]), ("api x --input in.json", ["in.json"]),
                           ("workflow run x -F a=@f", ["f"]), ("run download 5 -D out", []), ("release upload v1 a", []),
                           ("pr create -T t.md", ["t.md"]), ("pr list --json number -t {{.}}", []),
                           ("issue create --template Bug", []), ("no-such-verb x", [])):
            words = text.split()
            self.assertEqual([words[i][a:b] for i, a, b in g.file_words(words)], want, text)


class EveryVerbAndFlag(unittest.TestCase):
    def test_every_verb_has_a_verdict_attended(self):
        refused = {p("api"), p("repo create"), p("repo fork")}
        for path in VERBS:
            v = g.judge(list(path), ATTENDED)
            self.assertEqual(v.words is None, path in refused, (path, v.why))

    def test_every_flag_reads_in_each_spelling(self):
        for path, flags in VERBS.items():
            for long, (short, kind) in flags.items():
                val = [] if kind in "bo" else ["x"]
                forms = [[f"--{long}", *val]] + ([[f"-{short}", *val]] if short else [])
                if kind in "vfo":
                    forms.append([f"--{long}=x"])
                for form in forms:
                    got = g.read(form, flags)
                    self.assertIsInstance(got, tuple, (path, form, got))
                    self.assertEqual(got[1], [], (path, form))
                if kind == "b":
                    self.assertIsInstance(g.read([f"--{long}=true"], flags), str, (path, long))

    def test_reader_refusals(self):
        flags = VERBS[p("pr comment")]
        for words, why in ((["-bx"], "cluster"), (["-b=x"], "cluster"), (["-Rb", "o/r"], "cluster"),
                           (["--body"], "no value"), (["--nope"], "not a flag"), (["-Z"], "not a flag"),
                           (["--edit-last=false"], "bool"), (["-b", "x", "--body", "y"], "twice"),
                           (["--body=x", "-b", "y"], "twice"), (["--=x"], "not a flag")):
            self.assertIn(why, g.read(words, flags), words)
        for words in (["secret", "set", "X", "-bhunter2"], ["pr", "comment", "5", "-bone\ntwo"], ["a\nb"],
                      ["pr", "comment", "--no\npe"], ["pr", "comment", "-\nx"], ["secret", "-bhunter2", "set", "X"],
                      ["secret", "--body=hunter2", "set", "X"], ["deploy", "--token=hunter2"], ["pr", "-bhunter2"],
                      ["secret", "set", "X", "--bodyhunter2"], ["secret", "set", "X", "--body hunter2"],
                      ["pr", "comment", "5", "--hunter2"], ["pr", "comment", "5", "--Body=hunter2"]):
            why = g.judge(words, ATTENDED).why
            self.assertIn("refused", why)
            for leak in ("hunter2", "two", "\n"):   # one line, and no value a shell expanded
                self.assertNotIn(leak, why, words)
        self.assertEqual(g.read(["-b", "-R", "--", "-1"], flags), ({"body": "-R"}, ["-1"]))
        self.assertEqual(g.read(["-", "5"], flags), ({}, ["-", "5"]))


class Unattended(unittest.TestCase):
    # main's pre-D1-B run_gh.DENIED list (S1: every path here is either in KEPT or opened by D1 B)
    MAIN_DENIED = (
        ("pr", "merge"), ("pr", "ready"), ("pr", "close"), ("pr", "reopen"), ("pr", "review"),
        ("pr", "update-branch"), ("pr", "lock"), ("pr", "unlock"), ("pr", "revert"),
        ("pr", "create"), ("pr", "new"), ("pr", "edit"), ("pr", "comment"),
        ("run", "rerun"), ("run", "cancel"), ("run", "delete"), ("run", "download"),
        ("repo",), ("release",), ("secret",), ("variable",), ("workflow",), ("label",), ("cache",), ("project",),
        ("codespace",), ("cs",), ("gist",), ("browse",), ("agent-task",), ("agent-tasks",), ("agent",), ("agents",),
        ("skill",), ("skills",), ("discussion",), ("event",), ("copilot",), ("preview",),
        ("pr", "checkout"), ("pr", "co"), ("co",),
        ("auth",), ("alias",), ("extension",), ("extensions",), ("ext",), ("config",), ("ssh-key",), ("gpg-key",),
    )
    # what D1 B keeps from main's DENIED (and the verbs the table refuses on every road); the rest it opened
    KEPT = ("pr merge", "pr ready", "pr update-branch", "repo create", "repo delete", "repo fork", "auth", "alias",
            "extension", "config", "ssh-key", "gpg-key", "browse", "codespace code", "codespace jupyter",
            "codespace ssh", "codespace cp", "codespace logs", "codespace ports", "codespace ports forward", "copilot",
            "skill")

    def refused(self, path):
        kept = {p(x) for x in self.KEPT}   # `codespace ports` is a verb too: its row is its own alone
        return any(path[:k] in kept and (k == len(path) or path[:k] not in VERBS) for k in range(1, len(path) + 1))

    def test_mains_denied_paths(self):
        seen = 0
        for denied in self.MAIN_DENIED:
            target = g.expand(denied, ALIASES)
            under = [v for v in VERBS if v[:len(target)] == target]
            if not under:   # `co`, gh's config alias: no verb of the table, refused as unknown
                self.assertIsNone(g.judge(list(denied), ATTENDED).words, denied)
                continue
            for path in under:
                seen += 1
                v = g.judge(list(path), ELSEWHERE)
                self.assertEqual(v.words is None, self.refused(path), (denied, path, v.why))
                if v.words is None:
                    self.assertIn("refused", v.why)
        self.assertGreater(seen, 100)

    def test_attended_passes_what_unattended_refuses(self):
        for words in (["pr", "merge", "5"], ["auth", "status"], ["extension", "install", "o/x"], ["browse"],
                      ["pr", "edit"], ["pr", "view", "--web"], ["issue", "create", "-w"], ["cs", "jupyter"],
                      ["browse", "-R", "o/r"], ["label", "delete", "hold", "--yes"]):
            self.assertIsNone(g.judge(words, OWN).words, words)
            self.assertEqual(g.judge(words, ATTENDED._replace(own_repo="o/r", repo="o/r", own_pr=7)).words, words)

    def test_flags_that_publish_or_move_a_branch(self):
        for words in (["release", "delete", "v1", "--cleanup-tag", "-y"], ["codespace", "logs", "-c", "x"],
                      ["cs", "ports", "-c", "x"]):
            self.assertIn("unattended", g.judge(words, OWN).why, words)
            self.assertEqual(g.judge(words, ATTENDED).words, words)
        for words in (["release", "delete", "v1", "-y"], ["cs", "ports", "visibility", "80:public", "-c", "x"]):
            self.assertEqual(g.judge(words, OWN).words, words)
        for words in (["repo", "edit", "o/r", "--visibility", "public", "--accept-visibility-change-consequences"],
                      ["repo", "edit", "--default-branch=x"], ["repo", "sync", "o/r"],
                      ["repo", "sync", "o/r", "--source", "o/x", "-b", "main", "--force"], ["repo", "sync", "--force"]):
            for ctx in (OWN, ELSEWHERE):
                self.assertIn("unattended", g.judge(words, ctx).why, words)
            self.assertEqual(g.judge(words, ATTENDED).words, words)
        for words in (["repo", "edit", "-d", "x"], ["pr", "close", "5"], ["repo", "sync"]):
            self.assertEqual(g.judge(words, OWN).words, words)

    def test_no_caller_deletes_a_pull_requests_branch(self):
        for verb in ("close", "merge"):
            for flag in ("-d", "--delete-branch"):
                for words in (["pr", verb, "5", flag], ["pr", verb, flag, "5", "-R", "o/r"]):
                    v = g.judge(words, ATTENDED)
                    self.assertIsNone(v.words, words)
                    self.assertIn("without -d or --delete-branch", v.why, words)
                    for ctx in (OWN, ELSEWHERE):
                        self.assertIsNone(g.judge(words, ctx).words, words)
            self.assertEqual(g.judge(["pr", verb, "5"], ATTENDED).words, ["pr", verb, "5"])
        self.assertEqual(g.judge(["pr", "close", "5", "-c", "-d"], ATTENDED).words, ["pr", "close", "5", "-c", "-d"])

    def test_checkpoints_value_flags_are_the_tables(self):
        rows = [(name, short) for path in ("pr close", "pr merge") for name, (short, kind) in VERBS[p(path)].items() if kind in "vf"]
        self.assertEqual(set(checkpoint.GH_VALUE_SHORT), {short for _, short in rows if short})
        self.assertEqual(checkpoint.GH_VALUE_LONG, {"--" + name for name, _ in rows})

    def test_a_verb_that_is_a_group_takes_no_argument(self):
        self.assertIn("a verb under it", g.judge(["cs", "ports", "-c", "x", "visibility", "80:public"], ATTENDED).why)
        self.assertTrue(g.judge(["cs", "ports", "visibility", "80:public", "-c", "x"], ATTENDED).write)

    def test_unknown_verbs_and_flags_first(self):
        for words in (["my-alias"], ["pr", "lst"], ["repo", "autolink", "lst"], ["-R", "o/r", "pr", "view"],
                      ["pr", "-R", "o/r", "view"], ["--version"], [], ["co-pilot"], ["pr"],
                      ["-X", "DELETE", "api", "repos/o/r"], ["api"], ["co", "7"]):
            v = g.judge(words, ATTENDED)
            self.assertIsNone(v.words, words)
            self.assertIn("refused", v.why)

    def test_writes_and_reads(self):
        for words, write in ((["pr", "view"], False), (["pr", "ls"], False), (["run", "rerun", "5"], True),
                             (["issue", "develop", "3"], True), (["issue", "develop", "--list", "3"], False),
                             (["label", "create", "x"], True), (["cs", "ls"], False),
                             # the host's own state, under the host's login
                             (["auth", "login"], False), (["config", "set", "a", "b"], False),
                             (["extension", "install", "o/x"], False), (["extension", "exec", "x"], True),
                             (["codespace", "ssh", "-c", "x"], False),
                             (["codespace", "logs", "-c", "x"], False), (["codespace", "ports", "-c", "x"], False),
                             (["codespace", "create"], True), (["ssh-key", "add", "k"], True),
                             (["repo", "sync"], False), (["repo", "sync", "o/r"], True)):
            self.assertEqual(g.judge(words, ATTENDED).write, write, words)

    def test_wide_under_a_fence_and_local_remote_only(self):
        fenced = ATTENDED._replace(fenced=True)
        for words in (["search", "code", "x"], ["status"], ["repo", "list"], ["gist", "list"], ["cs", "ls"],
                      ["event", "listen", "--subscription", "5"], ["extension", "search", "x"],
                      ["extension", "browse"], ["event", "subscription", "list"], ["skill", "search", "x"],
                      ["copilot", "--", "-p", "x"], ["extension", "exec", "x"]):
            self.assertIsNone(g.judge(words, fenced).words, words)
            self.assertIsNotNone(g.judge(words, ATTENDED).words, words)
        self.assertEqual(g.Context().fenced, True)   # no record: the strictest
        remote = ATTENDED._replace(remote_only=True)
        for words in (["pr", "checkout", "5"], ["repo", "clone", "o/r"], ["run", "download", "5"],
                      ["pr", "view", "--web"], ["pr", "create", "--body-file", "b.md"],
                      ["release", "download", "-D", "d"], ["pr", "close", "5", "--delete-branch"],
                      ["release", "verify-asset", "/x"], ["workflow", "run", "x", "-F", "a=@/x"],
                      ["release", "create", "v1", "./x"], ["release", "new", "--", "v1", "./x"], ["pr", "create", "-f"],
                      ["pr", "create", "--fill-first"], ["pr", "create", "--fill-verbose"],
                      ["release", "create", "v1", "--notes-from-tag"], ["release", "delete", "v1", "--cleanup-tag"]):
            self.assertIsNone(g.judge(words, remote).words, words)
        self.assertIsNone(g.judge(["issue", "create", "--recover", "x.json"], remote).words)
        for words in (["workflow", "run", "x", "-F", "a=b@c"], ["workflow", "run", "x", "-f", "a=@b"],
                      ["pr", "view", "5"], ["issue", "comment", "3", "-b", "x"], ["repo", "read-file", "a"],
                      ["issue", "view", "3", "-R", "o/r"], ["run", "view", "-R", "o/r"],
                      ["release", "create", "v1", "-n", "x"],
                      ["release", "list", "-R", "o/r"], ["repo", "read-dir", "docs", "-R", "o/r"]):
            self.assertEqual(g.judge(words, remote).words, words)
        near = remote._replace(files=frozenset(("b.md", "c.md")))   # the names the gate read under the run's folder
        for words in (["pr", "create", "-F", "b.md"], ["issue", "comment", "3", "--body-file=b.md"],
                      ["release", "create", "v1", "b.md#x", "c.md"], ["release", "create", "v1", "-F", "b.md"],
                      ["workflow", "run", "x", "-F", "a=@b.md"], ["issue", "create", "-F", "-"]):
            self.assertEqual(g.judge(words, near).words, words)
        for words in (["pr", "create", "-F", "d.md"], ["release", "create", "v1", "b.md", "d.md"],
                      ["workflow", "run", "x", "-F", "a=@d.md"], ["release", "upload", "v1", "b.md"],
                      ["issue", "create", "--recover", "b.md"], ["run", "download", "5", "-D", "b.md"]):
            self.assertIsNone(g.judge(words, near).words, words)
        for words in (["repo", "rename", "-R", "o/r", "x"], ["codespace", "ports", "-c", "x"]):
            self.assertEqual(g.judge(words, ATTENDED).words, words)


class Brake(unittest.TestCase):
    def test_pr_create_is_a_draft_in_the_own_repository(self):
        self.assertEqual(g.judge(["pr", "create", "-t", "x"], OWN).words, ["pr", "create", "--draft", "-t", "x"])
        self.assertEqual(g.judge(["pr", "new", "-f"], OWN).words, ["pr", "new", "--draft", "-f"])
        for words in (["pr", "create", "-d"], ["pr", "create", "--draft", "-t", "x"]):
            self.assertEqual(g.judge(words, OWN).words, words)
        self.assertIsNone(g.judge(["pr", "create", "--draft=false"], OWN).words)
        self.assertIsNone(g.judge(["pr", "create", "-dt", "x"], OWN).words)
        for ctx in (ELSEWHERE, ATTENDED._replace(own_repo="o/r", repo="o/r")):
            self.assertEqual(g.judge(["pr", "create", "-t", "x"], ctx).words, ["pr", "create", "-t", "x"])
        self.assertEqual(g.judge(["pr", "create", "-R", "o/other"], OWN).words, ["pr", "create", "-R", "o/other"])
        self.assertEqual(g.judge(["pr", "create", "-R", "O/R"], OWN).words, ["pr", "create", "--draft", "-R", "O/R"])
        self.assertEqual(g.judge(["pr", "create"], g.Context()).words, ["pr", "create", "--draft"])
        self.assertEqual(g.judge(["pr", "revert", "5", "-t", "x"], OWN).words,
                         ["pr", "revert", "--draft", "5", "-t", "x"])
        self.assertEqual(g.judge(["pr", "revert", "5", "-d"], OWN).words, ["pr", "revert", "5", "-d"])
        url = ["pr", "revert", "https://github.com/o/r/pull/5"]   # gh opens it in the reverted one's repository
        slash = ["pr", "revert", "https:/o/r/pull/5", "-R", "o/other"]
        for words, ctx in ((url + ["-R", "o/other"], OWN), (url, ELSEWHERE), (slash, OWN)):
            self.assertEqual(g.judge(words, ctx).words[2], "--draft", words)
        self.assertEqual(g.judge(["pr", "revert", "https://github.com/o/x/pull/5"], ELSEWHERE).words[2],
                         "https://github.com/o/x/pull/5")

    def test_the_hold_labels(self):
        for words in (["label", "delete", "hold", "--yes"], ["label", "edit", "hold", "--name", "x"],
                      ["label", "edit", "Lander-Hold", "-d", "x"]):
            self.assertIn("automerge.yml", g.judge(words, OWN).why, words)
        for words in (["label", "delete", "stale", "--yes"], ["label", "delete", "hold", "-R", "o/other"],
                      ["pr", "edit", "5", "--remove-label", "stale,on hold"],
                      ["pr", "edit", "5", "--remove-label", "hold", "-R", "o/other"],
                      ["pr", "edit", "https://github.com/o/other/pull/5", "--remove-label", "hold"],
                      ["issue", "edit", "https://github.com/o/other/issues/5", "--remove-label", "hold"]):
            self.assertEqual(g.judge(words, OWN).words, words)
        url = "https://github.com/o/r/pull/5"
        for words in (["pr", "edit", "5", "--remove-label", "hold"], ["issue", "edit", "5", "--remove-label=x, Hold"],
                      ["pr", "edit", "5", "--remove-label", '"lander-hold"'],
                      ["pr", "edit", url, "--remove-label", "hold", "-R", "o/other"]):
            self.assertIn("automerge.yml", g.judge(words, OWN).why, words)
        self.assertIsNone(g.judge(["pr", "edit", url, "--remove-label", "hold"], OWN._replace(own_repo="")).words)

    def test_the_own_pull_request_is_refused(self):
        own = (["pr", "edit"], ["pr", "edit", "7"], ["pr", "edit", "#7", "-t", "x"], ["pr", "comment", "-b", "5", "7"],
               ["pr", "comment", "--body", "5", "7"], ["pr", "comment", "--body=5", "--", "7"],
               ["pr", "comment", "-b", "x", "claude/x/run"], ["pr", "close", "o:claude/x/run"],
               ["pr", "reopen", "https://github.com/o/r/pull/7"], ["pr", "review", "-a"],
               ["issue", "comment", "7", "-b", "x"],
               ["issue", "comment", "https://github.com/o/r/issues/7/", "-b", "x"],
               ["pr", "comment", "-R", "o/r", "7", "-b", "x"], ["pr", "comment", "-R", "github.com/o/r", "7"],
               ["pr", "lock", "7"], ["pr", "comment", "-b", "x", "--", "7", "5"], ["pr", "comment", "+7", "-b", "x"],
               ["issue", "comment", "#+7", "-b", "x"], ["pr", "edit", "007"], ["issue", "edit", "5", "7", "-t", "x"],
               ["pr", "comment", "-b", "x", "--", "5", "7"], ["pr", "comment", "HTTPS://github.com/o/r/pull/7"],
               ["pr", "comment", "https://github.com/o/r/pull/7.diff", "-b", "x"],
               ["pr", "comment", "https://github.com/O/R/pull/7", "-R", "o/other", "-b", "x"],
               ["pr", "comment", "https://github.com/o/r/pull/%37"],
               ["pr", "comment", "https://github.com/%6F/r/pull/7"],
               ["pr", "comment", "https://github.com/o%2Fr/pull/7"],
               ["pr", "comment", "https://github.com/o/r/pul%6c/7"],
               ["issue", "comment", "https://github.com/o/r/issues/%37"],
               ["pr", "comment", "https://github.com/o/r/pull/7\u0667"],
               ["pr", "comment", "ftp://x/o/r/pull/9"], ["pr", "edit", "claude%2Fx"],
               ["pr", "comment", "", "-b", "x"], ["pr", "close", ""], ["pr", "comment", "7", "-R", "o/r.git"],
               ["pr", "comment", "https:/o/r/pull/7", "-R", "o/other"], ["issue", "edit", "HTTPS:/o/r/issues/7"],
               # gh takes every number of `issue edit` to the URL's repository, over -R
               ["issue", "edit", "https://github.com/o/r/issues/5", "7", "-R", "o/other", "-b", "x"],
               ["issue", "edit", "7", "https://github.com/o/r/issues/5", "-R", "o/other", "-b", "x"],
               ["issue", "edit", "7", "https://github.com/o/r/x", "-R", "o/other", "-b", "x"])
        for words in own:
            v = g.judge(words, OWN)
            self.assertIsNone(v.words, words)
            self.assertIn(OWN_REFUSAL, v.why, words)

    def test_another_target_passes(self):
        other = (["pr", "comment", "-b", "7", "5"], ["pr", "comment", "5", "--body=7"], ["pr", "edit", "8", "-t", "7"],
                 ["pr", "close", "claude/x/other"], ["pr", "reopen", "https://github.com/o/r/pull/70"],
                 ["pr", "comment", "https://github.com/o/other/pull/7", "-b", "x"],
                 ["issue", "comment", "3", "-b", "7"],
                 ["pr", "comment", "7", "-R", "o/other", "-b", "x"], ["pr", "edit", "-R", "x/y"],
                 ["pr", "comment", "+70", "-b", "x"], ["pr", "comment", "https://github.com/o/r/pull/70/files"],
                 ["issue", "edit", "https://github.com/o/other/issues/5", "7", "-t", "x"],
                 ["issue", "edit", "https://github.com/o/other/issues/5", "6", "--remove-label", "hold"])
        for words in other:
            self.assertEqual(g.judge(words, OWN).words, words, g.judge(words, OWN).why)

    def test_a_url_names_its_own_repository(self):
        for ctx in (ELSEWHERE, OWN._replace(own_repo="")):
            self.assertIsNone(g.judge(["pr", "comment", "https://github.com/o/r/pull/7", "-b", "x"], ctx).words)
        self.assertIsNotNone(g.judge(["pr", "comment", "7", "-b", "x"], ELSEWHERE).words)
        long_number = ["pr", "comment", "9" * 5000, "-b", "x"]
        self.assertEqual(g.judge(long_number, OWN).words, long_number)   # gh's digits are unbounded: no crash
        self.assertIsNone(g.judge(["pr", "comment", "0" * 5000 + "7"], OWN).words)
        self.assertIsNone(g.judge(["pr", "comment", "claude/x/other", "-b", "x"], OWN._replace(branch="")).words)

    def test_a_repository_is_read_as_gh_reads_it(self):
        for repo in ("https://github.com/o/r", "https://github.com/o/r?x=1", "https://github.com/o/r#f",
                     "https://github.com/o/%72.git", "git@github.com:o/r.git", "ssh://git@github.com/o/r.git",
                     "git+ssh://github.com/O/R/", "github.com/o/r", "o/r?x", "", "o", "https://github.com/o",
                     "http://[x/o/other", "HTTPS://github.com/o/other", "a/b/c/d"):
            for words, ctx in ((["-R", repo], OWN), ([], OWN._replace(repo=repo))):
                self.assertIn(OWN_REFUSAL, g.judge(["pr", "comment", "7", "-b", "x"] + words, ctx).why, repo)
                self.assertIn("automerge.yml", g.judge(["label", "delete", "hold"] + words, ctx).why, repo)
                self.assertIn("--draft", g.judge(["pr", "create", "-t", "x"] + words, ctx).words, repo)
        for repo in ("https://github.com/o/other?x=o/r", "git@github.com:o/other.git", "ssh://git@github.com/o/other",
                     "github.com/o/other", "r/o"):
            for words, ctx in ((["-R", repo], OWN), ([], OWN._replace(repo=repo))):
                words = ["pr", "comment", "7", "-b", "x"] + words
                self.assertEqual(g.judge(words, ctx).words, words, repo)

    def test_unknown_own_pull_request_refuses_every_braked_write(self):
        for words in (["pr", "comment", "5", "-b", "x"], ["issue", "close", "3"]):
            self.assertIsNone(g.judge(words, OWN._replace(own_pr=None)).words, words)
            self.assertIsNone(g.judge(words, g.Context()).words, words)
        # no pull request yet: a number cannot be it, the branch and no selector still are
        none = OWN._replace(own_pr=0)
        self.assertIsNotNone(g.judge(["pr", "comment", "5", "-b", "x"], none).words)
        self.assertIsNone(g.judge(["pr", "comment", "claude/x/run", "-b", "x"], none).words)
        self.assertIsNone(g.judge(["pr", "edit", "-t", "x"], none).words)

    def test_reads_are_not_braked(self):
        for words in (["pr", "view"], ["pr", "view", "7"], ["pr", "checks", "7"], ["issue", "view", "7"]):
            self.assertEqual(g.judge(words, OWN).words, words)


FILES = {"-": b'{"title": "t"}', "issue.json": b'{"title": "t", "body": "b"}', "list.json": b'["bug"]',
         "read.gql": b"query { viewer { login } }", "write.gql": b"# query\nmutation { a { b } }",
         "body.md": "caf\u00e9\n".encode(), "torn.json": b'{"title": ', "nan.json": b'{"a": NaN}',
         "inf.json": b'{"a": 1e999}',
         "word.json": b'"x"', "null.json": b"null", "latin.txt": b"\xe9", "deep.json": b"[" * 200000,
         "twice.json": b'{"draft": false, "draft": true, "title": "t"}', "ready.json": b'{"draft": false}',
         "gql.json": b'{"query": "query A { a }", "query": "mutation { a }"}',
         "gqlread.json": b'{"query": "query($n: [Int!]) { a(n: $n) }", "variables": {"n": [1, 2]}}',
         "fork.json": b'{"title": "t", "head": "b", "head_repo": "x"}', "extra.json": b'{"query": "{ a }", "id": "x"}'}


def load(name):
    if name not in FILES:
        raise FileNotFoundError(name)
    return FILES[name]


def api(text, ctx=OWN, *more):
    """The verdict on `gh api` with TEXT's words and MORE, each one word."""
    return g.judge(["api", *text.split(), *more], ctx, load)


def query(text, ctx=OWN):
    return api("graphql", ctx, "-f", "query=" + text)


class Api(unittest.TestCase):
    def refused(self, v, why, at):
        self.assertIsNone(v.words, at)
        self.assertIsNone(v.stdin, at)
        self.assertIn(why, v.why, at)
        self.assertNotIn("\n", v.why)

    def test_the_words_are_written_out_again(self):
        for text, words in (
                ("repos/o/r", ["GET", "repos/o/r"]), ("/repos/o/r/", ["GET", "repos/o/r"]),
                ("https://api.github.com/repos/o/r/pulls?state=all", ["GET", "repos/o/r/pulls?state=all"]),
                ("HTTPS://API.github.com/user", ["GET", "user"]), ("-X get user", ["GET", "user"]),
                ("repos/o/r/contents/docs/a%20b.md?ref=claude/x", ["GET",
                "repos/o/r/contents/docs/a%20b.md?ref=claude%2Fx"]),
                ("repos/o/r/branches/claude%2Fx", ["GET", "repos/o/r/branches/claude%2Fx"]),
                ("repos/o/r/compare/main...me:b", ["GET", "repos/o/r/compare/main...me%3Ab"]),
                ("repos/o/r/compare/main...me%3Arepo-fix", ["GET", "repos/o/r/compare/main...me%3Arepo-fix"]),
                ("repos/o/%3Aowner/{x}", ["GET", "repos/o/%3Aowner/%7Bx%7D"]),   # encoded, gh fills neither
                ("repos/{owner}/{repo}/pulls", ["GET", "repos/o/r/pulls"]),
                ("repos/:owner/:repo/pulls", ["GET", "repos/o/r/pulls"]),
                ("-X GET search/issues -f q=is:open+a -F per_page=5 -F x=true -F y=null",
                 ["GET", "search/issues?q=is%3Aopen%2Ba&per_page=5&x=true&y="]),
                ("--method HEAD repos/o/r?a=1 -f b=2", ["HEAD", "repos/o/r?a=1&b=2"]),
                ("--hostname github.com user", ["GET", "user"]),
                ("user -H Accept:application/vnd.github.raw -H X-GitHub-Api-Version:2022-11-28",
                 ["GET", "user", "--header", "Accept: application/vnd.github.raw",
                  "--header", "X-GitHub-Api-Version: 2022-11-28"]),
                ("user -q .login -i", ["GET", "user", "--include", "--jq", ".login"]),
                ("user --paginate --slurp --cache 1h -p corsair", ["GET", "user", "--cache", "1h", "--paginate",
                                                                   "--preview", "corsair", "--slurp"])):
            for ctx in (OWN, ATTENDED._replace(repo="o/r")):
                v = api(text, ctx)
                self.assertEqual(v, g.Verdict(["api", "--method", *words], "", False, None), text)
        v = api("repos/o/other/issues -f title=hi -F n=007 -F s=-x -F b=@body.md -F t=@- -F f=false -f r=@body.md")
        self.assertEqual(v.words, ["api", "--method", "POST", "repos/o/other/issues", "--header",
                                   "Content-Type: application/json", "--input", "-"])
        self.assertTrue(v.write)
        self.assertEqual(json.loads(v.stdin), {"title": "hi", "n": 7, "s": "-x", "b": "caf\u00e9\n",
            "t": '{"title": "t"}',
                                               "f": False, "r": "@body.md"})
        self.assertEqual(json.loads(api("repos/o/other/issues --input -").stdin), {"title": "t"})
        v = api("-X DELETE repos/o/other/issues/5/labels/area%2Fci -H content-type:application/json")
        self.assertEqual(v, g.Verdict(["api", "--method", "DELETE", "repos/o/other/issues/5/labels/area%2Fci"], "",
            True, None, ("o/other",)))
        self.assertIn("&", api("repos/o/r/contents/a&b").words[3])

    def test_typed_fields(self):
        for val, typed in (("+5", 5), ("-5", -5), ("0" * 19 + "5", 5), ("-" + "0" * 5000 + "5", -5), ("9223372036854775807", 2 ** 63 - 1),
                           ("9223372036854775808", "9223372036854775808"), ("9" * 5000, "9" * 5000), ("1.0", "1.0"),
                           ("\u0667", "\u0667"), ("True", "True"), ("null", None), ("{owner}/:repo", "o/r"),
                           ("a={x}", "a={x}")):
            self.assertEqual(json.loads(api("repos/o/other/issues", OWN, "-F", "a=" + val).stdin), {"a": typed},
                val[:30])
        self.assertEqual(json.loads(api("repos/o/other/issues", OWN, "-f", "a={branch} 5").stdin), {"a": "{branch} 5"})
        self.refused(api("repos/o/other/issues", OWN, "-F", "a=on {branch}"), "placeholder", "branch")

    def test_an_endpoint_another_reader_could_take_otherwise(self):
        for end in ("repos/../notifications", "/repos/../user", "repos/%2e%2e/notifications", "repos/..;/user",
                "//user",
                    "./user", "../user", "/./user", "repos/o/r/issues//5", "repos/o%2F..%2Fx/r", "", "/", "user#x",
                    "graphql#x", "graphql;x", "repos/o/r/git/ref;x", "repos/o/hidden-k%2562", "repos\\o\\r", "user%0a",
                    "user%ff", "user?q=%ff", "-x", "repos/{owner}/{branch}/pulls", "repos/o/:branch",
                    "GRAPHQL", "ftp://api.github.com/user", "user://x",
                    "repos/o/r/contents/%20/x"):
            for ctx in (OWN, ATTENDED._replace(repo="o/r")):
                self.refused(api("--", ctx, end), "placeholder" if "branch" in end else "endpoint", end)
        for end in ("https://x.test/user", "https://api.github.com.x.test/user", "https://a@api.github.com/user",
                    "https://api.github.com:1/user", "https://uploads.github.com/repos/o/r/releases/1/assets?name=a"):
            self.refused(api(end, ATTENDED), "a URL outside", end)
        for repo in ("", "o", "http://[x/o/other"):
            self.refused(api("repos/{owner}/{repo}", OWN._replace(repo=repo)), "placeholder", repo)
        for repo in ("github.com/o/r", "git@github.com:o/r.git", "https://github.com/o/r"):
            self.assertEqual(api("repos/{owner}/{repo}", OWN._replace(repo=repo)).words[3], "repos/o/r", repo)

    def test_the_request_reader(self):
        post = "repos/o/other/issues "
        for text, why in (
                ("", "one endpoint"), ("user orgs", "one endpoint"), ("--help", "gh help api"),
                ("user --help", "gh help api"),
                ("user --hostname x.test", "github.com"), (post + "-f labels[]=x", "--input"),
                (post + "-f a[b]=x", "--input"), (post + "-F labels[]", "--input"), (post + "-f title", "key=value"),
                (post + "-f =x", "key=value"), (post + "-f a=1 -F a=2", "each key once"), ("user -X TRACE", "--method"),
                ("user -X GET -X DELETE", "twice"), ("-iX PUT user", "cluster"), ("-X=DELETE user", "cluster"),
                ("-XDELETE user", "cluster"), ("--verb user", "not a flag"), (post + "--input issue.json -f a=b",
                "beside"),
                ("user -X GET --input issue.json", "on a GET"), (post + "--input none.json", "does not read"),
                (post + "--input torn.json", "JSON"), (post + "--input nan.json", "JSON"),
                (post + "--input inf.json", "as JSON"), (post + "--input word.json", "JSON"),
                (post + "--input null.json", "JSON"), (post + "--input deep.json", "JSON"),
                (post + "--input latin.txt", "UTF-8"), (post + "-F a=@latin.txt", "UTF-8"), (post + "-F a=@", "UTF-8"),
                ("user -H X-HTTP-Method-Override:DELETE", "--header"), ("user -H Authorization:hunter2", "--header"),
                ("user -H hunter2", "--header"), ("user -H Accept:", "--header"),
                (post + "-f a=b -H Content-Type:text/plain", "--header"),
                (post + "-f a=b -q env", "--jq"), (post + "-f a=b --jq $ENV.GH_TOKEN", "--jq")):
            for ctx in (OWN, ATTENDED):
                v = api(text, ctx)
                self.refused(v, why, text)
                self.assertNotIn("hunter2", v.why)
        self.refused(api("user", OWN, "-H", "Accept: a\nX: b"), "--header", "newline")
        self.refused(api("user", OWN, "-f", "a=\udcff"), "UTF-8", "surrogate")
        self.assertIn("--jq", g.judge(["project", "create", "--owner", "o", "-q", "env.GH_TOKEN"], ATTENDED).why)
        self.assertIsNotNone(g.judge(["pr", "view", "-q", "env"], ATTENDED).words)   # a read holds no write's token
        self.assertIsNotNone(api("user -q .environment").words)
        for jq in (".environment", ".env", ".data.env.x"):
            self.assertIsNotNone(api(post + "-f a=b -q " + jq).words, jq)
        self.refused(api(post + "-f a=b", OWN, "-q", '.[]|select(.name=="env")'), "names `env`", "a string")
        for jq in (".x|env", "{env}", "[env.A]", "..|env", "$ENV"):
            self.refused(api(post + "-f a=b -q " + jq), "--jq", jq)
        self.refused(api("-X GET user -f a[]=x"), "?key[]=x", "a GET's nested key")
        self.assertIsNotNone(api("user?a[]=x").words)
        self.refused(g.judge(["api", *post.split(), "--input", "-"], ATTENDED), "does not read", "no loader")
        for fn in ("loads", "dumps"):   # no depth of real JSON raises on every Python
            with mock.patch.object(g.json, fn, side_effect=RecursionError):
                self.refused(api(post + "--input issue.json"), "JSON", fn)
        remote = OWN._replace(remote_only=True)
        for text in (post + "--input issue.json", post + "-F a=@body.md"):
            self.refused(api(text, remote), "remote-only", text)
        self.assertIsNotNone(api(post + "--input -", remote).words)
        near = remote._replace(files=frozenset(("issue.json", "body.md")))
        for text in (post + "--input issue.json", post + "-F a=@body.md"):
            self.assertIsNotNone(api(text, near).words, text)
        self.refused(api("user --cache 1h", remote), "--cache", "gh's cache folder is this host's")

    def test_unattended_write_families(self):
        for text in ("-X POST issues -f title=t", "-X PATCH issues/5 -f state=closed", "issues/5/comments -f body=x",
                     "issues/5/labels --input list.json", "-X PUT issues/5/labels --input list.json",
                     "-X DELETE issues/5/labels", "-X DELETE issues/5/labels/hold", "-X PUT issues/5/lock",
                     "-X DELETE issues/5/assignees --input issue.json", "-X PATCH issues/comments/9 -f body=x",
                     "labels -f name=x -f color=ededed", "milestones -f title=v1",
                     "-X PATCH milestones/3 -f state=closed",
                     "pulls -f head=x -f base=main -f title=t", "-X PATCH pulls/5 -f body=x",
                     "pulls/5/comments/6/replies -f body=x", "pulls/5/reviews -f event=COMMENT -f body=x",
                     "pulls/5/reviews/6/events -f event=COMMENT", "pulls/5/requested_reviewers --input issue.json",
                     "-X DELETE pulls/comments/9"):
            words = [("repos/o/other/" + w if w.split("/")[0] in ("issues", "labels", "milestones", "pulls") else w)
                     for w in text.split()]
            v = g.judge(["api", *words], OWN, load)
            self.assertTrue(v.write, (text, v.why))
        for text in ("-X PUT repos/o/r/pulls/1/merge", "-X PUT repos/o/other/pulls/1/merge",
                     "-X PUT repos/o/other/pulls/5/update-branch", "-X PUT repos/o/other/pulls/5%2Fmerge",
                     "-X PUT repos/o/other/pulls/%35%2fmerge", "-X DELETE repos/o/other",
                     "-X DELETE repositories/123456",
                     "-X PATCH repos/o/other -f visibility=public", "-X PATCH repos/o/other -F allow_auto_merge=true",
                     "repositories/1/pulls -f head=x", "repositories/1/issues/12/comments -f body=x",
                     "-X PATCH repos/o/other/git/refs/heads/main -f sha=x", "repos/o/other/git/refs -f ref=x",
                     "-X PUT repos/o/other/contents/a -f message=x", "repos/o/other/merges -f base=main",
                     "repos/o/other/merge-upstream -f branch=main", "repos/o/other/branches/x/rename -f new_name=y",
                     "-X DELETE repos/o/other/branches/main/protection", "repos/o/other/rulesets --input issue.json",
                     "-X PUT orgs/acme/rulesets/5 --input issue.json", "repos/o/other/transfer -f new_owner=x",
                     "repos/o/other/forks -X POST", "repos/o/other/generate -f name=x", "user/repos -f name=x",
                     "user/keys -f key=k", "-X PATCH user -f name=x", "orgs/acme/repos -f name=x",
                     "-X DELETE user/keys/1", "repos/o/other/actions/runners/registration-token -X POST",
                     "-X PUT repos/o/other/collaborators/x", "repos/o/other/statuses/abc -f state=success",
                     "repos/o/other/deployments -f ref=x", "repos/o/other/dispatches -f event_type=x",
                     "-X DELETE repos/o/other/labels/bug", "-X PATCH repos/o/other/labels/bug -f new_name=x",
                     "-X POST repos/o/other/issues/05/comments -f body=x", "-X POST repos/o/other/issues/x/comments",
                     "-X POST REPOS/o/other/issues", "-X POST repos/o/a%20b/issues", "-X POST repos/o%2Fr/x/issues",
                     "gists --input issue.json", "markdown -f text=x", "api/graphql -f query={a}"):
            v = api(text)
            self.assertIsNone(v.words, text)
            self.assertIn("refused", v.why)
            if "REPOS" not in text:   # no path of GitHub's: refused before the families, on every road
                self.assertIn("gh_policy.WRITES", v.why, text)
                self.assertIn("review threads, deployments, statuses, collaborators", v.why)
                self.assertTrue(api(text, ATTENDED).write, text)
        self.refused(api("-X POST repos/o/other/issues?title=x"), "query string", "query")
        self.assertTrue(api("-X POST repos/o/other/issues?title=x", ATTENDED).write)

    def test_every_family_row_is_a_route(self):
        fenced = OWN._replace(fenced=True, slugs=frozenset(("acme/hidden-kb",)))
        for method, rows in g.WRITES.items():
            for row in rows:
                path = "/".join({"N": "5", "*": "bug"}.get(w, w) for w in row)
                for ctx in (OWN, fenced):
                    self.assertTrue(api(f"-X {method} repos/o/other/{path}", ctx).write, (method, path))
                self.assertIsNone(api(f"-X {method} repos/o/other/{path}/x/y").words, (method, path))

    def test_the_brake_over_rest(self):
        own = "the run's own pull request"
        for text in ("-X PATCH repos/o/r/pulls/7 -f body=x", "-X PATCH repos/O/R/issues/7 -f title=x",
                     "repos/o/r/issues/7/comments -f body=x", "repos/{owner}/{repo}/issues/7/labels --input list.json",
                     "repos/o/r/pulls/7/reviews -f event=APPROVE", "repos/o/r.git/pulls/7/comments -f body=x",
                     "https://api.github.com/repos/o/r/issues/%37/comments -f body=x",
                     "-X PATCH repos/o/r/issues/comments/9 -f body=x", "-X DELETE repos/o/r/pulls/comments/9",
                     "repos/o/r/pulls/5/comments/9/replies -f body=x",
                     "repos/o/r/pulls/5/comments -F in_reply_to=9 -f body=x"):
            self.refused(api(text), own, text)
            self.refused(api(text, OWN._replace(own_repo="", repo="o/r")), own, text)
            self.assertTrue(api(text, ATTENDED._replace(own_repo="o/r", repo="o/r", own_pr=7)).write, text)
        for text in ("-X PATCH repos/o/r/pulls/5 -f body=x", "repos/o/r/issues/5/comments -f body=7",
                     "repos/o/r/issues/5/labels --input list.json", "-X DELETE repos/o/r/issues/5/labels/scope%3Arepo",
                     "repos/o/r/issues -f title=t"):
            self.assertTrue(api(text).write, text)
            if "/5" in text:
                self.refused(api(text, OWN._replace(own_pr=None)), own, text)
        for text in ("-X PATCH repos/o/r/issues/comments/9 -f body=x", "-X PATCH repos/o/r/pulls/7 -f body=x"):
            self.assertTrue(api(text, OWN._replace(own_pr=0)).write, text)
        for text in ("-X DELETE repos/o/r/issues/5/labels/hold", "-X DELETE repos/o/r/issues/5/labels/Lander%2Dhold",
                     "-X DELETE repos/o/r/issues/5/labels", "-X PUT repos/o/r/issues/5/labels --input list.json",
                     "-X PATCH repos/o/r/issues/5 -f labels=x"):
            self.refused(api(text), "automerge.yml", text)
        self.assertTrue(api("repos/o/r/pulls/5/comments/9/replies -f body=x", OWN._replace(own_pr=0)).write)
        self.assertTrue(api("repos/o/r/pulls/5/comments -f body=x").write)
        for text in ("-X DELETE repos/o/r/issues/5/labels/replies", "-X PATCH repos/o/r/issues/5 -f in_reply_to=x"):
            self.assertTrue(api(text).write, text)   # no comment's id
        self.refused(api("-X PATCH repos/o/r/issues/5 --input list.json"), "a JSON list", "labels in a list")

    def test_a_pull_request_opens_as_a_draft(self):
        new = "repos/o/r/pulls -f head=x -f title=t"
        self.assertEqual(json.loads(api(new).stdin), {"head": "x", "title": "t", "draft": True})
        self.assertEqual(json.loads(api(new + " -F draft=true").stdin)["draft"], True)
        self.assertEqual(json.loads(api("repos/{owner}/r/pulls --input twice.json").stdin), {"draft": True,
            "title": "t"})
        for text in (new + " -F draft=false", new + " -f draft=true", "repos/o/r/pulls --input ready.json",
                     "repos/o/r/pulls --input list.json", "-X POST repos/o/r/pulls", new + " -F draft=1"):
            self.refused(api(text), "draft", text)
        for ctx, text in ((OWN, new.replace("o/r", "o/other")), (ATTENDED._replace(own_repo="o/r"), new)):
            self.assertNotIn("draft", json.loads(api(text, ctx).stdin))

    def test_graphql(self):
        for text in ("{viewer{login}}", "query { a }",
                "query A($n: Int = 5, $o: In = {a: [1]}) @d(x: {y: 1}) { a(n: $n) }",
                     "fragment F on T { a } query { ...F }", "query { a } fragment F on T { a }",
                     '{ search(q: "mutation { a }") }', "# mutation { a }\n{ a }", '{ a(b: """mutation "x" { """) }',
                     '{ a(b: "\\"} mutation {") }', "query mutation { mutation { a } }", '{ a(b: "", c: "x") }',
                     "\n,{ a }\r\n", "{ a(x: -1.5e3) ... on T { b } }"):
            v = query(text)
            self.assertEqual((v.words, v.write), (["api", "--method", "POST", "graphql", "--header",
                                                   "Content-Type: application/json", "--input", "-"], False), (text,
                                                   v.why))
            self.assertEqual(json.loads(v.stdin), {"query": text.replace("\r\n", "\n")})
        for text in ("mutation { a }", "mutation{mergePullRequest(input:{}){clientMutationId}}",
                "query A { a } mutation B { a }",
                     "{ a }mutation{ a }", "fragment F on T { a } mutation { a }", ",mutation { a }",
                     "#x\nmutation { a }",
                     '"d" mutation { a }', '{ a(b: "x") } mutation { a }', "subscription { a }",
                     "extend type A { a: B }",
                     '{ a(b: """x""") } mutation { a }', '{ a(b: "\\\\") } mutation { a }'):
            self.refused(query(text), "never a mutation", text)
            self.assertIn("review thread", query(text).why)
            self.assertTrue(query(text, ATTENDED).write, text)
        for text in ("", "query", "{ a", "{ a }}", "{ a(b: [1)] }", '{ a(b: """x\\""" """) }', '{ a(b: """x"""") }',
                     "# x\rmutation { a }", "{ a } \ufeffmutation { a }", '{ a(b: "x) }', "{ a } 5", "{ a } query",
                     "{ a;b }",
                     "{ a\u2028 }", "# only"):
            for ctx in (OWN, ATTENDED):
                self.refused(query(text, ctx), "does not read", text)
        self.assertIsNone(g.graphql_kinds('{ a(b: """' + '"a' * 100000))   # no quadratic scan

    def test_a_graphql_request(self):
        v = api("/graphql", OWN, "-f", "query=query A($o: String!) { a }", "-F", "o={owner}", "-F", "n=5", "-f",
                "operationName=A")
        self.assertEqual(json.loads(v.stdin), {"query": "query A($o: String!) { a }", "operationName": "A",
                                               "variables": {"o": "o", "n": 5}})
        self.assertEqual(v.words[3], "graphql")
        self.assertEqual(json.loads(api("graphql -F query=@read.gql").stdin), {"query": "query { viewer { login } }"})
        self.assertEqual(json.loads(api("https://api.github.com/graphql --input gqlread.json").stdin)["variables"],
            {"n": [1, 2]})
        for text, why in (("graphql -F query=@write.gql", "never a mutation"), ("graphql --input gql.json",
                "never a mutation"),
                          ("graphql", "a POST"), ("-X GET graphql -f query={a}", "a POST"), ("graphql?x=1 -f query={a}",
                          "a POST"),
                          ("-X PATCH graphql -f query={a}", "a POST"), ("graphql --input list.json", "a POST"),
                          ("graphql -F query=5", "a body of"), ("graphql -f q={a}", "a body of"),
                          ("graphql --input extra.json", "a body of"), ("graphql --paginate -f query={a}",
                          "page by page")):
            self.refused(api(text), why, text)

    def test_the_fence(self):
        fenced = OWN._replace(fenced=True, repo="acme/open-kb", own_repo="acme/open-kb",
                              slugs=frozenset(("acme/hidden-kb",)))
        for ctx in (fenced, fenced._replace(unattended=False)):
            for text in ("repos/acme/open-kb/pulls/1", "repos/{owner}/{repo}/pulls", "repos/acme/hidden-kb-two/pulls",
                         "repos/acme/open-kb/compare/main...b", "rate_limit", "repos/acme/open-kb/issues -f title=t",
                         "repos/acme/open-kb/pulls -f base=main -f head=b"):
                self.assertIsNotNone(api(text, ctx).words, (text, api(text, ctx).why))
            for text in ("repos/acme/hidden-kb/contents/x", "repos/Acme/Hidden-KB", "repos/acme/hidden-k%62/contents/x",
                         "repos/{owner}/hidden-kb/contents/x", "repos/:owner/Hidden-KB/issues", "user", "user/repos",
                         "/search/code?q=x", "notifications", "orgs/acme/repos", "issues",
                         "repositories/123/contents/x",
                         "https://api.github.com/search/code?q=x", "repos/acme", "graphql -f query={viewer{login}}",
                         "repos/acme/open-kb/issues/5/timeline", "repos/acme/open-kb/issues/events",
                         "repos/acme/open-kb/forks", "repos/acme/open-kb/compare/main...acme:hidden:main",
                         "repos/acme/open-kb/compare/main...acme%3Ahidden", "repos/acme/open-kb/issues/5/%74imeline",
                         "repos/acme/open-kb/pulls?head=acme/hidden-kb",
                         "repos/acme/open-kb/issues -f body=acme/hidden-kb",
                         "repos/acme/open-kb/issues/5/parent", "repos/acme/open-kb/issues/5%2Fsub_issues",
                         "repos/acme/open-kb/issues/5/dependencies/blocked_by", "REPOS/acme/open-kb",
                         "repos/acme/open-kb/pulls/5/reviews/9/events",   # a read is no submitted review
                         "repos/acme/open-kb/pulls -f base=main -f head=acme:b",
                         "repos/acme/open-kb/pulls -f base=main -f head=b -f head_repo=x",
                         "repos/acme/open-kb/pulls --input fork.json",
                         "-X POST repos/acme/open-kb/pulls?head=acme:b&base=main&title=t",
                         "repos/acme/open-kb/Pulls -f base=main -f head=acme:b"):
                v = api(text, ctx)
                self.assertIsNone(v.words, text)
                self.assertNotIn("hidden", v.why.lower())
            self.refused(api("repos/acme/open-kb", ctx._replace(slugs=None)), "unknown", "no slugs")
            for text in ("-X DELETE repos/acme/open-kb/issues/5/sub_issue -F sub_issue_id=99",
                         "repos/acme/open-kb/issues/5/Parent",
                         "repos/acme/open-kb/compare/fix%23123...acme:hidden-kb:main",
                         "repos/acme/open-kb/compare/fix%3F1...acme:b", "repos/acme/open-kb/compare/a/b%23c...acme%3Ab",
                         "repos/acme/open-kb/dependency-graph/compare/a%23...acme:b"):
                self.refused(api(text, ctx), "refused", text)
            self.assertIsNotNone(api("repos/acme/open-kb/compare/fix%23123...b", ctx).words)
        self.assertIsNone(api("repos/o/r", g.Context()).words)

    def test_every_flag_of_the_table_is_handed_on_or_read(self):
        read_here = {"method", "hostname", "header", "field", "raw-field", "input", "help"}
        self.assertEqual(set(g.table()[0][("api",)]), read_here | set(g.API_FLAGS))   # a newer gh's flag never drops


if __name__ == "__main__":
    result = unittest.main(exit=False, verbosity=1).result
    sys.exit(0 if result.wasSuccessful() else 1)
