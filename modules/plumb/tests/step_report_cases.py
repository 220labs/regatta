"""step-report's fence (queue-root-cause S20): run by step-report.sh, which owns the HOME, config and registry."""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

T, TOOL = Path(sys.argv[1]), sys.argv[2]
sys.path.insert(0, str(Path(TOOL).resolve().parent.parent / "lib"))
import find_core  # noqa: E402

sys.path.insert(0, str(Path(find_core.require()).parent / "tests"))
import own_config  # noqa: E402

own_config.own(str(T), "step-report.sh")   # before any write; the registry's path is this suite's own too
if T not in Path(os.environ.get("CLAUDE_REPOS_JSON", "")).parents:
    sys.exit("step_report_cases.py: run it through step-report.sh")
import common  # noqa: E402
import step_report as sr  # noqa: E402

HERE = str(common.PROJECTS)   # with a capital in it, as a Mac's has
REGISTRY = {
    "repos": {k: {} for k in ("alpha", "org/hid", "org/plain", "one/twin", "two/twin", "annex", "shared", "org/acme-x", "far", "near", "lnk", "old", "new", "side/lk", "org/topped", "foo", "foo-", "a--b")},
    "scopes": {
        "umbrella": {"repos": ["*"]},   # first, so a reader that stops at the first scope reads all as open
        "oss": {"repos": ["alpha", "org/*", "/srv/pub/*", "/srv/projects/deep/y", "/srv/deep/*", "*web*", "*/*"]},
        "vault": {"confidential": True, "repos": ["org/hid", "acme-*", "/srv/deep/safe", "shared", HERE + "/Deep-*", "foo-"]},
        "annex co": {"confidential": True, "repos": ["annex", "shared", "nest/*", "tail/", "org//twice"]},
    },
}
V, A = (common.scope_marker(n) for n in ("vault", "annex co"))
SV, SA = ("scope=" + m.partition(":")[2] for m in (V, A))
THERE = "/".join(("", "Users", "else", "projects"))   # another host's projects folder
WEB = "/".join(("", "Users", "webb", "projects"))
TWICE = "/".join(("", "Users", "projects", "projects"))   # and one whose login has that name
TREE = "/".join((".claude", "worktrees", "w"))

# (line, its owner and repo, or the word it is left out under)
CASES = [
    ({"key": "fleet:alpha--t"}, (None, "alpha")),
    ({"key": "fleet:alpha--t--more"}, (None, "alpha")),
    ({"key": "fleet:plain--t", "repo": "org/plain"}, (None, "org/plain")),
    ({"repo": "fresh", "store": "direct"}, (None, "fresh")),                     # listed nowhere, taken by no scope
    ({"repo": "/srv/pub/x", "store": "direct"}, (None, "/srv/pub/x")),
    ({"key": "alpha--t", "qid": "fleet:alpha--t", "repo": "alpha", "confined": False}, (None, "alpha")),   # list --json's
    ({"repo": str(T / "beside"), "store": "direct"}, (None, "alpha")),           # its worktree, outside the projects folder
    ({"repo": HERE + "/far", "store": "direct"}, (None, "far")),                 # a checkout linked into it
    ({"key": "fleet:far-main--t", "repo": str(T / "far-main")}, (None, "far")),  # as the queue's put names that one
    ({"event": "claimed", "key": "fleet:far-main--t"}, (None, "far")),           # and its later lines
    ({"key": "fleet:real--t", "repo": "real"}, (None, "lnk")),                   # a link to a checkout beside it
    ({"repo": HERE + "/lnk", "store": "direct"}, (None, "lnk")),
    ({"key": "fleet:real--t"}, (None, "lnk")),
    ({"key": "fleet:new--t"}, (None, "new")),                                    # `old` is a link to it, both listed
    ({"key": "fleet:old--t"}, (None, "new")),
    ({"repo": HERE + "/old", "store": "direct"}, (None, "new")),
    ({"key": "fleet:plain-two--t", "repo": "plain-two"}, (None, "plain-two")),   # no listed one: side/lk's folder has its name
    ({"key": "fleet:plain-two--t"}, "ambiguous"),
    ({"key": "fleet:alpha-wt--t", "repo": "alpha-wt"}, (None, "alpha")),         # its worktree, by key and by path
    ({"repo": HERE + "/alpha-wt", "store": "direct"}, (None, "alpha")),
    ({"repo": "org/topped", "store": "fleet"}, (None, "org/topped")),
    ({"repo": "/srv/projects/deep/y", "store": "direct"}, (None, "/srv/projects/deep/y")),
    ({"repo": THERE + "/org/new", "store": "direct"}, (None, "org/new")),
    ({"repo": THERE + "/Alpha", "store": "direct"}, (None, "alpha")),
    ({"repo": "/srv/pub/projects/alpha", "store": "direct"}, (None, "alpha")),   # an open `/srv/pub/*` takes this path whole
    ({"repo": WEB + "/alpha", "store": "direct"}, (None, "alpha")),
    ({"key": "fleet:w1--t", "repo": "alpha/" + TREE + "1"}, (None, "alpha")),    # a put that named a worktree
    ({"key": "fleet:foo--t"}, (None, "foo")),
    ({"key": "fleet:a--b--t"}, (None, "a--b")),
    # confidential by its repo: listed, nested, bare, by a glob the registry's repos do not list, by path, in any case
    ({"key": "fleet:hid--t"}, ("vault", "org/hid")),
    ({"key": "hid--t"}, ("vault", "org/hid")),
    ({"repo": "hid"}, ("vault", "org/hid")),
    ({"repo": "org//hid", "store": "fleet"}, ("vault", "org/hid")),
    ({"repo": THERE + "//org//hid", "store": "direct"}, ("vault", "org/hid")),
    ({"repo": WEB + "/org/hid", "store": "direct"}, ("vault", "org/hid")),       # an open `*web*` takes this path whole
    ({"repo": "/srv/pub/projects/org/hid", "store": "direct"}, ("vault", "org/hid")),                # and `/srv/pub/*` this
    ({"repo": "/srv/pub/projects/acme-new", "store": "direct"}, ("vault", "acme-new")),
    ({"repo": "hid-wt", "store": "fleet"}, ("vault", "org/hid")),                # its worktree, made here
    ({"repo": HERE + "/hid-wt", "store": "direct"}, ("vault", "org/hid")),
    ({"key": "fleet:foo---t", "repo": "foo-"}, ("vault", "foo-")),
    ({"repo": "acme-new", "key": "fleet:acme-new--t"}, ("vault", "acme-new")),
    ({"repo": "Acme-Gone"}, ("vault", "Acme-Gone")),                              # no folder here: a Mac's disk folds its case
    ({"repo": "ORG/hid"}, ("vault", "org/hid")),
    ({"repo": "nest/a/b"}, ("annex co", "nest/a/b")),
    ({"repo": HERE + "/acme-new/" + TREE, "store": "fleet"}, ("vault", "acme-new")),
    ({"repo": THERE + "/org/hid"}, ("vault", "org/hid")),
    ({"repo": THERE + "/acme-new"}, ("vault", "acme-new")),
    ({"repo": THERE + "/acme-x"}, ("vault", "acme-x")),                          # not the open org/acme-x
    ({"repo": "acme-x"}, ("vault", "acme-x")),
    ({"repo": "deep-1", "store": "fleet"}, ("vault", "deep-1")),
    ({"key": "fleet:HID--t"}, ("vault", "org/hid")),
    ({"repo": TWICE + "/annex"}, ("annex co", "annex")),
    ({"repo": "annex/" + TREE, "store": "fleet"}, ("annex co", "annex")),
    ({"repo": "/srv/deep/safe"}, ("vault", "/srv/deep/safe")),
    ({"key": "safe--t"}, ("vault", "/srv/deep/safe")),
    ({"repo": str(T / "linked"), "store": "direct"}, ("vault", "acme-new")),      # git names its checkout
    ({"key": "fleet:tail--t"}, ("annex co", "tail")),                            # an entry spelt `tail/`, and `org//twice`
    ({"repo": THERE + "/tail", "store": "direct"}, ("annex co", "tail")),
    ({"key": "fleet:twice--t"}, ("annex co", "org/twice")),
    ({"repo": "org/twice", "store": "fleet"}, ("annex co", "org/twice")),
    # confidential by its store, a spawn into an open repo too
    ({"key": SV + ":alpha--t", "spawn": True}, ("vault", "alpha")),
    ({"store": SV, "repo": HERE + "/alpha", "branch": "b"}, ("vault", "alpha")),
    ({"qid": SV + ":acme-new--t"}, ("vault", None)),
    ({"repo": HERE + "/hid-gone", "store": SV}, ("vault", None)),                # its own run, in a worktree since gone
    ({"repo": "/srv/x/hid", "store": "local=vault", "key": "hid--t"}, ("vault", None)),
    ({"key": "local=Vault:alpha--t"}, ("vault", "alpha")),
    ({"key": "alpha--t", "qid": SV + ":alpha--t", "repo": "alpha", "confined": True}, ("vault", "alpha")),
    ({"key": "local=annex_co:annex--t"}, ("annex co", "annex")),
    ({"key": "local=_spawn:alpha--t", "origin": V}, ("vault", "alpha")),
    ({"key": "fleet:alpha--t", "origin": V}, ("vault", "alpha")),
    ({"key": "local=_spawn:alpha--t", "args": ["--needs", "x", "--origin", V]}, ("vault", "alpha")),
    ({"key": "fleet:alpha--t", "args": ["--origin=" + V]}, ("vault", "alpha")),
    # an owner nothing here can name
    ({"key": "local=_spawn:alpha--t"}, "unowned"),
    ({"key": "local=_spawn:alpha--t", "origin": "confidential:00000000"}, "unowned"),
    ({"key": "local=_spawn:alpha--t", "args": ["--origin"]}, "unowned"),
    ({"key": "fleet:alpha--t", "args": ["--origin", "vault"]}, "unowned"),
    ({"key": "fleet:alpha--t", "confined": True}, "unowned"),
    ({"key": "fleet:alpha--t", "spawn": True}, "unowned"),
    ({"event": "pinned-at-put", "key": "alpha--t"}, "unowned"),                  # a scope's own store logs it so too
    ({"key": "alpha--t", "repo": "alpha"}, "unowned"),
    ({"repo": "/srv/hid\0b", "store": "direct"}, "unowned"),
    ({"repo": "/srv/\ud800b", "store": "direct"}, "unowned"),
    ({"key": "scope=00000000:alpha--t"}, "unowned"),
    ({"key": "local=gone:alpha--t"}, "unowned"),
    ({"key": "host:alpha--t"}, "unowned"),
    ({"key": "fleet:acme-new--t"}, "unowned"),                                   # which acme-new, no entry says
    ({"key": "fleet:alpha--t", "origin": [V]}, "unowned"),
    ({"key": "fleet:alpha--t", "origin": V.partition(":")[2]}, "unowned"),
    ({"key": "fleet:alpha--t", "args": "--origin " + V}, "unowned"),
    ({"key": "fleet:alpha--t", "args": ["--origin"]}, "unowned"),
    ({"repo": str(T / "nobodys"), "store": "direct"}, "unowned"),                # a checkout here that nothing lists
    ({"repo": str(T / "projects" / "alpha"), "store": "direct"}, "unowned"),     # its worktree, and no other host's alpha
    ({"repo": HERE + "/hid-gone", "store": "direct"}, "unowned"),                # maybe a worktree of hid's, removed
    ({"repo": THERE + "/hid-wt", "store": "direct"}, "unowned"),
    ({"repo": HERE + "/loop", "store": "direct"}, "unowned"),
    ({"repo": "~x/alpha", "store": "direct"}, "unowned"),
    ({"repo": "/srv/elsewhere/hid", "store": "direct"}, "unowned"),                                 # the umbrella vouches for no folder
    ({"repo": "../org/hid", "store": "fleet"}, "unowned"),
    ({"key": ["fleet:alpha--t"]}, "unowned"),
    ({"event": "outbox"}, "unowned"),
    # two repos of one name, and owners that disagree
    ({"key": "fleet:twin--t"}, "ambiguous"),
    ({"key": SV + ":twin--t"}, "ambiguous"),
    ({"key": "fleet:topped--t"}, "ambiguous"),                                   # org/topped's, or the top-level one's
    ({"key": "topped--t", "repo": "topped", "store": "fleet"}, "ambiguous"),
    ({"repo": HERE + "/topped", "store": "direct"}, "ambiguous"),
    ({"key": "fleet:foo---t"}, "ambiguous"),                                     # foo's or foo-'s
    ({"key": "fleet:acme-x--t"}, "ambiguous"),                                   # org/acme-x, or a glob's acme-x
    ({"key": SV + ":acme-x--t"}, "ambiguous"),
    ({"repo": TWICE + "/none"}, "ambiguous"),
    ({"key": "fleet:twin--t", "repo": "one/twin"}, (None, "one/twin")),
    ({"repo": "shared"}, "conflict"),
    ({"key": SV + ":shared--t"}, "conflict"),
    ({"key": SV + ":annex--t", "spawn": True}, "conflict"),                      # a spawn across two scopes
    ({"key": "local=vault:alpha--t", "origin": A}, "conflict"),
    ({"key": "fleet:alpha--t", "repo": "org/hid"}, "conflict"),
    ({"key": "fleet:alpha--t", "store": SV}, "conflict"),
    ({"key": "alpha--t", "qid": "fleet:plain--t"}, "conflict"),
    ({"key": "fleet:alpha--t", "qid": SV + ":alpha--t"}, "conflict"),
    ({"repo": "annex/inner", "store": "fleet"}, "conflict"),
    ({"key": "fleet:plain--t"}, "ambiguous"),                                    # org/plain's, or near's, a link to a `plain`
    ({"repo": THERE + "/org/hid/projects/alpha", "store": "direct"}, "conflict"),
    ({"repo": "/srv/pub/projects/org/hid/sub", "store": "direct"}, "conflict"),
    ({"key": SV + ":alpha--t", "repo": HERE + "/hid-gone"}, "conflict"),
    ({"repo": HERE + "/tail/wt", "store": "direct"}, "conflict"),                # alpha's, in a folder only a scope lists
    ({"repo": "tail/wt", "store": "fleet"}, "conflict"),
    ({"repo": "/srv/deep/safe/inner", "store": "direct"}, "conflict"),
    ({"repo": HERE + "/annex/wt", "store": "direct"}, "conflict"),               # a worktree of alpha
    ({"repo": HERE + "/annex/inner"}, "conflict"),                               # an open checkout in a scope's folder
]


OSS = ("alpha", "one/twin", "org/topped", "org/plain", "org/new", "/srv/pub/x", "/srv/projects/deep/y")


def write(reg):
    text = reg if isinstance(reg, str) else json.dumps(reg)
    Path(os.environ["CLAUDE_REPOS_JSON"]).write_text(text, encoding="utf-8")


def tool(*args):
    return subprocess.run([sys.executable, TOOL, *map(str, args)], capture_output=True, text=True, stdin=subprocess.DEVNULL)


class Fence(unittest.TestCase):
    def setUp(self):
        write(REGISTRY)

    def test_each_line_has_one_owner_or_none(self):
        fence = sr.Fence(common)
        for line, want in CASES:
            with self.subTest(line=line):
                try:
                    row = fence.row(line)
                    got = (row.scope, row.repo)
                except sr.LeftOut as x:
                    got = str(x)
                self.assertEqual(got, want)

    def test_a_scope_reads_its_own_alone(self):
        lines = [c[0] for c in CASES] + [None]
        owned = [(c[0], c[1]) for c in CASES if not isinstance(c[1], str)]
        want = {
            "*": [x for x, (s, _) in owned if s is None],
            "umbrella": [x for x, (s, _) in owned if s is None],
            "oss": [x for x, (s, r) in owned if s is None and r in OSS],
            "vault": [x for x, (s, _) in owned if s == "vault"],
            "annex co": [x for x, (s, _) in owned if s == "annex co"],
        }
        for scope, mine in want.items():
            with self.subTest(scope=scope):
                got = sr.Fence(common, scope).slice(lines)
                self.assertEqual([r.line for r in got.rows], mine)
                self.assertEqual((got.counts["kept"], got.counts["torn"]), (len(mine), 1))
                self.assertEqual(sum(got.counts.values()), len(lines))

    def test_two_scopes_of_one_folder_name_are_told_apart_by_neither(self):
        write({"scopes": {"annex co": {"confidential": True}, "annex_co": {"confidential": True}}})
        self.assertEqual(sr.Fence(common).slice([{"key": "local=annex_co:x--t"}]).counts["ambiguous"], 1)

    def test_the_registry_is_read_once(self):
        lines = [c[0] for c in CASES]
        want = sr.Fence(common, "vault").slice(lines).counts
        reads, real, other = [], common.read_registry, common.scope_registry
        common.read_registry = lambda *a: reads.append(1) or real(*a)
        common.scope_registry = lambda *a: self.fail("a second reader of the registry")
        try:
            fence = sr.Fence(common, "vault")
            write("torn since")
            self.assertEqual(fence.slice(lines).counts, want)
        finally:
            common.read_registry, common.scope_registry = real, other
        self.assertEqual(len(reads), 1)

    def test_a_key_no_file_system_takes_is_left_out(self):
        for reg in (REGISTRY, {"repos": {"alpha": {}}}):   # by no absolute entry's lookup, which some Pythons do not raise in
            write(reg)
            got = sr.Fence(common).slice([{"key": "fleet:alpha--\0x--t"}, {"key": "fleet:alpha--\ud800x--t"}, {"key": "fleet:alpha--t"}])
            self.assertEqual((got.counts["unowned"], got.counts["kept"]), (2, 1))

    def test_a_checkout_here_answers_one_way_by_key_and_by_path(self):
        fence, seen = sr.Fence(common), 0
        for path in [*common.PROJECTS.iterdir(), *common.PROJECTS.glob("*/*")]:
            if common.git_checkout(str(path)):
                got = []
                for repo in (str(path.relative_to(common.PROJECTS)), str(path)):
                    try:
                        got.append(fence.row({"repo": repo, "store": "fleet"})[:3])
                    except sr.LeftOut as x:
                        got.append(str(x))
                seen += 1
                with self.subTest(path=path.name):
                    self.assertEqual(*got)
        self.assertGreater(seen, 10)

    def test_an_open_scope_reads_a_linked_checkout_by_its_folder_s_key(self):
        write({**REGISTRY, "scopes": {"oss": {"repos": ["rea*"]}}})
        lines = [{"key": "fleet:real--t", "repo": "real"}, {"key": "fleet:real--t"}, {"repo": HERE + "/lnk", "store": "direct"}]
        self.assertEqual(sr.Fence(common, "oss").slice(lines).counts["kept"], 3)

    def test_a_checkout_git_does_not_answer_for_is_no_open_one(self):
        write({"repos": {"alpha": {}}, "scopes": {"oss": {"repos": ["*", "org/*"]}, "vault": {"confidential": True, "repos": ["acme-*"]}}})
        lines = [{"repo": "org/side", "store": "fleet"}, {"repo": HERE + "/org/side", "store": "direct"}]
        self.assertEqual({(r.scope, r.repo) for r in sr.Fence(common, "vault").slice(lines).rows}, {("vault", "acme-new")})
        with mock.patch.object(common, "git_checkout", return_value=None):   # out of time, or a torn config
            self.assertEqual(sr.Fence(common).slice(lines).counts["unowned"], 2)

    def test_an_open_glob_over_every_home_takes_no_scope_s_line(self):
        users = "/".join(("", "Users", "*"))
        for glob in (users, users + "/projects/*", "/*"):
            with self.subTest(glob=glob):
                write({**REGISTRY, "scopes": {**REGISTRY["scopes"], "oss": {"repos": [glob]}}})
                rows = sr.Fence(common).slice([{"repo": THERE + "/" + r, "store": "direct"} for r in ("org/hid", "alpha", "acme-new")]).rows
                self.assertEqual([r.repo for r in rows], ["alpha"])

    def test_a_damaged_byte_is_torn(self):
        path = T / "damaged.jsonl"
        path.write_bytes(b'{"repo": "hi\xff", "store": "fleet"}\n{}\n')
        self.assertEqual(list(sr.json_lines(path)), [None, {}])

    def test_a_line_nested_past_the_decoder_is_torn(self):
        path = T / "deep.jsonl"
        path.write_text("{}\n", encoding="utf-8")
        with mock.patch.object(sr.json, "loads", side_effect=RecursionError):
            self.assertEqual(list(sr.json_lines(path)), [None])


class Command(unittest.TestCase):
    def setUp(self):
        write(REGISTRY)
        self.logs = T / "logs-hid"
        self.logs.mkdir(exist_ok=True)
        lines = [json.dumps(dict(c[0], why="acme words")) for c in CASES]
        (self.logs / "queue.jsonl").write_text("\n".join(lines + ['{"key": "fleet:hid--']), encoding="utf-8")

    def test_a_registry_that_cannot_judge_is_refused(self):
        bad = ['{"scopes": {"vault"', "[]", {"scopes": []}, {"repos": [], "scopes": {}},
               {"scopes": ["vault"]}, {"scopes": {"vault": 5}},
               {"scopes": {"vault": {"confidential": "true", "repos": ["hid"]}}},
               {"scopes": {"vault": {"confidential": True, "repos": "hid"}}},
               {"scopes": {"oss": {"repos": "hid"}}}, {"scopes": {"oss": {"repos": [5]}}}]
        for reg in [None, *bad]:
            with self.subTest(reg=reg):
                os.unlink(os.environ["CLAUDE_REPOS_JSON"]) if reg is None else write(reg)
                r = tool("--logs", self.logs)
                self.assertEqual((r.returncode, r.stdout), (3, ""))
                self.assertNotIn("vault", r.stderr)
                write(REGISTRY)

    def test_what_it_says_names_nothing(self):
        runs = {0: ["--scope", "vault", "--logs", self.logs, "--moves", self.logs / "queue.jsonl"],
                3: ["--scope", "acme-gone"], 4: ["--moves", T / "acme-gone"], 2: ["--acme-gone"]}
        for code, args in runs.items():
            for extra in ([], ["--json"]):
                with self.subTest(code=code, extra=extra):
                    r = tool(*args, *extra) if code != 4 else tool("--logs", self.logs, *args, *extra)
                    self.assertEqual(r.returncode, code, r.stderr)
                    for name in ("acme", "hid", "vault", "alpha", str(T), V.partition(":")[2]):
                        self.assertNotIn(name, r.stdout + r.stderr)

    def test_a_log_that_cannot_be_reached_is_no_absence(self):
        gone, shut = T / "gone-hid", T / "shut-hid"
        gone.mkdir()
        (gone / "queue.jsonl").symlink_to(T / "moved-hid")
        shut.mkdir()
        shut.chmod(0o600)
        folders = [gone, T / "never-hid", self.logs / "queue.jsonl"] + ([shut] if os.geteuid() else [])
        for folder in folders:
            with self.subTest(folder=folder.name):
                r = tool("--logs", folder)
                self.assertEqual((r.returncode, r.stdout, r.stderr), (4, "", "step-report: an input does not read\n"))

    def test_a_log_not_here_is_no_zero(self):
        out = json.loads(tool("--logs", self.logs, "--json").stdout)
        self.assertEqual(out["inputs"]["attempts"], [None])
        self.assertEqual((out["scope_kind"], out["inputs"]["queue"][0]["torn"]), ("fleet", 1))


if __name__ == "__main__":
    for name, tree in (("acme-new", str(T / "linked")), ("alpha", str(T / "beside")), ("topped", str(T / "topped-wt"))):
        (common.PROJECTS / name).mkdir()
        for argv in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "x"], ["worktree", "add", "-q", tree]):
            subprocess.run(["git", "-C", str(common.PROJECTS / name), *argv], check=True, stdin=subprocess.DEVNULL)
    annex, far, nobodys = common.PROJECTS / "annex", T / "far-main", T / "nobodys"
    for argv in (["init", "-q", str(annex / "inner")], ["init", "-q", str(far)], ["init", "-q", str(nobodys)],
                 ["-C", str(nobodys), "commit", "-q", "--allow-empty", "-m", "x"],
                 ["-C", str(nobodys), "worktree", "add", "-q", str(T / "projects" / "alpha")],
                 ["-C", str(common.PROJECTS / "alpha"), "worktree", "add", "-q", "-b", "wt", str(annex / "wt")]):
        subprocess.run(["git", *argv], check=True, stdin=subprocess.DEVNULL)
    (common.PROJECTS / "org").mkdir()
    for path, trees in ((common.PROJECTS / "org/hid", ["hid-wt"]), (common.PROJECTS / "real", []), (common.PROJECTS / "new", []),
                        (T / "elsewhere/plain", []), (T / "elsewhere/plain-two", []), (common.PROJECTS / "plain-two", [])):
        subprocess.run(["git", "init", "-q", str(path)], check=True, stdin=subprocess.DEVNULL)
        subprocess.run(["git", "-C", str(path), "commit", "-q", "--allow-empty", "-m", "x"], check=True, stdin=subprocess.DEVNULL)
        for tree in trees:
            subprocess.run(["git", "-C", str(path), "worktree", "add", "-q", str(common.PROJECTS / tree)], check=True, stdin=subprocess.DEVNULL)
    subprocess.run(["git", "-C", str(common.PROJECTS / "acme-new"), "worktree", "add", "-q", "-b", "side", str(common.PROJECTS / "org/side")],
                   check=True, stdin=subprocess.DEVNULL)
    for tree in ("alpha-wt", "tail/wt"):
        subprocess.run(["git", "-C", str(common.PROJECTS / "alpha"), "worktree", "add", "-q", "-b", tree.replace("/", "-"),
                        str(common.PROJECTS / tree)], check=True, stdin=subprocess.DEVNULL)
    (common.PROJECTS / "far").symlink_to(far)
    (common.PROJECTS / "lnk").symlink_to(common.PROJECTS / "real")
    (common.PROJECTS / "near").symlink_to(T / "elsewhere/plain")
    (common.PROJECTS / "old").symlink_to(common.PROJECTS / "new")
    (common.PROJECTS / "side").mkdir()
    (common.PROJECTS / "side/lk").symlink_to(T / "elsewhere/plain-two")
    (common.PROJECTS / "loop").symlink_to(common.PROJECTS / "loop")
    unittest.main(argv=[sys.argv[0]])
