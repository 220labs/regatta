"""`build-review compare --ab` (S28–S32 of docs/early-redesign-2026-12-16.md): the half-and-half's decisions,
explicit split ownership, whole landings, land-rate stop, exact-linked build rounds/findings and control contrast,
from synthetic logs and stubbed GETs through the verb. No network. Run by test_build_review.sh, or alone."""
import contextlib
import datetime
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock
from urllib.parse import parse_qs, unquote, urlparse

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
BR = ROOT / "modules/wharf-runs/bin/build-review"
loader = importlib.machinery.SourceFileLoader("br_arms", str(BR))
br = importlib.util.module_from_spec(importlib.util.spec_from_file_location("br_arms", str(BR), loader=loader))
loader.exec_module(br)

T0, DAY = 1798000000, 86400
SWITCH_AT = 1798404960   # 2026-12-27 20:56 UTC
DUE_AT = SWITCH_AT + 7 * DAY   # 2027-01-03 20:56 UTC
S1, S2, BOTH_DOCS = "shop:docs/plan.md#S1", "shop:docs/plan.md#S2", "shop:docs/a%20b.md#S1,S2+docs/plan.md#S9"
JUDGE = {"provider": "codex", "model": "mm", "effort": "high", "fallback": "other"}


class Arms(unittest.TestCase):
    """A log folder with two hosts' copies, and a registry whose `vault` is confidential."""

    def setUp(self):
        hold = tempfile.TemporaryDirectory()
        self.addCleanup(hold.cleanup)
        self.logs = Path(hold.name).resolve() / "logs"
        self.logs.mkdir()
        self.weekly = self.logs.parent / "weekly"
        self.weekly.mkdir()
        self.repo = self.logs.parent / "shop"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        for key, value in (("user.name", "Fixture"), ("user.email", "fixture"), ("core.hooksPath", os.devnull), ("maintenance.auto", "false"), ("gc.auto", "0")):
            self.git("config", key, value)
        (self.repo / "docs").mkdir()
        for doc in ("plan.md", "a b.md"):
            (self.repo / "docs" / doc).write_text("# Plan\n\n## Action plan\n\n" + "\n".join("- **S%d — work** · status: not started" % n for n in range(1, 21)))
        self.git("add", ".")
        self.git("commit", "-qm", "Fixture")
        self.git("remote", "add", "origin", "https://github.com/acme/shop.git")
        self.sync_origin()
        self.reserved, self.extra, self.other_repos, self.replay_parents = {}, [], {}, {}
        self.pulls, self.api_calls, self.api_fn, self.pr_num = {}, [], None, 0
        self.registry = {}
        self.rows, self.sealed, self.registry_bad, self.made = [], {"quiet": {"confidential": True, "repos": ["org/vault"]}}, None, 0
        core = types.SimpleNamespace(read_registry=lambda: ({"scopes": self.sealed, "repos": self.registry}, self.registry_bad),
                                     scope_of_repo=lambda name, reg: (next(iter(reg["scopes"])) if name.endswith("vault") else None, None),
                                     PROJECTS=self.repo.parent, api=self._api)
        for patch in (mock.patch.object(br, "core", lambda: core), mock.patch.dict(os.environ, {"BUILD_REVIEW_LOG": str(self.logs / "none"), "REGATTA_CONFIG": str(self.logs.parent / "config"),
                       "MEMO_STATE_DIR": str(self.logs.parent / "memo"), "MEMO_SHEEP_STATE": str(self.logs.parent / "memo/sheep.json"), "USAGE_WEEKLY": str(self.weekly)})):
            patch.start()
            self.addCleanup(patch.stop)

    def _api(self, method, path, *args, **kw):
        self.api_calls.append((method, path))
        if self.api_fn:
            got = self.api_fn(method, path)
            if got is not None:
                return got
        parsed = urlparse(path)
        qs = parse_qs(parsed.query)
        head = unquote((qs.get("head") or [""])[0])
        branch = head.partition(":")[2]
        page = int((qs.get("page") or ["1"])[0])
        per = int((qs.get("per_page") or ["100"])[0])
        slug = "/".join(parsed.path.strip("/").split("/")[1:3]).lower()
        if parsed.path.count("/") == 3:   # the repository itself
            return 200, {"full_name": slug}
        items = self.pulls.get((slug, branch), self.pulls.get(branch, []))
        if isinstance(items, tuple):
            return items
        start = (page - 1) * per
        return 200, items[start:start + per]

    def sync_origin(self, branch="main", repo=None):
        target = repo or self.repo
        tip = subprocess.run(["git", "-C", str(target), "rev-parse", "HEAD"], text=True, capture_output=True, check=True).stdout.strip()
        subprocess.run(["git", "-C", str(target), "update-ref", "refs/remotes/origin/" + branch, tip], check=True)
        return tip

    def pr(self, branch, *, number=None, state="closed", merged_at="2026-12-28T10:00:00Z", merge_sha=None,
           head_sha=None, head_repo="acme/shop", base_repo="acme/shop", base_ref="main", head_ref=None, **more):
        self.pr_num += 1
        num = self.pr_num if number is None else number
        if merged_at is not None and merge_sha is None:
            merge_sha = self.git("rev-parse", "HEAD")
        head = {"ref": branch if head_ref is None else head_ref, "sha": head_sha or "%040x" % (num + 5000),
                "repo": None if head_repo is None else {"full_name": head_repo}}
        base = {"ref": base_ref, "repo": None if base_repo is None else {"full_name": base_repo}}
        return {"number": num, "state": state, "merged_at": merged_at, "merge_commit_sha": merge_sha, "head": head, "base": base, **more}

    def merge_pr(self, branch, *, msg="Merge PR", base_ref="main", key=None, **kw):
        self.git("commit", "--allow-empty", "-qm", "%s %s" % (msg, branch))
        sha = self.sync_origin(base_ref)
        pr = self.pr(branch, merge_sha=sha, base_ref=base_ref, **kw)
        self.pulls.setdefault(key if key is not None else branch, []).append(pr)
        return pr

    def row(self, branch, arm, at=T0, step=S1, signal="E1", verdict="REDESIGN_IN_PLACE", outcome=None, role=JUDGE, **more):
        """S16's row, made by the function that makes the real one; ARM None is a step the draw did not decide."""
        self.made += 1
        got = {"code": 0, "why": "", "tip": "%040x" % self.made, "mode": "ab" if arm else "triage", "branch": branch, "session": "s-" + branch, "project": "shop",
               "repo": "/srv/projects/shop", "step": step, "reviewed": "%040x" % (self.made + 900), "arm": arm or "control", "gated": False, "gated_mode": "off",
               "signal": signal, "count_round": 1, **more}
        out = br.approach_row(got, {"verdict": verdict, "valid": True, "role": role} if verdict else {"role": role}, outcome or ("replaced" if arm == "treatment" else "withheld"))
        prior = [r["reservation"] for r in self.rows if isinstance(r.get("reservation"), str) and r["reservation"] in self.reserved and
                 all(self.reserved[r["reservation"]][0][k] == got[k] for k in ("project", "branch"))]
        self.replay_parents[out["reservation"]] = prior[-1] if prior else "root"
        self.rows.append({**out, "at": at})
        self.reserved[out["reservation"]] = (got, at)
        return self.rows[-1]

    def git(self, *args, **kw):
        return subprocess.run(["git", "-C", str(self.repo), *args], text=True, capture_output=True, check=True, **kw).stdout.strip()

    def mark(self, branch, text, at=T0, namespace="build-review"):
        ref = "refs/%s/%s" % (namespace, branch)
        parents = self.git("for-each-ref", "--format=%(objectname)", ref).splitlines()
        was = re.search(r"^Replayed-From: (\S+)$", text, re.M)
        if was and not re.search(r"^Replayed-After:", text, re.M):
            try:
                original = self.git("log", "-1", "--format=%P%x00%B", was[1])
                before, _, body = original.partition("\0")
                after = re.search(r"^Replayed-After: (\S+)$", body, re.M)
                parent = after[1] if after else before.split()[0] if before.split() else "root"
            except subprocess.CalledProcessError:   # synthetic reservation id, first copy in this fixture
                parent = parents[0] if parents else "root"
            text += "\nReplayed-After: " + parent
        sha = self.git("commit-tree", "HEAD^{tree}", *(["-p", parents[0]] if parents else []), input="Fixture\n\nBuild-review: " + text + "\n",
                       env={**os.environ, "GIT_AUTHOR_DATE": "%d +0000" % at, "GIT_COMMITTER_DATE": "%d +0000" % at})
        self.git("update-ref", ref, sha)
        return sha

    def event(self, kind, branch, reviewed, at=T0, **more):
        self.rows.append({"kind": kind, "project": "shop", "branch": branch, "session": "s", "reviewed": reviewed, "at": at, **more})
        return self.rows[-1]

    def call(self, *args, rc=0, rows=None, raw=""):
        for ref in self.git("for-each-ref", "--format=%(refname)", "refs/build-review/", "refs/build-review-origin/").splitlines():
            self.git("update-ref", "-d", ref)
        active = {r.get("reservation") for r in (self.rows if rows is None else rows) if isinstance(r, dict) and isinstance(r.get("reservation"), str)}
        for rid in sorted(active & self.reserved.keys()):
            g, at = self.reserved[rid]
            old = self.repo
            placed = self.other_repos.get(g["project"], old.parent / g["project"])
            if (placed / ".git").exists():
                self.repo = placed
            try:
                self.mark(g["branch"], "approach step=%s reviewed=%s arm=%s gated=%s signal=%s session=%s%s\nReplayed-From: %s\nReplayed-After: %s" %
                          (g["step"], g["reviewed"], g["arm"], "yes" if g["gated"] else "no", g["signal"] or "-", g["session"], " after_cap=yes" if g.get("after_cap") else "", rid, self.replay_parents[rid]), at=at)
            finally:
                self.repo = old
        for branch, text, at, namespace in self.extra:
            self.mark(branch, text, at, namespace)
        text = "".join(x if isinstance(x, str) else json.dumps(x) + "\n" for x in (self.rows if rows is None else rows))
        (self.logs / "build-review.jsonl").write_text(text + raw)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            before = self.git("show-ref")
            code = br.main(["compare", "--ab", "--logs", str(self.logs), "--repo", str(self.repo), *args])
            self.assertEqual(self.git("show-ref"), before)
        self.assertEqual(code, rc, err.getvalue())
        return out.getvalue() if rc == 0 else out.getvalue() + "|" + err.getvalue()

    def read(self, *args, **kw):
        return json.loads(self.call("--json", *args, **kw))

    def left_out(self, step, *whys, arm, args=()):
        """STEP's family is named once with WHYS and is in no other figure, in either order of the input."""
        apart = []
        for rows in (self.rows, self.rows[::-1]):
            got = self.read(*args, rows=rows)
            apart.append(got.pop("not_followed"))
            without = self.read(*args, rows=[r for r in rows if r.get("step") != step])
            self.assertEqual(without.pop("not_followed"), {"count": 0, "arms": {}, "roots": []})
            for one in (got, without):   # the log's own horizon and what stands in it are no figure of a root
                one.pop("coverage")
            self.assertEqual(got, without)
        self.assertEqual(*apart)
        self.assertEqual((apart[0]["count"], apart[0]["arms"]), (1, {arm: 1}))
        root = apart[0]["roots"][0]
        self.assertEqual((root["step"], root["arm"]), (step, arm))
        self.assertTrue(set(whys) <= set(root["why"]), root["why"])
        self.assertEqual(self.call(*args).count(step + " "), 1)
        return root

    def test_a_copied_reservation_is_one_decision(self):
        first = self.row("claude/h/a", "treatment", at=T0 + 60)
        host = self.logs / "h1"
        host.mkdir()
        (host / "build-review.jsonl").write_text(json.dumps(first, ensure_ascii=False) + "\n")
        (self.logs / "h2").mkdir()
        (self.logs / "h2" / "build-review.jsonl").symlink_to(host / "build-review.jsonl")
        self.rows.append({**first, "at": T0})   # the same line written again
        got = self.read()
        self.assertEqual((got["arms"]["treatment"]["decisions"], got["arms"]["treatment"]["retried"], got["roots"][0]["first_settled"]), (1, 0, T0 + 60))
        self.assertEqual(got["roots"][0]["decisions"][0]["settled"], T0)
        self.assertEqual([x["from"] for x in got["coverage"]["logs"]], [".", "h1"])
        self.rows[-1]["outcome"] = "discarded"   # and one that says otherwise
        self.row("claude/h/b", "control", step=S2)
        root = self.read()["not_followed"]["roots"][0]
        self.assertEqual((root["why"], root["arm"], len(root["decisions"])), (["copies of one reservation disagree"], "treatment", 2))

    def test_one_reservation_under_two_steps_leaves_both_out(self):
        row = self.row("claude/h/a", "treatment")
        self.rows.append({**row, "step": S2})
        got = self.read()
        self.assertEqual(([r["step"] for r in got["not_followed"]["roots"]], got["roots"]), ([S1, S2], []))

    def test_a_copy_under_a_sealed_step_leaves_the_open_one_out(self):
        row = self.row("claude/h/a", "treatment")
        self.rows.append({**row, "step": "vault:docs/plan.md#S1"})
        got = self.read()
        self.assertEqual((got["not_followed"]["roots"][0]["why"], got["roots"], got["lines"]["fenced"]), (["copies of one reservation disagree"], [], 1))
        self.assertNotIn("vault", self.call())

    def test_a_retry_on_another_branch_is_the_same_root(self):
        self.row("claude/h/a-redo", "control", at=T0 + DAY, step=BOTH_DOCS, signal="", verdict=None, outcome="lost")
        self.row("claude/h/a", "control", step=BOTH_DOCS)
        self.row("claude/h/a", None, at=T0 + 2 * DAY, step=BOTH_DOCS, verdict=None, outcome="lost")   # in the root's list, in no arm's row
        self.row("claude/h/b", "control", step="shop:@claude/h/b", role={"provider": "claude", "agent": "reviewer-high"})
        got = self.read()
        root = got["roots"][1]
        self.assertEqual((root["step"], root["signal"], root["branches"], [d["arm"] for d in root["decisions"]]),
                         (BOTH_DOCS, "E1", ["claude/h/a", "claude/h/a-redo"], ["control", "control", None]))
        self.assertEqual({k: v for k, v in got["arms"]["control"].items() if v},
                         {"roots": 2, "signalled": 2, "retried": 1, "decisions": 3, "aged": 2, "no ruling": 1})
        self.assertEqual((got["unassigned"]["no_arm"], got["arms"]["treatment"]["roots"], got["identities"]), (1, 0, "explicit ownership"))
        # the first assigned decision places the whole family, and a day before it leaves the family whole
        self.assertEqual(len(self.read("--since", "2026-12-24")["roots"]), 0)
        self.assertEqual(self.read("--since", "2026-12-24")["unassigned"]["no_arm"], 0)
        self.assertEqual(len(self.read("--since", "2026-12-22")["roots"][1]["decisions"]), 3)
        text = self.call()
        self.assertIn("claude/h/a-redo: -, lost (no ruling)", text)
        self.assertIn("not read by this version:", text)

    def test_a_second_decision_on_one_branch_is_no_retry(self):
        for arm, n in (("treatment", 2), (None, 1)):
            self.rows = []
            self.row("claude/h/a", "treatment")
            self.row("claude/h/a", arm, signal="")   # the ref orders two reservations of the same second
            got = self.read()["arms"]["treatment"]
            self.assertEqual((got["decisions"], got["retried"]), (n, 0))

    def test_the_first_assigned_decision_gives_the_root_its_signal(self):
        """Neither an earlier decision in no arm, nor a retry's own signal, says what the root was asked for."""
        self.row("claude/h/a-0", None, at=T0 - DAY)
        self.row("claude/h/a", "control", signal="", gated=True, gated_mode="ab")
        self.row("claude/h/a-redo", "control", at=T0 + DAY)
        self.row("claude/h/b-0", None, step=S2)
        self.row("claude/h/b", "treatment", step=S2, at=T0 + 1)
        got = self.read()
        self.assertEqual([(r["arm"], r["signal"], r["gated"], r["first_settled"]) for r in got["roots"]],
                         [("control", "", True, T0), ("treatment", "E1", False, T0 + 1)])
        self.assertEqual({k: v for k, v in got["arms"]["control"].items() if v}, {"roots": 1, "proposal alone": 1, "gated": 1, "retried": 1, "decisions": 2, "aged": 1})
        self.assertEqual({k: v for k, v in got["arms"]["treatment"].items() if v}, {"roots": 1, "signalled": 1, "decisions": 1, "aged": 1})

    def test_what_a_ruling_lacks(self):
        self.row("claude/h/a", "control", verdict=None, outcome="lost", role=None)   # a judge that raised was never named
        self.row("claude/h/a", "control", at=T0 + 1, role=None)
        self.row("claude/h/a", "control", at=T0 + 2)["valid"] = False
        self.row("claude/h/a", "control", at=T0 + 3, role={"provider": None, "agent": "reviewer-high"})
        got = self.read()
        self.assertEqual([d["missing"] for d in got["roots"][0]["decisions"]], [["no ruling", "no judge named"], ["no judge named"], ["the ruling was not valid"], []])
        self.assertEqual([got["arms"]["control"][k] for k in ("no ruling", "the ruling was not valid", "no judge named")], [1, 1, 2])

    def test_a_signal_of_no_step_and_the_decision_on_its_commit(self):
        """A decision removes it, one of a root not followed too; two copies of one second read alike in either order."""
        judged = self.row("claude/h/a", "treatment")
        self.row("claude/h/a-redo", "control", at=T0 + 9)
        self.event("early-unjudged", "claude/h/a", judged["reviewed"], signal="E1", step="")
        got = self.read()
        self.assertEqual((got["not_followed"]["count"], got["unassigned"]["unjudged"]), (1, 0))
        self.rows = [self.row("claude/h/b", "control")]
        for step in (S1, ""):
            self.event("early-unjudged", "claude/h/b", "f" * 40, at=T0 + 5 * DAY, signal="E1", step=step)
        self.assertEqual(*(self.read("--since", "2026-12-24", rows=rows)["unassigned"] for rows in (self.rows, self.rows[::-1])))

    def test_two_arms_and_a_second_failure_leave_the_root_out_once(self):
        self.row("claude/h/z", "control", step=S2)
        self.row("claude/h/a", "treatment")
        self.row("claude/h/a-redo", "control", at=T0 + 9)
        self.row("claude/h/a-3", None, at=T0 + 10)
        self.event("early-unjudged", "claude/h/a", "f" * 40, step=S1, signal="E1", why="w")
        root = self.left_out(S1, "its decisions drew both arms", arm="both")
        self.assertEqual((root["parts"], len(root["decisions"])), (["docs/plan.md#S1"], 3))
        self.rows[1]["gated"] = "yes"
        self.left_out(S1, "a decision's gated does not read", "its decisions drew both arms", arm="both")
        self.left_out(S1, "a decision's gated does not read", "its decisions drew both arms", arm="both", args=("--since", "2026-12-22"))

    def test_a_field_that_does_not_read_leaves_the_root_out(self):
        for key, bad, arm in (("arm", "left", "unread"), ("signal", "BLOAT", "control"), ("at", "now", "control"), ("reservation", None, "control"),
                              ("project", "other", "control"), ("outcome", ["x"], "control"), ("branch", "a\ud800\n", "control"), ("valid", 1, "control"),
                              ("session", "", "control"), ("reviewed", None, "control"), ("verdict", 7, "control"), ("judge_agent", "a\n", "control")):
            with self.subTest(key=key):
                self.rows = []
                self.row("claude/h/z", "treatment", step=S2)
                self.row("claude/h/a", "control")[key] = bad
                self.left_out(S1, "a decision's %s does not read" % key, arm=arm)
        del self.rows[-1]["arm"]
        self.assertIn("a decision's arm does not read", self.read()["not_followed"]["roots"][0]["why"])

    def test_a_row_of_no_step_refuses_unless_its_reservation_names_one(self):
        self.row("claude/h/a", "control")
        for bad in (None, "", "shop:docs/plan.md", "docs/plan.md#S1", 7):
            with self.subTest(step=bad):
                self.rows = self.rows[:1]
                self.row("claude/h/b", "control")["step"] = bad
                self.assertEqual(self.call(rc=3), "|build-review: compare --ab refused, nothing read: an early-redesign row names no step that reads\n")
        self.sealed["quiet"]["repos"].append("org/*")   # a glob closes a bare word the registry does not list
        self.assertIn("names no step that reads", self.call(rc=3))
        self.rows[1]["reservation"] = self.rows[0]["reservation"]
        self.assertEqual(self.read()["not_followed"]["roots"][0]["why"], ["a decision's step does not read"])

    def test_what_is_no_signal_and_in_no_arm(self):
        """A proposal alone, BLOAT beside E1, no arm, and a signal later judged, on one input."""
        judged = self.row("claude/h/a", "treatment")
        self.row("claude/h/b", "treatment", step=S2, signal="")
        self.row("claude/h/c", None, step="shop:@claude/h/c")
        self.rows.append(dict(self.rows[-1], at=T0 + 5))
        for rules in (["E1"], ["BLOAT"]):
            self.event("diverge-early", "claude/h/a", "", rules=rules, pilot=1, ceiling=2)
        self.event("early-unjudged", "claude/h/a", judged["reviewed"], at=T0 - 9, signal="E1", step=S1)
        self.event("early-unjudged", "claude/h/d", "d" * 40, signal="E", step="")
        self.event("early-unjudged", "claude/h/d", "d" * 40, at=T0 + 4, signal="E", step="")
        self.event("early-unjudged", "claude/h/d", "e" * 40, at=T0 - 99 * DAY, signal="E", step="")
        got = self.read()
        self.assertEqual((got["arms"]["treatment"]["signalled"], got["arms"]["treatment"]["proposal alone"]), (1, 1))
        self.assertEqual((got["unassigned"], got["lines"]), ({"no_arm": 1, "unjudged": 1}, {"fenced": 0, "torn": 0, "damaged": 0}))
        self.assertEqual(got["coverage"]["newest"], T0 + 5)
        # one that names no early signal is none, and is said; a decision no draw made has a day of its own
        self.event("early-unjudged", "claude/h/d", "c" * 40, signal="BLOAT", step="")
        self.row("claude/h/e", None, at=T0 - 99 * DAY, step="shop:@claude/h/e")
        got = self.read()
        self.assertEqual((got["unassigned"], got["lines"]["damaged"]), ({"no_arm": 1, "unjudged": 1}, 1))
        # the family that began before the day asked for takes its own later signal along
        self.event("early-unjudged", "claude/h/a-redo", "b" * 40, at=T0 + 3 * DAY, signal="E", step=S1)
        self.assertEqual((self.read()["unassigned"]["unjudged"], self.read("--since", "2026-12-24")["unassigned"]["unjudged"]), (2, 0))
        # and the family that began on it or after keeps its own earlier one
        self.rows[-1]["at"] = T0 - 3 * DAY
        self.assertEqual([self.read("--since", d)["unassigned"]["unjudged"] for d in ("2026-12-21", "2026-12-22", "2026-12-24")], [2, 2, 0])
        self.assertEqual({(r["signal"], d["signal"]) for r in got["roots"] for d in r["decisions"]}, {("E1", "E1"), ("", "")})
        del self.rows[0], self.rows[-1]
        self.assertEqual(self.read()["unassigned"]["unjudged"], 2)   # no decision on it: still unjudged

    def test_a_damaged_line(self):
        self.row("claude/h/a", "control")
        whole = json.dumps(self.rows[0])
        self.assertIn("is damaged and speaks of an early redesign", self.call(raw=whole[:-9] + "\n", rc=3))
        # one of another kind is counted; one that never gets to its project may be a confidential scope's, whatever it says
        got = self.read(raw='{"kind": "diverge", "project": "shop", "x": \n{"at": 5, "kind": "early-redesign", "proj\n\0\0\n{"project": "shop"}{"project": "vault"}\n{"no": "project"}\n')
        self.assertEqual((got["lines"], len(got["roots"])), ({"fenced": 1, "torn": 3, "damaged": 1}, 1))
        self.assertIn("3 damaged lines whose project does not read", got["bars_a_go"])
        self.sealed = {}   # with no confidential scope every line is open
        self.assertIn("is damaged and speaks of an early redesign", self.call(raw='{"at": 5, "kind": "early-redesign", "proj\n', rc=3))
        self.assertEqual(self.read(raw="\0\0\n")["lines"], {"fenced": 0, "torn": 0, "damaged": 1})

    def test_a_row_glued_to_the_one_before_it_is_never_the_fences(self):
        """A write cut anywhere, with the next append on its line: refused, or counted apart from the fence with a bar."""
        whole = json.dumps(self.row("claude/h/b", "control"), sort_keys=True)
        sealed = {"project": "vault", "repo": "/srv/projects/org/vault", "step": "vault:docs/plan.md#S1"}
        rs, arm, log = br.reader_scores(), br.arm_scores(), self.logs / "build-review.jsonl"
        for first in (self.row("claude/h/a", "control"), {**self.rows[-1], **sealed}, {"branch": "claude/h/v", "ended": T0, "outcome": "clean", "rounds": [], **sealed}):
            cut = json.dumps(first, sort_keys=True)
            fence, count, refused = rs.Fence(br.core()), {"torn": 0, "damaged": 0}, 0
            for n in range(1, len(cut)):
                log.write_text(cut[:n] + whole + "\n")
                try:
                    self.assertEqual(list(arm.lines_of(log, fence, rs, count)), [])
                except rs.Refused:
                    refused += 1
            self.assertEqual((fence.left, count["torn"] + refused, count["damaged"]), (0, len(cut) - 1, 0))
            self.assertGreater(count["torn"], 0)
        for line in ('{"project": "sh\\op", "x": 1}', '{"project": "sh\0op"}', '{"project": "shop", "a\0b": 1}', '{"kind": "early-redesign", "at": }', '{"kind": "early-redesign"} trailing', "[" * 9999):
            self.assertEqual(self.read(rows=[], raw=line)["lines"], {"fenced": 0, "torn": 1, "damaged": 0})
        self.assertEqual(self.read(rows=[], raw='{"project": null, "x": [1.5e-3, -2, true, NaN], "y": {}}')["lines"]["fenced"], 1)

    def test_a_confidential_row_is_never_decoded(self):
        self.row("claude/h/a", "control")
        hidden = self.row("claude/h/secret", "treatment", step="vault:docs/plan.md#S1", project="vault", repo="/srv/projects/org/vault")
        crossed = self.row("claude/h/crossed", "treatment", step="vault:docs/plan.md#S1")   # an open row that names a sealed step
        hidden["why"] = "words of the vault"
        decoded, real = [], json.loads
        with mock.patch.object(json, "loads", lambda s, **kw: (decoded.append(s), real(s, **kw))[1]):
            text = self.call("--json") + self.call()
        self.assertFalse([s for s in decoded if hidden["why"] in s])
        self.assertTrue([s for s in decoded if crossed["branch"] in s])
        self.assertNotIn("vault", text)
        self.assertNotIn(hidden["branch"], text)
        got = self.read(raw=json.dumps(hidden)[:-40] + "\n")   # a torn one whose project reads is the fence's
        self.assertEqual((got["lines"], got["unassigned"]["no_arm"], len(got["roots"])), ({"fenced": 3, "torn": 0, "damaged": 0}, 0, 1))

    def test_what_does_not_read_refuses(self):
        self.row("claude/h/a", "control")
        (self.logs / "h1").mkdir()
        (self.logs / "h1" / "build-review.jsonl").symlink_to(self.logs / "gone")
        self.assertIn("the log of h1 is a link to nothing", self.call(rc=3))
        (self.logs / "h1" / "build-review.jsonl").unlink()
        (self.logs / "h1" / "build-review.jsonl").mkdir()
        self.assertIn("the log of h1 does not read", self.call(rc=3))
        self.assertIn("the log folder nowhere does not open", self.call("--logs", str(self.logs / "nowhere"), rc=3))
        self.assertIn("is no folder", self.call("--logs", str(self.logs / "build-review.jsonl"), rc=3))
        with mock.patch.object(os, "stat", side_effect=PermissionError(13, "no")), self.assertRaises(br.reader_scores().Refused):
            br.arm_scores().logs(self.logs, br.reader_scores(), None)
        (self.logs / "h1" / "build-review.jsonl").rmdir()
        (self.logs / "h1" / "build-review.jsonl").symlink_to("build-review.jsonl")   # a loop: there, and does not open
        self.assertIn("the log of h1 does not open", self.call(rc=3))
        (self.logs / "h1" / "build-review.jsonl").unlink()
        (self.logs / "h2").symlink_to(self.logs / "gone")   # a host's whole folder, on a share that is not mounted
        self.assertIn("the log of h2 is a link to nothing", self.call(rc=3))
        (self.logs / "h2").unlink()
        self.registry_bad = "torn"
        self.assertTrue(self.call(rc=3).startswith("|"))

    def test_the_verbs_own_refusals_and_an_empty_folder(self):
        for args in (("--readers",), ("--utility",), ("--replay", "x"), ("--repo", str(self.logs))):
            with self.subTest(args=args):
                self.call(*args, rc=2)
        subprocess.run(["git", "init", "-q", str(self.logs.parent / "repo")], check=True)
        self.assertEqual(self.read("--repo", str(self.logs.parent / "repo"))["roots"], [])
        (self.logs / "build-review.jsonl").unlink()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(br.main(["compare", "--ab", "--json", "--logs", str(self.logs), "--repo", str(self.repo)]), 0)
        self.assertIn("no log was found", json.loads(out.getvalue())["bars_a_go"])

    def trailer(self, branch, text, at=T0, namespace="build-review"):
        self.extra.append((branch, text, at, namespace))

    def copy_approach(self, row, replay_after=None, **changes):
        got, at = self.reserved[row["reservation"]]
        g = {**got, **changes}
        text = "approach step=%s reviewed=%s arm=%s gated=%s signal=%s session=%s\nReplayed-From: %s" % (
            g["step"], g["reviewed"], g["arm"], "yes" if g["gated"] else "no", g["signal"] or "-", g["session"], row["reservation"])
        text += "\nReplayed-After: " + (replay_after if replay_after is not None else self.replay_parents[row["reservation"]])
        self.trailer(g["branch"], text, at=at, namespace="build-review-origin")

    def split(self, source="S1", child="S2", branch="claude/h/a", doc="docs/plan.md", **kw):
        self.trailer(branch, br.split_trailer({"hit": "f" * 40, "step": child, "doc": doc, "from": source.split(",")}, "same-session"), **kw)

    def status(self, sid, word, doc="plan.md"):
        path = self.repo / "docs" / doc
        path.write_text(path.read_text().replace("**%s — work** · status: not started" % sid, "**%s — work** · status: %s" % (sid, word)))
        self.git("add", ".")
        self.git("commit", "-qm", "Status")
        self.sync_origin()

    def graph_out(self, affected, reason):
        """The graph's exclusions obey the common partition, with two faults and both input orders."""
        saved, extra = self.rows, self.extra
        apart = []
        for rows in (saved, saved[::-1]):
            got = self.read(rows=rows)
            apart.append(got.pop("not_followed"))
            self.extra = []
            without = self.read(rows=[r for r in rows if r.get("step") not in affected])
            self.extra = extra
            self.assertEqual(without.pop("not_followed")["count"], 0)
            for one in (got, without):
                one.pop("coverage")
            self.assertEqual(got, without)
        self.assertEqual(*apart)
        self.assertTrue(all(reason in r["why"] for r in apart[0]["roots"]), apart)
        return apart[0]

    def test_twice_split_without_a_child_row_and_exact_round_targets(self):
        self.row("claude/h/a", "treatment")
        self.split()
        self.split("S2", "S3", branch="claude/h/rest")
        self.trailer("claude/h/rest", "round 1 session=same-session built=docs/plan.md:S2 reviewed=" + "f" * 40, at=T0 - DAY)
        self.trailer("claude/h/unrelated", "round 1 session=same-session built=- doc=docs/plan.md steps=S3")
        got = self.read()
        root = got["roots"][0]
        self.assertEqual((root["step"], root["splits"], len(root["parts"])), (S1, 2, 3))
        self.assertEqual([p["branches"] for p in root["parts"]], [["claude/h/a"], ["claude/h/rest"], []])
        self.assertEqual(root["parts"][-1]["pending"], "outstanding")
        self.assertIn("no known branch; outstanding", self.call())
        self.trailer("claude/h/a", self.extra[0][1], namespace="build-review-origin")
        self.assertEqual(self.read()["roots"][0]["splits"], 2)   # repeated trailer, one edge

    def test_childs_own_draw_is_one_observation_and_cannot_change_the_cohort(self):
        self.row("claude/h/a", "treatment", at=T0 + DAY)
        self.row("claude/h/rest", "treatment", at=T0 - DAY, step=S2, signal="", session="s-claude/h/a")
        self.split()
        root = self.read("--since", "2026-12-23")["roots"][0]
        self.assertEqual((root["step"], root["signal"], root["first_assignment"], len(root["decisions"])), (S1, "E1", T0 + DAY, 2))
        got = self.read()["arms"]["treatment"]
        self.assertEqual((got["roots"], got["decisions"], got["retried"]), (1, 2, 0))   # a rest's own draw is no second try
        self.rows[-1]["arm"] = "control"
        self.graph_out({S1, S2}, "its decisions drew both arms")

    def test_cycles_collisions_and_overlapping_original_groups(self):
        self.row("claude/h/other", "control", step="shop:docs/plan.md#S9")
        self.row("claude/h/a", "treatment")
        self.split()
        self.split("S2", "S1")
        self.graph_out({S1}, "a split cycle")
        self.extra = []
        self.row("claude/h/b", "treatment", step=S2)
        self.split("S1", "S3")
        self.split("S2", "S3", branch="claude/h/b")
        self.graph_out({S1, S2}, "two original roots own the same unit")
        self.extra = []
        self.rows = self.rows[:2]
        group = "shop:docs/plan.md#S1,S2"
        self.row("claude/h/group", "treatment", step=group)
        self.graph_out({S1, group}, "two original roots own the same unit")
        self.rows, self.extra = [], []
        self.split()
        self.split("S2", "S1")
        got = self.read()   # no decision reaches it: in the coverage count, and no root of the experiment
        self.assertEqual((got["not_followed"]["count"], got["coverage"]["repos"][0]["splits"]), (0, 2))
        self.row("claude/h/late", "treatment", step="shop:docs/plan.md#S3")
        self.split("S2", "S3")
        self.assertTrue(all("a split cycle" in r["why"] for r in self.read()["not_followed"]["roots"]))
        self.assertEqual(self.read()["arms"]["treatment"]["roots"], 0)

    def test_reservations_without_rows_in_an_otherwise_empty_checkout(self):
        text = "approach step=%s reviewed=%s arm=treatment gated=no signal=E1 session=lost" % (S1, "a" * 40)
        self.trailer("claude/h/a", text)
        got = self.read()
        self.assertEqual((got["roots"], got["not_followed"]["count"], len(got["pending_reservations"])), ([], 0, 1))
        self.assertIn("draw treatment (unconfirmed)", self.call())
        sha = got["pending_reservations"][0]["reservation"]
        self.trailer("claude/h/a", text + "\nReplayed-From: " + sha, namespace="build-review-origin")
        self.assertEqual((len(self.read()["pending_reservations"]), self.read()["coverage"]["repos"][0]["approaches"]), (1, 1))
        self.trailer("claude/h/a", "stop session=lost source=build", at=T0 - DAY)   # later in history, earlier clock
        self.assertEqual(self.read()["not_followed"]["roots"][0]["why"], ["a reservation has no decision row after further work"])
        self.split()
        self.row("claude/h/rest", "control", step=S2)
        self.assertEqual(self.read()["roots"], [])   # the child supplies no parent assignment

    def test_delayed_settlement_replay_alias_and_unordered_first_assignments(self):
        row = self.row("claude/h/a", "control", at=T0)
        row["at"] += 3 * DAY
        root = self.read()["roots"][0]
        self.assertEqual((root["first_assignment"], root["first_settled"], root["decisions"][0]["settled"]), (T0, T0, T0 + 3 * DAY))
        self.assertEqual(self.read("--since", "2026-12-24")["roots"], [])
        alias = self.git("rev-parse", "refs/build-review/claude/h/a")
        self.rows.append({**row, "reservation": alias})
        self.assertEqual(len(self.read()["roots"][0]["decisions"]), 1)
        self.row("claude/h/a-redo", "control", at=T0, signal="")
        self.graph_out({S1}, "conflicting first assignments without an order")
        self.rows = []
        self.row("claude/h/no-arm", None, at=T0)["at"] += 3 * DAY
        self.assertEqual(self.read("--since", "2026-12-24")["unassigned"]["no_arm"], 0)

    def test_successor_prose_never_transfers_work_cases_4_and_11_through_17(self):
        self.row("claude/h/a", "treatment")
        for n in (2, 3, 5, 6, 7, 9):
            self.row("claude/h/next%d" % n, "control", step="shop:docs/plan.md#S%d" % n)
        original = (self.repo / "docs/plan.md").read_text()
        answers = []
        for prose in ("by S5–S7", "by S2 to S99", "into S2–S3 to S5, S7", "by S9 in docs/a%20b.md", "— already done", "by S1", "by S2 and S9 in another doc"):
            (self.repo / "docs/plan.md").write_text(original)
            self.status("S1", "superseded " + prose)
            got = self.read()
            answers.append((got["roots"], got["not_followed"]))
            self.assertEqual((got["arms"]["control"]["roots"], got["arms"]["treatment"]["roots"]), (6, 0))
        self.assertTrue(all(a == answers[0] for a in answers))
        self.graph_out({S1}, "a required member is superseded")

    def test_group_spanning_docs_and_a_superseded_rest(self):
        self.row("claude/h/a", "treatment", step=BOTH_DOCS)
        self.split("S2", "S3", doc="docs/a b.md")
        self.assertEqual(len(self.read()["roots"][0]["parts"]), 4)
        self.status("S3", "superseded by S5–S7", doc="a b.md")
        self.graph_out({BOTH_DOCS}, "a required member is superseded")
        self.extra = []
        self.status("S1", "done 2026-12-22 claude/h/shared", doc="a b.md")
        self.status("S2", "superseded — cut", doc="a b.md")
        self.status("S9", "superseded by S2 in docs/a%20b.md")
        self.graph_out({BOTH_DOCS}, "a required member is superseded")

    def test_failed_git_read_and_a_reported_split_without_an_edge(self):
        self.row("claude/h/a", "treatment")
        self.row("claude/h/z", "control", step=S2)
        arm, real = br.arm_scores(), br.arm_scores().git
        with mock.patch.object(arm, "git", lambda top, *args: None if args[0] == "show" and args[-1].endswith(":docs/plan.md") else real(top, *args)):
            self.graph_out({S1, S2}, "a Course document does not read")
        self.rows.append({"project": "shop", "branch": "claude/h/a", "outcome": "land-split", "ended": T0, "split": {"trailer": "f" * 40}, "step": S1})
        self.graph_out({S1}, "a reported split has no trailer")
        with mock.patch.object(arm, "git", lambda top, *args: None if args[0] == "for-each-ref" else real(top, *args)):
            self.assertIn("round ref enumeration does not read", self.call(rc=3))

    def test_each_selected_project_is_fenced_and_no_rows_checkout_is_opened(self):
        other = self.clone(self.repo.parent / "other")
        step = "other:docs/plan.md#S1"
        self.row("claude/h/a", "control")
        self.row("claude/h/b", "treatment", step=step, project="other", repo="/untrusted/checkout")
        arm, real, opened = br.arm_scores(), br.arm_scores().git, set()
        def read(top, *args):
            opened.add(str(top))
            self.assertIn(str(top), (str(self.repo), str(other)))
            self.assertNotIn(args[0], ("fetch", "update-ref", "push"))
            return real(top, *args)
        with mock.patch.object(arm, "git", read):
            self.assertEqual([self.read()["arms"][a]["roots"] for a in ("control", "treatment")], [1, 1])
        self.assertEqual(opened, {str(self.repo), str(other)})
        with mock.patch.object(arm, "git", lambda top, *args: None if str(top) == str(other) and args[0] == "log" else real(top, *args)):
            self.graph_out({step}, "a round ref does not read")

    def test_broken_refs_and_a_torn_trailer_stream_are_not_empty_evidence(self):
        self.row("claude/h/a", "control")
        self.read()
        bad = self.repo / ".git/refs/build-review/broken"
        bad.write_text("not-a-sha\n")
        try:
            self.assertIsNone(br.arm_scores().git(str(self.repo), "for-each-ref", "refs/build-review/"))
        finally:
            bad.unlink()
        arm, real = br.arm_scores(), br.arm_scores().git
        with mock.patch.object(arm, "git", lambda top, *args: "torn\x01" if args[0] == "log" else real(top, *args)):
            self.graph_out({S1}, "a round trailer stream does not read")

    def test_malformed_split_references_exclude_only_their_family(self):
        self.row("claude/h/a", "treatment")
        self.row("claude/h/other", "control", step="shop:docs/plan.md#S9")
        self.split()
        self.read()
        ref = self.git("rev-parse", "refs/build-review/claude/h/a")
        sp = {"trailer": ref, "doc": "docs/plan.md", "from": ["S1"], "step": "S2"}
        loop = {"project": "shop", "branch": "claude/h/a", "phase": "build", "outcome": "land-split", "ended": T0,
                "step": S1, "steps": "doc=docs/plan.md steps=S1", "split": sp}
        self.rows.append(loop)
        self.assertEqual(self.read()["not_followed"]["count"], 0)
        for bad in ([], {}, 7, None):
            with self.subTest(reference=bad):
                sp["trailer"] = bad
                self.graph_out({S1}, "a reported split's reference does not read")
        self.rows[0]["gated"] = "yes"
        self.graph_out({S1}, "a reported split's reference does not read")

    def test_an_earlier_loop_end_does_not_order_a_later_reservation(self):
        branch = "claude/h/a"
        self.trailer(branch, "round 1 session=old source=build built=docs/plan.md:S9")
        self.trailer(branch, "clean session=old source=build doc=docs/plan.md steps=S9")
        self.trailer(branch, "approach step=%s reviewed=%s arm=treatment gated=no signal=E1 session=new" % (S1, "a" * 40))
        self.assertEqual(len(self.read()["pending_reservations"]), 1)
        prior = self.git("rev-list", "--reverse", "refs/build-review/" + branch).splitlines()[0]
        loop = {"project": "shop", "branch": branch, "session": "old", "phase": "build", "outcome": "clean",
                "steps": "doc=docs/plan.md steps=S9", "rounds": [{"trailer": prior}], "ended": T0 - 1}
        self.rows.append(loop)
        for end in (T0 - 1, T0, T0 + 1):
            loop["ended"] = end
            got = self.read()
            self.assertEqual((got["not_followed"]["count"], len(got["pending_reservations"])), (0, 1))
        self.trailer(branch, "round 2 session=new source=build built=docs/plan.md:S1", at=T0 - DAY)
        self.assertEqual(self.read()["not_followed"]["roots"][0]["why"], ["a reservation has no decision row after further work"])

    def test_split_corroboration_belongs_to_its_units_on_a_reused_branch(self):
        branch = "claude/h/shared"
        self.row(branch, "control")
        self.row(branch, "control", step=S2, at=T0 + 1)
        self.split("S2", "S3", branch=branch)
        before = self.read()
        ref = self.git("rev-parse", "refs/build-review/" + branch)
        loop = {"project": "shop", "branch": branch, "phase": "build", "outcome": "land-split", "ended": T0 + 2,
                "step": S2, "steps": "doc=docs/plan.md steps=S2", "split": {"trailer": ref, "doc": "docs/plan.md", "from": ["S2"], "step": "S3"}}
        self.rows.append(loop)
        del loop["step"]   # the writer records its explicit targets in steps, not this fixture's removal key
        for sp in (loop["split"], {"trailer": ref}):
            loop["split"] = sp
            after = self.read()
            self.assertEqual(after["not_followed"]["count"], 0)
            self.assertEqual(after["roots"][0], before["roots"][0])   # S1 on the shared branch is untouched
            self.assertEqual(after["roots"][1]["build_loops"], 1)   # S2 gains its corroborated land-split loop
            self.assertEqual(after["arms"]["control"]["build_loops"], 1)
            for one in (before, after):
                one.pop("coverage", None)
            self.assertEqual({k: v for k, v in after["roots"][1].items() if k != "build_loops"},
                             {k: v for k, v in before["roots"][1].items() if k != "build_loops"})
        loop["step"] = S2
        loop["split"]["trailer"] = []
        self.graph_out({S2}, "a reported split's reference does not read")

    def test_a_reserving_loop_logged_ended_before_settlement_is_not_pending(self):
        branch, head = "claude/h/a", "a" * 40
        text = "approach step=%s reviewed=%s arm=treatment gated=no signal=E1 session=reserving" % (S1, head)
        self.trailer(branch, text)
        other = self.row("claude/h/other", "control", step="shop:docs/plan.md#S9")
        got = self.read()
        self.assertEqual(len(got["pending_reservations"]), 1)
        self.trailer(branch, text + "\nReplayed-From: " + got["pending_reservations"][0]["reservation"], namespace="build-review-origin")
        # end logs this shape before settle_open writes its early-redesign row. No round or stop trailer exists.
        loop = {"project": "shop", "branch": branch, "session": "reserving", "started": T0 - 10,
                "rounds": [], "tip": head, "ended": T0 - 1, "outcome": "held", "step": S1}
        self.rows += [loop, dict(loop)]   # another host's copy is the same end, not ambiguity
        self.graph_out({S1}, "a reservation has no decision row after further work")
        loop.update(tip="b" * 40, rounds=[{"reviewed": head}])
        self.rows = [other, loop]
        self.graph_out({S1}, "a reservation has no decision row after further work")
        self.extra = self.extra[:1]   # changing the fixture tree also changes its regenerated trailer's SHA
        self.status("S1", "superseded — cut")
        self.graph_out({S1}, "a reservation has no decision row after further work")

    def test_a_loop_end_needs_an_exact_unambiguous_reservation_identity(self):
        branch, head = "claude/h/a", "a" * 40
        self.trailer(branch, "approach step=%s reviewed=%s arm=treatment gated=no signal=E1 session=reserving" % (S1, head))
        other = self.row("claude/h/other", "control", step="shop:docs/plan.md#S9")
        loop = {"project": "shop", "branch": branch, "session": "reserving", "rounds": [], "tip": head,
                "ended": T0, "outcome": "held", "step": S1}
        for change in ({"project": "other"}, {"branch": "claude/h/other"}, {"session": "old"}, {"tip": "b" * 40},
                       {"phase": "finish"}, {"phase": "attended"}, {"review": "landing"}, {"ended": None}):
            with self.subTest(change=change):
                self.rows = [other, {**loop, **change}]
                got = self.read()
                self.assertEqual((got["not_followed"]["count"], len(got["pending_reservations"])), (0, 1))
        self.trailer(branch, "approach step=%s reviewed=%s arm=treatment gated=no signal=E1 session=reserving" % (S2, head))
        self.rows = [other, loop]
        apart = self.graph_out({S1, S2}, "an ended loop matches multiple reservations")
        self.assertEqual(apart["count"], 2)

    def test_a_malformed_split_with_no_identifiable_owner_refuses_the_whole_read(self):
        self.trailer("claude/h/bad", "split doc=docs/plan.md from=- step=-")
        for rows in ([], [self.row("claude/h/other", "control", step="shop:docs/plan.md#S9")]):
            for args in ((), ("--json",)):
                got = self.call(*args, rows=rows, rc=3)
                self.assertTrue(got.startswith("|build-review: compare --ab refused"), got)
                self.assertIn("a split trailer has no owner that reads", got)

    def test_a_malformed_split_excludes_its_identifiable_family_only(self):
        self.row("claude/h/a", "treatment")
        self.row("claude/h/other", "control", step="shop:docs/plan.md#S9")
        self.split()
        valid = list(self.extra)
        for text in ("split doc=docs/plan.md from=S2 step=-", "split doc=docs/plan.md from=- step=S2"):
            self.extra = list(valid)
            self.trailer("claude/h/bad", text)
            self.graph_out({S1}, "a split trailer does not read")
        self.rows[0]["gated"] = "bad"
        self.graph_out({S1}, "a split trailer does not read")
        self.rows[0]["gated"], self.extra = False, []
        self.trailer("claude/h/bad", "split doc=- from=- step=-")
        self.call(rc=3)
        ref = self.git("rev-parse", "refs/build-review/claude/h/bad")
        self.rows.append({"project": "shop", "branch": "claude/h/bad", "step": S1,
                          "outcome": "land-split", "split": {"trailer": ref}})
        self.graph_out({S1}, "a split trailer does not read")

    def test_mixed_case_checkout_uses_the_writers_logical_project(self):
        renamed = self.repo.with_name("MyShop")
        self.repo.rename(renamed)
        self.repo = renamed
        self.row("claude/h/a", "control", project="myshop", step="myshop:docs/plan.md#S1")
        arm, real, opened = br.arm_scores(), br.arm_scores().git, set()
        def read(top, *args):
            opened.add(str(top))
            self.assertEqual(str(top), str(renamed))
            return real(top, *args)
        with mock.patch.object(arm, "git", read):
            got = self.read()
        self.assertEqual((got["not_followed"]["count"], got["arms"]["control"]["roots"]), (0, 1))
        self.assertEqual([r["project"] for r in got["coverage"]["repos"]], ["myshop"])
        alias = renamed.with_name("myshop")
        if not alias.exists():
            alias.symlink_to(renamed, target_is_directory=True)
        with mock.patch.object(arm, "git", read):
            self.assertEqual(self.read()["arms"]["control"]["roots"], 1)
        self.assertEqual(opened, {str(renamed)})

    def test_grouped_unjudged_descendants_share_exclusion_and_cohort(self):
        row = self.row("claude/h/a", "treatment")
        self.row("claude/h/other", "control", step="shop:docs/plan.md#S9")
        self.split()
        self.split("S2", "S3", branch="claude/h/rest")
        group = "shop:docs/plan.md#S2,S3"
        event = self.event("early-unjudged", "claude/h/rest", "f" * 40, signal="E1", step=group, at=T0 + 3 * DAY)
        doc = self.repo / "docs/plan.md"
        original = doc.read_text()
        self.status("S1", "superseded — cut")
        self.graph_out({S1, group}, "a required member is superseded")
        row["gated"] = "yes"
        self.graph_out({S1, group}, "a required member is superseded")
        row["gated"] = False
        doc.write_text(original)
        self.git("add", ".")
        self.git("commit", "-qm", "Restore fixture status")
        self.sync_origin()
        self.assertEqual(self.read("--since", "2026-12-24")["unassigned"]["unjudged"], 0)
        got, _ = self.reserved[row["reservation"]]
        self.reserved[row["reservation"]] = (got, T0 + 2 * DAY)
        row["at"], event["at"] = T0 + 2 * DAY, T0 - DAY
        self.assertEqual(self.read("--since", "2026-12-24")["unassigned"]["unjudged"], 1)

    def test_replay_conflicts_exclude_every_affected_family_and_no_other(self):
        first = self.row("claude/h/a", "treatment")
        self.row("claude/h/other", "control", step="shop:docs/plan.md#S9")
        self.copy_approach(first, signal="")
        self.graph_out({S1}, "replayed trailers disagree")
        self.assertEqual(self.read()["arms"]["control"]["roots"], 1)
        self.rows[0]["gated"] = "bad"
        self.graph_out({S1}, "replayed trailers disagree")
        self.rows[0]["gated"] = False
        self.extra = []
        self.copy_approach(first, step="broken")
        self.graph_out({S1}, "replayed trailers disagree")
        got, _ = self.reserved[first["reservation"]]
        got["step"], self.extra = "broken", []
        self.copy_approach(first, step="also-broken")
        self.graph_out({S1}, "replayed trailers disagree")
        got["step"] = S1
        second = self.row("claude/h/b", "treatment", step=S2, at=T0 + 1)
        self.extra = []
        self.copy_approach(first, step=S2)
        self.graph_out({S1, S2}, "replayed trailers disagree")
        self.extra = []
        self.split()
        self.copy_approach(second, signal="")
        apart = self.graph_out({S1, S2}, "replayed trailers disagree")
        self.assertEqual([r["step"] for r in apart["roots"]], [S1])

    def test_round_reclassification_is_one_identity_and_no_conflict(self):
        self.row("claude/h/a", "treatment")
        self.row("claude/h/other", "control", step="shop:docs/plan.md#S9")
        text = "round 1 session=old source=build built=docs/plan.md:S9 reviewed=" + "f" * 40
        self.trailer("claude/h/other", text)
        before = self.read()
        sha = self.git("rev-parse", "refs/build-review/claude/h/other")
        self.trailer("claude/h/other", "replayed-" + text + "\nReplayed-From: " + sha, namespace="build-review-origin")
        after = self.read()
        for got in (before, after):
            got.pop("coverage")
        self.assertEqual(before, after)
        self.assertEqual(after["not_followed"]["count"], 0)
        self.extra = self.extra[1:]   # an inactive copy remains identifiable without its stale active copy
        self.assertEqual(self.read()["arms"]["treatment"]["roots"], 1)
        self.rows, self.extra = [], []
        self.trailer("claude/h/a", text)
        self.read()
        sha = self.git("rev-parse", "refs/build-review/claude/h/a")
        self.trailer("claude/h/a", "approach step=%s reviewed=%s arm=treatment gated=no signal=E1 session=new" % (S1, "a" * 40))
        self.trailer("claude/h/a", "replayed-" + text + "\nReplayed-From: " + sha)
        self.rows.append({"project": "shop", "branch": "claude/h/a", "ended": T0, "rounds": [{"trailer": sha}]})
        got = self.read()
        self.assertEqual((got["not_followed"]["count"], len(got["pending_reservations"])), (0, 1))

    def test_reclassified_split_does_not_reactivate_an_obsolete_edge(self):
        self.row("claude/h/a", "treatment")
        self.row("claude/h/other", "control", step="shop:docs/plan.md#S9")
        self.split()
        self.read()
        sha = self.git("rev-parse", "refs/build-review/claude/h/a")
        self.trailer("claude/h/a", "replayed-" + self.extra[0][1] + "\nReplayed-From: " + sha, namespace="build-review-origin")
        root = self.read()["roots"][0]
        self.assertEqual((root["step"], root["splits"], [p["unit"] for p in root["parts"]]), (S1, 0, ["docs/plan.md#S1"]))
        self.rows.append({"project": "shop", "branch": "claude/h/a", "outcome": "land-split", "step": S1,
                          "split": {"trailer": sha, "doc": "docs/plan.md", "from": ["S1"], "step": "S2"}})
        self.graph_out({S1}, "a reported split has no trailer")

    def test_reported_split_must_match_doc_complete_sources_and_child(self):
        for source, child, reported in (
                ("S1", "S3", {"doc": "docs/plan.md", "from": ["S1"], "step": "S2"}),
                ("S1", "S2", {"doc": "docs/plan.md", "from": ["S1"], "step": "S3"}),
                ("S1", "S2", {"doc": "docs/other.md", "from": ["S1"], "step": "S2"}),
                ("S1,S2", "S3", {"doc": "docs/plan.md", "from": ["S1"], "step": "S3"})):
            with self.subTest(source=source, reported=reported):
                self.rows, self.extra = [], []
                step = "shop:docs/plan.md#" + source
                self.row("claude/h/a", "treatment", step=step)
                self.row("claude/h/other", "control", step="shop:docs/plan.md#S9")
                self.split(source, child)
                self.read()
                sha = self.git("rev-parse", "refs/build-review/claude/h/a")
                self.rows.append({"project": "shop", "branch": "claude/h/a", "outcome": "land-split", "step": step,
                                  "split": {**reported, "trailer": sha}})
                apart = self.graph_out({step}, "a reported split disagrees with its trailer")
                self.assertIn("docs/plan.md#" + child, apart["roots"][0]["parts"])
                if child != reported["step"]:
                    self.assertNotIn("docs/plan.md#" + reported["step"], apart["roots"][0]["parts"])
        self.rows, self.extra = [], []
        self.row("claude/h/a", "treatment", step="shop:docs/a%20b.md#S1,S2")
        self.split("S1,S2", "S3", doc="docs/a b.md")
        self.read()
        self.rows.append({"project": "shop", "branch": "claude/h/a", "outcome": "land-split",
                          "split": {"doc": "docs/a b.md", "from": ["S2", "S1"], "step": "S3",
                                    "trailer": self.git("rev-parse", "refs/build-review/claude/h/a")}})
        self.assertEqual(self.read()["not_followed"]["count"], 0)

    def test_reciprocal_replay_order_never_selects_a_first_by_id(self):
        first = self.row("claude/h/a", "control")
        second = self.row("claude/h/a", "control", signal="")
        self.row("claude/h/other", "control", step="shop:docs/plan.md#S9", at=T0 + 5 * DAY)
        self.copy_approach(second, replay_after=first["reservation"])
        self.copy_approach(first, replay_after=second["reservation"])
        self.graph_out({S1}, "conflicting reservation ancestry")
        self.row("claude/h/a-redo", "control", at=T0 + 1)   # a separate head cannot hide the cycle
        self.graph_out({S1}, "conflicting reservation ancestry")
        got = self.read("--since", "2026-12-24")
        self.assertEqual((got["not_followed"]["count"], got["arms"]["control"]["roots"]), (1, 1))

    def test_ancestor_assignment_wins_over_a_backward_reservation_clock(self):
        first = self.row("claude/h/a", "control", at=T0 + DAY, gated=True, gated_mode="ab")
        second = self.row("claude/h/a", "control", at=T0, signal="")
        first["at"], second["at"] = T0 + 2 * DAY, T0 + 2 * DAY + 1
        for args in ((), ("--since", "2026-12-24")):
            with self.subTest(args=args):
                got = self.read(*args)
                self.assertEqual(got["not_followed"]["count"], 0)
                self.assertEqual((got["roots"][0]["signal"], got["roots"][0]["gated"], got["roots"][0]["first_assignment"]), ("E1", True, T0 + DAY))
                self.assertEqual(got["arms"]["control"]["signalled"], 1)

    def test_replayed_after_preserves_the_original_first_assignment(self):
        first = self.row("claude/h/a", "control", gated=True, gated_mode="ab")
        second = self.row("claude/h/a", "control", at=T0 + 5 * DAY, signal="")
        self.row("claude/h/other", "control", step="shop:docs/plan.md#S9", at=T0 + 5 * DAY)
        self.read()
        tip = self.git("rev-parse", "refs/build-review/claude/h/a")
        arm, real = br.arm_scores(), br.arm_scores().git
        def commit(row, sha, parent):
            return "%s\0%d\0Build-review: approach step=%s reviewed=%s arm=control gated=%s signal=%s session=%s\nReplayed-From: %s\n%s\x01" % (
                sha, self.reserved[row["reservation"]][1], row["step"], row["reviewed"], "yes" if row["gated"] else "no",
                row["signal"] or "-", row["session"], row["reservation"], "Replayed-After: " + parent if parent is not None else "")
        original_parent, bridge = ["root"], [False]
        def read(top, *args):
            if args[0] == "log" and args[-1] == tip:
                # B is physically first; A was replayed after B, retaining its original root parent.
                note = "%s\0%d\0Fixture note\nReplayed-After: %s\nReplayed-From: %s\n\x01" % ("c" * 40, T0, first["reservation"], "d" * 40) if bridge[0] else ""
                return commit(second, "b" * 40, "d" * 40 if bridge[0] else first["reservation"]) + note + commit(first, "a" * 40, original_parent[0])
            return real(top, *args)
        with mock.patch.object(arm, "git", read):
            root = self.read()["roots"][0]
            self.assertEqual((root["first_assignment"], root["signal"], root["gated"]), (T0, "E1", True))
            self.assertEqual([r["step"] for r in self.read("--since", "2026-12-24")["roots"]], ["shop:docs/plan.md#S9"])
            bridge[0] = True   # original ancestry can pass through an untagged replayed note and its alias
            self.assertEqual(self.read()["roots"][0], root)
            original_parent[0] = "f" * 40
            self.graph_out({S1}, "conflicting reservation ancestry")
            self.rows[0]["gated"] = "bad"
            self.graph_out({S1}, "conflicting reservation ancestry")
            self.rows[0]["gated"], original_parent[0] = True, None   # a legacy copy without its original cannot prove order
            self.graph_out({S1}, "conflicting reservation ancestry")

    def test_other_project_labels_keep_the_physical_checkout_spelling(self):
        other = self.clone(self.repo.parent / "MyShop")
        self.other_repos["myshop"] = other
        self.row("claude/h/a", "control")
        self.row("claude/h/b", "treatment", project="myshop", step="myshop:docs/plan.md#S1", repo="/untrusted/checkout")
        (self.repo.parent / "Vault").mkdir()
        self.row("claude/h/sealed", "control", project="vault", step="vault:docs/plan.md#S1")
        arm, real, opened = br.arm_scores(), br.arm_scores().git, set()
        def read(top, *args):
            opened.add(str(top))
            self.assertIn(str(top), (str(self.repo), str(other)))
            return real(top, *args)
        with mock.patch.object(arm, "git", read):
            got = self.read()
        self.assertEqual((got["not_followed"]["count"], got["arms"]["treatment"]["roots"], got["arms"]["control"]["roots"]), (0, 1, 1))
        self.assertEqual(opened, {str(self.repo), str(other)})
        self.assertEqual([r["project"] for r in got["coverage"]["repos"]], ["myshop", "shop"])
        self.sealed["quiet"]["repos"].append("org/*")   # a physical path can clear an otherwise ambiguous bare label
        self.assertEqual(self.read()["arms"]["treatment"]["roots"], 1)
        scan = os.scandir
        def ambiguous(path):
            if Path(path) == self.repo.parent:
                with scan(path) as entries:
                    found = list(entries)
                return contextlib.nullcontext(iter([*found, types.SimpleNamespace(name="myshop", path=str(other.with_name("myshop")))]))
            return scan(path)
        with mock.patch.object(arm.os, "scandir", ambiguous):
            apart = self.read()["not_followed"]["roots"]
        self.assertEqual([(r["step"], r["why"]) for r in apart], [("myshop:docs/plan.md#S1", ["a reservation is on no round ref", "the checkout has no unique physical folder"])])

    def test_unreadable_loose_ref_directories_and_ancestors_refuse(self):
        self.row("claude/h/a", "control")
        self.read()
        arm, scan = br.arm_scores(), os.scandir
        for relative in (".git", ".git/refs", ".git/refs/build-review", ".git/refs/build-review/claude/h"):
            with self.subTest(relative=relative):
                def denied(path):
                    if Path(path) == self.repo / relative:
                        raise PermissionError("fixture directory unread")
                    return scan(path)
                with mock.patch.object(arm.os, "scandir", denied):
                    got = self.call("--json", rc=3)
                self.assertTrue(got.startswith("|build-review: compare --ab refused"), got)
                self.assertIn("loose round ref inventory does not read", got)

    def test_a_silent_packed_tip_fallback_cannot_pass_the_inventory(self):
        self.row("claude/h/a", "control")
        arm, real = br.arm_scores(), br.arm_scores().git
        stale = self.git("rev-parse", "HEAD")
        def hidden(top, *args):
            got = real(top, *args)
            if args[0] == "for-each-ref":
                fields = [line.split() for line in got.splitlines()]
                self.assertTrue(fields)
                fields[0][1] = stale   # unchanged row count, an older packed tip instead of its loose override
                return "\n".join(" ".join(row) for row in fields) + "\n"
            return got
        with mock.patch.object(arm, "git", hidden):
            got = self.call(rc=3)
        self.assertTrue(got.startswith("|build-review: compare --ab refused"), got)
        self.assertIn("loose round ref inventory disagrees with git", got)

    def test_common_git_dirs_and_linked_ref_directories_are_read(self):
        self.row("claude/h/a", "control")
        self.read()
        refs = self.repo / ".git/refs"
        refs.rename(refs.with_name("ref-store"))
        refs.symlink_to("ref-store", target_is_directory=True)
        self.assertEqual(self.read()["arms"]["control"]["roots"], 1)
        linked = self.repo.parent / "shop-view"
        self.git("worktree", "add", "-q", "--detach", str(linked))
        self.repo = linked
        got = self.read()
        self.assertEqual((got["not_followed"]["count"], got["arms"]["control"]["roots"]), (0, 1))

    def replayed(self, branch, tail):
        """A round of BRANCH that names no step, copied from a commit this clone lacks."""
        self.trailer(branch, "round 1 session=old source=build built=- reviewed=" + "f" * 40 + "\nReplayed-From: " + "e" * 40 + tail)

    def test_an_unread_order_elsewhere_leaves_no_other_root_out(self):
        self.row("claude/h/a", "treatment")
        self.row("claude/h/lost", "control", step=S2)
        real = br.arm_scores().git
        legacy = lambda top, *args: (real(top, *args) or "").replace("\nReplayed-After: LEGACY", "") if args[0] == "log" else real(top, *args)
        for tail in ("\nReplayed-After: LEGACY", "\nReplayed-After: " + "d" * 40):
            with self.subTest(tail=tail), mock.patch.object(br.arm_scores(), "git", legacy):
                self.extra = []
                self.replayed("claude/h/old", tail)
                got = self.read()
                self.assertEqual((got["not_followed"]["count"], [got["arms"][a]["roots"] for a in ("treatment", "control")]), (0, [1, 1]))
                # on a pending reservation's own branch the same fault may hide its later work
                self.trailer("claude/h/p", "approach step=%s reviewed=%s arm=treatment gated=no signal=E1 session=new" % ("shop:docs/plan.md#S9", "a" * 40))
                self.assertEqual(self.read()["not_followed"]["count"], 0)
                self.replayed("claude/h/p", tail.replace("d" * 40, "c" * 40))
                self.extra[-1] = (self.extra[-1][0], self.extra[-1][1].replace("e" * 40, "b" * 40), *self.extra[-1][2:])
                self.assertEqual([(r["step"], r["why"]) for r in self.read()["not_followed"]["roots"]],
                                 [("shop:docs/plan.md#S9", ["a reservation's place among later work does not read"])])

    def test_an_ordinary_split_is_no_root_and_keeps_its_signals(self):
        self.event("early-unjudged", "claude/h/z", "f" * 40, signal="E1", step=S1)
        self.split(at=T0 - 60 * DAY)
        got = self.read()
        self.assertEqual((got["not_followed"]["count"], got["unassigned"]["unjudged"], got["coverage"]["repos"][0]["splits"]), (0, 1, 1))
        self.trailer("claude/h/bad", "split doc=docs/plan.md from=S1 step=-")   # its source reads, and is not the experiment's
        self.assertEqual(self.read()["not_followed"]["count"], 0)
        self.row("claude/h/rest", "treatment", step=S2)   # a decision below it exposes the missing parent
        self.assertIn("a split has no recorded parent decision", self.read()["not_followed"]["roots"][0]["why"])

    def test_a_split_between_two_decisions_in_no_arm_counts_both(self):
        self.row("claude/h/a", None)
        self.row("claude/h/rest", None, step=S2)
        self.split()
        got = self.read()
        self.assertEqual((got["unassigned"]["no_arm"], got["not_followed"]["count"]), (2, 0))
        self.rows[-1]["arm"] = "treatment"
        self.assertIn("a descendant has no recorded parent assignment", self.read()["not_followed"]["roots"][0]["why"])

    def test_one_loop_that_reserved_at_two_heads_is_not_ambiguous(self):
        rows = [self.row("claude/h/a", "control"), self.row("claude/h/a", "control", at=T0 + 1)]
        self.rows.append({"project": "shop", "branch": "claude/h/a", "session": "s-claude/h/a", "ended": T0 + 2, "outcome": "cap",
                          "rounds": [{"reviewed": r["reviewed"]} for r in rows]})
        got = self.read()
        self.assertEqual((got["not_followed"]["count"], got["arms"]["control"]["decisions"]), (0, 2))
        del self.rows[1]   # one without a row is missing, and says so
        self.trailer("claude/h/a", "approach step=%s reviewed=%s arm=control gated=no signal=E1 session=s-claude/h/a" % (S1, rows[1]["reviewed"]))
        self.assertEqual(self.read()["not_followed"]["roots"][0]["why"], ["a reservation has no decision row after further work"])

    def test_a_ref_written_between_the_two_reads_is_read_again(self):
        self.row("claude/h/a", "control")
        real, wrote = br.arm_scores().git, []
        def busy(top, *args):
            got = real(top, *args)
            if args[0] == "for-each-ref" and not wrote:
                wrote.append(self.mark("claude/h/other", "round 1 session=x source=build built=-"))
            return got
        self.read()
        with mock.patch.object(br.arm_scores(), "git", busy):
            refs = br.arm_scores().round_refs(str(self.repo), br.reader_scores())
        self.assertIn(wrote[0], refs)

    def test_the_supplied_checkout_is_named_whole(self):
        self.row("claude/h/a", "control")
        self.sealed["quiet"]["repos"].append("org/*")   # a bare `.` matches a glob's last word
        whole = self.read()
        self.addCleanup(os.chdir, os.getcwd())
        sub = self.repo / "docs"
        for cwd, args in ((self.repo, ("--repo", ".")), (sub, ("--repo", str(sub))), (sub, ("--repo", "")), (self.repo, ("--repo", "docs"))):
            with self.subTest(args=args):
                os.chdir(cwd)
                self.assertEqual(self.read(*args), whole)
        self.assertNotIn("the supplied checkout was not read", whole["bars_a_go"])
        os.chdir(self.logs)
        self.assertIn("the supplied checkout was not read", self.read("--repo", "", rows=[])["bars_a_go"])

    def clone(self, path, *args):
        path.parent.mkdir(exist_ok=True)
        subprocess.run(["git", "-c", "core.hooksPath=" + os.devnull, "clone", "-q", "--no-hardlinks", *args, str(self.repo), str(path)], check=True)
        for key in ("user.name", "user.email"):
            subprocess.run(["git", "-C", str(path), "config", key, "Fixture"], check=True)
        name = path.name.removesuffix(".git").lower()
        subprocess.run(["git", "-C", str(path), "remote", "set-url", "origin", "https://github.com/acme/%s.git" % name], check=True)
        self.sync_origin(repo=path)
        return path

    def test_a_registered_checkout_deeper_than_the_projects_folder(self):
        home = self.repo.parent
        deep, sealed = self.clone(home / "team/tool"), self.clone(home / "org/vault")
        br.core().cloned_repos = lambda: [deep, sealed, self.repo]
        self.other_repos["tool"] = deep
        self.row("claude/h/a", "control")
        self.row("claude/h/b", "treatment", project="tool", step="tool:docs/plan.md#S1")
        self.row("claude/h/v", "treatment", project="vault", step="vault:docs/plan.md#S1", repo="/srv/projects/org/vault")
        (home / "tool").mkdir()   # a folder of that name that is no checkout hides nothing
        text = self.call()
        self.assertNotIn("vault", text)
        got = self.read()
        self.assertEqual((got["not_followed"]["count"], got["arms"]["treatment"]["roots"]), (0, 1))
        (home / "tool").rmdir()
        self.clone(home / "tool")
        self.assertIn("the checkout has no unique physical folder", self.read()["not_followed"]["roots"][0]["why"])

    def test_a_bare_store_with_a_worktree_has_the_writers_name(self):
        bare, tree = self.clone(self.repo.parent / "tool.git", "--bare"), self.repo.parent / "tool"
        subprocess.run(["git", "-C", str(bare), "worktree", "add", "-q", "--detach", str(tree)], check=True, capture_output=True)
        with mock.patch.object(br, "_PROJECT", []):
            br.where(str(tree))
            self.assertEqual(br._PROJECT, ["tool.git"])
        self.repo = tree
        self.row("claude/h/a", "control", project="tool.git", step="tool.git:docs/plan.md#S1")
        got = self.read()
        self.assertEqual((got["not_followed"]["count"], got["arms"]["control"]["roots"]), (0, 1))

    # ---------- S30: whole landings and the land-rate stop ----------

    def test_open_capped_control_and_merged_retry(self):
        self.row("claude/h/ctrl", "control", step=S1, outcome="withheld")
        self.pulls["claude/h/ctrl"] = [self.pr("claude/h/ctrl", state="open", merged_at=None),
                                       self.pr("claude/h/ctrl", state="closed", merged_at=None)]
        self.row("claude/h/try1", "treatment", step=S2, outcome="discarded")
        self.row("claude/h/try2", "treatment", step=S2, at=T0 + 60, outcome="replaced")
        self.pulls["claude/h/try1"] = [self.pr("claude/h/try1", state="closed", merged_at=None)]
        merged = self.merge_pr("claude/h/try2")
        got = self.read()
        by_step = {r["step"]: r for r in got["roots"]}
        self.assertFalse(by_step[S1]["landed"])
        self.assertEqual((by_step[S1]["prs"], by_step[S1]["parts"][0]["pending"]), ([], "outstanding"))
        self.assertTrue(by_step[S2]["landed"])
        self.assertEqual(([pr["number"] for pr in by_step[S2]["prs"]], by_step[S2]["parts"][0]["pending"]), ([merged["number"]], None))
        self.assertEqual((got["arms"]["control"]["landed"], got["arms"]["treatment"]["landed"], got["arms"]["treatment"]["prs"]), (0, 1, 1))
        text = self.call()
        self.assertIn("landed (#%d)" % merged["number"], text)
        self.assertIn("treatment 1/1 (100%)", text)
        self.assertIn("control 0/1 (0%)", text)

    def test_split_treatment_before_and_after_last_merge_f6_and_missing_steps(self):
        # Case 3: parent's session starts rest on another branch; whole root lands only after last part merges.
        self.row("claude/h/parent", "treatment", step=S1)
        self.split("S1", "S2", branch="claude/h/parent")
        self.trailer("claude/h/rest", "round 1 session=s-claude/h/parent source=build built=docs/plan.md:S2 reviewed=" + "b" * 40)
        p1 = self.merge_pr("claude/h/parent")
        self.pulls["claude/h/rest"] = [self.pr("claude/h/rest", state="open", merged_at=None)]
        before = self.read()
        self.assertEqual((before["not_followed"]["count"], before["roots"][0]["landed"]), (0, False))
        self.assertEqual([p["landed"] for p in before["roots"][0]["parts"]], [True, False])
        p2 = self.merge_pr("claude/h/rest")
        self.pulls["claude/h/rest"] = [p2]
        after = self.read()
        self.assertEqual((after["roots"][0]["landed"], [pr["number"] for pr in after["roots"][0]["prs"]]), (True, [p1["number"], p2["number"]]))
        # F6: a later loop or round naming the rest never undoes its proved merge.
        self.trailer("claude/h/rest", "round 2 session=later source=build built=docs/plan.md:S2 reviewed=" + "c" * 40, at=T0 + 3 * DAY)
        self.trailer("claude/h/rest-fix", "round 1 session=later source=build built=docs/plan.md:S2 reviewed=" + "d" * 40, at=T0 + 4 * DAY)
        self.pulls["claude/h/rest-fix"] = [self.pr("claude/h/rest-fix", state="open", merged_at=None)]
        self.assertTrue(self.read()["roots"][0]["landed"])
        # Missing expected step: absent on main stays pending while parent is open, excludes once parent merges.
        self.rows, self.extra, self.pulls = [], [], {}
        self.row("claude/h/open", "treatment", step="shop:docs/plan.md#S3")
        self.split("S3", "S21", branch="claude/h/open")
        got = self.read()
        by_u = {p["unit"]: p for p in got["roots"][0]["parts"]}
        self.assertEqual((got["not_followed"]["count"], got["roots"][0]["landed"], by_u["docs/plan.md#S21"]["pending"]), (0, False, "not on main"))
        self.merge_pr("claude/h/open")
        self.graph_out({"shop:docs/plan.md#S3"}, "an expected step is missing on main after merge")
        # Done on main with no provable landing goes to a person.
        self.rows, self.extra, self.pulls = [], [], {}
        self.row("claude/h/done", "control", step="shop:docs/plan.md#S4")
        self.status("S4", "done 2026-12-28 claude/h/done")
        self.graph_out({"shop:docs/plan.md#S4"}, "a done member has no provable landing")

    def test_reused_branch_work_sizing_links_and_fenced_finisher_log(self):
        branch = "claude/h/reused"
        self.row("claude/h/other", "control", step=S2)
        first = self.row(branch, "treatment", step=S1)
        p1 = self.merge_pr(branch, head_sha="1" * 40)
        p2 = self.merge_pr(branch, head_sha="2" * 40)
        # F1 / Case 5: two merges on one branch with no explicit link excludes the root.
        self.graph_out({S1}, "a reused branch has no explicit landing link")
        # Same branch landing unrelated work a second time: work-sizing S10-S11 link identifies PR #1.
        oid1, tip1 = "a" * 24, "3" * 40
        oid2, tip2 = "b" * 24, "4" * 40
        loop = {"project": "shop", "branch": branch, "session": first["session"], "ended": T0 + 10,
                "rounds": [{"reviewed": first["reviewed"]}], "original_id": oid1, "build_tip": tip1}
        self.rows.append(loop)
        export_host = self.logs / "export/node1"
        export_host.mkdir(parents=True)
        # Finisher's own arm ("sonnet-medium") must never enter this experiment; case-insensitive pr_ref matches.
        (self.weekly / "finisher-rotation.jsonl").write_text(
            json.dumps({"repo": "shop", "primary": str(self.repo), "slug": "Acme/Shop", "branch": branch,
                        "arm": "sonnet-medium", "original_id": oid1, "build_tip": tip1,
                        "pr_ref": "Acme/Shop#%d" % p1["number"], "landed_head": "1" * 40}) + "\n" +
            json.dumps({"repo": "vault", "primary": "/srv/projects/org/vault", "slug": "org/vault",
                        "branch": "claude/h/secret", "confidential": True, "arm": "opus-medium",
                        "original_id": "9" * 24, "build_tip": "9" * 40, "pr_ref": "org/vault#99", "landed_head": "9" * 40}) + "\n" +
            json.dumps({"repo": "shop", "project": "vault", "branch": "claude/h/secret-proj"}) + "\n" +
            json.dumps({"repo": "shop", "scope": "quiet", "branch": "claude/h/secret-scope"}) + "\n")
        (export_host / "finisher-rotation.jsonl").write_text(
            json.dumps({"repo": "shop", "primary": str(self.repo), "slug": "acme/shop", "branch": branch,
                        "arm": "opus-medium", "original_id": oid2, "build_tip": tip2,
                        "pr_ref": "acme/shop#%d" % p2["number"], "landed_head": "2" * 40}) + "\n")
        decoded, real = [], json.loads
        with mock.patch.object(json, "loads", lambda s, **kw: (decoded.append(s), real(s, **kw))[1]):
            got = self.read()
        self.assertFalse([s for s in decoded if "claude/h/secret" in s])
        self.assertEqual((got["lines"]["fenced"], got["lines"]["torn"]), (3, 0))
        self.assertNotIn("sonnet-medium", json.dumps(got))
        self.assertEqual((got["not_followed"]["count"], got["arms"]["treatment"]["landed"]), (0, 1))
        self.assertEqual([pr["number"] for pr in got["roots"][0]["prs"]], [p1["number"]])
        self.assertEqual(sorted(got["coverage"]["finisher_logs"]), ["export/node1", "weekly"])
        # A glued finisher-rotation line is torn (bars a go) and never decoded.
        (self.weekly / "finisher-rotation.jsonl").write_text(
            json.dumps({"repo": "shop", "branch": "claude/h/a"}) + json.dumps({"slug": "org/vault", "branch": "claude/h/secret-glued"}) + "\n")
        decoded = []
        with mock.patch.object(json, "loads", lambda s, **kw: (decoded.append(s), real(s, **kw))[1]):
            glued = self.read()
        self.assertFalse([s for s in decoded if "secret-glued" in s])
        self.assertEqual(glued["lines"]["torn"], 1)
        self.assertIn("1 damaged lines whose project does not read", glued["bars_a_go"])
        # Branch name alone cannot override a moved head, different work id, or two work ids on a single-PR branch.
        self.pulls[branch] = [p1]
        (export_host / "finisher-rotation.jsonl").unlink()
        for bad_row, reason in (
                ({"original_id": oid1, "build_tip": tip1, "pr_ref": "acme/shop#%d" % p1["number"], "landed_head": "f" * 40},
                 "a landing link's head disagrees with its pull request"),
                ({"original_id": oid2, "build_tip": tip2, "pr_ref": "acme/shop#%d" % p1["number"], "landed_head": "1" * 40},
                 "a pull request belongs to different work")):
            with self.subTest(reason=reason):
                (self.weekly / "finisher-rotation.jsonl").write_text(
                    json.dumps({"repo": "shop", "primary": str(self.repo), "slug": "acme/shop", "branch": branch, **bad_row}) + "\n")
                self.graph_out({S1}, reason)
        (self.weekly / "finisher-rotation.jsonl").unlink()
        # Two distinct original_ids in build-review work loops on one branch refuse branch-name credit even without part_oids.
        self.rows = [self.rows[0], self.rows[1],
                     {"project": "shop", "branch": branch, "session": "other-1", "ended": T0 + 11, "original_id": oid1},
                     {"project": "shop", "branch": branch, "session": "other-2", "ended": T0 + 12, "original_id": oid2}]
        self.graph_out({S1}, "a reused branch has no explicit landing link")
        # Case 10: another step on the same branch makes it reused and refuses branch-name credit.
        self.rows = [self.rows[0], self.rows[1]]
        self.trailer(branch, "round 1 session=later source=build built=docs/plan.md:S9 reviewed=" + "e" * 40)
        self.graph_out({S1}, "a reused branch has no explicit landing link")
        # Shared branch between parent and split rest: requires independent explicit links; one PR counted once.
        self.rows, self.extra, self.pulls = [], [], {}
        parent = self.row(branch, "treatment", step=S1)
        self.split("S1", "S2", branch=branch)
        self.trailer(branch, "round 1 session=s2 source=build built=docs/plan.md:S2 reviewed=" + "e" * 40)
        p3 = self.merge_pr(branch, head_sha="5" * 40)
        self.graph_out({S1}, "a reused branch has no explicit landing link")
        self.read()
        sha_s2 = self.git("rev-parse", "refs/build-review/" + branch)
        self.rows.append({"project": "shop", "branch": branch, "session": parent["session"], "ended": T0 + 10,
                          "rounds": [{"reviewed": parent["reviewed"]}], "original_id": oid1, "build_tip": tip1})
        self.rows.append({"project": "shop", "branch": branch, "session": "s2", "ended": T0 + 20,
                          "rounds": [{"trailer": sha_s2, "reviewed": "e" * 40}], "original_id": oid1, "build_tip": tip1})
        (self.weekly / "finisher-rotation.jsonl").write_text(
            json.dumps({"repo": "shop", "primary": str(self.repo), "slug": "acme/shop", "branch": branch,
                        "original_id": oid1, "build_tip": tip1, "pr_ref": "acme/shop#%d" % p3["number"], "landed_head": "5" * 40}) + "\n")
        got = self.read()
        self.assertEqual((got["not_followed"]["count"], got["roots"][0]["landed"], len(got["roots"][0]["prs"]), got["arms"]["treatment"]["prs"]), (0, True, 1, 1))

    def test_a_merge_before_the_steps_first_assignment_lands_nothing(self):
        why = "a pull request merged before the step's first assignment"
        self.row("claude/h/other", "control", step=S2)
        self.row("claude/h/a", "treatment", step=S1, at=T0 + 3600)
        for at, landed in ((T0 + 3599, False), (T0 + 3601, True)):
            with self.subTest(at=at):
                stamp = datetime.datetime.fromtimestamp(at, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                self.pulls["claude/h/a"] = [self.pr("claude/h/a", merged_at=stamp)]
                if landed:
                    self.assertEqual(self.read()["arms"]["treatment"]["landed"], 1)
                else:
                    self.graph_out({S1}, why)
        # The first of two reservations counts, and a rest is not judged by this.
        self.row("claude/h/a", "treatment", step=S1, at=T0 + 7200)
        self.assertEqual(self.read()["arms"]["treatment"]["landed"], 1)
        self.rows.pop()
        self.split("S1", "S3")
        self.trailer("claude/h/rest", "round 1 session=r source=build built=docs/plan.md:S3 reviewed=" + "e" * 40)
        self.pulls["claude/h/rest"] = [self.pr("claude/h/rest", merged_at="2026-12-01T10:00:00Z")]
        got = self.read()
        self.assertEqual((got["not_followed"]["count"], got["arms"]["treatment"]["landed"]), (0, 1))

    def test_the_first_assignment_is_one_clock_for_every_branch_and_road(self):
        why = "a pull request merged before the step's first assignment"
        old, new = "2026-12-01T10:00:00Z", "2026-12-26T10:00:00Z"   # T0 is 23 December
        round_ = "round 1 session=r source=build built=docs/plan.md:S1 reviewed=" + "e" * 40
        self.row("claude/h/other", "control", step=S2)
        # An older branch with no reservation of its own, its merge before the step was assigned on another.
        self.row("claude/h/fix", "treatment", step=S1)
        self.trailer("claude/h/old", round_)
        self.pulls = {"claude/h/old": [self.pr("claude/h/old", merged_at=old)],
                      "claude/h/fix": [self.pr("claude/h/fix", state="open", merged_at=None)]}
        self.graph_out({S1}, why)
        # A merge after the assignment stands, a later reservation on the merged branch or not.
        self.pulls["claude/h/old"] = [self.pr("claude/h/old", merged_at=new)]
        self.assertEqual(self.read()["arms"]["treatment"]["landed"], 1)
        self.row("claude/h/old", "treatment", step=S1, at=T0 + 10 * DAY)
        self.assertEqual(self.read()["arms"]["treatment"]["landed"], 1)
        # A decision in no arm assigns nothing: the merge between it and the assigned one is before the assignment.
        self.rows, self.extra = self.rows[:1], []
        self.row("claude/h/fix", None, step=S1, at=T0)
        self.row("claude/h/fix", "treatment", step=S1, at=T0 + 10 * DAY)
        self.pulls = {"claude/h/fix": [self.pr("claude/h/fix", merged_at=new)]}
        self.graph_out({S1}, why)
        # A finisher link proves which work a pull request landed, never that it was the assigned work.
        self.rows = self.rows[:1]
        first = self.row("claude/h/fix", "treatment", step=S1)
        self.rows.append({"project": "shop", "branch": "claude/h/fix", "session": first["session"], "ended": T0 + 10,
                          "rounds": [{"reviewed": first["reviewed"]}], "original_id": "a" * 24, "build_tip": "3" * 40})
        for at, landed in ((new, True), (old, False)):
            with self.subTest(at=at):
                pr = self.pr("claude/h/fix", merged_at=at, head_sha="1" * 40)
                self.pulls["claude/h/fix"] = [pr, self.pr("claude/h/fix", state="open", merged_at=None)]
                (self.weekly / "finisher-rotation.jsonl").write_text(
                    json.dumps({"repo": "shop", "slug": "acme/shop", "branch": "claude/h/fix", "original_id": "a" * 24, "build_tip": "3" * 40,
                                "pr_ref": "acme/shop#%d" % pr["number"], "landed_head": "1" * 40}) + "\n")
                if landed:
                    self.assertEqual(self.read()["arms"]["treatment"]["landed"], 1)
                else:
                    self.graph_out({S1}, why)

    def test_a_renamed_or_transferred_origin_is_no_empty_answer(self):
        self.row("claude/h/a", "treatment", step=S1)
        self.merge_pr("claude/h/a")
        repo = lambda answer: lambda method, path: answer if path.count("/") == 3 else None
        self.api_fn = repo((200, {"full_name": "Acme/Shop"}))
        self.assertEqual(self.read()["arms"]["treatment"]["landed"], 1)
        asked = [path for _, path in self.api_calls if path.count("/") == 3]
        self.assertEqual(asked, ["/repos/acme/shop"])   # once a read, however many branches
        # A rename answers rows under the new name; a transfer answers none at all.
        for rows in ([self.pr("claude/h/a", head_repo="acme/newshop", base_repo="acme/newshop")], []):
            for answer, why in (((200, {"full_name": "acme/newshop"}), "the checkout's origin names another repository"),
                                ((404, None), "a branch's pull requests do not read"),
                                ((200, {}), "a branch's pull requests do not read")):
                with self.subTest(rows=len(rows), answer=answer):
                    self.pulls["claude/h/a"], self.api_fn = rows, repo(answer)
                    self.graph_out({S1}, why)

    def test_a_confidential_repo_under_another_github_name_is_fenced(self):
        self.registry = {"org/vault": {"github": "Acme/Strongroom"}, "org/open": {"github": "acme/shop"}}
        self.row("claude/h/a", "treatment", step=S1)
        self.merge_pr("claude/h/a")
        (self.weekly / "finisher-rotation.jsonl").write_text(
            json.dumps({"repo": "unlisted", "slug": "acme/strongroom", "branch": "claude/h/secret"}) + "\n")
        got = self.read()
        self.assertEqual((got["lines"]["fenced"], got["arms"]["treatment"]["landed"]), (1, 1))   # an open key's name is open
        self.git("remote", "set-url", "origin", "https://github.com/acme/strongroom.git")
        self.api_calls.clear()
        cov = self.read()["coverage"]["repos"][0]
        self.assertEqual((cov["main"], cov["slug"], cov["refs"], cov["why"]), (None, None, [], ["the checkout's remote is fenced"]))
        self.assertEqual(self.api_calls, [])

    def test_wrong_fork_base_case_insensitive_slug_and_slash_base(self):
        # F16: origin acme/shop against Acme/Shop matches; wrong fork/ref/base supplies no landing.
        self.row("claude/h/ok", "treatment", step=S1)
        self.row("claude/h/bad", "control", step=S2)
        self.merge_pr("claude/h/ok", head_repo="Acme/Shop", base_repo="ACME/SHOP")
        self.pulls["claude/h/bad"] = [
            self.pr("claude/h/bad", head_repo="fork/shop"),
            self.pr("claude/h/bad", head_repo=None),
            self.pr("claude/h/bad", base_repo="other/shop"),
            self.pr("claude/h/bad", base_ref="dev"),
            self.pr("claude/h/bad", head_ref="claude/h/other"),
        ]
        got = self.read()
        self.assertEqual((got["not_followed"]["count"], got["arms"]["treatment"]["landed"], got["arms"]["control"]["landed"]), (0, 1, 0))
        # Configured main with slashes (release/v1) is preserved and matched exactly.
        (self.repo / ".claude").mkdir(exist_ok=True)
        (self.repo / ".claude/workflow.json").write_text(json.dumps({"main": "release/v1"}))
        self.git("add", ".claude/workflow.json")
        self.git("commit", "-qm", "Slash base")
        self.sync_origin("release/v1")
        self.pulls = {"claude/h/ok": [self.pr("claude/h/ok", base_ref="main", merge_sha=self.git("rev-parse", "refs/remotes/origin/release/v1"))],
                      "claude/h/bad": [self.merge_pr("claude/h/bad", base_ref="release/v1")]}
        got = self.read()
        self.assertEqual((got["coverage"]["repos"][0]["base"], got["arms"]["treatment"]["landed"], got["arms"]["control"]["landed"]), ("release/v1", 0, 1))

    def test_truncated_response_contradictory_pr_missing_commit_and_failed_sibling(self):
        self.row("claude/h/good", "control", step=S2)
        self.row("claude/h/a", "treatment", step=S1)
        # Multi-page complete answer succeeds (page 1 full of unrelated fork PRs, page 2 short with match).
        noise = [self.pr("claude/h/a", head_repo="fork/shop", number=1000 + i, merge_sha="0" * 40) for i in range(100)]
        real_pr = self.merge_pr("claude/h/a")
        self.pulls["claude/h/a"] = [*noise, real_pr]
        self.assertEqual(self.read()["arms"]["treatment"]["landed"], 1)
        # Truncated: 10 full pages (hits MAX_PAGES cap) -> excluded.
        self.pulls["claude/h/a"] = [self.pr("claude/h/a", head_repo="fork/shop", number=2000 + i, merge_sha="0" * 40) for i in range(1000)]
        self.graph_out({S1}, "a branch's pull requests do not read")
        # Truncated: page 2 fails HTTP 500 -> excluded.
        self.api_fn = lambda m, p: (500, None) if "page=2" in p and "claude%2Fh%2Fa" in p else None
        self.graph_out({S1}, "a branch's pull requests do not read")
        self.api_fn = None
        # Contradictory PR states -> excluded.
        for bad, why in (
                (self.pr("claude/h/a", state="open", merged_at="2026-12-28T10:00:00Z"), "a pull request has a contradictory state"),
                (self.pr("claude/h/a", merged=False, merged_at="2026-12-28T10:00:00Z"), "a pull request has a contradictory state"),
                (self.pr("claude/h/a", merge_sha="e" * 40), "a merge commit is missing locally")):
            with self.subTest(why=why):
                self.pulls["claude/h/a"] = [bad]
                self.graph_out({S1}, why)
        # Merge commit exists locally on a side commit, NOT an ancestor of origin/main -> excluded.
        side = self.git("commit-tree", "HEAD^{tree}", "-p", "HEAD", input="Side commit\n")
        self.pulls["claude/h/a"] = [self.pr("claude/h/a", merge_sha=side)]
        self.graph_out({S1}, "a merged pull request is not on main")
        # F3: failed sibling lookup on a retry/rest excludes the whole root, even when branch 1 merged cleanly.
        self.pulls["claude/h/a"] = [real_pr]
        self.row("claude/h/a-redo", "treatment", step=S1, at=T0 + 60)
        self.pulls["claude/h/a-redo"] = (503, None)
        self.graph_out({S1}, "a branch's pull requests do not read")
        self.rows[1]["gated"] = "bad"   # two failures on one root, reversed input order
        self.graph_out({S1}, "a branch's pull requests do not read")
        # A dangling finisher-rotation link refuses the whole read; a damaged open line counts and bars a go.
        self.rows = [self.rows[0]]
        (self.weekly / "finisher-rotation.jsonl").symlink_to(self.weekly / "gone")
        self.assertIn("is a link to nothing", self.call(rc=3))
        (self.weekly / "finisher-rotation.jsonl").unlink()
        (self.weekly / "finisher-rotation.jsonl").write_text('{"repo": "shop", "x": \n')
        got = self.read()
        self.assertEqual(got["lines"]["damaged"], 1)
        self.assertIn("1 damaged open lines", got["bars_a_go"])
        (self.weekly / "finisher-rotation.jsonl").unlink()
        # A checkout with no GitHub origin cannot read PRs -> excludes its root.
        self.git("remote", "remove", "origin")
        self.assertEqual(self.read()["not_followed"]["roots"][0]["why"], ["a branch's pull requests do not read"])

    def test_readiness_due_date_young_steps_and_stop_thresholds(self):
        arm = br.arm_scores()
        # Fixed switch/due clock even with zero rows and regardless of --since.
        with mock.patch.object(arm.time, "time", lambda: SWITCH_AT + 3 * DAY):
            empty = self.read("--since", "2026-12-29")
        self.assertEqual((empty["readiness"]["switch_at"], empty["readiness"]["due_at"], empty["readiness"]["ready"]), (SWITCH_AT, DUE_AT, False))
        self.assertEqual(empty["stops"][0]["verdict"], "unknown")
        self.assertEqual((empty["stops"][1]["verdict"], empty["bars_a_go"][-1:]), ("unknown", ["no review-gate log was found"]))
        with mock.patch.object(arm.time, "time", lambda: DUE_AT):
            due = self.read()
        self.assertEqual((due["readiness"]["ready"], due["readiness"]["by_date"]), (True, True))
        # Direct unit check of exact integer cross-products (3T < 2C): equality passes, either side, thin, unknown.
        def mk(arm_name, landed, aged=True):
            return {"arm": arm_name, "landed": landed, "aged": aged, "gated": False}
        def stop_for(t, tn, c, cn, ty=0, cy=0):
            roots = ([mk("treatment", True)] * t + [mk("treatment", False)] * (tn - t) + [mk("treatment", False, False)] * ty +
                     [mk("control", True)] * c + [mk("control", False)] * (cn - c) + [mk("control", True, False)] * cy)
            return arm.stops_of(roots)[0]
        self.assertEqual(stop_for(0, 0, 3, 5)["verdict"], "unknown")
        self.assertEqual(stop_for(3, 5, 0, 0)["verdict"], "unknown")
        thin_bad = stop_for(1, 4, 4, 5)
        self.assertEqual((thin_bad["verdict"], thin_bad["worse"]), ("thin", True))
        thin_ok = stop_for(3, 4, 3, 5)
        self.assertEqual((thin_ok["verdict"], thin_ok["worse"]), ("thin", False))
        # Exact equality 3 * (4/9) == 2 * (4/6) -> 72 == 72 -> go; one step worse (4/10 vs 4/6 -> 72 < 80) -> stop; better (5/10 -> 90 > 80) -> go.
        self.assertEqual((stop_for(4, 9, 4, 6)["verdict"], stop_for(4, 9, 4, 6)["worse"]), ("go", False))
        self.assertEqual((stop_for(4, 10, 4, 6)["verdict"], stop_for(4, 10, 4, 6)["worse"]), ("stop", True))
        self.assertEqual((stop_for(5, 10, 4, 6)["verdict"], stop_for(5, 10, 4, 6)["worse"]), ("go", False))
        self.assertEqual((stop_for(0, 5, 0, 5)["verdict"], stop_for(0, 5, 0, 5)["worse"]), ("go", False))
        # End-to-end through compare --ab: 5 aged per arm, equality (2/5 vs 3/5) -> go; 1/5 vs 3/5 -> stop + bars_a_go;
        # plus 1 young treatment root (excluded from aged denominator, shown in young & all_ages), 1 pending reservation, 1 proposal-alone.
        now = SWITCH_AT + 4 * DAY
        old_at, young_at = now - 3 * DAY, now - DAY
        for i in range(1, 6):
            sig = "" if i == 5 else "E1"   # 4 signalled + 1 proposal-alone in treatment (proposal-alone kept in land rate)
            self.row("claude/h/t%d" % i, "treatment", at=old_at, step="shop:docs/plan.md#S%d" % i, signal=sig)
            if i <= 2:
                self.merge_pr("claude/h/t%d" % i, merged_at="2026-12-30T10:00:00Z")
        for i in range(6, 11):
            self.row("claude/h/c%d" % i, "control", at=old_at, step="shop:docs/plan.md#S%d" % i)
            if i <= 8:
                self.merge_pr("claude/h/c%d" % i, merged_at="2026-12-30T10:00:00Z")
        self.row("claude/h/ty", "treatment", at=young_at, step="shop:docs/plan.md#S11")
        self.trailer("claude/h/pend", "approach step=shop:docs/plan.md#S12 reviewed=%s arm=treatment gated=no signal=E1 session=p" % ("a" * 40), at=old_at)
        with mock.patch.object(arm.time, "time", lambda: now):
            eq_got = self.read()
            eq_text = self.call()
        st = eq_got["stops"][0]
        self.assertEqual((st["treatment"], st["control"], st["all_ages"]["treatment"], st["young"], st["verdict"]),
                         ([2, 5], [3, 5], [2, 6], {"treatment": 1, "control": 0}, "go"))
        self.assertEqual((eq_got["readiness"]["signalled"], eq_got["readiness"]["proposal_alone"]),
                         ({"treatment": 5, "control": 5}, {"treatment": 1, "control": 0}))
        self.assertNotIn("the land-rate stop tripped", eq_got["bars_a_go"])
        self.assertIn("due 2027-01-03 20:56 UTC", eq_text)
        self.assertIn("1 young", eq_text)
        # Drop 1 treatment merge -> 1/5 vs 3/5 (3*1*5=15 < 2*3*5=30) -> stop!
        self.pulls["claude/h/t2"] = []
        with mock.patch.object(arm.time, "time", lambda: now):
            bad_got = self.read()
        self.assertEqual(bad_got["stops"][0]["verdict"], "stop")
        self.assertIn("the land-rate stop tripped", bad_got["bars_a_go"])
        # Readiness by 20 signalled roots per arm: proposal-alone does not reach 20, signalled does.
        self.rows, self.extra, self.pulls = [], [], {}
        for i in range(1, 21):
            self.row("claude/h/pt%d" % i, "treatment", at=old_at, step="shop:@claude/h/pt%d" % i, signal="" if i == 20 else "E1")
            self.row("claude/h/pc%d" % i, "control", at=old_at, step="shop:@claude/h/pc%d" % i, signal="E1")
        with mock.patch.object(arm.time, "time", lambda: SWITCH_AT + 3 * DAY):
            short = self.read()
        self.assertEqual((short["readiness"]["signalled"], short["readiness"]["proposal_alone"], short["readiness"]["ready"]),
                         ({"treatment": 19, "control": 20}, {"treatment": 1, "control": 0}, False))
        self.row("claude/h/pt21", "treatment", at=old_at, step="shop:@claude/h/pt21", signal="E")
        with mock.patch.object(arm.time, "time", lambda: SWITCH_AT + 3 * DAY):
            full = self.read()
        self.assertEqual((full["readiness"]["signalled"], full["readiness"]["ready"], full["readiness"]["by_count"]),
                         ({"treatment": 20, "control": 20}, True, True))

    def test_s30_finisher_logs_fencing_remote_fence_and_parse_iso(self):
        arm = br.arm_scores()
        # Finding 10: parse_iso accepts 1, 2, 4, 5, 7 fractional digits and pads to 6 digits for Python 3.9/3.10.
        base_ts = arm.parse_iso("2026-12-28T10:00:00Z")
        for text, delta in (("2026-12-28T10:00:00.5Z", 0.5), ("2026-12-28T10:00:00.25Z", 0.25),
                            ("2026-12-28T10:00:00.125Z", 0.125), ("2026-12-28T10:00:00.1250Z", 0.125),
                            ("2026-12-28T10:00:00.12500Z", 0.125), ("2026-12-28T10:00:00.1250007+00:00", 0.125)):
            self.assertAlmostEqual(arm.parse_iso(text), base_ts + delta, places=6)
        # Findings 1 & 7: pulled peer host <logs>/<host>/finisher-rotation.jsonl is read alongside weekly and export.
        branch = "claude/h/pulled"
        first = self.row(branch, "treatment", step=S1)
        p1 = self.merge_pr(branch, head_sha="1" * 40)
        self.merge_pr(branch, head_sha="2" * 40)
        oid1, tip1 = "a" * 24, "3" * 40
        self.rows.append({"project": "shop", "branch": branch, "session": first["session"], "ended": T0 + 10,
                          "rounds": [{"reviewed": first["reviewed"]}], "original_id": oid1, "build_tip": tip1})
        pulled = self.logs / "node2"
        pulled.mkdir()
        (pulled / "finisher-rotation.jsonl").write_text(
            json.dumps({"repo": "shop", "primary": str(self.repo), "slug": "acme/shop", "branch": branch,
                        "original_id": oid1, "build_tip": tip1, "pr_ref": "acme/shop#%d" % p1["number"], "landed_head": "1" * 40}) + "\n")
        got = self.read()
        self.assertEqual((got["not_followed"]["count"], got["arms"]["treatment"]["landed"]), (0, 1))
        self.assertIn("node2", got["coverage"]["finisher_logs"])
        # Findings 2 & 9: truncated real confidential row (both repo and slug) is fenced, not torn, and never decoded.
        (self.weekly / "finisher-rotation.jsonl").write_text(
            '{"repo": "vault", "primary": "/srv/projects/org/vault", "slug": "org/vault", "confidential": true, "branch": "claude/h/SECRET_CUT\n')
        decoded, real = [], json.loads
        with mock.patch.object(json, "loads", lambda s, **kw: (decoded.append(s), real(s, **kw))[1]):
            got = self.read()
        self.assertFalse([s for s in decoded if "SECRET_CUT" in s])
        self.assertEqual((got["lines"]["fenced"], got["lines"]["torn"], got["lines"]["damaged"]), (1, 0, 0))
        # Finding 8: unclosed open line glued to confidential row is torn and NEVER passed to json.loads.
        for glued_line in (
                '{"repo": "shop", "primary": "/srv/projects/shop", {"repo": "vault", "confidential": true, "branch": "claude/h/SECRET_GLUED"}\n',
                '{"repo": "shop", "x": {"repo": "vault", "confidential": true, "branch": "claude/h/SECRET_GLUED"}\n'):
            with self.subTest(glued_line=glued_line[:40]):
                (self.weekly / "finisher-rotation.jsonl").write_text(glued_line)
                decoded = []
                with mock.patch.object(json, "loads", lambda s, **kw: (decoded.append(s), real(s, **kw))[1]):
                    got = self.read()
                self.assertFalse([s for s in decoded if "SECRET_GLUED" in s])
                self.assertEqual((got["lines"]["torn"], got["lines"]["damaged"]), (1, 0))
                self.assertIn("1 damaged lines whose project does not read", got["bars_a_go"])
        (self.weekly / "finisher-rotation.jsonl").unlink()
        (pulled / "finisher-rotation.jsonl").unlink()
        # Findings 3 & 11: checkout whose remote origin is fenced stops immediately and leaks no workflow/main/refs.
        self.rows, self.extra, self.pulls = [], [], {}
        (self.repo / ".claude").mkdir(exist_ok=True)
        (self.repo / ".claude/workflow.json").write_text(json.dumps({"main": "secret-main"}))
        self.git("add", ".claude/workflow.json")
        self.git("commit", "-qm", "Secret base")
        self.sync_origin("secret-main")
        self.git("remote", "set-url", "origin", "https://github.com/org/vault.git")
        self.trailer("claude/h/secret-branch-name", "approach step=shop:docs/secret-plan.md#S1 reviewed=%s arm=treatment gated=no signal=E1 session=s" % ("a" * 40))
        got = self.read()
        text = self.call()
        blob = json.dumps(got) + "\n" + text
        for leak in ("secret-main", "secret-branch-name", "secret-plan.md"):
            self.assertNotIn(leak, blob)
        repo_cov = got["coverage"]["repos"][0]
        self.assertEqual((repo_cov["main"], repo_cov["base"], repo_cov["slug"], repo_cov["refs"], repo_cov["why"]),
                         (None, None, None, [], ["the checkout's remote is fenced"]))
        # Finding 2 (round 2): a supplied checkout whose remote is fenced bars a go.
        self.assertIn("the supplied checkout was not read", got["bars_a_go"])

    def test_s30_round2_build_review_log_loops_clean_trailers_and_pending_render(self):
        oid1, tip1 = "a" * 24, "3" * 40
        oid2, tip2 = "b" * 24, "4" * 40
        # Findings 1 & 10: BUILD_REVIEW_LOG (only) skips sibling dirs/broken links in only.parent.
        single = self.logs.parent / "single-dir"
        single.mkdir()
        (single / "unrelated-dangling").symlink_to(single / "gone")
        unreadable = single / "other-user-dir"
        unreadable.mkdir()
        os.chmod(unreadable, 0)
        self.addCleanup(os.chmod, unreadable, 0o700)
        single_log = single / "build-review.jsonl"
        row = self.row("claude/h/single", "treatment", step=S1)
        single_log.write_text(json.dumps(row) + "\n")
        self.read()   # write the approach ref onto self.repo
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, {"BUILD_REVIEW_LOG": str(single_log)}), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = br.main(["compare", "--ab", "--json", "--repo", str(self.repo)])
        self.assertEqual(rc, 0, err.getvalue())
        self.assertEqual(json.loads(out.getvalue())["arms"]["treatment"]["roots"], 1)
        # Findings 3 & 7: clean loop carrying `steps` beside an untargeted non-`built=-` round trailer links on a reused branch,
        # and a `built=-` fix round links through `unnamed` when `S1`'s reserving loop shares `original_id`.
        self.rows, self.extra, self.pulls = [], [], {}
        branch = "claude/h/clean-steps"
        first_cs = self.row(branch, "treatment", step=S1)
        self.pulls[branch] = [self.pr(branch, state="closed", merged_at=None)]
        p2 = self.merge_pr(branch, head_sha="2" * 40)
        self.trailer(branch, "round 1 session=s-fix source=build reviewed=" + "c" * 40)
        self.read()
        sha_r = self.git("rev-parse", "refs/build-review/" + branch)
        self.rows.append({"project": "shop", "branch": branch, "session": "s-fix", "ended": T0 + 10,
                          "steps": "steps=S1 doc=docs/plan.md", "rounds": [{"trailer": sha_r, "reviewed": "c" * 40}],
                          "original_id": oid1, "build_tip": tip1})
        (self.weekly / "finisher-rotation.jsonl").write_text(
            json.dumps({"repo": "shop", "primary": str(self.repo), "slug": "acme/shop", "branch": branch,
                        "original_id": oid1, "build_tip": tip1, "pr_ref": "acme/shop#%d" % p2["number"], "landed_head": "2" * 40}) + "\n")
        got = self.read()
        self.assertEqual((got["not_followed"]["count"], got["arms"]["treatment"]["landed"]), (0, 1))
        # Same branch with a `built=-` fix round: attaches via `unnamed` + `explicit_oids` when reserving loop carries `oid1`.
        self.trailer(branch, "round 2 session=s-fix2 source=build built=- reviewed=" + "d" * 40)
        self.read()
        sha_r_dash = self.git("rev-parse", "refs/build-review/" + branch)
        self.rows = [first_cs,
                     {"project": "shop", "branch": branch, "session": first_cs["session"], "ended": T0 + 5,
                      "rounds": [{"reviewed": first_cs["reviewed"]}], "original_id": oid1, "build_tip": "9" * 40},
                     {"project": "shop", "branch": branch, "session": "s-fix2", "ended": T0 + 15,
                      "steps": "steps=S1 doc=docs/plan.md", "rounds": [{"trailer": sha_r_dash, "reviewed": "d" * 40}],
                      "original_id": oid1, "build_tip": tip1}]
        got = self.read()
        self.assertEqual((got["not_followed"]["count"], got["arms"]["treatment"]["landed"]), (0, 1))
        # Finding 4: reused branch cannot steal an unrelated built=- loop when the root's own loop lacks original_id.
        self.rows, self.extra, self.pulls = [], [], {}
        self.row("claude/h/other", "control", step=S2)
        first = self.row(branch, "treatment", step=S1)
        self.pulls[branch] = [self.pr(branch, state="closed", merged_at=None)]
        p3 = self.merge_pr(branch, head_sha="3" * 40)
        self.trailer(branch, "round 1 session=other source=build built=- reviewed=" + "d" * 40)
        self.read()
        sha_u = self.git("rev-parse", "refs/build-review/" + branch)
        self.rows.append({"project": "shop", "branch": branch, "session": first["session"], "ended": T0 + 5,
                          "rounds": [{"reviewed": first["reviewed"]}]})   # reserving loop lacks original_id
        self.rows.append({"project": "shop", "branch": branch, "session": "other", "ended": T0 + 20,
                          "rounds": [{"trailer": sha_u, "reviewed": "d" * 40}], "original_id": oid2, "build_tip": tip2})
        (self.weekly / "finisher-rotation.jsonl").write_text(
            json.dumps({"repo": "shop", "primary": str(self.repo), "slug": "acme/shop", "branch": branch,
                        "original_id": oid2, "build_tip": tip2, "pr_ref": "acme/shop#%d" % p3["number"], "landed_head": "3" * 40}) + "\n")
        self.graph_out({S1}, "a reused branch has no explicit landing link")
        # Finding 8: displaced-pilot treatment replacement loops link through `redesign-auto` and `d['redesigns']`.
        for step_id, rounds in (("shop:@" + branch, [{"reviewed": "e" * 40}]), (S1, [])):
            with self.subTest(step_id=step_id, rounds=rounds):
                self.rows, self.extra, self.pulls = [], [], {}
                rep = self.row(branch, "treatment", step=step_id, outcome="replaced")
                pr_rep = self.merge_pr(branch, head_sha="5" * 40)
                self.merge_pr(branch, head_sha="6" * 40)
                self.trailer(branch, "redesign-auto session=%s pre=%s pre_added=50" % (rep["session"], rep["reviewed"]))
                self.read()
                redo_sha = self.git("rev-parse", "refs/build-review/" + branch)
                self.rows.append({"project": "shop", "branch": branch, "session": rep["session"], "ended": T0 + 30,
                                  "tip": "e" * 40, "rounds": rounds, "redesigns": [redo_sha],
                                  "original_id": oid1, "build_tip": tip1})
                (self.weekly / "finisher-rotation.jsonl").write_text(
                    json.dumps({"repo": "shop", "primary": str(self.repo), "slug": "acme/shop", "branch": branch,
                                "original_id": oid1, "build_tip": tip1, "pr_ref": "acme/shop#%d" % pr_rep["number"], "landed_head": "5" * 40}) + "\n")
                got = self.read()
                self.assertEqual((got["not_followed"]["count"], got["arms"]["treatment"]["landed"],
                                  [pr["number"] for pr in got["roots"][0]["prs"]]), (0, 1, [pr_rep["number"]]))
        (self.weekly / "finisher-rotation.jsonl").unlink()
        # Finding 5: foreign step named only on a `clean` or `land` trailer blocks single-branch credit.
        for kind in ("clean", "land"):
            with self.subTest(kind=kind):
                self.rows, self.extra, self.pulls = [], [], {}
                self.row("claude/h/other", "control", step=S2)
                self.row(branch, "treatment", step=S1)
                self.merge_pr(branch, head_sha="7" * 40)
                self.trailer(branch, "%s steps=S9 doc=docs/plan.md" % kind)
                self.graph_out({S1}, "a reused branch has no explicit landing link")
        # Finding 9: single_branch_conflict catches branch/work-id/head/PR conflicts even when part_oids is empty.
        self.rows, self.extra, self.pulls = [], [], {}
        self.row("claude/h/other", "control", step=S2)
        self.row(branch, "treatment", step=S1)
        p_s = self.merge_pr(branch, head_sha="8" * 40)
        for bad_row, why in (
                ({"branch": "claude/h/OTHER", "pr_ref": "acme/shop#%d" % p_s["number"], "landed_head": "8" * 40},
                 "a landing link disagrees with its pull request"),
                ({"branch": branch, "pr_ref": "acme/shop#99", "landed_head": "f" * 40},
                 "a landing link's head disagrees with its pull request"),
                ({"branch": branch, "pr_ref": None, "landed_head": "f" * 40},
                 "a landing link's head disagrees with its pull request"),
                ({"branch": branch, "pr_ref": "acme/shop#99", "landed_head": "8" * 40},
                 "a landing link names another pull request")):
            with self.subTest(bad_row=bad_row):
                (self.weekly / "finisher-rotation.jsonl").write_text(
                    json.dumps({"repo": "shop", "primary": str(self.repo), "slug": "acme/shop", **bad_row}) + "\n")
                self.graph_out({S1}, why)
        (self.weekly / "finisher-rotation.jsonl").unlink()
        # Finding 6: pending_reservations text renderer prints `landed (#N)`, never literal `None`.
        self.rows, self.extra, self.pulls = [], [], {}
        self.row("claude/h/a", "treatment", step=S1)
        pr_land = self.merge_pr("claude/h/a")
        self.trailer("claude/h/a-redo", "approach step=%s reviewed=%s arm=treatment gated=no signal=E1 session=s-pend" % (S1, "b" * 40))
        text = self.call()
        self.assertIn("docs/plan.md#S1: claude/h/a, claude/h/a-redo; landed (#%d)" % pr_land["number"], text)
        self.assertNotIn("; None", text)

    def test_s30_unnamed_loops_handover_tip_conflicts_and_malformed_finisher(self):
        oid1, tip1, tip_stamp = "a" * 24, "3" * 40, "7" * 40
        oid2, tip2 = "b" * 24, "4" * 40
        # Finding 5: normal single-PR landing where post-review wrap-up commit advances build_tip passes.
        branch = "claude/h/normal"
        first = self.row(branch, "treatment", step=S1)
        p1 = self.merge_pr(branch, head_sha="1" * 40)
        self.rows.append({"project": "shop", "branch": branch, "session": first["session"], "ended": T0 + 10,
                          "rounds": [{"reviewed": first["reviewed"]}], "original_id": oid1, "build_tip": tip1})
        (self.weekly / "finisher-rotation.jsonl").write_text(
            json.dumps({"repo": "shop", "primary": str(self.repo), "slug": "acme/shop", "branch": branch,
                        "original_id": oid1, "build_tip": tip_stamp, "pr_ref": "acme/shop#%d" % p1["number"], "landed_head": "1" * 40}) + "\n")
        got = self.read()
        self.assertEqual((got["not_followed"]["count"], got["arms"]["treatment"]["landed"]), (0, 1))
        # Finding 6: contradictory finisher row for same (oid1, tip1) under another pr_ref/head excludes root.
        self.rows, self.extra, self.pulls = [], [], {}
        self.row("claude/h/other", "control", step=S2)
        first = self.row(branch, "treatment", step=S1)
        p1 = self.merge_pr(branch, head_sha="1" * 40)
        self.merge_pr(branch, head_sha="2" * 40)
        self.rows.append({"project": "shop", "branch": branch, "session": first["session"], "ended": T0 + 10,
                          "rounds": [{"reviewed": first["reviewed"]}], "original_id": oid1, "build_tip": tip1})
        (self.weekly / "finisher-rotation.jsonl").write_text(
            json.dumps({"repo": "shop", "primary": str(self.repo), "slug": "acme/shop", "branch": branch,
                        "original_id": oid1, "build_tip": tip1, "pr_ref": "acme/shop#%d" % p1["number"], "landed_head": "1" * 40}) + "\n" +
            json.dumps({"repo": "shop", "primary": str(self.repo), "slug": "acme/shop", "branch": branch,
                        "original_id": oid1, "build_tip": tip1, "pr_ref": "acme/shop#99", "landed_head": "9" * 40}) + "\n")
        self.graph_out({S1}, "a landing link names another pull request")
        # Finding 14: malformed non-string original_id / build_tip in finisher-rotation.jsonl fails closed, never crashes.
        (self.weekly / "finisher-rotation.jsonl").write_text(
            json.dumps({"repo": "shop", "primary": str(self.repo), "slug": "acme/shop", "branch": branch,
                        "original_id": ["bad"], "build_tip": tip1, "pr_ref": "acme/shop#%d" % p1["number"], "landed_head": "1" * 40}) + "\n")
        self.graph_out({S1}, "a landing link does not read")
        (self.weekly / "finisher-rotation.jsonl").unlink()
        # Finding 4: unnamed built=- loop of different original_id on reused branch cannot credit PR #2 to unmerged S1.
        self.rows, self.extra, self.pulls = [], [], {}
        self.row("claude/h/other", "control", step=S2)
        first = self.row(branch, "treatment", step=S1)
        self.pulls[branch] = [self.pr(branch, state="closed", merged_at=None)]
        p2 = self.merge_pr(branch, head_sha="2" * 40)
        self.trailer(branch, "round 1 session=unrelated source=build built=- reviewed=" + "c" * 40)
        self.read()
        sha_u = self.git("rev-parse", "refs/build-review/" + branch)
        self.rows.append({"project": "shop", "branch": branch, "session": first["session"], "ended": T0 + 10,
                          "rounds": [{"reviewed": first["reviewed"]}], "original_id": oid1, "build_tip": tip1})
        self.rows.append({"project": "shop", "branch": branch, "session": "unrelated", "ended": T0 + 20,
                          "rounds": [{"trailer": sha_u, "reviewed": "c" * 40}], "original_id": oid2, "build_tip": tip2})
        (self.weekly / "finisher-rotation.jsonl").write_text(
            json.dumps({"repo": "shop", "primary": str(self.repo), "slug": "acme/shop", "branch": branch,
                        "original_id": oid2, "build_tip": tip2, "pr_ref": "acme/shop#%d" % p2["number"], "landed_head": "2" * 40}) + "\n")
        self.graph_out({S1}, "a reused branch has no explicit landing link")
        # Finding 12: unmerged standalone root cannot steal Course step's built=- fix round and merged PR.
        self.rows, self.extra, self.pulls = [], [], {}
        self.row("claude/h/other", "control", step=S2)
        solo_b = "claude/h/shared"
        solo_step = "shop:@" + solo_b
        self.row(solo_b, "treatment", step=solo_step)
        self.pulls[solo_b] = [self.pr(solo_b, state="closed", merged_at=None)]
        p9 = self.merge_pr(solo_b, head_sha="9" * 40)
        self.trailer(solo_b, "round 1 session=s9 source=build built=docs/plan.md:S9 reviewed=" + "d" * 40)
        self.trailer(solo_b, "round 2 session=s9 source=build built=- reviewed=" + "e" * 40)
        self.read()
        sha_fix = self.git("rev-parse", "refs/build-review/" + solo_b)
        self.rows.append({"project": "shop", "branch": solo_b, "session": "s9", "ended": T0 + 20,
                          "rounds": [{"trailer": sha_fix, "reviewed": "e" * 40}], "original_id": oid2, "build_tip": tip2})
        (self.weekly / "finisher-rotation.jsonl").write_text(
            json.dumps({"repo": "shop", "primary": str(self.repo), "slug": "acme/shop", "branch": solo_b,
                        "original_id": oid2, "build_tip": tip2, "pr_ref": "acme/shop#%d" % p9["number"], "landed_head": "9" * 40}) + "\n")
        self.graph_out({solo_step}, "a reused branch has no explicit landing link")
        # Finding 13: multi-step group root keeps its unnamed built=- fix-round loop and lands cleanly.
        self.rows, self.extra, self.pulls = [], [], {}
        grp_b, grp_step = "claude/h/grp", "shop:docs/plan.md#S1,S2"
        g_row = self.row(grp_b, "treatment", step=grp_step)
        p_grp = self.merge_pr(grp_b, head_sha="6" * 40)
        self.trailer(grp_b, "round 2 session=fix source=build built=- reviewed=" + "f" * 40)
        self.read()
        sha_g = self.git("rev-parse", "refs/build-review/" + grp_b)
        self.rows.append({"project": "shop", "branch": grp_b, "session": g_row["session"], "ended": T0 + 10,
                          "rounds": [{"reviewed": g_row["reviewed"]}], "original_id": oid1, "build_tip": tip1})
        self.rows.append({"project": "shop", "branch": grp_b, "session": "fix", "ended": T0 + 20,
                          "rounds": [{"trailer": sha_g, "reviewed": "f" * 40}], "original_id": oid1, "build_tip": tip2})
        (self.weekly / "finisher-rotation.jsonl").write_text(
            json.dumps({"repo": "shop", "primary": str(self.repo), "slug": "acme/shop", "branch": grp_b,
                        "original_id": oid1, "build_tip": tip2, "pr_ref": "acme/shop#%d" % p_grp["number"], "landed_head": "6" * 40}) + "\n")
        got = self.read()
        self.assertEqual((got["not_followed"]["count"], got["roots"][0]["landed"], got["arms"]["treatment"]["prs"]), (0, True, 1))
        # Finding 15: conflicting original_id across branch_work and branch_finishes when part_oids is empty excludes root.
        self.rows, self.extra, self.pulls = [], [], {}
        self.row("claude/h/other", "control", step=S2)
        self.row(branch, "treatment", step=S1)
        p_x = self.merge_pr(branch, head_sha="8" * 40)
        self.rows.append({"project": "shop", "branch": branch, "session": "unlinked", "ended": T0 + 10, "original_id": oid1})
        (self.weekly / "finisher-rotation.jsonl").write_text(
            json.dumps({"repo": "shop", "primary": str(self.repo), "slug": "acme/shop", "branch": branch,
                        "original_id": oid2, "build_tip": tip2, "pr_ref": "acme/shop#%d" % p_x["number"], "landed_head": "8" * 40}) + "\n")
        self.graph_out({S1}, "a reused branch has no explicit landing link")

    def test_s30_fix_round1_disagreeing_trailers_built_dash_and_unsettled_finisher(self):
        oid1, tip1, tip_stamp = "a" * 24, "3" * 40, "7" * 40
        oid2, tip2 = "b" * 24, "4" * 40
        # Findings 1 & 4 (variants 1a/1b/1c + continue-only): foreign S9 loop carrying `redesign-auto` or `continue_trailer`
        # alongside `d["steps"]="steps=S1 doc=docs/plan.md"` never credits S9's PR to unmerged S1 on a reused branch.
        for variant in ("s9_round_redesign", "s9_round_continue", "s9_continue_only", "s9_displaced_pilot"):
            with self.subTest(variant=variant):
                self.rows, self.extra, self.pulls = [], [], {}
                branch = "claude/h/fix1-" + variant
                self.row("claude/h/other", "control", step=S2)
                self.row(branch, "treatment", step=S1)
                self.pulls[branch] = [self.pr(branch, state="closed", merged_at=None)]
                p2 = self.merge_pr(branch, head_sha="2" * 40)
                affected = {S1}
                if variant == "s9_displaced_pilot":
                    s9 = self.row(branch, "treatment", step="shop:docs/plan.md#S9", outcome="replaced", at=T0 + 30)
                    affected.add("shop:docs/plan.md#S9")
                    self.trailer(branch, "redesign-auto session=%s pre=%s pre_added=50" % (s9["session"], s9["reviewed"]))
                    self.read()
                    sha_redo = self.git("rev-parse", "refs/build-review/" + branch)
                    loop = {"project": "shop", "branch": branch, "session": s9["session"], "ended": T0 + 40,
                            "tip": "e" * 40, "rounds": [], "redesigns": [sha_redo],
                            "steps": "steps=S1 doc=docs/plan.md", "original_id": oid2, "build_tip": tip2}
                else:
                    self.trailer(branch, "round 1 session=s9 source=build built=docs/plan.md:S9 reviewed=" + "c" * 40)
                    self.read()
                    sha_r9 = self.git("rev-parse", "refs/build-review/" + branch)
                    if variant == "s9_round_redesign":
                        self.trailer(branch, "redesign-auto session=s9 pre=%s pre_added=50" % ("c" * 40))
                        self.read()
                        sha_extra = self.git("rev-parse", "refs/build-review/" + branch)
                        extra_fields = {"rounds": [{"trailer": sha_r9, "reviewed": "c" * 40}], "redesigns": [sha_extra]}
                    else:
                        self.trailer(branch, "continue session=s9 by=rule hit=%s cap=1 window=5/1" % sha_r9)
                        self.read()
                        sha_extra = self.git("rev-parse", "refs/build-review/" + branch)
                        rnds = [] if variant == "s9_continue_only" else [{"trailer": sha_r9, "reviewed": "c" * 40}]
                        extra_fields = {"rounds": rnds, "continue_trailer": sha_extra}
                    loop = {"project": "shop", "branch": branch, "session": "s9", "ended": T0 + 40,
                            **extra_fields, "steps": "steps=S1 doc=docs/plan.md", "original_id": oid2, "build_tip": tip2}
                self.rows.append(loop)
                (self.weekly / "finisher-rotation.jsonl").write_text(
                    json.dumps({"repo": "shop", "primary": str(self.repo), "slug": "acme/shop", "branch": branch,
                                "original_id": oid2, "build_tip": tip2, "pr_ref": "acme/shop#%d" % p2["number"],
                                "landed_head": "2" * 40}) + "\n")
                self.graph_out(affected, "a reused branch has no explicit landing link")
        # Finding 4 (scenario 2): split root S1 -> S2 sharing a branch; S1 follow-up loop carrying `built=docs/plan.md:S1`,
        # `continue_trailer`, and `d["steps"]="steps=S2 doc=docs/plan.md"` never credits PR #1 to unlanded S2.
        self.rows, self.extra, self.pulls = [], [], {}
        branch = "claude/h/fix1-split"
        self.row("claude/h/other", "control", step="shop:docs/plan.md#S3")
        s1 = self.row(branch, "treatment", step=S1)
        self.split("S1", "S2", branch=branch)
        self.trailer(branch, "round 1 session=s2-act source=build built=docs/plan.md:S2 reviewed=" + "b" * 40)
        self.trailer(branch, "round 2 session=s1-fup source=build built=docs/plan.md:S1 reviewed=" + "c" * 40)
        self.read()
        sha_s1_fup = self.git("rev-parse", "refs/build-review/" + branch)
        self.trailer(branch, "continue session=s1-fup by=rule hit=%s cap=1 window=5/1" % sha_s1_fup)
        self.read()
        sha_cont = self.git("rev-parse", "refs/build-review/" + branch)
        p1 = self.merge_pr(branch, head_sha="1" * 40)
        self.rows.extend([
            {"project": "shop", "branch": branch, "session": s1["session"], "ended": T0 + 10,
             "rounds": [{"reviewed": s1["reviewed"]}], "original_id": oid1, "build_tip": tip1},
            {"project": "shop", "branch": branch, "session": "s1-fup", "ended": T0 + 20,
             "rounds": [{"trailer": sha_s1_fup, "reviewed": "c" * 40}], "continue_trailer": sha_cont,
             "steps": "steps=S2 doc=docs/plan.md", "original_id": oid1, "build_tip": tip1},
        ])
        (self.weekly / "finisher-rotation.jsonl").write_text(
            json.dumps({"repo": "shop", "primary": str(self.repo), "slug": "acme/shop", "branch": branch,
                        "original_id": oid1, "build_tip": tip1, "pr_ref": "acme/shop#%d" % p1["number"],
                        "landed_head": "1" * 40}) + "\n")
        self.graph_out({S1}, "a reused branch has no explicit landing link")
        # Finding 4 (scenario 3): multi-step group S1,S2 on reused branch; S1-only follow-up loop with `redesigns`
        # and same `oid1` never attaches to S2 via `unnamed`.
        self.rows, self.extra, self.pulls = [], [], {}
        branch = "claude/h/fix1-grp"
        grp = "shop:docs/plan.md#S1,S2"
        self.row("claude/h/other", "control", step="shop:docs/plan.md#S3")
        g = self.row(branch, "treatment", step=grp)
        self.pulls[branch] = [self.pr(branch, state="closed", merged_at=None)]
        p2 = self.merge_pr(branch, head_sha="2" * 40)
        self.trailer(branch, "round 1 session=s1-only source=build built=docs/plan.md:S1 reviewed=" + "c" * 40)
        self.read()
        sha_s1_only = self.git("rev-parse", "refs/build-review/" + branch)
        self.trailer(branch, "redesign-auto session=s1-only pre=%s pre_added=50" % ("c" * 40))
        self.read()
        sha_redo = self.git("rev-parse", "refs/build-review/" + branch)
        self.rows.extend([
            {"project": "shop", "branch": branch, "session": g["session"], "ended": T0 + 10,
             "rounds": [{"reviewed": g["reviewed"]}], "original_id": oid1, "build_tip": tip1},
            {"project": "shop", "branch": branch, "session": "s1-only", "ended": T0 + 20,
             "rounds": [{"trailer": sha_s1_only, "reviewed": "c" * 40}], "redesigns": [sha_redo],
             "original_id": oid1, "build_tip": tip2},
        ])
        (self.weekly / "finisher-rotation.jsonl").write_text(
            json.dumps({"repo": "shop", "primary": str(self.repo), "slug": "acme/shop", "branch": branch,
                        "original_id": oid1, "build_tip": tip2, "pr_ref": "acme/shop#%d" % p2["number"],
                        "landed_head": "2" * 40}) + "\n")
        self.graph_out({grp}, "a reused branch has no explicit landing link")
        # Findings 2 & 5: unrelated standalone `built=-` loop (`oid2 != oid1`) with `steps=S1 doc=docs/plan.md`
        # never steals reused-branch PR credit, both without and with foreign S9 on the branch.
        for with_s9 in (False, True):
            with self.subTest(with_s9=with_s9):
                self.rows, self.extra, self.pulls = [], [], {}
                branch = "claude/h/fix1-dash-" + ("s9" if with_s9 else "solo")
                self.row("claude/h/other", "control", step=S2)
                first = self.row(branch, "treatment", step=S1)
                self.pulls[branch] = [self.pr(branch, state="closed", merged_at=None)]
                p2 = self.merge_pr(branch, head_sha="2" * 40)
                if with_s9:
                    self.trailer(branch, "round 1 session=s9 source=build built=docs/plan.md:S9 reviewed=" + "e" * 40)
                self.trailer(branch, "round 1 session=standalone source=build built=- steps=S1 doc=docs/plan.md reviewed=" + "c" * 40)
                self.read()
                sha_dash = self.git("rev-parse", "refs/build-review/" + branch)
                self.trailer(branch, "continue session=standalone by=rule hit=%s cap=1 window=5/1" % sha_dash)
                self.read()
                sha_dash_cont = self.git("rev-parse", "refs/build-review/" + branch)
                self.rows.extend([
                    {"project": "shop", "branch": branch, "session": first["session"], "ended": T0 + 10,
                     "rounds": [{"reviewed": first["reviewed"]}], "original_id": oid1, "build_tip": tip1},
                    {"project": "shop", "branch": branch, "session": "standalone", "ended": T0 + 20,
                     "rounds": [{"trailer": sha_dash, "reviewed": "c" * 40}], "continue_trailer": sha_dash_cont,
                     "steps": "steps=S1 doc=docs/plan.md", "original_id": oid2, "build_tip": tip2},
                ])
                (self.weekly / "finisher-rotation.jsonl").write_text(
                    json.dumps({"repo": "shop", "primary": str(self.repo), "slug": "acme/shop", "branch": branch,
                                "original_id": oid2, "build_tip": tip2, "pr_ref": "acme/shop#%d" % p2["number"],
                                "landed_head": "2" * 40}) + "\n")
                self.graph_out({S1}, "a reused branch has no explicit landing link")
        # Findings 3 & 6: unsettled `finisher-rotation` row (`landed_head=None`) naming another PR fails closed
        # even when `part_oids` is non-empty and `build_tip` moved or `original_id` is None.
        for fin_row in (
                {"original_id": oid1, "build_tip": tip_stamp, "pr_ref": "acme/shop#99", "landed_head": None},
                {"original_id": None, "build_tip": tip1, "pr_ref": "acme/shop#99", "landed_head": None}):
            with self.subTest(fin_row=fin_row):
                self.rows, self.extra, self.pulls = [], [], {}
                branch = "claude/h/fix1-unsettled"
                self.row("claude/h/other", "control", step=S2)
                first = self.row(branch, "treatment", step=S1)
                self.merge_pr(branch, head_sha="1" * 40)
                self.rows.append({"project": "shop", "branch": branch, "session": first["session"], "ended": T0 + 10,
                                  "rounds": [{"reviewed": first["reviewed"]}], "original_id": oid1, "build_tip": tip1})
                (self.weekly / "finisher-rotation.jsonl").write_text(
                    json.dumps({"repo": "shop", "primary": str(self.repo), "slug": "acme/shop",
                                "branch": branch, **fin_row}) + "\n")
                self.graph_out({S1}, "a landing link names another pull request")
        (self.weekly / "finisher-rotation.jsonl").unlink()

    def _loop(self, branch, session, rounds, *, ended=T0 + 20, outcome="clean", started=T0, **more):
        return {"project": "shop", "branch": branch, "session": session, "phase": "build",
                "started": started, "ended": ended, "outcome": outcome, "rounds": rounds, **more}

    def test_s31_control_contrast_fast_troubles_and_g2(self):
        # Fast PATCH, fast REDESIGN_IN_PLACE, fast SPLIT_AND_REDO, cap, divergence, split, D11-B rule continue
        # (both continued_by=rule and trailer-only), owner continue, overlapping trouble union, open, missing_build, pending.
        def add_ctrl(idx, verdict, outcome_loop="clean", *, land=True, found=2, extra_loop=None, with_loop=True, **row_kw):
            b, step = "claude/h/c%d" % idx, "shop:docs/plan.md#S%d" % idx
            r = self.row(b, "control", step=step, verdict=verdict, outcome="withheld", **row_kw)
            if land:
                self.merge_pr(b)
            if with_loop:
                self.trailer(b, "round 1 session=%s source=build built=docs/plan.md:S%d reviewed=%s" % (r["session"], idx, r["reviewed"]))
                self.read()
                tsha = self.git("rev-parse", "refs/build-review/" + b)
                lp = self._loop(b, r["session"], [{"round": 1, "trailer": tsha, "reviewed": r["reviewed"], "found": found}],
                                outcome=outcome_loop, **(extra_loop or {}))
                self.rows.append(lp)
                return r, tsha
            return r, None

        add_ctrl(1, "PATCH", "clean", found=3)                                                  # fast PATCH
        add_ctrl(2, "REDESIGN_IN_PLACE", "clean", found=4)                                      # fast REDESIGN_IN_PLACE
        add_ctrl(3, "SPLIT_AND_REDO", "clean", found=5)                                         # fast SPLIT_AND_REDO
        add_ctrl(4, "REDESIGN_IN_PLACE", "cap", land=False, found=6)                            # cap (open -> stuck, scored)
        add_ctrl(5, "REDESIGN_IN_PLACE", "diverging", land=False, found=5)                      # divergence
        r6, t6 = add_ctrl(6, "SPLIT_AND_REDO", "land-split", land=True, found=7)                # split (with trailer)
        self.split("S6", "S19", branch="claude/h/c6")
        self.read()
        sp6 = self.git("rev-parse", "refs/build-review/claude/h/c6")
        self.rows[-1]["split"] = {"trailer": sp6, "doc": "docs/plan.md", "from": ["S6"], "step": "S19"}
        self.merge_pr("claude/h/c6-rest")
        self.trailer("claude/h/c6-rest", "round 1 session=s-rest source=build built=docs/plan.md:S19 reviewed=" + "9" * 40)
        self.rows.append(self._loop("claude/h/c6-rest", "s-rest", [{"round": 1, "reviewed": "9" * 40, "found": 1}],
                                    steps="doc=docs/plan.md steps=S19"))
        add_ctrl(7, "REDESIGN_IN_PLACE", "clean", found=3, extra_loop={"continued": T0 + 10, "continued_by": "rule"})
        _, t8 = add_ctrl(8, "REDESIGN_IN_PLACE", "clean", found=2)                              # rule continue by trailer alone
        self.trailer("claude/h/c8", "continue session=s-claude/h/c8 by=rule hit=%s cap=1 window=2/1" % t8)
        add_ctrl(9, "PATCH", "clean", found=2, extra_loop={"continued": T0 + 10, "continued_by": "s-owner"})
        # Overlapping trouble flags on one root (cap + divergence + rule_continue + owner_continue): union counts once!
        r10, t10 = add_ctrl(10, "REDESIGN_IN_PLACE", "cap", found=4,
                            extra_loop={"continued": T0 + 10, "continued_by": "s-owner"})
        self.trailer("claude/h/c10", "continue session=%s by=rule hit=%s cap=1 window=4/1" % (r10["session"], t10))
        self.rows[-1]["rounds"][0]["diverge"] = {"mode": "arm", "road": "ask", "rules": ["A"]}
        add_ctrl(11, "REDESIGN_IN_PLACE", "clean", land=False, found=1)                         # still open, no trouble
        add_ctrl(12, "REDESIGN_IN_PLACE", with_loop=False, land=True)                           # landed, missing build -> not fast
        add_ctrl(13, "PATCH", "clean", land=False, extra_loop={"ended": None})                  # pending loop -> no final count

        got = self.read()
        self.assertEqual(got["not_followed"]["count"], 0)
        by_step = {r["step"]: r for r in got["roots"]}
        self.assertTrue(by_step["shop:docs/plan.md#S1"]["fast"])
        self.assertTrue(by_step["shop:docs/plan.md#S2"]["fast"])
        self.assertTrue(by_step["shop:docs/plan.md#S3"]["fast"])
        self.assertEqual(by_step["shop:docs/plan.md#S10"]["troubles"], ["cap", "divergence", "rule_continue", "owner_continue"])
        self.assertEqual((by_step["shop:docs/plan.md#S12"]["build_complete"], by_step["shop:docs/plan.md#S12"]["fast"],
                          by_step["shop:docs/plan.md#S12"]["rounds"]), (False, False, None))
        self.assertEqual((by_step["shop:docs/plan.md#S13"]["pending_loops"], by_step["shop:docs/plan.md#S13"]["rounds"],
                          by_step["shop:docs/plan.md#S13"]["found"], by_step["shop:docs/plan.md#S13"]["build_complete"]), (1, None, None, False))
        # S6 + S19 split root: counts rounds & findings across both parts (7 + 1 = 8, 2 rounds)
        self.assertEqual((by_step["shop:docs/plan.md#S6"]["rounds"], by_step["shop:docs/plan.md#S6"]["found"]), (2, 8))
        bins = got["contrast"]["bins"]
        self.assertEqual((bins["PATCH"]["roots"], bins["PATCH"]["fast"], bins["PATCH"]["owner_continue"],
                          bins["PATCH"]["stuck"], bins["PATCH"]["open"], bins["PATCH"]["scored"]), (3, 1, 1, 1, 1, 2))
        self.assertEqual((bins["REDESIGN_IN_PLACE"]["roots"], bins["REDESIGN_IN_PLACE"]["fast"], bins["REDESIGN_IN_PLACE"]["cap"],
                          bins["REDESIGN_IN_PLACE"]["divergence"], bins["REDESIGN_IN_PLACE"]["rule_continue"],
                          bins["REDESIGN_IN_PLACE"]["owner_continue"], bins["REDESIGN_IN_PLACE"]["stuck"],
                          bins["REDESIGN_IN_PLACE"]["open"], bins["REDESIGN_IN_PLACE"]["missing_build"],
                          bins["REDESIGN_IN_PLACE"]["scored"]), (8, 1, 2, 2, 3, 1, 5, 1, 1, 6))
        self.assertEqual((bins["SPLIT_AND_REDO"]["roots"], bins["SPLIT_AND_REDO"]["fast"], bins["SPLIT_AND_REDO"]["split"],
                          bins["SPLIT_AND_REDO"]["stuck"], bins["SPLIT_AND_REDO"]["scored"]), (2, 1, 1, 1, 2))
        # G2: 2 fast redesign controls over 8 scored redesign controls -> 20 > 8 -> exceeds 1/10.
        self.assertEqual(got["contrast"]["redesign_g2"],
                         {"fast": 2, "scored": 8, "target": "1/10", "exceeds": True, "verdict": "exceeds"})
        text = self.call()
        self.assertIn("the judge's first ruling on controls, and what became of them:", text)
        self.assertIn("G2 fast redesign controls: 2/8 (25%) — target <= 1/10 (exceeds)", text)
        self.assertNotIn("build rounds and findings", got["unavailable"])
        # Direct unit check of G2 boundary: 0/0 unknown, 1/10 within (10 == 10), 1/9 exceeds (10 > 9).
        arm = br.arm_scores()
        def mk_ctrl(v, fast, stuck):
            return {"arm": "control", "first_verdict": v, "troubles": ["cap"] if stuck else [],
                    "stuck": stuck, "fast": fast, "landed": fast, "build_complete": True}
        self.assertEqual(arm.contrast_of([])["redesign_g2"]["verdict"], "unknown")
        self.assertEqual(arm.contrast_of([mk_ctrl("REDESIGN_IN_PLACE", True, False)] +
                                         [mk_ctrl("REDESIGN_IN_PLACE", False, True)] * 9)["redesign_g2"]["verdict"], "within")
        self.assertEqual(arm.contrast_of([mk_ctrl("SPLIT_AND_REDO", True, False)] +
                                         [mk_ctrl("REDESIGN_IN_PLACE", False, True)] * 8)["redesign_g2"]["verdict"], "exceeds")

    def test_s31_invalid_and_lost_first_decisions_and_f8_f18(self):
        # Verify build-review's APPROACH_VERDICTS matches vendorredesign.VERDICTS.
        vr_text = (ROOT / "modules/wharf-runs/bin/vendorredesign.py").read_text()
        self.assertIn('VERDICTS = ("PATCH", "REDESIGN_IN_PLACE", "SPLIT_AND_REDO")', vr_text)
        self.assertEqual(br.APPROACH_VERDICTS, ("PATCH", "REDESIGN_IN_PLACE", "SPLIT_AND_REDO"))
        # 1. Invalid first ruling (valid=False) stays in invalid bin even after a valid retry.
        r1a = self.row("claude/h/inv1", "control", at=T0, step=S1, verdict="PATCH", outcome="patched")
        r1a["valid"] = False
        r1b = self.row("claude/h/inv2", "control", at=T0 + 60, step=S1, verdict="REDESIGN_IN_PLACE", outcome="withheld")
        self.merge_pr("claude/h/inv2")
        self.rows.extend([
            self._loop("claude/h/inv1", r1a["session"], [{"round": 1, "reviewed": r1a["reviewed"], "found": 3}], outcome="held"),
            self._loop("claude/h/inv2", r1b["session"], [{"round": 1, "reviewed": r1b["reviewed"], "found": 0}], outcome="clean"),
        ])
        # 2. Lost first ruling (verdict=None) stays in lost bin even after a valid retry.
        r2a = self.row("claude/h/lost1", "control", at=T0, step=S2, verdict=None, outcome="lost")
        r2b = self.row("claude/h/lost2", "control", at=T0 + 60, step=S2, verdict="PATCH", outcome="patched")
        self.merge_pr("claude/h/lost2")
        self.rows.extend([
            self._loop("claude/h/lost1", r2a["session"], [{"round": 1, "reviewed": r2a["reviewed"], "found": 4}], outcome="cap"),
            self._loop("claude/h/lost2", r2b["session"], [{"round": 1, "reviewed": r2b["reviewed"], "found": 0}], outcome="clean"),
        ])
        # 3. Earlier reservation with no row in pending_reservations + ruled retry -> binned as lost (S29 carry note).
        s3 = "shop:docs/plan.md#S3"
        self.trailer("claude/h/earl0", "approach step=%s reviewed=%s arm=control gated=no signal=E1 session=s-e0" % (s3, "a" * 40), at=T0 - 60)
        r3 = self.row("claude/h/earl1", "control", at=T0, step=s3, verdict="PATCH", outcome="patched")
        self.merge_pr("claude/h/earl1")
        self.rows.append(self._loop("claude/h/earl1", r3["session"], [{"round": 1, "reviewed": r3["reviewed"], "found": 1}], outcome="clean"))
        got = self.read()
        self.assertEqual(got["not_followed"]["count"], 0)
        bins = got["contrast"]["bins"]
        self.assertEqual((bins["invalid"]["roots"], bins["invalid"]["fast"]), (1, 1))
        self.assertEqual((bins["lost"]["roots"], bins["lost"]["cap"], bins["lost"]["stuck"], bins["lost"]["fast"],
                          bins["lost"]["missing_build"]), (2, 1, 1, 0, 1))   # S3's lost attempt left no evidence: never fast
        self.assertEqual((bins["PATCH"]["roots"], bins["REDESIGN_IN_PLACE"]["roots"]), (0, 0))
        # 4. Unknown verdict word (outside vendorredesign.VERDICTS) excludes root (S28 carry note).
        self.rows, self.extra, self.pulls = [], [], {}
        self.row("claude/h/ok", "control", step=S2, verdict="PATCH", outcome="patched")
        self.row("claude/h/badv", "control", step=S1, verdict="PATCH", outcome="patched")["verdict"] = "REWRITE"
        self.left_out(S1, "a decision's verdict does not read", arm="control")
        # 5. Unordered tied first assignments with differing rulings exclude root (S29 carry note).
        self.rows, self.extra, self.pulls = [], [], {}
        self.row("claude/h/ok", "control", step=S2, verdict="PATCH", outcome="patched")
        self.row("claude/h/tie1", "control", at=T0, step=S1, verdict="PATCH", outcome="patched")
        self.row("claude/h/tie2", "control", at=T0, step=S1, verdict="REDESIGN_IN_PLACE", outcome="withheld")
        self.left_out(S1, "conflicting first assignments without an order", arm="control")
        # ... and a treatment root stays: its ruling enters no contrast.
        self.rows, self.extra, self.pulls = [], [], {}
        for branch, verdict in (("claude/h/tie3", "REDESIGN_IN_PLACE"), ("claude/h/tie4", "SPLIT_AND_REDO")):
            self.row(branch, "treatment", at=T0, step=S1, verdict=verdict)
        got = self.read()
        self.assertEqual((got["not_followed"]["count"], got["arms"]["treatment"]["roots"]), (0, 1))
        # 6. F8: unread control with cap trouble contributes nothing to contrast table (common partition).
        self.rows, self.extra, self.pulls = [], [], {}
        ok_r = self.row("claude/h/ok", "control", step=S2, verdict="PATCH", outcome="patched")
        self.merge_pr("claude/h/ok")
        self.rows.append(self._loop("claude/h/ok", ok_r["session"], [{"round": 1, "reviewed": ok_r["reviewed"], "found": 1}], outcome="clean"))
        bad_r = self.row("claude/h/f8", "control", step=S1, verdict="REDESIGN_IN_PLACE", outcome="withheld")
        self.pulls["claude/h/f8"] = (500, None)
        self.rows.append({**self._loop("claude/h/f8", bad_r["session"], [{"round": 1, "reviewed": bad_r["reviewed"], "found": 5}], outcome="cap"), "step": S1})
        self.graph_out({S1}, "a branch's pull requests do not read")
        # 7. F18: superseded control with clean loop and merge is excluded, never fast and never in contrast.
        self.rows, self.extra, self.pulls = [], [], {}
        ok_r = self.row("claude/h/ok", "control", step=S2, verdict="PATCH", outcome="patched")
        self.merge_pr("claude/h/ok")
        self.rows.append(self._loop("claude/h/ok", ok_r["session"], [{"round": 1, "reviewed": ok_r["reviewed"], "found": 1}], outcome="clean"))
        sup_r = self.row("claude/h/f18", "control", step=S1, verdict="REDESIGN_IN_PLACE", outcome="withheld")
        self.merge_pr("claude/h/f18")
        self.status("S1", "superseded — split by hand")
        self.rows.append({**self._loop("claude/h/f18", sup_r["session"], [{"round": 1, "reviewed": sup_r["reviewed"], "found": 2}], outcome="clean"), "step": S1})
        self.graph_out({S1}, "a required member is superseded")

    def test_s31_pilot_present_or_displaced_and_malformed_pilot(self):
        # Case 2a: displaced pilot on a replaced row -> +1 round, +pilot.at_bar found, labelled lower bound.
        b1 = "claude/h/disp"
        r1 = self.row(b1, "treatment", step=S1, outcome="replaced")
        r1["pilot"] = {"code": 120, "support": 30, "at_bar": 7}
        self.merge_pr(b1)
        self.trailer(b1, "redesign-auto session=%s pre=%s pre_added=120" % (r1["session"], r1["reviewed"]))
        self.read()
        redo_sha = self.git("rev-parse", "refs/build-review/" + b1)
        self.rows.append(self._loop(b1, r1["session"], [{"round": 1, "reviewed": "d" * 40, "found": 1}],
                                    outcome="clean", redesigns=[redo_sha]))
        # Case 2b: pilot review STILL survives in rounds -> counted once (NOT +1 round, NOT +pilot.at_bar, not lower bound).
        b2 = "claude/h/pres"
        r2 = self.row(b2, "treatment", step=S2, outcome="replaced")
        r2["pilot"] = {"code": 100, "support": 20, "at_bar": 7}
        self.merge_pr(b2)
        self.rows.append(self._loop(b2, r2["session"], [
            {"round": 1, "reviewed": r2["reviewed"], "found": 9},
            {"round": 2, "reviewed": "e" * 40, "found": 0},
        ], outcome="clean"))
        got = self.read()
        self.assertEqual(got["not_followed"]["count"], 0)
        by_step = {r["step"]: r for r in got["roots"]}
        self.assertEqual((by_step[S1]["rounds"], by_step[S1]["found"], by_step[S1]["found_lower_bound"], by_step[S1]["fast"]),
                         (2, 8, True, True))
        self.assertEqual((by_step[S2]["rounds"], by_step[S2]["found"], by_step[S2]["found_lower_bound"], by_step[S2]["fast"]),
                         (2, 9, False, True))
        self.assertEqual((got["arms"]["treatment"]["rounds"], got["arms"]["treatment"]["found"],
                          got["arms"]["treatment"]["found_lower_bound"]), (4, 17, 1))
        text = self.call()
        self.assertIn("(>= lower bound from pilot.at_bar)", text)
        # Malformed pilot excludes the root.
        for bad_pilot in ("bad", {"at_bar": -1}, {"at_bar": True}):
            with self.subTest(bad_pilot=bad_pilot):
                self.rows, self.extra, self.pulls = [], [], {}
                self.row("claude/h/ok", "control", step=S2)
                self.row("claude/h/bp", "treatment", step=S1)["pilot"] = bad_pilot
                self.left_out(S1, "a decision's pilot does not read", arm="treatment")

    def test_s31_reopened_logs_two_steps_one_session_and_case9(self):
        # 1. Reopened log deduplicated by canonical round trailer (including replay alias), retaining prior cap & owner_continue.
        b1 = "claude/h/reopen"
        r1 = self.row(b1, "control", step=S1, verdict="PATCH", outcome="patched")
        self.merge_pr(b1)
        self.trailer(b1, "round 1 session=%s source=build built=docs/plan.md:S1 reviewed=%s" % (r1["session"], r1["reviewed"]))
        self.read()
        t1 = self.git("rev-parse", "refs/build-review/" + b1)
        self.trailer(b1, "round 1 session=%s source=build built=docs/plan.md:S1 reviewed=%s\nReplayed-From: %s" % (r1["session"], r1["reviewed"], t1),
                     namespace="build-review-origin")
        self.read()
        t1_replay = self.git("rev-parse", "refs/build-review-origin/" + b1)
        self.trailer(b1, "round 2 session=%s source=build built=docs/plan.md:S1 reviewed=%s" % (r1["session"], "b" * 40))
        self.read()
        t2 = self.git("rev-parse", "refs/build-review/" + b1)
        prefix_loop = self._loop(b1, r1["session"], [{"round": 1, "trailer": t1, "reviewed": r1["reviewed"], "found": 3}],
                                 ended=T0 + 10, outcome="cap")
        full_loop = self._loop(b1, r1["session"], [
            {"round": 1, "trailer": t1_replay, "reviewed": r1["reviewed"], "found": 3},
            {"round": 2, "trailer": t2, "reviewed": "b" * 40, "found": 1},
        ], ended=T0 + 50, outcome="clean", continued=T0 + 10, continued_by="s-owner")
        for pair in ([prefix_loop, full_loop], [full_loop, prefix_loop]):
            got = self.read(rows=[r1, *pair])
            root = got["roots"][0]
            self.assertEqual((got["not_followed"]["count"], root["build_loops"], root["rounds"], root["found"],
                              root["troubles"], root["fast"]), (0, 1, 2, 4, ["cap", "owner_continue"], False))
        # Conflicting reopened logs (same round trailer with different found) exclude the root.
        bad_full = self._loop(b1, r1["session"], [
            {"round": 1, "trailer": t1_replay, "reviewed": r1["reviewed"], "found": 9},
            {"round": 2, "trailer": t2, "reviewed": "b" * 40, "found": 1},
        ], ended=T0 + 50, outcome="clean")
        self.rows = [self.row("claude/h/other", "control", step="shop:docs/plan.md#S9"), r1,
                     {**prefix_loop, "step": S1}, {**bad_full, "step": S1}]
        self.graph_out({S1}, "conflicting reopened loop logs")
        # 2. Two steps in one session + Case 9 (delayed row settled after merge, straddling another loop of same session).
        self.rows, self.extra, self.pulls = [], [], {}
        sess = "shared-session-1"
        c1 = self.row("claude/h/s1", "control", at=T0 + 3 * DAY, step=S1, session=sess, verdict="PATCH", outcome="patched")
        c2 = self.row("claude/h/s2", "control", at=T0 + DAY, step=S2, session=sess, verdict="REDESIGN_IN_PLACE", outcome="withheld")
        # Reservation on ref happened at T0, merge at T0 + DAY, row settled late at T0 + 3*DAY (reversed clock vs merge).
        self.reserved[c1["reservation"]] = (self.reserved[c1["reservation"]][0], T0)
        self.merge_pr("claude/h/s1", merged_at="2026-12-24T10:00:00Z")
        self.merge_pr("claude/h/s2", merged_at="2026-12-25T10:00:00Z")
        self.trailer("claude/h/s1", "round 1 session=%s source=build built=docs/plan.md:S1 reviewed=%s" % (sess, c1["reviewed"]), at=T0)
        self.trailer("claude/h/s2", "round 1 session=%s source=build built=docs/plan.md:S2 reviewed=%s" % (sess, c2["reviewed"]), at=T0 + 2 * DAY)
        self.read()
        ts1 = self.git("rev-parse", "refs/build-review/claude/h/s1")
        ts2 = self.git("rev-parse", "refs/build-review/claude/h/s2")
        self.rows.extend([
            self._loop("claude/h/s1", sess, [{"round": 1, "trailer": ts1, "reviewed": c1["reviewed"], "found": 2}],
                       started=T0 - 10, ended=T0 + 20, outcome="clean"),
            self._loop("claude/h/s2", sess, [
                {"round": 1, "trailer": ts2, "reviewed": c2["reviewed"], "found": 5},
                {"round": 2, "reviewed": "c" * 40, "found": 1},
            ], started=T0 + 2 * DAY - 10, ended=T0 + 2 * DAY + 30, outcome="cap"),
        ])
        got = self.read()
        self.assertEqual(got["not_followed"]["count"], 0)
        by_step = {r["step"]: r for r in got["roots"]}
        self.assertEqual((by_step[S1]["rounds"], by_step[S1]["found"], by_step[S1]["fast"]), (1, 2, True))
        self.assertEqual((by_step[S2]["rounds"], by_step[S2]["found"], by_step[S2]["troubles"]), (2, 6, ["cap"]))

    def test_s31_unnamed_loops_f4_f5_f7_case1_case10_fix_link_and_split_ref(self):
        # Case 1: standalone branch passes through clean, cap, clean with no named step (built=- included);
        # a loop naming a Course step stays out and is counted in other_step_loops.
        solo_b = "claude/h/solo"
        solo_step = "shop:@" + solo_b
        rs = self.row(solo_b, "control", step=solo_step, verdict="PATCH", outcome="patched")
        self.trailer(solo_b, "round 1 session=fix1 source=build built=- reviewed=" + "1" * 40)
        self.read()
        t_dash = self.git("rev-parse", "refs/build-review/" + solo_b)
        self.rows.extend([
            self._loop(solo_b, rs["session"], [{"round": 1, "reviewed": rs["reviewed"], "found": 2}], ended=T0 + 10, outcome="clean"),
            self._loop(solo_b, "fix1", [{"round": 1, "trailer": t_dash, "reviewed": "1" * 40, "found": 3}], ended=T0 + 20, outcome="cap"),
            self._loop(solo_b, "fix2", [{"round": 1, "reviewed": "2" * 40, "found": 0}], ended=T0 + 30, outcome="clean"),
            self._loop(solo_b, "course", [{"round": 1, "reviewed": "3" * 40, "found": 9}],
                       ended=T0 + 40, outcome="clean", steps="doc=docs/plan.md steps=S9"),
        ])
        got = self.read()
        self.assertEqual(got["not_followed"]["count"], 0)
        r_solo = got["roots"][0]
        self.assertEqual((r_solo["build_loops"], r_solo["rounds"], r_solo["found"], r_solo["troubles"], r_solo["other_step_loops"]),
                         (3, 3, 5, ["cap"], 1))
        self.assertIn("1 other-step loop(s) left out", self.call())
        # F4 + F7: Course root with earlier loops before reservation (reviewed, fixed-at-cap) and a built=- fix round on its sole branch.
        self.rows, self.extra, self.pulls = [], [], {}
        b_f4 = "claude/h/f4f7"
        rf4 = self.row(b_f4, "control", at=T0, step=S1, verdict="PATCH", outcome="patched")
        self.merge_pr(b_f4)
        self.trailer(b_f4, "round 1 session=early1 source=build built=docs/plan.md:S1 reviewed=" + "4" * 40, at=T0 - 7200)
        self.read()
        t_e1 = self.git("rev-parse", "refs/build-review/" + b_f4)
        self.trailer(b_f4, "round 1 session=f4fix source=build built=- reviewed=" + "5" * 40, at=T0 + 30)
        self.read()
        t_f4 = self.git("rev-parse", "refs/build-review/" + b_f4)
        self.rows.extend([
            self._loop(b_f4, "early1", [{"round": 1, "trailer": t_e1, "reviewed": "4" * 40, "found": 2}],
                       started=T0 - 7300, ended=T0 - 7200, outcome="reviewed"),
            self._loop(b_f4, "early2", [{"round": 1, "reviewed": "6" * 40, "found": 1}],
                       started=T0 - 3700, ended=T0 - 3600, outcome="fixed-at-cap", steps="doc=docs/plan.md steps=S1"),
            self._loop(b_f4, rf4["session"], [{"round": 1, "reviewed": rf4["reviewed"], "found": 3}],
                       started=T0 - 10, ended=T0 + 10, outcome="clean"),
            self._loop(b_f4, "f4fix", [{"round": 1, "trailer": t_f4, "reviewed": "5" * 40, "found": 0}],
                       started=T0 + 20, ended=T0 + 40, outcome="clean"),
        ])
        got = self.read()
        self.assertEqual(got["not_followed"]["count"], 0)
        r_f4 = got["roots"][0]
        self.assertEqual((r_f4["build_loops"], r_f4["rounds"], r_f4["found"], r_f4["troubles"], r_f4["fast"]),
                         (4, 4, 6, [], True))
        # F5: reserving loop left no line, only another step S9's loop on branch -> S9 never charged; S1 missing build evidence.
        self.rows, self.extra, self.pulls = [], [], {}
        b_f5 = "claude/h/f5"
        self.row(b_f5, "control", step=S1, verdict="PATCH", outcome="patched")
        self.rows.append(self._loop(b_f5, "s9-sess", [{"round": 1, "reviewed": "7" * 40, "found": 8}],
                                    outcome="cap", steps="doc=docs/plan.md steps=S9"))
        got = self.read()
        r_f5 = got["roots"][0]
        self.assertEqual((got["not_followed"]["count"], r_f5["build_loops"], r_f5["build_complete"], r_f5["rounds"], r_f5["stuck"],
                          r_f5["other_step_loops"]), (0, 0, False, None, False, 1))
        # Case 10: capped rest, anonymous fix (built=-) and later step S9 share a branch -> excluded as unnamed loop without unique owner.
        self.rows, self.extra, self.pulls = [], [], {}
        b_c10 = "claude/h/c10"
        self.row("claude/h/ok", "control", step=S2)
        rc10 = self.row(b_c10, "control", step=S1)
        self.trailer(b_c10, "round 1 session=s9 source=build built=docs/plan.md:S9 reviewed=" + "8" * 40)
        self.rows.extend([
            self._loop(b_c10, rc10["session"], [{"round": 1, "reviewed": rc10["reviewed"], "found": 4}], outcome="cap"),
            self._loop(b_c10, "anon-fix", [{"round": 1, "reviewed": "9" * 40, "found": 1}], outcome="clean"),
        ])
        self.graph_out({S1}, "an unnamed build loop has no unique owner")
        # fix-link: linking the anonymous fix round via exact (fix_kind, fix_blob) resolves it cleanly even with S9 on the branch!
        blob = "a" * 40
        oid = "b" * 24
        self.rows = [rc10]
        self.row("claude/h/ok2", "control", step=S2)
        self.rows.extend([
            self._loop(b_c10, rc10["session"], [{"round": 1, "reviewed": rc10["reviewed"], "found": 4}],
                       outcome="cap", original_id=oid),
            {"kind": "fix-link", "project": "shop", "branch": b_c10, "session": rc10["session"], "started": T0,
             "original_id": oid, "relation": "retry", "fix_kind": "build", "fix_blob": blob, "at": T0 + 25},
            self._loop(b_c10, "anon-fix", [{"round": 1, "reviewed": "9" * 40, "found": 1}],
                       outcome="clean", original_id=oid, fix_kind="build", fix_blob=blob),
        ])
        got = self.read()
        by_step = {r["step"]: r for r in got["roots"]}
        self.assertEqual((got["not_followed"]["count"], by_step[S1]["build_loops"], by_step[S1]["rounds"], by_step[S1]["found"]),
                         (0, 2, 2, 5))
        # split_ref check: exact match passes (plain doc#step and hashed doc:<24hex>#step); mismatch excludes root.
        self.rows, self.extra, self.pulls = [], [], {}
        b_sp = "claude/h/spref"
        rsp = self.row(b_sp, "treatment", step=S1, outcome="split")
        self.split("S1", "S2", branch=b_sp)
        self.read()
        sp_sha = self.git("rev-parse", "refs/build-review/" + b_sp)
        sp_loop = self._loop(b_sp, rsp["session"], [{"round": 1, "reviewed": rsp["reviewed"], "found": 4}],
                             outcome="land-split", split={"trailer": sp_sha, "doc": "docs/plan.md", "from": ["S1"], "step": "S2"},
                             split_ref="docs/plan.md#S2")
        self.rows.append(sp_loop)
        self.assertEqual(self.read()["not_followed"]["count"], 0)
        # Hashed split_ref for doc with spaces ("docs/a b.md").
        self.rows, self.extra, self.pulls = [], [], {}
        b_sp2 = "claude/h/spref2"
        s_space = "shop:docs/a%20b.md#S1"
        rsp2 = self.row(b_sp2, "treatment", step=s_space, outcome="split")
        self.split("S1", "S2", doc="docs/a b.md", branch=b_sp2)
        self.read()
        sp2_sha = self.git("rev-parse", "refs/build-review/" + b_sp2)
        hashed = br.arm_scores().expected_split_ref("docs/a%20b.md", "S2")
        self.assertTrue(hashed.startswith("doc:") and hashed.endswith("#S2"))
        self.rows.append(self._loop(b_sp2, rsp2["session"], [{"round": 1, "reviewed": rsp2["reviewed"], "found": 2}],
                                    outcome="land-split", split={"trailer": sp2_sha, "doc": "docs/a b.md", "from": ["S1"], "step": "S2"},
                                    split_ref=hashed))
        self.assertEqual(self.read()["not_followed"]["count"], 0)
        # Mismatched split_ref excludes only that family.
        self.rows.append(self.row("claude/h/other", "control", step="shop:docs/plan.md#S9"))
        self.rows[1]["split_ref"] = "docs/plan.md#S9"
        self.rows[1]["step"] = s_space
        self.graph_out({s_space}, "a reported split's split_ref disagrees with its trailer")
        # Target disagreement between round trailer and loop steps excludes root.
        self.rows, self.extra, self.pulls = [], [], {}
        b_dis = "claude/h/dis"
        self.row("claude/h/other", "control", step=S2)
        r_dis = self.row(b_dis, "control", step=S1)
        self.trailer(b_dis, "round 1 session=%s source=build built=docs/plan.md:S1 reviewed=%s" % (r_dis["session"], r_dis["reviewed"]))
        self.read()
        t_dis = self.git("rev-parse", "refs/build-review/" + b_dis)
        self.rows.append(self._loop(b_dis, r_dis["session"], [{"round": 1, "trailer": t_dis, "reviewed": r_dis["reviewed"], "found": 3}],
                                    steps="doc=docs/plan.md steps=S9"))
        self.graph_out({S1}, "a build loop's targets disagree")

    def test_s31_open_builds_stand_apart_and_a_waiting_retry_has_no_count(self):
        """An arm's rounds are of landed roots; an attempt with no decision row leaves no final count."""
        for branch, step, found, outcome in (("claude/h/in", S1, 3, "clean"), ("claude/h/open", S2, 8, "cap")):
            r = self.row(branch, "control", step=step)
            self.rows.append(self._loop(branch, r["session"], [{"round": 1, "reviewed": r["reviewed"], "found": found}],
                                        outcome=outcome, tip=""))   # git did not answer at the loop's end
        self.merge_pr("claude/h/in")
        got = self.read()
        arm = got["arms"]["control"]
        self.assertEqual((got["not_followed"]["count"], *(arm[k] for k in (
            "build_scored", "rounds", "rounds_median", "found", "build_open", "rounds_open", "found_open"))), (0, 1, 1, 1, 3, 1, 1, 8))
        text = self.call()
        self.assertIn("1 round(s), 8 finding(s) so far, trouble: cap", text)
        self.assertIn("1 round(s), 3 finding(s), fast", text)
        self.trailer("claude/h/retry", "approach step=%s reviewed=%s arm=control gated=no signal=E1 session=s-r" % (S2, "a" * 40), at=T0 + DAY)
        got = self.read()
        root = next(r for r in got["roots"] if r["step"] == S2)
        self.assertEqual((root["build_complete"], root["rounds"], got["arms"]["control"]["build_open"]), (False, None, 0))

    def test_s31_a_landing_reviews_cap_and_the_judges_split_are_no_build_trouble(self):
        b = "claude/h/landcap"
        r = self.row(b, "control", step=S1)
        self.merge_pr(b)
        self.trailer(b, "round 1 session=%s source=build built=docs/plan.md:S1 reviewed=%s" % (r["session"], r["reviewed"]))
        self.trailer(b, "clean session=%s source=build built=docs/plan.md:S1" % r["session"])
        self.trailer(b, "round 1 session=s-land source=build review=landing reviewed=" + "7" * 40)
        self.trailer(b, "cap session=s-land source=build found=2 left=1")
        self.rows.append(self._loop(b, r["session"], [{"round": 1, "reviewed": r["reviewed"], "found": 1}]))
        root = self.read()["roots"][0]
        self.assertEqual((root["troubles"], root["fast"]), ([], True))
        self.trailer(b, "round 1 session=s-more source=build built=docs/plan.md:S1 reviewed=" + "8" * 40)
        self.trailer(b, "cap session=s-more source=build found=2 left=1")   # the build's own still counts
        self.assertEqual(self.read()["roots"][0]["troubles"], ["cap"])
        for armed, want in (("J", ["split"]), ("A,J", ["divergence", "split"])):
            self.rows, self.extra, self.pulls = [], [], {}
            r = self.row(b, "treatment", step=S1, outcome="split")
            self.trailer(b, "round 1 session=%s source=build built=docs/plan.md:S1 reviewed=%s armed=%s road=split" % (r["session"], r["reviewed"], armed))
            self.rows.append(self._loop(b, r["session"], [{"round": 1, "reviewed": r["reviewed"], "found": 4,
                                                           "diverge": {"mode": "arm", "road": "split", "rules": armed.split(",")}}], outcome="land-split"))
            self.split("S1", "S2", branch=b)
            self.read()
            self.rows[-1]["split"] = {"trailer": self.git("rev-parse", "refs/build-review/" + b), "doc": "docs/plan.md", "from": ["S1"], "step": "S2"}
            got = self.read()
            self.assertEqual((got["not_followed"]["count"], got["roots"][0]["troubles"]), (0, want))

    def test_s31_a_group_over_two_docs_named_by_one(self):
        """A Claude build's trailers and loops name one doc beside every id of the group."""
        group, b = "shop:docs/a%20b.md#S1+docs/plan.md#S9", "claude/h/group"
        r = self.row(b, "control", step=group)
        self.trailer(b, "round 1 session=%s source=build doc=docs/a%%20b.md steps=S1,S9 reviewed=%s" % (r["session"], r["reviewed"]))
        self.read()
        self.rows.append(self._loop(b, r["session"], [{"round": 1, "trailer": self.git("rev-parse", "refs/build-review/" + b),
                                                       "reviewed": r["reviewed"], "found": 2}], steps="doc=docs/a%20b.md steps=S1,S9"))
        got = self.read()
        self.assertEqual((got["not_followed"]["roots"], got["roots"][0]["landed"], got["roots"][0]["rounds"]), ([], False, 1))
        self.merge_pr(b)
        got = self.read()
        self.assertEqual((got["not_followed"]["roots"], got["roots"][0]["fast"], got["roots"][0]["found"]), ([], True, 2))
        # ids the group does not hold are another step's, and still disagree
        self.rows[-1]["steps"] = "doc=docs/a%20b.md steps=S1,S8"
        self.assertIn("a build loop's targets disagree", self.read()["not_followed"]["roots"][0]["why"])

    def test_s31_landing_fix_link_built_dash_other_step_and_pending_tie(self):
        # 1. Landing fix-link: autofinish-run writes fix_kind="landing" with the finish session (not the build loop's)
        #    and the build's original_id; exact (fix_kind, fix_blob) still links the anonymous fix round on a shared branch.
        b_lf = "claude/h/landfix"
        oid, blob = "c" * 24, "e" * 40
        r_lf = self.row(b_lf, "control", step=S1)
        self.trailer(b_lf, "round 1 session=s9 source=build built=docs/plan.md:S9 reviewed=" + "8" * 40)
        self.rows.extend([
            self._loop(b_lf, r_lf["session"], [{"round": 1, "reviewed": r_lf["reviewed"], "found": 4}],
                       outcome="clean", original_id=oid),
            {"kind": "fix-link", "project": "shop", "branch": b_lf, "session": "finish-session-99", "started": T0 + 100,
             "original_id": oid, "relation": "retry", "fix_kind": "landing", "fix_blob": blob, "at": T0 + 120},
            self._loop(b_lf, "anon-landing-fix", [{"round": 1, "reviewed": "9" * 40, "found": 2}],
                       started=T0 + 200, ended=T0 + 230, outcome="clean", original_id=oid, fix_kind="landing", fix_blob=blob),
        ])
        got = self.read()
        self.assertEqual((got["not_followed"]["count"], got["roots"][0]["build_loops"], got["roots"][0]["rounds"],
                          got["roots"][0]["found"]), (0, 2, 2, 6))
        # 2. Standalone branch: a loop whose round trailer has built=- but whose d["steps"] names a Course step S9
        #    must NOT be claimed by the standalone root; it is counted in other_step_loops instead.
        self.rows, self.extra, self.pulls = [], [], {}
        solo_b = "claude/h/solo-dash"
        r_solo = self.row(solo_b, "control", step="shop:@" + solo_b, verdict="PATCH", outcome="patched")
        self.trailer(solo_b, "round 1 session=s9-dash source=build built=- reviewed=" + "1" * 40)
        self.read()
        t_dash = self.git("rev-parse", "refs/build-review/" + solo_b)
        self.rows.extend([
            self._loop(solo_b, r_solo["session"], [{"round": 1, "reviewed": r_solo["reviewed"], "found": 2}], outcome="clean"),
            self._loop(solo_b, "s9-dash", [{"round": 1, "trailer": t_dash, "reviewed": "1" * 40, "found": 9}],
                       outcome="clean", steps="doc=docs/plan.md steps=S9"),
        ])
        got = self.read()
        self.assertEqual((got["not_followed"]["count"], got["roots"][0]["build_loops"], got["roots"][0]["found"],
                          got["roots"][0]["other_step_loops"]), (0, 1, 2, 1))
        # 3. Unnamed loop on a branch where a second tracked root S2 appears only via a build loop's steps excludes BOTH roots.
        self.rows, self.extra, self.pulls = [], [], {}
        b_sh = "claude/h/shared-work"
        self.row("claude/h/ok", "control", step="shop:docs/plan.md#S9")
        r_s1 = self.row(b_sh, "control", step=S1)
        self.row("claude/h/s2-own", "control", step=S2)
        self.rows.extend([
            self._loop(b_sh, r_s1["session"], [{"round": 1, "reviewed": r_s1["reviewed"], "found": 3}], outcome="cap"),
            self._loop(b_sh, "s2-here", [{"round": 1, "reviewed": "2" * 40, "found": 1}], outcome="clean",
                       steps="doc=docs/plan.md steps=S2"),
            self._loop(b_sh, "anon-both", [{"round": 1, "reviewed": "3" * 40, "found": 1}], outcome="clean"),
        ])
        self.graph_out({S1, S2}, "an unnamed build loop has no unique owner")
        # 4. Unordered tie at the exact same timestamp between a ruled PATCH decision and an unruled reservation excludes root.
        self.rows, self.extra, self.pulls = [], [], {}
        self.row("claude/h/ok", "control", step=S2)
        self.trailer("claude/h/tie-p0", "approach step=%s reviewed=%s arm=control gated=no signal=E1 session=s-tp0" % (S1, "4" * 40), at=T0)
        self.row("claude/h/tie-p1", "control", at=T0, step=S1, verdict="PATCH", outcome="patched")
        self.graph_out({S1}, "conflicting first assignments without an order")
        # 5. Zero-round loop copies at identical (started, ended) with conflicting outcomes exclude the root.
        self.rows, self.extra, self.pulls = [], [], {}
        b_z = "claude/h/zero-conf"
        self.row("claude/h/ok", "control", step=S2)
        r_z = self.row(b_z, "control", step=S1)
        self.rows.extend([
            {**self._loop(b_z, r_z["session"], [], started=T0, ended=T0 + 5, outcome="clean", tip=r_z["reviewed"]), "step": S1},
            {**self._loop(b_z, r_z["session"], [], started=T0, ended=T0 + 5, outcome="held", tip=r_z["reviewed"]), "step": S1},
        ])
        self.graph_out({S1}, "conflicting reopened loop logs")

    def test_s31_fix_unhashable_fields_and_malformed_fix_link(self):
        # Items 1 & 11: unhashable `phase` or `original_id` on build loops fail closed on their root instead of TypeError.
        b1 = "claude/h/bad-phase"
        self.row("claude/h/ok", "control", step=S2)
        r1 = self.row(b1, "control", step=S1)
        self.rows.append({**self._loop(b1, r1["session"], [{"round": 1, "reviewed": r1["reviewed"], "found": 1}],
                                       phase=["bad"]), "step": S1})
        self.graph_out({S1}, "a build loop record does not read")
        self.rows, self.extra, self.pulls = [], [], {}
        b2, blob = "claude/h/bad-oid", "a" * 40
        self.row("claude/h/ok", "control", step=S2)
        r2 = self.row(b2, "control", step=S1)
        self.rows.extend([
            self._loop(b2, r2["session"], [{"round": 1, "reviewed": r2["reviewed"], "found": 2}], original_id="oid-1"),
            {"kind": "fix-link", "project": "shop", "branch": b2, "session": r2["session"], "started": T0,
             "original_id": "oid-1", "relation": "retry", "fix_kind": "build", "fix_blob": blob, "at": T0 + 25},
            {**self._loop(b2, "fix-bad", [{"round": 1, "reviewed": "b" * 40, "found": 1}],
                          original_id=["bad"], fix_kind="build", fix_blob=blob), "step": S1},
        ])
        self.graph_out({S1}, "a build loop record does not read")
        # Item 5: open-scope fix-link missing readable branch counts as a damaged open line and bars a go;
        # one with an unreadable/empty project is held by the scope fence (never silently dropped into fix_links).
        for bad_fl in ({"kind": "fix-link", "project": "shop", "branch": None, "session": "s1", "fix_kind": "build", "fix_blob": blob},
                       {"kind": "fix-link", "project": "shop", "branch": "", "session": "s1", "fix_kind": "build", "fix_blob": blob}):
            with self.subTest(bad_fl=bad_fl):
                self.rows, self.extra, self.pulls = [], [], {}
                self.row("claude/h/ok", "control", step=S2)
                self.rows.append(bad_fl)
                got = self.read()
                self.assertEqual(got["lines"]["damaged"], 1)
                self.assertIn("1 damaged open lines", got["bars_a_go"])
        self.rows, self.extra, self.pulls = [], [], {}
        self.row("claude/h/ok", "control", step=S2)
        self.rows.append({"kind": "fix-link", "project": "", "branch": "claude/h/x", "session": "s1", "fix_kind": "build", "fix_blob": blob})
        self.assertEqual(self.read()["lines"]["fenced"], 1)

    def test_s31_fix_checked_zero_round_reopened_and_prefix_none(self):
        # Items 2 & 12: build-review `checked` (`reviewed` -> `clean` at equal `ended`) folds cleanly in both orders.
        b1 = "claude/h/chk"
        r1 = self.row(b1, "control", step=S1, verdict="PATCH", outcome="patched")
        self.merge_pr(b1)
        self.trailer(b1, "round 1 session=%s source=build built=docs/plan.md:S1 reviewed=%s" % (r1["session"], r1["reviewed"]))
        self.read()
        t1 = self.git("rev-parse", "refs/build-review/" + b1)
        rev_row = self._loop(b1, r1["session"], [{"round": 1, "trailer": t1, "reviewed": r1["reviewed"], "found": 2}],
                             started=T0, ended=T0 + 20, outcome="reviewed")
        chk_row = self._loop(b1, r1["session"], [{"round": 1, "trailer": t1, "reviewed": r1["reviewed"], "found": 2}],
                             started=T0, ended=T0 + 20, outcome="clean", reviewed_at=T0 + 20,
                             checked={"at": T0 + 90, "tip": r1["reviewed"], "by": "s-chk"}, steps="doc=docs/plan.md steps=S1")
        for pair in ([rev_row, chk_row], [chk_row, rev_row]):
            got = self.read(rows=[r1, *pair])
            root = got["roots"][0]
            self.assertEqual((got["not_followed"]["count"], root["build_loops"], root["rounds"], root["found"], root["fast"]),
                             (0, 1, 1, 2, True))
        # Same-second reopened bump (`reopened=1`) also folds cleanly without conflict.
        reop_a = self._loop(b1, r1["session"], [{"round": 1, "trailer": t1, "reviewed": r1["reviewed"], "found": 2}],
                            started=T0, ended=T0 + 20, outcome="held")
        reop_b = self._loop(b1, r1["session"], [{"round": 1, "trailer": t1, "reviewed": r1["reviewed"], "found": 2}],
                            started=T0, ended=T0 + 20, outcome="cap", reopened=1)
        got = self.read(rows=[r1, reop_a, reop_b])
        self.assertEqual((got["not_followed"]["count"], got["roots"][0]["build_loops"], got["roots"][0]["troubles"]), (0, 1, ["cap"]))
        # Items 3 & 13a: zero-round pending->ended and reopened zero-round loops deduplicate cleanly.
        self.rows, self.extra, self.pulls = [], [], {}
        b_z1 = "claude/h/z-pend"
        rz1 = self.row(b_z1, "treatment", step=S1, outcome="split")
        self.split("S1", "S2", branch=b_z1)
        self.read()
        sp_z = self.git("rev-parse", "refs/build-review/" + b_z1)
        z_pend = self._loop(b_z1, rz1["session"], [], started=T0, ended=None, outcome=None, tip=rz1["reviewed"])
        z_done = self._loop(b_z1, rz1["session"], [], started=T0, ended=T0 + 20, outcome="land-split", tip=rz1["reviewed"],
                            split={"trailer": sp_z, "doc": "docs/plan.md", "from": ["S1"], "step": "S2"})
        for pair in ([z_pend, z_done], [z_done, z_pend]):
            got = self.read(rows=[rz1, *pair])
            root = got["roots"][0]
            self.assertEqual((got["not_followed"]["count"], root["build_loops"], root["pending_loops"], root["build_complete"]),
                             (0, 1, 0, True))
        self.rows, self.extra, self.pulls = [], [], {}
        b_z2 = "claude/h/z-reop"
        rz2 = self.row(b_z2, "control", step=S1, verdict="PATCH", outcome="patched")
        z_h = self._loop(b_z2, rz2["session"], [], started=T0, ended=T0 + 5, outcome="held", tip=rz2["reviewed"])
        z_c = self._loop(b_z2, rz2["session"], [], started=T0, ended=T0 + 20, outcome="cap", tip=rz2["reviewed"])
        for pair in ([z_h, z_c], [z_c, z_h]):
            got = self.read(rows=[rz2, *pair])
            root = got["roots"][0]
            self.assertEqual((got["not_followed"]["count"], root["build_loops"], root["troubles"]), (0, 1, ["cap"]))
        # Item 13b: 0-round held prefix folded into 1-round extension retains its tip for reservation matching.
        self.rows, self.extra, self.pulls = [], [], {}
        b_z3 = "claude/h/z-tip"
        rz3 = self.row(b_z3, "control", step=S1, verdict="PATCH", outcome="patched")
        self.merge_pr(b_z3)
        z_pre = self._loop(b_z3, rz3["session"], [], started=T0, ended=T0 + 5, outcome="held", tip=rz3["reviewed"])
        z_ext = self._loop(b_z3, rz3["session"], [{"round": 1, "reviewed": "d" * 40, "found": 2}],
                           started=T0, ended=T0 + 30, outcome="clean")
        for pair in ([z_pre, z_ext], [z_ext, z_pre]):
            got = self.read(rows=[rz3, *pair])
            root = got["roots"][0]
            self.assertEqual((got["not_followed"]["count"], root["build_loops"], root["build_complete"], root["rounds"], root["found"]),
                             (0, 1, True, 1, 2))
        # Item 13c: non-trailer loops of same (session, started) sharing round 1 and diverging at round 2 conflict.
        self.rows, self.extra, self.pulls = [], [], {}
        b_div = "claude/h/nt-div"
        self.row("claude/h/ok", "control", step=S2)
        r_div = self.row(b_div, "control", step=S1)
        self.rows.extend([
            {**self._loop(b_div, r_div["session"], [
                {"round": 1, "reviewed": r_div["reviewed"], "found": 3},
                {"round": 2, "reviewed": "a" * 40, "found": 2},
            ], started=T0, ended=T0 + 20, outcome="clean"), "step": S1},
            {**self._loop(b_div, r_div["session"], [
                {"round": 1, "reviewed": r_div["reviewed"], "found": 3},
                {"round": 2, "reviewed": "b" * 40, "found": 3},
            ], started=T0, ended=T0 + 30, outcome="cap"), "step": S1},
        ])
        self.graph_out({S1}, "conflicting reopened loop logs")
        # Item 10: one-sided omission of `found` or `diverge` in a reopened extension's leading round conflicts.
        self.rows, self.extra, self.pulls = [], [], {}
        b_om = "claude/h/omit"
        self.row("claude/h/ok", "control", step=S2)
        r_om = self.row(b_om, "control", step=S1)
        self.trailer(b_om, "round 1 session=%s source=build built=docs/plan.md:S1 reviewed=%s" % (r_om["session"], r_om["reviewed"]))
        self.read()
        t_om = self.git("rev-parse", "refs/build-review/" + b_om)
        self.rows.extend([
            {**self._loop(b_om, r_om["session"], [
                {"round": 1, "trailer": t_om, "reviewed": r_om["reviewed"], "found": 5, "diverge": {"mode": "arm", "road": "ask", "rules": ["A"]}},
            ], started=T0, ended=T0 + 10, outcome="diverging"), "step": S1},
            {**self._loop(b_om, r_om["session"], [
                {"round": 1, "trailer": t_om, "reviewed": r_om["reviewed"]},
                {"round": 2, "reviewed": "c" * 40, "found": 0},
            ], started=T0, ended=T0 + 40, outcome="clean"), "step": S1},
        ])
        self.graph_out({S1}, "conflicting reopened loop logs")

    def test_s31_fix_built_dash_tracked_and_other_step_fix_link(self):
        # Item 4a: unrelated branch's `built=-` cap loop naming tracked S9 never steals into fast root S9.
        s9 = "shop:docs/plan.md#S9"
        r9 = self.row("claude/h/s9-fast", "control", step=s9, verdict="PATCH", outcome="patched")
        self.merge_pr("claude/h/s9-fast")
        self.rows.append(self._loop("claude/h/s9-fast", r9["session"], [{"round": 1, "reviewed": r9["reviewed"], "found": 2}], outcome="clean"))
        self.trailer("claude/h/unrelated", "round 1 session=u1 source=build built=- reviewed=" + "1" * 40)
        self.read()
        tu = self.git("rev-parse", "refs/build-review/claude/h/unrelated")
        self.rows.append(self._loop("claude/h/unrelated", "u1", [{"round": 1, "trailer": tu, "reviewed": "1" * 40, "found": 6}],
                                    outcome="cap", steps="doc=docs/plan.md steps=S9"))
        got = self.read()
        self.assertEqual(got["not_followed"]["count"], 0)
        r_s9 = got["roots"][0]
        self.assertEqual((r_s9["build_loops"], r_s9["rounds"], r_s9["found"], r_s9["troubles"], r_s9["fast"]), (1, 1, 2, [], True))
        # Item 4b: standalone branch `built=-` loop with steps=S9 (where S9 IS tracked) excludes neither root.
        solo_b = "claude/h/solo-dash-tracked"
        r_solo = self.row(solo_b, "control", step="shop:@" + solo_b, verdict="PATCH", outcome="patched")
        self.trailer(solo_b, "round 1 session=s9-dash source=build built=- reviewed=" + "2" * 40)
        self.read()
        td = self.git("rev-parse", "refs/build-review/" + solo_b)
        self.rows.extend([
            self._loop(solo_b, r_solo["session"], [{"round": 1, "reviewed": r_solo["reviewed"], "found": 1}], outcome="clean"),
            self._loop(solo_b, "s9-dash", [{"round": 1, "trailer": td, "reviewed": "2" * 40, "found": 9}],
                       outcome="cap", steps="doc=docs/plan.md steps=S9"),
        ])
        got = self.read()
        self.assertEqual(got["not_followed"]["count"], 0)
        by_step = {r["step"]: r for r in got["roots"]}
        self.assertEqual((by_step["shop:@" + solo_b]["build_loops"], by_step["shop:@" + solo_b]["other_step_loops"],
                          by_step["shop:@" + solo_b]["troubles"]), (1, 1, []))
        self.assertEqual((by_step[s9]["build_loops"], by_step[s9]["troubles"]), (1, []))
        # Items 6 & 14a: standalone branch never absorbs an anonymous fix round fix-linked to untracked S9.
        self.rows, self.extra, self.pulls = [], [], {}
        solo_fl, oid9, blob9 = "claude/h/solo-fl", "d" * 24, "e" * 40
        r_sf = self.row(solo_fl, "control", step="shop:@" + solo_fl, verdict="PATCH", outcome="patched")
        self.rows.extend([
            self._loop(solo_fl, r_sf["session"], [{"round": 1, "reviewed": r_sf["reviewed"], "found": 1}], outcome="clean"),
            self._loop(solo_fl, "s9-main", [{"round": 1, "reviewed": "3" * 40, "found": 2}],
                       started=T0 + 5, ended=T0 + 15, outcome="cap", steps="doc=docs/plan.md steps=S9", original_id=oid9),
            {"kind": "fix-link", "project": "shop", "branch": solo_fl, "session": "s9-main", "started": T0 + 5,
             "original_id": oid9, "relation": "retry", "fix_kind": "build", "fix_blob": blob9, "at": T0 + 16},
            self._loop(solo_fl, "s9-fix", [{"round": 1, "reviewed": "4" * 40, "found": 5}],
                       started=T0 + 20, ended=T0 + 30, outcome="cap", original_id=oid9, fix_kind="build", fix_blob=blob9),
        ])
        got = self.read()
        self.assertEqual(got["not_followed"]["count"], 0)
        root = got["roots"][0]
        self.assertEqual((root["build_loops"], root["rounds"], root["found"], root["troubles"], root["other_step_loops"]),
                         (1, 1, 1, [], 2))
        # Items 6 & 14b: on Course root S1's shared branch with S9, S9's fix-linked anonymous fix round does not exclude S1.
        self.rows, self.extra, self.pulls = [], [], {}
        b_sh = "claude/h/s1-s9-fl"
        r_s1 = self.row(b_sh, "control", step=S1, verdict="PATCH", outcome="patched")
        self.rows.extend([
            self._loop(b_sh, r_s1["session"], [{"round": 1, "reviewed": r_s1["reviewed"], "found": 2}], outcome="clean"),
            self._loop(b_sh, "s9-main", [{"round": 1, "reviewed": "3" * 40, "found": 2}],
                       started=T0 + 5, ended=T0 + 15, outcome="cap", steps="doc=docs/plan.md steps=S9", original_id=oid9),
            {"kind": "fix-link", "project": "shop", "branch": b_sh, "session": "s9-main", "started": T0 + 5,
             "original_id": oid9, "relation": "retry", "fix_kind": "build", "fix_blob": blob9, "at": T0 + 16},
            self._loop(b_sh, "s9-fix", [{"round": 1, "reviewed": "4" * 40, "found": 5}],
                       started=T0 + 20, ended=T0 + 30, outcome="cap", original_id=oid9, fix_kind="build", fix_blob=blob9),
        ])
        got = self.read()
        self.assertEqual((got["not_followed"]["count"], got["roots"][0]["build_loops"], got["roots"][0]["found"]), (0, 1, 2))
        # Collision between tracked S1 and other-step S9 on the same (project, fix_kind, fix_blob) excludes S1.
        self.rows.append(self.row("claude/h/ok", "control", step=S2))
        self.rows.append({"kind": "fix-link", "project": "shop", "branch": b_sh, "session": r_s1["session"], "started": T0,
                          "original_id": "oid-s1", "relation": "retry", "fix_kind": "build", "fix_blob": blob9, "at": T0 + 17})
        self.rows[0]["original_id"] = "oid-s1"
        self.rows[1]["step"] = S1
        self.graph_out({S1}, "a fix-link matches multiple roots")

    def test_s31_fix_unlogged_marks_pending_troubles_and_hitless_continue(self):
        # Items 7 & 16a: unlogged retry branch with round/cap/clean trailers marks build_complete=False, troubles=["cap"], fast=False.
        r1 = self.row("claude/h/try1", "control", step=S1, verdict="REDESIGN_IN_PLACE", outcome="withheld")
        self.rows.append(self._loop("claude/h/try1", r1["session"], [{"round": 1, "reviewed": r1["reviewed"], "found": 2}], outcome="held"))
        self.merge_pr("claude/h/try2")
        self.trailer("claude/h/try2", "round 1 session=s-try2 source=build built=docs/plan.md:S1 reviewed=" + "1" * 40)
        self.trailer("claude/h/try2", "cap session=s-try2 source=build found=3 left=1")
        self.trailer("claude/h/try2", "round 2 session=s-try2 source=build built=docs/plan.md:S1 reviewed=" + "2" * 40)
        self.trailer("claude/h/try2", "clean session=s-try2 source=build doc=docs/plan.md steps=S1")
        got = self.read()
        self.assertEqual(got["not_followed"]["count"], 0)
        root = got["roots"][0]
        self.assertEqual((root["landed"], root["build_complete"], root["rounds"], root["found"], root["troubles"], root["fast"]),
                         (True, False, None, None, ["cap"], False))
        self.assertEqual(got["contrast"]["redesign_g2"]["fast"], 0)
        # Items 7 & 16b: merged split root S1->S2 with unlogged round trailers on S2's branch sets build_complete=False.
        self.rows, self.extra, self.pulls = [], [], {}
        rs1 = self.row("claude/h/sp1", "treatment", step=S1, outcome="split")
        self.merge_pr("claude/h/sp1")
        self.split("S1", "S2", branch="claude/h/sp1")
        self.read()
        sp_sha = self.git("rev-parse", "refs/build-review/claude/h/sp1")
        self.rows.append(self._loop("claude/h/sp1", rs1["session"], [{"round": 1, "reviewed": rs1["reviewed"], "found": 5}],
                                    outcome="land-split", split={"trailer": sp_sha, "doc": "docs/plan.md", "from": ["S1"], "step": "S2"}))
        self.merge_pr("claude/h/sp2")
        self.trailer("claude/h/sp2", "round 1 session=s-sp2 source=build built=docs/plan.md:S2 reviewed=" + "3" * 40)
        self.trailer("claude/h/sp2", "round 2 session=s-sp2 source=build built=docs/plan.md:S2 reviewed=" + "4" * 40)
        got = self.read()
        self.assertEqual(got["not_followed"]["count"], 0)
        root = got["roots"][0]
        self.assertEqual((root["landed"], root["build_complete"], root["rounds"], root["found"]), (True, False, None, None))
        # Items 8 & 17: Claude `answer_road` hit-less `continue session=s-new` sets owner_continue; intervening clean blocks it.
        self.rows, self.extra, self.pulls = [], [], {}
        b_hc = "claude/h/hitless"
        rhc = self.row(b_hc, "control", step=S1, verdict="REDESIGN_IN_PLACE", outcome="withheld")
        self.merge_pr(b_hc)
        self.trailer(b_hc, "round 1 session=%s source=build built=docs/plan.md:S1 reviewed=%s armed=A road=ask" % (rhc["session"], rhc["reviewed"]))
        self.read()
        t_arm = self.git("rev-parse", "refs/build-review/" + b_hc)
        self.trailer(b_hc, "continue session=s-new")
        self.trailer(b_hc, "round 1 session=s-new source=build built=docs/plan.md:S1 reviewed=" + "5" * 40)
        self.read()
        t_new = self.git("rev-parse", "refs/build-review/" + b_hc)
        self.rows.extend([
            self._loop(b_hc, rhc["session"], [
                {"round": 1, "trailer": t_arm, "reviewed": rhc["reviewed"], "found": 4, "diverge": {"mode": "arm", "road": "ask", "rules": ["A"]}},
            ], started=T0, ended=T0 + 10, outcome="diverging"),
            self._loop(b_hc, "s-new", [
                {"round": 1, "trailer": t_new, "reviewed": "5" * 40, "found": 0},
            ], started=T0 + 20, ended=T0 + 30, outcome="clean"),
        ])
        got = self.read()
        self.assertEqual(got["not_followed"]["count"], 0)
        self.assertEqual(got["roots"][0]["troubles"], ["divergence", "owner_continue"])
        self.assertEqual(got["contrast"]["bins"]["REDESIGN_IN_PLACE"]["owner_continue"], 1)
        # Negative case: intervening `clean` between armed round and later hit-less continue does not set owner_continue.
        self.rows, self.extra, self.pulls = [], [], {}
        b_neg = "claude/h/hitless-neg"
        rneg = self.row(b_neg, "control", step=S1, verdict="REDESIGN_IN_PLACE", outcome="withheld")
        self.trailer(b_neg, "round 1 session=%s source=build built=docs/plan.md:S1 reviewed=%s armed=A road=ask" % (rneg["session"], rneg["reviewed"]))
        self.read()
        t_n1 = self.git("rev-parse", "refs/build-review/" + b_neg)
        self.trailer(b_neg, "clean session=%s source=build doc=docs/plan.md steps=S1" % rneg["session"])
        self.trailer(b_neg, "continue session=later-other")
        self.rows.append(self._loop(b_neg, rneg["session"], [
            {"round": 1, "trailer": t_n1, "reviewed": rneg["reviewed"], "found": 4, "diverge": {"mode": "arm", "road": "ask", "rules": ["A"]}},
        ], started=T0, ended=T0 + 10, outcome="diverging"))
        got = self.read()
        self.assertEqual(got["roots"][0]["troubles"], ["divergence"])
        # Item 15: reopened pending loop retains prior cap & owner_continue troubles while keeping build_complete=False.
        self.rows, self.extra, self.pulls = [], [], {}
        b_pt = "claude/h/pend-trouble"
        rpt = self.row(b_pt, "control", step=S1, verdict="PATCH", outcome="patched")
        self.trailer(b_pt, "round 1 session=%s source=build built=docs/plan.md:S1 reviewed=%s" % (rpt["session"], rpt["reviewed"]))
        self.read()
        t_pt = self.git("rev-parse", "refs/build-review/" + b_pt)
        self.rows.extend([
            self._loop(b_pt, rpt["session"], [{"round": 1, "trailer": t_pt, "reviewed": rpt["reviewed"], "found": 3}],
                       started=T0, ended=T0 + 10, outcome="cap"),
            self._loop(b_pt, rpt["session"], [
                {"round": 1, "trailer": t_pt, "reviewed": rpt["reviewed"], "found": 3},
                {"round": 2, "reviewed": "6" * 40, "found": 1},
            ], started=T0, ended=None, outcome=None, continued=T0 + 10, continued_by="s-owner"),
        ])
        got = self.read()
        self.assertEqual(got["not_followed"]["count"], 0)
        root = got["roots"][0]
        self.assertEqual((root["build_complete"], root["rounds"], root["found"], root["troubles"], root["stuck"]),
                         (False, None, None, ["cap", "owner_continue"], True))
        pbin = got["contrast"]["bins"]["PATCH"]
        self.assertEqual((pbin["cap"], pbin["owner_continue"], pbin["stuck"], pbin["scored"], pbin["open"]),
                         (1, 1, 1, 1, 0))

    def test_s31_built_dash_course_steps_shared_hitless_continue_and_null_phase(self):
        # 1. Course root S1 on its sole branch: a `built=-` fix round whose log also carries `steps=S1` is counted
        #    on S1 (never dropped as other_step), and `"phase": None` reads as a build loop consistently.
        b_sole = "claude/h/dash-sole"
        r1 = self.row(b_sole, "control", step=S1, verdict="PATCH", outcome="patched")
        self.merge_pr(b_sole)
        self.trailer(b_sole, "round 1 session=fix-sole source=build built=- reviewed=" + "1" * 40)
        self.read()
        t_dash = self.git("rev-parse", "refs/build-review/" + b_sole)
        self.rows.extend([
            self._loop(b_sole, r1["session"], [{"round": 1, "reviewed": r1["reviewed"], "found": 2}], phase=None, outcome="clean"),
            self._loop(b_sole, "fix-sole", [{"round": 1, "trailer": t_dash, "reviewed": "1" * 40, "found": 3}],
                       started=T0 + 30, ended=T0 + 50, outcome="cap", steps="doc=docs/plan.md steps=S1"),
        ])
        got = self.read()
        self.assertEqual(got["not_followed"]["count"], 0)
        root = got["roots"][0]
        self.assertEqual((root["build_loops"], root["rounds"], root["found"], root["troubles"], root["fast"]),
                         (2, 2, 5, ["cap"], False))
        # 2. Course root S1 on a shared branch with S9: a `built=-` fix round carrying `steps=S1` links cleanly via
        #    `fix-link`, and WITHOUT `fix-link` excludes S1 as an unnamed loop (never silently dropped).
        self.rows, self.extra, self.pulls = [], [], {}
        b_sh, oid, blob = "claude/h/dash-shared", "e" * 24, "f" * 40
        self.row("claude/h/ok", "control", step=S2)
        r_sh = self.row(b_sh, "control", step=S1, verdict="PATCH", outcome="patched")
        self.trailer(b_sh, "round 1 session=s9 source=build built=docs/plan.md:S9 reviewed=" + "2" * 40)
        self.trailer(b_sh, "round 1 session=fix-sh source=build built=- reviewed=" + "3" * 40)
        self.read()
        t_sh = self.git("rev-parse", "refs/build-review/" + b_sh)
        self.rows.extend([
            self._loop(b_sh, r_sh["session"], [{"round": 1, "reviewed": r_sh["reviewed"], "found": 2}],
                       outcome="cap", original_id=oid),
            {"kind": "fix-link", "project": "shop", "branch": b_sh, "session": r_sh["session"], "started": T0,
             "original_id": oid, "relation": "retry", "fix_kind": "build", "fix_blob": blob, "at": T0 + 25},
            self._loop(b_sh, "fix-sh", [{"round": 1, "trailer": t_sh, "reviewed": "3" * 40, "found": 1}],
                       started=T0 + 30, ended=T0 + 50, outcome="clean", steps="doc=docs/plan.md steps=S1",
                       original_id=oid, fix_kind="build", fix_blob=blob),
        ])
        got = self.read()
        by_step = {r["step"]: r for r in got["roots"]}
        self.assertEqual((got["not_followed"]["count"], by_step[S1]["build_loops"], by_step[S1]["rounds"], by_step[S1]["found"]),
                         (0, 2, 2, 3))
        # Drop the fix-link: on a shared branch with S9, the `built=-` + `steps=S1` loop cannot steal S1 or vanish.
        self.rows = [r for r in self.rows if r.get("kind") != "fix-link"]
        self.rows[-1]["step"] = S1
        self.graph_out({S1}, "an unnamed build loop has no unique owner")
        # 3. Shared branch hit-less continue after another step S9's round is S9's, not S1's owner_continue.
        self.rows, self.extra, self.pulls = [], [], {}
        b_hc = "claude/h/shared-hc"
        r_hc = self.row(b_hc, "control", step=S1, verdict="REDESIGN_IN_PLACE", outcome="withheld")
        self.trailer(b_hc, "round 1 session=%s source=build built=docs/plan.md:S1 reviewed=%s armed=A road=ask" % (r_hc["session"], r_hc["reviewed"]))
        self.read()
        t_s1 = self.git("rev-parse", "refs/build-review/" + b_hc)
        self.trailer(b_hc, "round 1 session=s9 source=build built=docs/plan.md:S9 reviewed=" + "4" * 40)
        self.trailer(b_hc, "continue session=s9-cont")
        self.rows.append(self._loop(b_hc, r_hc["session"], [
            {"round": 1, "trailer": t_s1, "reviewed": r_hc["reviewed"], "found": 4, "diverge": {"mode": "arm", "road": "ask", "rules": ["A"]}},
        ], started=T0, ended=T0 + 10, outcome="diverging"))
        got = self.read()
        self.assertEqual((got["not_followed"]["count"], got["roots"][0]["troubles"]), (0, ["divergence"]))

    # ---------- S32: landing reviews, audits, the strata and the second stop ----------

    def gate(self, branch, head, sent=None, *, at="2026-12-28T09:00:00+0000", host=None, **more):
        """One review-gate line: SENT items passed on, none of them with SENT 0, and no `items` at all where it is None."""
        items = {} if sent is None else {"items": [{"id": "i%d" % n, "severity": "S2", "sent": True, "claim": "c"} for n in range(sent)] +
                                         [{"id": "n", "severity": "S3", "sent": False}]}
        row = {"ts": at, "repo": "/srv/projects/shop", "branch": branch, "project": "shop", "phase": "finish", "head": head, "audit": False, **items, **more}
        folder = self.logs / host if host else self.logs
        folder.mkdir(exist_ok=True)
        with (folder / "review-gate.jsonl").open("a") as out:
            out.write(json.dumps(row) + "\n")
        return row

    def landing(self, branch, rounds, session="s-land", **more):
        """A finish's loop; its rounds are (reviewed, found, and what else the round holds)."""
        self.rows.append(self._loop(branch, session, [{"round": n, "reviewed": head, "found": found, "raised": found, **rest}
                                                      for n, (head, found, rest) in enumerate(rounds, 1)], **{"phase": "finish", **more}))
        return self.rows[-1]

    def step(self, n, arm="treatment", *, land=True, **more):
        """Step N built on its own branch in one clean round of one finding, and landed."""
        branch = "claude/h/r%d" % n
        r = self.row(branch, arm, step="shop:docs/plan.md#S%d" % n, **{"gated": True, "gated_mode": "ab", **more})
        self.rows.append(self._loop(branch, r["session"], [{"round": 1, "reviewed": r["reviewed"], "found": 1}]))
        if land:
            self.merge_pr(branch)
        return branch

    def by_step(self, got):
        self.assertEqual(got["not_followed"]["count"], 0, got["not_followed"])
        return {int(r["step"].rpartition("#S")[2]): r for r in got["roots"]}

    def looks(self, root):
        return {k[8:]: v for k, v in root.items() if k.startswith("landing_") and v not in (0, False)}

    def test_s32_every_kind_of_landing_look(self):
        h = lambda n: "%040x" % (0xabc000 + n)
        b = self.step(1)   # an audited gate also in the loop, its copy on another host, and a vendor's landing review
        self.landing(b, [(h(1), 2, {"merge_id": "m1", "ledger": [{"verdict": "WRONG", "severity": "S2", "sent": True}, {"verdict": "OK-BUT", "severity": "S1", "sent": True}]})])
        self.gate(b, h(9), 3, merge_id="m1", audit=True)
        copy = self.gate(b, h(9), 3, merge_id="m1", audit=True, host="h1", repo="/home-2/shop")
        self.assertIn("claim", copy["items"][0])
        self.landing(b, [(h(2), 1, {})], session="v", phase=None, review="landing", agent="codex")
        self.gate(b, h(2), 1, phase="build", stage="landing", merge_id="m2")
        self.gate(b, h(3), 4, phase="build", stage="build")   # a build's own gate is no landing look
        b = self.step(2, "control")   # a covered skip, then a gate that sent nothing: a verified zero, once for two merges of a head
        self.gate(b, None, skipped="the build's review covers it")
        self.gate(b, h(4), 0, merge_id="m3")
        self.gate(b, h(4), 0, merge_id="m4", at="2026-12-28T09:05:00+0000")
        b = self.step(3)   # case 6: held before any round, and a gate that sent items on
        self.landing(b, [], outcome="held")
        self.gate(b, h(5), 2, merge_id="m5")
        self.gate(self.step(4, "control"), None, skipped="covered")   # a skip alone is no look
        b = self.step(5)   # F13: the gate's line, then that landing's loop
        self.gate(b, h(6), 5, merge_id="m6")
        self.landing(b, [(h(6), 3, {"merge_id": "m6"})])
        self.step(6, "control")   # landed, and nothing says it was reviewed
        b = self.step(7)   # a round that names no finding though its gate sent some, beside one that was judged
        self.gate(b, h(7), 1, merge_id="m7")
        self.landing(b, [(h(7), 0, {"merge_id": "m7"}), (h(8), 2, {})])
        b = self.step(8, "control")   # a landing round on the ref that no log holds
        self.trailer(b, "round 1 tip=%s found=0 source=finish session=gone" % h(10)[:12])
        self.gate(self.step(9), h(11))   # a line from before the items were kept says nothing of what was sent
        got = self.read()
        by = self.by_step(got)
        self.assertEqual({n: self.looks(r) for n, r in by.items()}, {
            1: {"scored": True, "looks": 2, "found": 3, "audited": 1}, 2: {"scored": True, "looks": 1, "skipped": 1},
            3: {"held": 1, "unscored": 1, "found": None}, 4: {"skipped": 1, "found": None}, 5: {"scored": True, "looks": 1, "found": 3},
            6: {"unseen": True, "found": None}, 7: {"looks": 1, "unscored": 1, "found": None}, 8: {"unscored": 1, "found": None}, 9: {"unscored": 1, "found": None}})
        t, c = (got["arms"][a] for a in ("treatment", "control"))
        self.assertEqual([t[k] for k in ("landing_scored", "landing_found", "landing_looks", "landing_held", "landing_unscored", "found")], [2, 6, 4, 1, 3, 5])
        self.assertEqual([c[k] for k in ("landing_scored", "landing_found", "landing_skipped", "landing_unseen", "landing_unscored")], [1, 0, 2, 1, 1])
        self.assertEqual((got["stops"][1]["treatment"], got["stops"][1]["control"], got["stops"][1]["worse"], got["stops"][1]["verdict"]), ([6, 2], [0, 1], True, "thin"))
        self.assertEqual([x["from"] for x in got["coverage"]["gate_logs"]], [".", "h1"])
        text = self.call()
        for line in ("landing review: 2 look(s), 1 audited, 3 finding(s)", "landing review: 0 look(s), 1 held, 1 unscored; not in the findings rate",
                     "landing review: 0 look(s); a landed pull request has no record of a review",
                     "gated landing findings (floor 5) thin    treatment 6 over 2 root(s), control 0 over 1 root(s) — breaches 3T > 4C, inspect individually"):
            self.assertIn(line, text)
        self.assertEqual(got["arms"], self.read(rows=self.rows[::-1])["arms"])

    def test_s32_a_look_that_does_not_read_leaves_the_root_out(self):
        head = "a" * 40
        bad_round = lambda **more: lambda b: self.landing(b, [(head, 1, more)])
        late = lambda ts: lambda b: [self.landing(b, [(head, 2, {"merge_id": "m1", "at": T0 + 40})]), self.gate(b, head, 5, merge_id="m2", at=ts)]
        twice = lambda b: [self.landing(b, [(head, 0, {})], session=x) for x in ("s1", "s2")] + [self.gate(b, head, 0)]
        for why, *makes in (
                ("a landing gate does not read", lambda b: self.gate(b, head, 1, audit="yes"), lambda b: self.gate(b, 7, 1), lambda b: self.gate(b, head, items="x"),
                 lambda b: self.gate(b, head, 1, at="noon"), lambda b: self.gate(b, head, items=[{"sent": "yes"}]), late("noon"), late(""),
                 lambda b: [self.gate(b, head, n, merge_id="m", host=x) for n, x in ((0, None), (2, "h1"))]),   # two copies of one merge that disagree
                ("a landing review does not read", bad_round(found=None), bad_round(own=2), bad_round(raised="1"), bad_round(merge_id=""), bad_round(audit=1),
                 bad_round(ledger=[{"verdict": "RIGHT"}]), bad_round(ledger="x")),
                ("a landing gate matches several rounds", twice)):
            for n, make in enumerate(makes):
                with self.subTest(why=why, n=n):
                    self.rows, self.extra, self.pulls = [], [], {}
                    for f in self.logs.rglob("review-gate.jsonl"):
                        f.unlink()
                    fine = self.step(2, "control")
                    self.landing(fine, [("b" * 40, 1, {})])
                    make(self.step(1))
                    self.graph_out({S1}, why)
                    self.assertEqual(self.read()["arms"]["control"]["landing_found"], 1)
        self.pulls["claude/h/r1"] = (500, None)   # a second failure, and the root is still named once
        root = self.read()["not_followed"]["roots"]
        self.assertEqual((len(root), {"a branch's pull requests do not read", "a landing gate matches several rounds"} <= set(root[0]["why"])), (1, True))

    def test_s32_a_reused_branch_never_lends_its_clean_review(self):
        """Case 5: two landings on one branch, told apart by the pull request and by the work id, never by time."""
        branch, mine, other = "claude/h/reused", ("a" * 24, "3" * 40), ("b" * 24, "4" * 40)
        self.row("claude/h/ok", "control", step=S2)
        first = self.row(branch, "treatment", step=S1)
        prs = [self.merge_pr(branch, head_sha=x * 40) for x in "12"]
        self.rows.append(self._loop(branch, first["session"], [{"round": 1, "reviewed": first["reviewed"], "found": 1}], original_id=mine[0], build_tip=mine[1]))
        self.finisher(*((branch, *ids, pr) for ids, pr in zip((mine, other), prs)))
        self.landing(branch, [("c" * 40, 0, {})], original_id=other[0], build_tip=other[1])   # the other work's, and clean
        self.gate(branch, "1" * 40, 2, merge_id="m1")   # this one's, with no verdict
        self.assertEqual(self.looks(self.read()["roots"][0]), {"unscored": 1, "found": None})
        self.landing(branch, [("1" * 40, 2, {"merge_id": "m1"})], session="s2", original_id=mine[0], build_tip=mine[1])
        self.assertEqual(self.looks(self.read()["roots"][0]), {"scored": True, "looks": 1, "found": 2})
        for more in ({"original_id": None}, {"original_id": other[0], "tip": "1" * 40}):   # told by nothing, and told by two that disagree
            with self.subTest(more=more):
                self.landing(branch, [("d" * 40, 0, {})], session="s3", build_tip=other[1], **more)
                self.graph_out({S1}, "a landing review has no unique owner")
                self.rows.pop()
        # a landing that capped is logged under the build's id before its fix round: the fix-link says they are one work
        self.rows, self.pulls = self.rows[:1], {}
        (self.logs / "review-gate.jsonl").unlink()
        branch, blob = self.step(1), "f" * 40
        self.landing(branch, [("c" * 40, 4, {})], outcome="cap", original_id=mine[0])
        fix = self._loop(branch, "s-fix", [{"round": 1, "reviewed": "e" * 40, "found": 0}], started=T0 + 30, ended=T0 + 40, original_id=other[0], fix_kind="landing", fix_blob=blob)
        self.rows += [fix]
        self.graph_out({S1}, "a landing review has no unique owner")
        self.rows.append({"kind": "fix-link", "project": "shop", "branch": branch, "session": "s-land", "original_id": mine[0], "relation": "retry",
                          "fix_kind": "landing", "fix_blob": blob, "at": T0 + 25})
        self.assertEqual(self.looks(self.by_step(self.read())[1]), {"scored": True, "looks": 1, "found": 4})

    def test_s32_the_gate_log_is_fenced_and_a_failed_read_refuses(self):
        self.landing(self.step(1), [("a" * 40, 1, {})])
        log = self.logs / "review-gate.jsonl"
        sealed = json.dumps({"ts": "x", "repo": "/srv/projects/org/vault", "project": "vault", "branch": "claude/h/secret-gate", "phase": "finish"})
        log.write_text(sealed + "\n" + '{"project": "shop", "branch": \n' + json.dumps({"project": "shop", "phase": "finish"}) + "\n" +
                       "".join(json.dumps({"project": None, "branch": None, "repo": "/tmp/plain", "phase": x}) + "\n" for x in ("finish", "build")))   # no checkout
        decoded, real = [], json.loads
        with mock.patch.object(json, "loads", lambda s, **kw: (decoded.append(s), real(s, **kw))[1]):
            got = self.read()
        self.assertFalse([s for s in decoded if "secret-gate" in str(s)])
        self.assertEqual((got["lines"], got["arms"]["treatment"]["landing_found"]), ({"fenced": 1, "torn": 0, "damaged": 2}, 1))
        self.assertIn("2 damaged open lines", got["bars_a_go"])
        self.assertEqual(got["coverage"]["unplaced_gates"], 1)
        (self.logs / "h2").mkdir()   # a host whose loops are here and whose gates are not
        (self.logs / "h2/build-review.jsonl").write_text("")
        self.assertIn("no review-gate log from h2, which has a loop log", self.read()["bars_a_go"])
        (self.logs / "h2/build-review.jsonl").unlink()
        self.gate("claude/h/zz", "a" * 40, 0, host="h2")   # and the other way round: the decisions and the loops are what is missing
        self.assertIn("no loop log from h2, which has a review-gate log", self.read()["bars_a_go"])
        (self.logs / "h2/review-gate.jsonl").unlink()
        log.write_text('{"project": "shop", "kind": "early-redesign", \n')
        self.assertIn("damaged and speaks of an early redesign", self.call(rc=3))
        log.unlink()
        log.symlink_to(self.logs / "gone")
        self.assertIn("is a link to nothing", self.call(rc=3))
        log.unlink()
        self.assertIn("no review-gate log was found", self.read()["bars_a_go"])
        # the two logs named alone by their variables, as ordinary compare takes them
        one = self.logs.parent / "one-gate.jsonl"
        one.write_text(json.dumps({"ts": "2026-12-28T09:00:00+0000", "project": "shop", "branch": "claude/h/r1", "phase": "finish", "skipped": "covered"}) + "\n")
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"BUILD_REVIEW_LOG": str(self.logs / "build-review.jsonl"), "REVIEW_GATE_LOG": str(one)}), contextlib.redirect_stdout(out):
            self.assertEqual(br.main(["compare", "--ab", "--json", "--repo", str(self.repo)]), 0)
        self.assertEqual(json.loads(out.getvalue())["arms"]["treatment"]["landing_skipped"], 1)

    def test_s32_third_reader_catches_and_the_first_look(self):
        def one(*roles, verdict="WRONG"):
            return {"verdict": verdict, "severity": "S2", "sources": [{"role": r} for r in roles]}
        ledger = [one("third-reader"), one("third-reader", "reviewer"), one("third-reader", verdict="UNVERIFIABLE"), one("code-review")]
        ran = {"third_reader": {"ran": True}}
        for n, (rounds, more, want) in enumerate((
                ([{"found": 3, "ledger": ledger, **ran}], {}, ("yes", 1)),            # alone, shared, refuted
                ([{"found": 3, "own": 1, "ledger": ledger, **ran}], {}, ("yes", 2)),  # the round's own count goes first
                ([{"found": 1, "third_reader": {"ran": False, "state": "off"}}, {"found": 0, **ran}], {}, ("no", 0)),
                ([{"found": 1}], {"agent": "codex"}, ("no", 0)),
                ([{"found": 1, "round": 2, **ran}], {}, ("unknown", 0)),              # the first round is not here
                ([{"found": 1, "narrow": True, **ran}, {"found": 1, "round": 1}], {}, ("no", 0))), 1):
            b = "claude/h/r%d" % n
            r = self.row(b, "treatment", step="shop:docs/plan.md#S%d" % n, **more)
            self.merge_pr(b)
            self.rows.append(self._loop(b, r["session"], [{"round": i, "reviewed": r["reviewed"] if i == 1 else "%040x" % (n * 100 + i), **x} for i, x in enumerate(rounds, 1)]))
            with self.subTest(n=n):
                root = self.by_step(self.read())[n]
                self.assertEqual((root["strata"]["third"], root["third_only"], root["found"]), (*want, sum(x["found"] for x in rounds)))
        b = self.step(7)   # a field that does not read is an unknown look and no catch of the third reader's, and crashes nothing
        odd = self.rows[-1]["rounds"][0]
        for more, want in (({"third_reader": {"ran": []}}, ("unknown", 0)), ({"ledger": [{"verdict": "WRONG", "severity": "S2", "sources": [{"role": ["x"]}]}]}, ("no", 0)),
                           ({"ledger": [{"verdict": "STALE-REASON", "severity": "S2", "sources": [{"role": "third-reader"}]}]}, ("no", 0))):   # a word no count confirms
            self.rows[-1]["rounds"] = [{**odd, **more}]
            with self.subTest(more=more):
                root = self.by_step(self.read())[7]
                self.assertEqual((root["strata"]["third"], root["third_only"], root["found"]), (*want, 1))
        self.rows, self.pulls = [r for r in self.rows if r["branch"] != b], {k: v for k, v in self.pulls.items() if k != b}
        # case 2: the pilot a replacement displaced was the first look, and what ran on it is not in the log
        b = "claude/h/r9"
        r = self.row(b, "treatment", step="shop:docs/plan.md#S9", outcome="replaced")
        r["pilot"] = {"at_bar": 7}
        self.trailer(b, "redesign-auto session=%s pre=%s pre_added=120" % (r["session"], r["reviewed"]))
        self.read()
        self.rows.append(self._loop(b, r["session"], [{"round": 1, "reviewed": "d" * 40, "found": 1, **ran}], redesigns=[self.git("rev-parse", "refs/build-review/" + b)]))
        got = self.read()
        self.assertEqual(self.by_step(got)[9]["strata"]["third"], "unknown")
        self.assertEqual({v: x["treatment"]["roots"] for v, x in got["strata"]["third"].items()}, {"yes": 2, "no": 3, "unknown": 2})
        self.assertIn("3 finding(s) (1 the third reader's alone)", self.call())

    def test_s32_both_arms_within_every_stratum(self):
        cap = {"after_cap": True, "count_round": 2}
        for n, arm, more in (
                (1, "treatment", {}), (2, "control", {"gated": False, "gated_mode": "off"}), (3, "treatment", {"agent": "codex", "role": {**JUDGE, "fallback": "same"}}),
                (4, "control", {"role": {"provider": "claude", "agent": "reviewer-high"}}), (5, "control", {"role": None, "verdict": None, "outcome": "lost"}),
                (6, "treatment", {"role": {**JUDGE, "fallback": None}}), (7, "treatment", cap), (8, "control", {**cap, "confirmed_s1": True}), (9, "control", {"confirmed_s1": True})):
            self.landing(self.step(n, arm, **more), [("%040x" % (0xdef000 + n), n % 2, {})])
        # S26 in the other order: a widened ruling that came after an ordinary first one changes no stratum
        self.row("claude/h/r1", "treatment", at=T0 + 60, **cap)
        self.rows.append(self._loop("claude/h/r1", "s-claude/h/r1", [{"round": 1, "reviewed": self.rows[-1]["reviewed"], "found": 0}], started=T0 + 50, ended=T0 + 70))
        got = self.read()
        by = self.by_step(got)
        self.assertEqual([d["after_cap"] for d in by[1]["decisions"]], [False, True])
        self.assertEqual(by[1]["strata"], {"gated": "yes", "builder": "claude", "judge": "codex", "fallback": "other", "third": "no", "after_cap": "ordinary", "confirmed_s1": "none"})
        split = {k: {v: [x[a]["roots"] for a in ("treatment", "control")] for v, x in some.items()} for k, some in got["strata"].items()}
        self.assertEqual(split, {
            "gated": {"no": [0, 1], "yes": [4, 4]}, "builder": {"claude": [3, 5], "codex": [1, 0]}, "judge": {"claude": [0, 1], "codex": [4, 3], "no judge": [0, 1]},
            "fallback": {"no judge": [0, 1], "other": [2, 3], "same": [1, 0], "unknown": [1, 1]}, "third": {"no": [4, 5]},
            "after_cap": {"after cap": [1, 1], "ordinary": [3, 4]}, "confirmed_s1": {"confirmed S1": [0, 2], "none": [4, 3]}})
        text = self.call()
        for name, some in got["strata"].items():
            for arm in ("treatment", "control"):   # every figure that adds up does so in each stratum
                for k in ("roots", "landed", "found", "rounds", "landing_found", "landing_scored"):
                    self.assertEqual(sum(x[arm][k] for x in some.values()), got["arms"][arm][k], (name, arm, k))
            for v, x in some.items():
                self.assertIn("  %s: %s\n" % (name, v), text)
                self.assertEqual(sum(b["roots"] for b in x["contrast"]["bins"].values()), x["control"]["roots"])
        self.assertIn("    controls   REDESIGN_IN_PLACE 1 (fast 1); G2 1/1 (100%) exceeds", text)
        # a mark the reservation does not carry, and one that is no mark
        for key, bad, why in (("after_cap", True, "a decision disagrees with its reservation"), ("after_cap", "yes", "a decision's after_cap does not read"),
                              ("confirmed_s1", 1, "a decision's confirmed_s1 does not read"), ("agent", "a\n", "a decision's agent does not read")):
            with self.subTest(key=key, bad=bad):
                self.rows, self.extra, self.pulls = [], [], {}
                self.row("claude/h/ok", "treatment", step=S2)
                self.row("claude/h/a", "control")[key] = bad
                self.left_out(S1, why, arm="control")
        # two firsts of one second that differ in who built the step alone
        self.rows = self.rows[:1]
        for b, agent in (("claude/h/t1", None), ("claude/h/t2", "codex")):
            self.row(b, "treatment", **({"agent": agent} if agent else {}))
        self.left_out(S1, "conflicting first assignments without an order", arm="treatment")

    def test_s32_a_lost_first_assignment_speaks_by_its_trailer(self):
        """The flag and the cap mark are its trailer's, for the stop too; the judge, the builder and the look are the retry's alone."""
        lost = "approach step=%s reviewed=%s arm=%s gated=%s signal=E1 session=l0%s"
        unknown = {k: "unknown" for k in ("builder", "judge", "fallback", "third", "confirmed_s1")}
        for gated in (True, False):
            with self.subTest(gated=gated):
                self.rows, self.extra, self.pulls = [], [], {}
                self.trailer("claude/h/l0", lost % (S1, "a" * 40, "treatment", "yes" if gated else "no", " after_cap=yes"), at=T0 - 60)
                self.trailer("claude/h/l00", lost % (S1, "b" * 40, "treatment", "no" if gated else "yes", ""), at=T0 - 30)   # a later one, lost too
                b = self.step(1, gated=not gated)
                self.rows[-1]["rounds"][0]["third_reader"] = {"ran": True}
                self.landing(b, [("c" * 40, 3, {})])
                got = self.read()
                root = self.by_step(got)[1]
                self.assertEqual((root["strata"], root["gated"]), ({**unknown, "gated": "yes" if gated else "no", "after_cap": "after cap"}, gated))
                self.assertEqual(got["stops"][1]["treatment"], [3, 1] if gated else [0, 0])
        for flags, want in (("yn", None), ("ny", None), ("yy", [3, 1]), ("nn", [0, 0])):   # two lost ones of one second, in either order
            with self.subTest(flags=flags):
                self.rows, self.extra, self.pulls = [], [], {}
                for n, flag in enumerate(flags):
                    self.trailer("claude/h/l%d" % n, lost % (S1, "ab"[n] * 40, "treatment", {"y": "yes", "n": "no"}[flag], ""), at=T0 - 60)
                self.landing(self.step(1), [("c" * 40, 3, {})])
                if want is None:
                    self.graph_out({S1}, "conflicting first assignments without an order")
                else:
                    self.assertEqual(self.read()["stops"][1]["treatment"], want)
        self.rows, self.extra, self.pulls = [], [], {}   # the ref's order beats a clock that ran back
        self.trailer("claude/h/l0", lost % (S1, "a" * 40, "treatment", "yes", ""), at=T0 - 60)
        self.trailer("claude/h/l0", lost % (S1, "b" * 40, "treatment", "no", " after_cap=yes"), at=T0 - 90)
        self.landing(self.step(1), [("c" * 40, 3, {})])
        self.assertEqual(self.by_step(self.read())[1]["strata"], {**unknown, "gated": "yes", "after_cap": "ordinary"})
        # of the same second and with no order: what both say stands, and where they differ the root is out, in either arm
        for arm, flag, out in (("treatment", "no", False), ("treatment", "yes", True), ("control", "no", True)):
            with self.subTest(arm=arm, flag=flag):
                self.rows, self.extra, self.pulls = [], [], {}
                self.row("claude/h/ok", "control", step=S2)
                self.trailer("claude/h/l0", lost % (S1, "a" * 40, arm, flag, ""), at=T0)
                self.row("claude/h/l1", arm)
                got = self.read()
                if out:
                    self.assertEqual([r["why"] for r in got["not_followed"]["roots"]], [["conflicting first assignments without an order"]])
                else:
                    self.assertEqual(self.by_step(got)[1]["strata"], {**unknown, "gated": "no", "after_cap": "ordinary"})

        for at in (T0 - 60, T0):   # a trailer with no flag leaves its own root out, and no other
            with self.subTest(at=at):
                self.rows, self.extra, self.pulls = [], [], {}
                self.row("claude/h/ok", "control", step=S2)
                self.trailer("claude/h/l0", "approach step=%s reviewed=%s arm=treatment signal=E1 session=l0" % (S1, "a" * 40), at=at)
                self.row("claude/h/l1", "treatment")
                got = self.read()
                self.assertEqual([r["step"] for r in got["roots"]], [S2])
                self.assertIn("an approach trailer does not read", got["not_followed"]["roots"][0]["why"])

    def finisher(self, *links):
        """The finisher's rows: the branch, work id, build tip and pull request of each."""
        (self.weekly / "finisher-rotation.jsonl").write_text("".join(json.dumps(
            {"repo": "shop", "primary": str(self.repo), "slug": "acme/shop", "branch": b, "original_id": oid, "build_tip": tip,
             "pr_ref": "acme/shop#%d" % pr["number"], "landed_head": pr["head"]["sha"]}) + "\n" for b, oid, tip, pr in links))

    def no_gates(self):
        (self.logs / "review-gate.jsonl").unlink(missing_ok=True)

    def test_s32_two_parts_landed_from_one_branch(self):
        """Each request needs its own look: one is told by its finisher row, and a look that fits neither is no word of either."""
        b, ids, tips = "claude/h/r1", ("a" * 24, "b" * 24), ("3" * 40, "4" * 40)
        first = self.row(b, "treatment", gated=True, gated_mode="ab")
        self.split("S1", "S2", branch=b)
        self.trailer(b, "round 1 session=s2 source=build built=docs/plan.md:S2 reviewed=" + "e" * 40)
        self.finisher(*((b, oid, tip, self.merge_pr(b, head_sha=x * 40)) for oid, tip, x in zip(ids, tips, "12")))
        self.read()   # writes the refs, so the rest's loop can name its own round
        rest = self.git("log", "-1", "--format=%H", "--grep=built=docs/plan.md:S2", "refs/build-review/" + b)
        self.rows += [self._loop(b, first["session"], [{"round": 1, "reviewed": first["reviewed"], "found": 1}], original_id=ids[0], build_tip=tips[0], steps="doc=docs/plan.md steps=S1"),
                      self._loop(b, "s2", [{"round": 1, "reviewed": "e" * 40, "found": 1, "trailer": rest}], original_id=ids[1], build_tip=tips[1], steps="doc=docs/plan.md steps=S2", started=T0 + 50, ended=T0 + 60)]
        both = {"scored": True, "looks": 2}
        for heads, want in (("67", {"looks": 2, "unplaced": 2, "unseen": True, "found": None}), ("34", both), ("12", both), ("33", {"looks": 1, "unseen": True, "found": None})):
            self.no_gates()
            for n, x in enumerate(heads):
                self.gate(b, x * 40, 0, merge_id="m%d" % n)
            with self.subTest(heads=heads):
                self.assertEqual(self.looks(self.read()["roots"][0]), want)
                if heads == "67":
                    self.assertIn("2 look(s); 2 of no single landed pull request; not in the findings rate", self.call())
        # a vendor's landing loop keeps its own end commit as `build_tip`: its id tells, and where the id landed twice, what it read
        self.no_gates()
        self.landing(b, [("1" * 40, 0, {})], original_id=ids[0], build_tip=tips[0])
        loop = self.landing(b, [("7" * 40, 0, {})], session="v", original_id=ids[1], build_tip="8" * 40, phase=None, review="landing", agent="codex")
        self.assertEqual(self.looks(self.read()["roots"][0]), both)
        loop.update(phase="finish", review=None)   # a finish's is the build's, so here it is another build
        self.assertEqual(self.looks(self.read()["roots"][0]), {"looks": 2, "unplaced": 1, "unseen": True, "found": None})

    def test_s32_a_step_landed_twice_needs_two_reviews(self):
        b = self.step(1)
        r = self.row("claude/h/retry", "treatment", at=T0 + 30, gated=True, gated_mode="ab")
        self.rows.append(self._loop("claude/h/retry", r["session"], [{"round": 1, "reviewed": r["reviewed"], "found": 1}]))
        self.merge_pr("claude/h/retry", head_sha="9" * 40)
        self.landing(b, [("a" * 40, 0, {})])
        got = self.read()
        self.assertEqual((self.looks(got["roots"][0]), got["stops"][1]["treatment"]), ({"looks": 1, "unseen": True, "found": None}, [0, 0]))
        self.landing("claude/h/retry", [("b" * 40, 2, {})], session="s-retry")
        self.assertEqual(self.looks(self.read()["roots"][0]), {"scored": True, "looks": 2, "found": 2})
        # a second landing of the root's work that nothing proves for it: its review is the root's, and no word of the proved one's
        self.rows, self.pulls, b = [], {}, "claude/h/reused"
        first, prs = self.row(b, "treatment"), [self.merge_pr(b, head_sha=x * 40) for x in "12"]
        self.finisher(*((b, "a" * 24, x * 40, pr) for x, pr in zip("34", prs)))
        self.rows.append(self._loop(b, first["session"], [{"round": 1, "reviewed": first["reviewed"], "found": 1}], original_id="a" * 24, build_tip="3" * 40))
        loop = self.landing(b, [("2" * 40, 0, {})], original_id="a" * 24, build_tip="4" * 40)
        self.assertEqual(self.looks(self.read()["roots"][0]), {"looks": 1, "unseen": True, "found": None})
        self.rows.remove(loop)
        self.gate(b, "2" * 40, 0)   # the same, told by the row of the request whose head it read
        self.assertEqual(self.looks(self.read()["roots"][0]), {"looks": 1, "unseen": True, "found": None})

        # one no request's head tells is the root's too, where all that merged from the branch is its work
        self.no_gates()
        self.gate(b, "7" * 40, 0)
        self.assertEqual(self.looks(self.read()["roots"][0]), {"looks": 1, "unplaced": 1, "unseen": True, "found": None})

    def test_s32_a_second_request_nothing_names(self):
        """A look at a request that no row gives to any work is never dropped unsaid, unless it merged before the root began."""
        b = self.step(1, land=False)
        mine, second = (self.merge_pr(b, head_sha=x * 40, **more) for x, more in (("1", {}), ("2", {"merged_at": "2026-12-28T11:00:00Z"})))
        self.rows[-1].update(original_id="a" * 24, build_tip="3" * 40)
        self.finisher((b, "a" * 24, "3" * 40, mine))
        self.landing(b, [("1" * 40, 0, {})], original_id="a" * 24, build_tip="3" * 40)
        self.gate(b, "2" * 40, 4)
        self.graph_out({S1}, "a landing review has no unique owner")
        self.no_gates()   # one loop that read both is no one's either, whatever vouches for the root's own request
        self.gate(b, "1" * 40, 0)
        mixed = self.landing(b, [("1" * 40, 0, {}), ("2" * 40, 3, {})], session="s-both")
        self.graph_out({S1}, "a landing review has no unique owner")
        self.rows.remove(mixed)
        self.gate(b, "2" * 40, 4)
        second["merged_at"] = "2026-12-20T10:00:00Z"
        self.assertEqual(self.looks(self.read()["roots"][0]), {"scored": True, "looks": 1})
        second["merged_at"] = "2026-12-28T11:00:00Z"
        self.finisher((b, "a" * 24, "3" * 40, mine), (b, "b" * 24, "4" * 40, second))   # and one a row gives to other work is that work's
        self.assertEqual(self.looks(self.read()["roots"][0]), {"scored": True, "looks": 1})

    def test_s32_a_look_at_a_request_that_never_merged(self):
        """It is no word of the one that landed, by its head or beside the root's own id; a head both had is the landed one's."""
        for state in ("open", "closed"):
            for look in ("gate", "loop", "own id"):
                with self.subTest(state=state, look=look):
                    self.rows, self.extra, self.pulls = [], [], {}
                    self.no_gates()
                    b = self.step(1, land=False)
                    mine = self.merge_pr(b, head_sha="1" * 40)
                    self.rows[-1].update(original_id="a" * 24, build_tip="3" * 40)
                    self.finisher((b, "a" * 24, "3" * 40, mine))
                    self.pulls[b].append(self.pr(b, state=state, merged_at=None, head_sha="2" * 40))
                    if look == "gate":
                        self.gate(b, "2" * 40, 0)
                    else:
                        self.landing(b, [("2" * 40, 0, {})], **({"original_id": "a" * 24, "build_tip": "3" * 40} if look == "own id" else {}))
                    got = self.read()
                    self.assertEqual(self.looks(got["roots"][0]), {"looks": 1, "unseen": True, "found": None})
                    self.assertEqual(got["stops"][1]["treatment"], [0, 0])
        self.rows.pop()
        for first, rounds in (("1", "1"), ("3", "3"), ("5", "51")):   # closed, and merged by its successor at the same head, from that build tip, or after the loop's next round
            with self.subTest(first=first):
                self.pulls[b][-1]["head"]["sha"] = first * 40
                loop = self.landing(b, [(x * 40, 0, {}) for x in rounds])
                self.assertEqual(self.looks(self.read()["roots"][0]), {"scored": True, "looks": len(rounds)})
                self.rows.remove(loop)

    def test_s32_an_id_and_a_request_that_disagree(self):
        """A loop of the root's id that read the request another id landed is no one's; a request no row names disputes no id."""
        b = self.step(1, land=False)
        mine, second = (self.merge_pr(b, head_sha=x * 40, **more) for x, more in (("1", {}), ("2", {"merged_at": "2026-12-28T11:00:00Z"})))
        self.rows[-1].update(original_id="a" * 24, build_tip="3" * 40)
        self.finisher((b, "a" * 24, "3" * 40, mine), (b, "b" * 24, "4" * 40, second))
        self.gate(b, "1" * 40, 0)
        self.landing(b, [("2" * 40, 3, {})], original_id="a" * 24, build_tip="3" * 40)
        self.graph_out({S1}, "a landing review has no unique owner")
        self.finisher((b, "a" * 24, "3" * 40, mine))
        second["merged_at"] = "2026-12-20T10:00:00Z"
        self.assertEqual(self.looks(self.read()["roots"][0]), {"scored": True, "looks": 2, "found": 3, "unplaced": 1})

    def test_s32_an_older_landing_of_the_branch(self):
        """A request that merged before the root began takes no look told for the root; a bare gate may be that one's review."""
        b = self.step(1, land=False)
        self.merge_pr(b, head_sha="2" * 40, merged_at="2026-12-20T10:00:00Z")
        mine = self.merge_pr(b, head_sha="1" * 40)
        self.rows[-1].update(original_id="a" * 24, build_tip="3" * 40)
        self.finisher((b, "a" * 24, "3" * 40, mine))
        for more in ({"steps": "doc=docs/plan.md steps=S1"}, {"original_id": "a" * 24, "build_tip": "8" * 40}):
            with self.subTest(more=more):
                loop = self.landing(b, [("7" * 40, 0, {})], **more)
                self.assertEqual(self.looks(self.read()["roots"][0]), {"scored": True, "looks": 1})
                self.rows.remove(loop)
        self.gate(b, "7" * 40, 0)
        self.graph_out({S1}, "a landing review has no unique owner")

    def test_s32_a_hold_nothing_places_leaves_no_root_out(self):
        b = "claude/h/shared"
        for n in (1, 2):
            r = self.row(b, "treatment", step="shop:docs/plan.md#S%d" % n, session="s%d" % n)
            self.rows.append(self._loop(b, "s%d" % n, [{"round": 1, "reviewed": r["reviewed"], "found": 1}], original_id=str(n) * 24, build_tip=str(n + 2) * 40, steps="doc=docs/plan.md steps=S%d" % n))
            self.landing(b, [(str(n) * 40, n - 1, {})], session="l%d" % n, original_id=str(n) * 24, build_tip=str(n + 2) * 40)
        self.finisher(*((b, x * 24, tip * 40, self.merge_pr(b, head_sha=x * 40)) for x, tip in ("13", "24")))
        for outcome in ("held", "died"):
            self.landing(b, [], session="l3", outcome=outcome, tip="9" * 40)
            got = self.read()
            self.assertEqual(({n: self.looks(r) for n, r in self.by_step(got).items()}, got["coverage"]["loose_holds"]),
                             ({1: {"scored": True, "looks": 1}, 2: {"scored": True, "looks": 1, "found": 1}}, 1))
            self.assertIn("nothing places 0 skips and 1 holds", self.call())
            self.rows.pop()

    def test_s32_a_yard_landing_is_a_skip(self):
        """The yard lands what its build's review covers and writes no gate line: its finisher row says so."""
        def yard(*rows):
            (self.weekly / "finisher-rotation.jsonl").write_text("".join(json.dumps(
                {"repo": "shop", "primary": str(self.repo), "slug": "acme/shop", "branch": pr["head"]["ref"], "pr": pr["number"], "by": "yard", "outcome": "launched", **more}) + "\n" for pr, more in rows))
        b = self.step(1, land=False)
        one = self.merge_pr(b, head_sha="1" * 40)
        ref = {"pr_ref": "acme/shop#%d" % one["number"], "landed_head": "1" * 40}
        skip, unseen = {"skipped": 1, "found": None}, {"unseen": True, "found": None}
        for rows, want in (([(one, ref)] * 2, skip), ([(one, {})], skip), ([(one, {"pr": None})], skip), ([(one, {**ref, "outcome": "stopped"})], unseen), ([(one, {**ref, "by": "handed"})], unseen)):
            yard(*rows)
            with self.subTest(rows=rows):
                self.assertEqual(self.looks(self.by_step(self.read())[1]), want)
        built = {"original_id": "a" * 24, "build_tip": "3" * 40}
        self.rows[-1].update(built)
        for row in ({"pr_ref": "acme/shop#99"}, {}):   # a row that names another request, open still, is no word of the one that landed
            yard((one, {**ref, **built, "by": "handed"}), ({**one, "number": 99}, row))
            with self.subTest(row=row):
                got = self.read()
                self.assertEqual((self.looks(self.by_step(got)[1]), got["coverage"]["loose_skips"]), (unseen, 1))
        self.split("S1", "S2", branch=b)   # a part its review found three in, and a rest the yard landed
        rest = "claude/h/rest"
        self.trailer(rest, "round 1 session=s2 source=build built=docs/plan.md:S2 reviewed=" + "e" * 40)
        two = self.merge_pr(rest, head_sha="2" * 40)
        self.landing(b, [("1" * 40, 3, {})])
        yard((two, {}))
        got = self.read()
        self.assertEqual((self.looks(self.by_step(got)[1]), got["stops"][1]["treatment"]), ({"scored": True, "looks": 1, "skipped": 1, "found": 3}, [3, 1]))

    def test_s32_a_landing_round_no_log_holds(self):
        """A lost round of a logged session: its own trailer tells it from the round before, whose end it read."""
        h, end = "c" * 40, "d" * 40
        for n, (tail, more) in enumerate((("source=finish session=s-land tip=" + end[:12], {}),
                                          ("source=build session=s-land tip=%s review=landing reviewed=%s" % (end[:12], end[:12]), {"phase": None, "review": "landing", "agent": "codex"})), 1):
            for own in (True, False):   # a logged round from before its trailer was kept is told by its number and the same commit
                with self.subTest(n=n, own=own):
                    self.rows, self.extra, self.pulls = [], [], {}
                    b = self.step(1)
                    self.trailer(b, "round 1 found=0 " + (tail if n == 1 else tail.replace("reviewed=" + end[:12], "reviewed=" + h[:12])))
                    self.read()
                    sha = self.git("rev-parse", "refs/build-review/" + b)
                    self.landing(b, [(h, 0, {"tip": end, **({"trailer": sha} if own else {})})], outcome="held", **more)
                    self.assertEqual(self.looks(self.by_step(self.read())[1]), {"scored": True, "looks": 1})
                    self.trailer(b, "round 2 found=3 " + tail)
                    self.assertEqual(self.looks(self.by_step(self.read())[1]), {"looks": 1, "unscored": 1, "found": None})

    def test_s32_each_landed_part_needs_its_own_review(self):
        """F13: a split whose two parts land apart. One part's clean look is no word of the other's."""
        b = self.step(1, land=False)
        self.merge_pr(b, head_sha="1" * 40)
        self.split("S1", "S2", branch=b)
        rest = "claude/h/rest"
        self.trailer(rest, "round 1 session=s2 source=build built=docs/plan.md:S2 reviewed=" + "e" * 40)
        self.merge_pr(rest, head_sha="2" * 40)
        self.landing(b, [("1" * 40, 0, {})])
        got = self.read()
        self.assertEqual(self.looks(self.by_step(got)[1]), {"looks": 1, "unseen": True, "found": None})
        self.assertEqual(got["stops"][1]["treatment"], [0, 0])
        for outcome in ("held", "died"):   # a loop that ended before any round read nothing of it either
            self.landing(rest, [], session="s-rest", outcome=outcome, tip="2" * 40)
            got = self.read()
            self.assertEqual((self.looks(self.by_step(got)[1]), got["stops"][1]["treatment"]), ({"looks": 1, "held": 1, "unseen": True, "found": None}, [0, 0]))
            self.rows.pop()
        self.gate(rest, "2" * 40, 4, merge_id="m2")   # the rest's gate sent items, then its loop names the rest alone
        self.assertEqual(self.looks(self.by_step(self.read())[1]), {"looks": 1, "unscored": 1, "found": None})
        loop = self.landing(rest, [("2" * 40, 3, {"merge_id": "m2"})], session="s-rest", steps="doc=docs/plan.md steps=S2")
        self.assertEqual(self.looks(self.by_step(self.read())[1]), {"scored": True, "looks": 2, "found": 3})
        loop["steps"] = "doc=docs/plan.md steps=S9"   # a loop that names another step's work
        self.graph_out({S1}, "a landing review has no unique owner")

    def test_s32_what_is_clean_and_what_is_not(self):
        h, sent = "a" * 40, [{"verdict": None, "severity": "S2", "raised_severity": "S2", "sent": True, "matched": False}]
        for n, (rounds, more, want) in enumerate((
                ([(h, 0, {"raised": 2, "merge_id": "m"})], {}, {"scored": True, "looks": 1}),            # every item sent was refuted
                ([(h, 0, {"ledger": sent})], {}, {"unscored": 1, "found": None}),                       # sent, by the ledger alone
                ([(h, 0, {})], {"ended": None}, {"unscored": 1, "found": None}),
                ([], {"outcome": "clean"}, {"unseen": False, "found": None})), 1):                      # nothing was held
            b = self.step(n)
            self.landing(b, rounds, **more)
            if n == 1:
                self.gate(b, h, 2, merge_id="m")
            with self.subTest(n=n):
                self.assertEqual(self.looks(self.by_step(self.read())[n]), {k: v for k, v in want.items() if v is not False})
        # a gate of another merge on a judged head: one made before the round is that look, a later one is a look with no verdict
        b = self.step(5)
        loop = self.landing(b, [(h, 2, {"merge_id": "m1", "at": 1798448500})])   # 09:01:40 UTC
        self.gate(b, h, 5, merge_id="m0")
        self.assertEqual(self.looks(self.by_step(self.read())[5]), {"scored": True, "looks": 1, "found": 2})
        self.gate(b, h, 5, merge_id="m2", at="2026-12-28T09:30:00+0000")
        self.assertEqual(self.looks(self.by_step(self.read())[5]), {"looks": 1, "unscored": 1, "found": None})
        # a round on the ref alone, in its writers' shapes, is one look with its own gate
        lost, zero = {"unscored": 1, "found": None}, {"scored": True, "looks": 1}
        for n, (gave, text, want) in enumerate((
                (2, "round 1 found=0 tip=%s source=finish", lost), (2, "round 1 found=0 reviewed=%s source=build review=landing", lost),
                (0, "replayed-round 1 found=0 tip=%s source=finish", zero),   # the gate says what was sent: nothing, twice proved
                (0, "round 1 found=2 tip=%s source=finish", lost), (0, "round 1 tip=%s source=finish", lost),   # a count that belies it, and none
                (0, "round 1 found=0 tip=" + "f" * 12 + " source=finish", zero)), 6):   # a commit after the gate moved the tip: the session joins them
            b = self.step(n)
            self.gate(b, h, gave, merge_id="m", run=br._run_mark("gone"))
            self.gate(b, h, gave, merge_id="m", host="h1")   # a copy that names no session is a copy still
            self.trailer(b, (text % h[:12] if "%s" in text else text) + " session=gone", at=1798449000)
            with self.subTest(n=n):
                self.assertEqual(self.looks(self.by_step(self.read())[n]), want)
        self.assertEqual(loop["rounds"][0]["found"], 2)

    def test_s32_a_reused_branch_keeps_a_healthy_root(self):
        """What is another work's, or no one's, leaves the root beside it in."""
        branch, mine = "claude/h/reused", "a" * 24
        for undrawn in (False, True):   # a second landing of the same work, then one of a step the draw never decided
            with self.subTest(undrawn=undrawn):
                self.rows, self.extra, self.pulls = [], [], {}
                other = "b" * 24 if undrawn else mine
                if undrawn:
                    r0 = self.row(branch, None, step=S2)
                    self.rows.append(self._loop(branch, r0["session"], [{"round": 1, "reviewed": r0["reviewed"], "found": 1}], original_id=other, build_tip="4" * 40))
                first = self.row(branch, "treatment", step=S1, session="s-mine")
                prs = [self.merge_pr(branch, head_sha=x * 40) for x in "12"]
                self.finisher((branch, mine, "3" * 40, prs[0]), (branch, other, "4" * 40, prs[1]))
                self.rows.append(self._loop(branch, "s-mine", [{"round": 1, "reviewed": first["reviewed"], "found": 1}], original_id=mine, build_tip="3" * 40))
                self.landing(branch, [("1" * 40, 2, {})], original_id=mine, build_tip="3" * 40)
                self.landing(branch, [("2" * 40, 5, {})], session="s2", **({"steps": "doc=docs/plan.md steps=S2"} if undrawn else {"original_id": other, "build_tip": "4" * 40}))
                got = self.read()
                self.assertEqual(got["not_followed"]["count"], 0, got["not_followed"])
                self.assertEqual(self.looks(got["roots"][0]), {"scored": True, "looks": 1, "found": 2} if undrawn else {"scored": True, "looks": 2, "found": 7})
        self.trailer(branch, "round 1 session=gone source=build review=landing reviewed=" + "1" * 12)   # its own head, as a vendor's trailer keeps it
        self.assertEqual(self.looks(self.read()["roots"][0]), {"looks": 1, "unscored": 1, "found": None})
        self.extra.pop()
        self.gate(branch, None, skipped="covered")   # a skip line never says what it skipped
        got = self.read()
        self.assertEqual((self.looks(got["roots"][0]), got["coverage"]["loose_skips"]), ({"scored": True, "looks": 1, "found": 2}, 1))
        self.assertIn("nothing places 1 skips and 0 holds", self.call())

    def test_s32_the_landing_findings_stop(self):
        arm = br.arm_scores()

        def stop(t, tn, c, cn, **more):
            def side(name, k, n):
                return [{"arm": name, "landed": False, "aged": False, "gated": True, "landing_scored": True, "landing_found": k if not i else 0, **more} for i in range(n)]
            got = arm.stops_of(side("treatment", t, tn) + side("control", c, cn))[1]
            return got["verdict"], got["worse"]
        for args, want in (((8, 6, 6, 6), ("go", False)), ((9, 6, 6, 6), ("stop", True)), ((1, 5, 0, 5), ("stop", True)), ((0, 5, 0, 5), ("go", False)),
                           ((4, 5, 4, 7), ("stop", True)), ((20, 15, 5, 5), ("go", False)), ((9, 4, 1, 9), ("thin", True)), ((0, 4, 1, 9), ("thin", False)),
                           ((3, 5, 0, 0), ("unknown", None)), ((0, 0, 3, 5), ("unknown", None))):
            self.assertEqual(stop(*args), want, args)
        self.assertEqual(stop(9, 6, 0, 6, gated=False), ("unknown", None))   # neither another path's roots nor one with a gap
        self.assertEqual(stop(9, 6, 0, 6, landing_scored=False), ("unknown", None))
        for n in range(1, 11):   # exact thirds through the verb: 4 over 5 against 3 over 5 passes, one finding more trips
            self.landing(self.step(n, "control" if n > 5 else "treatment"), [("%040x" % (0xfed000 + n), int(n < 5 or 5 < n < 9), {})])
        got = self.read()
        self.assertEqual((got["stops"][1]["treatment"], got["stops"][1]["control"], got["stops"][1]["verdict"]), ([4, 5], [3, 5], "go"))
        self.rows[1]["rounds"][0]["found"] = 9   # a build's finding moves no landing figure
        self.assertEqual(self.read()["stops"][1], got["stops"][1])
        self.rows[2]["rounds"][0]["found"] = 2
        got = self.read()
        self.assertEqual(got["stops"][1]["verdict"], "stop")
        self.assertIn("the gated landing findings stop tripped", got["bars_a_go"])
        self.assertNotIn("landing reviews", json.dumps(got["unavailable"]))


if __name__ == "__main__":
    unittest.main()
