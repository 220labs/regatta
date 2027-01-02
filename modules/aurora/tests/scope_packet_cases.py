"""The weekly council's evidence (council-pass-redo S3), run by scope-council.sh after the roster's own cases, whose peers
and stand-ins it borrows: a real `evolve open`, real git, the real word scan; the scoped readers are stand-ins but in one case."""
import json
import os
import random
import re
import shutil
import subprocess
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import scope_council_cases as base
from scope_council_cases import T, common, sc

import scope_packet as sp

EV = common.load_source("evolve", str(base.MODULE / "bin" / "evolve"))
PEER = EV.peer
SHAPE = "gh" + "p_" + "a" * 24   # made here, so no file holds the shape


def git(repo, *a, **kw):
    return subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True, text=True, **kw).stdout.strip()


class Packet(base.Plan):
    def setUp(self):
        super().setUp()
        self.n = getattr(Packet, "n", 0) + 1
        Packet.n = self.n
        self.anchor, self.other, self.node = (T / ("%s%d" % (w, self.n)) for w in ("reef", "quay", "qz-sealed"))
        for r in (self.anchor, self.other, self.node):
            (r / ".claude").mkdir(parents=True)
            (r / ".claude" / "workflow.json").write_text('{"checkpoint": true, "main": "main", "in_place": ["dreams/", "evolve/"]}')
            git(r, "init", "-q", "-b", "main")
            self.commit(r, "AGENTS.md", "# old\n", days=30)
        (self.node / ".claude" / "words.txt").write_text("zebrafish\n")
        self.commit(self.anchor, "notes.md", "new in the window\n")
        self.commit(self.other, "TODO.md", "the other's list\n")
        self.shut = "qz-shut%d" % self.n   # the confidential scope's own name
        self.scopes = {"open": {"repos": [self.anchor.name, self.other.name]},
                       self.shut: {"repos": [self.node.name], "confidential": True}}
        self.registry(self.scopes)
        (T / "reader").write_text('#!/bin/sh\ncase "$*" in people*) printf \'{"scope": "%s", "state": "observed", "repos_read": 1, "not_read": [], "dated": [], "undated": 0, "closed": 0, "helm_people": {"state": "absent", "names": [], "waited_on": []}}\' "$*";; *--json*) printf \'{"rows": [{"question": "%s"}]}\' "$*";; "--scope "*) echo "Numbers — $*";; *) echo "$@";; esac\n')
        (T / "reader").chmod(0o755)
        self.patch(EV, "peer", lambda name: T / "reader")
        self.common.read_registry = common.read_registry

    def registry(self, scopes, **more):
        repos = {k: {} for s in scopes.values() for k in s["repos"]}
        (T / "repos.json").write_text(json.dumps({"scopes": scopes, "repos": repos, **more}))

    def commit(self, repo, name, text, days=0, said="a change"):
        (repo / name).write_text(text)
        git(repo, "add", "-A")
        at = (datetime.now().astimezone() - timedelta(days=days)).isoformat(timespec="seconds")
        git(repo, "commit", "-qm", said, env={**os.environ, "GIT_COMMITTER_DATE": at, "GIT_AUTHOR_DATE": at})
        return git(repo, "rev-parse", "HEAD")

    def opening(self, scope="open"):
        with mock.patch.object(EV, "run_collectors", lambda *a, **k: ([], [])), mock.patch("builtins.print") as said:
            EV.main(["open", scope, "--json"])
        return json.loads(said.call_args[0][0])

    def prepare(self, opening=None, scope="open", **kw):
        req = sc.request(base.reader(harness=["agy"], model=["%s,%s" % (base.NEON, base.CARBON)]))
        self.run_dir = Path(subprocess.run(["mktemp", "-d", str(T / "run.XXXXXX")], capture_output=True, text=True, check=True).stdout.strip())
        self.packet = sp.prepare(self.common, EV, scope, req, opening or self.opening(scope), str(self.run_dir), **kw)
        self.index = json.loads(self.text("index.json"))
        return self.packet

    def text(self, name):
        return (self.run_dir / "packet" / name).read_text()

    def why(self, what):
        return "; ".join(g["why"] for g in self.index["gaps"] if " of ".join(g[k] for k in ("what", "repo") if k in g).startswith(what))

    def copied(self, rel):
        """The one packet file that holds the second member's REL, as the index names it."""
        return self.text(next(n for n in self.packet["files"] if re.fullmatch(r"repo-1-%s-\d+-%s" % (self.other.name, re.escape(rel)), n)))

    def words(self, *lines):
        (self.node / ".claude" / "words.txt").write_text("".join(ln + "\n" for ln in lines))

    def sources(self, *ats):
        (self.anchor / ".claude" / "evolve-scope.json").write_text(json.dumps({"sources": [
            {"id": "s%d" % n, "lens": "product", "kind": "path", "at": at} for n, at in enumerate(ats)]}))

    def refuses(self, word, **kw):
        with self.assertRaisesRegex(sc.Refused, word):
            self.prepare(**kw)
        self.assertEqual(os.listdir(self.run_dir), [])

    # the roster's cases are scope_council_cases' own
    for _n in [n for n in dir(base.Plan) if n.startswith("test_")]:
        locals()[_n] = None
    del _n

    def test_one_commit_and_the_same_bytes_for_every_arm(self):
        opening, pin = self.opening(), git(self.anchor, "rev-parse", "HEAD")
        real, moved = sp.read, []

        def read(*a):   # HEAD moves in both repos while the readers run
            moved or moved.extend(self.commit(r, "late.md", "too late\n", said="late") for r in (self.anchor, self.other))
            return real(*a)
        with mock.patch.object(sp, "read", read):
            p = self.prepare(opening)
        self.assertEqual((p["commit"], p["roster"]["commit"], self.index["commit"], len(moved)), (pin, pin, pin, 2))
        everything = "".join(self.text(n) for n in p["files"])
        self.assertIn("+new in the window", self.text("diff-0-%s.patch" % self.anchor.name))
        self.assertIn("a change", self.text("commits-1-%s.md" % self.other.name))
        self.assertEqual(self.copied("TODO.md"), "the other's list\n")
        for absent in ("too late", str(self.anchor)):   # after the pin, a path of this host
            self.assertNotIn(absent, everything)
        self.assertNotIn("# old", self.text("diff-1-%s.patch" % self.other.name), "before the window")
        for box in ("a", "b"):
            (self.run_dir / box).mkdir()
            sp.hand(p, str(self.run_dir / box))
        a, b = ({f.name: f.read_bytes() for f in (self.run_dir / x / "packet").iterdir()} for x in "ab")
        self.assertEqual((a, sorted(a)), (b, sorted(p["files"])))
        torn = self.run_dir / "packet" / "lenses.json"
        torn.chmod(0o600)
        torn.write_text("other words")
        (self.run_dir / "c").mkdir()
        with self.assertRaisesRegex(sc.Refused, "not the evidence that was judged"):
            sp.hand(p, str(self.run_dir / "c"))
        self.assertEqual(os.listdir(self.run_dir / "c"), [])

    def test_what_is_missing_is_said(self):
        for name, rc in (("week-digest", 3), ("evolve", 1), ("repos", 1)):
            (T / ("r-" + name)).write_text('#!/bin/sh\necho "/private/path" >&2\necho partial\nexit %d\n' % rc)
            (T / ("r-" + name)).chmod(0o755)
        self.patch(EV, "peer", lambda n: None if n == "interruptions" else T / ("r-" + n) if (T / ("r-" + n)).exists() else T / "reader")
        opening = self.opening()
        self.assertEqual(opening["outside"], "stale")
        self.prepare(opening)
        self.assertEqual(self.why("reader-week-digest"), "unread: week-digest exit 3")
        self.assertEqual(self.why("reader-interruptions"), "unread: interruptions is not installed")
        self.assertEqual(self.why("reader-branches"), "unread: repos exit 1")
        self.assertEqual(self.text("reader-meetings.txt"), "partial", "exit 1 is an answer of its")
        s = self.index["sources"]
        self.assertEqual((s["research"], s["week-digest"], s["knowledge-numbers"], s["carried-findings"]),
                         ("unread: outside: stale, the pen's to read", "unread: see gaps", "reader-knowledge-numbers.txt", "none: no earlier finding"))
        self.assertEqual([x["commits"] for x in self.index["repos"]], [1, 1])
        self.assertIn("unread", s["gate-log"])
        self.assertEqual(set(s), EV.load_lenses()["_source_ids"])
        gone = "unread: no such file at its pin"
        self.assertEqual([self.why(w) for w in ("AGENTS.md of", "PRINCIPLES.md of 0-", "PRINCIPLES.md of 1-", "meetings of 0-")], ["", gone, gone, gone])
        # never on one line: a file beside its repo's name is a hit of the scan's, and a confidential scope's index is refused whole
        self.assertIn({"what": "PRINCIPLES.md", "repo": "1-" + self.other.name, "why": gone}, self.index["gaps"])
        self.assertFalse([ln for ln in self.text("index.json").splitlines() if "PRINCIPLES.md" in ln and self.other.name in ln])
        self.assertEqual(tuple(re.sub(r"-\d+-(?=[A-Z])", "-", s[n]) for n in ("agents-md", "principles", "meeting-notes", "todo")),
                         ("the copy, repo-1-%s-AGENTS.md" % self.other.name, "unread: see gaps", "unread: see gaps", "repo-1-%s-TODO.md" % self.other.name))

    def test_a_reader_that_answers_in_part_or_hangs(self):
        (T / "part").write_text('#!/bin/sh\ncase "$*" in *conformance*) exit 1;; *--list*) echo \'{"partial": true, "rows": []}\'; exit 0;; "--scope open") echo "| interruptions, last 7 days (x) | ⚠ bin/interruptions exited 1 |"; exit 0;; '
                                '*--promote*) sleep 60 & echo $! > %s/child; wait;; '
                                'meetings*) echo "one row"; echo "Traceback (most recent call last):" >&2; exit 1;; esac\necho "$@"\n' % T)
        (T / "part").chmod(0o755)
        opening = self.opening()
        self.patch(EV, "peer", lambda n: T / "part")
        real, kill, ours = sp.ended, os.killpg, []

        def killpg(pid, sig):   # a number that is reaped may be another's
            os.kill(pid, 0)
            ours.append(pid)
            kill(pid, sig)

        def ended(p, most):   # the hanging reader alone meets its bound early, once it hangs
            if "--promote-tags" in p.args:
                for _ in range(3000):
                    if (T / "child").exists() and (T / "child").read_text().strip():
                        break
                    time.sleep(0.02)
                most = 0.1
            return real(p, most)
        with mock.patch.object(sp, "ended", ended), mock.patch.object(sp.os, "killpg", killpg):
            self.prepare(opening)
        self.assertEqual(len(ours), len(sp.READERS))
        self.assertEqual(self.why("reader-meetings"), "unread: evolve exit 1")
        self.assertEqual(self.why("reader-promote-tags"), "unread: week-digest did not end in time")
        self.assertEqual(self.why("reader-conformance"), "unread: evolve exit 1")
        self.assertIn("partial", self.why("reader-interruptions"))
        self.assertIn("(no row)", self.text("reader-interruptions.txt"))
        self.assertIn("partial", self.why("reader-knowledge-numbers"))
        state = subprocess.run(["ps", "-o", "stat=", "-p", (T / "child").read_text().strip()], capture_output=True, text=True).stdout
        self.assertIn(state.strip()[:1], ("", "Z"), "what the reader started is gone")

    def test_a_longer_window_reaches_the_readers_too(self):
        f = EV.label_path("open", ".opening")
        opening = self.opening()
        since = (datetime.now().astimezone() - timedelta(days=15)).isoformat()
        f.write_text(json.dumps(dict(json.loads(f.read_text()), since=since)))
        self.commit(self.anchor, "x.md", "x\n")
        self.prepare(dict(opening, manifest_sha=EV.file_sha(f)))
        self.assertIn("--days 16 ", self.text("reader-week-digest.txt"), "counted from now: 15 and a little")
        self.assertEqual(self.index["since"][:10], since[:10])
        since = (datetime.now().astimezone() - timedelta(days=14, minutes=-9)).isoformat()   # nine minutes short of whole days
        f.write_text(json.dumps(dict(json.loads(f.read_text()), since=since)))
        self.prepare(dict(opening, manifest_sha=EV.file_sha(f)))
        self.assertIn("--days 15 ", self.text("reader-interruptions.txt"), "a reader may start past those minutes")

    def test_the_real_readers_take_these_arguments(self):
        self.commit(self.other, "tag.md", "<!-- promote: a rule -->\n")
        opening = self.opening()
        self.patch(EV, "peer", PEER)
        self.prepare(opening)
        self.assertIn("<projects>/%s/tag.md" % self.other.name, self.text("reader-promote-tags.txt"))
        for n in self.packet["files"]:
            self.assertNotIn(str(T), self.text(n), n)
        got = self.text("reader-knowledge-numbers.txt")   # its own names for the rows, as it prints them today
        for row in ("Numbers — ", "| | Value |\n| --- | --- |\n| commits on main, ", "\n| `claude/*` branches", "\n| `**Decide:**` items", "\n| docs stood by default, ",
                    "\n| interruptions, last ", "\n| projects with a transcript this week and no memory link | ", "\n| project | shipped 7d ", "\n| %s | " % self.other.name):
            self.assertIn(row, got)
        for row in ("plan now", "proxy, last 7 days (by host)", "sessions this week", "budget", "vault", "skills", "settings", "oal"):
            self.assertNotIn(row, got)
        self.assertEqual({(g["what"], g["why"]) for g in self.index["gaps"] if g["what"].startswith("reader-")},
                         {("reader-knowledge-numbers.txt", "left out: a figure over every scope")})

    def test_the_week_digest_is_judged_whole_and_clipped_after(self):
        """The real week-digest: its own cut at 400 characters would let half a name past the check."""
        said = {"plain": "z " * 300, "cjk": "\u8a71" * 450, "exact": "e" * 400, "path": "p" * 380 + " %s/deep/er and on" % self.other,
                "many": "m " * 30,
                "quoted": "why does it say (no whole pull recorded), or | x | \u26a0 bin/interruptions failed", "phrase": "y " * 190 + "Purple Heron Holdings owes us"}
        logs = Path(os.environ["HOME"]) / ".claude" / "projects" / common.project_slug(str(self.anchor))
        logs.mkdir(parents=True)
        for sid, text in said.items():
            (logs / (sid + ".jsonl")).write_text(json.dumps({"type": "user", "origin": {"kind": "human"}, "sessionId": sid, "cwd": str(self.anchor),
                "timestamp": (datetime.now(timezone.utc) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S.000Z"), "message": {"content": text}}) + "\n" if sid != "many" else "".join(json.dumps({"type": "user", "origin": {"kind": "human"},
                "sessionId": sid, "uuid": "u%d" % n, "cwd": str(self.anchor), "timestamp": (datetime.now(timezone.utc) - timedelta(minutes=90 - n)).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                "message": {"content": "%d %s" % (n, text * 9)}}) + "\n" for n in range(9)))
        self.words("Purple Heron Holdings")
        opening = self.opening()
        self.patch(EV, "peer", lambda n: PEER(n) if n == "week-digest" else T / "reader")
        with mock.patch.object(sp, "PIECE_CAP", 8_100):   # the cap is a prompt's, not a session's
            with mock.patch.object(sp, "WHOLE", ()):
                self.prepare(opening)
        got = self.text("reader-week-digest.txt")
        lines = [ln[2:] for ln in got.splitlines() if ln.startswith("- ")]
        self.assertEqual(len([ln for ln in lines if " m m m" in ln]), 9)
        lines = [ln for ln in lines if " m m m" not in ln]
        self.assertEqual(sorted(lines), sorted(["z " * 200 + " [\u2026]", "\u8a71" * 400 + " [\u2026]", "e" * 400, said["quoted"],
                                                ("p" * 380 + " <projects>/%s/deep/er and on" % self.other.name)[:400] + " [\u2026]"]))
        self.assertEqual((self.why("reader-week-digest"), "Purple" in got), ("withheld: a confidential scope's word", False), "that prompt alone")

    def test_interruptions_are_judged_whole_and_clipped_after(self):
        name, asked = "Purple Heron Holdings", "q" * 95
        rows = [{"date": "d", "channel": "ask", "project": "p", "kind": "k", "question": q, "answer": a, "fenced": f, "session": "x/_secrets/p.md" if q == "kept shut" else "x/docs/p.md"} for q, a, f in (
            ("kept shut", "a", False),
            (asked + " " + name, None, False), (asked + " gh" + "p_" + "a" * 24, "", False), ("fine", "b" * 50 + " " + name, False),
            ("shut", "", True), ("see %s/x \u201cand\u201d\nmore " % self.other + "z" * 200, "yes", False))]
        (T / "rows.json").write_text(json.dumps({"rows": rows}))
        (T / "asks").write_text('#!/bin/sh\ncat %s/rows.json\n' % T)
        (T / "asks").chmod(0o755)
        self.words(name)
        opening = self.opening()
        self.patch(EV, "peer", lambda n: T / ("asks" if n == "interruptions" else "reader"))
        self.prepare(opening)
        want = ("see <projects>/%s/x \u201cand\u201d\nmore " % self.other.name + "z" * 200)[:110] + " [\u2026]"
        self.assertEqual([json.loads(ln) for ln in self.text("reader-interruptions.txt").splitlines()],
                         [{"date": "d", "channel": "ask", "project": "p", "kind": "k", "question": want, "answer": "yes"}])
        self.assertEqual({(g["why"], g["pieces"]) for g in self.index["gaps"] if g["what"] == "reader-interruptions.txt"},
                         {("withheld: a confidential scope's word", 2), ("withheld: a credential's shape", 1),
                          ("withheld: a path the secrets guard closes", 1)})

    def test_a_promote_line_is_judged_with_its_neighbours(self):
        (self.other / "_secrets").mkdir()
        (self.other / "_secrets" / "a.md").write_text("<!-- promote: from a closed folder -->\n")
        self.commit(self.other, "tag.md",
                    "- Pin it. <!-- promote: coding -->\n\n\n\nabout Purple\nHeron <!-- promote: a -->\n\n\n\n<!-- promote: b --> Purple\nHeron\n\n\n\n"
                    "<!-- promote: the Purple\nHeron rule -->\n\n\n\nthe `<!-- promote:` mark\n\n\n\n<!-- promote: c --> Never retry")
        (self.other / "door.md").symlink_to("_secrets/a.md")
        (T / "vault").mkdir(exist_ok=True)
        (T / "vault" / "tagged.md").write_text("<!-- promote: the vault's own -->\n")
        (self.other / "vault.md").symlink_to(T / "vault" / "tagged.md")
        self.words("Purple Heron")
        opening = self.opening()
        self.patch(EV, "peer", lambda n: PEER(n) if n == "week-digest" else T / "reader")
        self.prepare(opening)
        got = self.text("reader-promote-tags.txt")
        at = "<projects>/%s/tag.md:" % self.other.name
        self.assertEqual((got.splitlines(), {(g["why"], g["pieces"]) for g in self.index["gaps"] if g["what"] == "reader-promote-tags.txt"}),
                         ([at + "1:- Pin it. <!-- promote: coding -->", at + "20:the `<!-- promote:` mark", at + "24:<!-- promote: c --> Never retry"],
                          {("withheld: a confidential scope's word", 3), ("withheld: a path the secrets guard closes", 1),
                           ("left out: a promote line read through a link", 2)}))
        real = sp.read

        def read(*a):   # the file moves on before its line is judged
            out = real(*a)
            if "--promote-tags" in a[3]:
                (self.other / "tag.md").write_text("another line\n")
            return out
        with mock.patch.object(sp, "read", read):
            self.prepare()
        self.assertIn("whose file has changed since", self.why("reader-promote-tags"))
        self.assertEqual(sp.own_lines(mock.Mock(leave_names=lambda p: []), "promote-tags", "(promote-tags stopped at /x/_secrets/a.md after 180s — partial result)\n"),
                         (["(promote-tags stopped at its time limit after 180s — partial result)"], []))

    def test_a_long_line_beside_an_edit_costs_that_diff_alone(self):
        for days, edit in ((20, "old"), (0, "new")):
            self.commit(self.other, "data.md", "x" * 310_000 + "\n1\n2\n3\n4\n5\n%s\n" % edit, days=days)
        self.commit(self.other, "small.md", "a small one\n")
        with mock.patch.object(sp, "PIECE_CAP", 60_000):
            self.prepare()
        self.assertIn("past the size cap", self.why("diff-1"))
        diff = self.text("diff-1-%s.patch" % self.other.name)
        self.assertEqual(("+a small one" in diff, "data.md" in diff), (True, False))

    def test_a_message_is_read_as_it_is_stored(self):
        self.words("Z\u00e9bra Holdings")
        git(self.other, "config", "i18n.logOutputEncoding", "ISO-8859-1")
        self.commit(self.other, "n.md", "n\n", said="the Z\u00e9bra Holdings deal")
        self.prepare()
        self.assertIn("a confidential scope's word", self.why("commits-1"))
        self.assertNotIn("bra Holdings", self.text("commits-1-%s.md" % self.other.name))

    def test_a_name_over_the_edge_of_a_hunk(self):
        lines = ["line %d\n" % n for n in range(1, 40)]
        lines[9:11] = ["deal with Purple Heron\n", "Holdings is late\n"]
        at_line = {"after.md": 7, "before.md": 14, "far.md": 30}   # its first words, or its last, are in the three lines around
        for name in at_line:
            self.commit(self.other, name, "".join(lines), days=20)
        for name, at in at_line.items():
            self.commit(self.other, name, "".join(lines[:at - 1] + ["changed %s\n" % name] + lines[at:]))
        self.words("Purple Heron Holdings")
        for context in ("0", "30"):   # and no config of the repo's says how many lines go
            git(self.other, "config", "diff.context", context)
            self.prepare()
            diff = self.text("diff-1-%s.patch" % self.other.name)
            self.assertEqual([w in diff for w in ("+changed far.md", "Purple", "Holdings is", "after.md", "before.md")], [True] + [False] * 4)
            self.assertEqual(sorted(set(re.findall(r"line \d+", diff))), ["line 27", "line 28", "line 29", "line 30", "line 31", "line 32", "line 33"])
        self.assertIn("a confidential scope's word", self.why("diff-1"))

    def test_a_submodules_move_is_always_told(self):
        for sha, days in (("1" * 40, 20), ("2" * 40, 0)):
            git(self.other, "update-index", "--add", "--cacheinfo", "160000,%s,lib" % sha)
            (self.other / ".gitmodules").write_text('[submodule "lib"]\n\tpath = lib\n\turl = x\n\tignore = all\n')
            git(self.other, "add", ".gitmodules")
            at = (datetime.now().astimezone() - timedelta(days=days)).isoformat(timespec="seconds")
            git(self.other, "commit", "-qm", "lib", env={**os.environ, "GIT_COMMITTER_DATE": at, "GIT_AUTHOR_DATE": at})
        self.prepare()
        self.assertIn("1\t1\tlib", self.text("files-1-%s.txt" % self.other.name))
        self.assertIn("+Subproject commit " + "2" * 40, self.text("diff-1-%s.patch" % self.other.name))

    def test_a_clone_behind_its_origin_says_so(self):
        for repo in (self.anchor, self.other):
            tips = [self.commit(repo, "n%d.md" % n, "n\n") for n in range(3)]
            git(repo, "update-ref", "refs/remotes/origin/main", tips[-1])
            git(repo, "reset", "-q", "--hard", "HEAD~3")
        self.prepare()
        want = "partial: its clone holds 3 commit(s) of origin's that what was read lacks"
        self.assertEqual([self.why(w) for w in ("0-", "1-")], [want, want])
        self.assertIn("a change", self.text("commits-1-%s.md" % self.other.name))
        git(self.other, "checkout", "-q", "-b", "side")
        real = subprocess.run

        def run(argv, *a, **kw):   # no answer to that alone costs no pin
            if "rev-list" in argv and "--count" in argv and str(self.anchor) in argv:
                raise subprocess.TimeoutExpired(argv, 1)
            return real(argv, *a, **kw)
        git(self.other, "remote", "add", "origin", str(T / "gone"))   # not fetched under that name
        git(self.other, "update-ref", "refs/remotes/origin/trunk", tips[-1])
        git(self.other, "update-ref", "-d", "refs/remotes/origin/main")
        self.prepare()
        self.assertTrue(self.why("1-").endswith("primary one; whether origin holds more could not be read"), self.why("1-"))
        git(self.other, "update-ref", "refs/remotes/origin/main", tips[-1])
        with mock.patch.object(sp.subprocess, "run", run):
            self.prepare()
        self.assertEqual((self.why("0-"), self.why("1-").endswith("primary one; " + want)), ("whether origin holds more could not be read", True))

    def test_an_unread_member_is_said_to_be_unread(self):
        git(self.other, "symbolic-ref", "HEAD", "refs/heads/none-yet")
        self.prepare()
        self.assertEqual((self.why("1-"), self.index["repos"][1]["commit"]), ("unread: git gives no whole history of it over the window", None))

    def test_a_wait_is_judged_by_its_whole_item(self):
        """The line that leaves is cut to a width, so half a name may stand at its edge."""
        import fence  # noqa: PLC0415
        row = {"who": "Sam", "listed": True, "owner": False, "since": "2026-12-01", "days": 26, "line": 3, "text": "\u2026waits on Sam, for Quetz\u2026",
               "whole": "It waits on Sam, for Quetzal Harbour", "repo": "r", "path": "TODO.md"}
        got = {"scope": "s", "state": "observed", "repos_read": 1, "not_read": [], "dated": [row], "undated": 2, "closed": 0,
               "helm_people": {"state": "absent", "names": [], "waited_on": []}}
        lines, lost = sp.own_lines(fence, "people", json.dumps(got))
        self.assertEqual((lines[0], lost), ("1 dated, 2 with no date", []))
        self.assertIn("Quetzal Harbour", lines[1][0])
        self.assertTrue("since 2026-12-01  Sam" in lines[1][1] and "Harbour" not in lines[1][1])
        self.assertIn("  helm/people: absent", lines)
        for change in ({"not_read": ["gone: not on this host"]}, {"state": "inaccessible"}, {"helm_people": {"state": "unread", "names": [], "waited_on": []}}):
            with self.subTest(change=change):
                self.assertRegex(sp.own_lines(fence, "people", json.dumps(dict(got, **change)))[0][0], sp.PARTIAL)
        text = str(sp.own_lines(fence, "people", json.dumps(dict(got, state="inaccessible", dated=[])))[0])
        self.assertTrue("nothing is known of its waits" in text and "0 dated" not in text)
        with self.assertRaises(ValueError):
            sp.own_lines(fence, "people", "no json")

    def test_only_a_readers_own_line_says_partial(self):
        for line, told in (("_12 sessions from qz's mirror (pulled 3 min ago), 2 sessions from qy's mirror (no whole pull recorded)._", False),   # evolve's to judge
                           ("_0 sessions from qz's mirror (pulled 40000 min ago)._", False),
                           ("| interruptions, last 7 days (x) | \u26a0 bin/interruptions exited 1 |", True), ("(promote-tags stopped at 180 s)", True),
                           ("- _12 sessions from qz's mirror (no whole pull recorded)._", False), ("- | x | \u26a0 bin/interruptions exited 1 |", False),
                           ("_the transcript mirror not read: the regatta core predates mirror_fence \u2014 update the regatta plugin._", True),
                           ("_mirror: a b is no ssh destination._", True), ("_mirror: x not UTF-8 \u2014 this host's transcripts only._", True),
                           ("_mirror: not configured (a b is no ssh destination \u2014 not pulled) \u2014 this host's transcripts only._", True),
                           ("_mirror: not configured (wharf/transcript-mirror) \u2014 this host's transcripts only._", False),
                           ("_mirror: k: qy named twice \u2014 pulled once; k: qz named twice \u2014 pulled once._", False),
                           ("_mirror: k: qy named twice \u2014 pulled once; k: 'a b' is no ssh destination \u2014 not pulled._", True)):
            with self.subTest(line=line):
                self.assertEqual(bool(re.search(sp.PARTIAL, "a line\n%s\n" % line)), told)

    def test_copies_that_come_late_are_said_and_a_leftover_folder_is_not(self):
        mirror, key = common.MIRROR_DIR, common.CONFIG / "wharf" / "transcript-mirror"
        self.addCleanup(EV._digest_peer.cache_clear)
        self.addCleanup(shutil.rmtree, key.parent, True)
        opening = self.opening()
        self.patch(EV, "peer", lambda n: PEER(n) if n == "week-digest" else T / "reader")
        EV._digest_peer.cache_clear()
        held = mirror / "qy" / "projects" / "transcripts" / "p" / "a.jsonl"
        # (the host the key names, if a copy of this week is held, the minutes since the last whole one or None for none on record)
        for named, fresh, minutes, line, told in (
                ("", False, 80_000, "(pushed 80000 min ago)", False), ("", False, None, "(no whole push recorded)", False),
                ("", True, 40_000, "(pushed 40000 min ago)", True), ("", True, None, "(no whole push recorded)", True),
                ("", True, 3, "(pushed 3 min ago)", False),
                ("qy\n", False, 40_000, "(pulled 40000 min ago)", True), ("qy\n", False, None, "(no whole pull recorded)", True),
                ("qy\n", False, 3, "(pulled 3 min ago)", False)):
            with self.subTest(named=named, fresh=fresh, minutes=minutes):
                held.parent.mkdir(parents=True, exist_ok=True)
                held.write_text("{}\n") if fresh else held.unlink(missing_ok=True)
                at = mirror / "qy.at"
                at.unlink(missing_ok=True) if minutes is None else at.write_text("%d\n" % (time.time() - minutes * 60))
                key.write_text(named) if named else key.unlink(missing_ok=True)
                self.prepare(opening)
                self.assertIn(line, self.text("reader-week-digest.txt"))
                self.assertEqual("did not come here whole" in self.why("reader-week-digest"), told)

    def test_an_opening_that_is_not_the_manifests(self):
        good = self.opening()
        for k, v in (("manifest_sha", "0" * 64), ("manifest_sha", None), ("cutoff", "2026-01-01T00:00:00+00:00"), ("scope", "shut")):
            with self.subTest(k=k, v=v):
                self.refuses("evolve open again", opening=dict(good, **{k: v}))
        f = EV.label_path("open", ".opening")   # both agree, on a day that is past
        old = (datetime.now().astimezone() - timedelta(days=2)).isoformat()
        f.write_text(json.dumps(dict(json.loads(f.read_text()), cutoff=old)))
        self.refuses("not of this day", opening=dict(good, cutoff=old, manifest_sha=EV.file_sha(f)))
        good, mine = self.opening(), self.anchor / ".claude" / "evolve-scope.json"
        with mock.patch.object(EV, "load_lenses", lambda real=EV.load_lenses: dict(real(), _sha="0" * 64)):
            self.refuses("what it read has changed", opening=good)
        mine.write_text(json.dumps({"findings_max": 2}))
        self.refuses("what it read has changed", opening=good)
        self.opening()
        self.refuses("evolve open again", opening=good)   # a second open replaced it

    def test_a_packet_is_whole_or_not_there(self):
        real, n = os.open, []

        def full(path, flags, *a, **kw):
            if ".part" in str(path):
                n.append(1)
                if len(n) == 3:
                    raise OSError(28, "No space left on device")
            return real(path, flags, *a, **kw)
        with mock.patch.object(os, "open", full):
            self.refuses("No space left")
        p = self.prepare()
        (self.run_dir / "packet" / "lenses.json").unlink()
        (self.run_dir / "box").mkdir()
        with self.assertRaisesRegex(sc.Refused, "not the evidence that was judged"):
            sp.hand(p, str(self.run_dir / "box"))
        with self.assertRaisesRegex(sc.Refused, "could not be written"):
            sp.hand(self.prepare(), str(self.run_dir / "no-box"))

    def test_the_vault_and_a_separate_staging_stay_out(self):
        vault = T / "vault"
        if not (vault / ".git").exists():   # another case may have made the folder
            (vault / "evolve").mkdir(parents=True, exist_ok=True)
            git(vault, "init", "-q", "-b", "main")
            self.commit(vault, "AGENTS.md", "the vault's own words\n")
        self.commit(vault, "evolve/2026-01-01.findings.json", json.dumps({"findings": [
            {"id": "f1", "status": {"proposal": "routed"}, "benefit_check": {"due": "2026-01-02", "check": "the vault's own words"}}]}))
        self.registry({"atlas": {"repos": [self.anchor.name, self.other.name]}, self.shut: self.scopes[self.shut]})
        opening = self.opening("atlas")
        self.assertEqual(len(opening["reconciled"]["due_checks"]), 1)
        staged = Path(opening["staging"])
        self.assertFalse(str(staged).startswith(str(self.anchor)))
        (staged / "evolve").mkdir(parents=True, exist_ok=True)
        (staged / "evolve" / "draft.md").write_text("a draft in staging\n")
        self.prepare(opening, scope="atlas")
        everything = "".join(self.text(n) for n in self.packet["files"])
        for absent in ("the vault's own words", "a draft in staging", str(staged)):
            self.assertNotIn(absent, everything)
        self.assertIn("records are in the vault", self.why("carried"))
        self.assertIn("no such file", self.why("meetings of 0-"))
        (vault / "meetings").mkdir()
        self.prepare(opening, scope="atlas")
        self.assertIn("records are in the vault", self.why("meetings of 0-"))
        (self.other / "meetings").mkdir()
        self.commit(self.other, "meetings/a.md", "a\n")
        (T / "cfg" / "aurora" / "scopes").mkdir(parents=True, exist_ok=True)
        profile = T / "cfg" / "aurora" / "scopes" / "atlas.json"
        profile.write_text(json.dumps({"sources": [{"id": "s0", "lens": "product", "kind": "path", "at": "{repo}/meetings"},
                                                   {"id": "s1", "lens": "product", "kind": "path", "at": "{anchor}/meetings/"}, *(
                                                   {"id": "s%d" % n, "lens": "product", "kind": "path", "at": at} for n, at in enumerate(
                                                       ("{anchor}/meetings/m.md", "{anchor}/evolve/2026-01-01.findings.json", "{anchor}"), 2))]}))
        (vault / "meetings" / "m.md").write_text("m\n")
        self.addCleanup(profile.unlink)
        self.prepare(scope="atlas")
        self.assertIn("a folder", self.why("meetings of 1-"))
        self.assertEqual(self.why("meetings of 0-").count("records are in the vault"), 1, "a trailing slash is the same source")
        self.assertEqual([self.why(w + " of 0-") for w in ("meetings/m.md", "evolve/2026-01-01.findings.json")], ["unread: this scope's records are in the vault"] * 2)
        self.assertEqual(self.index["sources"]["s4"], "the copy")
        for repos in (["vault", self.anchor.name], [self.anchor.name, "vault"]):
            self.registry({"open": {"repos": repos}, self.shut: self.scopes[self.shut]})
            opening = self.opening()
            for here in (vault, T / "not-here", self.other):   # the key's folder, its name alone, and another repo that is here
                with self.subTest(repos=repos, here=here), mock.patch.dict(os.environ, {"ATLAS_VAULT": str(here)}):
                    self.refuses("the vault is one of", opening=opening)
        side, sub = T / "vault-side", vault / "sub"   # another checkout of it, and a folder in it
        git(vault, "worktree", "add", "-q", str(side))
        sub.mkdir()
        for member in ("vault-side", "vault/sub"):
            self.registry({"open": {"repos": [self.anchor.name, member]}, self.shut: self.scopes[self.shut]})
            with self.subTest(member=member):
                self.refuses("the vault is one of")
        nested = T / "infra" / "vault"   # another repo of that folder name is no vault, whether the key names one or none is set
        nested.mkdir(parents=True)
        git(nested, "init", "-q", "-b", "main")
        self.commit(nested, "AGENTS.md", "a repo\n")
        self.registry({"open": {"repos": [self.anchor.name, "infra/vault"]}, self.shut: self.scopes[self.shut]})
        self.prepare()
        inside = self.anchor / "kept"   # week-digest walks into a checkout inside a member
        inside.mkdir()
        git(inside, "init", "-q", "-b", "main")
        with mock.patch.dict(os.environ, {"ATLAS_VAULT": str(inside)}):
            self.refuses("the vault is one of")
        self.commit(inside, "AGENTS.md", "x\n")   # and where the key names a worktree of it elsewhere
        git(inside, "worktree", "add", "-q", str(T / "kept-side"))
        with mock.patch.dict(os.environ, {"ATLAS_VAULT": str(T / "kept-side")}):
            self.refuses("the vault is one of")
        shutil.rmtree(inside)
        key = T / "cfg" / "atlas" / "vault"
        key.rename(key.with_name("kept"))
        self.addCleanup(key.with_name("kept").replace, key)
        self.prepare()
        for broken in (lambda: key.symlink_to(T / "moved-away"), lambda: key.write_bytes(b"\xff\xfev\0")):
            broken()
            self.refuses("atlas/vault key does not read")
            key.unlink()
        aside = key.parent.with_name("atlas-aside")   # and where its folder is a link to nothing, or closed
        key.parent.rename(aside)
        self.addCleanup(lambda: aside.exists() and aside.rename(key.parent))
        self.prepare()
        key.parent.symlink_to(T / "moved-away")
        self.refuses("atlas/vault key does not read")
        key.parent.unlink()
        aside.rename(key.parent)
        if os.geteuid():
            self.addCleanup(key.parent.chmod, 0o755)
            key.parent.chmod(0)
            self.refuses("atlas/vault key does not read")
            key.parent.chmod(0o755)

    def test_carried_findings_are_the_ones_the_opening_counted(self):
        (self.anchor / "evolve").mkdir()
        self.commit(self.anchor, "evolve/2026-01-01.findings.json", json.dumps({"findings": [{"id": "f1", "claim": "kept"}]}))
        opening = self.opening()
        self.prepare(opening)
        self.assertEqual((json.loads(self.text("carried.jsonl"))["claim"], self.why("carried")), ("kept", ""))
        (self.anchor / "evolve/2026-01-01.findings.json").write_text(json.dumps({"findings": [{"id": "f1", "claim": "typed after the open"}]}))
        self.prepare(opening)   # as many, and other words
        self.assertIn("changed since the opening", self.why("carried"))
        self.assertNotIn("carried.jsonl", self.packet["files"])
        with mock.patch.object(EV, "carried_by_id", lambda *a: ({}, ["HEAD:evolve/"])):   # no answer is no change
            self.prepare(opening)
        self.assertEqual(self.why("carried"), "unread: git did not finish")
        with mock.patch.object(EV, "carried_by_id", lambda *a: ({}, ["HEAD:evolve/"])):   # nor is one at the opening alone
            opening = self.opening()
        self.prepare(opening)
        self.assertEqual(self.why("carried"), "unread: git did not finish")

    def test_no_plain_scan_would_see_these(self):
        claims = {"a": "kept\nZebrafish", "b": "x\tzebrafish", "c": "a\n" + SHAPE, "d": "half \ud83d", "e": "fine",
                  "f": "the Purple\n> Heron", "g": "long " * 9000}
        (self.anchor / "evolve").mkdir()
        self.commit(self.anchor, "evolve/2026-01-01.findings.json", json.dumps({"findings": [{"id": k, "claim": v} for k, v in claims.items()]}))
        self.commit(self.anchor, "wrapped.md", "about the Purple\nHeron deal\n")
        self.commit(self.other, "new.md", "about the Purple\nHawk deal\n", days=20)
        self.commit(self.other, "new.md", "about the Purple\nHeron deal\n")   # a line of the old side between them
        self.commit(self.other, "old.md", "about the Purple\nHeron deal\n", days=20)
        self.commit(self.other, "old.md", "about the Purple\nHawk\nHeron deal\n")
        self.commit(self.other, "n.patch", "+about the Purple\n+Heron deal\n")   # a diff in another text
        self.commit(self.other, "n.json", json.dumps({"diff": "+about the Purple\n+Heron deal\n"}) + "\n")
        self.commit(self.other, "last.md", "about the Purple\nHawk deal", days=20)
        self.commit(self.other, "last.md", "about the Purple\nHeron deal\n")   # git's note on the old side's last line between them
        self.commit(self.other, "p.md", "p\n", said="beta begins")   # the newest stands first in the list
        self.commit(self.other, "q.md", "q\n", said="it ends in alpha")
        self.words("zebrafish", "Purple Heron", "re:alpha[\\s\\S]{0,200}beta")
        self.commit(self.other, "n.md", "ok\n", said="the %s-agent host pays late" % self.shut)
        with mock.patch.object(sp, "PIECE_CAP", 40_000):
            self.prepare()
        everything = "".join(self.text(n) for n in self.packet["files"])
        for absent in ("ebrafish", SHAPE, "Heron", "%s-agent" % self.shut, "in alpha"):
            self.assertNotIn(absent, everything)
        self.assertEqual([json.loads(ln)["id"] for ln in self.text("carried.jsonl").splitlines()], ["d", "e"])

    def test_a_pattern_reads_an_escaped_newline_both_ways(self):
        (self.anchor / "evolve").mkdir()
        self.commit(self.anchor, "evolve/2026-01-01.findings.json", json.dumps({"findings": [
            {"id": "a", "claim": "the purple\nheron deal"}, {"id": "b", "claim": "the purple\nowl deal"}, {"id": "c", "claim": "fine"}]}))
        self.words("re:purple heron(?:s)?", "Purple Owl")
        self.prepare()
        self.assertEqual([json.loads(ln)["id"] for ln in self.text("carried.jsonl").splitlines()], ["c"])

    def test_an_anchored_pattern_meets_a_strings_start(self):
        rx = r"(?m)^Purple Owl$"
        row = '{"claim": "Purple Owl"}'
        for name, text in (("carried.jsonl", row), ("opening.json", '{\n "a": "x\\\\"\n}'), ("d.patch", "diff --git a/x b/x\n+" + row),
                           ("e.jsonl", '{"claim": "Purple Owl\\r\\nis late"}'), ("f.jsonl", '{"claim": "late\\rPurple Owl"}'),
                           ("g.jsonl", '{"claim": "late\\fPurple Owl"}'), ("h.json", json.dumps({"log": row})),
                           ("i.json", json.dumps({"log": json.dumps({"log": json.dumps(["x", "Purple Owl"])})}))):
            with self.subTest(name=name):
                self.assertEqual(self.screened({name: [text]}, rx)[1], {} if name == "opening.json" else {name: 1})
        text = 'Tern "Red" Co'
        for deep in range(6):
            self.assertEqual(self.screened({"c.jsonl": [text]}, r'(?m)^Tern "Red" Co$')[1], {"c.jsonl": 1}, text)
            text = json.dumps({"claim": text})
        self.assertEqual(self.screened({"c.md": ["about the Purple Owl here"]}, rx)[1], {})

    def test_a_slash_json_escapes(self):
        side = T / ("sideslash%d" % self.n)
        git(self.node, "worktree", "add", "-q", str(side))
        self.words("Acme/Beta")
        for name, text in (("a.json", "Acme/Beta deal"), ("b.json", "see %s/plan.md" % side), ("c.json", "and/or")):
            self.commit(self.other, name, '{"p": "%s"}\n' % text.replace("/", "\\/"))
        self.prepare()
        diff = self.text("diff-1-%s.patch" % self.other.name)
        self.assertEqual([w in diff for w in ("Acme", side.name, "and\\/or")], [False, False, True])

    def test_json_in_json_is_read_too(self):
        (self.anchor / "evolve").mkdir()
        self.commit(self.anchor, "evolve/2026-01-01.findings.json", json.dumps({"findings": [
            {"id": "a", "claim": 'the Acme "Red" Ltd deal'}, {"id": "b", "claim": 'a "fine" one'},
            {"id": "c", "claim": "it said\nReef\\bob is late"}, {"id": "d", "claim": "a\\bc is fine"}]}))
        names = ('Acme "Red" Ltd', "Z\u00e9bra Holdings", "Smith & Co", "Owl \U0001f989 Bay", "Gull\\Tern", "Reef\\bob")
        self.words(*names)
        for n, name in enumerate(names):
            text = "the %s deal" % name
            for deep in range(1, 4):
                text = json.dumps({"log": text}).replace("&", "\\u0026")
                self.commit(self.other, "n%d-%d.json" % (n, deep), text + "\n")
        self.commit(self.other, "ok.json", json.dumps({"log": json.dumps({"p": 'caf\u00e9 "x"'})}) + "\n")
        self.prepare()
        self.assertEqual([json.loads(ln)["id"] for ln in self.text("carried.jsonl").splitlines()], ["b", "d"])
        self.assertEqual(re.findall(r"(?m)^diff --git a/(\S+\.json)", self.text("diff-1-%s.patch" % self.other.name)), ["ok.json"])

    def test_a_name_as_a_page_or_an_address_writes_it(self):
        self.words("Smith & Co", "Purple Heron", "Z\u00e9bra Holdings", "A+E Networks")
        for text in ("Smith &amp;amp; Co", "Smith &#0038; Co", "docs/Purple%2520Heron.md", "Purple&nbsp;Heron", "Z&eacute;bra Holdings", "Purple He&shy;ron",
                     "Purple%0AHeron", "Smith &#00000038; Co", "Purple%00Heron", "Purple\u200e Heron", "https://example.org/s?hl=en&q=Purple+Heron&n=1",
                     '<a href="/s?a=1&amp;q=Smith+%26+Co">', '?q="Purple+Heron"+deal', '<a href="/s?q=&quot;Purple+Heron&quot;">', "?q=(Purple+Heron)+x",
                     "?b=" + "x" * 310 + "+Purple+Heron", "?u=x&quote=Purple+Heron", "?f[name]=Purple+Heron", "/s#q=Purple+Heron",
                     "https://example.org/place/Purple+Heron/@1,2", "https://example.org/wiki/A+E%20Networks", "https://example.org/wiki/A+E%2520Networks",
                     "https://example.org/wiki/A+E&amp;nbsp;Networks", "/s?d=%7B%22q%22%3A%20%22A+E%5CnNetworks%22%7D", "/s?d=%7B%22q%22%3A%20%22Z%5Cu00e9bra%20Holdings%22%7D",
                     "/s?d=%7B%22q%22%3A%20%22Purple%5CnHeron%22%7D", json.dumps({"p": "a\nSmith &amp; Co"})):
            self.assertEqual(self.screened({"c.md": [text]}, r"\bSmith & Co\b", r"Purple\s+Heron", "Z\u00e9bra Holdings", r"A\+E\s+Networks")[1], {"c.md": 1}, text)
        for n, text in enumerate(("<td>Smith &amp; Co</td>", "docs/Purple%20Heron.md", "Ze\u0301bra Holdings")):
            self.commit(self.other, "p%d.html" % n, text + "\n")
        self.assertEqual(self.screened({"c.md": ["purple+heron = 2, x=purple+heron"]}, r"purple\s+heron")[1], {}, "a sum is no query")
        fine = "R&amp;D 100%25 %00 &#0; &copy=1 &#x26 %zz &#" + "1" * 5000 + "; caf\u00e9 cafe\u0301"
        self.commit(self.other, "fine.html", fine + "\n")
        self.prepare()
        diff = self.text("diff-1-%s.patch" % self.other.name)
        self.assertEqual(re.findall(r"(?m)^diff --git a/(\S+\.html)", diff), ["fine.html"])
        self.assertIn(fine, diff)

    def test_two_long_paths_are_no_key(self):
        a, b = ("/srv/Someone/projects/quay/modules/%s/bin/%s" % w for w in (("sextant", "principal"), ("wharf", "council")))
        for text in ("- %s\n- %s\n" % (a, b), "compare %s %s please" % (a, b), "+%s\n+%s\n" % (a, b), "/" * 80 + "\n\n" + "/" * 80):
            self.assertEqual(self.screened({"opening.json": [text]}, "zebrafish")[0], {"opening.json": text})

    def test_a_backslash_before_an_escapes_letter(self):
        rows = [("Reef\\" + w, "it said\nReef\\%s is late\tor so" % w) for w in ("bob", "tim", "nina", "rita", "fay", "u00e9l")]
        rows += [("\\\\nas7\\bills", "see \\\\nas7\\bills now")]   # a share's two
        rows += [(name, "run it \\\n%s now" % name) for name in ("Reef\\bob", "zebrafish")]   # a line's last one, before the name
        for name, text in rows:
            for deep in range(8):
                with self.subTest(name=name, text=text, deep=deep):
                    for piece in (text, "diff --git a/x b/x\n+" + text.replace("\n", "\n+")):
                        self.assertEqual(self.screened({"c.jsonl": [piece]}, r"(?<!\w)%s\b" % re.escape(name))[1], {"c.jsonl": 1})
                text = json.dumps({"q": text})
        self.assertEqual(self.screened({"c.jsonl": [json.dumps("a\\bc is\tfine")]}, r"\bReef\\bob\b")[1], {})
        for text in ("Purple\x1fHeron", json.dumps("Purple\x1fHeron"), json.dumps("Purple\x1eHeron")):   # a separator is a blank to the word check
            self.assertEqual(self.screened({"c.jsonl": [text]}, r"Purple[^\S\n]+Heron")[1], {"c.jsonl": 1}, text)

    def test_a_keys_end_or_middle_is_a_credential(self):
        """The core's shape is of its first line, which a hunk further down does not show."""
        body = [("%02d" % n + "Ab9/" * 16)[:64] + "\n" for n in range(40)]
        ends = ["-----%s RSA PRIVATE " % w + "KEY-----\n" for w in ("BEGIN", "END")]
        for days, n in ((20, 1), (0, 2)):
            self.commit(self.other, "crlf.txt", "".join(ends[:1] + body[:20] + ["  %d\n" % n] + body[20:] + ends[1:]).replace("\n", "\r\n"), days=days)
            self.commit(self.other, "end.txt", "".join(ends[:1] + body + ends[1:]) + "timeout = %d\n" % n, days=days)
            self.commit(self.other, "mid.txt", "".join(ends[:1] + body[:20] + ["  %d\n" % n] + body[20:] + ends[1:]), days=days)
            self.commit(self.other, "sum.txt", "a\n%s\nb %d\n" % ("0a" * 32, n), days=days)   # one long line alone is none
        self.prepare()
        diff = "diff-1-%s.patch" % self.other.name
        self.assertEqual([w in self.text(diff) for w in ("Ab9/", "0a0a")], [False, True])
        self.assertIn({"what": diff, "why": "withheld: a credential's shape", "pieces": 3}, self.index["gaps"])
        wide = [("%02d" % n + "Ab9/" * 19)[:76] + "\n" for n in range(6)]
        longest = ["%02d" % n + "Ab9/" * 30 for n in range(6)]
        for quoted in *("".join(sign + ln for ln in lines) for sign in ("-", "- ", "+", "+ ", "", "# ", "> ", "// ", "+# ", "| ", "; ", "% ", "' ", "/* ")
                       for lines in (body[:6], wide)), *("".join(ln[:n - 1] + "Q\n" for ln in longest) for n in (44, 56, 78, 100)), "".join('"%s\\n" +\n' % ln.strip() for ln in body[:6]):
            for text in ("it took away\n" + quoted, "- " + quoted.replace("\n", " "), json.dumps({"question": quoted}),
                         "diff --git a/x.patch b/x.patch\n@@ -0,0 +1,6 @@\n+" + quoted.replace("\n", "\n+")):
                self.assertEqual(self.screened({"c.md": [text]}, "zebrafish")[0], {}, text)
        self.assertEqual(self.screened({"c.md": ["+b3BlbnNzaC1rZXkt" + "djEAAAA\n"]}, "zebrafish")[0], {}, "how an OpenSSH key begins")
        for text in ("+PuTTY-User-Key-" + "File-3: ssh-ed25519\n", "+Private-" + "Lines: 1\n+" + "Ab9/" * 12 + "\n",
                     "K = (b'%s'\n     b'%s')\n" % (body[0].strip(), body[1].strip())):
            self.assertEqual(self.screened({"c.md": [text]}, "zebrafish")[0], {}, text)
        text = '%s "x" %s' % (("Zq9" * 21,) * 2)   # the end of one reading and the start of the next are not side by side
        self.assertEqual(self.screened({"c.md": [text]}, "zebrafish")[0], {"c.md": text})
        prompt = "- the rest of the key: " + "".join(body[:6]).replace("\n", " ")   # as week-digest joins a paste's lines
        self.assertEqual(self.screened({"reader-week-digest.txt": [prompt, "- sum %s of a" % ("0a" * 32)]}, "zebrafish")[:2],
                         ({"reader-week-digest.txt": "- sum %s of a" % ("0a" * 32)}, {"reader-week-digest.txt": 1}))

        sums = ["%064x" % (7 ** 60 + n) for n in range(3)]   # a list of digests is none
        for text in ("\n".join(sums), json.dumps(sums, indent=1), "\n".join(sums).upper(), "\n".join(s * 2 for s in sums)):
            self.assertEqual(self.screened({"c.md": [text]}, "zebrafish")[0], {"c.md": text})

    def test_a_keys_one_line_or_its_last_is_held_back_too(self):
        begin, end = ("-----%s PRIVATE " % w + "KEY-----" for w in ("BEGIN", "END"))
        full, last = [("%02d" % n + "Ab9/" * 16)[:64] for n in range(4)], "Zz8+" * 12 + "Zz8="
        row = lambda ln: json.dumps({"question": ln, "answer": ""})   # noqa: E731  an interruption's
        for as_piece in ("- %s".__mod__, row):
            for key in ([begin, full[0], end], [begin, *full, last, end], [begin, last], *([[*full, last]] if as_piece is not row else [])):
                with self.subTest(key=len(key), as_piece=as_piece("x")):
                    around = [as_piece("before"), as_piece("after")]
                    self.assertEqual(self.screened({"c.txt": [around[0], *map(as_piece, key), around[1]], "d.txt": [as_piece(last)]}, "zebrafish")[:2],
                                     ({"c.txt": "\n".join(around), "d.txt": as_piece(last)}, {"c.txt": len(key)}))
        rows = [json.dumps({"action_id": "%016x" % (7 ** 19 + n), "claim": w}) for n, w in enumerate(("one", "it shows " + begin, "two"))]
        self.assertEqual(self.screened({"c.jsonl": rows}, "zebrafish")[:2], ({"c.jsonl": rows[0] + "\n" + rows[2]}, {"c.jsonl": 1}), "an id is no key's line")
        rows = ['- look at "modules/aurora/lib" please', "- why is %s here?" % begin, '- and "modules/aurora/tests" too']
        self.assertEqual(self.screened({"c.txt": rows}, "zebrafish")[1], {"c.txt": 1}, "nor is a quoted path")
        self.assertEqual(self.screened({"c.txt": ["- " + SHAPE, "- " + "ab12" * 10]}, "zebrafish")[1], {"c.txt": 1}, "a token's neighbour is none")

    def test_one_check_is_no_longer_than_a_lot(self):
        text = json.dumps([json.dumps({"n": n, "at": "x\ty"}) for n in range(300)])
        sizes = []
        judge = mock.Mock(clean=lambda _, d: not sizes.append(len(d)))
        with mock.patch.object(sp, "LOT", 40_000):
            self.assertEqual(list(sp.screen(mock.Mock(leave_text=lambda t: []), judge, {"c": [text]}, [])), ["c"])
            self.assertTrue(len(sizes) > 1 and max(sizes) <= 40_100, sizes)
            self.assertEqual(self.screened({"c": [text], "d": ["zebrafish"], "e": ["fine"]}, "zebrafish")[1], {"d": 1})

    def test_a_key_pasted_a_line_at_a_time(self):
        lines = ["- " + ("%02d" % n + "Ab9/" * 16)[:64] for n in range(6)]
        self.assertEqual(self.screened({"a.txt": ["- before", *lines, "- after"], "b.txt": lines[:1], "c.txt": lines[1:2]}, "zebrafish")[:2],
                         ({"a.txt": "- before\n- after", "b.txt": lines[0], "c.txt": lines[1]}, {"a.txt": 6}))

    def test_random_pieces_never_release_the_name(self):
        """An oracle reads what is released as one text."""
        rng, name = random.Random(7), re.compile(r"purple\s+heron")
        words = ("purple", "heron", " ", "\n", "x", "longer text here", "\n")
        for _ in range(1500):
            pieces = []
            for _ in range(rng.randint(1, 8)):
                text = "".join(rng.choice(words) for _ in range(rng.randint(1, 9)))
                wide = rng.choice(("", "a\n", "purple\n")) + text + rng.choice(("", "\nheron", "\nz"))
                pieces.append(rng.choice((text, (wide, text))))
            out, _, _ = self.screened({"c.md": list(pieces)}, name.pattern, PIECE_CAP=60, BATCH=90, SEAM=40)
            self.assertNotRegex(out.get("c.md", ""), name, pieces)

    def test_a_long_run_is_read_in_time(self):
        began = time.process_time()
        sp.unplaced(self.common, "\\" * 200_000 + "x")
        sp.views('"%s"' % ("\\" * 200_000 + "x"))
        sp.views("\\" * 500_000 + "x\n" + "word\n" * 20_000)   # and what comes after it
        for sign in ("", "+"):   # blanks after a key's length in quotes
            sp.KEY.search('x = "%s"%s%s%sx' % ("Ab9/" * 16, " " * 100_000, sign, " " * 100_000))
        for text in ("&" * 200_000, "%" * 200_000, "&#x" * 70_000, "&#" + "1" * 200_000, "a" + "\u0301\u0327" * 100_000, "a" + "\u0f73" * 200_000, "&a=b+" * 40_000,
                     "&amp; " + "\\" * 200_000, "%5C" * 60_000):
            sp.views(text)
        for text in ("Ab9/" * 50_000 + ".", "/" * 200_000 + ".", "Ab9/" * 11 + "\n" + "/*" * 100_000 + "."):   # one long run, and marks that read as one
            sp.KEY.search(text)
        self.assertLess(time.process_time() - began, 10)

    def test_work_that_came_by_a_fast_forward_is_told_of(self):
        git(self.other, "reset", "-q", "--hard", "HEAD~1")   # nothing of this week but what is old
        git(self.other, "checkout", "-q", "-b", "side")
        self.commit(self.other, "late.md", "made before the window\n", days=9)
        git(self.other, "checkout", "-q", "main")
        git(self.other, "merge", "-q", "--ff-only", "side")
        self.prepare()
        self.assertEqual((self.index["repos"][1]["commits"], "fast-forward is not" in self.index["window"]), (0, True))

    def test_an_attribute_after_the_pin_changes_no_diff(self):
        if tuple(map(int, re.findall(r"\d+", git(self.other, "version"))[:2])) < (2, 41):
            self.skipTest("this git reads .gitattributes from the checkout alone")
        opening = self.opening()
        (self.other / ".gitattributes").write_text("*.md -diff\n")
        self.prepare(opening)
        self.assertIn("+the other's list", self.text("diff-1-%s.patch" % self.other.name))

    def test_a_verb_source_is_its_tools_answer(self):
        """A profile's own id may be a reader's name, and its tool another."""
        rows = [{"id": "meetings", "kind": "verb", "name": "granola"}, {"id": "my-digest", "kind": "verb", "name": "week-digest"},
                {"id": "week-digest", "kind": "verb", "name": "week-digest"}, {"id": "x", "kind": "verb", "name": "interruptions"}]
        got = sp.where(rows, {}, {"reader-meetings.txt": "", "reader-week-digest.txt": ""}, {}, [])
        self.assertEqual([got[r["id"]].split(":")[0] for r in rows], ["unread", "reader-week-digest.txt", "reader-week-digest.txt", "unread"])

    def test_a_letter_that_is_no_utf8_holds_its_text_back(self):
        """Replaced, a name with that letter in it is no longer the word on the list, and still reads as the name."""
        self.words("Z\u00e9bra Holdings")
        old = "Z\u00e9bra Holdings\n".encode("latin-1")
        (self.other / "lat.md").write_bytes(b"deal with " + old)
        blob = git(self.other, "hash-object", "-w", "lat.md")
        subprocess.run(["git", "-C", str(self.other), "update-index", "-z", "--index-info"], check=True,
                       input=b"100644 " + blob.encode() + b"\t" + old.strip() + b".md\0")
        git(self.other, "add", "lat.md")
        git(self.other, "commit", "-qm", "an old encoding")
        self.sources("{repo}/lat.md")
        self.prepare()
        everything = "".join(self.text(n) for n in self.packet["files"])
        self.assertEqual([w in everything for w in ("bra Holdings", "+the other's list")], [False, True])
        for what in ("diff-1", "files-1", "repo-1-"):
            self.assertIn("not text in UTF-8", self.why(what))

    def test_what_is_no_text_is_held_back(self):
        (self.other / "TODO.md").write_bytes("Zebrafish deal\n".encode("utf-16"))
        git(self.other, "add", "-A")
        git(self.other, "commit", "-qm", "another encoding")
        self.prepare()
        self.assertEqual([n for n in self.packet["files"] if n.endswith("TODO.md")], [])
        self.assertIn("not text", self.why("repo-1-"))
        self.commit(self.other, "TODO.md", "a valid \ufffd, and what stood there is lost\n")
        self.prepare()
        self.assertIn("the mark of a lost letter", self.why("repo-1-"))

    def screened(self, pieces, *patterns, **caps):
        """What screen lets out of PIECES, with a judge that finds PATTERNS, its gaps, and how often it was asked."""
        asked = []

        def clean(_, data):
            asked.append(data)
            return not any(re.search(p, data.decode()) for p in patterns)
        gaps = []
        with mock.patch.multiple(sp, **caps or {"SEAM": sp.SEAM}):
            out = sp.screen(mock.Mock(leave_text=lambda t: SHAPE in t), mock.Mock(clean=clean), pieces, gaps)
        return out, {w: sum(g["pieces"] for g in gaps if g["what"] == w) for w in {g["what"] for g in gaps}}, len(asked)

    def test_a_match_over_two_pieces_holds_back_those_two(self):
        row = ["row %02d is plain" % n for n in range(40)]
        for at in (0, 5, 7, 19, 20, 38):   # wherever it stands: at 20 the middle, at 5 the edge of two checks
            parts = row[:at] + ["beta begins", "ends in alpha"] + row[at:]
            for batch in (100, 10_000):
                with self.subTest(at=at, batch=batch):
                    out, gaps, asked = self.screened({"opening.json": ["{}"], "c.md": list(parts), "d.md": ["as it is"]}, r"beta[\s\S]{0,20}alpha", BATCH=batch)
                    self.assertEqual((out["c.md"].splitlines(), gaps), (row, {"c.md": 2}))
                    self.assertTrue(batch == 100 or asked < 90, asked)
        size = len("{}") + sum(map(len, row[:5] + ["beta begins"]))
        self.assertTrue(size <= 100 < size + len("ends in alpha"), "at 5 the pair is in two checks")
        out, gaps, _ = self.screened({"opening.json": ["beta"], "c.md": ["alpha here", "x"], "d.md": ["alpha \\n beta"]}, r"beta[\s\S]{0,20}alpha")
        self.assertEqual((len(out), gaps), (3, {}), "a match over two files, or over two readings of one, is none")

    def test_the_edge_is_as_wide_as_what_is_released(self):
        """Three clipped pieces, each longer than the edge as it came."""
        parts = ["beta begins" + "x." * 45, "y." * 50, "ends in alpha" + "z." * 45]
        for batch in (150, 250):
            gaps = []
            judge = mock.Mock(clean=lambda _, d: not re.search(r"beta[\s\S]{0,40}alpha", d.decode()))
            with mock.patch.multiple(sp, BATCH=batch, SEAM=50):
                sp.screen(mock.Mock(leave_text=lambda t: []), judge, {"c": list(parts)}, gaps, lambda _, p: p[:13])
            self.assertEqual([g["why"] for g in gaps], ["withheld: a confidential scope's word"], batch)

    def test_a_folder_in_a_checkout_is_not_read_as_one(self):
        (self.other / "part").mkdir()
        self.registry({"open": {"repos": [self.anchor.name, self.other.name + "/part"]}, self.shut: self.scopes[self.shut]})
        self.prepare()
        self.assertIn("not a checkout of its own", self.why("1-part"))
        self.assertNotIn("the other's list", "".join(self.text(n) for n in self.packet["files"]))

    def test_a_long_line_is_never_cut_inside(self):
        cut = {"b": "one\n[cut here: past the size cap]\n"}
        for text, want in (("a zebrafish" * 9, {}), ("x" * 45 + SHAPE, {}), ("fine " * 20, cut)):   # what follows the cut counts
            out, gaps, _ = self.screened({"repo-1-a": [text], "b": ["one\n" + text]}, "zebrafish", PIECE_CAP=50)
            self.assertEqual((out, gaps), (want, {"repo-1-a": 1, "b": 1}))
        rows = "".join('{"n": %d}\n' % n for n in range(9))   # a file of rows is cut as any other; a row is never
        self.assertEqual(self.screened({"repo-1-a.jsonl": [rows], "carried.jsonl": ['{"claim": "%s"}' % ("long " * 20)]}, "zebrafish", PIECE_CAP=25)[0],
                         {"repo-1-a.jsonl": '{"n": 0}\n{"n": 1}\n[cut here: past the size cap]\n'})

        for more, want in (("Heron\nHoldings", ""), ("Heron\nHoldout", "deal with Purple\nHeron\n[cut here: past the size cap]\n")):   # a name over the cut
            out, _, _ = self.screened({"b": ["deal with Purple\n%s is late\n" % more]}, r"Purple\s+Heron\s+Holdings", PIECE_CAP=26)
            self.assertEqual(out.get("b", ""), want)

        long = "a line\n" * 20
        for more, want in (({}, {"b": 1}), ({"FILE_CAP": 10}, {"b": 1}), ({"PIECE_CAP": 60, "FILE_CAP": 100}, {"b": 2})):
            _, gaps, _ = self.screened({"b": [long] * want["b"]}, "zebrafish", **{"PIECE_CAP": 50, **more})
            self.assertEqual(gaps, want, "a cut piece is counted once: as cut, or as left out")

    def test_where_a_host_keeps_things(self):
        def said(text, home="/srv/someone", projects="/srv/someone/work"):
            with mock.patch.dict(os.environ, HOME=home):
                return sp.unplaced(mock.Mock(PROJECTS=projects, CONFIG=home + "/.config/regatta", project_slug=common.project_slug), text)
        for text, want in (("see /srv/someone/work.", "see <projects>."), ("-I/srv/someone/work/a", "-I<projects>/a"),
                           ('"\\/srv\\/someone\\/work\\/a"', '"<projects>\\/a"'),
                           ("\\n/srv/someone/x", "\\n~" + "/x"), ("in /srv/someone/.config/regatta/a.", "in <config>/a."),
                           ("projects/-srv-someone-work-reef/x", "projects/<projects>-reef/x"), ("/srv/someones/x", "/srv/someones/x"),
                           ("/srv/someone-b/x /srv/someone.bak /srv/someone/work-old", "/srv/someone-b/x /srv/someone.bak ~" + "/work-old")):
            with self.subTest(text=text):
                self.assertEqual(said(text), want)
        plain = "git rev-list --root HEAD; a -root b; data/root/x; /root.d"
        self.assertEqual(said(plain + " /root/x and /root.", home="/root", projects="/root/work"), plain + " ~" + "/x and ~.")

    def test_a_reader_is_judged_as_it_answered(self):
        side = T / ("sidework%d" % self.n)   # the confidential member's worktree: nothing in its name says so
        git(self.node, "worktree", "add", "-q", str(side))
        (T / "tells").write_text('#!/bin/sh\ncase "$*" in *--promote*) echo "see %s/plan.md";; *) echo "see %s/x.md";; esac\n' % (side, self.other))
        (T / "tells").chmod(0o755)
        opening = self.opening()
        self.patch(EV, "peer", lambda n: T / "tells")
        self.prepare(opening)
        self.assertNotIn(side.name, "".join(self.text(n) for n in self.packet["files"]))
        self.assertIn("a confidential scope's word", self.why("reader-promote-tags"))
        self.assertEqual(self.text("reader-week-digest.txt"), "see <projects>/%s/x.md" % self.other.name)
        self.assertEqual(self.why("reader-interruptions"), "unread: its answer does not read")

        with mock.patch.object(sp, "unplaced", lambda c, t: t + " zebrafish"):   # and as it goes
            self.prepare(opening)
        self.assertIn("a confidential scope's word", self.why("reader-week-digest"))

    def test_each_source_is_its_own_file(self):
        (self.other / "docs").mkdir()
        self.commit(self.other, "docs/plan.md", "ONE\n")
        self.commit(self.other, "docs-plan.md", "TWO\n")
        (self.anchor / "docs" / "deep").mkdir(parents=True)
        self.commit(self.anchor, "docs/deep/a.md", "a\n")
        for name, to in (("lost.md", "gone/../z.md"), ("out.md", "/etc/hosts"), ("up.md", "../%s/TODO.md" % self.other.name), ("in.md", "docs/deep/a.md"),
                         ("folder", "docs/deep"), ("far.md", "in.md"), ("round", "round")):
            (self.anchor / name).symlink_to(to)
        self.commit(self.anchor, "z.md", "z\n")
        self.sources("{repo}/docs/plan.md", "{repo}/docs-plan.md", *("{anchor}/" + p for p in (
            "out.md", "up.md", "in.md", "folder", "far.md", "round", "folder/a.md", "docs/deep", "gone.md", "lost.md")))
        self.prepare()
        got = [self.index["sources"]["s%d" % n] for n in range(12)]
        self.assertEqual([self.text(n) for n in got[:2]], ["ONE\n", "TWO\n"])
        see, here = "unread: see gaps", "the copy"
        self.assertEqual(got[2:], [see, see, here, here, here, see, here, here, see, see])
        self.assertEqual([self.why(n + " of 0-") for n in ("out.md", "up.md", "round", "lost.md", "gone.md")],
                         ["unread: a link to no file of its repo"] * 4 + ["unread: no such file at its pin"])

    def test_the_copy_lacks_what_council_strips(self):
        for folder in (".gemini", "conf"):
            (self.anchor / folder).mkdir()
        (self.anchor / ".gemini" / "GEMINI.md").write_text("g\n")
        (self.anchor / "conf" / "s.md").write_text("s\n")
        (self.anchor / "linked").symlink_to(".gemini")
        (self.anchor / ".codex").symlink_to("conf")
        self.commit(self.anchor, ".mcp.json", "{}\n")
        self.sources(*("{anchor}/" + p for p in (".gemini/GEMINI.md", ".mcp.json", "linked/GEMINI.md", ".codex/s.md", ".claude/workflow.json")))
        self.prepare()
        see = "unread: see gaps"
        self.assertEqual([self.index["sources"]["s%d" % n] for n in range(5)], [see, see, see, see, "the copy"])
        self.assertIn("council keeps", self.why(".mcp.json of 0-"))

    def test_a_replaced_pin_is_read_as_the_copy_is_made(self):
        self.sources("{anchor}/b2.md", "{anchor}/notes.md")
        pin = git(self.anchor, "rev-parse", "HEAD")
        git(self.anchor, "checkout", "-q", "-b", "tmp")
        (self.anchor / "notes.md").unlink()
        new = self.commit(self.anchor, "b2.md", "b2\n")
        git(self.anchor, "checkout", "-q", "main")
        git(self.anchor, "replace", pin, new)
        git(self.anchor, "reset", "-q", "--hard")
        self.prepare()
        made = T / ("replaced%d" % self.n)
        base.PEERS["council"].git_copy(str(self.anchor), [("main", "s", self.packet["commit"])], str(made))
        self.assertEqual([(made / n).exists() for n in ("b2.md", "notes.md")], [True, False])
        self.assertEqual([self.index["sources"][s] for s in ("s0", "s1")], ["the copy", "unread: see gaps"])

    def test_a_git_that_does_not_answer_says_nothing_of_the_repo(self):
        (self.other / "linked.md").symlink_to("TODO.md")
        self.commit(self.other, "z.md", "z\n")
        self.sources("{repo}/linked.md")
        real = subprocess.run

        def run(argv, *a, **kw):
            if slow in argv and str(self.other) in argv:
                raise subprocess.TimeoutExpired(argv, 1)
            return real(argv, *a, **kw)
        lost = sp.source(None, "x", "p", {"l.md": "120000", "TODO.md": "100644"}, "l.md", lambda most: most)   # a clone without that blob
        self.assertEqual(lost, (None, "unread: git did not give it"))
        for slow, what, why in (("symbolic-ref", "1-", "unread: git gives no whole history of it over the window"),
                                ("ls-tree", "1-", "unread: git gives no whole history of it over the window"),
                                ("cat-file", "linked.md of 1-", "unread: git did not give it")):
            with self.subTest(slow=slow), mock.patch.object(sp.subprocess, "run", run):
                self.prepare()
                self.assertEqual(self.why(what), why)
        git(self.other, "branch", "-q", "-m", "trunk")
        self.prepare()   # its config says `main`, which it lacks: said the same way, and it is read at its pin
        self.assertIn("not on the branch taken as its primary", self.why("1-"))
        self.assertIn("commits-1-%s.md" % self.other.name, self.packet["files"])

    def test_no_hunk_heading_is_carried(self):
        """git cuts it at 80 bytes, so half a word or a token would pass."""
        lines = ["def %s_Zebrafish Holdings():\n" % ("x" * 62)] + ["    line %d\n" % n for n in range(9)]
        self.commit(self.other, "long.py", "".join(lines), days=20)
        self.commit(self.other, "long.py", "".join(lines[:-1]) + "    @@ -1 +1 @@ stays\n")
        self.words("Zebrafish Holdings")
        self.prepare()
        diff = self.text("diff-1-%s.patch" % self.other.name)
        self.assertNotIn("Zebra", diff)
        self.assertIn("+    @@ -1 +1 @@ stays\n", diff)
        self.assertRegex(diff, r"(?m)^@@ -7,4 \+7,4 @@$")

    def test_a_word_in_an_owed_findings_id_costs_that_row(self):
        (self.anchor / "evolve").mkdir()
        self.commit(self.anchor, "evolve/2026-01-01.findings.json", json.dumps({"findings": [
            {"id": i, "status": {"proposal": "routed"}} for i in ("zebrafish-upsell", "plain")]}))
        self.prepare()
        self.assertEqual([json.loads(ln)["id"] for ln in self.text("owed.jsonl").splitlines()], ["plain"])
        self.assertIn("a confidential scope's word", self.why("owed"))
        self.assertEqual(self.index["sources"]["carried-findings"], "carried.jsonl, owed.jsonl")

    def test_a_branch_is_judged_at_its_pin(self):
        git(self.other, "checkout", "-q", "-b", "side")
        self.commit(self.other, "side.md", "s\n", said="unmerged side work")
        real = sp.history

        def history(fence, repo, *a):   # both stand elsewhere by the time they are read
            git(self.anchor, "checkout", "-q", "-B", "later")
            git(self.other, "checkout", "-q", "main")
            return real(fence, repo, *a)
        with mock.patch.object(sp, "history", history):
            self.prepare()
        self.assertIn("unmerged side work", self.text("commits-1-%s.md" % self.other.name))
        self.assertEqual((self.why("0-"), "not on the branch taken" in self.why("1-")), ("", True))

    def test_a_blob_the_clone_lacks_is_not_fetched(self):
        git(self.other, "config", "uploadpack.allowFilter", "true")
        real = subprocess.run

        def older(*a, **kw):   # a git that does not know the variable
            return real(*a, **dict(kw, env={k: v for k, v in kw["env"].items() if k != "GIT_NO_LAZY_FETCH"}))
        for run in (real, older):
            part = T / ("blobless-" + run.__name__)
            git(T, "clone", "-q", "--no-checkout", "--filter=blob:none", "file://%s" % self.other, str(part))
            with mock.patch.object(sp.subprocess, "run", run):
                self.assertIsNone(sp.git(str(part), lambda most: most, "cat-file", "blob", "HEAD:TODO.md"))
        with mock.patch.dict(os.environ, GIT_DIR=str(self.anchor / ".git")):   # nor is another repo's read for it
            self.assertEqual(sp.git(str(self.other), lambda most: most, "cat-file", "blob", "HEAD:TODO.md"), b"the other's list\n")

    def test_what_git_tells_oddly(self):
        self.commit(self.other, "turned", "a file\n", days=20)
        (self.other / "turned").unlink()
        (self.other / "turned").symlink_to("TODO.md")
        self.commit(self.other, "own.md", "the profile's own\n")
        git(self.other, "checkout", "-q", "-b", "side", "HEAD~1")
        self.commit(self.other, "side.md", "s\n", days=10, said="the side's reason")
        git(self.other, "checkout", "-q", "main")
        git(self.other, "merge", "-q", "--no-ff", "-m", "merged", "side")
        (self.other / "docs").mkdir()
        self.commit(self.other, "docs/d.md", "d\n")
        (self.other / "linked.md").symlink_to("docs/d.md")
        (self.other / "astray.md").symlink_to("/etc/hosts")
        self.commit(self.other, "z.md", "z\n")
        self.sources(*("{repo}/" + at for at in ("own.md", "docs", "linked.md", "astray.md")))
        self.prepare()
        self.assertIn("-a file", self.text("diff-1-%s.patch" % self.other.name))
        self.assertIn("1\t0\town.md", self.text("files-1-%s.txt" % self.other.name))
        self.assertEqual((self.copied("own.md"), self.why("own.md of 0-")), ("the profile's own\n", "unread: no such file at its pin"))
        self.assertIn("the side's reason", self.text("commits-1-%s.md" % self.other.name))
        self.assertEqual(self.copied("linked.md"), "d\n")
        self.assertEqual((self.why("docs of 1-"), self.why("astray.md of 1-")),
                         ("unread: a folder, of which only what changed is carried", "unread: a link to no file of its repo"))
        git(self.other, "checkout", "-q", "side")
        self.prepare()
        self.assertIn("not on the branch taken", self.why("1-"))
        git(self.other, "checkout", "-q", "main")
        full = self.other.rename(T / "full")   # cut inside the window: nothing says what is new
        subprocess.run(["git", "clone", "-q", "--depth", "1", "file://%s" % full, str(self.other)], check=True)
        self.prepare()
        self.assertIn("no whole history", self.why("1-"))

    def test_a_shallow_clone_cut_on_a_side_branch(self):
        full = self.other.with_name("side-full%d" % self.n)
        subprocess.run(["git", "clone", "-q", str(self.other), str(full)], check=True)
        git(full, "checkout", "-q", "-b", "side", "HEAD~1")
        for day in (6, 5, 4):
            self.commit(full, "s%d.md" % day, "s\n", days=day, said="side reason %d" % day)
        git(full, "checkout", "-q", "-B", "main", "HEAD~3")
        git(full, "merge", "-q", "--no-ff", "-m", "merged", "side")
        for depth, told in ((3, False), (9, True)):   # main reaches back past the window either way
            subprocess.run(["rm", "-rf", str(self.other)], check=True)
            subprocess.run(["git", "clone", "-q", "--depth", str(depth), "file://%s" % full, str(self.other)], check=True)
            self.prepare()
            self.assertEqual(("no whole history" in self.why("1-"), "commits-1-%s.md" % self.other.name in self.packet["files"]), (not told, told))

    def test_words_secrets_and_closed_paths_are_held_back(self):
        self.commit(self.anchor, "a.md", "about the Zebrafish\n")
        self.commit(self.anchor, "b.md", "key %s\n" % SHAPE)
        self.commit(self.anchor, "c.md", "plain\n", said="names %s/x.md" % self.node)
        (self.other / ".env").write_text("PIN=closed-value\n")
        self.commit(self.other, "d.md", "x\n")
        git(self.other, "rm", "-q", ".env")
        self.commit(self.other, "d.md", "y\n")
        (self.other / ".env.local").write_text("PIN=closed-value\n")
        (self.other / "linked.md").symlink_to(".env.local")
        self.commit(self.other, "d.md", "z\n")
        self.sources("{repo}/.env.local", "{repo}/linked.md")
        self.prepare()
        everything = "".join(self.text(n) for n in self.packet["files"])
        for absent in ("ebrafish", SHAPE, "closed-value", self.node.name):
            self.assertNotIn(absent, everything)
        diff = "diff-0-%s.patch" % self.anchor.name
        self.assertIn("+plain", self.text(diff))
        self.assertEqual({(g["why"], g["pieces"]) for g in self.index["gaps"] if g["what"] == diff},
                         {("withheld: a confidential scope's word", 1), ("withheld: a credential's shape", 1)})
        self.assertIn("a confidential scope's word", self.why("commits-0"))
        self.assertEqual([self.why(w) for w in ("diff-1", "files-1", ".env.local of 1-", "linked.md of 1-")], ["withheld: a path the secrets guard closes"] * 4)
        (self.anchor / ".claude" / "evolve-scope.json").write_text(json.dumps({"bars": {"product": "no zebrafish"}}))
        self.refuses("opening.json does not pass")
        (self.anchor / ".claude" / "evolve-scope.json").write_text(json.dumps({"bars": {"product": "first\nzebrafish"}}))
        self.refuses("opening.json does not pass")

    def test_past_the_caps_is_cut_and_said(self):
        self.commit(self.anchor, "big.md", "line\n" * 400)
        with mock.patch.multiple(sp, PIECE_CAP=1000, FILE_CAP=1100):
            self.refuses(".json does not pass")   # never a packet with half an opening or half its lenses
        with mock.patch.multiple(sp, PIECE_CAP=60_000, FILE_CAP=60_100):
            self.commit(self.anchor, "big.md", "line\n" * 20_000)
            self.prepare()
        diff = self.text("diff-0-%s.patch" % self.anchor.name)
        self.assertTrue(len(diff) < 60_200 and "+new in the window" in diff)
        self.assertRegex(self.why("diff-0"), "past the")

    def test_every_commit_is_listed_past_the_cap(self):
        hashes = [self.commit(self.other, "n%d.md" % n, "%d\n" % n, said="step %d\n\n%s" % (n, "why " * 8_000)) for n in range(4)]
        with mock.patch.object(sp, "FILE_CAP", 60_000):
            self.prepare()
        listed, told = self.text("list-1-%s.txt" % self.other.name), self.text("commits-1-%s.md" % self.other.name)
        self.assertRegex(listed, r"(?m)\A%s \S+ step 3$" % hashes[3])
        self.assertEqual([h in listed for h in hashes], [True] * 4)
        self.assertNotIn(hashes[0], told)
        self.assertIn("past the file's size cap", self.why("commits-1"))
        self.words("Purple Heron")   # a subject that wraps inside a name
        self.commit(self.other, "w.md", "w\n", said="Talks with Purple\nHeron Holdings go on")
        self.prepare()
        self.assertNotIn("Talks with", self.text("list-1-%s.txt" % self.other.name))
        self.assertIn("a confidential scope's word", self.why("list-1"))

    def test_a_digests_heading_held_back_leaves_its_place(self):
        name = "reader-week-digest.txt"
        for heading in ("### 10:00 \u00b7 bb22 \u00b7 the Purple Heron deal", "### 10:00 \u00b7 bb22 \u00b7 " + SHAPE, "### 10:00 \u00b7 bb22 \u00b7 half \ufffd",
                        "### 10:00 \u00b7 bb22 \u00b7 " + "-" * 5 + "END PRIVATE " + "KEY-----"):
            lines = ["### 09:00 \u00b7 aa11 \u00b7 tidy", "- one", heading, "- two"]
            files, count, _ = self.screened({name: lines}, r"Purple\s+Heron")
            self.assertEqual((files[name], count), ("\n".join([*lines[:2], "### [heading withheld]", lines[3]]), {name: 1}), heading)
        lines[2] = "### 10:00 \u00b7 bb22 \u00b7 paint the long north quay"
        self.assertEqual(self.screened({name: lines}, FILE_CAP=60)[:2], ({name: "\n".join(lines[:2])}, {name: 2}))   # nothing after one left out

    def test_a_reason_cut_as_it_was_written_does_not_leave(self):
        repos = common.load_source("repos_for_packet", str(PEER("repos")))   # its own printer; dispatch cuts at 120, the queue at 200
        cut = ["its last reply stops for the owner: " + ("w " * 200)[:n - 10] + "Purple Her" for n in (120, 164)] + ["waits for an answer"]
        queue = mock.Mock(parked=lambda repo: [{"branch": "claude/x/%d" % n, "reason": r} for n, r in enumerate(cut)],
                          park_of=lambda e: {"reason": e["reason"], "at": time.time()})
        whole = ["  stopped (1) \u2014 autofinish stopped", "    claude/x/s \u2014 at check " + "w " * 150 + "(2026-12-20 10:00)"]
        with mock.patch.multiple(repos, scope_asked=lambda e, scope: False, _parked_age=lambda queue, e, at: " (3 d)"):
            rows = whole + repos.parked_group(queue, self.other) + whole
        # a stop on another host comes through the queue, which keeps 500 characters of its line
        rows.append("    claude/x/t \u2014 " + ("at check " + "w " * 300)[:490] + "Purple Her (2026-12-20 10:00)")
        got, lost = sp.own_lines(mock.Mock(), "branches", "\n".join(rows) + "\n")
        self.assertEqual((got[:2], got[-3:-1], len(got)), (whole, whole, len(rows)))
        self.assertEqual(got[-1], "    claude/x/t \u2014 [a long reason, left out]")
        self.assertEqual(got[3:6], ["    claude/x/0 \u2014 [a long reason, left out]", "    claude/x/1 \u2014 [a long reason, left out]",
                                    "    claude/x/2 \u2014 waits for an answer (3 d)"])
        self.assertEqual(lost, ["left out: a parked or stopped job's long reason"] * 3)

    def test_a_folders_own_name_is_judged_too(self):
        self.words("Purple Heron")
        odd = self.other.with_name("Purple Heron")
        self.other.rename(odd)
        self.addCleanup(shutil.rmtree, odd, True)
        self.registry({**self.scopes, "open": {"repos": [self.anchor.name, odd.name]}})
        self.refuses("index.json does not pass the screening")
        for name in ("purple", "heron"):   # two that stand side by side are no name
            shutil.copytree(odd, T / name)
            self.addCleanup(shutil.rmtree, T / name, True)
        self.registry({**self.scopes, "open": {"repos": [self.anchor.name, "purple", "heron"]}})
        self.prepare()

    def test_what_cannot_be_judged_refuses(self):
        opening = self.opening()
        (self.node / ".claude" / "words.txt").rename(self.node / "words")
        self.refuses("could not be judged against a confidential scope", opening=opening)
        (self.node / "words").rename(self.node / ".claude" / "words.txt")
        self.refuses("no time left", opening=opening, left=lambda: 0)
        real, whole = sp.read, (T / "repos.json").read_text()
        for then in ("{", whole.replace('"open"', '"opened"')):   # torn, then changed, while the readers run
            def read(*a, then=then):
                (T / "repos.json").write_text(then)
                return real(*a)
            with self.subTest(then=then[:9]), mock.patch.object(sp, "read", read):
                self.refuses("registry", opening=opening)
            (T / "repos.json").write_text(whole)
        (T / "repos.json").write_text("{")
        self.refuses("registry cannot be read", opening=opening)

    def test_a_member_no_vendor_may_read_refuses_the_whole_packet(self):
        self.registry(self.scopes, guarded=[self.other.name])
        self.refuses("guarded|say-so")
        self.registry({"open": {"repos": [self.anchor.name, "gone"]}, self.shut: self.scopes[self.shut]})
        self.refuses("cannot be judged")
        self.registry({"shut": {"repos": [self.anchor.name], "confidential": True}})
        self.refuses("confidential", scope="shut", opening=dict(self.opening("shut")))


if __name__ == "__main__":
    k, of = map(int, os.environ["SCOPE_PACKET_PART"].split("/"))   # each part in a process and a scratch root of its own
    names = unittest.defaultTestLoader.getTestCaseNames(Packet)
    unittest.main(verbosity=1, warnings="ignore", defaultTest=["Packet." + n for n in names[k::of]])
