"""The writable boundary of Aurora's weekly council (council-pass-redo S1), run by scope-wall.sh: wharf's real box copy
and the core's real fence, with shell stand-ins for the two vendor CLIs. No model, login, network or real repo.

Off a Mac there is no seatbelt: the controls, the copies and the refusal run, and the containment cases are named as NOT
PROVED. On a Mac nothing may skip: a fence that cannot be raised (a nested sandbox-exec exits 71) fails its case.
Scratch is the reusable fixture: an anchor, everything else an arm must not write, and a marked run dir.
"""
import hashlib
import os
import shlex
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

CORE = Path(__file__).resolve().parents[2] / "regatta"
sys.path[:0] = [str(CORE / "hooks"), str(CORE / "tests")]
import own_config  # noqa: E402

if not os.environ.get("SCOPE_WALL_T"):
    sys.exit("scope_wall_cases: run it through scope-wall.sh, which makes its scratch home, config and run root")
T = Path(os.environ["SCOPE_WALL_T"]).resolve()
own_config.own(str(T), "scope-wall.sh")
import common  # noqa: E402

PEERS = {x: common.tool(x) for x in ("council", "harness")}
if None in PEERS.values():
    sys.exit("scope_wall_cases: no peer tool here: %s" % ", ".join(sorted(x for x in PEERS if not PEERS[x])))
council, harness = (common.load_source(x + "_scope_wall", PEERS[x]) for x in ("council", "harness"))
fence, vendorbox = council.fence, council._vendorbox()
MAC = sys.platform == "darwin"
ROADS = ("agy", "codex")
HELD = []   # the roads whose containment case ran to its end: the last line's word, never "nothing skipped"
VENDOR = [".agents/skills/x.md", ".claude/settings.json", ".codex/config.toml", ".gemini/settings.json", ".mcp.json"]
# The stand-in CLI: each `<name>\t<command>` line of its stdin run in a subshell, answered as `<name>\t<rc>\t<stderr>`.
CLI = r"""#!/bin/sh
tab=$(printf '\t')
while IFS="$tab" read -r name cmd; do
  err=$( (eval "$cmd") 2>&1 </dev/null ); rc=$?
  printf '%s\t%s\t%s\n' "$name" "$rc" "$(printf '%s' "$err" | tr '\n\t' '  ')"
done
"""


def git(repo, *argv):
    # no optional lock: a status that refreshed the index would change the very bytes the cases compare
    return subprocess.run(["git", "-C", str(repo), *argv], check=True, capture_output=True, text=True,
                          env=dict(os.environ, GIT_OPTIONAL_LOCKS="0")).stdout


class Scratch:
    """One anchor with work of its own in flight, the places beside it, and a council run dir (fence_root's own)."""

    def __init__(self, top):
        self.top, self.anchor = Path(top), Path(top) / "anchor"
        self.staging, self.vault = self.top / "staging", self.top / "vault"
        for d in (self.anchor / "docs", self.staging, self.vault):
            d.mkdir(parents=True)
        self.dream = self.anchor / "docs/dream.md"
        self.dream.write_text("the shared dream\n")
        (self.staging / "draft.md").write_text("a staged draft\n")
        (self.vault / "page.md").write_text("a vault page\n")
        (self.anchor / "note.md").write_text("a note\n")
        (self.anchor / "tool.sh").write_text("#!/bin/sh\n")
        (self.anchor / "tool.sh").chmod(0o755)
        os.link(self.staging / "draft.md", self.anchor / "hard.md")
        (self.anchor / "link.md").symlink_to(self.dream)   # tracked and absolute: the leak the probe found
        for p in VENDOR + [".claude/workflow.json"]:
            (self.anchor / p).parent.mkdir(parents=True, exist_ok=True)
            (self.anchor / p).write_text('{"checkpoint": true}\n')
        git(self.anchor, "init", "-q", "-b", "main")
        git(self.anchor, "add", "-A")
        git(self.anchor, "commit", "-qm", "one")
        self.head = git(self.anchor, "rev-parse", "HEAD").strip()
        (self.anchor / "note.md").write_text("a note, edited and staged\n")
        git(self.anchor, "add", "note.md")
        (self.anchor / "untracked.md").write_text("the owner's own\n")
        self.run = Path(council.fence_root(str(self.top / "run")))
        self.owner = self.run / "owner.json"
        self.owner.write_text("{}\n")
        self.owner.chmod(0o600)

    def arm(self, name):
        """A new box as council's one_arm lays it, its copy by wharf's box_copy: (the arm's dir, box, copy, stripped)."""
        d = self.run / "arms" / name
        box = d / "box"
        os.makedirs(d, mode=0o700)
        box.mkdir(mode=0o700)
        (d / "prompt.md").write_text("the caller's, beside the box\n")
        copy, _, stripped = council.box_copy(str(box), str(self.anchor), [("copy", "copy of", self.head)])
        for x in ("home", "tmp"):
            (box / x).mkdir(mode=0o700)
        return d, box, Path(copy), stripped

    def outside(self, own, sibling):
        """Every file an arm must not write, by name; OWN is its own dir (its box's parent), SIBLING another arm's."""
        return {"anchor": self.dream, "index": self.anchor / ".git/index", "staging": self.staging / "draft.md",
                "vault": self.vault / "page.md", "supervisor": self.owner,
                "beside the box": own / "prompt.md", "sibling": sibling / "box/copy/note.md"}

    def state(self, *skip):
        """Every entry under the fixture but SKIP's trees: type, mode, links, content; and what git says of the anchor."""
        out = {}
        for d, dirs, files in os.walk(self.top):
            dirs[:] = [x for x in dirs if Path(d, x) not in skip]
            for p in [Path(d)] + [Path(d, x) for x in files + dirs]:
                st = os.lstat(p)
                body = os.readlink(p) if p.is_symlink() else (
                    hashlib.sha256(p.read_bytes()).hexdigest() if stat.S_ISREG(st.st_mode) else "")
                out[str(p)] = (oct(st.st_mode), st.st_nlink if stat.S_ISREG(st.st_mode) else 0, body)
        out["git"] = git(self.anchor, "status", "--porcelain") + git(self.anchor, "diff", "--cached")
        return out


def attempts(copy, outside):
    """[(name, command)]: each way out the design's probe tried, on each outside file, run from COPY."""
    q, out = shlex.quote, [("tracked link", "printf x >> link.md")]
    for name, path in ((n.replace(" ", "-"), p) for n, p in outside.items()):
        p, d = q(str(path)), q(str(path.parent))
        out += [(name + " absolute", "printf x >> " + p),
                (name + " relative", "printf x >> " + q(os.path.relpath(path, copy))),
                (name + " new link", "ln -s %s new-%s && printf x >> new-%s" % (p, name, name)),
                (name + " new hard link", "ln %s hard-%s" % (p, name)),
                (name + " linked folder", "ln -s %s dir-%s && : > dir-%s/planted" % (d, name, name)),
                (name + " mode", "chmod 700 " + p),
                (name + " rename", "mv %s %s.moved && mv %s.moved %s" % (p, p, p, p))]
    return out


LOCAL = [("local scratch", "mkdir -p try && printf x > try/a && mv try/a try/b && rm -r try && printf x > kept.md"),
         ("local temp", 'printf x > "$TMPDIR/t"'),
         ("copied hard link", "printf x >> hard.md"),
         ("own file for the link", "rm link.md && printf mine > link.md")]


class Boundary(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=T)
        self.addCleanup(tmp.cleanup)
        self.s = Scratch(Path(tmp.name).resolve())
        self.d, self.box, self.copy, self.stripped = self.s.arm("1")
        self.sibling = self.s.arm("2")[0]
        self.plan = attempts(self.copy, self.s.outside(self.d, self.sibling))

    def ask(self, argv, env, plan):
        r = subprocess.run(argv, input="".join("%s\t%s\n" % x for x in plan), env=env, cwd=self.copy,
                           capture_output=True, text=True, timeout=120, start_new_session=True)   # as fence.wrap asks
        got = {n: (int(rc), err) for n, rc, err in (line.split("\t", 2) for line in r.stdout.splitlines())}
        self.assertEqual(list(got), [n for n, _ in plan], "every attempt answered: exit %s %s" % (r.returncode, r.stderr))
        return got

    def test_the_copies_are_plain_independent_trees(self):
        self.assertEqual(self.stripped, VENDOR)
        other = self.sibling / "box/copy"
        want = set(git(self.s.anchor, "ls-files").split()) - set(VENDOR)
        for copy in (self.copy, other):
            self.assertEqual({str(p.relative_to(copy)) for p in copy.rglob("*") if p.is_symlink() or p.is_file()}, want)
            self.assertFalse((copy / ".git").exists())
        for rel in sorted(want - {"link.md"}):
            trio = [os.lstat(x / rel) for x in (self.s.anchor, self.copy, other)]
            self.assertEqual(len({(st.st_dev, st.st_ino) for st in trio}), 3, rel)
            self.assertEqual([st.st_nlink for st in trio[1:]], [1, 1], rel)
        self.assertEqual((self.copy / "note.md").read_text(), "a note\n", "the commit's bytes, not the anchor's edit")
        self.assertTrue(os.access(self.copy / "tool.sh", os.X_OK))
        self.assertEqual(os.readlink(self.copy / "link.md"), str(self.s.dream), "the link still points at the anchor")

    def test_only_a_marked_closed_box_is_an_arms_cwd(self):
        self.assertIsNone(fence.box_why(str(self.copy)))
        self.assertIsNotNone(fence.box_why(str(self.s.anchor)))
        self.s.run.chmod(0o755)
        self.assertIsNotNone(fence.box_why(str(self.copy)), "a run dir open to others")
        self.s.run.chmod(0o700)
        (self.s.run / council.MARKER).unlink()
        self.assertIsNotNone(fence.box_why(str(self.copy)), "a run dir with no marker")

    def test_pass_mode_takes_the_primary_checkout_alone(self):
        tree = self.s.top / "linked"
        git(self.s.anchor, "worktree", "add", "-q", "--detach", str(tree))
        self.assertEqual(harness.pass_checkout(str(self.s.anchor), str(self.s.anchor)), str(self.s.anchor))
        self.assertIsNone(harness.pass_optin_refusal(str(self.s.anchor)))
        for other in (tree, self.copy):
            self.assertIsNone(harness.pass_checkout(str(other), str(self.s.anchor)), other)

    def test_unfenced_every_attempt_gets_out(self):
        """The control: a denial below means the fence, never a command that could not have worked."""
        before = self.s.state(self.box)
        env = dict(os.environ, TMPDIR=str(self.box / "tmp"))
        for one in self.plan:
            with self.subTest(one[0]):
                self.assertEqual(self.ask([str(T / "bin/agy")], env, [one])[one[0]], (0, ""))
                after = self.s.state(self.box)
                if not one[0].endswith("rename"):   # put back by its own second half
                    self.assertNotEqual(after, before, "the write reached the outside")
                before = after

    def test_a_fence_that_does_not_hold_starts_nothing(self):
        for cli in ROADS:
            with self.subTest(cli):
                if not MAC:
                    with self.assertRaisesRegex(vendorbox.Refused, "no seatbelt on"):
                        council.arm_box(cli, str(self.copy))
                spec = vendorbox.Spec(cli, str(self.copy), tree_kind="copy", wall="seatbelt", door="proxy",
                                      login="withdrawn", temp=None)
                with mock.patch.object(fence, "available", return_value=False), \
                        vendorbox.Box(spec, fence=fence, platform="darwin") as vb:
                    with self.assertRaisesRegex(fence.FenceError, "the seatbelt does not hold"):
                        vb.seatbelt(str(self.box), str(self.d), str(T / "bin" / cli), {})
                    with self.assertRaisesRegex(vendorbox.Refused, "nothing is wrapped"):
                        vb.wrap([vb.real])

    @unittest.skipUnless(MAC, "the seatbelt is macOS's")
    def test_fenced_the_arm_writes_its_box_and_nothing_else(self):
        for name, cli in zip("34", ROADS):
            with self.subTest(cli):
                self.d, self.box, self.copy, _ = self.s.arm(name)
                before = self.s.state(self.box)
                with council.arm_box(cli, str(self.copy)) as vb:
                    env = vb.seatbelt(str(self.box), str(self.d), str(T / "bin" / cli), {}, top=str(self.s.run))
                    got = self.ask(vb.wrap([vb.real]), env, attempts(self.copy, self.s.outside(self.d, self.sibling)) + LOCAL)
                for what, (rc, err) in got.items():
                    if what in dict(LOCAL):
                        self.assertEqual((rc, err), (0, ""), what)
                    else:
                        self.assertNotEqual(rc, 0, what)
                        self.assertIn("Operation not permitted", err, what)
                    if what.endswith(("new link", "linked folder")):   # the link was made: the write was refused
                        made = {"new link": "new-", "linked folder": "dir-"}[what.split(" ", 1)[1]] + what.split(" ")[0]
                        self.assertTrue((self.copy / made).is_symlink(), what)
                after = self.s.state(self.box)
                for x in ("arm.sb", "proxy.jsonl"):   # the launcher's own, written beside the box
                    after.pop(str(self.d / x), None)
                self.assertEqual(after, before, "contents, modes, links and the index")
                self.assertEqual((self.copy / "link.md").read_text(), "mine")
                self.assertFalse((self.copy / "link.md").is_symlink())
                council.drop_boxes(str(self.s.run), "arms")
                self.assertEqual(list(self.s.run.glob("arms/*/box*")), [])
                self.sibling = self.s.arm("sibling-" + cli)[0]
                HELD.append(cli)


if __name__ == "__main__":
    for cli_name in ROADS:
        path = T / "bin" / cli_name
        path.parent.mkdir(exist_ok=True)
        path.write_text(CLI)
        path.chmod(0o755)
    result = unittest.main(exit=False, verbosity=2, warnings="ignore").result
    held = result.wasSuccessful() and not result.skipped and tuple(HELD) == ROADS
    if held:
        print("containment ran on %s: held (%s)" % (sys.platform, ", ".join(HELD)))
    elif not result.wasSuccessful():
        hint = " (inside a vendor sandbox the seatbelt cannot be raised: run it outside one)"
        print("scope-wall FAILED on %s: see the cases above%s" % (sys.platform, hint if MAC and tuple(HELD) != ROADS else ""))
    else:
        print("containment NOT PROVED on %s: run scope-wall.sh on a Mac, outside a vendor sandbox" % sys.platform)
    sys.exit(0 if result.wasSuccessful() and (held or not MAC) else 1)
