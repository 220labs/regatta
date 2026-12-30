"""step-report's fence and captures (queue-root-cause S20, S21): run by step-report.sh, which owns the HOME, config and registry."""
import collections
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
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
import step_capture as sc  # noqa: E402
import step_report as sr  # noqa: E402
import step_timeline  # noqa: E402
import step_verdict as sv  # noqa: E402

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
    ({"repo": "safe", "store": "fleet"}, ("vault", "/srv/deep/safe")),           # one spelling a repo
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

    def test_it_counts_the_window_s_runs_and_stops(self):
        folder = T / "timeline"
        folder.mkdir()
        own = {"store": "fleet", "repo": HERE + "/alpha", "branch": "claude/x/t", "job_id": "j", "attempt": "a1", "lease_n": 1}
        (folder / "attempts.jsonl").write_text("".join(json.dumps({**own, **x}) + "\n" for x in (
            {"t": T0 + 20, "event": "attempt"}, {"t": T0 + 30, "event": "confirmed"},
            {"t": T0 + 95, "event": "failed", "attempt": "a2", "lease_n": 2, "gate": "no-branch"})), encoding="utf-8")
        line = {"key": "fleet:alpha--t", "id": "e", "job_id": "j", "host": "one"}
        moves = [{"at": T0 + 10, "move": "put", "state": "queued", "repo": "alpha", "branch": "claude/x/t"},
                 {"at": T0 + 90, "move": "word", "op": "settle", "was": "running", "state": "parked", "lease": 1, "code": "cap review"}]
        (folder / "moves.jsonl").write_text("".join(json.dumps({**line, "uid": "u%d" % i, **x}) + "\n" for i, x in enumerate(moves)), encoding="utf-8")
        for since, until, want in ((T0, T0 + 99, [1, 1, 1, 1]), (T0 + 40, T0 + 95, [0, 0, 1, 1]), (T0 + 91, T0 + 99, [0, 1, 0, 1])):
            r = tool("--logs", folder, "--moves", folder / "moves.jsonl", "--since", since, "--until", until, "--json")
            got = json.loads(r.stdout)["timeline"]
            self.assertEqual(([got[k] for k in ("runs", "failed", "stops", "standing")], got["unread"], got["unseen"]), (want, 0, 0))
        for extra in (["--moves", folder / "moves.jsonl"], []):
            args = ("--logs", folder, *extra, "--since", T0, "--until", T0 + 99)
            out, text = json.loads(tool(*args, "--json").stdout), tool(*args)
            self.assertEqual((out["verdict"]["result"], out["verdict"]["why"], out["verdict"]["window"]),
                             ("unread", ["coverage", "few"], {"since": T0, "until": T0 + 99, "cutoff": T0 + 99}))
            self.assertEqual((len(out["goals"]), out["goals"]["G4_parks_no_wake"], "G4_parks_no_wake" in out["pending"]), (11, None, True))
            self.assertEqual(out["stops"] and out["stops"]["gates"], {"cap-review": 1} if extra else None)
            self.assertEqual((text.returncode, text.stderr), (0, ""))
            self.assertIn("verdict: unread (coverage few), 0 of 0 judged stops", text.stdout)
            self.assertIn("stops: %s" % ("n 1, gates (cap-review 1)" if extra else "not here"), text.stdout)


DAY = 86400
T0 = 1798156800   # 2026-12-25T00:00Z


def move(uid, at, host="one", move="claim", **kw):
    return {"uid": uid, "at": at, "host": host, "move": move, "key": "fleet:alpha--t", "why": "acme words", **kw}


def receipt(n, t, event="attempt"):
    return {"attempt": "a%d" % n, "t": t, "event": event, "store": "fleet", "repo": HERE + "/alpha-wt"}


class Fortnight(unittest.TestCase):
    """Captures on two hosts, `one` and `two`, over a ledger the case holds."""

    def setUp(self):
        write(REGISTRY)
        self.base = Path(tempfile.mkdtemp(dir=T))
        self.lost = b"FINDING 2027-01-07 one: 1 of this host's 1 line(s) are missing from the ref (an older writer)\n"
        self.home, self.ledger, self.exits, self.held = "aa11", [], {}, None   # None: the audit compares every day the host wrote

    def run_queue(self, args):
        code = self.exits.get("audit" if "--audit" in args else "json", 0)
        since = int(args[args.index("--since") + 1]) if "--since" in args else 0
        self.asked = args
        def day(x):
            return time.strftime("%Y-%m-%d", time.gmtime(x["at"]))
        if "--audit" in args and code in (4, None):   # as cmd_moves, which then prints on stderr alone
            return code, b""
        if "--audit" in args:
            host, now = self.asker
            days = collections.Counter(day(x) for x in self.ledger if x["host"] == host and x["at"] <= now)
            held = "".join("%s %s: the ref holds this host's %d line(s)\n" % (d, host, n) for d, n in sorted(days.items())).encode()
            return code, b"home %s\n" % self.home.encode() + (held if self.held is None else self.held) + (self.lost if code == 3 else b"")
        return code, b"".join(json.dumps({**x, "day": day(x)}).encode() + b"\n" for x in self.ledger if x["at"] >= since)

    def take(self, host, at, logs=True, scope="*", took=0):
        """HOST's capture that answers up to AT, its logs as they stand (LOGS), else as they were; its audit TOOK so long."""
        at += sc.SETTLE if at > T0 else 0
        folder = self.base / host
        folder.mkdir(exist_ok=True)
        if logs:
            (folder / "attempts.jsonl").write_text("".join(json.dumps(receipt(i, T0 + i * DAY)) + "\n" for i in range(30) if T0 + i * DAY <= at))
            (folder / "queue.jsonl").write_text(json.dumps({"event": "ended", "key": "fleet:alpha--t", "at": T0, "why": "acme words"}) + "\n")
        fence, self.asker = sr.Fence(common, scope), (host, at)
        return sc.take(fence, folder, sc.roots(fence, folder)[0], host, at, self.run_queue, lambda: at + took)

    def read(self, since=T0, until=T0 + 14 * DAY, moves=(), scope="*"):
        got = sc.load(sr.Fence(common, scope), [p for p in sorted(self.base.iterdir()) if p.is_dir()], moves)
        return got, sc.coverage(got, since, until)

    def fortnight(self, hosts=("one", "two"), days=(0, 7, 14)):
        self.ledger = [move("%s%d" % (h, d), T0 + d * DAY + 60, h) for h in ("one", "two") for d in range(21)]
        for d in days:
            for h in hosts:
                self.take(h, T0 + d * DAY)

    def why(self, cov):
        return [k for k, n in cov["writers"].items() if n and k != "covered"]

    def test_a_fortnight_both_writers_captured_is_complete(self):
        self.fortnight()
        got, cov = self.read()
        self.assertEqual((cov["complete"], cov["moves"], cov["writers"]["covered"]), (True, True, 2))
        self.assertEqual((len(got.rows["moves"]), len({r.line["uid"] for r in got.rows["moves"]})), (42, 42))
        self.assertEqual((len(got.rows["attempts"]), len(got.rows["queue"])), (15, 1))   # the overlaps are one line each
        self.assertNotIn("words", json.dumps([r.line for rows in got.rows.values() for r in rows]))
        self.assertEqual({r.line["repo"] for r in got.rows["attempts"]}, {"alpha"})      # as another host's fence can read it

    def test_a_captured_fortnight_has_a_verdict(self):
        self.ledger = [move("%s%d" % (h, d), T0 + d * DAY + 60, h) for h in ("one", "two") for d in range(21)]
        for i in range(20):
            own = {"id": "e%d" % i, "job_id": "j%d" % i, "branch": "claude/x/t%d" % i, "key": "fleet:alpha--t%d" % i}
            self.ledger += [move("p%d" % i, T0 + 2 * DAY + i, move="word", was="running", state="parked", code="cap review", **own),
                            move("w%d" % i, T0 + 2 * DAY + i + 60, move="put", op="put", state="queued", repo="alpha", actor="person" if i < 11 else "tick", **own)]
        for d in (0, 7, 14):
            for h in ("one", "two"):
                self.take(h, T0 + d * DAY)
        until = T0 + 14 * DAY
        got, cov = self.read(until=until)
        said = sv.report(got, step_timeline.build(got, until), T0, until, until, cov)["verdict"]
        self.assertEqual((said["result"], said["numerator"], said["denominator"], said["coverage"], said["unplaced"]),
                         ("pass", 11, 20, True, {"moves": 0.0, "attempts": 0.0}))

    def test_a_fortnight_is_published_by_a_person_s_call_alone(self):
        """The command whole, its peers stand-ins: what it reads is what it publishes. No skipper lives here, so a miss stays owed."""
        report = common.load_source("step_report_tool", TOOL)
        calls, rows, now = [], {}, T0 + 15 * DAY
        def peer(name, args, seconds, env):
            calls.append((name, *args))
            if args[1] == "publish":
                rows["s1"] = {"state": "verified", "result": args[args.index("--result") + 1], "rollout": T0, "until": T0 + 14 * DAY, "owed": [T0 + 14 * DAY], "sent_until": 0}
            return 0, json.dumps({"word": "oss", "receipts": rows}) if args[1] == "receipt" else "published", ""
        def asked(*args):
            calls.clear()
            env = {k: v for k, v in os.environ.items() if k not in (*common.UNATTENDED_NAMES, "AUTOFINISH_CALLER_UNATTENDED", "SKIPPER_SCOPE", "WEEKLY_RUN",
                                                                    "DISPATCH_WIP_UNATTENDED", "DISPATCH_DEPTH", "CLAUDE_CODE_SESSION_ATTENDED",
                                                                    "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS")}
            argv = ["step-report", *(x for h in ("one", "two") for x in ("--logs", str(self.base / h))), "--scope", "oss", "--since", str(T0), "--json", *args]
            with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(sys, "argv", argv), mock.patch.object(report, "peer", peer), \
                    mock.patch.object(report, "time", mock.Mock(time=lambda: now)), mock.patch.object(report, "HERE", self.base / "here"), \
                    mock.patch("sys.stdout", io.StringIO()) as out, mock.patch("sys.stderr", io.StringIO()) as err:
                return report.main(), json.loads(out.getvalue() or "null"), err.getvalue(), [c[c.index("--result") + 1] for c in calls if "publish" in c]
        for people, want in ((11, "pass"), (10, "fail"), (None, "unread")):
            with self.subTest(want=want):
                self.setUp()
                rows.clear()
                self.ledger = [move("%s%d" % (h, d), T0 + d * DAY + 60, h) for h in ("one", "two") for d in range(21)]
                for i in range(20 if people else 3):
                    own = {"id": "e%d" % i, "job_id": "j%d" % i, "branch": "claude/x/t%d" % i, "key": "fleet:alpha--t%d" % i}
                    self.ledger += [move("p%d" % i, T0 + 2 * DAY + i, move="word", was="running", state="parked", code="cap review", **own),
                                    move("w%d" % i, T0 + 2 * DAY + i + 60, move="put", op="put", state="queued", repo="alpha", actor="person" if i < (people or 0) else "tick", **own)]
                for d in (0, 7, 14):
                    for h in ("one", "two"):
                        self.take(h, T0 + d * DAY)
                code, out, err, wrote = asked()
                self.assertEqual((code, out["verdict"]["result"], wrote, calls), (0, want, [], []), err)   # the report alone
                code, out, err, wrote = asked("--write-limit", "--rollout", str(T0))
                self.assertEqual((code, out["verdict"]["result"], wrote), ({"pass": 0, "fail": 5, "unread": 4}[want], want, [] if want == "unread" else [want]), err)
                self.assertEqual([p.name for p in (self.base / "here").rglob("*.json")], ["tug-s1-oss-%d.json" % (T0 + 14 * DAY)] if want == "fail" else [])
        now = T0 + 14 * DAY - 1   # it has not closed
        self.assertEqual(asked("--write-limit", "--rollout", str(T0))[::3], (2, []))

    def test_what_stands_is_as_of_the_newest_capture_and_a_named_scope_s_loss_is_its_own(self):
        at = int(time.time()) - 2 * DAY   # captures come twice a week, and the report is asked any day
        own = {"id": "e", "job_id": "j", "branch": "claude/x/t", "key": "fleet:alpha--t"}
        self.ledger = [move("p", at - 7200, move="put", op="put", state="queued", repo="alpha", actor="session", **own),
                       move("w", at - 600, move="word", was="running", state="parked", code="cap review", **own),
                       move("x", at - 500, move="put", key="fleet:twin--t")] + [move("q%d" % i, at - 400, "two", key="fleet:near--t") for i in range(60)]   # another scope's
        taken = self.take("one", at)
        for scope, share in (("*", 0.0159), ("umbrella", 0.0159), ("oss", 0.3333)):
            out = json.loads(tool("--logs", self.base / "one", "--scope", scope, "--json").stdout)
            self.assertEqual((out["verdict"]["window"]["cutoff"], out["stops"]["open"], out["verdict"]["denominator"]), (taken.at, {"n": 1, "over_1h": 0}, 0))
            self.assertEqual((scope, out["verdict"]["unplaced"]["moves"]), (scope, share))
        self.assertIn("counted as of %s" % time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(taken.at)), tool("--logs", self.base / "one").stdout)

    def test_a_window_the_captured_moves_do_not_reach_has_none_not_zero(self):
        at = int(time.time()) - 2 * DAY
        own = {"id": "e", "job_id": "j", "branch": "claude/x/t", "key": "fleet:alpha--t"}
        def ledger(end):
            return [move("p", end - 7200, move="put", op="put", state="queued", repo="alpha", actor="session", **own),
                    move("w", end - 600, move="word", was="running", state="parked", code="cap review", **own)]
        self.ledger = ledger(at)
        self.take("one", at)
        live = [{**receipt(90, int(time.time()) - 7000, e), "actor": "session"} for e in ("attempt", "confirmed")]
        with open(self.base / "one/attempts.jsonl", "a") as f:
            f.write("".join(json.dumps(x) + "\n" for x in live))
        out = json.loads(tool("--logs", self.base / "one", "--days", 1, "--json").stdout)
        self.assertEqual((out["stops"], out["person"], out["steps"], out["starts"]["session"], out["timeline"]["runs"]), (None, None, None, 1, 1))
        self.assertGreater(out["verdict"]["window"]["cutoff"], out["window"]["since"])
        self.assertEqual([out["timeline"][k] for k in ("unread", "stops", "unseen", "standing")], [None] * 4)
        self.assertIn("stops unknown", tool("--logs", self.base / "one", "--days", 1).stdout)
        self.setUp()
        self.exits, self.ledger = {"json": 5, "audit": 5}, ledger(at - 2 * DAY)   # a copy fetched two days before the capture
        self.assertEqual(self.take("one", at).moves, "cached")
        out = json.loads(tool("--logs", self.base / "one", "--json").stdout)
        self.assertEqual((out["verdict"]["window"]["cutoff"], out["stops"]["open"]), (at - 2 * DAY - 599, {"n": 1, "over_1h": 0}))

    def test_a_cached_copy_is_known_up_to_its_last_line_whoever_s_it_is(self):
        now = int(time.time())
        own = {"id": "e", "job_id": "j", "branch": "claude/x/t", "key": "fleet:alpha--t"}
        def stop(at):
            return [move("p", at - 7200, move="put", op="put", state="queued", repo="alpha", actor="session", **own),
                    move("w", at, move="word", was="running", state="parked", code="cap review", **own)]
        def said(*args):
            out = json.loads(tool("--logs", self.base / "one", *args, "--json").stdout)
            return out["verdict"]["window"]["cutoff"], out["stops"]["open"]
        self.ledger = [move("a", now - 5 * DAY, key="fleet:alpha--x")]
        self.take("one", now - 4 * DAY)   # read, before the window
        self.ledger += stop(now - DAY - 600)
        self.exits = {"json": 5, "audit": 5}
        self.assertEqual(self.take("one", now - DAY).moves, "cached")
        for days in (3, 13):
            self.assertEqual(said("--days", days), (now - DAY - 599, {"n": 1, "over_1h": 0}))
        self.setUp()
        self.exits, self.ledger = {"json": 5, "audit": 5}, [*stop(now - 5 * DAY), move("z", now - 7200, key="fleet:near--t")]
        self.take("one", now - 3600)
        for scope in ("*", "oss"):   # the last line is another scope's
            self.assertEqual((scope, said("--scope", scope)), (scope, (now - 7199, {"n": 1, "over_1h": 1})))

    def test_a_torn_copy_takes_the_cutoff_no_further_than_a_whole_read(self):
        now = int(time.time())
        own = {"id": "e", "job_id": "j", "branch": "claude/x/t", "key": "fleet:alpha--t"}
        self.ledger = [move("a", now - 6 * DAY, key="fleet:alpha--x")]
        whole = self.take("one", now - 5 * DAY)
        self.ledger += [move("w", now - 3 * DAY, move="word", was="running", state="parked", code="cap review", **own), move("b", now - 2 * DAY, key="fleet:alpha--x")]
        answer = self.run_queue
        with mock.patch.object(self, "run_queue", side_effect=lambda args: (0, answer(args)[1] + (b"" if "--audit" in args else b'{"uid": "k", "at"\n'))):
            self.assertEqual(self.take("one", now - 2 * DAY + 60).moves, "torn")   # the line lost may be the one that woke it
        out = json.loads(tool("--logs", self.base / "one", "--json").stdout)
        self.assertEqual((out["verdict"]["window"]["cutoff"], out["stops"]["n"]), (whole.at, 0))
        self.exits = {"json": 5, "audit": 5}   # beside it, a cached copy tells up to its own last line, not the torn one's
        for i, (last, cutoff, stops) in enumerate(((now - 6 * DAY, whole.at, 0), (now - 4 * DAY, now - 4 * DAY + 1, 0), (now - 3 * DAY + 60, now - 3 * DAY + 61, 1))):
            self.ledger = [move("a", now - 6 * DAY, key="fleet:alpha--x"), *([move("c%d" % i, last, key="fleet:alpha--x")] if i else [])]
            self.assertEqual(self.take("one", now - DAY + i).moves, "cached")
            out = json.loads(tool("--logs", self.base / "one", "--json").stdout)
            self.assertEqual((i, out["verdict"]["window"]["cutoff"], out["stops"]["n"]), (i, cutoff, stops))

    def test_three_weeks_join_and_no_single_read_proves_them(self):
        self.fortnight(days=(0, 7, 14, 21))
        self.assertTrue(self.read(until=T0 + 21 * DAY)[1]["complete"])
        self.assertFalse(self.read(until=T0 + 21 * DAY + 1)[1]["moves"])
        self.setUp()
        self.fortnight(days=(21,))
        got, cov = self.read(until=T0 + 21 * DAY)
        self.assertEqual((cov["complete"], cov["moves"], cov["writers"]["late"]), (False, False, 2))

    def test_a_window_takes_its_first_second_and_not_its_last(self):
        self.ledger = [move("a", T0 - 1, "zero"), move("b", T0, "one"), move("c", T0 + DAY, "two")]
        self.take("one", T0)
        self.take("one", T0 + DAY)
        cov = self.read(until=T0 + DAY)[1]
        self.assertEqual((cov["complete"], sum(cov["writers"].values())), (True, 1))   # midnight's own, no other day's
        self.assertEqual(self.read(until=T0 + DAY + 1)[1]["writers"]["missing"], 1)
        self.assertEqual(self.read(since=T0 - 1, until=T0 + DAY)[1]["writers"], {"covered": 0, "missing": 1, "late": 1, "unaudited": 0, "gap": 0})

    def test_a_missing_writer_or_week_is_no_whole_window(self):
        self.fortnight(hosts=("one",))
        self.assertEqual(self.why(self.read()[1]), ["missing"])
        self.setUp()
        self.fortnight(days=(0, 14))   # the second reaches back 12 days
        cov = self.read()[1]
        self.assertEqual((cov["complete"], cov["moves"]), (False, False))

    def test_an_old_or_torn_or_unanswered_read_covers_nothing(self):
        for exits, moves, audit in (({"json": 5}, "cached", "clean"), ({"json": 4}, "unread", "clean"), ({"json": None}, "unread", "clean"),
                                    ({"audit": 5}, "read", "cached"), ({"audit": 3}, "read", "finding"), ({"audit": 4}, "read", "unread")):
            with self.subTest(exits=exits):
                self.setUp()
                self.fortnight(days=(0, 7))
                self.exits = exits
                self.assertEqual([self.take(h, T0 + 14 * DAY)[4:6] for h in ("one", "two")], [(moves, audit)] * 2)
                got, cov = self.read()
                self.assertEqual((cov["complete"], cov["moves"], self.why(cov)), (False, moves == "read" and audit != "unread", ["unaudited"]))
                self.exits = {}
                for h in ("one", "two"):   # the next good one reaches back over it
                    self.take(h, T0 + 15 * DAY)
                self.assertTrue(self.read()[1]["complete"])
        with mock.patch.object(self, "run_queue", return_value=(0, b'{"uid": "x", "at"\n')):
            self.assertEqual(self.take("one", T0 + 16 * DAY).moves, "torn")

    def test_a_finding_of_something_else_leaves_the_lines_audited(self):
        for lost in (b"FINDING the hosts ref does not read (x): which hosts are on protocol 4 is unknown\n",
                     self.lost.replace(b"2027-01-07", b"2026-12-26")):   # a day older than what the capture holds
            self.setUp()
            self.fortnight(days=(0, 7))
            self.exits, self.lost = {"audit": 3}, lost
            self.assertEqual([self.take(h, T0 + 14 * DAY)[4:6] for h in ("one", "two")], [("read", "noted")] * 2)
            self.assertTrue(self.read()[1]["complete"])
            self.held = b""
            self.assertEqual(self.take("one", T0 + 15 * DAY).audit, "no-copy")

    def test_a_day_the_audit_did_not_compare_is_no_copy(self):
        self.fortnight(hosts=("one",), days=(0, 7))
        for i, day in enumerate((b"2027-01-07", b"2026-12-01")):   # one day of twelve, or one older than them all
            self.held = day + b" one: the ref holds this host's 1 line(s)\n"
            self.assertEqual(self.take("one", T0 + 14 * DAY + i).audit, "no-copy")
        self.held, self.ledger = b"", [move("a", T0 + 15 * DAY, "one")]   # the day's first line, pushed after the audit
        self.assertEqual(self.take("one", T0 + 15 * DAY).audit, "clean")

    def test_a_line_that_never_came_back_is_not_made_good(self):
        for came, held, later, why in ((False, True, 0, ["unaudited"]), (False, True, 1, ["unaudited"]), (False, True, 3, ["unaudited"]),
                                       (True, True, 0, []), (True, True, 1, []), (False, False, 0, [])):
            self.setUp()
            self.ledger = [move("o%d" % d, T0 + d * DAY + 60) for d in range(14)]
            gone = move("gone", T0 + 7 * DAY + 90)
            for d in (0, 3, 7, 10, 14):
                self.exits, self.lost = {"audit": 3} if d == 7 else {}, b"FINDING 2027-01-01 one: 1 of this host's 2 line(s) are missing from the ref (x)\n"
                if d == 10:   # LATER lines of the finding's own day make up for none
                    self.ledger += [gone] * came + [move("l%d" % i, T0 + 7 * DAY + 3600 + i) for i in range(later)]
                c = self.take("one", T0 + d * DAY)
                if d == 7:
                    self.assertEqual((c.audit, c.lacked, c.listed["2027-01-01"]), ("finding", {"2027-01-01": 2}, [T0 + 7 * DAY + 60]))
            cov = self.read(since=T0 if held else T0 + 8 * DAY)[1]   # it is no line of a window that opens after its day
            self.assertEqual((cov["complete"], self.why(cov)), (not why, why))

    def test_a_line_the_audit_counted_after_the_capture_began_can_come_back(self):
        for took, why in ((10, []), (3, ["unaudited"])):   # made 5 s in: before the audit had answered, or since
            self.setUp()
            self.ledger = [move("o%d" % d, T0 + d * DAY + 60) for d in range(14)]
            for d in (0, 3, 7, 10, 14):
                self.exits, self.lost = {"audit": 3} if d == 7 else {}, b"FINDING 2027-01-01 one: 1 of this host's 2 line(s) are missing from the ref (x)\n"
                if d == 10:
                    self.ledger.append(move("late", T0 + 7 * DAY + sc.SETTLE + 5))
                self.take("one", T0 + d * DAY, took=took if d == 7 else 0)
            cov = self.read()[1]
            self.assertEqual((cov["complete"], self.why(cov)), (not why, why))

    def test_a_host_that_ran_and_never_read_the_ledger_is_a_writer(self):
        self.ledger = [move("o%d" % d, T0 + d * DAY + 60) for d in range(14)]
        for logs, exits, why, back in ((True, {"audit": 4, "json": 4}, ["unaudited"], ["unaudited"]),   # it cannot say its home was this one
                                       (True, {"audit": 5, "json": 5}, ["unaudited"], []),   # one good read reaches back
                                       (True, {"audit": 4}, ["unaudited"], ["unaudited"]), (True, {"audit": 5}, ["unaudited"], []),
                                       (True, {"audit": None}, ["unaudited"], ["unaudited"]), (False, {"audit": 4, "json": 4}, [], [])):   # with no log it ran nothing
            shutil.rmtree(self.base)
            self.base.mkdir()
            for d in (0, 3, 7, 10, 14):
                self.exits = {}
                self.take("one", T0 + d * DAY)
                self.exits = exits
                self.take("two", T0 + d * DAY, logs=logs)
            cov = self.read(since=T0 + 60)[1]
            self.assertEqual((cov["complete"], cov["moves"], self.why(cov)), (not why, True, why))
            self.exits = {}
            self.take("two", T0 + 14 * DAY + 60, logs=logs)
            self.assertEqual(self.why(self.read(since=T0 + 4 * DAY)[1]), back, exits)

    def test_a_scope_s_node_local_work_is_in_no_moves_log(self):
        fence = sr.Fence(common, "vault")
        self.ledger = [move("o%d" % d, T0 + d * DAY + 60, key=SV + ":hid--t", origin=V) for d in range(14)]
        for exits, why in (({"audit": 4, "json": 4}, ["unaudited"]), ({}, [])):   # `two` has no checkout of the scope's queue, or has one
            shutil.rmtree(self.base)
            self.base.mkdir()
            for d in (0, 7, 14):
                for host, store in (("one", SV), ("two", "local=vault")):
                    self.exits, self.asker = {} if store == SV else exits, (host, T0 + d * DAY + sc.SETTLE)
                    logs, root = self.base / host, self.base / ("captures-" + host)
                    logs.mkdir(exist_ok=True)
                    ran = [{**receipt(i, T0 + i * DAY + 70), "attempt": "%s%d" % (host, i), "store": store, "repo": "org/hid"} for i in range(d + 1)]
                    (logs / "attempts.jsonl").write_text("".join(json.dumps(x) + "\n" for x in ran))
                    (logs / "queue.jsonl").write_text("".join(json.dumps({"event": "claimed", "host": host, "key": store + ":hid--t", "at": x["t"]}) + "\n" for x in ran))
                    sc.take(fence, logs, root, *self.asker, self.run_queue, lambda: 0)
            got = sc.load(fence, [self.base / "captures-one", self.base / "captures-two"], [])
            cov = sc.coverage(got, T0 + 3600, T0 + 14 * DAY)
            self.assertEqual((cov["complete"], cov["writers"]["covered"], self.why(cov), cov["local"]), (False, 1, why, 26))   # 13 receipts, 13 events
        self.assertEqual(sc.coverage(got, T0 + 14 * DAY + 100, T0 + 14 * DAY + 200)["local"], 0)

    def test_a_capture_that_cannot_say_its_home_reaches_back_over_none(self):
        theirs = [move("t%d" % d, T0 + d * DAY + 60, "two") for d in range(5)]   # a writer nobody captured
        for new, moves, missing in ((False, True, 1), (True, False, 0)):   # on a new home its lines are not there to miss
            shutil.rmtree(self.base)
            self.base.mkdir()
            for d in (0, 3, 7, 8):
                self.home = "bb22" if new and d > 3 else "aa11"
                self.exits = {"audit": 4} if d == 7 else {}
                self.ledger = [] if new and d > 3 else [x for x in theirs if x["at"] <= T0 + d * DAY]
                self.take("one", T0 + d * DAY)
            cov = self.read(since=T0 + 3 * DAY + 3600, until=T0 + 7 * DAY)[1]
            self.assertEqual((cov["complete"], cov["moves"], cov["writers"]["missing"]), (False, moves, missing))

    def test_another_home_s_lines_make_no_day_good(self):
        noon = T0 + 7 * DAY + 43200
        for missing in (True, False):
            shutil.rmtree(self.base)
            self.base.mkdir()
            old, new = [move("a%d" % i, T0 + 7 * DAY + 60 + i) for i in range(3)], [move("b", noon + 3000)]
            for at, home, ledger in ((T0, "aa11", []), (noon - 3000, "aa11", old), (noon, "bb22", []), (noon + 4000, "bb22", new),
                                     (T0 + 10 * DAY, "bb22", new), (T0 + 14 * DAY, "bb22", new)):
                self.home, self.ledger = home, ledger
                self.exits, self.lost = {"audit": 3} if missing and at == noon + 4000 else {}, b"FINDING 2027-01-01 one: 1 of this host's 2 line(s) are missing from the ref (x)\n"
                self.take("one", at)
            cov = self.read(since=noon + 2000)[1]
            self.assertEqual((cov["complete"], self.why(cov)), (not missing, ["unaudited"] * missing))

    def test_a_new_home_s_ledger_says_nothing_of_the_old_one_s_days(self):
        for new, why in (("aa11", []), ("bb22", ["unaudited"])):
            self.setUp()
            self.ledger = [move("o%d" % d, T0 + d * DAY + 60) for d in range(14)]
            for d in (0, 3, 7, 10, 14):
                if d == 7:
                    self.home = new
                    self.ledger = [x for x in self.ledger if x["at"] > T0 + 5.5 * DAY or new == "aa11"]
                self.take("one", T0 + d * DAY)
            self.assertEqual([self.why(self.read(since=T0 + d * DAY)[1]) for d in (1, 8)], [why, []])
            self.assertEqual(self.read()[1]["moves"], not why)

    def test_a_first_capture_that_knew_no_home_hides_no_change(self):
        self.ledger = [move("o%d" % d, T0 + d * DAY + 60) for d in range(14)]
        for d in (0, 3, 7, 10, 14):
            self.home, self.exits = ("", {"audit": 4, "json": 4}) if d == 0 else ("bb22", {})
            if d == 3:   # the new home's ledger lacks the days before it
                self.ledger = [x for x in self.ledger if x["at"] > T0 + 2.5 * DAY]
            self.take("one", T0 + d * DAY)
        got, cov = self.read()
        self.assertEqual(([c.home for c in got.captures[:2]], self.why(cov), cov["complete"]), (["", "bb22"], ["unaudited"], False))
        self.assertTrue(self.read(since=T0 + 4 * DAY)[1]["complete"])

    def test_one_or_two_captures_lost_in_a_row_leave_no_gap(self):
        for days, whole in (((0, 3, 7, 14), True), ((0, 3, 14), True), ((0, 14), False)):   # Mondays and Thursdays
            self.setUp()
            self.fortnight(days=days)
            self.assertEqual(self.read()[1]["complete"], whole, days)

    def test_a_clean_audit_beside_an_unread_ledger_proves_nothing(self):
        self.fortnight(days=(0, 7))
        self.take("two", T0 + 14 * DAY)
        self.ledger.append(move("late", T0 + 13 * DAY, "one"))   # pushed after two's read
        self.exits = {"json": 4}
        self.assertEqual(self.take("one", T0 + 14 * DAY)[4:6], ("unread", "clean"))
        cov = self.read()[1]
        self.assertEqual((cov["complete"], cov["moves"], self.why(cov)), (False, True, ["unaudited"]))

    def test_a_capture_right_at_the_cutoff_is_too_soon(self):
        self.fortnight(days=(0, 7))
        for h in ("one", "two"):
            self.take(h, T0 + 14 * DAY + 1 - sc.SETTLE)
        self.assertEqual((self.read()[1]["complete"], self.read()[1]["moves"]), (False, False))
        self.take("two", T0 + 14 * DAY)   # the ledger is whole then, but nothing says one's own last lines are on it
        cov = self.read()[1]
        self.assertEqual((cov["complete"], cov["moves"], self.why(cov)), (False, True, ["unaudited"]))

    def test_a_listing_without_the_lines_the_audit_found_is_short(self):
        self.fortnight(hosts=("one",), days=(0, 7))
        whole, self.ledger = self.ledger, []   # an older writer's commit between the two calls dropped the log
        self.held = b"2027-01-07 one: the ref holds this host's 3 line(s)\n"
        self.assertEqual(self.take("one", T0 + 14 * DAY)[4:6], ("short", "clean"))
        self.assertFalse(self.read()[1]["complete"])
        self.held = b"2026-12-26 one: the ref holds this host's 3 line(s)\n"   # older than what this one holds
        self.assertEqual(self.take("one", T0 + 15 * DAY).moves, "read")
        self.ledger = [x for x in whole if x["host"] == "one"]
        self.held = b"2027-01-07 one: the ref holds this host's 3 line(s)\n"
        self.assertEqual(self.take("one", T0 + 16 * DAY).moves, "read")

    def test_a_captures_folder_it_may_not_read_is_refused(self):
        self.fortnight()
        root = self.base / "one" / sc.ROOT
        for shut in (root, min(root.iterdir())):
            real = os.stat, os.listdir
            def no(call):
                def f(p, *a, **kw):
                    if str(p).startswith(str(shut) + "/") or (call is real[1] and str(p) == str(shut)):
                        raise PermissionError(13, "shut")
                    return call(p, *a, **kw)
                return f
            with mock.patch.object(sc.os, "stat", no(real[0])), mock.patch.object(sc.os, "listdir", no(real[1])):
                self.assertRaises(sr.Refused, sc._captures, self.base / "one")
        self.assertEqual(len(sc._captures(self.base / "one")), 3)
        self.assertEqual(len(sc._captures(root)), 3)
        self.assertEqual(sc._captures(min(root.iterdir())), [min(root.iterdir())])

    def test_a_writer_needs_its_logs(self):
        for at in (T0 + 60, T0 - 60):   # a run claimed before the window ends in it
            self.setUp()
            self.ledger = [move("a", at, "one"), move("c", T0 + 90, "one", move="word"), move("b", T0 + 60, "two", move="put")]
            for d in (0, 7, 14):
                for h in ("one", "two"):
                    self.take(h, T0 + d * DAY)
                    (self.base / h / "attempts.jsonl").unlink()
            for h in ("one", "two"):   # `two` only put, so it has no receipts to miss
                for c in (self.base / h / sc.ROOT).iterdir():
                    got = json.loads((c / sc.MANIFEST).read_text())
                    got["first"]["attempts"], got["counts"]["attempts"] = None, None
                    del got["sha256"]["attempts"]
                    (c / sc.MANIFEST).write_text(json.dumps(got))
            self.assertEqual((self.why(self.read()[1]), self.read()[1]["writers"]["covered"]), (["gap"], 1))
        self.setUp()
        self.ledger = [move("b", T0 + 60, "two", move="put")]
        for d in (0, 7, 14):
            self.take("two", T0 + d * DAY, logs=False)
        self.assertEqual(self.why(self.read()[1]), ["gap"])   # a put is an event of its queue.jsonl

    def test_a_claim_before_the_first_capture_owes_no_receipt(self):
        for claims, why in (((-5,), []), ((-5, 3), ["gap"])):
            self.setUp()
            self.ledger = [move("a%d" % d, T0 + d * DAY, "one") for d in claims] + [move("p", T0 + 60, "one", move="put")]
            (self.base / "one").mkdir()
            (self.base / "one/queue.jsonl").write_text(json.dumps({"event": "enqueued", "key": "fleet:alpha--t", "at": T0 - 9 * DAY}) + "\n")
            for d in (0, 7, 14):
                self.take("one", T0 + d * DAY, logs=False)
            self.assertEqual(self.why(self.read()[1]), why)

    def test_an_end_whose_log_is_there_or_gone(self):
        def why(claims, logs):
            """CLAIMS' days, on one host; LOGS: what its attempts.jsonl holds from each day on, None for no file."""
            self.setUp()
            (self.base / "one").mkdir()
            self.ledger = [move("c%s" % d, int(T0 + d * DAY)) for d in claims] + [move("p", T0 + 8 * DAY, move="put")]
            (self.base / "one/queue.jsonl").write_text(json.dumps({"event": "enqueued", "key": "fleet:alpha--t", "at": T0 - 9 * DAY}) + "\n")
            path = self.base / "one/attempts.jsonl"
            for d in (0, 3, 7, 10, 14, 17):
                rows = next(x for at, x in sorted(logs.items(), reverse=True) if at <= d)
                path.unlink(missing_ok=True)
                if rows is not None:
                    path.write_text("".join(json.dumps(receipt(n, int(T0 + at * DAY), ev)) + "\n" for n, at, ev in rows))
                self.take("one", T0 + d * DAY, logs=False)
            return self.why(self.read(since=T0 + 4 * DAY)[1])
        end, old = (1, 4.5, "ended"), (0, -5, "attempt")
        self.assertEqual(why([2.9], {0: None}), ["gap"])
        self.assertEqual(why([2.9], {0: [old], 3: None}), ["gap"])            # a log stood before the claim, and none since
        self.assertEqual(why([2.9], {0: None, 7: [end]}), [])                 # the end itself made the log
        self.assertEqual(why([2.9, 8], {0: None, 7: [end], 10: [end, (2, 8.001, "attempt")]}), [])
        self.assertEqual(why([2.9], {0: [old], 3: None, 7: [end]}), [])
        self.assertEqual(why([3.5], {0: None, 7: [end]}), ["gap"])            # that end may be another run's
        self.assertEqual(why([3.63, 3.69, 3.88], {0: None, 7: [(1, 5.98, "ended")]}), ["gap"])   # two ended in a log since lost
        self.assertEqual(why([5], {0: None, 7: [end]}), ["gap"])              # its `attempt` is not there
        self.assertEqual(why([-1], {0: [old]}), [])

    def test_a_put_before_the_window_has_no_end_to_miss(self):
        self.ledger = [move("a", T0 + 2 * DAY, move="put"), move("b", T0 + 8 * DAY, move="put")]
        for d in (0, 3, 7, 10, 14):
            if d == 10:
                (self.base / "one/queue.jsonl").write_text(json.dumps({"event": "enqueued", "key": "fleet:alpha--t", "at": T0 + 8 * DAY}) + "\n")
            self.take("one", T0 + d * DAY, logs=False)
        self.assertEqual((self.why(self.read(since=T0 + 4 * DAY)[1]), self.why(self.read(since=T0 + DAY)[1])), ([], ["gap"]))

    def test_a_back_dated_receipt_dates_no_log(self):
        folder = self.base / "one"
        folder.mkdir()
        for event in ("confirmed", "ended", "failed"):   # written first after the log was made anew
            rows = [receipt(1, T0 - 2 * DAY, event), receipt(2, T0 - DAY)]
            (folder / "attempts.jsonl").write_text("".join(json.dumps(x) + "\n" for x in rows))
            shutil.rmtree(folder / sc.ROOT, ignore_errors=True)
            c = self.take("one", T0, logs=False)
            self.assertEqual((c.first["attempts"], c.counts["attempts"]["kept"]), (T0 - DAY, 2))
        (folder / "attempts.jsonl").write_text(json.dumps(rows[0]) + "\n")
        self.assertIsNone(self.take("one", T0 + DAY, logs=False).first["attempts"])

    def test_a_log_first_made_late_is_no_gap(self):
        def there(firsts, wrote=()):
            k = 100   # in hundreds of seconds, so a step is far past SETTLE
            caps = [sc.Capture("h", "*", 100 * k * i, max(0, (100 * i - 120) * k), "", "", {"queue": f and f * k}, {}, {}, {}, "", 0) for i, f in enumerate(firsts, 1)]
            return sc._logged(caps, "queue", [round(t * k) for t in wrote], 100 * k, 300 * k)
        self.assertTrue(there((None, 150, 150), [150]))
        self.assertTrue(there((None, None, 250), [250]))
        self.assertFalse(there((None, None, 250), [150, 250]))   # it wrote, and the capture after saw no log
        self.assertFalse(there((None, None, None), [150]))
        self.assertTrue(there((None, None, 200.1), [199.95, 250]))   # claimed seconds before the capture, its line written after
        self.assertTrue(there((None, None, 250), [50, 250]))     # wrote before its first capture alone
        self.assertFalse(there((None, 150, 150), [120, 150]))    # made late, lost and made anew between two captures
        self.assertFalse(there((None, None, 250), [199.95, 250]))
        self.assertTrue(there((50, 50, 50, None), [150, 250]))   # lost after the window, whose logs are all in hand
        self.assertFalse(there((50, 50, None), [150, 250]))      # and in it
        for firsts, whole in (((None,) * 6, False), ((None, None, 250, 250, 250, 250), True)):   # the window opens at 220
            caps = [sc.Capture("h", "*", 10000 * i, 0, "", "", {"queue": f and f * 100}, {}, {}, {}, "", 0) for i, f in enumerate(firsts, 1)]
            self.assertEqual(sc._logged(caps, "queue", [19000], 22000, 60000), whole)   # its run may end after the next capture
        self.assertFalse(there((50, 150, 150)))                  # made anew: what stood before is gone
        self.assertFalse(there((50, None, 250)))

    def test_a_capture_counts_the_slice_it_holds(self):
        folder = self.base / "one"
        folder.mkdir()
        old = [json.dumps(receipt(i, T0 - 40 * DAY)) for i in range(3)]
        (folder / "attempts.jsonl").write_text("\n".join([*old, "{torn", json.dumps(receipt(9, T0)), "{torn", ""]))
        c = self.take("one", T0 + 60, logs=False)
        self.assertEqual((c.counts["attempts"]["kept"], c.counts["attempts"]["torn"], c.first["attempts"]), (1, 1, T0 - 40 * DAY))

    def test_an_audit_with_no_copy_to_compare_is_none(self):
        self.held = b"protocol 4: every live host\n"
        self.fortnight()
        cov = self.read()[1]
        self.assertEqual((cov["complete"], self.why(cov), self.read()[0].captures[-1].audit), (False, ["unaudited"], "no-copy"))
        self.ledger = [move("a", T0, "two")]
        self.assertEqual(self.take("one", T0 + 15 * DAY).audit, "clean")   # it wrote nothing, so there is none to hold

    def test_a_host_whose_lines_the_ledger_lacks_is_a_writer(self):
        held = b"2027-01-07 two: the ref holds this host's 3 line(s)\n"
        for exits, said, moves, audit in (({"audit": 3}, b"", "read", "finding"), ({}, held, "short", "clean")):
            self.setUp()
            self.ledger = [move("o%d" % d, T0 + d * DAY + 60) for d in range(14)]   # `two`'s one line never reached it
            for d in (0, 7, 14):
                self.take("one", T0 + d * DAY)
            self.take("two", T0)
            self.held, self.exits = said, exits
            c = self.take("two", T0 + 14 * DAY)
            self.assertEqual((c.moves, c.audit), (moves, audit))
            cov = self.read()[1]
            self.assertEqual((cov["complete"], cov["moves"], cov["writers"]["covered"], self.why(cov)), (False, True, 1, ["unaudited"]))

    def test_a_finding_about_a_day_after_the_window_makes_no_writer(self):
        self.ledger = [move("o%d" % d, T0 + d * DAY + 60) for d in range(14)]
        for d in (0, 7, 14):
            self.take("one", T0 + d * DAY)
        self.take("two", T0 + 5 * DAY)
        for day, late in ((b"2027-01-12", 0), (b"2027-01-07", 1)):   # day 18, and day 13
            self.exits, self.lost = {"audit": 3}, b"FINDING %s two: 1 of this host's 1 line(s) are missing from the ref (x)\n" % day
            self.assertEqual(self.take("two", T0 + (19 + late) * DAY).audit, "finding")
            cov = self.read()[1]
            self.assertEqual((cov["complete"], cov["writers"]["late"]), (not late, late))

    def test_a_finding_older_than_the_capture_makes_a_writer(self):
        for days, seen, back, why in (((0, 14), False, False, ["unaudited"]), ((0, 3, 14), False, False, ["unaudited"]),
                                      ((0, 14), False, True, ["unaudited"]), ((14,), False, True, ["late"]),   # back on the ref by then
                                      ((0, 3, 7, 14), True, False, []), ((0, 3, 7, 14), True, True, [])):
            self.setUp()
            self.ledger = [move("o%d" % d, T0 + d * DAY + 60) for d in range(14)]
            for d in (0, 3, 7, 10, 14):
                self.take("one", T0 + d * DAY)
            for d in days:   # `two`'s one line, of day 1, is in no capture, or in those of days 3 and 7
                if d == 3 and seen:
                    self.ledger.append(move("t", T0 + DAY + 60, "two"))
                if d == 14:
                    self.ledger = [x for x in self.ledger if x["host"] == "one"] + [move("t", T0 + DAY + 60, "two")] * back
                    self.exits, self.lost = {} if back else {"audit": 3}, b"FINDING 2026-12-26 two: 1 of this host's 1 line(s) are missing from the ref (x)\n"
                c = self.take("two", T0 + d * DAY)
            self.assertEqual((c.audit, c.lacked), ("clean" if back else "noted", {"2026-12-26": 1}))
            cov = self.read()[1]
            self.assertEqual((cov["complete"], self.why(cov)), (not why, why))

    def test_captures_twelve_days_apart_leave_no_gap(self):
        for days in ((0, 13), (0, 12, 13), (12,)):   # what the host wrote on a capture's day, before it or after
            self.setUp()
            wrote = [move("%d-%d" % (d, s), T0 + d * DAY + s) for d in days for s in (60, 80000)]
            for d in (0, 12, 24):
                self.ledger = [x for x in wrote if x["at"] < T0 + d * DAY + 40000]   # a listing holds no line to come
                self.take("one", T0 + d * DAY + 40000)
            cov = self.read(since=T0 + DAY // 2, until=T0 + 24 * DAY)[1]
            self.assertEqual((cov["complete"], self.why(cov)), (True, []), days)

    def test_a_receipt_read_before_and_after_its_worktree_went_is_one(self):
        tree = common.PROJECTS / "org/apart-wt"
        write({**REGISTRY, "repos": {**REGISTRY["repos"], "org/apart": {}}})
        self.addCleanup(write, REGISTRY)
        subprocess.run(["git", "init", "-q", str(common.PROJECTS / "org/apart")], check=True, stdin=subprocess.DEVNULL)
        self.addCleanup(shutil.rmtree, common.PROJECTS / "org/apart")
        for argv in (["commit", "-q", "--allow-empty", "-m", "x"], ["worktree", "add", "-q", str(tree)]):
            subprocess.run(["git", "-C", str(common.PROJECTS / "org/apart"), *argv], check=True, stdin=subprocess.DEVNULL)
        (self.base / "one").mkdir()
        (self.base / "one/attempts.jsonl").write_text(json.dumps({**receipt(1, T0 + 60), "repo": str(tree)}) + "\n")
        said = []
        for d in (3, 7):
            self.take("one", T0 + d * DAY, logs=False)
            said.append(json.loads((max((self.base / "one" / sc.ROOT).iterdir()) / "attempts.jsonl").read_text())["repo"])
            if d == 3:
                subprocess.run(["git", "-C", str(common.PROJECTS / "org/apart"), "worktree", "remove", str(tree)], check=True, stdin=subprocess.DEVNULL)
        self.assertEqual(said, ["org/apart", "org/apart-wt"])
        got, cov = self.read()
        self.assertEqual(([(r.repo, r.line["repo"]) for r in got.rows["attempts"]], cov["contradictory"]), ([("org/apart", "org/apart")], 0))

    def test_a_capture_named_by_a_dotted_folder_is_read(self):
        self.ledger = [move("a", T0 + 60)]
        self.take("one", T0 + DAY)
        root = self.base / "one" / sc.ROOT
        one = next(root.iterdir())
        shutil.copytree(one, self.base / ".copy")
        self.assertEqual(len(sc.load(sr.Fence(common), [self.base / ".copy"], []).captures), 1)
        shutil.copytree(one, root / ".half")   # while a dotted one inside a folder is half written
        self.assertEqual(len(sc.load(sr.Fence(common), [root], []).captures), 1)

    def test_a_live_event_of_a_scope_s_hides_its_captured_copy(self):
        self.addCleanup(write, REGISTRY)
        def registry(mine, theirs):
            more = {"other": {"confidential": True, "repos": theirs[1:]}} if theirs[1:] else {}
            write({"repos": {"foo": {}}, "scopes": {"oss": {"repos": mine}, "vault": {"confidential": True, "repos": theirs[:1]}, **more}})
        event = {"event": "enqueued", "key": "fleet:foo--t", "repo": "/srv/My Work/foo", "at": T0 + DAY, "why": "some words",
                 "result": "busy parked: cap", "offline": "no answer"}
        for path, theirs in (("/srv/My Work/foo", "/srv/My Work/*"), ("/srv/work/foo", "/srv/work/*")):
            self.setUp()
            registry(["foo", theirs], ["other"])
            (self.base / "one").mkdir()
            (self.base / "one/queue.jsonl").write_text(json.dumps({**event, "repo": path}) + "\n")
            self.take("one", T0 + 2 * DAY, logs=False)
            self.assertEqual(len(self.read()[0].rows["queue"]), 1)
            for live in (True, False):   # beside the log it was cut from, and alone
                if not live:
                    (self.base / "one/queue.jsonl").unlink()
                for owners, lost in (([theirs], 0), ([theirs, theirs], 1)):   # two scopes' own is nobody's to place
                    registry(["foo"], owners)
                    got, cov = self.read()
                    self.assertEqual((got.rows["queue"], cov["lost"]), ([], lost))

    def test_a_move_before_the_first_capture_makes_no_gap(self):
        for early in ([], [-5]):
            self.setUp()
            self.ledger = [move("m%d" % d, T0 + d * DAY, move="put") for d in (*early, 5)]
            for d in (0, 3, 7, 14):
                if d == 7:
                    (self.base / "one/queue.jsonl").write_text(json.dumps({"event": "enqueued", "key": "fleet:alpha--t", "at": T0 + 5 * DAY}) + "\n")
                self.take("one", T0 + d * DAY, logs=False)
            self.assertEqual((self.read()[1]["complete"], len(early)), (True, len(early)))

    def test_a_line_the_reader_cannot_place_leaves_no_whole_window(self):
        self.fortnight(hosts=("one",))
        self.assertEqual(self.read()[1]["writers"]["missing"], 1)
        real = sr.Fence.row
        def row(fence, line):   # the reader's registry knows two repos of host two's word
            if line.get("host") == "two":
                raise sr.LeftOut("ambiguous")
            return real(fence, line)
        with mock.patch.object(sr.Fence, "row", row):
            cov = self.read()[1]
            self.assertEqual((cov["complete"], cov["writers"]["missing"], cov["lost"]), (False, 0, 14))   # lines, not copies
            self.assertEqual(self.read(since=T0 + 13 * DAY + 3600, until=T0 + 14 * DAY)[1]["lost"], 0)

    def test_a_receipt_whose_worktree_is_gone_is_the_one_captured(self):
        fence = sr.Fence(common, "vault")
        line = {**receipt(1, T0), "store": SV, "repo": HERE + "/hid-gone"}
        self.assertNotIn("repo", sc.trimmed(fence, fence.row(line)).line)
        there = sc.trimmed(fence, fence.row({**line, "repo": HERE + "/hid-wt"}))
        gone = sc.trimmed(fence, fence.row(line))
        for order in ([[there], [gone]], [[gone], [there]]):
            rows, bad, _ = sc._union("attempts", order)
            self.assertEqual((len(rows), bad, rows[0].line["repo"], rows[0].repo), (1, {}, "org/hid", "org/hid"))

    def test_a_keyed_line_whose_checkout_is_gone_is_the_one_captured(self):
        fence, path = sr.Fence(common), str(T / "far-main")   # linked into the projects folder as `far`
        line = move("a", T0, key="fleet:far-main--t", repo=path)
        saved = sc.trimmed(fence, fence.row(line)).line
        self.assertEqual((saved["repo"], saved["placed"]), (path, "far"))
        for repo in (str(T / "gone"), "gone", None):   # a path, a bare name, one that held a space
            there = {**saved, "repo": repo, "key": "fleet:gone--t"}
            own = fence.slice([{k: v for k, v in there.items() if k != "placed"}])
            self.assertEqual([r.repo for r in own.rows], ["gone"] if repo == "gone" else [])
            row = fence.row(there)
            self.assertEqual((row.scope, row.repo, sc.trimmed(fence, row).line["placed"]), (None, "far", "far"))
        self.assertEqual(fence.row({"key": "fleet:gone--t", "placed": "org/hid"}).scope, "vault")   # a scope's here, if open there
        self.assertRaises(sr.LeftOut, fence.row, {**saved, "key": "fleet:hid--t", "placed": "org/hid"})   # its own words disagree
        self.assertEqual(sc.trimmed(fence, fence.row({"key": "fleet:real--t"})).line["placed"], "lnk")   # known by its key alone
        self.assertNotIn("placed", sc.trimmed(fence, fence.row({"key": "fleet:far--t", "repo": "far"})).line)
        bare = {k: v for k, v in saved.items() if k not in ("uid", "placed")}
        copies = [[fence.row({**bare, "placed": "far"})], [sr.Row(None, "fleet", None, "far-main--t", bare)]]
        for order in (copies, copies[::-1]):   # one event, taken with the checkout there and once it was gone
            self.assertEqual([r.repo for r in sc._union("queue", order)[0]], ["far"])
        far = sr.Row(None, "fleet", "far", "far-main--t", {**bare, "uid": "u", "placed": "far"})
        other, none = far._replace(line={**far.line, "placed": "near"}, repo="near"), far._replace(line={**bare, "uid": "u"}, repo="far-main")
        for order in ([[far], [none]], [[none], [far]], [[far], [none], [far]], [[far], [none._replace(repo=None)]]):
            rows, bad, _ = sc._union("moves", order)
            self.assertEqual(([r.repo for r in rows], bad), (["far"], {}))
        for kind in ("moves", "queue"):   # two hosts that read it as two repos, and nothing here says which
            for order in ([[far], [other]], [[other], [far], [none]]):
                rows, bad, _ = sc._union(kind, order)
                self.assertEqual((rows, len(bad)), ([], 1))
        at_far = {"key": "fleet:far--t", "repo": str(T / "gone/far-main"), "placed": "far"}
        self.assertEqual(fence.row(at_far).repo, "far")   # the key's word is the repo's, the path's folder another
        self.assertRaises(sr.LeftOut, fence.row, {**at_far, "key": "fleet:near--t"})   # neither names that key
        self.assertEqual(fence.row({**at_far, "key": SV + ":twin--t", "placed": "twin"}).scope, "vault")   # two repos' word: the store's alone

    def two(self, lines, theirs, ours, kind="moves", hosts=("one",), days=(0, 7, 14), scope="*"):
        """LINES captured where the registry lists THEIRS, read back where it lists OURS: ({repos}, coverage)."""
        def lists(*repos, hid=()):
            write({"repos": {k: {} for k in (*repos, *hid)}, "scopes": {"vault": {"confidential": True, "repos": list(hid)}}})
        self.addCleanup(write, REGISTRY)
        for d in days:
            for h, repos in zip(hosts, theirs):
                lists(*repos)
                (self.base / h).mkdir(exist_ok=True)
                self.ledger = lines if kind == "moves" else []
                (self.base / h / "queue.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines) if kind == "queue" else "")
                self.take(h, T0 + d * DAY, logs=False)
        lists(*ours[0], hid=ours[1])
        got, cov = self.read(scope=scope)
        return [r.repo for r in got.rows[kind]], cov

    def test_the_reading_host_s_own_word_goes_before_a_capture_s(self):
        line = [move("u", T0 + DAY, key="fleet:hid--t", id="i")]
        rows, cov = self.two(line, [["two/hid"]], ([], ["org/hid"]))   # open there, a scope's here
        self.assertEqual((rows, cov["lost"]), ([], 0))
        self.setUp()
        rows, cov = self.two([move("u", T0 + DAY, key="fleet:foo--t")], [["x/foo"], ["y/foo"]], (["x/foo"], []), hosts=("one", "two"))
        self.assertEqual((rows, cov["contradictory"], cov["lost"]), (["x/foo"], 0, 0))
        self.setUp()
        rows, cov = self.two([move("u", T0 + DAY, key="fleet:foo--t")], [["x/foo"], ["y/foo"]], (["z"], []), hosts=("one", "two"))
        self.assertEqual((rows, cov["contradictory"], cov["complete"]), ([], 1, False))   # nothing here says which
        self.setUp()
        rows, cov = self.two([move("u", T0 + DAY, key="fleet:foo--t", repo="foo")], [["x/foo"], ["y/foo"]], (["foo"], []), hosts=("one", "two"))
        self.assertEqual((rows, cov["contradictory"], cov["lost"]), (["foo"], 0, 0))   # the line's own `repo` does
        for theirs, ours, got in (("x/foo", (["x/foo", "y/foo"], []), (["x/foo"], 0)),     # a second one listed since
                                  ("x/foo", (["y/foo", "z/foo"], []), ([], 1)),            # and neither is the one it says
                                  ("x/foo", (["x/foo"], ["y/foo"]), ([], 1))):             # or the other is a scope's
            self.setUp()
            rows, cov = self.two([move("u", T0 + DAY, key="fleet:foo--t")], [[theirs]], ours)
            self.assertEqual((rows, cov["lost"]), got)
        for theirs, ours, got in (("org/my repo", ["z"], ["org/my repo"]), ("org/my repo", ["org/my repo"], ["org/my repo"])):
            self.setUp()   # a space in it is no text
            rows, cov = self.two([move("u", T0 + DAY, key="fleet:my_repo--t", repo=theirs)], [[theirs]], (ours, []))
            self.assertEqual((rows, cov["lost"]), (got, 0))
        write({"repos": {k: {} for k in ("alpha", "x/foo", "y/foo", "u/bar", "w/bar")}, "scopes": {"vault": {"confidential": True, "repos": ["y/foo"]}}})
        for key, repo in (("foo", None), ("bar", "alpha")):   # neither of the two, one of them a scope's, or neither
            line = {"key": "fleet:%s--t" % key, "repo": "/srv/z/" + key, "placed": "alpha"}
            self.assertEqual([r.repo for r in sr.Fence(common).slice([line]).rows], [repo] if repo else [])
        write(REGISTRY)
        fence = sr.Fence(common)
        def reads(name, placed):   # a path that says nothing here, under a key whose word does
            try:
                row = fence.row({"key": "fleet:%s--t" % name, "repo": "/srv/x/" + name, "placed": placed})
            except sr.LeftOut as x:
                return str(x)
            return row.scope, row.repo
        self.assertEqual([reads("hid", "two/hid"), reads("hid", "org/hid"), reads("twin", "one/twin"), reads("twin", "three/twin")],
                         ["conflict", ("vault", "org/hid"), (None, "one/twin"), "ambiguous"])
        self.assertEqual([reads("acme-zed", p) for p in ("two/acme-zed", "acme-zed")], ["conflict", ("vault", "acme-zed")])   # a glob's
        key = {"key": "fleet:acme-zed--t"}
        self.assertRaises(sr.LeftOut, fence.row, {**key, "placed": "two/acme-zed"})
        self.assertEqual(fence.row({**key, "placed": "acme-zed"}).scope, "vault")

    def test_a_copy_that_reads_as_a_scope_s_hides_the_others(self):
        for kind, line in (("moves", move("u", T0 + DAY, key="fleet:hid-gone--t", repo="hid-gone")),
                           ("queue", {"event": "enqueued", "key": "fleet:hid-gone--t", "repo": "hid-gone", "at": T0 + DAY})):
            for order in (("org/hid", None), (None, "org/hid")):
                self.setUp()
                for h, placed in zip(("one", "two"), order):   # the worktree was there on one host alone
                    self.ledger = [{**line, "placed": placed}] if kind == "moves" and placed else [line] if kind == "moves" else []
                    c = self.take(h, T0 + 2 * DAY, logs=False)
                    f = next((self.base / h / sc.ROOT).iterdir()) / (kind + ".jsonl")
                    f.write_text(json.dumps({**line, **({"placed": placed} if placed else {})}) + "\n")
                    got = json.loads((f.parent / sc.MANIFEST).read_text())
                    got["counts"][kind], got["sha256"][kind] = c.counts["moves"], hashlib.sha256(f.read_bytes()).hexdigest()
                    (f.parent / sc.MANIFEST).write_text(json.dumps(got))
                got, cov = self.read()
                self.assertEqual((got.rows[kind], cov["lost"]), ([], 0))
                write({**REGISTRY, "scopes": {**REGISTRY["scopes"], "other": {"confidential": True, "repos": ["org/hid"]}}})
                got, cov = self.read()   # two scopes' own it now: no open row, and not whole
                self.assertEqual((got.rows[kind], cov["lost"]), ([], 1))

    def test_a_cohort_the_reader_cannot_place_is_lost(self):
        cohort = {"kind": "doc", "ship": "doc-1", "repo": "twin", "doc": "docs/x.md", "step": "S1", "id": "i", "at": 1}
        line = [move("u", T0 + DAY, cohort=cohort)]
        rows, cov = self.two(line, [["alpha", "twin"]], (["alpha", "twin"], []))
        self.assertEqual((rows, cov["lost"]), (["alpha"], 0))
        for ours, lost in ((["alpha", "x/twin", "y/twin"], 1), (["alpha"], 0)):   # two repos' word, or nobody's: open as it was
            self.setUp()
            self.assertEqual(self.two(line, [["alpha", "twin"]], (ours, []))[1]["lost"], lost)
        self.setUp()   # the reading host's own capture could not tell either, and holds the line without it
        rows, cov = self.two(line, [["alpha", "twin"], ["alpha", "x/twin", "y/twin"]], (["alpha", "x/twin", "y/twin"], []), hosts=("one", "two"))
        self.assertEqual((rows, cov["lost"], cov["complete"]), (["alpha"], 1, False))
        self.setUp()
        rows, cov = self.two(line, [["alpha", "x/twin", "y/twin"]], (["alpha", "twin"], []))
        self.assertEqual((rows, cov["lost"]), (["alpha"], 0))   # its own host could not either: that capture counts it
        self.assertEqual([c.counts["moves"]["cohort"] for c in self.read()[0].captures], [1, 1, 0])   # the last starts after it

    def test_lost_counts_each_line_once_and_at_every_time(self):
        def event(at, **kw):
            return {"event": "write-refused", "key": "fleet:twin--t", "at": at, "attempt": 1, **kw}
        rows, cov = self.two([event(T0 + 8 * DAY), event(T0 + 15 * DAY)], [["twin"]], (["one/twin", "two/twin"], []), kind="queue", days=(0, 7, 14, 16))
        self.assertEqual((rows, cov["lost"], cov["complete"]), ([], 1, False))   # an event's `attempt` is a count, no id
        self.setUp()
        rows, cov = self.two([event(T0 + DAY)] * 2, [["twin"]], (["one/twin", "two/twin"], []), kind="queue")
        self.assertEqual(cov["lost"], 2)   # two events of one log, in three captures

    def test_a_line_one_copy_places_is_not_lost(self):
        self.fortnight()
        real, seen = sr.Fence.row, []
        def row(fence, line):   # one capture's copy of it does not read here
            if line.get("uid") == "one3" and "placed" in line and not seen.append(1) and len(seen) == 1:
                raise sr.LeftOut("ambiguous")
            return real(fence, line)
        self.assertEqual(len([x for x in self.ledger if x["uid"] == "one3"]), 1)
        with mock.patch.object(sr.Fence, "row", row):
            cov = self.read()[1]
        self.assertEqual((cov["lost"], cov["complete"], len(seen) > 1), (0, True, True))

    def test_a_scope_s_captures_are_found_in_each_checkout_of_its_own(self):
        def fence(**kw):
            write({**REGISTRY, "scopes": {**REGISTRY["scopes"], "vault": {**REGISTRY["scopes"]["vault"], **kw}}})
            return sr.Fence(common, "vault")
        self.addCleanup(write, REGISTRY)
        first, new = (common.PROJECTS / x / ".git" / sc.ROOT for x in ("org/hid", "acme-new"))
        self.assertEqual(sc.roots(fence(), self.base), [first])   # a glob's, which nothing lists
        self.assertEqual(sc.roots(fence(queue_repo="acme-new"), self.base), [new, first])
        write({**REGISTRY, "repos": {**REGISTRY["repos"], "acme-new": {}},
               "scopes": {**REGISTRY["scopes"], "vault": {"confidential": True, "repos": ["acme-*"]}}})
        self.assertEqual(sc.roots(sr.Fence(common, "vault"), self.base), [new])
        write(REGISTRY)
        real = os.stat
        for repo, refused in (("org/hid", True), ("org/plain", False)):   # a checkout that does not read is not none; another's is no matter
            def shut(path, *a, **kw):
                if str(path) == str(common.PROJECTS / repo / ".git"):
                    raise PermissionError(13, "shut")
                return real(path, *a, **kw)
            vault = sr.Fence(common, "vault")
            with mock.patch.object(os, "stat", side_effect=shut):
                if refused:
                    self.assertRaises(sr.Refused, sc.roots, vault, self.base)
                else:
                    self.assertEqual(sc.roots(vault, self.base), [first])

    def test_copies_that_disagree_are_neither_of_them(self):
        self.fortnight()
        extra = self.base / "m.jsonl"
        extra.write_text(json.dumps(move("one3", T0 + 3 * DAY + 60, actor="tick")) + "\n")     # says more, contradicts nothing
        self.assertTrue(self.read(moves=[extra])[1]["complete"])
        extra.write_text(json.dumps(move("one3", T0 + 3 * DAY + 61)) + "\n")
        got, cov = self.read(moves=[extra])
        self.assertEqual((cov["complete"], cov["contradictory"], len(got.rows["moves"])), (False, 1, 41))
        self.assertTrue(self.read(since=T0 + 4 * DAY, moves=[extra])[1]["complete"])   # it is no line of that window
        extra.write_text(json.dumps(move("one3", T0 + 3 * DAY + 61, key=SV + ":alpha--t")) + "\n")   # another store's
        self.assertTrue(self.read(moves=[extra])[1]["complete"])

    def test_live_logs_alone_prove_no_window(self):
        (self.base / "one").mkdir()
        (self.base / "one/queue.jsonl").write_text("")
        extra = self.base / "m.jsonl"
        extra.write_text(json.dumps(move("a", T0)) + "\n" + json.dumps({**move("b", T0), "at": "x"}) + "\n")
        got, cov = self.read(moves=[extra])
        self.assertEqual((cov["complete"], cov["moves"], self.why(cov), got.inputs["moves"][0]["undated"]), (False, False, ["missing"], 1))

    def test_a_scope_s_capture_lies_in_its_wall_and_is_no_other_s(self):
        self.ledger = [move("a", T0, key=SV + ":alpha--t", origin=V), move("b", T0), move("c", T0, key=SV + ":alpha--t")]
        c = self.take("one", T0, scope="vault")
        root = common.PROJECTS / "org/hid/.git" / sc.ROOT
        self.addCleanup(shutil.rmtree, root)
        self.assertEqual((c.counts["moves"]["kept"], c.scope, self.asked[3]), (2, V, SV))
        self.assertFalse((self.base / "one" / sc.ROOT).exists())
        self.assertEqual(sc.load(sr.Fence(common, "vault"), [root], []).inputs["queue"], [])   # its captures are no logs missing
        self.assertEqual([len(sc.load(sr.Fence(common, s), [root], []).captures) for s in ("vault", "*", "oss", "annex co")], [1, 0, 0, 0])
        self.assertEqual(len(sc.load(sr.Fence(common, "vault"), [root], []).rows["moves"]), 2)
        self.assertEqual(sc.roots(sr.Fence(common, "annex co"), self.base), [])   # `annex` is a plain folder here
        modes = {p.stat().st_mode & 0o777 for p in [root, *root.rglob("*")]}
        self.assertEqual(modes, {0o700, 0o600})

    def test_what_another_repo_s_name_could_ride_on_is_dropped(self):
        fence = sr.Fence(common)
        def kept(**kw):
            return sc.trimmed(fence, fence.row(move("a", T0, **kw))).line
        cohort = {"kind": "doc", "ship": "doc-1", "repo": "org/plain", "doc": "docs/x.md", "step": "S1", "id": "i", "at": 1}
        self.assertEqual(kept(cohort={**cohort, "more": "x"})["cohort"], cohort)
        for repo in ("org/hid", None, "nobody/../x"):
            line = kept(cohort={**cohort, "repo": repo}, steps=["docs/acme.md S1"])   # the step's own text names no repo
            self.assertEqual({"cohort", "steps"} & set(line), set())
        self.assertEqual(kept(cohort=cohort, steps=["docs/x.md S1", "docs/acme.md S1", "docs/x.md S2"])["steps"], ["docs/x.md S1", "docs/x.md S2"])
        self.assertEqual(kept(steps=["org/hid/docs/x.md S1", "docs/x.md S1", "docs/../../hid/x.md S1", 5])["steps"], ["docs/x.md S1"])
        self.assertEqual(kept(drawn={"from": "a", "to": "b", "cause": "busy", "why": "acme words"})["drawn"], {"from": "a", "to": "b", "cause": "busy"})
        for road in ("landed", "cancelled", "superseded"):   # all that tells such departures apart
            proof = {"road": road, "next_id": "2", "next_job": "j2"}
            self.assertEqual(kept(move="depart", action="removed", state="done", proof={**proof, "by": "acme", "why": "acme words"})["proof"], proof)
        merged = {"at": T0, "pr": 7, "head": "abc", "merge": "def", "base": "?", "tip": "012", "sha": "345"}
        self.assertEqual(kept(move="word", landed={**merged, "title": "acme words"})["landed"], merged)
        line = kept(code="cap fix-round", outcome="no result", park_code="head moved", result="next recorded", gate="G4")
        self.assertEqual([line[k] for k in ("code", "outcome", "park_code", "result", "gate")],
                         ["cap-fix-round", "no-result", "head-moved", "next-recorded", "G4"])
        self.assertNotIn("code", kept(code="a line of free text"))
        for said, word in (("busy parked: cap (its end not recorded yet)", "busy"), ("refused: acme words", "refused"),
                           ("clash with acme", "clash"), ("not a ledger entry", "not"), ("busy", "busy"), ("queued", "queued"),
                           ("queued already (by lander)", "queued-already"), ("retired host acme", "retired-host"),
                           ("another job", "another-job"), ("notable words of free text", "other")):
            self.assertEqual(kept(result=said)["result"], word)
        self.assertNotIn("result", kept())
        self.assertEqual([kept(offline=x).get("offline") for x in ("the home is down", None, False)], [True, None, False])
        self.assertEqual(kept(dropped_replace="h1", closing="relayed")["dropped_replace"], "h1")
        self.assertNotIn("state", kept(state="two words"))
        self.assertNotIn("after", kept(after="hid--t"))

    def test_a_capture_cut_short_or_changed_is_refused(self):
        self.fortnight()
        one = min((self.base / "one" / sc.ROOT).iterdir())   # the first taken
        for name, text in (("moves.jsonl", "{}\n"), (sc.MANIFEST, "{"), (sc.MANIFEST, "[]"), (sc.MANIFEST, "{}")):
            with self.subTest(name=name, text=text):
                was = (one / name).read_bytes()
                (one / name).write_text(text)
                self.assertRaises(sr.Refused, self.read)
                (one / name).write_bytes(was)
        (one / sc.MANIFEST).rename(one / "gone")   # no manifest, no capture: its folder is none
        self.assertEqual(self.read()[1]["writers"]["late"], 1)
        root = sc.roots(sr.Fence(common, "vault"), self.base)[0]
        self.addCleanup(shutil.rmtree, root)
        self.ledger = []
        self.take("one", T0, scope="vault")
        (max((self.base / "one" / sc.ROOT).iterdir()) / "moves.jsonl").write_text("")   # `*`'s, and no word on the scope's own
        self.assertRaises(sr.Refused, self.read)
        self.assertEqual(len(sc.load(sr.Fence(common, "vault"), [self.base / "one", root], []).captures), 1)
        with mock.patch.object(sc.Path, "rename", side_effect=OSError):
            self.assertRaises(sr.Refused, self.take, "one", T0 + 20 * DAY)
        self.assertFalse([p for p in (self.base / "one" / sc.ROOT).iterdir() if p.name.startswith(".")])

    def test_the_ledger_holds_what_a_capture_counts_on(self):
        text = Path(common.tool("dispatch-queue") or os.devnull).read_text(encoding="utf-8", errors="replace")
        if not text:
            self.skipTest("no wharf-runs in this copy")
        days, skew = (int(re.search(r"^%s = (\d+)" % k, text, re.M).group(1)) for k in ("LOG_DAYS", "LOG_SKEW_DAYS"))
        self.assertEqual(sc.KEEP_DAYS, days - 1 - skew)
        held, lost = (re.search(r'"(%s %s: ' + x + r'[^"]*)"', text).group(1) for x in ("the ref holds", "%d of this"))
        said = [sc.SAID.match(x.encode()) for x in (held % ("2026-12-25", "h", 3), "FINDING " + lost % ("2026-12-25", "h", 1, 4))]
        self.assertEqual([m.groups() for m in said], [(b"2026-12-25", b"3", None), (b"2026-12-25", None, b"4")])

    def test_the_command_takes_one_and_reads_it_back(self):
        bad = (["--days", "0"], ["--since", "2026-12-25", "--until", "2026-12-25"], ["--since", "2026-12-25T07:30"],
               ["--since", "2026-12-01", "--until", "2026-12-15", "--days", "14"], ["capture", "--days", "3"])
        for args in bad:
            self.assertEqual(tool(*args).returncode, 2, args)
        for args in (["--scope", ""], ["capture", "--scope", ""]):   # an unset variable is no open fleet
            self.assertEqual(tool(*args).returncode, 3, args)
        logs = Path.home() / "Library/Logs/claude-weekly"
        self.addCleanup(shutil.rmtree, Path.home() / "Library")
        logs.mkdir(parents=True)
        (logs / "attempts.jsonl").write_text(json.dumps(receipt(1, int(time.time()) - 5)) + "\n")   # the window ends at now
        r = tool("capture", "--scope", "oss")   # an open scope's is `*`'s; no queue home here, so no ledger
        self.assertEqual((r.returncode, r.stdout), (4, "capture 1: moves unread, audit unread\n"), r.stderr)
        out = json.loads(tool("--json", "--days", "1").stdout)
        self.assertEqual((len(out["captures"]), out["rows"]["attempts"], out["coverage"]["complete"]), (1, 1, False))
        self.assertEqual(out["window"]["until"] - out["window"]["since"], DAY)

    def test_a_scoped_queue_snapshot_feeds_g4_and_preserves_unread(self):
        snap_dir = self.base / "snap"
        snap_dir.mkdir()
        empty = snap_dir / "empty.json"
        empty.write_text(json.dumps({"entries": [], "unreadable": False, "bad_stores": []}), encoding="utf-8")
        out_empty = json.loads(tool("--logs", snap_dir, "--queue", empty, "--json").stdout)
        self.assertEqual((out_empty["goals"]["G4_parks_no_wake"], out_empty["parks"]["parked"], "G4_parks_no_wake" in out_empty["pending"]), (0, 0, False))
        # Unread shapes: unreadable=True, non-empty bad_stores, neither key said, non-bool unreadable, torn JSON
        for name, body in (("unreadable", json.dumps({"entries": [], "unreadable": True, "bad_stores": []})),
                           ("bad_stores", json.dumps({"entries": [], "unreadable": False, "bad_stores": [{"store": "fleet", "why": "x"}]})),
                           ("nokeys", json.dumps({"entries": []})), ("nulls", json.dumps({"entries": [], "unreadable": None, "bad_stores": None})),
                           ("nonbool", json.dumps({"entries": [], "unreadable": 0, "bad_stores": []})),
                           ("torn", "{bad json")):
            p = snap_dir / (name + ".json")
            p.write_text(body, encoding="utf-8")
            got = json.loads(tool("--logs", snap_dir, "--queue", p, "--json").stdout)
            self.assertEqual((got["parks"], got["goals"]["G4_parks_no_wake"], got["pending"]["G4_parks_no_wake"]),
                             (None, None, "the queue snapshot is unread"), name)
        self.assertIn("\nparks: unread\n", tool("--logs", snap_dir, "--queue", p).stdout)
        self.assertIn("\nparks: not here\n", tool("--logs", snap_dir).stdout)
        # Missing --queue file exits 4 with no path leaked; capture --queue exits 2
        r_miss = tool("--logs", snap_dir, "--queue", snap_dir / "acme-missing.json")
        self.assertEqual((r_miss.returncode, r_miss.stdout, r_miss.stderr), (4, "", "step-report: an input does not read\n"))
        self.assertEqual(tool("capture", "--queue", empty).returncode, 2)
        # Mixed scopes, wake vs no-wake, person vs non-person, spawn --origin, unplaced entries, unknown code
        entries = [
            {"qid": "fleet:alpha--a", "key": "alpha--a", "repo": "alpha", "state": "parked", "park": {"cls": "unfinished", "code": "unproved", "wake": None}},
            {"qid": "fleet:alpha--b", "key": "alpha--b", "repo": "alpha", "state": "parked", "park": {"cls": "person", "code": "branch-gone", "wake": "  "}},
            {"qid": "fleet:alpha--c", "key": "alpha--c", "repo": "alpha", "state": "parked", "park": {"cls": "unfinished", "code": "ci", "wake": "ci"}},
            {"qid": "fleet:alpha--d", "key": "alpha--d", "repo": "alpha", "state": "queued"},
            {"qid": "fleet:alpha--e", "key": "alpha--e", "repo": "alpha", "state": "relayed"},
            {"qid": "fleet:near--f", "key": "near--f", "repo": "near", "state": "parked", "park": {"cls": "unfinished", "code": "acme-secret", "wake": None}},
            {"qid": SV + ":hid--g", "key": "hid--g", "repo": "org/hid", "state": "parked", "park": {"cls": "unfinished", "code": "G1", "wake": None}},
            {"qid": "local=_spawn:alpha--h", "key": "alpha--h", "repo": "alpha", "args": ["--origin", V], "state": "parked", "park": {"cls": "unfinished", "code": "merge", "wake": None}},
            {"qid": "fleet:alpha--i", "key": "alpha--i", "repo": "alpha", "confined": True, "state": "parked", "park": {"cls": "unfinished", "code": "G4", "wake": None}},
            {"qid": "fleet:twin--j", "key": "twin--j", "state": "parked", "park": {"cls": "unfinished", "code": "G4", "wake": None}},
        ]
        mixed = snap_dir / "mixed.json"
        mixed.write_text(json.dumps({"entries": entries, "unreadable": False, "bad_stores": []}), encoding="utf-8")
        for scope, want in (("*", (4, 3, 1, 1, 2, {"branch-gone": 1, "ci": 1, "other": 1, "unproved": 1})),
                            ("oss", (3, 2, 1, 1, 2, {"branch-gone": 1, "ci": 1, "unproved": 1})),
                            ("vault", (2, 2, 0, 0, 2, {"G1": 1, "merge": 1}))):
            r = tool("--logs", snap_dir, "--scope", scope, "--queue", mixed, "--json")
            out = json.loads(r.stdout)
            p = out["parks"]
            self.assertEqual((out["goals"]["G4_parks_no_wake"], p["parked"], p["no_wake"], p["person"], p["person_no_wake"], p["unplaced"], p["by_code"]),
                             (want[1], *want), scope)
            for secret in ("acme-secret", "hid", "vault", "alpha"):
                self.assertNotIn(secret, r.stdout + r.stderr)
        fleet = snap_dir / "fleet.json"   # saved on a host that does not reach the scope's store, which it does not say
        for rows in ([], entries[:6], [entries[7]]):
            fleet.write_text(json.dumps({"entries": rows, "unreadable": False, "bad_stores": []}), encoding="utf-8")
            out = json.loads(tool("--logs", snap_dir, "--scope", "vault", "--queue", fleet, "--json").stdout)
            self.assertEqual((out["parks"], out["goals"]["G4_parks_no_wake"], out["pending"]["G4_parks_no_wake"]), (None, None, "the queue snapshot is unread"))
        text = tool("--logs", snap_dir, "--queue", mixed).stdout
        self.assertIn("G4_parks_no_wake: 3\n", text)
        self.assertIn("retire parks: not here\n", text)

    def test_retire_counts_real_producer_roads_parks_and_ci_waits(self):
        dq_path = common.tool("dispatch-queue")
        if not dq_path:
            self.skipTest("no wharf-runs in this copy")
        q = common.load_source("retire_dq", str(dq_path))
        att = common.load_source("retire_att", str(Path(dq_path).parent / "attempts.py"))
        hc = common.load_source("retire_hc", str(Path(dq_path).parent / "holdcode.py"))
        entries, raw_moves = {}, []
        k, tip = "alpha--retprod", "a" * 40
        base = {"repo": "alpha", "branch": "claude/x/2026-12-25-retprod", "topic": "retprod", "state": "queued",
                "step": 1, "step_since": 0, "history": [], "lease_n": 0, "needs": [], "args": [], "env": {},
                "queued_at": T0 + 10, "put_at": T0 + 10, "by": "sess", "from": "one", "session": ""}
        # 1) Real lander finish put (refinish) and parked_put lander road over a stopped finish (stand)
        q.apply_changes(entries, [{"op": "put", "key": k, "at": T0 + 10, "entry": {
            **base, "id": "e1", "job_id": "j1", "kind": "finish", "tip": tip, "finish": {"by": "lander", "road": "refinish"}}}], raw_moves)
        entries[k].update(state="parked", outcome="stopped", gate="G4", ran_on="one",
                          park={"cls": "unfinished", "code": "G4", "wake": "lander", "at": T0 + 15, "reason": "stopped at G4"})
        q.apply_changes(entries, [{"op": "put", "key": k, "at": T0 + 20, "entry": {
            **base, "id": "e2", "job_id": "j2", "kind": "finish", "tip": tip, "finish": {"by": "lander", "road": "stand"}}}], raw_moves)
        # 2) Real vendor_end_settle ("vendor clean") and settle_built ("built") both set park_code="land" beside code
        for idx, (cid, code) in enumerate((("e3", "vendor clean"), ("e4", "built")), 3):
            kb = "alpha--retb%d" % idx
            entries[kb] = {**base, "id": cid, "key": kb, "job_id": "j%d" % idx, "kind": "build", "state": "running",
                           "running_on": "one", "claimed_by": "one", "lease_n": 1, "session": "s%d" % idx,
                           "branch": "claude/x/2026-12-25-retb%d" % idx}
            q.apply_changes(entries, [{"op": "settle", "key": kb, "at": T0 + 30 + idx, "host": "one", "n": 1,
                                       "job_id": "j%d" % idx, "outcome": "built", "code": code,
                                       "proof": {"tip_on_origin": True, "tip": tip}}], raw_moves)
        # 3) Real attempts.start + holdcode.code_of + attempts.close for unconfirmed CheckPending (outcome="refused", gate="ci")
        log_dir = self.base / "retprod"
        log_dir.mkdir()
        with mock.patch.object(att.time, "time", return_value=T0 + 50):
            a = att.start(str(log_dir), HERE + "/alpha", "claude/x/2026-12-25-retprod", "vendor",
                          qid="fleet:" + k, entry={"actor": "session", "job_id": "j9", "lease_n": 1}, tip=tip)
            rec = log_dir / "sv1.json"
            rec.write_text(json.dumps({"attempt": a, "session": "sv1", "mode": "vendor", "ended": T0 + 55,
                                       "outcome": "pending", "hold_code": hc.code_of("pending", "PENDING CI", "ci")}), encoding="utf-8")
            self.assertEqual(att.close(str(log_dir), a, record=str(rec), kind="vendor", tip=tip), "failed")
        moves_path = log_dir / "moves.jsonl"
        moves_lines = [dict(m, at=T0 + 10 + i, key="fleet:" + m["key"], host="one", actor="tick",
                            op_id="op%d" % i, uid="u%d" % i) for i, m in enumerate(raw_moves)]
        moves_path.write_text("".join(json.dumps(x) + "\n" for x in moves_lines), encoding="utf-8")
        (log_dir / "queue.jsonl").write_text(json.dumps({"at": T0 + 10, "event": "enqueued", "key": "fleet:" + k,
                                                         "road": "refinish"}) + "\n", encoding="utf-8")
        fence = sr.Fence(common, "*")
        read = sc.load(fence, [log_dir], [moves_path])
        steps = step_timeline.build(read, T0 + DAY)
        got = sv.report(read, steps, T0, T0 + DAY, T0 + DAY, {"complete": True})["retire"]
        self.assertEqual({r: n for r, n in got["roads"].items() if n}, {"refinish": 1, "stand": 1})
        self.assertEqual({p: n for p, n in got["parks"].items() if n}, {"built": 1, "land": 2, "vendor-clean": 1})
        self.assertEqual(got["ci_waits_unanswered"], 1)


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
