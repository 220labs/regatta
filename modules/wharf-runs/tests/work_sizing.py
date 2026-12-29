"""Planning pair and advisory ceiling regressions; called by test_wharf.sh in its fixture."""
import json
import hashlib
import contextlib
import io
import os
import plistlib
import re
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

B, T = Path(sys.argv[1]), Path(sys.argv[2])
sys.argv = sys.argv[:1]
sys.path.insert(0, str(B))
sys.path.insert(0, str(B.parents[1] / "regatta/tests"))
import own_config  # noqa: E402
own_config.own(T, "test_wharf")
import blueprintlib as bp  # noqa: E402
import runwhy as rw  # noqa: E402
size = bp.size_reader()
import limit_values  # noqa: E402


# The actual pre-S2 Fleet.write, frozen here so moving/shallow main refs cannot replace the compatibility fixture.
PRE_S2_WRITE = r'''
def write(self, entries, why):
        """The commit of ENTRIES, every step checked (_sha): Unreachable, never an empty sha."""
        lines = []
        keys = sorted(entries)
        if keys:
            # one `hash-object --stdin-paths` for every entry, not a process each (the fourth review's item 15);
            # --no-filters: the bytes as written, never a host's own attributes or autocrlf (S2a review, item 7.5)
            with tempfile.TemporaryDirectory(prefix="queue-write.") as d:
                paths = []
                for i, k in enumerate(keys):
                    paths.append(os.path.join(d, "%d.json" % i))
                    with open(paths[-1], "w") as f:
                        f.write(json.dumps(entries[k], indent=1, sort_keys=True) + "\n")
                r = self.git("hash-object", "-w", "--no-filters", "--stdin-paths", input="\n".join(paths) + "\n")
            blobs = r.stdout.split()
            if r.returncode != 0 or len(blobs) != len(keys) or not all(SHA.fullmatch(x) for x in blobs):
                raise Unreachable("the cache clone could not write the entries (%s)" % ((r.stderr.strip().splitlines() or ["exit %d" % r.returncode])[-1][:160]))
            lines = ["100644 blob %s\t%s.json" % (b, k) for b, k in zip(blobs, keys)]
        top = []
        if lines:
            sub = _sha(self.git("mktree", input="\n".join(lines) + "\n"), "the queue's tree")
            top.append("040000 tree %s\tqueue" % sub)
        if True:   # always, {} included: a commit without it is an older writer's (register_copy)
            blob = _sha(self.git("hash-object", "-w", "--stdin", input=json.dumps(self.retirements, sort_keys=True) + "\n"),
                        "the retirement register")
            top.append("100644 blob %s\tretired.json" % blob)
        if self.removals:
            # S14: the departures any host reads, carried from the base and grown by this write's (do())
            blob = _sha(self.git("hash-object", "-w", "--no-filters", "--stdin",
                                 input="".join(json.dumps(x, sort_keys=True) + "\n" for x in self.removals)),
                        "the removal log")
            top.append("100644 blob %s\t%s" % (blob, REMOVALS_FILE))
        if self.leases:
            # S1: the high-water lease numbers, carried from the base and raised by this write's claims (do())
            blob = _sha(self.git("hash-object", "-w", "--no-filters", "--stdin",
                                 input=json.dumps(self.leases, sort_keys=True) + "\n"), "the lease numbers")
            top.append("100644 blob %s\t%s" % (blob, LEASES_FILE))
        log = self.log_tree()
        if log:
            top.append("040000 tree %s\t%s" % (log, LOG_DIR))
        root = _sha(self.git("mktree", input="\n".join(top) + ("\n" if top else "")), "the root tree")
        # a nonce in every commit: two writes of the same tree in the same second (two claims of one entry
        # on one host) were one sha, and git called the second push up to date before it checked the lease
        return _sha(self.git("commit-tree", root, "-m", "%s\n\nwrite %s" % (why, uuid.uuid4().hex)), "the commit")
'''


# what a peer may raise while planning, none of it a malformed record: a slow git, a broken peer, a strict decode, a core's exit
PLANNING_CRASHES = (subprocess.TimeoutExpired(["git"], 30), AttributeError("no such reader"),
                    UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte"), SystemExit(2))


class WorkSizing(unittest.TestCase):
    def setUp(self):
        self.box = tempfile.TemporaryDirectory(dir=T)
        self.addCleanup(self.box.cleanup)
        self.root = Path(self.box.name)
        self.cfg = self.root / "config"
        (self.cfg / "wharf-runs").mkdir(parents=True)
        self.repo = self.root / "shop"
        self.repo.mkdir()
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        (self.repo / "docs").mkdir()
        self.doc = self.repo / "docs/plan.md"
        self.env = dict(os.environ, REGATTA_CONFIG=str(self.cfg))

    def cli(self, *args):
        return subprocess.run([sys.executable, str(B / "wharf"), *map(str, args)], env=self.env,
                              capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)

    def git(self, *args):
        p = subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=test", "-c", "user.email=t@t", *args],
                           capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL, check=True)
        return p.stdout.strip()

    def history(self, branch, work):
        records = self.root / "Library/Logs/claude-weekly/run-seed-runs"
        records.mkdir(parents=True, exist_ok=True)
        (records / "historical-work.json").write_text(json.dumps(dict(repo=str(self.repo), branch=branch, work=work)))

    def plan(self, fields):
        return ("# Example\n\n## Action plan\n\n"
                "- **S1 — build** · session `worker` | project `shop` · " + fields + " · status: not started\n")

    def read(self, fields, ceiling="shop:shadow"):
        self.doc.write_text(self.plan(fields))
        (self.cfg / "wharf-runs/bundle-units").write_text(ceiling)
        return self.cli("check", self.doc, "--json")

    def test_legacy_unknown_and_unchanged_warning(self):
        r = self.read("lines: 1200")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        d = json.loads(r.stdout)
        self.assertIn("past the step rule", d["warnings"][0])
        s = d["steps"][0]["sizing"]
        self.assertEqual((s["code"], s["tests"], s["units"]), (None, None, None))
        self.assertEqual(s["shadow"], dict.fromkeys(("1", "2", "3")))
        self.assertIsNone(size.estimate_pair({"lines": 0}))

    def test_dispatch_freezes_selected_steps_and_reseed_keeps_identity(self):
        text = "Task: Build S1 of docs/plan.md\nSteps: S1, S2 of docs/plan.md\n"
        plan = self.plan("lines: 420 · test_lines: 240 · doc_lines: 30") + (
            "- **S2 — next** · session `worker` | project `shop` · lines: 100 · test_lines: 40 · status: not started\n")
        with patch.object(bp, "bundle_limit", return_value="shadow"):
            seeded = rw.seed_work(text, str(self.repo))
            self.assertEqual(rw.seed_work(seeded, str(self.repo)), seeded)
            w = rw.work_record(seeded, str(self.repo), lambda _: plan, at=10)
            self.assertEqual((w["planned"]["code"], w["planned"]["tests"], w["planned"]["doc_lines"]), (270, 280, 30))
            self.assertEqual(w["members"], ["docs/plan.md#S1", "docs/plan.md#S2"])
            self.assertEqual(w["kind"], "step")
            self.assertEqual(w["first_put_at"], 10)
            self.assertEqual(rw.estimate_header(w), "Estimate: code=270 tests=280")
            later = rw.work_record(text, str(self.repo), lambda _: "", previous=w, at=20)
            self.assertEqual(later, w)
            later["members"].append("mutation")
            self.assertEqual(len(w["members"]), 2)
            reseed = rw.work_record(text, str(self.repo), lambda _: plan, at=30)
            self.assertEqual((reseed["original_id"], reseed["bundle_id"]), (w["original_id"], w["bundle_id"]))
            titled = rw.work_record("Task: Build S1 of docs/plan.md: The first step\n", str(self.repo), lambda _: plan)
            self.assertEqual(titled["members"], ["docs/plan.md#S1"])
            self.assertEqual(titled["planned"]["code"], 210)

    def test_trusted_headers_and_unknown_pairs(self):
        text = ("Task: fix\nIssue: example/logbook#12 [k12]\nRider: example/logbook#13 [k13]\n"
                "Estimate: code=100 tests=220\nEstimate-Source: bug-prior\n    | Estimate: code=0 tests=0\n"
                "```\nRider: example/logbook#99\n```\n")
        with patch.object(bp, "bundle_limit", return_value="2"):
            w = rw.work_record(text, str(self.repo), at=1)
            self.assertEqual(w["members"], ["example/logbook#12 [k12]", "example/logbook#13 [k13]"])
            self.assertEqual(w["planned"]["source"], "bug-prior")
            self.assertEqual((w["planned"]["code"], w["planned"]["tests"]), (100, 220))
            self.assertEqual(w["planned"]["ceiling"], "2")
            # A returned Left rider stays a member of the original dispatched bundle.
            left = text + "Left: example/logbook#13 [k13] — unresolved\n"
            self.assertEqual(rw.work_record(left, str(self.repo), previous=w), w)
            for estimate in ("", "Estimate: code=-1 tests=2\n", "    | Estimate: code=1 tests=2\n",
                             "Estimate: code=1 tests=2\nEstimate: code=3 tests=4\n"):
                unknown = rw.work_record("Task: fix\nIssue: example/logbook#12\n" + estimate, str(self.repo))
                self.assertIsNone(unknown["planned"]["code"])
                self.assertIsNone(unknown["planned"]["tests"])
                self.assertEqual(rw.estimate_header(unknown), "Estimate: unknown")

    def test_explicit_step_identity_survives_an_absent_keel(self):
        import common
        q = common.load_source("no_keel_work_queue", str(B / "dispatch-queue"))
        tool = common.tool
        read = unittest.mock.Mock(return_value=self.plan("lines: 70 · test_lines: 20"))
        with patch.object(common, "tool", side_effect=lambda name: None if name == "keel" else tool(name)):
            one = rw.work_record("Task: Build the next item\nSteps: S1 of docs/plan.md\n", str(self.repo), read, at=10)
            two = rw.work_record("Task: Build the next item\nSteps: S2 of docs/plan.md\n", str(self.repo), read, at=20)
            titled = rw.work_record("Task: Build S2 of docs/plan.md: Next\n", str(self.repo), read)
            combined = rw.work_record("Steps: S1, S2 of docs/plan.md\n", str(self.repo), read)
            estimated = rw.work_record("Steps: S2 of docs/plan.md\nEstimate: code=900 tests=110\n", str(self.repo))
        read.assert_not_called()
        self.assertEqual((one["kind"], two["kind"]), ("step", "step"))
        self.assertNotEqual(one["original_id"], two["original_id"])
        self.assertNotEqual(one["bundle_id"], two["bundle_id"])
        self.assertEqual(titled["members"], ["docs/plan.md#S2"])
        self.assertEqual(combined["members"], ["docs/plan.md#S1", "docs/plan.md#S2"])
        self.assertIsNone(two["planned"]["code"])
        self.assertEqual(two["planned"]["source"], "unknown")
        old = dict(id="old", repo=str(self.repo), state="ended", branch="claude/laptop/2026-12-20-same", work=one)
        entries = {"shop--same": old}
        q.apply_op(entries, dict(op="put", key="shop--same", entry=dict(old, id="new", state="queued", work=estimated)))
        self.assertEqual(entries["shop--same"]["work"], estimated)

    def test_frontmatter_keeps_requirements_and_invalid_needs_visible(self):
        import common
        wharf = common.load_source("sizing_wharf", str(B / "wharf"))
        for needs in ("laptop-store", "chrome,linux", "BAD!"):
            text = "---\nneeds: %s\n---\nTask: build\n" % needs
            seeded = rw.seed_work(text, str(self.repo))
            self.assertTrue(seeded.startswith("---\nneeds: %s\n---\nWork: " % needs))
            self.assertEqual(wharf.brief_needs(seeded), wharf.brief_needs(text))
            self.assertEqual(rw.seed_work(seeded, str(self.repo)), seeded)

    def test_step_paths_and_legacy_history_do_not_depend_on_keel(self):
        import common
        tool = common.tool
        canonical = rw.work_record("Steps: S1 of docs/plan.md\nEstimate: code=50 tests=110\n",
                                   str(self.repo), at=10)
        legacy = json.loads(json.dumps(canonical))
        legacy["members"] = ["./docs/plan.md#S1"]
        legacy["original_id"] = legacy["bundle_id"] = hashlib.sha256(
            (common.repo_key(str(self.repo)) + "\n" + legacy["members"][0]).encode()).hexdigest()[:24]
        archive = rw.work_history({}, {"first": dict(repo=str(self.repo), branch="old", work=legacy)})
        for absent in (True, False):
            for spelling in ("docs/plan.md", "./docs/plan.md", "docs/sub/../plan.md", str(self.doc), str(Path("~") / "shop/docs/plan.md")):
                with self.subTest(absent=absent, spelling=spelling), \
                     patch.dict(os.environ, HOME=str(self.root)), \
                     patch.object(common, "tool", side_effect=lambda name: None if absent and name == "keel" else tool(name)), \
                     patch.object(rw, "shared_work_rows", return_value=list(archive.values())), \
                     patch.object(rw.Path, "home", return_value=self.root / "another-user"):
                    text = "Steps: S1 of %s\nEstimate: code=900 tests=110\n" % spelling
                    current = rw.work_record(text, str(self.repo), at=20)
                    self.assertEqual(current["members"], canonical["members"])
                    self.assertEqual(current["original_id"], canonical["original_id"])
                    self.assertEqual(rw.earlier_work(str(self.repo), "reseed", current), legacy)
                    self.assertEqual(rw.work_record(rw.seed_work(text, str(self.repo)), str(self.repo)), legacy)
        # A normalized first seed without Keel also survives a later installation.
        with patch.object(common, "tool", side_effect=lambda name: None if name == "keel" else tool(name)):
            first = rw.work_record("Steps: S1 of ./docs/plan.md\nEstimate: code=50 tests=110\n", str(self.repo), at=10)
        self.assertEqual(first, canonical)
        with patch.object(rw, "shared_work_rows", return_value=[dict(repo=str(self.repo), work=first)]):
            self.assertEqual(rw.earlier_work(str(self.repo), "installed", current), first)

    def test_rewritten_next_task_discards_stale_work_but_retry_keeps_it(self):
        branch = "claude/laptop/2026-12-20-rewritten"
        path = self.repo / "docs/handoff/2026-12-20-rewritten.md"
        path.parent.mkdir()
        text = "Task: first\nEstimate: code=50 tests=110\n"
        original = rw.work_record(text, str(self.repo), at=10)
        identity = {k: original[k] for k in ("version", "original_id", "bundle_id", "kind", "members")}
        self.git("checkout", "-b", branch)
        for header in (identity, original):
            retry = "Work: " + json.dumps(header) + "\n" + text.replace("code=50", "code=900")
            with patch.object(rw, "shared_work_rows", return_value=[dict(repo=str(self.repo), work=original)]), \
                 patch.object(rw.time, "time", return_value=20):
                path.write_text(retry)
                self.git("add", ".")
                self.git("commit", "--allow-empty", "-qm", "same task retry")
                self.assertEqual(rw.branch_work(str(self.repo), branch), original)
                changed = retry.replace("Task: first", "Task: next")
                path.write_text(changed)
                self.git("add", ".")
                self.git("commit", "-qm", "rewritten next task")
                actual = rw.branch_work(str(self.repo), branch)
                self.assertEqual(rw.branch_work(str(self.repo), branch, previous=original), actual)
                self.assertEqual(actual["members"], [rw.task_member("next")])
                self.assertNotEqual(actual["original_id"], original["original_id"])
                self.assertEqual((actual["planned"]["code"], actual["first_put_at"]), (900, 20))
                reseeded = rw.seed_work(changed, str(self.repo))
                self.assertEqual(rw.work_record(reseeded, str(self.repo))["members"], [rw.task_member("next")])

    def test_primary_and_linked_checkout_paths_match_without_keel(self):
        import common
        self.doc.write_text(self.plan("lines: 70 · test_lines: 20"))
        self.git("add", ".")
        self.git("commit", "-qm", "plan")
        linked = self.repo / ".claude" / "worktrees" / "build"
        sibling = self.repo / ".claude" / "worktrees" / "peer"
        for root in (linked, sibling):
            self.git("worktree", "add", "--detach", str(root), "HEAD")
        tool = common.tool
        with patch.object(common, "tool", side_effect=lambda name: None if name == "keel" else tool(name)):
            text = "Steps: S1 of docs/plan.md\nEstimate: code=50 tests=10\n"
            first = rw.work_record(text, str(linked), at=10)
            # Recover an already published, noncanonical absolute identity as well.
            legacy = dict(first, members=[str(self.doc) + "#S1"])
            legacy["original_id"] = legacy["bundle_id"] = hashlib.sha256(
                (common.repo_key(str(linked)) + "\n" + legacy["members"][0]).encode()).hexdigest()[:24]
            for root in (self.repo, linked, sibling):
                for doc in (self.doc, linked / "docs/plan.md", sibling / "docs/plan.md"):
                    with self.subTest(root=root, doc=doc):
                        later = rw.work_record("Steps: S1 of %s\nEstimate: code=900 tests=10\n" % doc, str(root), at=20)
                        self.assertEqual(later["original_id"], first["original_id"])
                        for archived in (first, legacy):
                            with patch.object(rw, "shared_work_rows", return_value=[dict(repo=str(self.repo), work=archived)]):
                                self.assertEqual(rw.earlier_work(str(root), "reseed", later), archived)

    def test_changed_brief_unpark_compares_carried_work_with_selected_intent(self):
        import common
        q = common.load_source("changed_brief_work_queue", str(B / "dispatch-queue"))
        branch = "claude/laptop/2026-12-20-changed"
        brief = self.root / "selected.md"
        text = "Task: first\nEstimate: code=50 tests=10\n"
        first = rw.work_record(text, str(self.repo), at=10)
        cur = dict(work=first, state=q.PARKED, park=dict(wake="person"), job_id="job", step=1, history=[])
        self.assertEqual(q.ledger_unpark(cur, dict(person=True, changed_brief=True), q.PARKED, 20), (True, "queued"))
        brief.write_text("Work: " + json.dumps(first) + "\n" + text.replace("code=50", "code=900"))
        with patch.object(rw, "read_brief", wraps=rw.read_brief) as read, \
             patch.object(rw, "shared_work_rows", return_value=[dict(repo=str(self.repo), work=first)]), \
             patch.object(rw.time, "time", return_value=20):
            self.assertEqual(rw.branch_work(str(self.repo), branch, previous=cur["work"], brief=str(brief)), first)
            brief.write_text(brief.read_text().replace("Task: first", "Task: next"))
            changed = rw.branch_work(str(self.repo), branch, previous=cur["work"], brief=str(brief))
        self.assertEqual(read.call_count, 2)
        self.assertEqual(changed["members"], [rw.task_member("next")])
        self.assertNotEqual(changed["original_id"], first["original_id"])
        self.assertEqual((changed["planned"]["code"], changed["first_put_at"]), (900, 20))

    def test_command_steps_keep_distinct_identities_without_keel(self):
        import common
        q = common.load_source("command_step_work_queue", str(B / "dispatch-queue"))
        keel = common.load_source("command_step_keel", str(common.tool("keel")))
        tool = common.tool
        commands = ("Run `keel step docs/plan.md {sid} done --stamp`.",
                    "Run `python3 modules/keel/bin/keel step `docs/plan.md` {sid} done`.",
                    "Until green, then `keel step docs/plan.md {sid} done`.")
        ignored = ("Never run `keel step docs/plan.md S99 done`.\n"
                   "Do not run `python3 modules/keel/bin/keel step docs/plan.md S98 done`.\n"
                   "    keel step docs/plan.md S97 done\n> keel step docs/plan.md S96 done\n"
                   "```\nkeel step docs/plan.md S95 done\n```\n"
                   "The threads, as the lookout read them:\nkeel step docs/plan.md S94 done\n")
        for command in commands:
            for absent in (True, False):
                with self.subTest(command=command, absent=absent), \
                     patch.object(common, "tool", side_effect=lambda name: None if absent and name == "keel" else tool(name)):
                    one, two = [rw.work_record("Task: Build the next item\n" + command.format(sid=sid) +
                                "\nEstimate: code=%d tests=10\n" % code + ignored, str(self.repo), at=at)
                                for sid, code, at in (("S1", 50, 10), ("S2", 900, 20))]
                    self.assertEqual(one["members"], ["docs/plan.md#S1"])
                    self.assertEqual(two["members"], ["docs/plan.md#S2"])
                    self.assertEqual(keel.brief_steps(rw.own_lines(command.format(sid="S2") + "\n" + ignored)),
                                     [("docs/plan.md", "S2")])
                    old = dict(id="old", repo=str(self.repo), state="ended", branch="claude/laptop/2026-12-20-same", work=one)
                    entries = {"shop--same": old}
                    q.apply_op(entries, dict(op="put", key="shop--same", entry=dict(old, id="new", state="queued", work=two)))
                    self.assertEqual(entries["shop--same"]["work"], two)

    def test_enqueue_unavailable_planning_still_runs_existing_checks(self):
        import common
        q = common.load_source("unknown_enqueue_work_queue", str(B / "dispatch-queue"))
        branch = "claude/laptop/2026-12-20-ambiguous"
        first = rw.work_record("Task: first\nEstimate: code=50 tests=10\n", str(self.repo), at=10)
        other = rw.work_record("Task: next\nEstimate: code=900 tests=10\n", str(self.repo), at=20)
        archive = [dict(repo=str(self.repo), branch=branch, work=w) for w in (first, other)]
        loader = common.load_source
        checked = unittest.mock.Mock(return_value="regression guard after planning")
        values = dict(host_name="laptop", session_unattended=False, caller_unattended=False,
                      raise_refusal=None, vendor_login_refusal=None, features={}, berth_candidates=(["laptop"], {}),
                      fleet_hosts=["laptop"], eligibility=None, is_unattended_new_step=(False, False, True),
                      wip_limit_hold=None, records=[], branch_live_here=False, ledger_ready=(False, ""))
        with contextlib.ExitStack() as stack:
            for name, value in values.items():
                stack.enter_context(patch.object(q, name, return_value=value))
            stack.enter_context(patch.object(q, "route", return_value=(SimpleNamespace(name="local=_spawn"), False)))
            stack.enter_context(patch.object(q, "bad_args", checked))
            stack.enter_context(patch.object(common, "load_source", side_effect=lambda name, path: rw if name == "queue_work" else loader(name, path)))
            stack.enter_context(patch.object(rw, "shared_work_rows", return_value=archive))
            stack.enter_context(patch.object(rw.Path, "home", return_value=self.root / "another-user"))
            stack.enter_context(patch.dict(os.environ, DISPATCH_WORK=""))
            args = ["enqueue", "--repo", str(self.repo), "--branch", branch, "--pin", "laptop"]
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(q.main(args), 1, err.getvalue())
            self.assertIsNone(checked.call_args.args[0]["work"])
            self.assertIn("observation unknown", err.getvalue())
            checked.reset_mock()
            with patch.dict(os.environ, DISPATCH_WORK=json.dumps(dict(first, version=2))), \
                 contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(q.main(args), 2)   # refused by name, never the catch-all's exit 5
            checked.assert_not_called()
            with patch.dict(os.environ, DISPATCH_WORK="{torn"), \
                 contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(q.main(args), 2)
            checked.assert_not_called()
            for crash in PLANNING_CRASHES:
                checked.reset_mock()
                with self.subTest(type(crash).__name__), patch.object(rw, "branch_work", side_effect=crash), \
                     contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(q.main(args), 1)
                    self.assertIsNone(checked.call_args.args[0]["work"])

    def test_missing_brief_uses_current_entry_and_refuses_ambiguous_branch_history(self):
        branch = "claude/laptop/2026-12-20-missing"
        self.doc.write_text(self.plan("lines: 70 · test_lines: 20"))
        self.git("checkout", "-b", branch)
        self.git("add", ".")
        self.git("commit", "-qm", "prepared without local intent")
        one = rw.work_record("Steps: S1 of docs/plan.md\nEstimate: code=50 tests=110\n", str(self.repo), at=10)
        two = rw.work_record("Steps: S2 of docs/plan.md\nEstimate: code=900 tests=110\n", str(self.repo), at=20)
        row = lambda w: dict(repo=str(self.repo), branch=branch, work=w)
        archive = list(rw.work_history({}, {"one": row(one), "two": row(two)}).values())
        with patch.object(rw.Path, "home", return_value=self.root / "another-user"):
            with patch.object(rw, "shared_work_rows", return_value=archive + [dict(row(two), state="queued")]):
                self.assertEqual(rw.branch_work(str(self.repo), branch), two)
            clocked = dict(two, first_put_at=1, planned=dict(two["planned"], code=901))
            for archived_branch in (branch, "claude/buildbox/2026-12-19-original"):
                history = [dict(r, branch=archived_branch) for r in archive]
                with patch.object(rw, "shared_work_rows", return_value=history + [dict(row(clocked), state="queued")]):
                    self.assertEqual(rw.branch_work(str(self.repo), branch), two)
            with patch.object(rw, "shared_work_rows", return_value=archive):
                with self.assertRaisesRegex(ImportError, "ambiguous"):
                    rw.branch_work(str(self.repo), branch)
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    self.assertEqual(rw.main(["work", "--repo", str(self.repo), "--branch", branch]), 0)
                self.assertIsNone(json.loads(out.getvalue()))
                # Explicit transport identifies S2 even when local preparation is unavailable.
                self.assertEqual(rw.branch_work(str(self.repo), branch, previous=two), two)

    def test_full_repository_key_scopes_identities_and_queue_inheritance(self):
        import common
        text = "Steps: S1 of docs/plan.md\nEstimate: code=50 tests=110\n"
        one = rw.work_record(text, "team-a/shop")
        two = rw.work_record(text.replace("code=50", "code=900"), "team-b/shop")
        self.assertNotEqual(one["original_id"], two["original_id"])
        self.assertNotEqual(one["bundle_id"], two["bundle_id"])
        # Even legacy/colliding IDs cannot transport an observation between repos.
        two["original_id"] = one["original_id"]
        q = common.load_source("sizing_scoped_queue", str(B / "dispatch-queue"))
        old = dict(id="old", key="shop--same", branch="claude/laptop/2026-12-20-same", repo="team-a/shop",
                   state="ended", work=one)
        new = dict(old, id="new", repo="team-b/shop", state="queued", work=two)
        entries = {old["key"]: old}
        changed, _ = q.apply_op(entries, dict(op="put", key=old["key"], entry=new))
        self.assertTrue(changed)
        self.assertEqual(entries[old["key"]]["work"], two)

    def test_task_text_never_reaches_the_fleet_refs(self):
        # Round 4's item 1: a guarded repo's Task words never leave the Mac, and work.json is on every host's clone.
        import common
        q = common.load_source("task_text_queue", str(B / "dispatch-queue"))
        text = "Task: rotate the private-vendor contract terms\nEstimate: code=50 tests=110\n"
        work = rw.work_record(text, str(self.repo), at=10)
        self.assertEqual(work["members"], [rw.task_member("rotate the private-vendor contract terms")])
        self.assertTrue(work["members"][0].startswith("task:"))
        home = self.root / "queue.git"
        subprocess.run(["git", "init", "-q", "--bare", str(home)], check=True)
        fleet = q.Fleet(str(home))
        fleet.clone = self.root / "writer/clone.git"
        fleet.ensure()
        tip = fleet.write({"shop--t": dict(repo=str(self.repo), branch="claude/laptop/2026-12-21-t", work=work)}, "put")
        self.assertEqual(fleet.push(tip, "")[0], "ok")
        dump = subprocess.run(["git", "-C", str(home), "log", "-p", "--all"], capture_output=True, text=True).stdout
        self.assertIn(work["original_id"], dump)
        self.assertNotIn("private-vendor", dump)

    def test_issue_prose_never_leaves_and_the_key_is_no_identity(self):
        # The landing review: members reach every host's clone; a bug's family is its qualified reference, whatever its key.
        made = lambda text: rw.work_record(text + "\nEstimate: code=50 tests=110\n", str(self.repo), at=10)
        work = made("Issue: Acme/app#45 [k45] the salary export leaks\nRider: acme/app#46 - contract terms\nRider: see the salary note")
        self.assertEqual(work["members"][:2], ["Acme/app#45 [k45]", "acme/app#46"])
        self.assertRegex(work["members"][2], r"^issue:[0-9a-f]{24}$")
        keyed, bare, other = made("Issue: x/y#12 [k12]"), made("Issue: X/y#12"), made("Issue: x/y#13 [k12]")
        self.assertEqual((keyed["original_id"], keyed["bundle_id"]), (bare["original_id"], bare["bundle_id"]))
        self.assertNotEqual(keyed["original_id"], other["original_id"])
        self.assertEqual(rw.work_record("Issue: x/y#12\nEstimate: code=900 tests=1\n", str(self.repo), previous=keyed), keyed)

    def test_briefs_that_state_no_outcome_take_the_branch(self):
        made = lambda text, branch: rw.work_record(text, str(self.repo), at=10, fallback=branch)
        one = made("**Task:** rotate keys\nEstimate: code=50 tests=1\n", "claude/laptop/2026-12-23-one")
        two = made("- Task: another thing\nEstimate: code=900 tests=1\n", "claude/laptop/2026-12-23-two")
        self.assertNotEqual(one["original_id"], two["original_id"])
        self.assertEqual(one["members"], [rw.task_member("claude/laptop/2026-12-23-one")])

    def test_a_lagging_local_branch_reads_origins_brief(self):
        branch = "claude/laptop/2026-12-23-lag"
        self.git("commit", "--allow-empty", "-qm", "base")
        self.git("branch", branch)
        brief = self.repo / "docs/handoff/2026-12-23-lag.md"
        brief.parent.mkdir()
        brief.write_text("Task: real thing\nEstimate: code=10 tests=20\n")
        self.git("add", ".")
        self.git("commit", "-qm", "seed")
        self.git("update-ref", "refs/remotes/origin/" + branch, "HEAD")
        with patch.object(rw, "shared_work_rows", return_value=[]), patch.object(rw.Path, "home", return_value=self.root):
            work = rw.branch_work(str(self.repo), branch)
        self.assertEqual((work["members"], work["planned"]["code"]), ([rw.task_member("real thing")], 10))

    def test_seed_keeps_an_unclosed_frontmatter_and_reads_the_cache_offline(self):
        text = "---\nTask: fix a thing\nmore\n"
        with patch.object(rw, "shared_work_rows", return_value=[]) as rows:
            self.assertEqual(rw.seed_work(text, str(self.repo)), text)
            rw.seed_work("Task: fix a thing\n", str(self.repo), cached=True)
        self.assertIs(rows.call_args.args[2], True)
        import common
        q = common.load_source("offline_seed_queue", str(B / "dispatch-queue"))
        store = q.Fleet(str(self.root / "absent.git"))
        store.clone = self.root / "offline/clone.git"
        loader = common.load_source
        with patch.object(common, "load_source", side_effect=lambda n, p: q if n == "work_queue_history" else loader(n, p)), \
             patch.object(q, "route", return_value=(store, False)), patch.object(store, "cached", return_value=""), \
             patch.object(q.Fleet, "fetch", side_effect=AssertionError("fetched")):
            self.assertEqual(rw.shared_work_rows(str(self.repo), "", cached=True), [])

    def fleet_with(self, name):
        import common
        q = common.load_source(name, str(B / "dispatch-queue"))
        home = self.root / "queue.git"
        subprocess.run(["git", "init", "-q", "--bare", str(home)], check=True)
        fleet = q.Fleet(str(home))
        fleet.clone = self.root / "writer/clone.git"
        fleet.ensure()
        stack = contextlib.ExitStack()
        stack.enter_context(patch.object(q, "logdir", return_value=self.root / "log"))
        stack.enter_context(patch.object(q, "qdir", return_value=self.root / "queue-state"))
        stack.enter_context(patch.object(q.time, "sleep"))
        self.addCleanup(stack.close)
        put = lambda word: {"op": "put", "key": "shop--" + word, "entry": dict(
            id=word * 8, key="shop--" + word, repo=str(self.repo), branch="claude/laptop/2026-12-23-" + word, state="queued",
            priority="normal", queued_at=1, event_at=1, put_at=1, attempts=0, args=[], env={},
            work=rw.work_record("Task: %s\nEstimate: code=50 tests=1\n" % word, str(self.repo), at=10))}
        return q, fleet, put

    def torn(self, fleet, ref):
        """REF's tip with its work.json replaced by bytes that do not parse, published as another host's write would be."""
        git = lambda *a, **kw: fleet.git(*a, **kw).stdout.strip()
        subprocess.run(["git", "--git-dir=%s" % fleet.clone, "fetch", "-q", fleet.url, "+%s:refs/torn" % ref], check=True)
        blob = git("hash-object", "-w", "--stdin", input="{torn")
        rows = [r for r in git("ls-tree", "refs/torn").splitlines() if not r.endswith("\twork.json")]
        tree = git("mktree", input="\n".join(rows + ["100644 blob %s\twork.json" % blob]) + "\n")
        tip = git("commit-tree", tree, "-m", "torn")
        subprocess.run(["git", "--git-dir=%s" % fleet.clone, "push", "-q", "-f", fleet.url, "%s:%s" % (tip, ref)], check=True)

    def test_a_torn_work_copy_stops_no_read_or_write(self):
        q, fleet, put = self.fleet_with("torn_work_queue")
        fleet.do([put("one")], "put")
        for n, ref in enumerate((q.HOSTS_REF, q.REF, q.HOSTS_REF)):
            self.torn(fleet, ref)
            word = "abc"[n]
            fleet.do([put(word)], "put")
            self.assertEqual(fleet.ob_ops(), [])
            entries = fleet.read(fleet.fetch())
            self.assertIn("shop--" + word, entries)
            self.assertIn("shop--one", entries)
            hosts = q.Hosts(fleet.url)
            hosts.clone = fleet.clone
            self.assertEqual(len(hosts.work_at(hosts.fetch())), n + 2, "the copy is rebuilt whole")

    def test_a_busy_hosts_ref_never_sends_a_put_to_the_outbox(self):
        q, fleet, put = self.fleet_with("busy_hosts_queue")
        real, raced = q.Hosts.work_commit, []

        def race(hs, base, rows):
            made = real(hs, base, rows)
            other = q.Hosts(fleet.url)
            other.clone = self.root / "other/clone.git"
            tip = other.fetch()
            raced.append(other.push(other.register_commit(tip, {}), tip)[0])
            return made
        with patch.object(q.Hosts, "work_commit", race):
            fleet.do([put("one")], "put")
        self.assertEqual(raced, ["ok"] * (q.TRIES - 1))
        self.assertFalse(fleet.contended)
        self.assertIn("shop--one", fleet.read(fleet.fetch()))
        fleet.do([put("two")], "put")   # the next new key carries both to the copy
        hosts = q.Hosts(fleet.url)
        hosts.clone = fleet.clone
        self.assertEqual(len(hosts.work_at(hosts.fetch())), 2)

    def test_an_unread_copy_is_never_replaced_by_a_partial_archive(self):
        # An older writer drops work.json, then one write whose hosts fetch fails: the next reader still asks the copy.
        q, fleet, put = self.fleet_with("unread_copy_queue")
        namespace = dict(q.__dict__)
        exec(PRE_S2_WRITE, namespace)
        fleet.do([put("gone"), put("kept")], "put")
        base = fleet.fetch()
        entries = fleet.read(base)
        gone = entries.pop("shop--gone")["work"]
        self.assertEqual(fleet.push(namespace["write"](fleet, entries, "older"), base)[0], "ok")
        real = q.Fleet.fetch
        down = lambda s, timeout=30: self.down(q, s) if s.ref == q.HOSTS_REF else real(s, timeout)
        with patch.object(q.Fleet, "fetch", down):
            fleet.do([put("later")], "put")
        self.assertEqual(q._DOWN, {}, "a copy that cannot be fetched marks no home down")
        fresh = q.Fleet(fleet.url)
        fresh.clone = self.root / "fresh/clone.git"
        fresh.ensure()
        self.assertIn("shop--later", fresh.read(fresh.fetch()))
        self.assertIn(gone["original_id"], [r["work"]["original_id"] for r in fresh.work_history.values()])

    @staticmethod
    def down(q, store):
        q._DOWN[store.down_key()] = (q.time.monotonic(), "timed out")
        raise q.Unreachable("timed out")

    def test_a_hosts_root_that_does_not_list_lets_the_put_land(self):
        q, fleet, put = self.fleet_with("unlisted_root_queue")
        with patch.object(q.Hosts, "root_entries", side_effect=q.Torn("no list")):
            fleet.do([put("one")], "put")
        self.assertIn("shop--one", fleet.read(fleet.fetch()))

    def test_a_bounded_view_bounds_the_copys_fetch_too(self):
        q, fleet, put = self.fleet_with("bounded_view_queue")
        real, seen = q.Fleet.fetch, []
        with patch.object(q.Fleet, "fetch", lambda s, timeout=30: seen.append(timeout) or real(s, timeout)):
            fleet.view(5)
        self.assertEqual(seen, [5, 5])

    def test_step_lines_drop_negated_steps_and_keep_shell_calls(self):
        members = lambda text: rw.work_intent(rw.own_lines(text), str(self.repo), raw=text)[1]
        self.assertEqual(members("Steps: S3 (after S2) of docs/plan.md\n"), ["docs/plan.md#S3"])
        self.assertEqual(members("Steps: not S2, only S3 of docs/plan.md\n"), ["docs/plan.md#S3"])
        call = "Task: Build the next step\n```%s\nkeel step docs/plan.md S%d wip\n```\n"
        self.assertEqual(members(call % ("bash", 2)), ["docs/plan.md#S2"])
        self.assertEqual(members(call % ("bash", 3)), ["docs/plan.md#S3"])
        self.assertEqual(members(call % ("", 2)), [rw.task_member("Build the next step")])

    def test_a_spelling_keel_alone_resolves_keeps_the_carried_work(self):
        keel = SimpleNamespace(brief_doc_rel=lambda project, ref, doc: ("docs/plan.md", None))
        old = rw.work_record("Steps: S2 of docs/plan.md\nEstimate: code=200 tests=1\n", str(self.repo), at=100, keel=keel)
        text = "Steps: S2 of /elsewhere/shop/docs/plan.md\nEstimate: code=400 tests=1\n"
        import common
        with patch.object(common, "tool", return_value="keel"), patch.object(common, "load_source", return_value=keel):
            self.assertEqual(rw.work_record(text, str(self.repo), previous=old, at=999, sizer=bp), old)

    def test_dispatch_plans_before_its_lock_and_its_clock(self):
        # Planning may fetch for 30 s: never in the record's own function, nor after the fire minute was judged.
        text = (B / "dispatch").read_text()
        record = text[text.index("\nchain_record() {"):]
        self.assertNotRegex(record[:record.index("\n}\n")], r'runwhy\.py" work|plan_work')
        self.assertLess(text.index('plan_work --repo "$repo"'), text.index("a time already past would sit loaded"))
        start = text[text.index("# the caller's run: its prompt, its worktree"):]
        self.assertLess(start.index('runwhy.py" work'), start.index("take_lock back"))
        refusal = next(x for x in text.splitlines() if "work-unreadable" in x)
        self.assertIn("FAILED: refused for good", refusal)   # helm's FOR_GOOD_RE: no later tick starts it again

    def test_every_spelling_of_a_step_is_one_identity(self):
        # The fix round's review: review-gate reads each of these, and real briefs use them.
        def made(text):
            return rw.work_record(text + "\n", str(self.repo), lambda _: self.plan("lines: 70 · test_lines: 20"), at=10)
        base = made("Steps: S1 of docs/plan.md")
        self.assertEqual((base["planned"]["code"], base["planned"]["tests"]), (50, 20))
        for text in ("Steps: docs/plan.md S1", "Steps: docs/plan.md#S1", "Steps: shop:docs/plan.md#S1", "Steps: `docs/plan.md` S1",
                     "Ship: docs/plan.md S1 (queued whole)", "Task: Build S1 of docs/plan.md", "Task: Build step S1 of docs/plan.md",
                     "Task: Build the step S1 of docs/plan.md", "Steps: S1 of docs/plan.md\nShip: docs/plan.md S1"):
            self.assertEqual(made(text), base, text)
        self.assertEqual(made("Steps: docs/plan.md S1, S2")["members"], ["docs/plan.md#S1", "docs/plan.md#S2"])
        for text in ("Steps: none", "Task: Write S1's record in docs/plan.md", "Task: Build step S1, not in a doc",
                     "Task: Redesign S1 of docs/plan.md", "Task: Fix what is not S1 of docs/plan.md\nSteps: S1",
                     "Task: Fix what S2 of docs/plan.md left\nSteps: S1"):
            self.assertEqual(made(text)["kind"], "task", text)
        # a later brief of the branch that builds, finishes, completes or lands the step keeps the step's record
        for text in ("Task: Finish S1 of docs/plan.md per the measure brief.", "Task: build s1 of docs/plan.md",
                     "Task: Fix the two findings a round left on S1 of docs/plan.md (below), then land.\nSteps: S1 (its fix round)"):
            self.assertEqual(rw.work_record(text + "\n", str(self.repo), previous=base, at=99), base, text)
            self.assertEqual(made(text), base, text)

    def test_a_step_line_read_in_part_sizes_nothing(self):
        plan = "".join(self.plan("lines: %d · test_lines: 0" % n).replace("S1 — build", "S%d — build" % i)
                       .replace("# Example\n\n## Action plan\n\n" if i > 1 else "\0", "") for i, n in ((1, 60), (2, 120), (3, 180)))
        def made(text):
            return rw.work_record(text + "\n", str(self.repo), lambda _: plan, at=10)
        base = made("Steps: S1 of docs/plan.md")
        self.assertEqual(base["planned"]["code"], 60)
        for text in ("Steps: docs/plan.md S1, S2, and S3", "Steps: docs/plan.md S1 & S2, S3", "Task: Build S1, S2, and S3 of docs/plan.md"):
            self.assertEqual((made(text)["planned"]["code"], len(made(text)["members"])), (360, 3), text)
        for lead in ("Task: Build S1 of docs/plan.md", "Task: Finish S1 of docs/plan.md", "Ship: docs/plan.md S1 (queued whole)"):
            self.assertEqual(made(lead + "\nSteps: S1, S2"), made("Steps: S1, S2 of docs/plan.md"), lead)
        # a bare Steps line says which of the called steps the build is: an earlier one only owes its stamp
        for end in ("", "\nEnd with `keel step docs/plan.md S2 done --stamp`."):
            self.assertEqual(made("Task: Build the next item\nSteps: S2\nFirst `keel step docs/plan.md S1 done --stamp`." + end),
                             made("Steps: S2 of docs/plan.md"))
        alone, call = made("Steps: S2 of docs/plan.md"), "\nFirst `keel step %s S1 done --stamp`."
        for first in ("docs/other.md", "shop:docs/plan.md", str(self.repo / "docs/plan.md")):   # two docs, or one spelled twice
            self.assertEqual(made("Task: Build the next item\nSteps: S2" + call % first + "\nEnd with `keel step docs/plan.md S2 done`."),
                             alone, first)
        for bare in ("S2.", "`S2`", "**S2**", "S2 only", "S2, after S1 lands"):
            self.assertEqual(made("Task: Build the next item\nSteps: " + bare + call % "docs/plan.md"), alone, bare)
        bundle = made("Steps: S1, S2, S3 of docs/plan.md")
        self.assertEqual(rw.work_record("Task: Finish S2 of docs/plan.md\nSteps: S1, S2, S3\n", str(self.repo), previous=bundle, at=99), bundle)
        for text in ("Steps: docs/plan.md S1 to S3", "Steps: S1 to S3 of docs/plan.md", "Steps: docs/plan.md S1, docs/b.md S2",
                     "Steps: docs/plan.md#S1, docs/plan.md#S2", "Steps: S1 of docs/plan.md and S2 of docs/plan.md",
                     "Steps: docs/plan.md S1 (x), S2 (y)", "Steps: docs/plan.md S1; S2", "Steps: docs/plan.md S1 + S2",
                     "Steps: docs/plan.md S1/S2", "Steps: docs/plan.md S1; docs/plan.md S2", "Steps: S1-2 of docs/plan.md",
                     "Steps: docs/plan.md S1 — S3", "Steps: S1—S3 of docs/plan.md", "Steps: S1..S3 of docs/plan.md",
                     "Steps: docs/plan.md S1, S2 of docs/b.md", "Steps: S1 of docs/plan.md \u2014  S2, S3",
                     "Task: Build S1 of [docs/plan.md](../plan.md), S2 of docs/b.md", "Task: Build S1 of docs/plan.md (x), S2 of docs/plan.md (y)",
                     "Task: Build S1 of docs/plan.md\nShip: docs/b.md S1 (x)\nSteps: S1, S2", "Steps: S1 to S3\nEnd with `keel step docs/plan.md S1 done`.",
                     "Task: Build S1 of docs/plan.md (see [b](docs/b.md)), S2 of docs/plan.md", "Task: Build S1 of docs/plan.md (x (y)), S2 of docs/b.md",
                     "Steps: S1 (of docs/plan.md), S2 (of docs/b.md)\nTask: Build S1 of docs/plan.md", "Task: Build S1 of docs/plan.md\nSteps: S2 (docs/b.md)",
                     "Task: Build S1 of docs/plan.md\nSteps: S1 to S3", "Ship: docs/plan.md S1 (queued whole)\nSteps: S1; S2",
                     "Task: Build S1 of docs/plan.md and S2 of docs/b.md", "Task: Build S1 of `docs/plan.md`, S2 of docs/plan.md"):
            got = made(text)
            self.assertEqual((got["planned"]["code"], got["original_id"]), (None, base["original_id"]), text)
        for text in ("Steps: docs/plan.md S1 — the wording in docs/other.md", "Steps: S1 of docs/plan.md\n\n- S2 is not this",
                     "Steps: docs/plan.md S1 (S2 in docs/other.md is another session's)",
                     "Task: Build S1 of docs/plan.md\nSteps: S1, not S2", "Task: Build S1 of docs/plan.md (S2 of docs/b.md is another's)",
                     "Task: Build S1 of docs/plan.md: the reader. Start after S2 lands and S3 too.",
                     "Steps: S1 of docs/plan.md\nFirst: commit `keel step docs/plan.md S2 done --stamp` first."):
            self.assertEqual(made(text), base, text)

    def test_a_steps_repo_prefix_is_dropped_for_this_repo_alone(self):
        def made(text):
            return rw.work_record(text + "\n", str(self.repo), at=10)
        self.assertEqual(made("Steps: S1 of shop:docs/plan.md"), made("Steps: S1 of docs/plan.md"))
        worktree = self.repo.joinpath(".claude", "worktrees", "fix")
        self.assertEqual(rw.step_path(str(worktree), "shop:docs/plan.md"), "docs/plan.md")
        self.assertEqual(made("Steps: S1 of other:docs/plan.md\nShip: other:docs/plan.md S1 (x)")["members"], ["other:docs/plan.md#S1"])

    def test_a_doc_outside_the_repo_is_a_digest(self):
        with patch.dict(os.environ, HOME=os.path.join("/srv", "somelogin")):
            for doc in (os.path.join("~", "private/docs/plan.md"), "/elsewhere/shop/docs/x.md", "~nosuchlogin/docs/plan.md",
                        "../private/docs/plan.md", "file:/elsewhere/plan.md", "other:/elsewhere/plan.md"):
                member, = rw.work_record("Steps: S1 of %s\n" % doc, str(self.repo), at=10)["members"]
                self.assertRegex(member, r"^doc:[0-9a-f]{24}#S1$")

    def test_issue_none_is_no_bug(self):
        def made(task, value, code):
            return rw.work_record("Task: %s\nIssue: %s\nEstimate: code=%d tests=60\n" % (task, value, code), str(self.repo), at=10)
        for value in ("none", "None", "n/a", "-", "none.", "None (new work)", "—", "no", "`none`", "none yet",
                      "none - a design step", "N/A - new work", "none -- a design step", "none filed", "no issue", "none -",
                      "none needed", "no bug", "none open", "none so far", "none filed for this step", "not filed", "not applicable"):
            one, two = made("Build the parser", value, 50), made("Rewrite the queue", value, 900)
            self.assertEqual((one["kind"], two["kind"]), ("task", "task"))
            self.assertNotEqual(one["original_id"], two["original_id"])
        for value in ("none-such page", "no issue key shown on the card", "No-op restart loops", "Not loading on the phone",
                      "no known workaround for the crash", "no login on the board", "none of the cards render", "— parser crashes", "TBD", "x/y#12"):
            self.assertEqual(made("Fix it", value, 50)["kind"], "bug", value)
        for value, same in (("TBD", False), ("pending", False), ("shop-logbook#12 [cart]", True), ("x/y#12", True)):
            one, two = made("Fix it", value, 50), made("Rewrite the queue", value, 900)   # no number named: the task tells them apart
            self.assertEqual(one["original_id"] == two["original_id"], same, value)

    def test_an_estimate_reads_as_review_gate_reads_it(self):
        def pair(lines):
            planned = rw.work_record("Task: fix\n" + lines, str(self.repo), at=10)["planned"]
            return planned["code"], planned["tests"]
        for lines in ("Estimate: code=100, tests=200\n", "Estimate: code=100 tests=200  \n", "estimate: code=100 tests=200\n",
                      "Estimate: code=100 tests=200\nEstimate: code=100 tests=200\n"):
            self.assertEqual(pair(lines), (100, 200), lines)
        for lines in ("Estimate: code=100 tests=200\nEstimate: code=1 tests=2\n", "Estimate: unknown\nEstimate: code=1 tests=2\n"):
            self.assertEqual(pair(lines), (None, None), lines)
        plan = self.plan("lines: 60 · test_lines: 0")   # a line that gives no one pair never falls back to the Course's
        for lines, code in (("", 60), ("Estimate: unknown\n", None), ("Estimate: code=1 tests=2\nEstimate: code=3 tests=4\n", None)):
            work = rw.work_record("Steps: S1 of docs/plan.md\n" + lines, str(self.repo), lambda _: plan, at=10)
            self.assertEqual(work["planned"]["code"], code, lines)

    def test_a_put_waiting_in_the_outbox_is_an_earlier_observation(self):
        q, fleet, put = self.fleet_with("outbox_history_queue")
        with patch.object(q.Fleet, "fetch", autospec=True, side_effect=lambda store, *a, **k: self.down(q, store)):
            fleet.do([put("one")], "put")
            self.assertEqual(len(fleet.ob_ops()), 1)
            later = rw.work_record("Task: one\nEstimate: code=400 tests=200\n", str(self.repo), at=99)
            import common
            with patch.object(common, "load_source", return_value=q), patch.object(q, "route", return_value=(fleet, "")), \
                    patch.object(rw.Path, "home", return_value=self.root):
                old = rw.earlier_work(str(self.repo), "claude/laptop/2026-12-23-one", later)
        self.assertEqual((old["planned"]["code"], old["first_put_at"]), (50, 10))

    def test_a_linked_checkout_and_its_target_are_one_repo(self):
        import common
        projects = self.root / "projects"
        projects.mkdir()
        (projects / "foo").symlink_to(self.repo)
        text = "Task: one\nEstimate: code=%d tests=1\n"
        with patch.object(common, "PROJECTS", projects), patch.object(rw.Path, "home", return_value=self.root):
            first = rw.work_record(text % 100, str(self.repo), at=10)
            typed = rw.work_record(text % 400, str(projects / "foo"), at=99)
            self.assertEqual(typed["original_id"], first["original_id"])
            with patch.object(bp, "bundle_limit", side_effect=lambda name: "2" if name == "foo" else "shadow"):
                self.assertEqual(rw.work_record(text % 400, str(projects / "foo"), at=99)["planned"]["ceiling"], "2")
            for held in (str(self.repo), str(projects / "foo")):
                self.assertEqual(rw.earlier_work(str(projects / "foo"), "b", typed, shared=[dict(repo=held, branch="b", work=first)]), first)

    def test_a_committed_brief_seeded_in_another_repo_is_that_repos_work(self):
        other = self.root / "store"
        subprocess.run(["git", "init", "-q", str(other)], check=True)
        def drop(work):
            return {k: v for k, v in work.items() if k not in ("planned", "first_put_at", "shared_work")}
        for text, more in (("Steps: S1 of docs/plan.md\n", "Steps: S1, S2 of docs/plan.md\n"), ("Task: one\n", None)):
            text += "Estimate: code=50 tests=10\n"
            here = rw.work_record(text, str(self.repo), at=10)
            theirs = rw.work_record(text.replace("50", "900"), str(other), at=99)
            self.assertNotEqual(here["original_id"], theirs["original_id"])
            for header in (here, drop(here)):
                brief = "Work: " + json.dumps(header) + "\n" + text.replace("50", "900")
                self.assertEqual(rw.work_record(brief, str(other), at=99), theirs)
                self.assertEqual(rw.work_header(rw.seed_work(brief, str(other), cached=True))[1]["original_id"], theirs["original_id"])
                self.assertEqual(rw.work_record(brief, str(self.repo), at=99)["original_id"], here["original_id"])
                if more:   # a grown brief of this repo keeps its first id
                    grown = rw.work_record(brief.replace(text.splitlines()[0] + "\n", more), str(self.repo), at=99)
                    self.assertEqual(grown["original_id"], here["original_id"])
            self.assertEqual(rw.work_record("Work: " + json.dumps(here) + "\n" + text, str(self.repo), at=99), here)
            # what the queue or the run itself carries was this branch's already, whatever key made its id
            self.assertEqual(rw.work_record(text, str(other), previous=here, at=99), here)
        import common
        projects = self.root / "projects"
        projects.mkdir()
        (projects / "foo").symlink_to(self.repo)
        with patch.object(common, "PROJECTS", projects):
            older = dict(here, original_id=hashlib.sha256(("foo\n" + here["members"][0]).encode()).hexdigest()[:24])
            self.assertEqual(rw.work_record("Work: " + json.dumps(older) + "\n" + text, str(projects / "foo"), at=99), older)

    def test_the_cli_reads_a_work_header_with_the_core(self):
        # The CLI starts with only bin/ on its path: a full header came back null, and another repo's step kept its id.
        other = self.root / "store"
        subprocess.run(["git", "init", "-q", str(other)], check=True)
        env = {k: v for k, v in self.env.items() if k not in ("PYTHONPATH", "DISPATCH_WORK")}
        env["HOME"] = str(self.root)
        def planned(text, repo):
            brief = self.root / "brief.md"
            brief.write_text(text)
            p = subprocess.run([sys.executable, str(B / "runwhy.py"), "work", "--repo", str(repo), "--branch",
                                "claude/laptop/2026-12-24-t", "--brief", str(brief)],
                               env=env, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
            self.assertEqual(p.returncode, 0, p.stderr)
            return json.loads(p.stdout.strip().splitlines()[-1]), p.stderr
        for line in ("Steps: S1 of docs/plan.md", "Task: fix\nIssue: example/logbook#12", "Task: one"):
            text = line + "\nEstimate: code=50 tests=110\n"
            here = rw.work_record(text, str(self.repo), at=10)
            theirs = rw.work_record(text, str(other), at=10)
            bare = {k: v for k, v in here.items() if k not in ("planned", "first_put_at", "shared_work")}
            for header in (here, bare):
                brief = "Work: " + json.dumps(header) + "\n" + text
                got, err = planned(brief, self.repo)
                self.assertIsNotNone(got, err)
                self.assertEqual(got["original_id"], here["original_id"], line)
                self.assertEqual(got["planned"]["code"], 50)
                if header is here:
                    self.assertEqual(got, here)   # the frozen record, its first put included
                got, err = planned(brief, other)
                self.assertIsNotNone(got, err)
                self.assertEqual(got["original_id"], theirs["original_id"], line)

    def test_an_intent_git_cannot_read_keeps_the_carried_record(self):
        text = "Steps: S1 of /elsewhere/docs/plan.md\n"
        work = rw.work_record("Steps: S1 of docs/plan.md\nEstimate: code=50 tests=110\n", str(self.repo), at=10)
        with patch.object(rw, "step_path", side_effect=subprocess.TimeoutExpired(["git"], 30)):
            self.assertEqual(rw.work_record(text, str(self.repo), previous=work), work)
            with self.assertRaises(subprocess.TimeoutExpired):
                rw.work_record(text, str(self.repo))
        real = rw.step_path

        def second(project, doc, keel=None, ref="HEAD"):   # the first read answers, the one through keel hangs
            if keel:
                raise subprocess.TimeoutExpired(["git"], 30)
            return real(project, doc, keel, ref)
        with patch.object(rw, "step_path", side_effect=second):
            self.assertEqual(rw.work_record(text, str(self.repo), previous=work, keel=None), work)

    def test_a_home_without_atomic_pushes_takes_the_queue_commit(self):
        _, fleet, put = self.fleet_with("no_atomic_queue")
        subprocess.run(["git", "-C", fleet.url, "config", "receive.advertiseAtomic", "false"], check=True)
        fleet.do([put("one")], "put")
        self.assertIn("shop--one", fleet.entries())
        self.assertEqual(fleet.ob_ops(), [])

    def test_a_put_that_could_not_plan_keeps_the_held_record(self):
        import common
        q = common.load_source("held_work_queue", str(B / "dispatch-queue"))
        work = rw.work_record("Task: fix\nEstimate: code=50 tests=110\n", str(self.repo), at=10)
        old = dict(id="old", key="shop--t", branch="claude/laptop/2026-12-23-t", repo=str(self.repo), state="ended")
        for held, new, want in ((work, None, work), (dict(work, version=2), work, work), (dict(work, planned=[]), None, None)):
            entries = {"shop--t": dict(old, work=held)}
            q.apply_op(entries, dict(op="put", key="shop--t", entry=dict(old, id="new", state="queued", work=new)))
            self.assertEqual(entries["shop--t"]["work"], want)
        other = dict(old, id="new", state="queued", branch="claude/laptop/2026-12-24-t")   # the topic on another day
        for state in ("ended", "relayed"):
            for put in (dict(other, work=None), other):
                entries = {"shop--t": dict(old, state=state, work=work)}
                q.apply_op(entries, dict(op="put", key="shop--t", entry=dict(put)))
                self.assertIsNone(entries["shop--t"].get("work"))

    def test_a_bundle_grown_after_its_seed_is_another_bundle(self):
        def made(text):
            return rw.work_record(text, str(self.repo), at=10)
        steps = rw.seed_work("Steps: S1 of docs/plan.md\n", str(self.repo), cached=True)
        grown = made(steps.replace("Steps: S1", "Steps: S1, S2"))
        fresh = made("Steps: S1, S2 of docs/plan.md\n")
        self.assertEqual({k: grown[k] for k in rw.FROZEN_WORK if k in grown}, {k: fresh[k] for k in rw.FROZEN_WORK if k in fresh})
        bug = "Issue: x/y#12\nRider: x/y#13\n"
        seeded = rw.seed_work(bug, str(self.repo), cached=True)
        shed = made(seeded.replace("Rider: x/y#13\n", ""))   # a shed rider stays in the seeded bundle
        self.assertEqual((shed["members"], shed["bundle_id"]), (made(bug)["members"], made(bug)["bundle_id"]))

    def test_a_reseed_updates_the_header_and_not_a_fenced_quote(self):
        for end in ("\n", "\r\n"):
            seeded = rw.seed_work("Task: fix\nEstimate: code=50 tests=110\n", str(self.repo), cached=True)
            head, rest = seeded.split("\n", 1)
            quote = "```\n" + head + "\n```\n"
            old = rw.work_record(seeded, str(self.repo), at=5)
            with patch.object(rw, "earlier_work", return_value=old):
                text = rw.seed_work((quote + head + "\n" + rest).replace("\n", end), str(self.repo))
            self.assertTrue(text.startswith(quote.replace("\n", end)), text)
            self.assertEqual(rw.work_header(text)[1], old)

    def test_an_unread_brief_keeps_the_carried_record(self):
        work = rw.work_record("Task: fix\nEstimate: code=50 tests=110\n", str(self.repo), at=10)
        with patch.object(rw, "committed_brief", side_effect=subprocess.TimeoutExpired(["git"], 30)):
            self.assertEqual(rw.branch_work(str(self.repo), "claude/laptop/2026-12-23-slow", previous=work), work)
            with self.assertRaises(subprocess.TimeoutExpired):
                rw.branch_work(str(self.repo), "claude/laptop/2026-12-23-slow")

    def test_an_unread_preparation_source_keeps_the_carried_record(self):
        import common
        work = rw.work_record("Task: fix\nEstimate: code=50 tests=110\n", str(self.repo), at=10)
        review = SimpleNamespace(prepared_source=lambda repo, branch: "source")
        def slow(repo, ref, topic):
            if ref == "source":
                raise subprocess.TimeoutExpired(["git"], 30)
            return ""
        with patch.object(rw, "committed_brief", side_effect=slow), patch.object(common, "load_source", return_value=review):
            self.assertEqual(rw.branch_work(str(self.repo), "claude/laptop/2026-12-24-prepared", previous=work), work)
            with self.assertRaises(subprocess.TimeoutExpired):
                rw.branch_work(str(self.repo), "claude/laptop/2026-12-24-prepared")

    def test_a_preparation_source_missed_once_is_asked_again(self):
        import common
        sources = iter((None, "source"))
        review = SimpleNamespace(prepared_source=lambda repo, branch: next(sources))
        with patch.object(rw, "committed_brief", side_effect=lambda repo, ref, topic: "Issue: x/y#12\n" if ref == "source" else ""), \
                patch.object(common, "load_source", return_value=review), patch.object(rw, "work_sizer"), \
                patch.object(rw, "shared_work_rows", return_value=[]), \
                patch.object(rw, "work_record", side_effect=lambda text, *a, **k: {"text": text}), \
                patch.object(rw, "earlier_work", side_effect=lambda repo, branch, work=None, **k: work):
            self.assertEqual(rw.branch_work(str(self.repo), "claude/laptop/2026-12-24-prepared"), {"text": "Issue: x/y#12\n"})

    def test_a_put_over_an_entry_whose_work_is_no_object(self):
        import common
        q = common.load_source("torn_work_queue", str(B / "dispatch-queue"))
        work = rw.work_record("Task: fix\nEstimate: code=50 tests=110\n", str(self.repo), at=10)
        old = dict(id="old", key="shop--t", branch="claude/laptop/2026-12-23-t", repo=str(self.repo), state="ended", work="torn")
        for new_work in (work, None, "odd"):
            entries = {"shop--t": dict(old)}
            changed, _ = q.apply_op(entries, dict(op="put", key="shop--t", entry=dict(old, id="new", state="queued", work=new_work)))
            self.assertTrue(changed)
            self.assertEqual(entries["shop--t"]["work"], new_work)

    def test_a_defaulted_start_moves_on_by_what_planning_took(self):
        # Two clock reads 60 s apart: "@now+90" would be judged at 30 s left, or none once cut to the minute.
        text = (B / "dispatch").read_text()
        road = text[text.index("  plan_t0=$(date +%s)"):text.index("  # …and one a year or more ahead")]
        helpers = "\n".join(x for x in text.splitlines() if x.startswith(("dateat() ", "epochof() ")))
        script = ('set -uo pipefail; repo=r; branch=b; clock="$1/clock"; now0=1798000059; echo $now0 > "$clock"\n' + helpers + """
plan_work() { echo $((now0 + 60)) > "$clock"; }
date() { case "$*" in +%s) cat "$clock";; *) command date "$@";; esac; }
at="$2"
""" + road + 'echo "$when $((when > now0 + 60))"\n')
        def run(at):
            return subprocess.run(["bash", "-c", script, "_", str(self.root), at], capture_output=True, text=True,
                                  timeout=30, stdin=subprocess.DEVNULL, env=dict(self.env, TZ="UTC"))
        moved = run("@%d" % (1798000059 + 60))
        self.assertEqual((moved.returncode, moved.stdout.split()[-1:]), (0, ["1"]), moved.stderr)
        typed = run(subprocess.run(["bash", "-c", helpers + "\ndateat 1798000080 '+%Y-%m-%d %H:%M'"], capture_output=True,
                                   text=True, env=dict(self.env, TZ="UTC")).stdout.strip())
        self.assertEqual(typed.returncode, 2)
        self.assertIn("is not in the future", typed.stderr)

    def test_dispatch_refuses_a_malformed_record_and_no_other_planning_exit(self):
        # Fired and --at roads alike: Python exits 1 on a crash and a killed planner 137, neither a word on the record.
        text = (B / "dispatch").read_text()
        plan = re.search(r"^plan_work\(\) \{.*?^\}", text, re.M | re.S).group()
        for road in ('  plan_work --repo "$repo" --branch "$branch" \\\n    || {',
                     '  plan_work --repo "$wt" --branch "$branch" --brief "$brief" \\\n    || {'):
            self.assertEqual(text.count(road), 1, road)
        (self.root / "bin").mkdir()
        for body, want in (("print('planned')", "0 planned"), ("sys.exit(1)", "0 "), ("sys.exit(2)", "2 carried"),
                           ("os.kill(os.getpid(), 9)", "0 ")):
            (self.root / "bin/runwhy.py").write_text("import os, sys\n" + body + "\n")
            p = subprocess.run(["bash", "-c", 'set -uo pipefail; here="$1"; work_json=carried\n' + plan
                                + '\nplan_work --repo r; echo "$? $work_json"', "_", str(self.root)],
                               capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
            self.assertEqual(p.stdout, want + "\n", body)
            self.assertEqual("observation is unknown" in p.stderr, want == "0 ", body)

    @unittest.skipUnless(sys.platform == "linux", "a Mac's disk holds no such name")
    def test_a_worktree_name_that_is_no_utf8_leaves_planning_unknown(self):
        # keel reads the worktree list as strict text; that is no word on a brief with no Work: line.
        self.git("commit", "--allow-empty", "-qm", "base")
        subprocess.run([b"git", b"-C", os.fsencode(self.repo), b"worktree", b"add", b"-q", b"--detach",
                        os.fsencode(self.root) + b"/odd-\xff"], check=True, stdin=subprocess.DEVNULL, timeout=30)
        self.doc.write_text(self.plan("lines: 70 · test_lines: 20"))
        brief = self.root / "brief.md"
        brief.write_text("Steps: S1 of %s\n" % self.doc)
        p = subprocess.run([sys.executable, str(B / "runwhy.py"), "work", "--repo", str(self.repo), "--branch",
                            "claude/laptop/2026-12-23-odd", "--brief", str(brief)],
                           env=dict(self.env, HOME=str(self.root)), capture_output=True, text=True, timeout=60,
                           stdin=subprocess.DEVNULL)
        self.assertEqual(p.returncode, 0, p.stderr)

    def refuse(self, fleet, *refs):
        hook = Path(fleet.url) / "hooks/update"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\ncase \"$1\" in (%s) exit 1;; esac\n" % "|".join(refs))
        hook.chmod(0o755)

    def test_a_home_that_refuses_the_hosts_ref_still_takes_the_queue_commit(self):
        q, fleet, put = self.fleet_with("refused_copy_queue")
        self.refuse(fleet, q.HOSTS_REF)
        fleet.do([put("one")], "put")
        self.assertIn("shop--one", fleet.entries())
        self.assertIsNone(fleet.write_refused)
        self.assertEqual(fleet.ob_ops(), [])
        self.refuse(fleet, q.HOSTS_REF, q.REF)   # the queue ref refused too: a refusal, as before
        fleet.do([put("two")], "put")
        self.assertTrue(fleet.write_refused)
        self.assertNotIn("shop--two", fleet.entries())

    def test_a_callers_own_guard_keeps_its_refusal(self):
        q, fleet, _ = self.fleet_with("refused_guard_queue")
        self.refuse(fleet, q.HOSTS_REF)
        commit = fleet.write({}, "retire")
        self.assertEqual(fleet.push(commit, "", guard=(commit, ""))[0], "refused")
        self.assertFalse(fleet.fetch())   # the retirement's queue commit never goes without its register copy

    def test_resume_and_reput_keep_the_frozen_work(self):
        import common
        q = common.load_source("resume_work_queue", str(B / "dispatch-queue"))
        work = rw.work_record("Task: fix\nEstimate: code=50 tests=110\n", str(self.repo), at=10)
        entry = dict(id="r1", key="k", repo=str(self.repo), branch="claude/laptop/2026-12-23-r", state="relayed", args=[],
                     env={}, work=work)
        self.assertEqual(q.resume_copy(entry, {"copy_id": "r1", "key": "k", "at": 20})["work"], work)
        self.assertIn("work", q.REPUT_FIELDS)

    def test_queue_writes_move_the_hosts_ref_only_for_a_new_work_key(self):
        # Round 4's item 2: a claim, an event or a sweep adds no key and must not race the hosts rows.
        import common
        q = common.load_source("hosts_quiet_queue", str(B / "dispatch-queue"))
        home = self.root / "queue.git"
        subprocess.run(["git", "init", "-q", "--bare", str(home)], check=True)
        hosts_tip = lambda: subprocess.run(["git", "-C", str(home), "rev-parse", "-q", "--verify", q.HOSTS_REF],
                                           capture_output=True, text=True).stdout.strip()
        fleet = q.Fleet(str(home))
        fleet.clone = self.root / "writer/clone.git"
        fleet.ensure()
        one = rw.work_record("Task: one\nEstimate: code=50 tests=110\n", str(self.repo), at=10)
        entry = dict(repo=str(self.repo), branch="claude/laptop/2026-12-21-one", work=one, state="queued")
        base = fleet.write({"shop--one": entry}, "put one")
        self.assertEqual(fleet.push(base, "")[0], "ok")
        first = hosts_tip()
        self.assertTrue(first)
        row = q.Hosts(str(home))   # a host that read the hosts tip before the claims below
        row.clone = self.root / "host/clone.git"
        hbase = row.fetch()
        for n in range(3):   # claims and events over an unchanged archive
            fleet.read(base)
            nxt = fleet.write({"shop--one": dict(entry, state="running", attempts=n + 1)}, "claim %d" % n)
            self.assertEqual(fleet.push(nxt, base)[0], "ok")
            base = nxt
            self.assertEqual(hosts_tip(), first)
        self.assertEqual(row.push(row.register_commit(hbase, {}), hbase)[0], "ok")   # its row put lands at once
        put = hosts_tip()
        two = rw.work_record("Task: two\nEstimate: code=60 tests=110\n", str(self.repo), at=20)
        fleet.read(base)
        nxt = fleet.write({"shop--one": entry, "shop--two": dict(entry, branch="claude/laptop/2026-12-21-two", work=two)},
                          "put two")
        self.assertEqual(fleet.push(nxt, base)[0], "ok")
        self.assertNotEqual(hosts_tip(), put)   # a new key moves it
        fresh = q.Hosts(str(home))
        fresh.clone = self.root / "reader/clone.git"
        self.assertEqual(len(fresh.work_at(fresh.fetch())), 2)

    def test_seed_survives_unreadable_history_and_a_prose_work_line(self):
        # Round 4's item 3: advisory metadata never refuses a seed; a malformed header object still does.
        text = "Task: fix the thing\nEstimate: code=50 tests=110\n"
        with patch.object(rw, "shared_work_rows", side_effect=ImportError("torn queue")):
            seeded = rw.seed_work(text, str(self.repo))
        header, carried = rw.work_header(seeded)
        self.assertEqual(carried["members"], [rw.task_member("fix the thing")])
        self.assertNotIn("planned", carried)
        prose = "Task: fix the thing\nWork: the parser and its tests\nEstimate: code=50 tests=110\n"
        with patch.object(rw, "shared_work_rows", return_value=[]):
            seeded = rw.seed_work(prose, str(self.repo))
        self.assertIn("Work: the parser and its tests\n", seeded)
        self.assertEqual(rw.work_header(seeded)[1]["members"], [rw.task_member("fix the thing")])
        self.assertEqual(rw.work_record(seeded, str(self.repo))["planned"]["code"], 50)
        with self.assertRaises(ValueError):
            rw.work_record('Work: {"version": 2}\n' + text, str(self.repo))

    def test_a_malformed_step_pair_elsewhere_leaves_planning_unknown(self):
        # Round 4's item 11: a typo in one step's sizing never refuses another step's dispatch.
        self.doc.write_text("# Example\n\n## Action plan\n\n"
                            "- **S1 — build** · session `worker` | project `shop` · lines: 300 · test_lines: 100 · status: not started\n"
                            "- **S2 — more** · session `worker` | project `shop` · lines: 50 · test_lines: 120 · status: not started\n")
        work = rw.work_record("Steps: S1 of docs/plan.md\n", str(self.repo), read_doc=lambda doc: self.doc.read_text())
        self.assertEqual(work["members"], ["docs/plan.md#S1"])
        self.assertIsNone(work["planned"]["code"])

    def test_cli_recovers_a_brief_less_branch_with_only_bin_on_its_path(self):
        # Round 4's item 14: the CLI starts with bin/ alone on sys.path, so `import common` needs the core found first.
        branch = "claude/laptop/2026-12-21-cli"
        self.git("commit", "--allow-empty", "-qm", "base")
        self.git("checkout", "-qb", branch)
        work = rw.work_record("Task: fix\nEstimate: code=50 tests=110\n", str(self.repo), at=10)
        self.history(branch, work)
        env = {k: v for k, v in self.env.items() if k != "PYTHONPATH"}
        env.update(HOME=str(self.root))
        p = subprocess.run([sys.executable, str(B / "runwhy.py"), "work", "--repo", str(self.repo), "--branch", branch],
                           env=env, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout.strip().splitlines()[-1]), work, p.stderr)

    def test_complete_task_references_do_not_share_frozen_planning(self):
        import common
        prefix = "Task: " + "a" * 260
        one = rw.work_record(prefix + "\nEstimate: code=50 tests=110\n", str(self.repo), at=10)
        two = rw.work_record(prefix + "b\nEstimate: code=900 tests=110\n", str(self.repo), at=20)
        self.assertEqual(rw.brief_reason(prefix), rw.brief_reason(prefix + "b"))
        self.assertNotEqual(one["original_id"], two["original_id"])
        self.assertNotEqual(one["bundle_id"], two["bundle_id"])
        self.assertEqual(two["members"], [rw.task_member("a" * 260 + "b")])
        q = common.load_source("long_task_queue", str(B / "dispatch-queue"))
        old = dict(id="old", key="shop--same", repo=str(self.repo), branch="claude/laptop/2026-12-20-same",
                   state="ended", work=one)
        new = dict(old, id="new", state="queued", work=two)
        entries = {old["key"]: old}
        q.apply_op(entries, dict(op="put", key=old["key"], entry=new))
        self.assertEqual(entries[old["key"]]["work"], two)

    def test_large_historical_answers_do_not_truncate_the_work_record(self):
        text = "Task: fix\nEstimate: code=50 tests=110\n"
        first = rw.work_record(text, str(self.repo), at=10)
        later = rw.work_record(text.replace("code=50", "code=900"), str(self.repo), at=20)
        self.history("claude/laptop/2026-12-19-first", first)
        path = self.root / "Library/Logs/claude-weekly/run-seed-runs/historical-work.json"
        row = json.loads(path.read_text())
        row["last_answer"] = "x" * 100000
        path.write_text(json.dumps(row))
        with patch.object(rw.Path, "home", return_value=self.root), patch.object(rw, "shared_work_rows", return_value=[]):
            self.assertEqual(rw.earlier_work(str(self.repo), "another-branch", later), first)

    def test_shared_history_survives_removal_and_a_reseed_on_another_host(self):
        import common
        q = common.load_source("durable_work_queue", str(B / "dispatch-queue"))
        queue_home = self.root / "queue.git"
        subprocess.run(["git", "init", "-q", "--bare", str(queue_home)], check=True)
        original = rw.work_record("Task: fix\nEstimate: code=50 tests=110\n", str(self.repo), at=10)
        old = dict(repo=str(self.repo), branch="claude/laptop/2026-12-19-first", work=original, state="queued")
        first = q.Fleet(str(queue_home))
        first.clone = self.root / "writer/clone.git"
        first.ensure()
        tip = first.write({"shop--first": old}, "first observation")
        self.assertEqual(first.push(tip, "")[0], "ok")
        first.read(tip)
        removed = first.write({}, "remove old entry")
        self.assertEqual(first.push(removed, tip)[0], "ok")
        fresh = q.Fleet(str(queue_home))
        fresh.clone = self.root / "reader/clone.git"
        self.assertEqual(fresh.entries(), {})
        self.assertEqual(next(iter(fresh.work_history.values()))["work"], original)
        newer = rw.work_record("Task: fix\nEstimate: code=90 tests=110\n", str(self.repo), at=20)
        next_entry = dict(old, branch="claude/buildbox/2026-12-20-reseed", work=newer)
        fresh.write({"shop--reseed": next_entry}, "reseed")
        self.assertEqual(next_entry["work"], original)
        next_entry["work"] = dict(newer, execution={"attempt": 2}, result={"end_class": "built"})
        fresh.write({"shop--reseed": next_entry}, "later lifecycle fields")
        self.assertEqual(next_entry["work"], dict(original, execution={"attempt": 2}, result={"end_class": "built"}))
        other = dict(next_entry, repo="another/shop", work=newer)
        fresh.write({"shop--other": other}, "another repo")
        self.assertEqual(other["work"], newer)
        actual_loader = common.load_source
        route = lambda *args, **kwargs: (fresh, False)
        with patch.object(common, "load_source", side_effect=lambda name, path: q if name == "work_queue_history" else actual_loader(name, path)), \
             patch.object(q, "route", side_effect=route), patch.object(rw.Path, "home", return_value=self.root / "fresh-user"):
            seeded = rw.seed_work("Task: fix\nEstimate: code=90 tests=110\n", str(self.repo))
            self.assertEqual(rw.work_record(seeded, str(self.repo), at=20), original)
            identity = {k: v for k, v in original.items() if k not in ("planned", "first_put_at", "shared_work")}
            old_seed = "Work: " + json.dumps(identity) + "\nTask: fix\nEstimate: code=90 tests=110\n"
            transported = rw.seed_work(old_seed, str(self.repo))
            self.assertEqual(rw.work_record(transported, str(self.repo), at=20), original)

    def test_shared_history_survives_actual_pre_s2_queue_and_hosts_writers(self):
        import common
        q = common.load_source("compatible_work_queue", str(B / "dispatch-queue"))
        namespace = dict(vars(q))
        exec(PRE_S2_WRITE, namespace)
        original = rw.work_record("Task: fix\nEstimate: code=50 tests=110\n", str(self.repo), at=10)
        newer = rw.work_record("Task: fix\nEstimate: code=90 tests=110\n", str(self.repo), at=20)
        for scoped in (False, True):
            with self.subTest(scoped=scoped):
                folder = self.root / ("scoped" if scoped else "fleet")
                folder.mkdir()
                url = folder / "queue.git"
                subprocess.run(["git", "init", "-q", "--bare", str(url)], check=True)
                make = lambda module: module.Scope("qz-sealed", str(url)) if scoped else module.Fleet(str(url))
                first = make(q)
                first.clone = folder / "writer/clone.git"
                first.ensure()
                entry = dict(repo=str(self.repo), branch="claude/laptop/2026-12-19-first", work=original)
                tip = first.write({"shop--first": entry}, "first")
                self.assertEqual(first.push(tip, "")[0], "ok")
                first.read(tip)
                removed = first.write({}, "remove")
                register = q.Hosts(str(url))
                register.clone = first.clone
                hbase = register.fetch()
                self.assertEqual(first.push(removed, tip, guard=(register.register_commit(hbase, {}), hbase))[0], "ok")
                old = make(q)
                old.clone = folder / "old/clone.git"
                base = old.fetch()
                old.read(base)
                old.work_history.clear()   # the old reader has no archive field or publication guard
                erased = namespace["write"](old, {}, "pre-S2 writer")
                self.assertEqual(old.push(erased, base)[0], "ok")
                self.assertNotIn("work.json", old.git("ls-tree", "--name-only", erased).stdout)
                hosts = q.Hosts(str(url))   # register_commit predates S2 and preserves opaque root entries
                hosts.clone = old.clone
                hbase = hosts.fetch()
                self.assertEqual(hosts.push(hosts.register_commit(hbase, {}), hbase)[0], "ok")
                fresh = make(q)
                fresh.clone = folder / "another-user/clone.git"
                self.assertEqual(fresh.entries(), {})
                self.assertEqual(next(iter(fresh.work_history.values()))["work"], original)
                replacement = dict(entry, branch="claude/buildbox/2026-12-20-reseed", work=newer)
                repaired = fresh.write({"shop--reseed": replacement}, "reseed")
                self.assertEqual(replacement["work"], original)
                # A rejected queue update cannot publish a new observation on the other ref alone.
                hcopy = q.Hosts(str(url))
                hcopy.clone = fresh.clone
                before = hcopy.fetch()
                hook = url / "hooks/update"
                hook.write_text('#!/bin/sh\n[ "$1" != refs/regatta/queue ]\n')
                hook.chmod(0o755)
                self.assertNotEqual(fresh.push(repaired, erased)[0], "ok")
                self.assertEqual(hcopy.fetch(), before)

    def test_absolute_course_paths_have_the_same_pair_and_identity(self):
        plan = self.plan("lines: 70 · test_lines: 20")
        self.doc.write_text(plan)
        seen = []
        def read(doc):
            seen.append(doc)
            return plan if doc == "docs/plan.md" else ""
        relative = rw.work_record("Steps: S1 of docs/plan.md\n", str(self.repo), read, at=10)
        absolute = rw.work_record("Steps: S1 of %s\n" % self.doc, str(self.repo), read, at=10)
        self.assertEqual(absolute, relative)
        self.assertEqual(seen, ["docs/plan.md", "docs/plan.md"])
        self.assertEqual(absolute["planned"]["code"], 50)

    def test_prepared_branch_recovers_validated_intent_before_fallback(self):
        branch = "claude/laptop/2026-12-20-prepared"
        rel = "docs/handoff/2026-12-20-prepared.md"
        path = self.repo / rel
        path.parent.mkdir()
        text = "Task: fix\nIssue: example/logbook#12\nEstimate: code=50 tests=110\n"
        path.write_text(text)
        self.git("checkout", "-b", branch)
        self.git("add", ".")
        self.git("commit", "-qm", "seed")
        pin = self.git("rev-parse", "HEAD")
        with patch.object(rw.time, "time", return_value=10):
            original = rw.branch_work(str(self.repo), branch)
        self.history(branch, original)
        self.git("rm", rel)
        self.git("commit", "-qm", "prepared")
        tip = self.git("rev-parse", "HEAD")
        folder = Path(self.git("rev-parse", "--absolute-git-dir")) / "claude"
        folder.mkdir()
        (folder / "landing-ready.json").write_text(json.dumps(dict(
            branch=branch, tip=tip, raw=pin, brief_tip=pin, brief_path=rel, intent=text)))
        with patch.object(rw.Path, "home", return_value=self.root), patch.object(rw.time, "time", return_value=20):
            self.assertEqual(rw.branch_work(str(self.repo), branch), original)
        # With no prior observation the validated intent still supplies the real kind and pair.
        (self.root / "Library/Logs/claude-weekly/run-seed-runs/historical-work.json").unlink()
        recovered = rw.branch_work(str(self.repo), branch)
        self.assertEqual(recovered["kind"], "bug")
        self.assertEqual((recovered["planned"]["code"], recovered["planned"]["tests"]), (50, 110))
        self.assertEqual(recovered["original_id"], original["original_id"])
        self.assertFalse(path.exists(), "planning never restores or writes the removed brief")

    def test_step_reseed_keeps_first_observation_across_branch_names(self):
        branch = "claude/laptop/2026-12-19-old-step"
        text = "Steps: S1 of docs/plan.md\n"
        self.doc.write_text(self.plan("lines: 70 · test_lines: 20"))
        path = self.repo / "docs/handoff/2026-12-19-old-step.md"
        path.parent.mkdir()
        path.write_text(text)
        self.git("checkout", "-b", branch)
        self.git("add", ".")
        self.git("commit", "-qm", "seed")
        with patch.object(rw.time, "time", return_value=10):
            original = rw.branch_work(str(self.repo), branch)
        self.history(branch, original)
        other = "claude/laptop/2026-12-20-new-step"
        self.git("checkout", "-b", other)
        self.doc.write_text(self.plan("lines: 110 · test_lines: 20"))
        (self.repo / "docs/handoff/2026-12-20-new-step.md").write_text(text)
        self.git("add", ".")
        self.git("commit", "-qm", "reseed")
        with patch.object(rw.Path, "home", return_value=self.root), patch.object(rw.time, "time", return_value=20):
            self.assertEqual(rw.branch_work(str(self.repo), other), original)
            seeded = rw.seed_work(text, str(self.repo))
        frozen = json.loads(seeded.splitlines()[0].removeprefix("Work: "))
        self.assertEqual(frozen, original)

    def test_work_helper_loaded_by_path_needs_no_bin_on_sys_path(self):
        import common
        # A peer caller has the core loaded, but neither adjacent module on its import path.
        paths = [p for p in sys.path if p != str(B)]
        with patch.object(sys, "path", paths), patch.dict(sys.modules, {"blueprintlib": None, "runwhy": None}):
            peer = common.load_source("source_loaded_work", str(B / "runwhy.py"))
            work = peer.work_record("Task: fix\nIssue: example/logbook#12\nEstimate: code=50 tests=110\n", str(self.repo))
        self.assertEqual(work["kind"], "bug")
        self.assertEqual(work["planned"]["code"], 50)

    def test_transported_counts_are_strict_and_partial_pairs_stay_unknown(self):
        w = rw.work_record("Task: fix\nIssue: example/logbook#12\nEstimate: code=50 tests=110\n", str(self.repo), at=1)
        for fields in ({"version": True}, {"kind": "other"}, {"members": ["bad\nheader"]},
                       {"original_id": "bad"}, {"first_put_at": -1}, {"first_put_at": True},
                       {"planned": {"code": 0, "tests": None}}, {"planned": {"code": True, "tests": 1}},
                       {"planned": {"code": -1, "tests": 1}}, {"planned": []}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                rw.checked_work(dict(w, **fields))
        text = "Steps: S1, S2 of docs/plan.md\n"
        plan = self.plan("lines: 100 · test_lines: 20") + (
            "- **S2 — legacy** · session `worker` | project `shop` · lines: 100 · status: not started\n")
        unknown = rw.work_record(text, str(self.repo), lambda _: plan)
        self.assertIsNone(unknown["planned"]["code"])
        self.assertIsNone(unknown["planned"]["tests"])

    def test_unavailable_core_keeps_planning_unknown_and_validates_carried_work(self):
        text = "Task: fix\nIssue: example/logbook#12\nEstimate: code=50 tests=110\n"
        frozen = rw.work_record(text, str(self.repo), at=10)
        brief = self.root / "brief.md"
        brief.write_text(text)
        # This marker deliberately lacks the overlay's required config keys.
        (self.cfg / "regatta").mkdir()
        (self.cfg / "regatta/overlay").write_text(str(self.root / "overlay"))

        def call(work, *args):
            env = dict(self.env)
            if work is not None:
                env["DISPATCH_WORK"] = json.dumps(work)
            return subprocess.run([sys.executable, str(B / "runwhy.py"), *args],
                                  env=env, capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)

        def run(work=None):
            return call(work, "work", "--repo", str(self.repo), "--branch", "claude/laptop/2026-12-20-no-core",
                        "--brief", str(brief))

        def estimate(work=None):   # the prompt's line: the run's own record, never planned again from the brief
            return call(work, "estimate")

        result = run()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIsNone(json.loads(result.stdout))
        self.assertIn("observation unknown", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(estimate().stdout.strip(), "Estimate: unknown")
        carried = run(work=frozen)
        self.assertEqual(carried.returncode, 0, carried.stderr)
        self.assertEqual(json.loads(carried.stdout), frozen)
        self.assertEqual(estimate(frozen).stdout.strip(), "Estimate: code=50 tests=110")
        brief.write_text("Task: next\nEstimate: code=900 tests=110\n")
        changed = run(work=frozen)
        self.assertEqual(changed.returncode, 0, changed.stderr)
        self.assertIsNone(json.loads(changed.stdout))
        self.assertNotEqual(run(work=dict(frozen, version=2)).returncode, 0)

    def test_undiscoverable_core_is_unknown_without_hiding_invalid_transport(self):
        import core_path
        args = ["work", "--repo", str(self.repo), "--branch", "claude/laptop/2026-12-20-missing"]
        frozen = rw.work_record("Task: fix\nEstimate: code=50 tests=110\n", str(self.repo), at=10)
        with patch.dict(sys.modules, {"size_split": None}), patch.object(core_path, "find_hooks", return_value=None), \
             patch.dict(os.environ, DISPATCH_WORK=""):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(rw.main(args), 0)
            self.assertIsNone(json.loads(out.getvalue()))
            with patch.dict(os.environ, DISPATCH_WORK=json.dumps(frozen)), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(rw.main(args), 0)
                self.assertEqual(json.loads(out.getvalue()), frozen)
            with patch.dict(os.environ, DISPATCH_WORK=json.dumps(dict(frozen, version=2))), \
                 contextlib.redirect_stderr(io.StringIO()) as err, contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(rw.main(args), 2)
            self.assertEqual((out.getvalue(), err.getvalue().count("\n")), ("", 1), "one line, no traceback")
        for crash in PLANNING_CRASHES:
            with self.subTest(type(crash).__name__), patch.object(rw, "branch_work", side_effect=crash), \
                 contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(rw.main(args), 0)
                self.assertIsNone(json.loads(out.getvalue()))
        with patch.dict(os.environ, DISPATCH_WORK="{torn"), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(rw.main(args), 2)

    def test_committed_brief_with_a_stray_byte_keeps_its_steps(self):
        branch = "claude/laptop/2026-12-20-latin"
        self.doc.write_text(self.plan("lines: 70 · test_lines: 20"))
        brief = self.repo / "docs/handoff/2026-12-20-latin.md"
        brief.parent.mkdir()
        brief.write_bytes(b"caf\xe9\nSteps: S1 of docs/plan.md\n")
        self.git("checkout", "-b", branch)
        self.git("add", ".")
        self.git("commit", "-qm", "stray byte")
        record = rw.branch_work(str(self.repo), branch)
        self.assertEqual(record["members"], ["docs/plan.md#S1"])
        self.assertEqual(record["planned"]["code"], 50)

    def test_scheduled_refusal_transports_work_to_enqueue(self):
        frozen = rw.work_record("Task: fix\nEstimate: code=50 tests=110\n", str(self.repo), at=10)
        source = (B / "dispatch").read_text()
        functions = "\n".join(re.search(r"^" + name + r"\(\) \{.*?^\}", source, re.M | re.S).group()
                              for name in ("queue_args", "queue_refused"))
        sink, capture = self.root / "queue.py", self.root / "captured.json"
        sink.write_text("import json, os, pathlib, sys\npathlib.Path(os.environ['WORK_CAPTURE']).write_text("
                        "json.dumps(dict(work=os.environ.get('DISPATCH_WORK'), args=sys.argv[1:])))\n")
        setup = ('\ndry=0; start=0; probe=0; next=0; depth=2; prio=normal; model_given=0; effort_given=0\n'
                 'mode_given=0; headless=0; yolo=0; ifroom=0; force=0; account_hard=0; wip_attended=0; wip_unattended=0\n'
                 'Q=$1; repo=$2; work_json=$3; branch=claude/laptop/2026-12-20-scheduled; DISPATCH_LABEL=job\n'
                 'afters=(); qctx=(); SKIPPER_ENV=""\n'
                 'queue_on() { return 0; }; skipper_env() { :; }; inherit_flag() { :; }\n'
                 'queue_refused "the run cap"\n')
        result = subprocess.run(["bash", "-c", functions + setup, "scheduled-test", str(sink), str(self.repo), json.dumps(frozen)],
                                env=dict(self.env, WORK_CAPTURE=str(capture)), capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        queued = json.loads(capture.read_text())
        self.assertEqual(json.loads(queued["work"]), frozen)
        self.assertIn("DISPATCH_DEPTH=2", queued["args"])
        self.assertFalse(any(arg.startswith("DISPATCH_WORK=") for arg in queued["args"]))

    def test_normal_scheduled_fire_transports_work_before_repricing_the_branch(self):
        frozen = rw.work_record("Task: fix\nEstimate: code=50 tests=110\n", str(self.repo), at=10)
        source = (B / "dispatch").read_text()
        functions = "\n".join(re.search(r"^" + name + r"\(\) \{.*?^\}", source, re.M | re.S).group()
                              for name in ("queue_args", "queue_fire"))
        sink, capture = self.root / "normal-queue.py", self.root / "normal-captured.json"
        sink.write_text("import json, os, pathlib, sys\npathlib.Path(os.environ['WORK_CAPTURE']).write_text("
                        "json.dumps(dict(work=os.environ.get('DISPATCH_WORK'), args=sys.argv[1:])))\n")
        setup = ('\ndry=0; start=0; probe=0; next=0; depth=2; prio=normal; model_given=0; effort_given=0\n'
                 'mode_given=0; headless=0; yolo=0; ifroom=0; force=0; account_hard=0; wip_attended=0; wip_unattended=0\n'
                 'Q=$1; repo=$2; work_json=$3; branch=claude/laptop/2026-12-20-normal; DISPATCH_LABEL=job\n'
                 'parent=""; csid=""; pin_demoted=0; host_pin_why=""; self_host=laptop; afters=(); qctx=()\n'
                 'skipper_env() { :; }; inherit_flag() { :; }; put_proved() { return 1; }\n'
                 'qparse() { printf "%s\\n" "q_res=queued; q_qid=fleet:shop--normal"; }\n'
                 'queue_fire\n')
        result = subprocess.run(["bash", "-c", functions + setup, "normal-fire", str(sink), str(self.repo), json.dumps(frozen)],
                                env=dict(self.env, WORK_CAPTURE=str(capture)), capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        queued = json.loads(capture.read_text())
        self.assertEqual(json.loads(queued["work"]), frozen)
        self.assertIn("--claim", queued["args"])
        self.assertFalse(any(arg.startswith("DISPATCH_WORK=") for arg in queued["args"]))
        brief = self.repo / "changed.md"
        brief.write_text("Task: fix\nEstimate: code=900 tests=110\n")
        with patch.object(rw.time, "time", return_value=20):
            self.assertEqual(rw.branch_work(str(self.repo), "normal", brief=str(brief))["planned"]["code"], 900)
            self.assertEqual(rw.branch_work(str(self.repo), "normal", previous=json.loads(queued["work"])), frozen)

    def test_shared_history_respects_a_refused_scope_before_reading(self):
        import common
        q = common.load_source("fenced_work_queue", str(B / "dispatch-queue"))
        loader = common.load_source
        with patch.object(common, "load_source", side_effect=lambda name, path: q if name == "work_queue_history" else loader(name, path)), \
             patch.object(q, "route", side_effect=q.Refused("scope cannot be judged", 2)) as route, \
             patch.object(q.Fleet, "view") as view, self.assertRaises(ImportError):
            rw.shared_work_rows(str(self.repo), "claude/laptop/2026-12-20-fenced")
        route.assert_called_once()
        view.assert_not_called()

    def test_committed_branch_planning_and_queue_replacement(self):
        import common
        q = common.load_source("sizing_queue", str(B / "dispatch-queue"))
        branch = "claude/laptop/2026-12-20-sizing"
        brief = self.repo / "docs/handoff/2026-12-20-sizing.md"
        brief.parent.mkdir()
        brief.write_text("Task: fix\nIssue: example/logbook#12\nEstimate: code=50 tests=110\n")
        def git(*args):
            subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True,
                           text=True, timeout=30, stdin=subprocess.DEVNULL)
        git("checkout", "-b", branch)
        git("add", ".")
        git("-c", "user.name=test", "-c", "user.email=t@t", "commit", "-qm", "seed")
        w = rw.branch_work(str(self.repo), branch)
        self.assertEqual(w["planned"]["code"], 50)
        records = self.root / "Library/Logs/claude-weekly/run-seed-runs"
        records.mkdir(parents=True)
        (records / "first-shop.sizing.abcdefgh.json").write_text(json.dumps(
            dict(repo=str(self.repo), branch=branch, work=w)))
        (records / "torn-shop.sizing.invalid.json").write_text("[]")
        brief.write_text(brief.read_text().replace("code=50", "code=999"))
        git("add", ".")
        git("-c", "user.name=test", "-c", "user.email=t@t", "commit", "-qm", "retry brief")
        for offset in (-1, 0, 1):
            with patch.object(rw.Path, "home", return_value=self.root), \
                 patch.object(rw.time, "time", return_value=w["first_put_at"] + offset):
                self.assertEqual(rw.branch_work(str(self.repo), branch), w)
        st = dict(repo=str(self.repo), branch=branch, topic="sizing", started=10, work=w)
        requeued = q.entry_of_record(st, "laptop", 20)
        self.assertEqual(requeued["work"], w)
        self.assertIsNone(q.bad_args(requeued))
        # Replay the real reducer, including a ledger's deferred next put.
        for ledger in (False, True):
            old = dict(requeued, id="old", state="running", session="build", running_on="laptop")
            if ledger:
                old.update(job_id="job", lease_n=1)
            replacement = dict(requeued, id="new", by="build", work=dict(w, planned={"code": 999, "tests": 999}))
            entries = {old["key"]: old}
            q.apply_op(entries, dict(op="put", key=old["key"], entry=replacement, at=30))
            got = entries[old["key"]]
            self.assertEqual(got.get("next", got)["work"], w)

        # The claimed job's generated environment, rather than entry env, carries work.
        with patch.object(q, "program", side_effect=lambda ctx, argv: argv), \
             patch.object(q, "run_jobs", return_value=self.root / "jobs"), \
             patch.object(q, "logdir", return_value=self.root / "logs"), \
             patch.object(q, "domain", return_value="gui/501"), \
             patch.object(q, "launch_refusal", return_value=None), \
             patch.object(q, "loader_tend"), \
             patch.object(q.subprocess, "run", return_value=SimpleNamespace(returncode=0, stderr="")):
            q.start_job(SimpleNamespace(launchctl="stub"), SimpleNamespace(name="fleet"), requeued["key"], requeued, "work-test")
        with (self.root / "jobs/work-test.plist").open("rb") as f:
            env = plistlib.load(f)["EnvironmentVariables"]
        self.assertEqual(json.loads(env["DISPATCH_WORK"]), w)

        # Exercise dispatch's actual record serializer without starting a process fixture.
        source = (B / "dispatch").read_text()
        serializer = re.search(r"^record\(\) \{.*?^.*?\"\$state\" \"\$@\"; \}", source, re.M | re.S).group(0)
        record = self.root / "dispatch-record.json"
        result = subprocess.run(["/bin/bash", "-c", serializer + '\nstate="$1"\nrecord work="$2"',
                                 "record-test", str(record), json.dumps(w)], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(record.read_text())["work"], w)

    def test_pair_keeps_lines_and_docs_count_as_code(self):
        r = self.read("lines: 420 · test_lines: 240 · doc_lines: 30")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        row = json.loads(r.stdout)["steps"][0]
        self.assertEqual((row["lines"], row["test_lines"], row["doc_lines"]), (420, 240, 30))
        self.assertEqual((row["sizing"]["code"], row["sizing"]["tests"]), (210, 240))
        self.assertEqual(row["sizing"]["shadow"], {"1": "seek-cut", "2": "within", "3": "within"})
        self.assertIsNone(row["sizing"]["advice"])
        self.assertEqual(size.estimate_pair(dict(lines=0, test_lines=0, doc_lines=150)), (150, 0))
        self.assertEqual(size.estimate_pair(dict(lines=10, test_lines=10)), (0, 10))
        r = self.read("lines: 0 · test_lines: 0 · doc_lines: 150")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertEqual(json.loads(r.stdout)["steps"][0]["sizing"]["shadow"]["1"], "seek-cut")

    def test_strict_pairs(self):
        for fields in ("lines: 10 · test_lines: 11", "lines: 10 · doc_lines: 5",
                       "lines: 10 · test_lines: -1", "lines: -1 · test_lines: 0",
                       "lines: 10 · test_lines: 0 · doc_lines: -1", "lines: 10 · test_lines: 1.5",
                       "lines: 10 · test_lines: true", "lines: ~10 · test_lines: 0",
                       "lines: 10 · test_lines: 1 · test_lines: 2", "test_lines: 0",
                       "lines: 10 · test_lines: unknown", "lines: 10 · test_lines:"):
            with self.subTest(fields=fields):
                r = self.read(fields)
                self.assertEqual(r.returncode, 2, r.stderr + r.stdout)
                self.assertTrue(bp.plan_size_problems(self.plan(fields)))
        for field in ("lines", "test_lines", "doc_lines"):
            for value in (None, -1, True, 1.5, "10"):
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    size.estimate_pair(dict(dict(lines=10, test_lines=2, doc_lines=0), **{field: value}))

    def test_boundaries_each_axis_and_union(self):
        for n in (1, 2, 3):
            for code, tests, expected in ((150*n-1, 0, "within"), (150*n, 0, "seek-cut"),
                                          (150*n+1, 0, "seek-cut"), (0, 400*n-1, "within"),
                                          (0, 400*n, "seek-cut"), (0, 400*n+1, "seek-cut")):
                # At one unit the below-boundary advice is to look for one neighbour.
                expected = "seek-neighbour" if n == 1 and expected == "within" else expected
                self.assertEqual(size.bundle_advice((code, tests), "shadow")["shadow"][str(n)], expected)
                self.assertEqual(size.bundle_advice((code, tests), str(n))["advice"], expected)
        self.assertEqual(size.units(150, 400), 1)
        self.assertEqual(size.units(300, 100), 2)
        self.assertEqual(size.units(0, 1200), 3)
        self.assertEqual(size.bundle_advice((80+80, 10+10), "1")["advice"], "seek-cut")
        # Changing the shared scaling rule moves planning too; no private ratio copy.
        with patch.object(size, "CODE_RATIO", 2):
            self.assertEqual(size.units(150, 0), .75)
            self.assertEqual(size.bundle_advice((150, 0), "1")["advice"], "seek-neighbour")

    def test_limit_unknowns_precedence_live_and_probe(self):
        for value in ("", "4", "0", "2.0", "-1", "SHADOW", "docs=1,ge1000=2"):
            r = self.read("lines: 160 · test_lines: 0", "shop:" + value)
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            self.assertIsNone(json.loads(r.stdout)["steps"][0]["sizing"]["ceiling"])
            self.assertEqual(self.cli("bundle-units", "--project", "shop").returncode, 2)
        r = self.read("lines: 160 · test_lines: 0", "*:3\nshop:shadow")
        self.assertEqual(json.loads(r.stdout)["steps"][0]["sizing"]["ceiling"], "shadow")
        self.assertEqual(self.cli("bundle-units", "--project", "other").stdout.strip(), "3")
        live = self.cfg / "live/wharf-runs"
        live.mkdir(parents=True)
        (live / "bundle-units").write_text("*:2")
        self.assertEqual(self.cli("bundle-units", "--project", "shop").stdout.strip(), "shadow")
        (live / "bundle-units").write_text("shop:1")
        self.assertEqual(self.cli("bundle-units", "--project", "shop").stdout.strip(), "1")
        (live / "bundle-units").unlink()
        (self.cfg / "wharf-runs/bundle-units").unlink()
        # Unset, the declared default serves, as the core's `limit get` shows it; shadow never acts.
        r = self.cli("bundle-units", "--project", "shop")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "shadow"))
        r = self.cli("check", self.doc, "--json")
        s = json.loads(r.stdout)["steps"][0]["sizing"]
        self.assertEqual((s["ceiling"], s["advice"], sorted(s["shadow"])), ("shadow", None, ["1", "2", "3"]))
        spec = (B.parent / "limits").read_text()
        self.assertIn("# bounds: shadow|1|2|3", spec)
        for value in ("shadow", "1", "2", "3"):
            limit_values.check_bounds(value, "shadow|1|2|3")
        for value in ("4", "0", "1.5", "unknown"):
            with self.assertRaises(ValueError):
                limit_values.check_bounds(value, "shadow|1|2|3")

    def test_blueprint_uses_same_estimate(self):
        text = ("---\nship: pairs\nrepo: shop\ncreated: 2026-12-19\nsteps:\n"
                "  - id: probe\n    provider: shell\n    command: echo ok\n"
                "    lines: 420\n    test_lines: 240\n    doc_lines: 30\n---\n")
        (self.cfg / "wharf-runs/bundle-units").write_text("shop:shadow")
        for repo in ("shop", "team/shop", str(self.repo)):
            self.doc.write_text(text.replace("repo: shop", "repo: " + repo))
            r = self.cli("check", self.doc, "--json")
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            row = json.loads(r.stdout)["steps"][0]
            self.assertEqual((row["sizing"]["code"], row["sizing"]["tests"]), (210, 240))
            self.assertEqual(row["sizing"]["ceiling"], "shadow")
            self.assertEqual(row["lines"], 420)
        for bad in ("true", "1.2", "-1", "421", "null", "'240'"):
            self.doc.write_text(text.replace("test_lines: 240", "test_lines: " + bad))
            self.assertNotEqual(self.cli("check", self.doc).returncode, 0, bad)

    def test_pinned_legacy_blueprint_uses_effective_repo(self):
        import common
        sender = "/sender-only/projects/shop"
        text = ("---\nship: pinned\nrepo: " + sender + "\ncreated: 2026-12-19\nsteps:\n"
                "  - id: probe\n    provider: shell\n    command: echo ok\n---\n")
        self.assertFalse((self.cfg / "wharf-runs/bundle-units").exists())
        real_resolve = Path.resolve

        def resolve(path, *args, **kwargs):
            if str(path) == sender:
                raise PermissionError("sender-side repo unavailable")
            return real_resolve(path, *args, **kwargs)

        with patch.object(common, "CONFIG", self.cfg), patch.object(Path, "resolve", resolve):
            with self.assertRaises(PermissionError):
                common.repo_key(sender)
            loaded = bp.load(self.doc, text=text, key="shop")
        self.assertEqual(loaded["meta"]["repo"], sender)
        sizing = loaded["steps"][0]["sizing"]
        self.assertEqual((sizing["code"], sizing["tests"], sizing["ceiling"]), (None, None, "shadow"))
        self.assertEqual(sizing["source"], "legacy")

    def test_status_note_and_legacy_duplicates_read_as_main(self):
        legacy = "### x\n\n## Action plan\n\n- **S1 — build** · session `worker` | project `shop` · "
        for tail in ("lines: 400 · status: done 2026-12-01 claude/x/y · test_lines: about 120",
                     "lines: 400 · status: done 2026-12-01 · test_lines: 500 landed",
                     "lines: 400 · status: not started · lines: 380 revised"):
            text = legacy + tail + "\n"
            self.assertEqual(bp.plan_size_problems(text, keyed=True), [], tail)
            self.assertEqual(bp.plan_sizing(text)[0]["sizing"]["source"], "legacy", tail)
        bad = bp.plan_size_problems(legacy + "lines: 4x0 · lines: 400 · status: not started\n", keyed=True)
        self.assertEqual(len(bad), 1)
        self.assertIn("(line 5): lines: '4x0' is no plain number", bad[0][1])
        bad = bp.plan_size_problems(legacy + "lines: 400 · test_lines: 9 · test_lines: 8 · status: x\n", keyed=True)
        self.assertIn("(line 5): duplicate test_lines", bad[0][1])
        pair = bp.plan_sizing(legacy + "lines: 400 · test_lines: 100 · status: done · doc_lines: about 9\n")
        self.assertEqual((pair[0]["sizing"]["code"], pair[0]["sizing"]["tests"]), (300, 100))

    def test_sibling_worktree_reads_primary_project(self):
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t",
                        "commit", "-q", "--allow-empty", "-m", "seed"], check=True)
        side = self.root / "shop-feature"
        subprocess.run(["git", "-C", str(self.repo), "worktree", "add", "-q", str(side)], check=True)
        (side / "docs").mkdir(exist_ok=True)
        (side / "docs/plan.md").write_text(self.plan("lines: 160 · test_lines: 0"))
        (self.cfg / "wharf-runs/bundle-units").write_text("shop:1\n*:3")
        r = self.cli("check", side / "docs/plan.md", "--json")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertEqual(json.loads(r.stdout)["steps"][0]["sizing"]["ceiling"], "1")

    def test_project_keeps_git_path_bytes(self):
        self.repo = self.repo.rename(self.root / "shop\r")
        self.doc = self.repo / "docs/plan.md"
        r = self.read("lines: 160 · test_lines: 0", "shop:1\n*:shadow")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertEqual(json.loads(r.stdout)["steps"][0]["sizing"]["ceiling"], "shadow")

    def test_project_unreadable_git_is_unknown(self):
        import common
        cli = common.load_source("sizing_wharf", B / "wharf")
        for error in (FileNotFoundError(), subprocess.TimeoutExpired("git", 10)):
            with patch.object(cli.subprocess, "run", side_effect=error):
                self.assertEqual(cli.check_project(self.doc), "*")
        for rc in (0, 128):
            with patch.object(cli.subprocess, "run", return_value=subprocess.CompletedProcess([], rc, b"")):
                self.assertEqual(cli.check_project(self.doc), "*")

    def test_instructions_follow_reader(self):
        paths = [B.parents[1] / "wharf/agents" / (name + ".md")
                 for name in ("architect", "sr-architect", "principal-architect")]
        paths.append(B.parents[1] / "sextant/agents/sounder.md")
        bodies = [p.read_bytes().split(b"<!-- shared:", 1)[1] for p in paths]
        self.assertTrue(all(body == bodies[0] for body in bodies))
        body = " ".join(bodies[0].decode().split())
        c, t = size.scaled_caps(size.UNIT_BASE)
        self.assertIn("%s code / %s tests" % (size.fmt_cap(c), size.fmt_cap(t)), body)
        self.assertIn("U = max(C/%s, T/%s)" % (size.fmt_cap(c), size.fmt_cap(t)), body)
        self.assertIn("C = lines - test_lines + doc_lines, T = test_lines", body)
        self.assertIn("shadow|1|2|3", body)
        self.assertIn("inside %d–%d expected code lines" % (bp.STEP_LINES[0], bp.STEP_LINES[1]-1), body)


if __name__ == "__main__":
    unittest.main()
