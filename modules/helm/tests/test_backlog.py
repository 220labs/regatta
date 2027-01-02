"""Backlog's real source shapes, identity, fence, estimates and rendering; no fleet or network."""
import copy
import contextlib
import io
import inspect
import json
import shlex
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

BIN = Path(__file__).resolve().parents[1] / "bin"
sys.path.insert(0, str(BIN))
# helmlib loads the core at import. Establish the test's config before that first import.
IMPORT_SANDBOX = tempfile.TemporaryDirectory(prefix="backlog-import-")
Path(IMPORT_SANDBOX.name, "regatta").mkdir()
Path(IMPORT_SANDBOX.name, "regatta/guarded").write_text("")
IMPORT_ENV = patch.dict(os.environ, {"REGATTA_CONFIG": IMPORT_SANDBOX.name, "HOME": IMPORT_SANDBOX.name,
                                    "CLAUDE_REPOS_JSON": str(Path(IMPORT_SANDBOX.name) / "registry.json")})
IMPORT_ENV.start()
import backlog as b
import backlog_sources as s


class Common:
    def __init__(self, root, registry):
        self.PROJECTS = root / "projects"
        self.CONFIG = root / "config"
        self.LOG_DIR = root / "logs"
        self.registry, self.reads = registry, 0

    def weekly_host(self, job):
        return "run", "", []

    def read_registry(self):
        self.reads += 1
        return self.registry, self.registry is False

    def repo_key(self, value):
        try:
            return str(Path(value).relative_to(self.PROJECTS))
        except ValueError:
            return value

    def scope_of_repo(self, repo, reg):
        # Delegate the scope decision to the real core, with PROJECTS pinned to the fixture.
        import common
        with patch.object(common, "PROJECTS", self.PROJECTS):
            return common.scope_of_repo(repo, reg=reg)

    def tool(self, name):
        # A peer's file as the real core finds it (helmlib.peer reads it through _common), so a pass that loads
        # lighthouse's ops (bug_group_max's reader, S23) loads this checkout's.
        import common
        return common.tool(name)

    def config_read(self, key):
        p = self.CONFIG / key
        return (p.read_text().splitlines(), None) if p.exists() else (None, None)

    def cost_ratio(self):
        return 0.01657, None

    def host_name(self):
        return "testhost"

    @property
    def HostWordError(self):
        import common
        return common.HostWordError

    def host_word(self, repo, host=None):
        # The real rule, over the registry the case points CLAUDE_REPOS_JSON at.
        import common
        with patch.object(common, "PROJECTS", self.PROJECTS):
            return common.host_word(repo, host or self.host_name())

    def own_word(self, repo, host=None):
        import common
        with patch.object(common, "PROJECTS", self.PROJECTS):
            return common.own_word(repo, host or self.host_name())

    def commit_identity(self, repo):
        import common
        with patch.object(common, "PROJECTS", self.PROJECTS):
            return common.commit_identity(repo)


DOC = """# Navigation
Status: answered — 1 of 1 decisions answered · action plan: 1 of 4 steps done

- **D1 — Which route**
  - A — this route
  Reversible: yes
  ➤ Recommended: A
  ➤ Answer:
  A

## Action plan
- **S1 — Foundation** · session `worker` | project `demo` | — · status: done
- **S2 — The CI lane** · session `worker` | project `demo` | — · after: S1, D1 · lines: 120 · status: not started
- **S3 — Next route** · session `sr-worker` | project `demo` | — · after: S2 · status: not started
- **S4 — Another project** · session `worker` | project `other` | — · status: not started
"""


class Backlog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.envroot = tempfile.TemporaryDirectory(prefix="backlog-env-")
        root = Path(cls.envroot.name)
        # The real core/keel imports must never see the caller's config or registry.
        cls.env = patch.dict(os.environ, {"REGATTA_CONFIG": str(root / "config"), "HOME": str(root / "user"),
                                         "CLAUDE_REPOS_JSON": str(root / "registry.json"),
                                         "PYTHONDONTWRITEBYTECODE": "1"})
        cls.env.start()
        (root / "config").mkdir()
        (root / "registry.json").write_text('{"repos":{},"scopes":{}}')
        cls.core = b.helmlib._common()
        cls.keel = b.load_peer("keel")
        cls.ops = b.load_peer("ops")
        if cls.keel is None:
            raise RuntimeError("backlog cases require the real keel parser")

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        cls.envroot.cleanup()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="backlog-case-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()   # a Mac's temp folder is a link, and repo_key below reads one spelling
        self.reg = {"repos": {"demo": {}, "sealed-repo": {}}, "scopes": {
            "umbrella": {"repos": ["*"]}, "sealed-scope": {"repos": ["sealed-repo"], "confidential": True, "yard": "testhost"}}}
        self.c = Common(self.root, self.reg)
        self.repo = self.c.PROJECTS / "demo"
        self.doc = self.repo / "docs" / "route.md"
        self.doc.parent.mkdir(parents=True)
        self.doc.write_text(DOC)
        self.fence = b.Fence(self.c)

    def reader(self):
        with patch.object(s, "load_peer", return_value=self.keel), patch.object(s, "peer_read", return_value=None):
            return s.Sources(self.c, self.fence)

    def bug(self, number=42, target="demo", size="s", labels=("bug",), key="route-fix"):
        return {"number": number, "state": "open", "title": "demo: repair route",
                "labels": [{"name": x} for x in labels],
                "body": "Repo: %s\nSize: %s\nAuto: yes\nReversible: yes\nKey: %s\n\nEvidence\n" % (target, size, key)}

    def bugs(self, rows, verdicts=(), slug="example/logbook"):
        p = self.c.CONFIG / "helm/logbook-repo"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(slug + "\n")
        self.c.LOG_DIR.mkdir(exist_ok=True)
        (self.c.LOG_DIR / "ops-verdicts.jsonl").write_text("".join(json.dumps(v) + "\n" for v in verdicts))
        r = self.reader()
        calls = []
        def gh(args, cwd=None):
            self.assertEqual(args, ["gh", "api", "--paginate", "--slurp",
                                   "repos/" + slug + "/issues?state=open&labels=bug&per_page=100"])
            calls.append(args)
            return json.dumps(rows)
        with patch.object(s, "load_peer", return_value=self.ops), patch.object(s, "run", side_effect=gh):
            r.bugs()
        self.assertEqual(len(calls), 1)
        return r

    def test_a_blanked_verdict_row_leaves_the_log_whole(self):
        self.bugs([self.bug()])
        r = self.reader()
        row = json.dumps({"key": "example/logbook#42", "target": "demo", "rung": 1, "ts": 5})
        (self.c.LOG_DIR / "ops-verdicts.jsonl").write_text(" " * 90 + "\n" + row + "\n")   # ops_scopes blanks what it moves
        self.assertEqual((len(r.bug_verdicts()), r.states["bug_verdicts"]), (1, "ok"))

    def test_bugs_pages_size_verdict_and_attention(self):
        verdict = {"key": "example/logbook#42", "target": "demo", "rung": 1, "would": "lay",
                   "takeable": True, "caps": {"week_share": "ok"}, "rung_why": "clear small bug"}
        rows = [[self.bug(labels=("bug", "ops:takeable"))], [self.bug(43, size="xs", key="tiny-fix", labels=("bug", "ops:takeable"))]]
        r = self.bugs(rows, [verdict, dict(verdict, amends=1, run_cost_usd=4)])
        self.assertEqual([i["key"] for i in r.items], ["bug:route-fix", "bug:tiny-fix"])
        for i in r.items:
            self.assertTrue(i["class_sails"])
            self.assertEqual(i["decisions"], 0)
            self.assertFalse(i["blocked"])
            i["est"] = b.estimate(i, b.PRIORS, .01, {})
        self.assertLess(r.items[1]["est"]["lines"], r.items[0]["est"]["lines"])
        self.assertEqual(r.items[0]["est"]["lines_from"], "Size s")
        out = b.public(dict(b.empty("ok"), items=r.items), self.fence)
        self.assertEqual(out["items"][0]["issue_url"], "https://github.com/example/logbook/issues/42")
        self.assertIn("clear small bug", out["items"][0]["desk_verdict"])
        self.assertTrue(out["items"][0]["wait_why"])
        self.assertEqual(b.refence(out, self.fence)["items"], [], "cached external scope evidence must be read anew")

    def test_bugs_wait_for_confirmation_caps_and_failed_attempt(self):
        v = {"key": "example/logbook#42", "target": "demo", "rung": 1, "would": "lay", "pass": 1, "caps": {}}
        r = self.bugs([[self.bug()]], [v])
        self.assertTrue(r.items[0]["blocked"])
        self.assertIn("day apart", r.items[0]["wait_why"])
        capped = dict(v, would="none", caps={"week_share": "weekly budget full"})
        r = self.bugs([[self.bug(labels=("bug", "ops:takeable"))]], [v, capped])
        self.assertTrue(r.items[0]["blocked"])
        self.assertIn("weekly budget full", r.items[0]["wait_why"])
        r = self.bugs([[self.bug(labels=("bug", "ops:failed"))]], [v])
        self.assertFalse(r.items[0]["class_sails"])
        self.assertIn("failed", r.items[0]["wait_why"])

    def test_bugs_unknown_verdict_and_invalid_size_never_sail(self):
        r = self.bugs([[self.bug(size="unknown")]])
        self.assertTrue(r.items[0]["blocked"])
        self.assertIn("unread", r.items[0]["desk_verdict"])
        self.assertIn("Size", r.items[0]["wait_why"])
        with patch.object(s, "run", return_value=None), patch.object(s, "load_peer", return_value=self.ops):
            r.bugs()
        self.assertIn("unread", r.states["bugs"])

    def test_bugs_fence_target_source_and_filter_closed_alarms_and_prs(self):
        rows = [[self.bug(target="sealed-repo"), self.bug(43, target="unknown", key="unknown"),
                 dict(self.bug(44), state="closed"), dict(self.bug(45), pull_request={}),
                 self.bug(46, labels=("bug", "stall")), self.bug(47, target="demo/transcripts", key="private")]]
        r = self.bugs(rows)
        self.assertEqual(r.items, [])
        # only the sealed target is confidential; an unregistered Repo is unknown, counted on the source's state
        self.assertEqual(self.fence.fenced_items, 1)
        self.assertEqual(r.states["bugs"], "2 bugs name no known target repo")
        self.reg["repos"]["log-source"] = {"github": "example/logbook"}
        self.reg["scopes"]["sealed-scope"]["repos"].append("log-source")
        r.fence = b.Fence(self.c)
        with patch.object(s, "run") as gh:
            r.bugs()
        gh.assert_not_called()
        self.assertIn("fenced", r.states["bugs"])

    def test_bugs_source_fence_matches_slug_casing_in_both_directions(self):
        for configured, registered in (("example/logbook", "example/logbook"),
                                       ("Example/Logbook", "example/logbook"),
                                       ("example/logbook", "Example/Logbook"),
                                       ("EXAMPLE/LOGBOOK", "Example/Logbook")):
            with self.subTest(configured=configured, registered=registered):
                p = self.c.CONFIG / "helm/logbook-repo"
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(configured + "\n")
                # An open alias first must not hide a confidential alias of the same GitHub repository.
                self.reg["repos"].update({"log-open": {"github": configured}, "log-source": {"github": registered}})
                self.reg["scopes"]["sealed-scope"]["repos"] = ["sealed-repo", "log-source"]
                self.fence = b.Fence(self.c)
                r = self.reader()
                row = dict(self.bug(), title="Synthetic confidential title")
                with patch.object(s, "load_peer", return_value=self.ops), \
                        patch.object(s, "run", return_value=json.dumps([[row]])) as gh:
                    r.bugs()
                gh.assert_not_called()
                self.assertEqual(r.items, [])
                self.assertIn("fenced", r.states["bugs"])
                self.assertNotIn(row["title"], json.dumps(b.public(dict(b.empty("ok"), items=r.items), self.fence)))

    def test_bugs_malformed_headers_never_use_the_legacy_target(self):
        self.reg["repos"]["demo"]["github"] = "example/logbook"
        original = self.bug(target="sealed-repo")["body"]
        bodies = [original, original.replace("\n\n", "\nUnknown: x\n\n", 1),
                  original.replace("\n\n", "\nRepo: demo\n\n", 1),
                  "Unknown: x\n" + original, original.replace("Repo: ", "Repo:", 1),
                  original.replace("Repo: sealed-repo\n", "")]
        legacy = dict(self.bug(43), body="Old issue without a header", title="Legacy issue")
        for body in bodies:
            with self.subTest(body=body.split("\n\n")[0]):
                row = dict(self.bug(), body=body, title="Synthetic private target title")
                r = self.bugs([[row, legacy]])
                self.assertEqual([i["issue_ref"] for i in r.items], ["example/logbook#43"])
                for i in r.items:
                    i["est"] = b.estimate(i, b.PRIORS, .01, {})
                public = json.dumps(b.public(dict(b.empty("ok"), items=r.items), self.fence))
                self.assertNotIn(row["title"], public)
                self.assertNotIn("/issues/42", public)
                self.assertIn("Legacy issue", public)

    def collect_bugs_with_prs(self, reader, prs):
        def git(root, *args):
            return "" if args[0] == "for-each-ref" else None
        with patch.object(reader, "git", side_effect=git), patch.object(reader, "gh_prs", return_value=prs), \
                patch.object(s, "peer_read", return_value=""), patch.object(reader, "steps"), patch.object(reader, "todos"), \
                patch.object(reader, "external"), patch.object(reader, "bugs"):
            return reader.collect()

    def test_seeds_read_outlasts_the_default_peer_timeout(self):
        # `pickup seeds` walks every claude/* ref: 2:00 on a checkout with ~1,150 refs, past peer_read's 60 s, and a
        # seeds read that times out skips every bug a pass would start ("what is at sea did not read (seeds)")
        r = self.bugs([[self.bug(labels=("bug", "ops:takeable"))]])
        calls = []

        def peer(name, args, cwd=None, as_json=True, timeout=60):
            calls.append((name, timeout))
            return ""

        def git(root, *args):
            return "" if args[0] == "for-each-ref" else None
        with patch.object(r, "git", side_effect=git), patch.object(r, "gh_prs", return_value=[]), \
                patch.object(s, "peer_read", side_effect=peer), patch.object(r, "steps"), patch.object(r, "todos"), \
                patch.object(r, "external"), patch.object(r, "bugs"):
            r.collect()
        self.assertIn(("pickup", s.SEEDS_TIMEOUT), calls)
        self.assertGreaterEqual(s.SEEDS_TIMEOUT, 180)
        with patch.object(b.subprocess, "run", side_effect=subprocess.TimeoutExpired("pickup", 1)) as run:
            self.assertIsNone(b.run(["pickup"], timeout=7))
        self.assertEqual(run.call_args.kwargs["timeout"], 7)

    def test_bugs_issue_and_pr_labels_are_case_insensitive(self):
        for labels, expected in [(("Bug", "Ops:Takeable"), "sailing"),
                                 (("bUg", "OPS:AUTO", "Ops:Failed"), "word"),
                                 (("Bug", "StAlL"), None)]:
            with self.subTest(labels=labels):
                r = self.bugs([[self.bug(labels=labels)]])
                if expected is None:
                    self.assertEqual(r.items, [])
                    continue
                self.assertEqual(len(r.items), 1)
                i = r.items[0]
                i["est"] = b.estimate(i, b.PRIORS, .01, {})
                b.rank(r.items, {k: str(v) for k, v in b.LIMITS.items()})
                self.assertEqual(i["group"], expected)
        r = self.bugs([[self.bug(labels=("bug", "ops:takeable"))]])
        prs = [{"body": "", "headRefName": "claude/testhost/2026-11-06-bl-bug-42-route-fix",
                "labels": [{"name": "Ops:auto"}]}]
        self.assertTrue(self.collect_bugs_with_prs(r, prs)[0]["at_sea"])

    def test_bugs_qualified_identities_are_case_insensitive(self):
        for slug, verdict_ref in (("Example/Logbook", "example/logbook#42"),
                                  ("example/logbook", "Example/Logbook#42")):
            with self.subTest(slug=slug, verdict_ref=verdict_ref):
                v = {"key": verdict_ref, "target": "demo", "rung": 1, "would": "none",
                     "caps": {"week_share": "weekly budget full"}}
                r = self.bugs([[self.bug(labels=("bug", "ops:takeable"))]], [v], slug=slug)
                self.assertTrue(r.items[0]["blocked"])
                self.assertIn("weekly budget full", r.items[0]["wait_why"])
        for slug, ref in (("Example/Logbook", "example/logbook#42"),
                          ("example/logbook", "Example/Logbook#42"),
                          ("example/logbook", "https://github.com/Example/Logbook/issues/42")):
            with self.subTest(slug=slug, ref=ref):
                r = self.bugs([[self.bug(labels=("bug", "ops:takeable"))]], slug=slug)
                self.assertTrue(self.collect_bugs_with_prs(r, [{"body": "Issue: " + ref}])[0]["at_sea"])
        # Split so todo-md lint never reads the fixture as a citation of a TODO id.
        self.assertEqual(s.issue_keys("Issue: issue " + "[Route-Fix]"), {"bug:Route-Fix"})

    def test_bugs_auto_pr_respects_explicit_issue_identity(self):
        for body, expected in (("Issue: example/demo#42", False),
                               ("Issue: https://github.com/example/demo/issues/42", False),
                               ("Issue: example/logbook#43", False),
                               ("Issue: bug:other-fix", False),
                               ("Issue: example/logbook#42", True),
                               ("Issue: https://github.com/Example/Logbook/issues/42", True),
                               ("", True), ("> Issue: example/demo#42", True)):
            with self.subTest(body=body):
                r = self.bugs([[self.bug(labels=("bug", "ops:takeable"))]])
                prs = [{"body": body, "headRefName": "claude/testhost/2026-11-06-bl-bug-42-route-fix",
                        "labels": [{"name": "ops:auto"}]}]
                i = self.collect_bugs_with_prs(r, prs)[0]
                self.assertEqual(i["at_sea"], expected)
                i["est"] = b.estimate(i, b.PRIORS, .01, {})
                b.rank(r.items, {k: str(v) for k, v in b.LIMITS.items()})
                self.assertEqual(i["group"], "at_sea" if expected else "sailing")

    def test_failed_bugs_override_labels_briefs_and_prs_through_rendering(self):
        self.git("init", "-b", "main")
        self.git("add", ".")
        self.git("commit", "-m", "base")
        self.git("checkout", "-b", "claude/testhost/2026-11-06-manual-fix")
        folder = self.repo / "docs/handoff"
        folder.mkdir()
        (folder / "2026-11-06-manual-fix.md").write_text("Task: repair route\nIssue: example/logbook#42\n")
        self.git("add", ".")
        self.git("commit", "-m", "existing fix brief")
        prs = [{"body": "Issue: example/logbook#42", "headRefName": "claude/testhost/2026-11-06-bl-bug-42-route-fix",
                "labels": [{"name": "ops:auto"}]}]
        for labels in (("bug", "ops:failed"), ("bug", "ops:auto", "ops:failed"),
                       ("bug", "ops:auto", "ops:takeable", "ops:failed")):
            with self.subTest(labels=labels):
                r = self.bugs([[self.bug(labels=labels)]])
                with patch.object(r, "gh_prs", return_value=prs), patch.object(s, "peer_read", return_value=""), \
                        patch.object(r, "steps"), patch.object(r, "todos"), patch.object(r, "external"), patch.object(r, "bugs"):
                    items = r.collect()
                self.assertIn("bug:route-fix", r.sea, "existing briefs and PRs still report their work")
                i = items[0]
                self.assertFalse(i["at_sea"])
                i["est"] = b.estimate(i, b.PRIORS, .01, {})
                b.rank(items, {k: str(v) for k, v in b.LIMITS.items()})
                self.assertEqual(i["group"], "word")
                self.assertEqual(i["decisions"], 1)
                doc = b.public(dict(b.empty("ok"), items=items), self.fence)
                rendered = subprocess.run(["node", "-e", """
const fs = require('fs'), vm = require('vm');
global.window = {};
vm.runInThisContext(fs.readFileSync(process.argv[1], 'utf8'));
const doc = JSON.parse(fs.readFileSync(0, 'utf8'));
const view = window.BACKLOG_VIEW({D: () => doc, esc: x => String(x == null ? '' : x)});
process.stdout.write(view.html());
""", str(BIN / "backlog.js")], input=json.dumps(doc), capture_output=True, text=True, timeout=10)
                self.assertEqual(rendered.returncode, 0, rendered.stderr)
                self.assertIn("Needs your word · 1</h2>", rendered.stdout)
                self.assertIn("Waiting on: failed attempt; needs you", rendered.stdout)
                self.assertNotIn("Waiting on: existing fix", rendered.stdout)
                self.assertIn("Cost from: landed fix prior, 0 of 10 read. Run hours", rendered.stdout)
        self.assertEqual(self.git("status", "--short"), "")

    def test_card_names_where_its_cost_came_from(self):
        sizes = {"m": {"n": 9, "priced_n": 9, "cost_list": 30.0, "cost_eff": 1.5}}
        prior = dict(b.PRIORS, sizes=sizes, sizes_n=9, sizes_date="2026-12-13")
        i = {"key": "x", "project": "harbor", "kind": "proposal", "title": "x", "source": "proposal", "tier": None, "human": False,
             "lines": 450, "decisions": 0, "group": "word", "rank": 1, "shown": True}
        i["est"] = b.estimate(i, prior, .01, {})
        doc = dict(b.empty("ok"), items=[i])
        rendered = subprocess.run(["node", "-e", """
const fs = require('fs'), vm = require('vm');
global.window = {};
vm.runInThisContext(fs.readFileSync(process.argv[1], 'utf8'));
const doc = JSON.parse(fs.readFileSync(0, 'utf8'));
process.stdout.write(window.BACKLOG_VIEW({D: () => doc, esc: x => String(x == null ? '' : x)}).html());
""", str(BIN / "backlog.js")], input=json.dumps(doc), capture_output=True, text=True, timeout=10)
        self.assertEqual(rendered.returncode, 0, rendered.stderr)
        self.assertIn("Cost from: trim Size table (fleet mix), n 9 (2026-12-13).", rendered.stdout)

    def test_bugs_issue_brief_and_auto_pr_are_at_sea(self):
        self.git("init", "-b", "main")
        self.git("add", ".")
        self.git("commit", "-m", "base")
        self.git("checkout", "-b", "claude/testhost/2026-11-06-manual-fix")
        folder = self.repo / "docs/handoff"
        folder.mkdir()
        (folder / "2026-11-06-manual-fix.md").write_text("Task: repair route\nIssue: example/logbook#42\n")
        self.git("add", ".")
        self.git("commit", "-m", "human fix brief")
        r = self.bugs([[self.bug(), self.bug(43, key="other-fix")]])
        prs = [{"body": "", "headRefName": "claude/testhost/2026-11-06-bl-bug-43-other-fix",
                "labels": [{"name": "ops:auto"}]}]
        with patch.object(r, "gh_prs", return_value=prs), patch.object(s, "peer_read", return_value=""), \
                patch.object(r, "steps"), patch.object(r, "todos"), patch.object(r, "external"), patch.object(r, "bugs"):
            items = r.collect()
        self.assertTrue(all(i["at_sea"] for i in items))
        self.assertEqual(self.git("status", "--short"), "")

    def test_landing_review_fixes(self):
        # an unarmed desk's takeable verdict (no label) never sails, and says why
        v = {"key": "example/logbook#42", "target": "demo", "rung": 1, "would": "lay", "pass": 2,
             "takeable": True, "laid": False, "caps": {}}
        r = self.bugs([[self.bug()]], [v])
        self.assertTrue(r.items[0]["blocked"])
        self.assertIn("label not written", r.items[0]["wait_why"])
        # a failed classification reads as unread, never "rung None"
        r = self.bugs([[self.bug()]], [{"key": "example/logbook#42", "rung": None,
                                        "would": "none", "error": "gate: x"}])  # ops' failed() row: no target
        self.assertEqual(r.items[0]["desk_verdict"], "desk verdict unread")
        self.assertEqual(r.items[0]["wait_why"], "desk verdict unread")
        # a verdict on an earlier Repo neither owes a word nor shows its caps
        old = {"key": "example/logbook#42", "target": "old-repo", "rung": 2, "caps": {"repos": "old-repo is not in repos"}}
        r = self.bugs([[self.bug()]], [old])
        self.assertEqual(r.items[0]["decisions"], 0)
        self.assertIn("current Repo", r.items[0]["wait_why"])
        # a headless bug in an unregistered logbook is unknown, not confidential
        r = self.bugs([[dict(self.bug(), body="The scheduled intake failed. Run check.")]])
        self.assertEqual((r.items, self.fence.fenced_items), ([], 0))
        self.assertIn("no known target", r.states["bugs"])
        # a duplicate Key shows its repair, not the old blocked reason
        r = self.bugs([[self.bug(), self.bug(43)]])
        self.assertTrue(all(i["blocked_why"] is None for i in r.items))
        for i in r.items:
            i["est"] = b.estimate(i, b.PRIORS, .01, {})
        b.rank(r.items, {k: str(v) for k, v in b.LIMITS.items()})
        self.assertIn("duplicate Key", b.markdown(dict(b.empty("ok"), items=r.items)))
        # a raw Size outside the table is never published
        self.assertIsNone(self.bugs([[self.bug(size="huge")]]).items[0]["size"])

    def test_round_two_landing_review_fixes(self):
        # an armed desk's label, since removed, never reads "desk unarmed"
        v = {"key": "example/logbook#42", "target": "demo", "rung": 1, "pass": 2, "takeable": True, "laid": True, "caps": {}}
        self.assertEqual(self.bugs([[self.bug()]], [v]).items[0]["wait_why"], "desk's label since removed")
        self.assertEqual(self.bugs([[self.bug()]], [dict(v, laid=False, label_error="x")]).items[0]["wait_why"],
                         "desk's label write failed")
        # a place refusal (target None) says so
        self.assertEqual(self.bugs([[self.bug()]], [{"key": "example/logbook#42", "target": None, "rung": None,
                                                     "would": "none"}]).items[0]["wait_why"], "desk refused its place")
        # a duplicate Key: a brief for #43 never puts #42 at sea
        r = self.bugs([[self.bug(), self.bug(43)]])
        self.assertNotIn("bug:route-fix", {i["key"] for i in r.items})
        self.assertEqual({r.bug_aliases.get(k, k) for k in s.issue_keys("Issue: example/logbook#43 [route-fix]")} &
                         {i["key"] for i in r.items}, {"bug:example/logbook#43"})
        # bug words never take an askable word's shown slot, and are all shown
        words = [dict(self.bugs([[self.bug(n, labels=("bug", "ops:failed"), key="f%d" % n)]]).items[0]) for n in range(42, 53)]
        todo = s.item("demo", "todo", "demo:TODO.md[t1]", "a todo", word_why="w")
        items = words + [todo]
        for i in items:
            i["est"] = b.estimate(i, b.PRIORS, .01, {})
        b.rank(items, {k: str(v) for k, v in b.LIMITS.items()})
        self.assertTrue(all(i["shown"] for i in items if i["group"] == "word"))
        # the view offers no Course answer for a bug
        js = (Path(s.__file__).parent / "backlog.js").read_text()
        self.assertIn("i.kind === 'bug') return []", js)

    def test_bugs_label_readback_distinguishes_removal_from_a_failed_write(self):
        # A lost POST reply sets label_error even when the desk's read-back proves the label landed.
        v = {"key": "example/logbook#42", "target": "demo", "rung": 1, "takeable": True,
             "caps": {}, "label_error": "reply lost"}
        for laid, labels, wait in ((True, ("bug",), "desk's label since removed"),
                                   (False, ("bug",), "desk's label write failed"),
                                   (True, ("bug", "ops:takeable"), "backlog starter and budgets")):
            with self.subTest(laid=laid, labels=labels):
                i = self.bugs([[self.bug(labels=labels)]], [dict(v, laid=laid)]).items[0]
                self.assertEqual(i["wait_why"], wait)
                self.assertEqual(i["blocked"], "ops:takeable" not in labels)
                self.assertEqual(i["decisions"], 0)

    def test_bugs_duplicate_keys_keep_their_identity_across_scopes(self):
        self.reg["repos"]["other-open"] = {}
        self.reg["scopes"]["open-demo"] = {"repos": ["demo"]}
        for other in ("other-open", "sealed-repo"):
            for reverse, extra in ((False, False), (True, False), (False, True), (True, True)):
                rows = [dict(self.bug(target=other), title="Other issue's title"), self.bug(43),
                        self.bug(45, key="unique-fix", labels=("bug", "ops:takeable"))]
                if extra:
                    rows.append(self.bug(44))
                if reverse:
                    rows.reverse()
                for scope in (None, "open-demo"):
                    with self.subTest(other=other, reverse=reverse, extra=extra, scope=scope):
                        self.fence = b.Fence(self.c, scope=scope)
                        r = self.bugs([rows[:2], rows[2:]])
                        visible = {"example/logbook#43"}
                        if extra:
                            visible.add("example/logbook#44")
                        if scope is None and other == "other-open":
                            visible.add("example/logbook#42")
                        conflicts = [i for i in r.items if i["issue_ref"] in visible]
                        self.assertEqual({i["key"] for i in conflicts}, {"bug:" + ref for ref in visible})
                        self.assertEqual({i["issue_ref"] for i in conflicts}, visible)
                        for i in conflicts:
                            self.assertEqual(i["source"], i["key"])
                            self.assertEqual(r.bug_aliases[i["key"]], i["key"])
                            self.assertEqual(i["wait_why"], "duplicate Key; needs repair")
                            self.assertEqual((i["class_sails"], i["decisions"], i["blocked"], i["blocked_why"]),
                                             (False, 1, True, None))
                        self.assertEqual(next(i for i in r.items if i["issue_ref"] == "example/logbook#45")["key"],
                                         "bug:unique-fix")
                        if "example/logbook#42" not in visible:
                            self.assertNotIn("Other issue's title", json.dumps(r.items))
                            self.assertNotIn("bug:example/logbook#42", r.bug_aliases)

    def test_bug_documentation_keeps_the_hold_release_exception(self):
        readme = " ".join((BIN.parent / "README.md").read_text().split())
        for phrase in ("asks no word for a bug bar two: the release of a hold already on one",
                       "the approve of a bug outside the unattended class",
                       "a `bug:` key is refused", "remove its `ops:takeable` label",
                       "bar answering the release of a hold already on one"):
            self.assertTrue(phrase in readme, phrase)

    def test_a_held_bug_keeps_its_release(self):
        import backlog_course as bc
        r = self.bugs([[self.bug(size="m")]])
        i = r.items[0]
        i["est"] = b.estimate(i, b.PRIORS, .01, {})
        b.rank(r.items, {k: str(v) for k, v in b.LIMITS.items()})
        i["group"] = "blocked"
        doc = {"items": r.items, "limits": {k: str(v) for k, v in b.LIMITS.items()}}
        state = {"asked": {}, "numbers": {}, "next_id": 1, "words": {i["key"]: {"word": "hold"}}}
        self.assertEqual([(x["key"], a) for x, a in bc.choose(doc, state, 1_800_000_000)], [(i["key"], "release")])

    def test_scoped_read_lists_bugs_of_an_open_scope(self):
        self.reg["scopes"]["open-demo"] = {"repos": ["demo"]}
        self.fence = b.Fence(self.c, scope="open-demo")
        r = self.bugs([[self.bug(labels=("bug", "ops:takeable")), self.bug(43, target="sealed-repo", key="x")]])
        self.assertEqual([i["key"] for i in r.items], ["bug:route-fix"])
        self.assertEqual(r.states["bugs"], "ok")

    def assert_logbook_fenced_in_every_read(self):
        for scope in (None, "open-demo"):
            self.reg["scopes"]["open-demo"] = {"repos": ["demo"]}
            self.fence = b.Fence(self.c, scope=scope)
            p = self.c.CONFIG / "helm/logbook-repo"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("example/logbook\n")
            r = self.reader()
            with patch.object(s, "load_peer", return_value=self.ops), patch.object(s, "run") as gh:
                r.bugs()
            gh.assert_not_called()
            self.assertIn("fenced", r.states["bugs"], scope)

    def test_a_scoped_read_keeps_a_guarded_logbook_fenced(self):
        self.reg["repos"]["transcripts"] = {"github": "example/logbook"}
        self.assertTrue(b.helmlib.guarded("transcripts", include_scopes=False))
        self.assert_logbook_fenced_in_every_read()

    def test_a_scoped_read_keeps_a_logbook_living_in_a_sealed_folder_fenced(self):
        (self.c.PROJECTS / "sealed-repo" / "log").mkdir(parents=True)
        os.symlink(self.c.PROJECTS / "sealed-repo" / "log", self.c.PROJECTS / "log-source")
        self.reg["repos"]["log-source"] = {"github": "example/logbook"}
        self.assert_logbook_fenced_in_every_read()

    def test_a_verdict_row_without_target_is_reduced(self):
        # rows before S7 and alarm rows carry no `target`; only S7's explicit None is a place refusal
        r = self.bugs([[self.bug()]], [{"key": "example/logbook#42", "rung": 2, "caps": {"week_share": "ok"}}])
        self.assertEqual((r.items[0]["decisions"], r.items[0]["wait_why"]), (0, "desk must judge current Repo"))
        r = self.bugs([[self.bug()]], [{"key": "example/logbook#42", "target": None, "rung": 2, "would": "skipper",
                                        "caps": {"place": "a guarded repo"}}])
        self.assertEqual(r.items[0]["wait_why"], "a guarded repo")

    def test_course_never_asks_a_word_for_a_bug(self):
        import backlog_course as bc
        r = self.bugs([[self.bug(size="m")]])
        i = r.items[0]
        i["est"] = b.estimate(i, b.PRIORS, .01, {})
        b.rank(r.items, {k: str(v) for k, v in b.LIMITS.items()})
        self.assertEqual(i["group"], "word")
        doc = {"items": r.items, "limits": {k: str(v) for k, v in b.LIMITS.items()}}
        state = {"asked": {}, "numbers": {}, "next_id": 1, "words": {}}
        bc.choose(doc, state, 1_800_000_000)
        self.assertNotIn(i["key"], state["asked"])
        self.assertNotIn(i["key"], state["numbers"])

    def approvable_bug(self, verdict=None, login="regatta-bot", **kw):
        """One size-m logbook bug the machine account filed, judged by VERDICT (rung 2, place ok, by default)."""
        self.reg["machine_account"] = "regatta-bot"
        self.fence = b.Fence(self.c)
        v = dict({"key": "example/logbook#42", "target": "demo", "rung": 2, "would": "skipper",
                  "rung_why": "a clear bug, cost m", "caps": {"week_share": "ok"}}, **(verdict or {}))
        row = dict(self.bug(size="m", **kw), user={"login": login}, node_id="I_kwDO42")
        return self.bugs([[row]], [v]).items[0]

    def test_s19_a_bug_outside_the_class_is_approvable_and_asked(self):
        import backlog_course as bc
        i = self.approvable_bug()
        self.assertTrue(i["approvable"])
        self.assertIsNone(i["approve_why"])
        self.assertFalse(i["blocked"])   # a word, never a blocked row: the Course doc asks its approve
        self.assertFalse(i["takeable"])
        i["est"] = b.estimate(i, b.PRIORS, .01, {})
        b.rank([i], {k: str(v) for k, v in b.LIMITS.items()})
        self.assertEqual(i["group"], "word")
        doc = {"items": [i], "limits": {k: str(v) for k, v in b.LIMITS.items()}}
        state = {"asked": {}, "numbers": {}, "next_id": 1, "words": {}}
        self.assertEqual([(x["key"], a) for x, a in bc.choose(doc, state, 1_800_000_000)], [(i["key"], "approve")])
        self.assertIn(i["key"], state["asked"])   # it spends a weekly ask, as any approve does
        # the approve moves it to Sailing next, its time riding along (never public)
        state["words"][i["key"]] = {"word": "approve", "at": 1_799_000_000, "sha": None}
        out = bc.apply(dict(doc, counts={}, counts_real={}, budgets={"attention": {}}, course={}), state,
                       1_800_000_000)["items"][0]
        self.assertEqual((out["group"], out["approval"], out["approval_at"]), ("sailing", "approve", 1_799_000_000))
        self.assertNotIn("approval_at", b.ITEM_FIELDS)
        # the board shows what the page asks: an approvable bug takes a decisions-week slot as any askable word does
        words = [dict(i, group="word", shown=None), {"key": "t1", "kind": "todo"}, {"key": "t2", "kind": "todo"},
                 {"key": "bug:other", "kind": "bug", "blocked": True}]
        b.mark_shown(words, {"decisions-week": "2"})
        self.assertEqual([w["shown"] for w in words], [True, True, False, True])
        self.assertNotIn("approvable", b.ITEM_FIELDS)

    def test_a_small_held_bug_is_asked_before_the_larger_words_whatever_a_fix_costs(self):
        import backlog_course as bc
        limits = {k: str(v) for k, v in b.LIMITS.items()}
        for size, lines in (("xs", 20), ("s", 100)):   # an s bug ties a TODO word's lines
            bug = dict(self.approvable_bug(), lines=lines, size=size)
            items = [bug] + [b.item("demo", "todo", "_demo:TODO.md[%02d]" % n, "decide %d" % n, decisions=1) for n in range(12)]
            for i in items:
                i["est"] = b.estimate(i, b.PRIORS, .01, {})
            self.assertGreater(bug["est"]["cost_list"], items[1]["est"]["cost_list"])
            b.rank(items, limits)
            asked = bc.choose({"items": items, "limits": limits}, {"asked": {}, "numbers": {}, "next_id": 1, "words": {}}, 1_800_000_000)
            self.assertEqual(len(asked), 10)
            self.assertEqual((asked[0][0]["key"], bug["shown"]), (bug["key"], True), size)

    def test_s19_r6_refusals_make_no_approvable_bug(self):
        cases = [
            ("Reversible is not yes", {}, dict(body="Repo: demo\nSize: m\nAuto: yes\nKey: route-fix\n\nEvidence\n")),
            ("Reversible is not yes", {}, dict(body="Repo: demo\nSize: m\nReversible: no\nKey: route-fix\n\nEv\n")),
            ("alarm", {"rung": 4, "would": "alarm"}, {}),
            ("refused its place", {"target": None, "caps": {"place": "a guarded repo"}}, {}),
            ("current Repo", {"target": "other"}, {}),
            ("held: a live system", {"held": ["a live system"]}, {}),
            ("not judged", {"error": "gate: no label"}, {}),
            ("neither the machine account nor the owner", {}, {"login": "a-stranger"}),
        ]
        for want, verdict, kw in cases:
            with self.subTest(want=want):
                body = kw.pop("body", None)
                if body is not None:
                    self.reg["machine_account"] = "regatta-bot"
                    self.fence = b.Fence(self.c)
                    row = dict(self.bug(size="m"), body=body, user={"login": "regatta-bot"})
                    v = {"key": "example/logbook#42", "target": "demo", "rung": 2, "caps": {"week_share": "ok"}}
                    i = self.bugs([[row]], [v]).items[0]
                else:
                    i = self.approvable_bug(verdict, **kw)
                self.assertFalse(i["approvable"])
                self.assertTrue(i["blocked"])
                self.assertIn(want, i["approve_why"])
        # a confidential target is never listed at all, approvable or not
        self.reg["machine_account"] = "regatta-bot"
        self.fence = b.Fence(self.c)
        row = dict(self.bug(target="sealed-repo", size="m"), user={"login": "regatta-bot"})
        self.assertEqual(self.bugs([[row]], [{"key": "example/logbook#42", "target": "sealed-repo", "rung": 2}]).items,
                         [])

    def test_s19_tightened_class_caps_ask_for_approval_of_a_safe_rung_one_bug(self):
        import backlog_course as bc
        self.reg["machine_account"] = "regatta-bot"
        self.fence = b.Fence(self.c)
        row = dict(self.bug(labels=("bug", "ops:takeable")), user={"login": "regatta-bot"})
        # a rung-1 bug in a repo or without a label the desk's allowlists name is never the desk's to label
        for cap in ("cost_auto", "importance_auto_max", "labels", "repos"):
            with self.subTest(cap=cap):
                v = {"key": "example/logbook#42", "target": "demo", "rung": 1, "caps": {cap: "class cap"}}
                i = self.bugs([[row]], [v]).items[0]
                self.assertEqual((i["takeable"], i["approvable"], i["decisions"], i["class_sails"]),
                                 (False, True, 1, False))
                i["est"] = b.estimate(i, b.PRIORS, .01, {})
                limits = {k: str(v) for k, v in b.LIMITS.items()}
                b.rank([i], limits)
                state = {"asked": {}, "numbers": {}, "next_id": 1, "words": {}}
                self.assertEqual([(x["key"], a) for x, a in bc.choose({"items": [i], "limits": limits}, state, 1)],
                                 [(i["key"], "approve")])

    def test_s19_current_issue_text_keeps_held_classes_out_despite_an_old_clear_verdict(self):
        self.reg["machine_account"] = "regatta-bot"
        self.fence = b.Fence(self.c)
        v = {"key": "example/logbook#42", "target": "demo", "rung": 2, "caps": {}, "held": []}
        for field in ("title", "body"):
            with self.subTest(field=field):
                row = dict(self.bug(size="m"), user={"login": "regatta-bot"})
                row[field] += "\nproduction deployment credentials"
                i = self.bugs([[row]], [v]).items[0]
                self.assertFalse(i["approvable"])
                self.assertTrue(i["blocked"])
                self.assertIn("credentials", i["approve_why"])
                self.assertIn("a live system", i["approve_why"])

    def test_s19_collect_marks_a_failed_bugs_queue_liveness_before_the_bar(self):
        self.reg["machine_account"] = "regatta-bot"
        self.fence = b.Fence(self.c)
        branch = "claude/h/2026-12-04-bl-bug-42-route"
        row = dict(self.bug(size="m", labels=("bug", "ops:failed")), user={"login": "regatta-bot"})
        v = {"key": "example/logbook#42", "target": "demo", "rung": 2, "caps": {}}
        r = self.bugs([[row]], [v])
        r.sea_by = {"bug:route-fix": {branch}}
        r.entries, r.states["queue"] = [{"branch": branch, "state": "queued"}], "ok"
        with patch.object(r, "steps"), patch.object(r, "todos"), patch.object(r, "external"), \
                patch.object(r, "bugs"), patch.object(r, "at_sea"), patch.object(r, "dependencies"):
            self.assertTrue(r.collect()[0]["live_run"])

    def test_s19_an_approve_overrides_the_class_caps_and_waits_on_the_room_caps(self):
        i = self.approvable_bug({"rung": 1, "caps": {"cost_auto": "cost m not in xs, s", "week_share": "ok"}},
                                labels=("bug", "ops:failed"))
        self.assertTrue(i["approvable"])
        self.assertIsNone(i["approve_waits"])
        now = s.time.time()
        i = self.approvable_bug({"caps": {"week_share": "weekly budget full"}, "ts": now - 3600})
        self.assertTrue(i["approvable"])
        self.assertEqual(i["approve_waits"], "weekly budget full")
        # the desk judges a rung-2 bug again only on an edit: a reading past its cap's window waits for nothing
        i = self.approvable_bug({"caps": {"week_share": "weekly budget full"}, "ts": now - 8 * 86400})
        self.assertEqual((i["approvable"], i["approve_waits"]), (True, None))
        i = self.approvable_bug({"rung": 1, "ts": now - 2 * 86400, "caps": {"max_open_auto_prs": "3 open", "week_share": "full"}},
                                labels=("bug", "ops:failed"))
        self.assertEqual(i["approve_waits"], "3 open; full")
        # Open PRs have no time reset. An unread capacity holds too; only a new passing desk verdict clears it.
        for capacity in ("3 open", "the open ops:auto PRs are unread"):
            i = self.approvable_bug({"ts": now - 8 * 86400, "caps": {"max_open_auto_prs": capacity}})
            self.assertEqual(i["approve_waits"], capacity)
        i = self.approvable_bug({"ts": now, "caps": {"max_open_auto_prs": "ok"}})
        self.assertIsNone(i["approve_waits"])
        # rung 1's allowlists are the class's own caps too: an approve overrides them
        for cap in ("repos", "labels"):
            i = self.approvable_bug({"rung": 1, "caps": {cap: "class allowlist"}}, labels=("bug", "ops:failed"))
            self.assertEqual((i["approvable"], i["approve_waits"]), (True, None))
        # a refused cap that is no room cap (and no class cap) refuses the approve
        i = self.approvable_bug({"rung": 1, "caps": {"place": "a guarded repo"}}, labels=("bug", "ops:failed"))
        self.assertFalse(i["approvable"])
        self.assertIn("a guarded repo", i["approve_why"])
        # inside the class, the desk's label starts it: no approve road
        i = self.bugs([[self.bug(labels=("bug", "ops:takeable"))]],
                      [{"key": "example/logbook#42", "target": "demo", "rung": 1, "takeable": True, "caps": {}}]).items[0]
        self.assertTrue(i["takeable"])
        self.assertFalse(i["approvable"])

    def test_issue_line_of_the_todo_skill_and_no_bare_number(self):
        self.assertEqual(s.issue_keys("Issue: example/logbook#42 [route-fix]"),
                         {"bug:example/logbook#42", "bug:route-fix"})
        self.assertEqual(s.issue_keys("Issue: #42"), set())
        r = self.bugs([[self.bug(labels=("bug", "ops:takeable"))]])
        self.assertNotIn("bug:#42", r.bug_aliases)

    def test_issue_brief_refs_ignore_fenced_examples(self):
        citation = "issue"
        for ref in ("bug:route-fix", "route-fix", f"{citation} [route-fix]"):
            self.assertEqual(s.brief_keys("Issue: " + ref, "demo", []), {"bug:route-fix"})
        text = "```\nIssue: bug:route-fix\n```\n> Issue: bug:other-fix\n"
        self.assertEqual(s.brief_keys(text, "demo", []), set())

    def test_bugs_duplicate_keys_and_legacy_issues_stay_visible(self):
        self.reg["repos"]["demo"]["github"] = "example/logbook"
        r = self.bugs([[self.bug(), self.bug(43), dict(self.bug(44), body="Old issue without a head")]])
        self.assertEqual({i["key"] for i in r.items}, {"bug:example/logbook#42", "bug:example/logbook#43", "bug:example/logbook#44"})
        self.assertTrue(all(not i["class_sails"] for i in r.items))
        self.assertIn("duplicate Key", r.items[0]["wait_why"])

    def test_bugs_do_not_reuse_a_verdict_for_another_target(self):
        v = {"key": "example/logbook#42", "target": "other", "rung": 1, "takeable": True}
        r = self.bugs([[self.bug(labels=("bug", "ops:takeable"))]], [v])
        self.assertTrue(r.items[0]["blocked"])
        self.assertEqual(r.items[0]["decisions"], 0)
        self.assertIn("current Repo", r.items[0]["wait_why"])
        r.items[0]["est"] = b.estimate(r.items[0], b.PRIORS, .01, {})
        b.rank(r.items, {k: str(v) for k, v in b.LIMITS.items()})
        self.assertEqual(r.items[0]["group"], "blocked")
        self.reg["repos"]["demo"]["github"] = "example/logbook"
        newer = dict(v, key="demo#42", target="demo", takeable=False, caps={"week_share": "weekly budget full"})
        r = self.bugs([[self.bug(labels=("bug", "ops:takeable"))]], [v, newer])
        self.assertTrue(r.items[0]["blocked"])
        self.assertIn("weekly budget full", r.items[0]["wait_why"])

    def test_bugs_rank_before_steps_and_all_sizes_are_estimates(self):
        rows = [[self.bug(n, size=size, key="size-" + size, labels=("bug", "ops:takeable"))
                 for n, size in enumerate(("xs", "s", "m", "l"), 42)]]
        r = self.bugs(rows)
        self.assertEqual([i["decisions"] for i in r.items], [0, 0, 1, 1])
        step = b.item("demo", "step", "demo:docs/route.md#S1", "one line", class_sails=True, lines=1)
        r.items.append(step)
        for i in r.items:
            i["est"] = b.estimate(i, b.PRIORS, .01, {})
        b.rank(r.items, {k: str(v) for k, v in b.LIMITS.items()})
        self.assertEqual([i["kind"] for i in r.items[:3]], ["bug", "bug", "step"])
        self.assertEqual([i["est"]["lines"] for i in r.items if i["kind"] == "bug"], [100, 20, 400, 1081])   # one price: by key; words by lines

    def test_bugs_pr_read_selects_labels_and_remote_issue_brief(self):
        r = self.bugs([[self.bug()]])
        import base64
        def gh(args, cwd=None):
            if args[1:3] == ["pr", "list"]:
                self.assertIn("labels", args[-1].split(","))
                return "[]"
            if args[1:3] == ["pr", "view"]:
                return json.dumps({"files": [{"path": "docs/handoff/2026-11-06-repair.md"}]})
            self.assertEqual(args[1], "api")
            return json.dumps({"encoding": "base64", "content": base64.b64encode(
                b"Issue: https://github.com/example/logbook/issues/42\n").decode()})
        with patch.object(s, "run", side_effect=gh), patch.dict(os.environ, {}, clear=False):
            os.environ.pop("PLAN_NO_GH", None)
            self.assertEqual(r.gh_prs(self.repo), [])
            r.pr_briefs({"number": 5, "headRepositoryOwner": {"login": "acct-owner"},
                         "headRepository": {"name": "demo"}, "headRefOid": "abcd1234",
                         "headRefName": "claude/testhost/2026-11-06-repair"}, self.repo, "demo", [])
        self.assertEqual({r.bug_aliases.get(k, k) for k in r.sea}, {"bug:route-fix"})

    def test_real_keel_steps_and_estimates(self):
        r = self.reader()
        r.steps("demo", self.repo)
        self.assertEqual([i["key"] for i in r.items], ["demo:docs/route.md#S2", "demo:docs/route.md#S3", "demo:docs/route.md#S4"])
        for i in r.items:
            r.dependencies(i)
        a, blocked, foreign = r.items
        self.assertTrue(a["class_sails"])
        self.assertFalse(a["blocked"])
        self.assertEqual(a["decisions"], 0)
        self.assertTrue(blocked["blocked"])
        self.assertFalse(foreign["class_sails"])
        prior = b.priors(self.c)
        estimate = b.estimate(a, prior, 0.01657, {"usd_per_minute": .01})
        self.assertEqual((estimate["lines"], estimate["lines_from"], estimate["cost_list"]), (120, "doc", 14.16))
        self.assertEqual((estimate["ci_minutes"], estimate["money_usd"]), (35, .35))
        self.assertIsNone(estimate["asks_during"])
        self.assertEqual(b.estimate(blocked, prior, None, {})["lines"], 1081)
        self.assertTrue((self.c.CONFIG / "state/helm/backlog-priors.json").is_file())

    def test_explicit_block_survives_satisfied_dependencies(self):
        self.doc.write_text(DOC.replace("status: not started", "status: blocked — waiting for access", 1))
        r = self.reader()
        r.steps("demo", self.repo)
        i = r.items[0]
        r.dependencies(i)  # S1 and D1 are satisfied; the source's hold still stands.
        self.assertTrue(i["blocked"])
        self.assertEqual(i["blocked_why"], "blocked — waiting for access")
        i["est"] = b.estimate(i, b.PRIORS, .01, {})
        b.rank([i], {k: str(v) for k, v in b.LIMITS.items()})
        self.assertEqual(i["group"], "blocked")

    def test_confidential_document_locations_are_not_read(self):
        nested = self.repo / "docs/sealed-area"
        nested.mkdir()
        private_doc = nested / "roadmap.md"
        private_doc.write_text(DOC.replace("The CI lane", "Internal roadmap"))
        linked = self.repo / "docs/linked.md"
        linked.symlink_to(private_doc)
        for member in (str(nested), "demo/docs/sealed-area*"):
            with self.subTest(member=member):
                self.reg["scopes"]["sealed-scope"]["repos"] = [member]
                self.fence = b.Fence(self.c)
                r = self.reader()
                original = Path.read_text
                def read(path, *args, **kwargs):
                    self.assertNotEqual(path.resolve(), private_doc, "a private source must be fenced before reading")
                    return original(path, *args, **kwargs)
                with patch.object(Path, "read_text", read):
                    r.steps("demo", self.repo)
                self.assertEqual({i["key"] for i in r.items}, {
                    "demo:docs/route.md#S2", "demo:docs/route.md#S3", "demo:docs/route.md#S4"})
                self.assertNotIn("Internal roadmap", json.dumps(r.items))

    def test_registry_once_every_scope_and_scrub_all_fields(self):
        self.assertEqual(self.c.reads, 1)
        self.assertTrue(self.fence.hidden("sealed-repo"))
        self.assertFalse(self.fence.hidden("demo"))
        doc = b.empty("ok")
        i = b.item("demo", "todo", "demo:TODO.md[a]", "sealed-scope-long at sealed-repo")
        i["est"] = b.estimate(i, b.PRIORS, 0.1, {})
        i["private"] = "must disappear"
        doc.update(items=[i], projects=[{"name": "demo", "private": "must disappear"}],
                   budgets={"money": {"lanes": {"demo": {"lane": "sealed-scope", "token": "drop"}}}})
        blob = json.dumps(b.public(doc, self.fence))
        self.assertNotIn("sealed-scope", blob)
        self.assertNotIn("sealed-repo", blob)
        self.assertNotIn("must disappear", blob)
        self.assertIn("<scope>", blob)
        self.assertEqual(self.c.reads, 1)
        self.reg["scopes"]["sealed-scope"]["repos"] = [str(self.c.PROJECTS / "unlisted")]
        self.assertTrue(b.Fence(self.c).hidden(str(self.c.PROJECTS / "unlisted")))

    def test_torn_registry_fences_before_any_sources(self):
        self.c.registry = False
        with patch.object(b.helmlib, "_common", return_value=self.c), patch.object(s, "Sources") as read:
            doc = b.build()
        read.assert_not_called()
        self.assertEqual(doc["items"], [])
        self.assertIsNone(doc["fenced"]["items"])

    def test_shared_backlog_obeys_real_helm_guarded_policy(self):
        self.reg["repos"]["transcripts"] = {}
        self.assertTrue(b.helmlib.guarded("transcripts"))
        self.fence = b.Fence(self.c)
        self.assertTrue(self.fence.hidden("transcripts"))
        r = self.reader()
        guarded = self.c.PROJECTS / "transcripts"
        (guarded / "docs").mkdir(parents=True)
        (guarded / "docs/roadmap.md").write_text(DOC.replace("The CI lane", "Internal roadmap"))
        r.steps("transcripts", guarded)
        (guarded / "TODO.md").write_text("- [private] Internal roadmap\n")
        with patch.object(s, "peer_read", return_value="private\tInternal roadmap\n"):
            r.todos("transcripts", guarded)
        self.assertEqual(r.items, [])
        doc = b.public(dict(b.empty("ok"), items=r.items), self.fence)
        self.assertNotIn("Internal roadmap", json.dumps(doc))
        self.assertNotIn("transcripts", json.dumps(doc))

    def test_unread_guard_policy_suppresses_every_shared_field(self):
        gate = b.helmlib._sheep_gate
        with patch.object(gate, "_GUARDED", None):
            fence = b.Fence(self.c)
            self.assertTrue(fence.hidden("demo"))
            with patch.object(b.helmlib, "_common", return_value=self.c), patch.object(s, "Sources") as read:
                doc = b.build()
            read.assert_not_called()
            self.assertEqual(doc["items"], [])
            raw = dict(b.empty("ok"), items=[{"title": "Internal roadmap"}],
                       projects=[{"name": "private-project"}], limits={"project-share": "private-project=1"})
            projected = b.public(raw, fence)
            self.assertEqual(projected["items"], [])
            self.assertNotIn("private-project", json.dumps(projected))
            self.assertNotIn("Internal roadmap", json.dumps(projected))

    def test_fence_each_source(self):
        r = self.reader()
        private = self.c.PROJECTS / "sealed-repo"
        (private / "docs").mkdir(parents=True)
        (private / "docs/secret.md").write_text(DOC.replace("demo", "sealed-repo"))
        r.steps("sealed-repo", private)
        (private / "TODO.md").write_text("- [hidden] never list\n")
        with patch.object(s, "peer_read", return_value="hidden\tnever list\n"):
            r.todos("sealed-repo", private)
        self.c.LOG_DIR.joinpath("aurora/evolve").mkdir(parents=True)
        self.c.LOG_DIR.joinpath("tidy").mkdir()
        self.c.LOG_DIR.joinpath("aurora/evolve/candidates.json").write_text(json.dumps({"candidates": [
            {"repo": "sealed-repo", "action_id": "act-hidden", "title": "never list"},
            {"repo": "demo", "scope": "sealed-scope", "action_id": "act-mixed", "title": "never list"}]}))
        self.c.LOG_DIR.joinpath("tidy/last-report.json").write_text(json.dumps({"followups": [
            {"repo": "sealed-repo", "class": "C11", "key": "hidden", "title": "never list"}]}))
        with patch.object(s, "peer_read", return_value={"entries": [{"repo": "sealed-repo", "slug": "hidden", "state": "queued"}]}):
            r.external()
        self.assertEqual(r.items, [])
        self.assertEqual(self.fence.fenced_items, 4)  # sounding, two evolve, tidy; private Markdown sources are never read
        self.assertIn("item counts unavailable", r.states["steps"])
        self.assertIn("item counts unavailable", r.states["todo"])
        self.assertNotIn("sealed-repo", json.dumps(b.public(dict(b.empty("ok"), items=r.items), self.fence)))

    def test_todo_whole_item_fold_and_optional_sources(self):
        r = self.reader()
        self.repo.joinpath("TODO.md").write_text("- [route] route\n  context: demo:docs/route.md#S2\n")
        r.steps("demo", self.repo)
        with patch.object(s, "peer_read", return_value="route\troute\n"):
            r.todos("demo", self.repo)
        with patch.object(s, "peer_read", return_value=None):
            r.external()
        folded = b.fold(r.items)
        self.assertEqual(len(folded), 3)
        self.assertEqual(folded[0]["origins"], ["step", "todo"])
        self.assertEqual(r.states["evolve"], "absent (optional)")
        self.assertEqual(r.states["tidy"], "absent (optional)")

    def test_todo_items_without_an_id_keep_their_own_keys(self):
        r = self.reader()
        self.repo.joinpath("TODO.md").write_text("- one\n- two\n- two\n* four\n")
        with patch.object(s, "peer_read", return_value="?\tone\n?\ttwo\n?\ttwo\n?\tfour\n"):
            r.todos("demo", self.repo)
        keys = [i["key"] for i in b.fold(r.items)]
        self.assertEqual(len(keys), 4, keys)
        self.assertEqual(len(set(keys)), 4, keys)
        self.assertTrue(all(k.startswith("demo:TODO.md[?") for k in keys), keys)
        self.assertEqual(r.states["todo"], "some TODO items have no id")
        for i in r.items:
            i["est"] = b.estimate(i, b.PRIORS, .01, {})
        b.rank(r.items, {k: str(v) for k, v in b.LIMITS.items()})
        self.assertEqual(sorted(i["key"] for i in b.public(dict(b.empty("ok"), items=r.items), self.fence)["items"]), sorted(keys))

    def test_todo_numbered_lists_keep_their_own_keys_and_states_never_soften(self):
        r = self.reader()
        self.repo.joinpath("TODO.md").write_text("1. first in A\n2. second in A\n1. first in B\n2. second in B\n")
        rows = "#1\tfirst in A\n#2\tsecond in A\n#1\tfirst in B\n#2\tsecond in B\n"
        with patch.object(s, "peer_read", return_value=rows):
            r.todos("demo", self.repo)
        folded = b.fold(r.items)
        self.assertEqual(sorted(i["title"] for i in folded), ["first in A", "first in B", "second in A", "second in B"])
        self.assertEqual(len({i["key"] for i in folded}), 4)
        self.assertEqual(r.states["todo"], "some TODO items share a key")
        # an unread TODO.md or row keeps its state whichever order an id-less item comes in
        r = self.reader()
        with patch.object(s, "peer_read", return_value=None):
            r.todos("demo", self.repo)
        with patch.object(s, "peer_read", return_value="?\tone\n"):
            r.todos("demo", self.repo)
        self.assertEqual(r.states["todo"], "todo-md unread or absent")
        r = self.reader()
        with patch.object(s, "peer_read", return_value="garbled\n?\tone\n#1\ta\n#1\tb\n"):
            r.todos("demo", self.repo)
        self.assertEqual(r.states["todo"], "todo-md returned an unread row")
        # and a garbled row that comes after the softer notes still outranks them
        for rows in ("?\tnoid\ngarbled\n#1\ta\n", "#1\ta\n#1\tb\ngarbled\n"):
            r = self.reader()
            with patch.object(s, "peer_read", return_value=rows):
                r.todos("demo", self.repo)
            self.assertEqual(r.states["todo"], "todo-md returned an unread row", rows)
        # the suffix numbers a repeated `#<n>` only: a real id keeps its own key, a repeated one is not renamed
        r = self.reader()
        with patch.object(s, "peer_read", return_value="foo\treal\nfoo\tagain\nfoo-2\tother\n"):
            r.todos("demo", self.repo)
        self.assertEqual([i["key"] for i in r.items], ["demo:TODO.md[foo]"] * 2 + ["demo:TODO.md[foo-2]"])

    def test_todo_source_is_fenced_before_either_read(self):
        todo = self.repo / "TODO.md"
        todo.write_text("- [private] Internal roadmap\n")
        private = self.root / "sealed-location/demo"
        private.mkdir(parents=True)
        (private / "TODO.md").write_text("- [private] Internal roadmap\n")
        linked = self.c.PROJECTS / "linked-demo"
        linked.symlink_to(private, target_is_directory=True)
        for key, root, member in (("demo", self.repo, "demo/TODO.md"),
                                  ("linked-demo", linked, str(private.parent))):
            with self.subTest(member=member):
                self.reg["scopes"]["sealed-scope"]["repos"] = [member]
                self.fence = b.Fence(self.c)
                self.assertFalse(self.fence.hidden(key))
                self.assertTrue(self.fence.source_hidden(root / "TODO.md"))
                r = self.reader()
                with patch.object(s, "peer_read") as peer, patch.object(Path, "read_text") as read:
                    r.todos(key, root)
                peer.assert_not_called()
                read.assert_not_called()
                self.assertEqual(r.items, [])
                self.assertIn("item counts unavailable", r.states["todo"])

    def test_explicit_repository_link_keeps_its_confidential_identity(self):
        linked = self.c.PROJECTS / "linked-demo"
        linked.symlink_to(self.repo, target_is_directory=True)
        self.reg["repos"]["linked-demo"] = {}
        self.reg["scopes"]["sealed-scope"]["repos"] = ["linked-demo"]
        self.fence = b.Fence(self.c)
        self.assertTrue(self.fence.hidden("linked-demo"))
        self.assertFalse(self.fence.hidden("demo"))
        self.repo.joinpath("TODO.md").write_text("- [private] Internal roadmap\n")
        with patch.object(s, "load_peer", return_value=self.keel), patch.object(s, "peer_read", return_value=None):
            r = s.Sources(self.c, self.fence, [str(linked)])
            with patch.object(r, "steps") as steps, patch.object(r, "todos") as todos:
                r.collect()
        steps.assert_not_called()
        todos.assert_not_called()
        self.assertEqual(r.items, [])
        self.assertEqual(r.repos, {})

    def test_external_keys_and_cross_source_fold(self):
        r = self.reader()
        for folder, name, rows in [("aurora/evolve", "candidates", [{"repo": "demo", "action_id": "a1", "source_key": "ideas:proposals/route"}]),
                                   ("tidy", "followups", [{"repo": "demo", "class": "C11", "key": "route", "source_key": "evolve:a1"}])]:
            p = self.c.LOG_DIR / folder
            p.mkdir(parents=True)
            (p / ("candidates.json" if name == "candidates" else "last-report.json")).write_text(json.dumps({name: rows}))
        with patch.object(s, "peer_read", return_value={"entries": [{"repo": "demo", "slug": "route", "state": "queued"}]}):
            r.external()
        self.assertEqual({i["key"] for i in r.items}, {"evolve:a1", "tidy:C11:route", "ideas:proposals/route"})
        folded = b.fold(r.items)
        self.assertEqual(len(folded), 1)
        self.assertEqual(folded[0]["origins"], ["evolve", "proposal", "tidy"])

    def test_optional_source_locations_are_fenced_before_json_reads(self):
        for source, folder, filename, field, row in [
                ("evolve", "aurora/evolve", "candidates.json", "candidates", {"repo": "demo", "action_id": "hidden", "title": "Internal roadmap"}),
                ("tidy", "tidy", "last-report.json", "followups", {"repo": "demo", "class": "C11", "key": "hidden", "title": "Internal roadmap"})]:
            path = self.c.LOG_DIR / folder / filename
            path.parent.mkdir(parents=True)
            target = self.root / (source + "-private.json")
            target.write_text(json.dumps({field: [row]}))
            path.symlink_to(target)
            for member in (str(path), str(target)):
                with self.subTest(source=source, member=member):
                    self.reg["scopes"]["sealed-scope"]["repos"] = [member]
                    self.fence = b.Fence(self.c)
                    self.assertTrue(self.fence.source_hidden(path))
                    r = self.reader()
                    original = s.read_json
                    def read(p):
                        self.assertNotEqual(p, path, "fenced JSON must not be opened")
                        return original(p)
                    with patch.object(s, "peer_read", return_value=None), patch.object(s, "read_json", side_effect=read):
                        r.external()
                    self.assertEqual(r.items, [])
                    self.assertIn("fenced", r.states[source])
            path.unlink()

    def test_external_destinations_respect_explicit_repository_selection(self):
        self.reg["repos"]["other"] = {}
        self.doc.write_text(DOC.replace("lines: 120", "lines: 12000"))
        with patch.object(s, "load_peer", return_value=self.keel), patch.object(s, "peer_read", return_value=None):
            r = s.Sources(self.c, self.fence, [str(self.repo)])
        self.assertEqual(r.repo_identity("other"), "other", "the registry still resolves every identity for fencing")
        r.steps("demo", self.repo)
        for folder, filename, field, rows in [
                ("aurora/evolve", "candidates.json", "candidates", [{"repo": repo, "action_id": repo} for repo in ("demo", "other")]),
                ("tidy", "last-report.json", "followups", [{"repo": repo, "class": "C11", "key": repo} for repo in ("demo", "other")])]:
            p = self.c.LOG_DIR / folder
            p.mkdir(parents=True)
            (p / filename).write_text(json.dumps({field: rows}))
        with patch.object(s, "peer_read", return_value={"entries": [
                {"repo": repo, "slug": repo, "state": "queued"} for repo in ("demo", "other")]}):
            r.external()
        self.assertEqual({i["project"] for i in r.items}, {"demo"})
        self.assertEqual({i["kind"] for i in r.items}, {"step", "proposal", "evolve", "tidy"})
        for i in r.items:
            r.dependencies(i)
            i["est"] = b.estimate(i, b.PRIORS, .01, {})
        projects = b.rank(r.items, {k: str(v) for k, v in b.LIMITS.items()})
        self.assertEqual(projects[0]["share_list"], 300)
        self.assertEqual(next(i for i in r.items if i["key"] == "demo:docs/route.md#S2")["group"], "sailing")

    def test_source_scope_holds_a_row_targeting_an_open_repo(self):
        r = self.reader()
        p = self.c.LOG_DIR / "aurora/evolve"
        p.mkdir(parents=True)
        (p / "candidates.json").write_text(json.dumps({"scope": "sealed-scope", "candidates": [
            {"repo": "demo", "scope": "umbrella", "action_id": "held", "title": "never list"}]}))
        pool = str(self.c.PROJECTS / "sealed-repo/notes/soundings.json")
        with patch.object(s, "peer_read", return_value={"queue": pool, "entries": [{"repo": "demo", "slug": "held", "state": "queued"}]}):
            r.external()
        self.assertEqual(r.items, [])
        self.assertEqual(self.fence.fenced_items, 2)

    def test_external_repo_paths_keep_their_confidential_scope(self):
        # A source may live below a known public repo, in an unlisted scope member.
        # Its location must be judged before resolving it to the parent repo's key.
        nested = self.c.PROJECTS / "demo" / "sealed-area"
        self.reg["scopes"]["sealed-scope"]["repos"] = [str(nested)]
        self.fence = b.Fence(self.c)
        r = self.reader()
        for folder, name, row in [
                ("aurora/evolve", "candidates", {"repo": str(nested), "action_id": "held"}),
                ("tidy", "followups", {"repo": str(nested), "class": "C11", "key": "held"})]:
            p = self.c.LOG_DIR / folder
            p.mkdir(parents=True)
            (p / ("candidates.json" if name == "candidates" else "last-report.json")).write_text(
                json.dumps({name: [row]}))
        sounding = {"queue": str(nested / "soundings.json"),
                    "entries": [{"repo": "demo", "slug": "held", "state": "queued"}]}
        with patch.object(s, "peer_read", return_value=sounding):
            r.external()
        self.assertEqual(r.items, [])
        self.assertEqual(self.fence.fenced_items, 3)

    def test_external_records_keep_guarded_path_components(self):
        # Both a literal guarded component and a directory link into one must be
        # judged before they can resolve to the known public repository `demo`.
        target = self.root / "transcripts"
        target.mkdir()
        (self.repo / "linked-records").symlink_to(target, target_is_directory=True)
        for location in ("demo/transcripts", str(self.repo / "linked-records")):
            with self.subTest(location=location):
                self.fence = b.Fence(self.c)
                r = self.reader()
                for folder, name, row in [
                        ("aurora/evolve", "candidates", {"repo": location, "action_id": "held", "title": "Internal roadmap"}),
                        ("tidy", "followups", {"repo": location, "class": "C11", "key": "held", "title": "Internal roadmap"})]:
                    p = self.c.LOG_DIR / folder
                    p.mkdir(parents=True, exist_ok=True)
                    (p / ("candidates.json" if name == "candidates" else "last-report.json")).write_text(json.dumps({name: [row]}))
                with patch.object(s, "peer_read", return_value={"entries": [
                        {"repo": location, "slug": "held", "state": "queued", "title": "Internal roadmap"}]}):
                    r.external()
                self.assertEqual(r.items, [])
                self.assertEqual(self.fence.fenced_items, 3)
                self.assertNotIn("Internal roadmap", json.dumps(b.public(dict(b.empty("ok"), items=r.items), self.fence)))

    def test_external_sources_judge_every_scope_label(self):
        for labels in ({"scope": "umbrella", "target_scope": "sealed-scope"},
                       {"scope": [], "target_scope": "umbrella"},
                       {"scope": "umbrella", "target_scope": False},
                       {"scope": "", "target_scope": "umbrella"}):
            with self.subTest(labels=labels):
                self.fence = b.Fence(self.c)
                r = self.reader()
                for folder, name, row in [
                        ("aurora/evolve", "candidates", {"repo": "demo", "action_id": "held", **labels}),
                        ("tidy", "followups", {"repo": "demo", "class": "C11", "key": "held", **labels})]:
                    p = self.c.LOG_DIR / folder
                    p.mkdir(parents=True, exist_ok=True)
                    (p / ("candidates.json" if name == "candidates" else "last-report.json")).write_text(
                        json.dumps({name: [row]}))
                sounding = {"entries": [{"repo": "demo", "slug": "held", "state": "queued", **labels}]}
                with patch.object(s, "peer_read", return_value=sounding):
                    r.external()
                self.assertEqual(r.items, [])
                self.assertEqual(self.fence.fenced_items, 3)

    def test_external_envelope_scopes_cannot_be_masked_by_rows(self):
        r = self.reader()
        for folder, name, row in [
                ("aurora/evolve", "candidates", {"repo": "demo", "action_id": "held", "scope": "umbrella"}),
                ("tidy", "followups", {"repo": "demo", "class": "C11", "key": "held", "scope": "umbrella"})]:
            p = self.c.LOG_DIR / folder
            p.mkdir(parents=True)
            (p / ("candidates.json" if name == "candidates" else "last-report.json")).write_text(
                json.dumps({"target_scope": "sealed-scope", name: [row]}))
        sounding = {"scope": "sealed-scope", "entries": [
            {"repo": "demo", "slug": "held", "state": "queued", "scope": "umbrella"}]}
        with patch.object(s, "peer_read", return_value=sounding):
            r.external()
        self.assertEqual(r.items, [])
        self.assertEqual(self.fence.fenced_items, 3)

    def test_supplied_null_scopes_are_fenced_on_rows_and_envelopes(self):
        for field in ("scope", "target_scope"):
            for envelope in (False, True):
                with self.subTest(field=field, envelope=envelope):
                    self.fence = b.Fence(self.c)
                    r = self.reader()
                    for folder, name, row in [
                            ("aurora/evolve", "candidates", {"repo": "demo", "action_id": "held"}),
                            ("tidy", "followups", {"repo": "demo", "class": "C11", "key": "held"})]:
                        p = self.c.LOG_DIR / folder
                        p.mkdir(parents=True, exist_ok=True)
                        data = {name: [row]}
                        (data if envelope else row)[field] = None
                        (p / ("candidates.json" if name == "candidates" else "last-report.json")).write_text(json.dumps(data))
                    row = {"repo": "demo", "slug": "held", "state": "queued"}
                    sounding = {"entries": [row]}
                    (sounding if envelope else row)[field] = None
                    with patch.object(s, "peer_read", return_value=sounding):
                        r.external()
                    self.assertEqual(r.items, [])
                    self.assertEqual(self.fence.fenced_items, 3)

    def test_scheduled_sounding_reserves_its_folded_step(self):
        r = self.reader()
        r.steps("demo", self.repo)
        with patch.object(s, "peer_read", return_value={"entries": [
                {"repo": "demo", "slug": "route", "state": "scheduled", "source_key": "demo:docs/route.md#S2"}]}):
            r.external()
        sounding = next(i for i in r.items if i["kind"] == "proposal")
        self.assertTrue(sounding["at_sea"])
        folded = b.fold(r.items)
        for i in folded:
            r.dependencies(i)
            i["est"] = b.estimate(i, b.PRIORS, .01, {})
        b.rank(folded, {k: str(v) for k, v in b.LIMITS.items()})
        step = next(i for i in folded if i["key"] == "demo:docs/route.md#S2")
        self.assertTrue(step["at_sea"])
        self.assertEqual(step["group"], "at_sea")

    def test_parked_soundings_do_not_consume_the_decision_allowance(self):
        r = self.reader()
        with patch.object(s, "peer_read", return_value={"entries": [
                {"repo": "demo", "slug": "disproved-proposal", "state": "parked", "title": "Internal roadmap"},
                {"repo": "demo", "slug": "route", "state": "queued", "title": "A route"}]}):
            r.external()
        for i in r.items:
            i["est"] = b.estimate(i, b.PRIORS, .01, {})
        limits = {k: str(v) for k, v in b.LIMITS.items()}
        limits["decisions-week"] = "1"
        b.rank(r.items, limits)
        self.assertEqual([i["key"] for i in r.items], ["ideas:proposals/route"])
        self.assertTrue(r.items[0]["shown"])
        self.assertNotIn("Internal roadmap", json.dumps(b.public(dict(b.empty("ok"), items=r.items), self.fence)))

    def test_brief_paths_are_relative_to_the_repository_root(self):
        for heading in ("Steps: S2 of ", "Task: Build S2 of "):
            for doc in ("docs/route.md", "./docs/route.md", str(self.doc),
                        str(self.repo) + "/docs/../docs/route.md"):
                with self.subTest(heading=heading, doc=doc):
                    self.assertEqual(s.brief_keys(heading + doc, "demo", ["docs/route.md"], root=self.repo),
                                     {"demo:docs/route.md#S2"})
        wt = str(self.repo) + "/.claude/worktrees/t/docs/route.md"
        self.assertEqual(s.brief_keys("Task: Build S2 of " + wt, "demo", ["docs/route.md"], root=self.repo), {"demo:docs/route.md#S2"})
        other = self.c.PROJECTS / "other/docs/route.md"
        self.assertEqual(s.brief_keys("Steps: S2 of " + str(other), "demo", ["docs/route.md"], root=self.repo), set())
        # a brief written on another host names its own checkout: the tail after this repo's folder name
        self.assertEqual(s.brief_keys("Task: Build S2 of /elsewhere/projects/" + self.repo.name + "/docs/route.md",
                                      "demo", ["docs/route.md"], root=self.repo), {"demo:docs/route.md#S2"})
        self.assertEqual(s.brief_keys("Task: Build S2 of /elsewhere/projects/" + self.repo.name + "/docs/gone.md",
                                      "demo", ["docs/route.md"], root=self.repo), set())
        # a brief written in a worktree on another host, and a path whose repo-named part is not the checkout
        n = self.repo.name
        self.assertEqual(s.brief_keys("Task: Build S2 of /elsewhere/" + n + "/.claude/worktrees/wt/docs/route.md",
                                      "demo", ["docs/route.md"], root=self.repo), {"demo:docs/route.md#S2"})
        # the walk stops at the first tail that is a file here, as keel's does: a module's own docs folder is
        # no step doc of the repo, and its tail never lands on the top-level doc of the same name
        (self.repo / "modules" / n / "docs").mkdir(parents=True)
        (self.repo / "modules" / n / "docs" / "x.md").write_text("x")
        (self.repo / "docs" / "x.md").write_text("x")
        self.assertEqual(s.brief_keys("Steps: S2 of /elsewhere/" + n + "/modules/" + n + "/docs/x.md",
                                      "demo", ["docs/x.md"], root=self.repo), set())
        # a worktree root maps a brief by the repo's own name, not the worktree folder's
        wt_root = self.repo / ".claude/worktrees/topic"
        (wt_root / "docs").mkdir(parents=True)
        (wt_root / "docs/route.md").write_text("x")
        self.assertEqual(s.brief_keys("Task: Build S2 of /elsewhere/" + n + "/docs/route.md", "demo",
                                      ["docs/route.md"], root=wt_root), {"demo:docs/route.md#S2"})
        # the step's doc is the first dated doc on a Task line, not any `.md` before it
        self.assertEqual(s.brief_keys("Task: Build S2 (see AGENTS.md) of docs/route-2026-11-05.md", "demo",
                                      ["AGENTS.md", "docs/route-2026-11-05.md"], root=self.repo),
                         {"demo:docs/route-2026-11-05.md#S2"})

    def test_a_soundings_title_that_is_no_string_falls_back_to_its_slug(self):
        r = self.reader()
        with patch.object(s, "peer_read", return_value={"entries": [{"repo": "demo", "slug": "x", "title": 42, "state": "queued"}]}):
            r.external()
        got = next(i for i in r.items if i["kind"] == "proposal")
        self.assertEqual(got["title"], "x")
        b.estimate(got, b.PRIORS, .01, {})

    def test_a_fenced_sibling_of_a_set_is_never_read(self):
        sealed = self.repo / "docs/route-sealed-2026-11-05.md"
        sealed.write_text(DOC.replace("The CI lane", "Internal roadmap"))
        entry = self.repo / "docs/route-2026-11-05.md"
        entry.write_text(DOC + "\n[sealed](route-sealed-2026-11-05.md)\n")
        self.reg["scopes"]["sealed-scope"]["repos"] = ["sealed-repo", "demo/docs/route-sealed-*"]
        self.fence = b.Fence(self.c)
        r = self.reader()
        r.steps("demo", self.repo)
        i = copy.deepcopy(next(x for x in r.items if x["doc"] == "docs/route-2026-11-05.md"))
        i["after"] = ["sealed S2"]
        original = Path.read_text
        def read(path, *args, **kwargs):
            self.assertNotEqual(path.resolve(), sealed.resolve(), "a fenced sibling must not be read")
            return original(path, *args, **kwargs)
        with patch.object(Path, "read_text", read):
            r.dependencies(i)
        self.assertTrue(i["blocked"])

    def test_an_unreadable_set_entry_keeps_its_decisions_owed(self):
        entry = self.repo / "docs/route-2026-11-05.md"
        entry.write_bytes(DOC.encode() + b"\n[engine](route-engine-2026-11-05.md)\n\xe9\n")
        (self.repo / "docs/route-engine-2026-11-05.md").write_text(DOC)
        r = self.reader()
        r.steps("demo", self.repo)
        i = copy.deepcopy(next(x for x in r.items if x["doc"] == "docs/route-engine-2026-11-05.md" and x["step"] == "S2"))
        i["after"], i["decisions"], i["word_why"] = ["entry D1"], 0, None
        r.dependencies(i)
        self.assertEqual((i["decisions"], i["word_why"]), (1, "entry D1 needs an answer"))
        # filler words are never set slugs: `step S1` and `S1 and D1` read this doc's own S1 and D1
        for dep in ("step S1", "S1 and D1", "Step S1", "The S1", "S1 And D1"):
            i["after"], i["blocked"], i["decisions"], i["word_why"] = [dep], False, 0, None
            r.dependencies(i)
            self.assertEqual((i["blocked"], i["decisions"]), (False, 0), dep)

    def test_a_ref_is_never_read_as_a_set_slug(self):
        # `S3 S1` names two refs; S3 is not started, so the step is held, never sailing on S1 alone
        r = self.reader()
        r.steps("demo", self.repo)
        for dep in ("S3 S1", "S3 D1"):
            i = copy.deepcopy(next(x for x in r.items if x["step"] == "S2"))
            i["after"], i["blocked"], i["decisions"], i["word_why"] = [dep], False, 0, None
            r.dependencies(i)
            self.assertEqual((i["blocked"], i["blocked_why"]), (True, dep + " is not done"), dep)

    def test_a_symlink_loop_skips_its_path_alone(self):
        (self.repo / "docs/loop.md").symlink_to("loop.md")
        r = self.reader()
        r.steps("demo", self.repo)
        self.assertFalse(self.fence.torn)
        self.assertIn("demo:docs/route.md#S2", {i["key"] for i in r.items})

    def test_a_set_slug_is_read_whole_hyphens_and_all(self):
        done = DOC.replace("· lines: 120 · status: not started", "· lines: 120 · status: done")
        for slug, member, held in (("engine", done, False), ("in-flight", done, False), ("done-list", done, False),
                                   ("Step-two", done, False), ("step-done", DOC, True), ("in-the", DOC, True)):
            for f in list(self.repo.glob("docs/route-*.md")):
                f.unlink()
            (self.repo / "docs/route-2026-11-05.md").write_text(DOC + "\n[c](route-%s-2026-11-05.md)\n" % slug)
            (self.repo / ("docs/route-%s-2026-11-05.md" % slug)).write_text(member)
            r = self.reader()
            r.steps("demo", self.repo)
            i = copy.deepcopy(next(x for x in r.items if x["doc"] == "docs/route-2026-11-05.md" and x["step"] == "S3"))
            i["after"], i["blocked"], i["blocked_why"], i["decisions"], i["word_why"] = [slug + " S2"], False, None, 0, None
            r.dependencies(i)
            self.assertEqual((i["blocked"], i["blocked_why"]), (held, slug + " S2 is not done" if held else None), slug)

    def test_a_malformed_repo_value_is_an_unknown_repo(self):
        r = self.reader()
        for value in ("~acct-ghost/demo", "demo\x00x"):
            self.assertIsNone(r.repo_identity(value), repr(value))

    @unittest.skipIf(os.geteuid() == 0, "root reads a mode-000 folder")
    def test_an_unreadable_folder_skips_a_cross_host_brief_path_alone(self):
        locked = self.repo / "docs/locked"
        locked.mkdir()
        locked.chmod(0)
        self.addCleanup(locked.chmod, 0o755)
        self.assertEqual(s.brief_keys("Steps: S2 of /elsewhere/projects/demo/docs/locked/x.md", "demo",
                                      ["docs/route.md"], root=self.repo), set())

    def test_a_scoped_read_counts_no_open_repo_as_confidential(self):
        self.reg["repos"]["other"] = {}
        (self.c.PROJECTS / "other/docs").mkdir(parents=True)
        (self.c.PROJECTS / "other/docs/route.md").write_text(DOC)
        self.reg["scopes"]["open-scope"] = {"repos": ["demo"]}
        fence = b.Fence(self.c, "open-scope")
        rows = {"entries": [{"slug": "p%d" % n, "repo": "other", "state": "open"} for n in range(3)]
                + [{"slug": "q", "repo": "demo", "state": "open"}]}
        with patch.object(s, "load_peer", return_value=self.keel), \
                patch.object(s, "peer_read", side_effect=lambda name, *a, **k: rows if name == "soundings" else None):
            r = s.Sources(self.c, fence)
            r.collect()
        self.assertEqual(sorted(r.repos), ["demo"])
        self.assertEqual((fence.fenced_items, sorted(fence.fenced_repos)), (0, ["sealed-repo"]))
        self.assertIn("ideas:proposals/q", {i["key"] for i in r.items})
        self.assertNotIn("ideas:proposals/p0", {i["key"] for i in r.items})

    def test_a_scoped_read_judges_every_label_before_its_count(self):
        # each row is dropped from open-scope's view; only a confidential, null or unknown label counts
        cases = [({"repo": "other", "scope": "umbrella", "target_scope": "sealed-scope"}, None, 1),
                 ({"repo": "other", "target_scope": "sealed-scope"}, {"scope": "umbrella"}, 1),
                 ({"repo": "other", "scope": "umbrella", "target_scope": None}, None, 1),
                 ({"repo": "other", "scope": "umbrella", "target_scope": "no-such"}, None, 1),
                 ({"repo": "other", "scope": None}, None, 1),
                 ({"repo": "other", "scope": "umbrella"}, None, 0),
                 ({"repo": "demo", "scope": "umbrella"}, None, 0)]
        self.reg["repos"]["other"] = {}
        self.reg["scopes"]["open-scope"] = {"repos": ["demo"]}
        p = self.c.LOG_DIR / "aurora/evolve"
        p.mkdir(parents=True)
        for row, envelope, counted in cases:
            fence = b.Fence(self.c, "open-scope")
            (p / "candidates.json").write_text(json.dumps(dict(envelope or {}, candidates=[dict(row, action_id="x")])))
            with patch.dict(os.environ, {"EVOLVE_STATE": str(p)}), patch.object(s, "load_peer", return_value=self.keel), \
                    patch.object(s, "peer_read", return_value=None):
                r = s.Sources(self.c, fence)
                before = fence.fenced_items
                r.external()
            self.assertEqual((fence.fenced_items - before, [i["key"] for i in r.items if i["kind"] == "evolve"]),
                             (counted, []), (row, envelope))

    def test_a_brief_naming_a_symlink_loop_reads_no_step(self):
        (self.repo / "docs/loopdir").symlink_to("loopdir")
        for heading in ("Steps: S2 of ", "Task: Build S2 of "):
            self.assertEqual(s.brief_keys(heading + str(self.repo) + "/docs/loopdir/x.md", "demo",
                                          ["docs/route.md"], root=self.repo), set(), heading)

    def test_a_root_whose_key_cannot_be_read_is_fenced(self):
        loop = self.root / "outside/loop"
        def key(value):
            if str(value).endswith("/loop"):
                raise RuntimeError("Symlink loop from " + str(value))
            return Common.repo_key(self.c, value)
        with patch.object(self.c, "repo_key", key), patch.object(s, "load_peer", return_value=self.keel), \
                patch.object(s, "peer_read", return_value=None):
            r = s.Sources(self.c, self.fence, repos=[str(loop)])
        self.assertEqual((r.repos, self.fence.fenced_repos), ({}, {str(loop)}))

    def test_last_backlog_drops_external_rows_it_cannot_judge_again(self):
        doc = b.empty("ok")
        rows = [b.item("demo", k, k + ":x", "a " + k) for k in ("proposal", "evolve", "tidy", "todo")]
        for i in rows:
            i["est"] = b.estimate(i, b.PRIORS, 0.1, {})
        doc.update(items=rows, projects=[{"name": "demo"}], fenced={"repos": 0, "items": 0})
        out = b.refence(doc, self.fence)
        self.assertEqual([i["kind"] for i in out["items"]], ["todo"])
        # an external row it drops is not confidential: the fenced count stays as it was
        self.assertEqual(out["fenced"]["items"], 0)

    def test_a_fenced_set_entry_keeps_its_decisions_owed(self):
        # the entry holds an open D1; the component answers its own D1. With the entry fenced the set cannot
        # be read, and `entry D1` must stay owed rather than read as the component's own answered D1
        entry = self.repo / "docs/route-2026-11-05.md"
        entry.write_text(DOC.replace("Status: answered — 1 of 1", "Status: proposed — 0 of 1").replace(
            "➤ Answer:", "➤ Answer (unused):") + "\n[engine](route-engine-2026-11-05.md)\n")
        comp = self.repo / "docs/route-engine-2026-11-05.md"
        comp.write_text(DOC)
        self.reg["scopes"]["sealed-scope"]["repos"] = ["sealed-repo", "demo/docs/route-2026-*"]
        self.fence = b.Fence(self.c)
        r = self.reader()
        r.steps("demo", self.repo)
        i = copy.deepcopy(next(x for x in r.items if x["doc"] == "docs/route-engine-2026-11-05.md" and x["step"] == "S2"))
        i["after"], i["decisions"], i["word_why"] = ["entry D1"], 0, None
        r.dependencies(i)
        self.assertEqual((i["decisions"], i["word_why"]), (1, "entry D1 needs an answer"))

    def test_a_doc_name_holding_a_scrubbed_word_survives_the_next_pass(self):
        # an open doc whose file name holds a scope's word: its key is published scrubbed, and the next
        # pass's refence() finds the doc by that scrubbed path rather than dropping its items as confidential
        doc = self.repo / "docs/ask-sealed-road-2026-11-06.md"
        doc.write_text(DOC)
        self.reg["scopes"]["sealed"] = {"repos": [], "confidential": True}
        fence = b.Fence(self.c)
        key = fence.scrub("demo:docs/ask-sealed-road-2026-11-06.md#S2")
        self.assertIn("<scope>", key)
        i = b.item("demo", "step", key, "build it")
        i["est"] = b.estimate(i, b.PRIORS, 0.1, {})
        doc_ = dict(b.empty("ok"), items=[i], projects=[{"name": "demo"}])
        self.assertEqual([x["key"] for x in b.refence(doc_, fence)["items"]], [key])
        # two distinct docs that scrub to distinct paths are each found
        (self.repo / "docs/ask-sealed-road-2026-11-06").mkdir()
        (self.repo / "docs/ask-sealed-road-2026-11-06/ask-sealed-road-2026-11-06.md").write_text(DOC)
        twin = fence.scrub("demo:docs/ask-sealed-road-2026-11-06/ask-sealed-road-2026-11-06.md#S2")
        j = dict(i, key=twin)
        self.assertEqual([x["key"] for x in b.refence(dict(doc_, items=[i, j]), fence)["items"]], [key, twin])
        # a scrubbed path no doc has is dropped, as before
        k = dict(i, key=fence.scrub("demo:docs/gone-sealed-2026-11-06.md#S2"))
        self.assertEqual(b.refence(dict(doc_, items=[k]), fence)["items"], [])
        # two docs that scrub to the same path cannot be told apart: fail closed
        self.reg["scopes"]["vault"] = {"repos": [], "confidential": True}
        fence = b.Fence(self.c)
        (self.repo / "docs/ask-vault-road-2026-11-06.md").write_text(DOC)
        self.assertEqual(fence.scrub("demo:docs/ask-vault-road-2026-11-06.md#S2"), key)
        self.assertEqual(b.refence(doc_, fence)["items"], [])

    def test_pr_brief_without_a_local_object(self):
        r = self.reader()
        calls = []
        import base64
        def gh(args, cwd=None):
            calls.append(args)
            if args[1:3] == ["pr", "view"]:
                return json.dumps({"files": [{"path": "docs/handoff/2026-11-05-route.md"},
                                             {"path": "docs/handoff/2026-11-07-route-next.md"},
                                             {"path": "docs/handoff/2026-11-06-route.md"}]})
            return json.dumps({"encoding": "base64", "content": base64.b64encode(
                ("Task: Build S2 of " + str(self.doc) + "\n").encode()).decode()})
        with patch.object(s, "run", side_effect=gh):
            r.pr_briefs({"number": 3, "headRepositoryOwner": {"login": "acct-owner"},
                         "headRepository": {"name": "demo"}, "headRefOid": "abcd1234",
                         "headRefName": "claude/testhost/2026-11-06-route"}, self.repo, "demo", ["docs/route.md"])
        self.assertEqual(r.sea, {"demo:docs/route.md#S2"})
        self.assertEqual(len(calls), 2, "only the selected PR brief is read")
        self.assertIn("2026-11-06-route.md", calls[1][2])
        self.assertEqual(calls[1][1], "api")

    def git(self, *args):
        p = subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True, text=True,
                           env=dict(os.environ, GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="test@example.invalid",
                                    GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="test@example.invalid"))
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.strip()

    def test_at_sea_real_task_brief_local_seed_queue_and_pr(self):
        self.git("init", "-b", "main")
        self.git("add", ".")
        self.git("commit", "-m", "base")
        self.git("checkout", "-b", "claude/testhost/2026-11-06-route")
        brief = self.repo / "docs/handoff/2026-11-06-route.md"
        brief.parent.mkdir()
        # Pickup's real Task: sentence; no Steps: line.
        brief.write_text("Task: Build S2 of " + str(self.doc) + ": The CI lane\n")
        self.git("add", ".")
        self.git("commit", "-m", "seed")
        r = self.reader()
        r.steps("demo", self.repo)
        r.entries = [{"repo": str(self.repo), "state": "queued", "topic": "route"}]
        with patch.object(r, "gh_prs", return_value=[{"body": "Steps: S3 of ./docs/route.md", "headRefOid": ""}]), \
                patch.object(s, "peer_read", return_value="seed route · claude/testhost/2026-11-06-route in demo — brief x\n"):
            r.at_sea("demo", self.repo)
        self.assertEqual(r.sea, {"demo:docs/route.md#S2", "demo:docs/route.md#S3"})
        self.assertEqual(self.git("status", "--short"), "")

    def test_at_sea_selects_newest_brief_for_the_branch_topic(self):
        self.git("init", "-b", "main")
        self.git("add", ".")
        self.git("commit", "-m", "base")
        self.git("checkout", "-b", "claude/testhost/2026-11-06-route")
        folder = self.repo / "docs/handoff"
        folder.mkdir()
        (folder / "2026-11-06-route.md").write_text("Task: Build S2 of docs/route.md\n")
        (folder / "2026-11-07-next-route.md").write_text("Task: Build S3 of docs/route.md\n")
        self.git("add", ".")
        self.git("commit", "-m", "current brief and future handoff")

        def sea():
            r = self.reader()
            r.steps("demo", self.repo)
            with patch.object(r, "gh_prs", return_value=[]), patch.object(s, "peer_read", return_value=""):
                r.at_sea("demo", self.repo)
            return r.sea

        self.assertEqual(sea(), {"demo:docs/route.md#S2"}, "a future handoff is not active work")
        # Two topics may share a tip. Each branch still selects its own brief.
        self.git("branch", "claude/testhost/2026-11-07-next-route")
        self.assertEqual(sea(), {"demo:docs/route.md#S2", "demo:docs/route.md#S3"})
        self.git("branch", "-D", "claude/testhost/2026-11-07-next-route")
        (folder / "2026-11-08-route.md").write_text("Task: Build S3 of docs/route.md\n")
        self.git("add", ".")
        self.git("commit", "-m", "newest brief for current topic")
        self.assertEqual(sea(), {"demo:docs/route.md#S3"}, "only the newest same-topic brief counts")

    def test_at_sea_source_failures_survive_later_successes(self):
        for failures_first in (True, False):
            with self.subTest(failures_first=failures_first):
                r = self.reader()
                prs = [None, []] if failures_first else [[], None]
                seeds = [None, ""] if failures_first else ["", None]
                def git(root, *args):
                    return "" if args[0] == "for-each-ref" else None
                with patch.object(r, "git", side_effect=git), patch.object(r, "gh_prs", side_effect=prs), \
                        patch.object(s, "peer_read", side_effect=seeds), patch.dict(os.environ, {}, clear=False):
                    os.environ.pop("PLAN_NO_WHARF", None)
                    r.at_sea("demo", self.repo)
                    r.at_sea("other", self.repo)
                self.assertEqual(r.states["prs"], "unread")
                self.assertEqual(r.states["seeds"], "pickup unread or absent")

    def test_cross_doc_dependency_and_unknown_after(self):
        r = self.reader()
        self.repo.joinpath("docs/peer.md").write_text(DOC.replace("S1 — Foundation", "S9 — Foundation"))
        r.steps("demo", self.repo)
        i = copy.deepcopy(r.items[0])
        i["after"] = ["S9 of docs/peer.md"]
        r.dependencies(i)
        self.assertFalse(i["blocked"])
        i["after"] = ["after the other project's landing"]
        r.dependencies(i)
        self.assertTrue(i["blocked"])
        i["blocked"] = False
        i["after"] = ["S1 of another design"]
        r.dependencies(i)
        self.assertTrue(i["blocked"], "a named step alone cannot discharge an unresolved qualifier")
        i["blocked"] = False
        i["after"] = ["other:docs/peer.md#S9"]
        r.dependencies(i)
        self.assertTrue(i["blocked"], "a foreign repo's step must not match a local one")

    def test_rank_project_turns_word_block_and_sea(self):
        items = [b.item(p, "step", p + str(n), "demo", tier="worker", class_sails=True, lines=n * 50) for p in ("a", "b") for n in (1, 2)]
        for i in items:
            i["est"] = b.estimate(i, b.PRIORS, .01, {})
        projects = b.rank(items, {k: str(v) for k, v in b.LIMITS.items()})
        self.assertEqual([i["project"] for i in items if i["group"] == "sailing"], ["a", "b"])
        self.assertEqual(sum(i["group"] == "ready" for i in items), 2)
        self.assertEqual(len(projects), 2)

    def test_markdown_says_unknown_for_an_unknown_fenced_count(self):
        md = b.markdown(b.empty("scope registry unreadable; every source fenced"))
        self.assertIn("Confidential: unknown items", md)
        self.assertNotIn("None items", md)

    def test_an_unread_status_ranks_after_every_real_word(self):
        items = [b.item("demo", "step", "demo:a#S1", "unread", tier=None, class_sails=False, word_why="step status unread", lines=10),
                 b.item("demo", "step", "demo:a#S2", "real", tier="worker", class_sails=False, word_why="hands", lines=900)]
        for i in items:
            i["est"] = b.estimate(i, b.PRIORS, .01, {})
        b.rank(items, {k: str(v) for k, v in b.LIMITS.items()})
        self.assertEqual([i["title"] for i in items if i["group"] == "word"], ["real", "unread"])

    def test_all_outputs_keep_the_rank_order(self):
        items = [b.item("demo", "step", "demo" + str(n), "Route " + str(n),
                        tier="worker", class_sails=True, lines=n * 50) for n in (4, 3, 2, 1)]
        for i in items:
            i["est"] = b.estimate(i, b.PRIORS, .01, {})
        b.rank(items, {k: str(v) for k, v in b.LIMITS.items()})
        self.assertEqual([(i["group"], i["key"], i["rank"]) for i in items], [
            ("sailing", "demo1", 1), ("sailing", "demo2", 2),
            ("ready", "demo3", 1), ("ready", "demo4", 2)])
        doc = b.public(dict(b.empty("ok"), items=items), self.fence)
        self.assertEqual([i["key"] for i in doc["items"]], ["demo1", "demo2", "demo3", "demo4"])
        md = b.markdown(doc)
        self.assertLess(md.index("Route 1"), md.index("Route 2"))
        self.assertLess(md.index("Route 3"), md.index("Route 4"))

    def test_word_ranks_preserve_the_visible_decision_priority(self):
        items = [b.item("demo", "todo", "todo", "Cheap TODO", lines=1),
                 b.item("demo", "step", "hands", "Hands needed", human=True, lines=100),
                 b.item("demo", "step", "decision", "A decision", decisions=1, class_sails=True, lines=1000)]
        for i in items:
            i["est"] = b.estimate(i, b.PRIORS, .01, {})
        limits = {k: str(v) for k, v in b.LIMITS.items()}
        limits["decisions-week"] = "1"
        b.rank(items, limits)
        self.assertEqual([(i["key"], i["rank"], i["shown"]) for i in items],
                         [("decision", 1, True), ("hands", 2, False), ("todo", 3, False)])

    def test_live_limit_trial_reads_and_bad_values(self):
        for key, value in b.LIMITS.items():
            self.assertEqual(b.limit_value(key, self.c), str(value))
        for key, value in (("starts-pass", "0"), ("arm", "on"), ("project-share", "demo=30,other=20")):
            p = self.c.CONFIG / "live/helm" / ("backlog-" + key)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(value)
            # The real core's reader applies the live layer using the module's actual limits table.
            with patch.object(self.core, "CONFIG", self.c.CONFIG):
                self.assertEqual(b.limit_value(key, self.core), value)
        p = self.c.CONFIG / "helm/backlog-queue-max"
        p.parent.mkdir(parents=True)
        p.write_text("NaN")
        with self.assertRaises(ValueError):
            b.limit_value("queue-max", self.c)

    def test_project_shares_cannot_produce_nonfinite_budgets(self):
        p = self.c.CONFIG / "helm/backlog-project-share"
        p.parent.mkdir(parents=True)
        for value in ("demo=" + "9" * 400, "demo=1,demo=0", "demo=0,other=0",
                      "demo=" + "9" * 308 + ",other=" + "9" * 308):
            with self.subTest(value=value):
                p.write_text(value)
                with self.assertRaises(ValueError):
                    b.limit_value("project-share", self.c)
        p.write_text("demo=0,other=1")
        self.assertEqual(b.limit_value("project-share", self.c), "demo=0,other=1")

    def test_an_unnamed_project_weighs_as_the_named_ones_on_average(self):
        limits = {k: str(v) for k, v in b.LIMITS.items()}
        rows = []
        for p in ("demo", "other", "third", "fourth"):
            i = b.item(p, "todo", p + ":TODO.md[a]", "A route")
            i["est"] = b.estimate(i, b.PRIORS, .01, {})
            rows.append(i)
        for line in ("demo=0.7,other=0.3", "demo=70,other=30"):
            limits["project-share"] = line
            share = {p["name"]: p["share_list"] for p in b.rank(rows, limits)}
            self.assertEqual(share, {"demo": 105.0, "other": 45.0, "third": 75.0, "fourth": 75.0}, line)

    def test_large_finite_weights_produce_finite_normalized_shares(self):
        p = self.c.CONFIG / "helm/backlog-project-share"
        p.parent.mkdir(parents=True)
        p.write_text("demo=" + "9" * 306)
        limits = {k: str(v) for k, v in b.LIMITS.items()}
        limits["project-share"] = b.limit_value("project-share", self.c)
        for envelope in ("300", "1.7e308"):
            limits["week-list-usd"] = envelope
            i = b.item("demo", "todo", "demo:TODO.md[a]", "A route")
            i["est"] = b.estimate(i, b.PRIORS, .01, {})
            projects = b.rank([i], limits)
            self.assertEqual(projects[0]["share_list"], float(envelope))
            json.dumps(projects, allow_nan=False)
        limits["week-list-usd"] = "inf"
        with self.assertRaises(ValueError):
            b.rank([i], limits)

    def test_ci_pick_and_price_are_read_again(self):
        r = self.reader()
        p = self.c.CONFIG / "lighthouse/ci-lanes.json"
        p.parent.mkdir(parents=True)
        for name, rate in (("hosted-a", .01), ("hosted-b", .04)):
            p.write_text(json.dumps({"lanes": [{"name": name, "usd_per_minute": rate}]}))
            with patch.object(s, "peer_read", return_value="  pick: " + name + ", unchanged\n"), patch.dict(os.environ, {}, clear=False):
                os.environ.pop("PLAN_NO_GH", None)
                got = r.ci()
            self.assertEqual((got["demo"]["lane"], got["demo"]["usd_per_minute"]), (name, rate))
        # a BOM reads, as ci-provider reads the same file
        p.write_bytes(b"\xef\xbb\xbf" + json.dumps({"lanes": [{"name": "hosted-a", "usd_per_minute": .01}]}).encode())
        with patch.object(s, "peer_read", return_value="  pick: hosted-a, unchanged\n"), patch.dict(os.environ, {}, clear=False):
            os.environ.pop("PLAN_NO_GH", None)
            self.assertEqual(r.ci()["demo"]["usd_per_minute"], .01)
        p.write_text(json.dumps({"lanes": [{"name": "whole", "usd_per_minute": .02},
                                           {"name": "linux", "usd_per_minute": .04}]}))
        for state, expected in (("false, stays (lane linux: out)", "whole"), ("true, stays (lane linux: eligible)", "linux")):
            with patch.object(s, "peer_read", return_value="  pick: whole, unchanged\n  share CI_LINUX_ELSEWHERE: " + state):
                self.assertEqual(r.ci()["demo"]["lane"], expected)

    def test_ci_share_moves_use_the_selected_lanes_price(self):
        provider = b.load_peer("ci-provider")
        self.assertIsNotNone(provider, "use ci-provider's real reporting functions")
        r = self.reader()
        p = self.c.CONFIG / "lighthouse/ci-lanes.json"
        p.parent.mkdir(parents=True)
        p.write_text(json.dumps({"lanes": [{"name": "whole-free", "usd_per_minute": 0},
                                          {"name": "linux-hosted", "usd_per_minute": .04}]}))
        cases = [({"provider": "actions", "projects": {"owner/demo": "actions"}, "runs_on": "ubuntu-latest"},
                  "actions", True, "CI_LINUX_RUNS_ON"),
                 ({"provider": "circleci", "projects": {"owner/demo": "org/linux"}},
                  "org/old", False, "CI_LINUX_TARGET")]
        for fields, current, reads_runs, move in cases:
            lane = {"name": "linux-hosted", **fields}
            report = io.StringIO()
            with contextlib.redirect_stdout(report):
                provider.share_move("owner/demo", lane, current, "eligible", apply=False, dry=True,
                                    now=0, runs='["self-hosted","Linux"]', reads_runs=reads_runs)
            self.assertIn("share " + move + ":", report.getvalue())
            for flag, expected in (("", "linux-hosted"),
                                   ("  share CI_LINUX_ELSEWHERE: true, stays (lane linux-hosted: eligible)\n", "linux-hosted"),
                                   ("  share CI_LINUX_ELSEWHERE: false → true (lane linux-hosted: eligible)\n", "linux-hosted"),
                                   ("  share CI_LINUX_ELSEWHERE: true → false (lane linux-hosted: out)\n", "whole-free")):
                with self.subTest(move=move, flag=flag):
                    text = "  pick: whole-free, unchanged\n" + report.getvalue() + flag
                    with patch.object(s, "peer_read", return_value=text), patch.dict(os.environ, {}, clear=False):
                        os.environ.pop("PLAN_NO_GH", None)
                        ci = r.ci()["demo"]
                    self.assertEqual(ci["lane"], expected)
                    self.assertEqual(ci["state"], "ok")
                    i = b.item("demo", "step", "demo:docs/route.md#S2", "The CI lane", tier="worker")
                    estimate = b.estimate(i, b.PRIORS, .01, ci)
                    self.assertEqual(estimate["money_usd"], 1.4 if expected == "linux-hosted" else 0)

    def test_board_snapshot_script_safety_and_view(self):
        import helm_render as h
        doc = b.empty("ok")
        doc["sources"]["test"] = "</script><script>bad</script>"
        with patch.object(h, "_keel", return_value=type("K", (), {"foundation_head": staticmethod(lambda: "<style></style>")})()):
            page = h.board_page({"as_of": "now"}, "test", backlog_doc=doc)
        self.assertIn('id="backlog-snapshot"', page)
        self.assertIn("window.BACKLOG_VIEW", page)
        self.assertNotIn("</script><script>bad", page)
        self.assertNotIn("{{BACKLOG", page)
        self.assertIn("backlog.json", h.BOARD_DEPLOYED)

    def test_cli_reads_real_sources_with_scratch_config(self):
        self.c.CONFIG.joinpath("regatta").mkdir(parents=True)
        self.c.CONFIG.joinpath("regatta/guarded").write_text("")
        self.c.CONFIG.joinpath("regatta/projects").write_text(str(self.c.PROJECTS))
        self.c.CONFIG.joinpath("regatta/log-dir").write_text(str(self.c.LOG_DIR))
        registry = self.root / "registry.json"
        registry.write_text(json.dumps(self.reg))
        cli = BIN.parent / "libexec/helm"
        env = dict(os.environ, REGATTA_CONFIG=str(self.c.CONFIG), CLAUDE_REPOS_JSON=str(registry),
                   PLAN_NO_GH="1", PLAN_NO_WHARF="1", HOME=str(self.root / "user"))
        raw = subprocess.run([str(cli), "backlog", "--repo", str(self.repo), "--json"], env=env,
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(raw.returncode, 0, raw.stderr)
        doc = json.loads(raw.stdout)
        self.assertEqual(len(doc["items"]), 3)
        self.assertEqual(doc["counts"]["sailing"], 1)
        self.assertEqual(doc["counts"]["blocked"], 1)
        self.assertEqual(doc["counts"]["word"], 1)
        raw = subprocess.run([str(cli), "backlog", "--repo", str(self.repo)], env=env,
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(raw.returncode, 0, raw.stderr)
        self.assertIn("Read-only preview", raw.stdout)
        self.assertEqual(self.doc.read_text(), DOC)


    def test_scrub_keeps_schema_keys_and_whole_words(self):
        # an absolute confidential entry under the projects folder: its folders are no words
        self.reg["scopes"]["sealed-scope"]["repos"] = ["sealed-repo", str(self.c.PROJECTS / "one")]
        fence = b.Fence(self.c)
        doc = b.empty("ok")
        i = b.item("demo", "todo", "demo:TODO.md[a]", "done money is gone; one-api moved")
        i["est"] = b.estimate(i, b.PRIORS, 0.1, {})
        doc.update(items=[i], projects=[{"name": "demo"}],
                   budgets={"money": {"lanes": {"one": {"lane": "x"}, "demo": {"lane": "y"}}}})
        out = b.public(doc, fence)
        self.assertIn("projects", out)
        self.assertEqual(out["projects"], [{"name": "demo"}])
        self.assertEqual(out["items"][0]["title"], "done money is gone; <scope>-api moved")
        self.assertEqual(sorted(out["budgets"]["money"]["lanes"]), ["<scope>", "demo"], "a data key still scrubs")

    def test_scoped_read_keeps_its_own_names(self):
        self.reg["repos"].update({"sealed/one": {}, "sealed/two": {}})
        self.reg["scopes"]["sealed-scope"]["repos"] = ["sealed/one", "sealed/two"]
        (self.c.PROJECTS / "sealed/one").mkdir(parents=True)
        with self.cwd(self.c.PROJECTS / "sealed/one"), self.held(self.c.PROJECTS / "sealed"):
            fence = b.Fence(self.c, "sealed-scope")
        doc = b.empty("ok")
        items = []
        for repo in ("sealed/one", "sealed/two"):
            i = b.item(repo, "step", repo + ":docs/x.md#S1", "build it")
            i["est"] = b.estimate(i, b.PRIORS, 0.1, {})
            items.append(i)
        doc.update(items=items)
        keys = [i["key"] for i in b.public(doc, fence)["items"]]
        self.assertEqual(keys, ["sealed/one:docs/x.md#S1", "sealed/two:docs/x.md#S1"])

    @contextlib.contextmanager
    def held(self, *roots):
        """sheep_gate holds the folders under ROOTS, as the real gate holds a confidential checkout."""
        roots = [Path(r).resolve() for r in roots]
        def reason(cwd=None, **_):
            h = Path(cwd).resolve()
            return "confidential" if any(h == r or r in h.parents for r in roots) else None
        with patch.object(b.helmlib._sheep_gate, "private_reason", side_effect=reason):
            yield

    def git_in(self, *args, cwd):
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="test@example.invalid",
                   GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="test@example.invalid")
        subprocess.run(["git", *args], cwd=str(cwd), env=env, check=True, capture_output=True)

    def sealed_with_outside_worktree(self):
        sealed = self.c.PROJECTS / "sealed-repo"
        (sealed / "docs").mkdir(parents=True)
        (sealed / "TODO.md").write_text("- [sealed-item] **Sealed plan**\n")
        self.git_in("init", "-q", "-b", "main", cwd=sealed)
        self.git_in("add", "-A", cwd=sealed)
        self.git_in("commit", "-qm", "x", cwd=sealed)
        wt = self.root / "elsewhere/outside-wt"
        wt.parent.mkdir(parents=True)
        self.git_in("worktree", "add", "-q", str(wt), cwd=sealed)
        import common
        self.c.git_checkout = common.git_checkout
        self.addCleanup(lambda: self.c.__dict__.pop("git_checkout", None))
        return sealed, wt

    def test_an_outside_worktree_never_reads_its_confidential_scope(self):
        sealed, wt = self.sealed_with_outside_worktree()
        with self.held(sealed):
            with self.cwd(wt), self.assertRaises(b.ScopeRefused):
                b.Fence(self.c, "sealed-scope")
            with self.cwd(sealed / "docs"):
                self.assertEqual(b.Fence(self.c, "sealed-scope").scope, "sealed-scope")
            # a folder the gate does not hold is refused even when the scope's entry takes it
            self.reg["scopes"]["sealed-scope"]["repos"].append("*-client")
            loose = self.root / "elsewhere/x-client"
            loose.mkdir()
            with self.cwd(loose), self.assertRaises(b.ScopeRefused):
                b.Fence(self.c, "sealed-scope")

    def test_a_shared_repo_read_fences_an_outside_worktree_by_its_checkout(self):
        sealed, wt = self.sealed_with_outside_worktree()
        fence = b.Fence(self.c)
        with patch.object(s, "load_peer", return_value=self.keel), \
                patch.object(s, "peer_read", side_effect=lambda name, *a, **k: "sealed-item\tSealed plan\n" if name == "todo-md" else None):
            r = s.Sources(self.c, fence, [str(wt)])
            r.collect()
        self.assertEqual(r.items, [])
        self.assertEqual(len(fence.fenced_repos), 1)
        self.assertNotIn("Sealed plan", json.dumps(b.public(dict(b.empty("ok"), items=r.items), fence)))

    def test_an_open_scope_named_like_a_guarded_repo_still_scrubs_it(self):
        self.reg["repos"]["transcripts"] = {}
        self.reg["scopes"]["transcripts"] = {"repos": ["demo"]}
        self.reg["scopes"]["sealed-scope"]["repos"] = ["sealed/one"]
        self.reg["scopes"]["one"] = {"repos": ["demo"]}
        for scope in ("transcripts", "one"):
            fence = b.Fence(self.c, scope)
            self.assertEqual(fence.scrub("cites transcripts and sealed/one"), "cites <scope> and <scope>/<scope>", scope)

    @contextlib.contextmanager
    def cwd(self, path):
        here = os.getcwd()
        os.chdir(path)
        try:
            yield
        finally:
            os.chdir(here)

    def test_a_confidential_scope_is_read_only_inside_it_on_every_host(self):
        inside = self.c.PROJECTS / "sealed-repo"
        (inside / "docs").mkdir(parents=True)
        # the yard (the fixture's host) from an open repo's folder: refused, as on any other host
        for host in ("testhost", "elsewhere"):
            with self.cwd(self.repo), patch.object(self.c, "host_name", return_value=host, create=True):
                with self.assertRaises(b.ScopeRefused):
                    b.Fence(self.c, "sealed-scope")
        with self.cwd(inside), self.held(inside):
            self.assertEqual(b.Fence(self.c, "sealed-scope").scope, "sealed-scope")
        with self.cwd(inside), self.assertRaises(b.ScopeRefused):
            b.Fence(self.c, "sealed-scope")   # inside the scope, but no folder the gate holds
        # a subfolder reads by its checkout; without one it is judged by itself, and refused
        with self.cwd(inside / "docs"), self.held(inside):
            with self.assertRaises(b.ScopeRefused):
                b.Fence(self.c, "sealed-scope")
            self.c.git_checkout = lambda here: str(inside)
            try:
                self.assertEqual(b.Fence(self.c, "sealed-scope").scope, "sealed-scope")
            finally:
                del self.c.git_checkout

    def test_the_cli_prints_the_scope_refusal_whole(self):
        helm = BIN.parent / "libexec/helm"
        env = dict(os.environ, CLAUDE_REPOS_JSON=str(self.root / "registry.json"))
        Path(env["CLAUDE_REPOS_JSON"]).write_text(json.dumps(self.reg))
        r = subprocess.run([sys.executable, str(helm), "backlog", "--scope", "sealed-scope", "--json"],
                           cwd=str(self.repo), env=env, capture_output=True, text=True, timeout=120)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("read only inside that scope", r.stderr)

    def test_an_open_scope_read_follows_the_guarded_policy(self):
        self.reg["repos"]["transcripts"] = {}
        self.reg["scopes"]["open-scope"] = {"repos": ["demo", "transcripts"]}
        self.assertTrue(b.helmlib.guarded("transcripts", include_scopes=False))
        fence = b.Fence(self.c, "open-scope")
        self.assertTrue(fence.shared)
        self.assertTrue(fence.hidden("transcripts"))
        self.assertTrue(fence.source_hidden(self.c.PROJECTS / "transcripts/docs/x.md"))
        self.assertFalse(fence.hidden("demo"))
        self.assertEqual(fence.scrub("transcripts:docs/plan.md#S2"), "<scope>:docs/plan.md#S2")
        with patch.object(b.helmlib._sheep_gate, "_GUARDED", None):
            fence = b.Fence(self.c, "open-scope")
            self.assertTrue(fence.blind)
            with patch.object(b.helmlib, "_common", return_value=self.c), patch.object(s, "Sources") as read:
                doc = b.build(scope="open-scope")
            read.assert_not_called()
            self.assertEqual(doc["items"], [])

    def test_superseded_set_relative_and_pruned_landed_dependencies(self):
        r = self.reader()
        self.doc.write_text(DOC.replace("S1 — Foundation** · session `worker` | project `demo` | — · status: done",
                                        "S1 — Foundation** · session `worker` | project `demo` | — · status: superseded"))
        r.steps("demo", self.repo)
        i = copy.deepcopy(r.items[0])
        i["after"] = ["S1"]
        r.dependencies(i)
        self.assertFalse(i["blocked"], "a superseded step is met, as keel reads it")
        i["after"] = ["entry D1"]
        r.dependencies(i)
        self.assertFalse(i["blocked"], "a doc of no set reads `entry D1` as its own D1")
        self.assertEqual(i["decisions"], 0)
        i["after"] = ["claude/x/2026-01-01-gone landed"]
        merged = json.dumps([{"headRefOid": "abc", "mergedAt": "2026-01-02T00:00:00Z"}])
        # pruned: no local or origin ref, and origin's own answer (ls-remote) holds no such branch (backlog S4)
        with patch.dict(os.environ, {"PLAN_NO_GH": ""}), patch.object(s, "run", return_value=merged), \
             patch.object(r, "git", side_effect=lambda root, *a: "" if a[0] == "ls-remote" else None):
            r.dependencies(i)
        self.assertFalse(i["blocked"], "a pruned branch with a merged PR has landed")
        with patch.dict(os.environ, {"PLAN_NO_GH": ""}), patch.object(s, "run", return_value=merged), \
             patch.object(r, "git", return_value="def\n"):
            r.dependencies(i)
        self.assertTrue(i["blocked"], "a ref past the merged head holds newer work")
        # the house style writes a branch in backticks; a PR as `<repo>#N` when <repo> is the step's own
        i["after"], i["blocked"] = ["`claude/x/2026-01-01-gone` landed"], False
        with patch.dict(os.environ, {"PLAN_NO_GH": ""}), patch.object(s, "run", return_value=merged), \
             patch.object(r, "git", side_effect=lambda root, *a: "" if a[0] == "ls-remote" else None):
            r.dependencies(i)
        self.assertFalse(i["blocked"], "a backticked branch reads as the branch")
        pr = json.dumps({"mergedAt": "2026-01-02T00:00:00Z"})
        for dep, blocked, where in (("demo#459", False, []), ("#459", False, []), ("PR #459 merged", False, []),
                                    ("org/demo#459", False, ["--repo", "org/demo"]),
                                    ("twin-org/demo#459", False, ["--repo", "twin-org/demo"]), ("elsewhere#459", True, None)):
            i["after"], i["blocked"] = [dep], False
            with patch.dict(os.environ, {"PLAN_NO_GH": ""}), patch.object(s, "run", return_value=pr) as called:
                r.dependencies(i)
            self.assertEqual(i["blocked"], blocked, dep)
            if where is not None:
                # an owner-qualified PR is read in that repo, never as this checkout's PR N
                self.assertEqual(called.call_args[0][0], ["gh", "pr", "view", "459"] + where + ["--json", "mergedAt"], dep)
        i["after"], i["blocked"] = ["twin-org/demo#459"], False
        with patch.dict(os.environ, {"PLAN_NO_GH": ""}), patch.object(s, "run", return_value=None):
            r.dependencies(i)
        self.assertTrue(i["blocked"], "an unread PR in another owner's repo stays blocked")

    def test_limit_trial_read_refuses_with_its_own_exit(self):
        cfg = self.root / "cfg"
        (cfg / "live/helm").mkdir(parents=True)
        (cfg / "live/helm/backlog-arm").write_text("maybe")
        env = dict(os.environ, REGATTA_CONFIG=str(cfg))
        cli = BIN.parent / "libexec/helm"
        p = subprocess.run([str(cli), "backlog", "--limit", "arm"], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertIn("off, bugs, or on", p.stderr)
        (cfg / "live/helm/backlog-arm").write_text("bugs")
        p = subprocess.run([str(cli), "backlog", "--limit", "arm"], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual((p.returncode, p.stdout.strip()), (0, "bugs"), p.stderr)
        (cfg / "live/helm/backlog-model").write_text("bugs")
        p = subprocess.run([str(cli), "backlog", "--limit", "model"], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertIn("off or on", p.stderr)
        (cfg / "live/helm/backlog-arm").write_text("on")
        p = subprocess.run([str(cli), "backlog", "--limit", "arm"], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual((p.returncode, p.stdout.strip()), (0, "on"), p.stderr)

    def _backlog_cmd(self, body):
        """A stand-in for `helm backlog --json`: a python script under this case's root, run by the supervisor."""
        f = self.root / ("stand-in-%d.py" % len(list(self.root.glob("stand-in-*.py"))))
        f.write_text(body)
        return "%s %s" % (sys.executable, f)

    def _until(self, test, what, limit=20):
        import time
        end = time.time() + limit
        while time.time() < end:
            if test():
                return
            time.sleep(0.1)
        self.fail(what)

    def test_board_writes_before_a_slow_backlog(self):
        import helm_render as h
        d = self.root / "overview"
        d.mkdir()
        self.assertEqual(h.backlog_last(d)["sources"]["registry"], "not read yet")
        (d / "backlog.json").write_text(json.dumps({"items": [], "sources": {"registry": "last"}}))
        self.assertEqual(h.backlog_last(d)["sources"]["registry"], "last")
        cache, kid = self.root / "cache", self.root / "grandchild.pid"
        # the build's own child (a git or gh read) records its pid and outlives the build unless its group is killed
        slow = self._backlog_cmd("import subprocess, sys, time\n"
                                 "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
                                 "open(%r, 'w').write(str(p.pid))\ntime.sleep(60)\n" % str(kid))
        # 10 s, not 2: the deadline also covers the supervisor's and the stand-in's Python starts, which a loaded runner
        # slows past 2 s before the stand-in records its child (traps-suites, shortened deadlines)
        with patch.dict(os.environ, {"PLAN_NO_BACKLOG": "", "HELM_BOARD_POLL": "", "HELM_BACKLOG_DEADLINE": "10",
                                     "HELM_BACKLOG_CMD": slow}), patch.object(h, "cache_root", return_value=cache):
            self.assertIsNone(h.backlog_fresh(), "a missed deadline keeps the last backlog")
        self.assertTrue(kid.is_file(), "the stand-in's own child started")
        pid = int(kid.read_text())

        def gone():
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return True
            except PermissionError:
                return False
            # a killed child not yet reaped by its (also killed) parent reads as a zombie: ended
            st = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
            return not st or st.startswith("Z")
        self._until(gone, "the build's own child outlived the deadline (backlog-s4-reads)")
        self.assertFalse((cache / "backlog-build.pid").exists(), "a killed build leaves no live pid file")
        failing = self._backlog_cmd("import sys\nsys.stderr.write('/secret/path')\nsys.exit(1)\n")
        with patch.dict(os.environ, {"PLAN_NO_BACKLOG": "", "HELM_BOARD_POLL": "", "HELM_BACKLOG_DEADLINE": "20",
                                     "HELM_BACKLOG_CMD": failing}), patch.object(h, "cache_root", return_value=cache), \
                patch.object(b.helmlib, "_common", return_value=self.c):
            got = h.backlog_fresh()
        self.assertEqual(got["sources"]["registry"], "a required backlog input is unreadable")
        self.assertNotIn("secret", json.dumps(got))

    def test_the_polls_backlog_builds_beside_the_board_never_in_it(self):
        import helm_render as h
        cache, count = self.root / "cache", self.root / "builds.txt"
        doc = b.empty("built")
        # a built doc's fenced count (empty()'s is None), so the page checks below reach the as_of comparison
        doc.update(as_of="2026-12-13T00:00:00+00:00", fenced={"repos": 0, "items": 0})
        (self.root / "doc.json").write_text(json.dumps(doc))
        quick = self._backlog_cmd("import sys\nopen(%r, 'a').write('x')\nsys.stdout.write(open(%r).read())\n"
                                  % (str(count), str(self.root / "doc.json")))
        env = {"PLAN_NO_BACKLOG": "", "HELM_BOARD_POLL": "1", "HELM_BACKLOG_CMD": quick, "HELM_BACKLOG_EVERY": "900"}
        with patch.dict(os.environ, env), patch.object(h, "cache_root", return_value=cache), \
                patch.object(b.helmlib, "_common", return_value=self.c):
            self.assertIsNone(h.backlog_fresh(), "the first pass starts the build and waits for nothing")
            self._until(lambda: h._backlog_built() is not None and not h._backlog_running(), "the build never wrote")
            got = h.backlog_fresh()
            self.assertEqual(got["sources"]["registry"], "built", "the next pass takes the finished build")
            again = h.backlog_fresh(got)
            self.assertEqual(again["sources"]["registry"], "built", "a young build shows on every pass, not once")
            newer = dict(got, as_of="2026-12-14T00:00:00+00:00", fenced={"repos": 0, "items": 0})
            self.assertIsNone(h.backlog_fresh(newer), "a build older than the page's (a starter's pass since) never replaces it")
            self.assertEqual(h.backlog_fresh(b.empty("scope registry unreadable"))["sources"]["registry"], "built",
                             "an empty page, stamped now, is built from nothing: a young build replaces it")
            first_at = h._backlog_built()["at"]
        self.assertEqual(count.read_text(), "x", "a build younger than HELM_BACKLOG_EVERY is not started again")
        with patch.dict(os.environ, dict(env, HELM_BACKLOG_EVERY="0")), patch.object(h, "cache_root", return_value=cache), \
                patch.object(b.helmlib, "_common", return_value=self.c):
            h.backlog_fresh(got)
            self._until(lambda: count.read_text() == "xx", "a build past HELM_BACKLOG_EVERY starts the next")
            # its supervisor still writes the build and its pid file: wait it out, or tearDown races those writes
            self._until(lambda: h._backlog_built()["at"] != first_at and not h._backlog_running(), "the next build never ended")
        src = inspect.getsource(h.backlog_supervise)
        self.assertIn("killpg", src)
        self.assertNotIn("threading", inspect.getsource(h.backlog_fresh), "the build never runs in the board's process")


    def test_a_build_shows_whole_while_its_fence_reads_the_same(self):
        # as read_pass takes the starter's: a build made under today's registry and guards keeps its external rows (a
        # proposal), one made under others is judged again (they wait for the next build), and a stale one is not shown
        import helm_render as h
        import time as _t
        cache = self.root / "cache"
        cache.mkdir()
        doc = b.empty("ok")
        rows = [b.item("demo", k, k + ":x", "a " + k) for k in ("proposal", "todo")]
        for i in rows:
            i["est"] = b.estimate(i, b.PRIORS, 0.1, {})
        doc.update(items=rows, projects=[{"name": "demo"}], fenced={"repos": 0, "items": 0})
        doc = b.public(doc, self.fence)
        env = {"PLAN_NO_BACKLOG": "", "HELM_BOARD_POLL": "1", "HELM_BACKLOG_EVERY": "900"}

        def shown(sig, age=0):
            (cache / "backlog-build.json").write_text(json.dumps({"at": _t.time() - age, "sig": sig, "doc": doc}))
            with patch.dict(os.environ, env), patch.object(h, "cache_root", return_value=cache), \
                    patch.object(h, "_backlog_start", return_value=None), patch.object(b.helmlib, "_common", return_value=self.c):
                got = h.backlog_fresh()
            return got and sorted(i["kind"] for i in got["items"])
        self.assertEqual(shown(b.pass_sig(b.Fence(self.c))), ["proposal", "todo"])
        self.assertEqual(shown("another registry"), ["todo"])
        self.assertIsNone(shown(b.pass_sig(b.Fence(self.c)), age=4000))

    def test_the_supervisor_signs_a_build_only_when_its_fence_held(self):
        # the sig is read before and after the build: one that moved drops it, and the board judges the build again
        import helm_render as h
        out, pidf = self.root / "build.json", self.root / "build.pid"
        cmd = shlex.split(self._backlog_cmd("import json, sys\nsys.stdout.write(json.dumps({'items': []}))\n"))
        for sigs, want in ((["a", "a"], "a"), (["a", "b"], None)):
            seq = iter(sigs)
            with patch.object(b, "pass_sig", side_effect=lambda fence: next(seq)), patch.object(h.os, "nice"), \
                    patch.object(b.helmlib, "_common", return_value=self.c):
                h.backlog_supervise(str(out), 20, str(pidf), cmd)
            self.assertEqual(json.loads(out.read_text())["sig"], want, sigs)

    def test_keels_step_project_names_is_backlogs_twin(self):
        # keel's lookout and the backlog decide alike whether a step is this repo's (backlog-s4-reads): one
        # table through both readers' name functions, keel loaded from its own file (it imports no helm module)
        import backlog_sources as s
        from importlib.machinery import SourceFileLoader
        from importlib.util import module_from_spec, spec_from_loader
        loader = SourceFileLoader("keel_twin", str(Path(__file__).resolve().parents[2] / "keel" / "bin" / "keel"))
        k = module_from_spec(spec_from_loader(loader.name, loader))
        loader.exec_module(k)
        for seg in ("`demo`", "`demo` + `other`", "demo and other", "`demo` (`bin/x` is born in `modules/x/bin/`)",
                    "`demo` (with `other` too)", "`demo` (wharf, core)", "the lab's identity repo + `demo`", "demo, `other`"):
            self.assertEqual(sorted(k.step_project_names(seg)), sorted(s.project_names(seg)), seg)
        self.assertEqual(sorted(s.project_names("`demo` (`bin/x` is born in `modules/x/bin/`)")), ["demo"])
        self.assertEqual(sorted(s.project_names("`demo` (with `other` too)")), ["demo", "other"])

    def test_scrub_reaches_glued_words_and_spares_the_vocabulary(self):
        self.reg["repos"].update({"acme/re": {}, "acme/pr": {}})
        self.reg["scopes"]["sealed-scope"]["repos"] = ["sealed-repo", "acme/re", "acme/pr"]
        self.reg["scopes"]["sealed"] = {"repos": [], "confidential": True}
        fence = b.Fence(self.c)
        for text in ("claude/h/2026-11-06-sealed-portal landed", "client-sealed rollout", "the_sealed thing"):
            self.assertNotIn("sealed", fence.scrub(text), text)
        self.assertEqual(fence.scrub("ready prior work"), "ready prior work")
        doc = b.empty("ok")
        i = b.item("demo", "todo", "demo:TODO.md[a]", "x", group="ready")
        i["est"] = b.estimate(i, b.PRIORS, 0.1, {})
        doc.update(items=[i])
        out = b.public(doc, fence)["items"][0]
        self.assertEqual((out["group"], out["kind"]), ("ready", "todo"))
        self.assertTrue(out["est"]["lines_from"].startswith("prior"))

    def survives(self, fence, project):
        """An item of PROJECT published by one pass and judged again by the next."""
        doc = b.empty("ok")
        i = b.item(project, "todo", project + ":TODO.md[a]", "ship " + project)
        i["est"] = b.estimate(i, b.PRIORS, 0.1, {})
        doc.update(items=[i], projects=[{"name": project}])
        return [x["project"] for x in b.refence(b.public(doc, fence), fence)["items"]]

    def test_an_open_repo_named_with_a_folder_word_keeps_its_items(self):
        # backlog-s4-reads: an open `clients/acme-tools` beside a confidential `clients/acme/*`
        self.reg["repos"].update({"clients/acme-tools": {}, "clients/acme/api": {}, "acme-tools-ops": {}})
        self.reg["scopes"]["sealed-scope"]["repos"] = ["sealed-repo", "clients/acme/*", "acme-tools-ops"]
        fence = b.Fence(self.c)
        self.assertEqual(fence.scrub("clients/acme-tools"), "clients/acme-tools")
        self.assertEqual(self.survives(fence, "clients/acme-tools"), ["clients/acme-tools"])
        # the confidential repo's own key still scrubs, one that runs past the open key's span included
        for text in ("clients/acme/api", "acme-tools-ops", "see clients/acme-tools-ops"):
            self.assertNotIn("acme", fence.scrub(text), text)
            self.assertNotIn("ops", fence.scrub(text), text)
        self.assertEqual(fence.scrub("clients/acme-tools beats acme"), "clients/acme-tools beats <scope>")

    def test_an_open_repo_named_with_a_scope_word_keeps_its_items(self):
        # backlog-s4-reads: an open `acme-site` beside a confidential scope `acme`
        self.reg["repos"].update({"acme-site": {}, "acme-site-ops": {}, "org/acme": {}})
        self.reg["scopes"]["acme"] = {"repos": ["acme-site-ops"], "confidential": True}
        fence = b.Fence(self.c)
        self.assertEqual(fence.scrub("acme-site:TODO.md[a]"), "acme-site:TODO.md[a]")
        self.assertEqual(self.survives(fence, "acme-site"), ["acme-site"])
        self.assertEqual(fence.scrub("ship the acme deal"), "ship the <scope> deal")
        self.assertEqual(fence.scrub("acme-site-ops"), "<scope>")
        # an open key whose part is the scope's own name is no token to spare: it stays fenced, failing closed
        self.assertEqual(fence.scrub("org/acme"), "org/<scope>")
        self.assertEqual(self.survives(fence, "org/acme"), [])

    def test_a_scope_named_like_the_home_folder_is_still_scrubbed(self):
        home = Path(os.environ["HOME"]).name
        self.reg["scopes"][home] = {"repos": [str(self.c.PROJECTS / (home + "-web"))], "confidential": True}
        self.assertEqual(b.Fence(self.c).scrub("ship the %s deal" % home), "ship the <scope> deal")

    def test_decisions_only_component_meets_an_after(self):
        r = self.reader()
        self.repo.joinpath("docs/notes.md").write_text(
            "# Notes\n\n- **D5 — Which**\n  - A — this\n  Reversible: yes\n  ➤ Recommended: A\n  ➤ Answer:\n  A\n")
        r.steps("demo", self.repo)
        self.assertIn(("demo", "docs/notes.md"), r.docs)
        i = copy.deepcopy(r.items[0])
        i["after"] = ["D5 of docs/notes.md"]
        r.dependencies(i)
        self.assertEqual((i["decisions"], i["blocked"]), (0, False))

    def test_landed_reads_origins_ref_when_no_local_branch(self):
        r = self.reader()
        r.steps("demo", self.repo)
        i = copy.deepcopy(r.items[0])
        i["after"] = ["claude/x/2026-01-01-elsewhere landed"]
        merged = json.dumps([{"headRefOid": "abc", "mergedAt": "2026-01-02T00:00:00Z"}])
        refs = {"claude/x/2026-01-01-elsewhere": None, "origin/claude/x/2026-01-01-elsewhere": "def\n"}
        with patch.dict(os.environ, {"PLAN_NO_GH": ""}), patch.object(s, "run", return_value=merged), \
             patch.object(r, "git", side_effect=lambda root, *a: refs.get(a[-1])):
            r.dependencies(i)
        self.assertTrue(i["blocked"], "origin's ref past the merged head is newer work")

    def test_last_backlog_is_judged_again_and_always_deployable(self):
        import helm_render as h
        d = self.root / "overview"
        d.mkdir()
        doc = b.empty("ok")
        i = b.item("demo", "todo", "demo:TODO.md[a]", "demo work")
        i["est"] = b.estimate(i, b.PRIORS, 0.1, {})
        doc.update(items=[i], projects=[{"name": "demo"}])
        (d / "backlog.json").write_text(json.dumps(doc))
        with patch.object(b.helmlib, "_common", return_value=self.c):
            self.assertEqual([x["key"] for x in h.backlog_last(d)["items"]], ["demo:TODO.md[a]"])
            self.reg["scopes"]["sealed-scope"]["repos"] = ["sealed-repo", "demo"]
            last = h.backlog_last(d)
        self.assertEqual((last["items"], last["projects"]), ([], []))
        self.assertNotIn("demo work", json.dumps(last))
        with patch.dict(os.environ, {"HELM_BACKLOG_DEADLINE": "nan", "PLAN_NO_BACKLOG": "1"}):
            self.assertEqual(h.backlog_fresh()["sources"]["registry"], "reader disabled")
        src = inspect.getsource(h._overview)
        first = src.index("backlog_last(d)")
        self.assertLess(src.index('"backlog.json"', first), src.index("backlog_fresh("),
                        "backlog.json is written before the fresh read, so the deploy always finds it")


    def test_a_shared_parent_folder_never_renames_an_open_sibling(self):
        self.reg["repos"].update({"org/public": {}, "org/secret": {}})
        self.reg["scopes"]["sec"] = {"repos": ["org/secret"], "confidential": True}
        fence = b.Fence(self.c)
        self.assertEqual(fence.scrub("org/public and org/secret"), "org/public and org/<scope>")
        self.assertEqual(fence.scrub("sec rollout"), "<scope> rollout")

    def test_a_guarded_or_folder_fenced_registry_repo_keeps_its_words(self):
        # A guarded repo the registry lists is not open: its name stays a scrub word on the shared view.
        self.reg["repos"]["transcripts"] = {}
        self.assertEqual(b.Fence(self.c).scrub("copy the transcripts folder"), "copy the <scope> folder")
        # Nor is a repo fenced only by where it lives: a folder entry keeps the folder's name a word.
        self.reg["repos"].update({"clientco/api": {}, "clientco/web": {}})
        self.reg["scopes"]["sealed-scope"]["repos"] = ["sealed-repo", str(self.c.PROJECTS / "clientco")]
        fence = b.Fence(self.c)
        self.assertFalse(fence.hidden("clientco/api"))
        self.assertTrue(fence.source_hidden(self.c.PROJECTS / "clientco/api"))
        self.assertEqual(fence.scrub("ship the clientco api"), "ship the <scope> api")
        self.assertEqual(fence.scrub("ship the CLIENTCO api"), "ship the <scope> api")

    def test_a_path_entry_scrubs_its_location_as_one_phrase(self):
        # A multi-part entry's folders name a place, not a scope: `docs` alone must not become a word.
        self.reg["scopes"]["sealed-scope"]["repos"] = ["sealed-repo", "demo/docs/sealed-area*"]
        fence = b.Fence(self.c)
        self.assertEqual(fence.scrub("demo:docs/route.md#S2 write the docs page"), "demo:docs/route.md#S2 write the docs page")
        self.assertEqual(fence.scrub("see demo/docs/x"), "see <scope>/x")

    def test_a_path_entry_keeps_its_name_a_word(self):
        # The name an entry ends on (or holds after a glob) stays a word; only its leading folders are a phrase.
        P = str(self.c.PROJECTS)
        for entry in (P + "/clients/acme", "/srv/clients/acme", "clients/acme", "*/acme", "clients/*/acme", P + "/*/acme"):
            self.reg["scopes"]["sealed-scope"]["repos"] = ["sealed-repo", entry]
            fence = b.Fence(self.c)
            self.assertEqual(fence.scrub("ship acme's deploy; claude/x/2026-11-07-acme-fix"),
                             "ship <scope>'s deploy; claude/x/2026-11-07-<scope>-fix", entry)
        self.reg["scopes"]["sealed-scope"]["repos"] = ["sealed-repo", P + "/demo/sealed-area"]
        fence = b.Fence(self.c)
        self.assertEqual(fence.scrub("the sealed-area intake for demo"), "the <scope> intake for demo")

    def test_a_location_phrase_yields_to_an_open_nested_key(self):
        self.reg["repos"]["org/team"] = {}
        self.reg["scopes"]["sealed-scope"]["repos"] = ["sealed-repo", "org/team/sealed-*"]
        fence = b.Fence(self.c)
        self.assertEqual(fence.scrub("org/team ships"), "org/team ships")
        doc = b.empty("ok")
        i = b.item("org/team", "todo", "org/team:TODO.md[a]", "work", group="ready")
        i["est"] = b.estimate(i, b.PRIORS, 0.1, {})
        doc.update(items=[i], items_real=1, counts=dict(doc["counts"], ready=1), fenced={"repos": 0, "items": 0})
        out = b.refence(b.public(doc, fence), fence)
        self.assertEqual([x["project"] for x in out["items"]], ["org/team"])

    def test_steps_read_keel_answers_and_the_kind_segment_only(self):
        def items(text):
            self.doc.write_text(text)
            r = self.reader()
            r.steps("demo", self.repo)
            return {x["step"]: x for x in r.items}
        # a later `> **Reopened.**` opens D1 again, whatever its box holds
        got = items(DOC.replace("  A\n\n## Action plan", "  A\n  > **Reopened.** the answer cannot be built\n\n## Action plan"))
        self.assertEqual(got["S2"]["decisions"], 1)
        # prose before the kind segment names neither the hands nor the project
        line = "- **S2 — The CI lane** · session `worker` | project `demo` | — · after: S1, D1 · lines: 120 · status: not started"
        got = items(DOC.replace(line, "- **S2 — The CI lane** · a human (owner) reads what project `demo` has · "
                                      "session `worker` | project `other` | — · after: S1, D1 · lines: 120 · status: not started"))
        self.assertEqual((got["S2"]["human"], got["S2"]["tier"], got["S2"]["class_sails"]), (False, "worker", False))
        self.assertIn("another repo", got["S2"]["word_why"])
        # `outward D1` is another component's item, not this doc's open D1
        got = items(DOC.replace("  ➤ Answer:\n  A\n", "  ➤ Answer:\n").replace("after: S1, D1", "after: S1, outward D1"))
        self.assertEqual(got["S2"]["decisions"], 0)

    def test_repo_identity_reads_a_home_relative_value(self):
        with patch.dict(os.environ, {"HOME": str(self.root)}):
            self.assertEqual(self.reader().repo_identity(os.path.join("~", "projects", "demo")), "demo")

    def test_a_bare_star_entry_names_its_folder_and_a_phrase_yields_inside_an_open_key(self):
        self.reg["scopes"]["sealed-scope"]["repos"] = ["sealed-repo", "clients/acme/*"]
        self.assertEqual(b.Fence(self.c).scrub("send acme the invoice; claude/x/2026-11-07-acme-fix"),
                         "send <scope> the invoice; claude/x/2026-11-07-<scope>-fix")
        # an open key that holds the phrase further in keeps its name, and refence keeps its items
        self.reg["repos"]["old/clients/acme"] = {}
        fence = b.Fence(self.c)
        self.assertEqual(fence.scrub("old/clients/acme ships"), "old/clients/acme ships")
        doc = b.empty("ok")
        i = b.item("old/clients/acme", "todo", "old/clients/acme:TODO.md[a]", "work", group="ready")
        i["est"] = b.estimate(i, b.PRIORS, 0.1, {})
        doc.update(items=[i], items_real=1, counts=dict(doc["counts"], ready=1), fenced={"repos": 0, "items": 0})
        self.assertEqual([x["project"] for x in b.refence(b.public(doc, fence), fence)["items"]], ["old/clients/acme"])

    def test_refence_drops_a_step_whose_doc_is_hidden_now(self):
        folder = self.repo / "docs" / "sealed-area"
        folder.mkdir(parents=True)
        (folder / "roadmap.md").write_text(DOC.replace("Foundation", "Internal roadmap"))
        r = self.reader()
        r.steps("demo", self.repo)
        doc = b.empty("ok")
        items = [x for x in r.items if x["doc"] == "docs/sealed-area/roadmap.md"]
        self.assertTrue(items)
        for x in items:
            x["est"] = b.estimate(x, b.PRIORS, 0.1, {})
        doc.update(items=items, items_real=len(items), fenced={"repos": 0, "items": 0})
        self.reg["scopes"]["sealed-scope"]["repos"] = ["sealed-repo", "demo/docs/sealed-area"]
        self.assertEqual(b.refence(doc, b.Fence(self.c))["items"], [])

    def test_steps_read_every_kind_segment(self):
        line = "- **S2 — The CI lane** · session `worker` | project `demo` | — · after: S1, D1 · lines: 120 · status: not started"
        def s2(new, key="demo", repo=None):
            repo = repo or self.repo
            (repo / "docs").mkdir(parents=True, exist_ok=True)
            (repo / "docs" / "route.md").write_text(DOC.replace(line, new))
            r = self.reader()
            r.steps(key, repo)
            return next(x for x in r.items if x["step"] == "S2")
        for new in ("- **S2 — x** · session `worker` | project `demo` · human (the owner makes the token) · status: not started",
                    "- **S2 — x** · human (the owner signs up) · session `worker` | project `demo` · status: not started"):
            got = s2(new)
            self.assertEqual((got["human"], got["tier"], got["class_sails"]), (True, "worker", False), new)
        got = s2("- **S2 — x** · session `worker` | project `demo` | human (no) · status: not started")
        self.assertEqual((got["human"], got["class_sails"]), (False, True))
        # a session placed in another repo is that repo's step
        got = s2("- **S2 — x** · session `sr-worker` in `org/pipeline` · status: not started")
        self.assertEqual(got["class_sails"], False)
        # keel names a nested repo's project by its folder
        nested = self.c.PROJECTS / "org" / "pipeline"
        self.reg["repos"]["org/pipeline"] = {}
        self.fence = b.Fence(self.c)
        got = s2("- **S2 — x** · session `worker` | project `pipeline` · status: not started", "org/pipeline", nested)
        self.assertEqual(got["class_sails"], True)
        # every repo a project segment names must be this one
        for new in ("- **S2 — x** · session `worker` | project `demo` + `other` | — · status: not started",
                    "- **S2 — x** · session `worker` | project `demo` (and `other` for the twin) · status: not started"):
            got = s2(new)
            self.assertEqual((got["class_sails"], got["word_why"] is not None), (False, True), new)
        got = s2("- **S2 — x** · session `worker` | project `demo` | — · status: not started")
        self.assertEqual(got["class_sails"], True)
        for new in ("- **S2 — x** · session `worker` | project the lab's identity repo + `demo` | — · status: not started",
                    "- **S2 — x** · session `worker` | project `demo` + other | — · status: not started",
                    "- **S2 — x** · session `worker` | project demo + other | — · status: not started",
                    "- **S2 — x** · session `worker` | project demo, `other` | — · status: not started"):
            got = s2(new)
            self.assertEqual((got["class_sails"], got["word_why"] is not None), (False, True), new)
        for same in ("- **S2 — x** · session `worker` | project demo | — · status: not started",
                     "- **S2 — x** · session `worker` | project `demo` (wharf, core) | — · status: not started",
                     "- **S2 — x** · session `worker` | project `demo` | host any · status: not started",
                     "- **S2 — x** · session `worker` | project `demo` | host `any` · status: not started",
                     "- **S2 — x** · session `worker` | project `demo` | — (added on the owner's word) · status: not started"):
            self.assertEqual(s2(same)["class_sails"], True, same)
        # a kind part this reader does not know may name a repo, a host or a live system: a word owed
        for new in ("- **S2 — x** · session `worker` | module other `x` · status: not started",
                    "- **S2 — x** · session `worker` | project `demo` | host build-mac · status: not started",
                    "- **S2 — x** · session `worker` | project `demo` | live (dispatched builds) · status: not started"):
            got = s2(new)
            self.assertEqual((got["class_sails"], got["word_why"] is not None), (False, True), new)
        self.assertIn("module other `x`", s2("- **S2 — x** · session `worker` | module other `x` · status: not started")["word_why"])
        # a part is judged whole, the first one too, and an unpaired backtick leaves the segment unread
        for new in ("- **S2 — x** · session `worker` | project `demo` | — (none) live (dispatched builds) · status: not started",
                    "- **S2 — x** · session `worker` | project `demo` | human (no) host build-mac · status: not started",
                    "- **S2 — x** · session `worker` | session `worker` live (dispatched builds) · status: not started",
                    "- **S2 — x** · session `worker` | project: `other` · status: not started",
                    "- **S2 — x** · session `worker` | project-other · status: not started",
                    "- **S2 — x** · session `worker` | session-host build-mac · status: not started",
                    "- **S2 — x** · session `worker` host build-mac | project `demo` · status: not started",
                    "- **S2 — x** · session `worker` | project `demo` | live `dispatched · status: not started"):
            got = s2(new)
            self.assertEqual((got["class_sails"], got["word_why"] is not None), (False, True), new)
        # keel's `after:` that runs on past a `|` keeps only its head
        got = s2("- **S2 — x** · session `worker` | project `demo` · after: S1 | lines: 300 · status: not started")
        self.assertEqual(got["after"], ["S1"])
        r = self.reader()
        r.steps("demo", self.repo)
        s2i = next(x for x in r.items if x["step"] == "S2")
        r.dependencies(s2i)
        self.assertEqual(s2i["blocked"], False)
        # what rides behind the `|` of an `after:` value is judged as a kind part is: an unknown one is a word owed
        got = s2("- **S2 — x** · session `worker` | project `demo` · after: S1 | host build-mac · status: not started")
        self.assertEqual((got["after"], got["class_sails"], got["word_why"] is not None), (["S1"], False, True))
        self.assertIn("host build-mac", got["word_why"])
        # a tail reaches no tier, hands or project read, so a part naming one is a word owed, never ignored
        for tail in ("human (the owner signs in)", "project `other`", "human(keys)", "session `sr-worker`"):
            got = s2("- **S2 — x** · session `worker` | project `demo` · after: S1 | %s · status: not started" % tail)
            self.assertEqual((got["class_sails"], got["word_why"] is not None), (False, True), tail)
        for tail in ("lines: 300", "human (no)", "host any"):
            self.assertEqual(s2("- **S2 — x** · session `worker` | project `demo` · after: S1 | %s · status: not started" % tail)["class_sails"],
                             True, tail)
        # a `lines:` part is judged whole: text after its number is read, never ignored
        for new in ("- **S2 — x** · session `worker` | project `demo` | lines: 300, host build-mac · status: not started",
                    "- **S2 — x** · session `worker` | project `demo` · after: S1 | lines: 300 (the owner signs in) · status: not started"):
            got = s2(new)
            self.assertEqual((got["class_sails"], got["word_why"] is not None), (False, True), new)
        # a bare `session worker` names the tier as the backticked form does
        got = s2("- **S2 — x** · session worker | project `demo` · status: not started")
        self.assertEqual((got["tier"], got["class_sails"]), ("worker", True))
        # a session with no name (`—`) is no tier: a hands step prices as hands
        got = s2("- **S2 — x** · session `—` | project `demo` | human (needs a live share) · status: not started")
        self.assertEqual((got["tier"], got["human"]), ("human", True))
        got = s2("- **S2 — x** · session `—` | project `demo` · status: not started")
        self.assertEqual((got["tier"], got["class_sails"]), (None, False))
        # a superseded doc is replaced work: keel still counts its unmarked steps open, backlog neither ranks them nor asks a word
        self.doc.write_text(DOC.replace("Status: answered", "Status: superseded"))
        r = self.reader()
        r.steps("demo", self.repo)
        self.assertEqual([x["step"] for x in r.items if x["step"] != "S1"], [])
        # a dash before the `|` is no dependency
        got = s2("- **S2 — x** · session `worker` | project `demo` · after: — | lines: 300 · status: not started")
        self.assertEqual((got["after"], got["class_sails"]), ([], True))
        # both forms written: every `after:` counts, a dash adds nothing
        self.assertEqual(s2("- **S2 — x** · session `worker` | project `demo` | after: S3 · after: — · status: not started")["after"],
                         ["S3"])
        # keel reads `after :` with a space as `after:`: its tail is judged, its commas cut the same way
        got = s2("- **S2 — x** · session `worker` | project `demo` · after : S1 | host pinned-b · status: not started")
        self.assertEqual(got["class_sails"], False)
        got = s2("- **S2 — x** · session `worker` | project `demo` · after : S1 | lines: 1,081 · status: not started")
        self.assertEqual((got["after"], got["class_sails"]), (["S1"], True))
        # a comma in a tail behind `|` is no dependency: the head is cut before the commas are split
        got = s2("- **S2 — x** · session `worker` | project `demo` · after: S1 | lines: 1,081 · status: not started")
        self.assertEqual((got["after"], got["class_sails"]), (["S1"], True))
        # the tier is read only from a part that starts with `session`, never from prose after the word
        for new, tier, sails in (
                ("- **S2 — x** · project `demo` | — (no session sr-worker yet) · status: not started", None, False),
                ("- **S2 — x** · project `demo` (a session worker builds it) · status: not started", None, False),
                ("- **S2 — x** · human (the owner, in a session with the vendor) | project `demo` · status: not started", "human", False)):
            got = s2(new)
            self.assertEqual((got["tier"], got["class_sails"]), (tier, sails), new)
        # an `after:` behind `|` is still the step's order: S3 is not started, so S2 waits; S1 is done
        got = s2("- **S2 — x** · session `worker` | project `demo` | after: S1, S3 · status: not started")
        self.assertEqual((got["after"], got["class_sails"]), (["S1", "S3"], True))
        r = self.reader()
        r.steps("demo", self.repo)
        s2i = next(x for x in r.items if x["step"] == "S2")
        r.dependencies(s2i)
        self.assertEqual((s2i["blocked"], s2i["blocked_why"]), (True, "S3 is not done"))
        # a status keel cannot read is unbuilt work shown as a word owed, never dropped
        for new in ("- **S2 — x** · session `worker` | project `demo` · status: not started.",
                    "- **S2 — x** · session `worker` | project `demo`"):
            got = s2(new)
            self.assertEqual((got["class_sails"], got["word_why"]), (False, "step status unread"), new)
        r = self.reader()
        r.steps("demo", self.repo)
        self.assertEqual(r.states["steps"], "some step statuses unread")
        # a stronger state already written stays
        r = self.reader()
        r.states["steps"] = "some docs did not parse"
        r.steps("demo", self.repo)
        self.assertEqual(r.states["steps"], "some docs did not parse")
        # an earlier repo's clean pass says less, so it gives way
        r = self.reader()
        r.states["steps"] = "ok"
        r.steps("demo", self.repo)
        self.assertEqual(r.states["steps"], "some step statuses unread")

    def test_priors_seed_survives_a_failed_write(self):
        p = self.c.CONFIG / "state/helm/backlog-priors.json"
        if p.exists():
            p.unlink()
        real = b.json.dump
        def fail(*a, **k):
            raise OSError(28, "No space left on device")
        b.json.dump = fail
        try:
            with self.assertRaises(OSError):
                b.priors(self.c)
        finally:
            b.json.dump = real
        self.assertFalse(p.exists(), "a failed write must leave no short file")
        self.assertEqual(b.priors(self.c)["version"], 1)
        self.assertEqual([x.name for x in p.parent.iterdir() if x.name.endswith(".tmp")], [])

    def test_refence_judges_a_project_by_where_it_lives(self):
        doc = b.empty("ok")
        i = b.item("clientco/api", "todo", "clientco/api:TODO.md[a]", "Internal roadmap for the client", group="ready")
        i["est"] = b.estimate(i, b.PRIORS, 0.1, {})
        doc.update(items=[i], items_real=1, counts=dict(doc["counts"], ready=1), fenced={"repos": 0, "items": 0},
                   projects=[{"name": "clientco/api", "items": 1}],
                   budgets={"money": {"lanes": {"clientco/api": {"lane": "a"}}}})
        self.reg["repos"]["clientco/api"] = {}
        self.assertEqual(len(b.refence(doc, b.Fence(self.c))["items"]), 1, "open while no scope holds it")
        self.reg["scopes"]["sealed-scope"]["repos"] = ["sealed-repo", str(self.c.PROJECTS / "clientco")]
        out = b.refence(doc, b.Fence(self.c))
        self.assertEqual((out["items"], out["projects"], out["budgets"]["money"]["lanes"]), ([], [], {}))
        self.assertNotIn("roadmap", json.dumps(out))

    def test_refence_recounts_a_project_after_dropping_its_items(self):
        doc = b.empty("ok")
        a = b.item("org/team", "todo", "org/team:TODO.md[a]", "work", group="sailing")
        h = b.item("org/team", "step", "org/team:docs/<scope>-x.md#S1", "work", group="sailing")
        for i in (a, h):
            i["est"] = b.estimate(i, b.PRIORS, 0.1, {})
        self.reg["repos"]["org/team"] = {}
        doc.update(items=[a, h], items_real=2, counts=dict(doc["counts"], sailing=2), fenced={"repos": 0, "items": 0},
                   projects=[{"name": "org/team", "items": 2, "spent_list": 9.0}])
        out = b.refence(doc, b.Fence(self.c))
        self.assertEqual(len(out["items"]), 1)
        row = out["projects"][0]
        self.assertEqual((row["items"], row["spent_list"]), (1, round(a["est"]["cost_list"], 2)))

    def test_a_repo_under_a_folder_named_handoff_still_reads_its_docs(self):
        root = self.c.PROJECTS / "handoff"
        (root / "docs").mkdir(parents=True)
        (root / "docs" / "route.md").write_text(DOC.replace("project `demo`", "project `handoff`"))
        self.reg["repos"]["handoff"] = {}
        self.fence = b.Fence(self.c)
        r = self.reader()
        r.steps("handoff", root)
        self.assertTrue(r.items, "the checkout's own folder name is not a handoff folder")

    def test_repo_identity_never_depends_on_the_cwd(self):
        self.reg["repos"]["acme"] = {}
        self.reg["scopes"]["acme"] = {"repos": ["acme"], "confidential": True}
        (self.c.PROJECTS / "acme").mkdir(parents=True)
        self.fence = b.Fence(self.c)
        r = self.reader()
        here = os.getcwd()
        try:
            os.chdir(self.c.PROJECTS / "acme")
            self.assertEqual(r.repo_identity("demo"), "demo")
        finally:
            os.chdir(here)
        self.assertIsNone(r.repo_identity("acme"))

    def test_refence_drops_hidden_lanes_recounts_and_refuses_a_torn_judge(self):
        doc = b.empty("ok")
        items = []
        for repo in ("demo", "clientx"):
            i = b.item(repo, "todo", repo + ":TODO.md[a]", "work", group="ready")
            i["est"] = b.estimate(i, b.PRIORS, 0.1, {})
            items.append(i)
        doc.update(items=items, items_real=2, counts=dict(doc["counts"], ready=2), fenced={"repos": 0, "items": 0},
                   budgets={"money": {"lanes": {"demo": {"lane": "a"}, "clientx": {"lane": "b"}}}})
        self.reg["scopes"]["sealed-scope"]["repos"] = ["sealed-repo", "client*"]
        out = b.refence(doc, b.Fence(self.c))
        self.assertNotIn("clientx", json.dumps(out))
        self.assertEqual((out["items_real"], out["counts"]["ready"], out["fenced"]["items"]), (1, 1, 1))
        fence = b.Fence(self.c)
        real = fence.matches
        def raising(repo, name, sc):
            if repo == "demo":
                fence.torn = True
                return True
            return real(repo, name, sc)
        fence.matches = raising
        torn = b.refence(doc, fence)
        self.assertEqual((torn["items"], torn["sources"]["registry"]), ([], "scope registry unreadable; every source fenced"))

    def test_a_ref_never_eats_a_longer_one(self):
        r = self.reader()
        self.doc.write_text(DOC.replace("- **S4 —", "- **S10 — Ten** · session `worker` | project `demo` | — · status: done\n- **S4 —"))
        r.steps("demo", self.repo)
        i = copy.deepcopy(r.items[0])
        i["after"] = ["S1 and S10"]
        r.dependencies(i)
        self.assertFalse(i["blocked"], i["blocked_why"])


class EstimatesBySize(unittest.TestCase):
    PROBE_SIZES = {
        "docs": {"lines": "docs only", "n": 163, "priced_n": 163, "cost_list": 15.0, "wall_min": 457, "slot_hours": 4.0, "slot_n": 120},
        "xs": {"lines": "1-99", "n": 147, "priced_n": 147, "cost_list": 14.0, "wall_min": 451, "slot_hours": 5.2, "slot_n": 110},
        "s": {"lines": "100-299", "n": 125, "priced_n": 125, "cost_list": 24.0, "wall_min": 628, "slot_hours": 7.1, "slot_n": 100},
        "m": {"lines": "300-999", "n": 237, "priced_n": 237, "cost_list": 36.0, "wall_min": 849, "slot_hours": 9.9, "slot_n": 200},
        "l": {"lines": "1,000 and over", "n": 147, "priced_n": 147, "cost_list": 85.0, "wall_min": 1650, "slot_hours": 17.5, "slot_n": 130},
    }
    RATIOS = {"claude": 0.0558, "codex": 0.0399, "agy": 0.0575}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="backlog-size-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.reg = {"repos": {"demo": {}}, "scopes": {"docs": {"repos": ["sealed-docs"], "confidential": True}}}
        self.c = Common(self.root, self.reg)
        self.prior = dict(b.PRIORS, sizes=copy.deepcopy(self.PROBE_SIZES), sizes_n=819, sizes_date="2026-12-18")

    def _item(self, title="Plain step", **kw):
        return b.item("demo", "step", "demo:docs/plan.md#S1", title, **kw)

    def test_size_of_bands(self):
        self.assertEqual([b.size_of(n) for n in (None, 0, 1, 99, 100, 299, 300, 999, 1000)],
                         ["docs", "docs", "xs", "xs", "s", "s", "m", "m", "l"])

    def test_m_matches_trim_size_table_row(self):
        e = b.estimate(self._item(size="m"), self.prior, self.RATIOS, {})
        self.assertEqual((e["band"], e["band_lines"], e["cost_list"], round(e["cost_eff"], 2)), ("m", "300-999", 36.0, 2.01))
        self.assertEqual((e["wall_hours"], e["run_hours"], e["slot_hours"], e["hold_list_usd"], e["week_points"]),
                         (14.2, 3, 9.9, 72.0, 1.3))
        self.assertEqual(e["basis"]["cost_list"]["basis"], "measured")
        self.assertIn("2026-12-18", e["basis"]["cost_list"]["from"])
        self.assertEqual(e["basis"]["wall_hours"]["basis"], "measured")
        self.assertEqual(e["basis"]["slot_hours"]["basis"], "measured")

    def test_runs_add_cost_and_slot_hours_not_wall(self):
        e = b.estimate(self._item(size="s"), self.prior, self.RATIOS, {}, runs=3)
        self.assertEqual((e["cost_list"], e["hold_list_usd"], e["slot_hours"], e["wall_hours"], e["checks"]),
                         (72.0, 144.0, 21.3, 10.5, 9))

    def test_vendor_arm_without_and_with_trim_per_arm_prices(self):
        # Without per-arm data, a vendor arm is a prior and its tokens are unmeasured (never 0)
        e = b.estimate(self._item(size="m"), self.prior, self.RATIOS, {}, arm="codex")
        self.assertEqual(e["basis"]["cost_list"]["basis"], "prior")
        self.assertIsNone(e["vendor_tokens"])
        self.assertEqual(e["basis"]["vendor_tokens"]["basis"], "unmeasured")
        self.assertEqual(round(e["cost_eff"], 2), 1.44)
        # With trim's per-arm pricing in band m and overall for agy
        p2 = copy.deepcopy(self.prior)
        p2["sizes"]["m"]["arms"] = {
            "codex": {"vendor": "codex", "provider": "openai", "n": 12, "priced_n": 10, "cost_list": 28.0, "vendor_list": 18.0, "vendor_eff": 0.72},
            "gpt-6.1-sol:high": {"vendor": "codex", "provider": "openai", "n": 12, "priced_n": 10, "cost_list": 28.0, "vendor_list": 18.0, "vendor_eff": 0.72},
        }
        p2["arms"] = {
            "agy": {"vendor": "agy", "provider": "google", "n": 8, "priced_n": 8, "cost_list": 30.0, "vendor_list": 20.0, "vendor_eff": 1.15},
            "neon:high": {"vendor": "agy", "provider": "google", "n": 8, "priced_n": 8, "cost_list": 30.0, "vendor_list": 20.0, "vendor_eff": 1.15},
        }
        ec = b.estimate(self._item(size="m"), p2, self.RATIOS, {}, arm="gpt-6.1-sol:high", runs=2)
        self.assertEqual(ec["cost_list"], 56.0)
        self.assertEqual(ec["cost_eff"], round((18.0 * 0.0399 + 10.0 * 0.0558) * 2, 4))
        self.assertEqual(ec["basis"]["cost_list"]["basis"], "measured")
        self.assertEqual(ec["basis"]["cost_eff"]["basis"], "measured")
        self.assertEqual(ec["vendor_tokens"], {"list_usd": 36.0, "eff_usd": round(36.0 * 0.0399, 4), "provider": "openai", "arm": "gpt-6.1-sol:high"})
        self.assertEqual(ec["basis"]["vendor_tokens"]["basis"], "measured")
        # Mixed-provider landing fails closed when Anthropic's ratio is unread (even with pay-per-use vendor ratio)
        for bad_ratios in ({"claude": None, "codex": 0.0399}, {"claude": None, "codex": 1.0}):
            eu = b.estimate(self._item(size="m"), p2, bad_ratios, {}, arm="codex")
            self.assertIsNone(eu["cost_eff"])
            self.assertEqual(eu["basis"]["cost_eff"]["basis"], "unmeasured")
        # Missing or None vendor ratio in a dict fails closed on vendor_tokens.eff_usd (never cached vendor_eff)
        for no_v in ({"claude": 0.0558, "codex": None}, {"claude": 0.0558}):
            ev = b.estimate(self._item(size="m"), p2, no_v, {}, arm="codex")
            self.assertIsNone(ev["cost_eff"])
            self.assertIsNone(ev["vendor_tokens"]["eff_usd"])
        # A zero-cost vendor row with Claude's ratio unread names the ratio it used and never raises
        p0 = copy.deepcopy(self.prior)
        p0["sizes"]["m"]["arms"] = {"codex": {"vendor": "codex", "provider": "openai", "n": 5, "priced_n": 5, "cost_list": 0.0, "vendor_list": 0.0}}
        ez = b.estimate(self._item(size="m"), p0, {"claude": None, "codex": 0.04}, {}, arm="codex")
        self.assertEqual((ez["cost_eff"], ez["basis"]["cost_eff"]["from"]), (0.0, "cost ratio x 0.0400"))
        # Band s has no agy row, so vendor_tokens falls back to all-bands trim arm price as prior
        ea = b.estimate(self._item(size="s"), p2, self.RATIOS, {}, arm="neon:high")
        self.assertEqual(ea["vendor_tokens"]["list_usd"], 20.0)
        self.assertEqual(ea["basis"]["vendor_tokens"]["basis"], "prior")

    def test_real_money_list_only_and_owner_minutes_unmeasured(self):
        e = b.estimate(self._item(size="docs"), self.prior, self.RATIOS, {},
                       money=[("domain, first year", 26.26), ("handle", 0)])
        self.assertEqual(e["money_usd"], 26.26)
        self.assertTrue(e["money_list_only"])
        self.assertTrue(e["basis"]["money_usd"]["list_only"])
        self.assertEqual(e["basis"]["money_usd"]["basis"], "measured")
        self.assertIn("$26.26 real money", b.estimate_line(e))
        # Unread CI price fails closed even beside named money
        e_ci = b.estimate(self._item(size="s", title="Fix Linux CI runner"), self.prior, self.RATIOS, {},
                          money=[("domain", 10.0)])
        self.assertIsNone(e_ci["money_usd"])
        self.assertEqual(e_ci["basis"]["money_usd"]["basis"], "unmeasured")
        # Owner minutes are unmeasured, never zero
        e_asks = b.estimate(self._item(size="xs"), self.prior, self.RATIOS, {}, asks=2)
        self.assertIsNone(e_asks["owner_minutes"])
        self.assertEqual(e_asks["basis"]["owner_minutes"]["basis"], "unmeasured")
        self.assertIn("2 questions for you", b.estimate_line(e_asks))

    def test_no_arm_prices_the_fleet_mix_and_a_named_claude_its_own_row(self):
        p = copy.deepcopy(self.prior)
        p["sizes"]["m"]["cost_eff"] = 1.28
        p["sizes"]["m"]["arms"] = {"claude": {"n": 5, "priced_n": 5, "cost_list": 45.0}}
        mix = b.estimate(self._item(size="m"), p, self.RATIOS, {})
        self.assertEqual((mix["cost_list"], mix["cost_eff"]), (36.0, 1.28))
        self.assertEqual(mix["basis"]["cost_eff"], {"basis": "measured", "from": "trim Size table effective median (fleet mix)"})
        self.assertIn("fleet mix", mix["basis"]["cost_list"]["from"])
        own = b.estimate(self._item(size="m"), p, self.RATIOS, {}, arm="claude")
        self.assertEqual((own["cost_list"], own["cost_eff"]), (45.0, round(45.0 * 0.0558, 4)))
        # a band row without its effective median keeps the list at Claude's ratio
        del p["sizes"]["m"]["cost_eff"]
        self.assertEqual(b.estimate(self._item(size="m"), p, self.RATIOS, {})["cost_eff"], round(36.0 * 0.0558, 4))

    def test_refuses_unknown_inputs_and_keeps_linear_fallback(self):
        with self.assertRaises(ValueError):
            b.estimate(self._item(size="huge"), self.prior, self.RATIOS, {})
        for kw in ({"runs": 0}, {"runs": True}, {"arm": "gpt"}, {"money": [("x", -1)]}, {"reserve_x": -1}):
            with self.assertRaises(ValueError):
                b.estimate(self._item(size="m"), self.prior, self.RATIOS, {}, **kw)
        # Without sizes (linear fallback)
        lin = b.estimate(self._item(lines=120), b.PRIORS, 0.0558, {})
        self.assertEqual((lin["band"], lin["cost_list"], lin["hold_list_usd"], lin["slot_hours"]), ("s", 14.16, 28.32, None))
        self.assertEqual((lin["basis"]["cost_list"]["basis"], lin["basis"]["slot_hours"]["basis"]), ("prior", "unmeasured"))
        # A hands-only step (no build lines) costs $0 and holds $0
        hum = b.estimate(self._item(tier="human", human=True), self.prior, self.RATIOS, {})
        self.assertEqual((hum["cost_list"], hum["hold_list_usd"], hum["runs"], hum["wall_hours"]), (0.0, 0.0, 0, 0.0))
        # A build session with a human part is priced as the build, never $0
        for kw, band in (({"tier": "worker", "lines": 700}, "m"), ({"size": "m"}, "m"), ({"tier": "sr-worker"}, "l")):
            both = b.estimate(self._item(human=True, **kw), self.prior, self.RATIOS, {})
            self.assertEqual((both["band"], both["runs"]), (band, 1))
            self.assertGreater(both["cost_list"], 0)
            self.assertEqual(both["hold_list_usd"], round(both["cost_list"] * 2, 2))
        # Hands-only is judged by the session: a session step with a human part and `lines: 0` runs a session and is
        # priced; a session-less hands step (tier `human`) stays $0 whatever its lines
        zero = b.estimate(self._item(tier="worker", human=True, lines=0), self.prior, self.RATIOS, {})
        self.assertEqual((zero["band"], zero["runs"], zero["cost_list"], zero["hold_list_usd"]), ("docs", 1, 15.0, 30.0))
        hands = b.estimate(self._item(tier="human", human=True, lines=200), self.prior, self.RATIOS, {})
        self.assertEqual((hands["cost_list"], hands["runs"], hands["checks"], hands["hold_list_usd"], hands["wall_hours"]),
                         (0.0, 0, 0, 0.0, 0.0))

    def test_priors_reads_trim_size_json_with_count_and_date(self):
        payload = {"version": 1, "date": "2026-12-18", "n": 819, "landings": 1041,
                   "sizes": self.PROBE_SIZES, "arms": {"codex": {"vendor": "codex", "n": 10, "priced_n": 10, "vendor_list": 15.0}}}
        stub = self.root / "trim-stub.py"
        stub.write_text("import json, sys\nprint(json.dumps(%r))\n" % (payload,))
        with patch.dict(os.environ, {"HELM_TRIM": str(stub)}):
            p = b.priors(self.c)
        self.assertEqual((p["sizes_n"], p["sizes_date"], p["sizes"]["m"]["cost_list"]), (819, "2026-12-18", 36.0))
        self.assertEqual(p["arms"]["codex"]["vendor_list"], 15.0)
        # Corrupt trim output falls back cleanly to linear prior
        bad_stub = self.root / "bad-trim.py"
        bad_stub.write_text("print('not json')\n")
        with patch.dict(os.environ, {"HELM_TRIM": str(bad_stub)}):
            p_fb = b.priors(self.c)
        self.assertNotIn("sizes", p_fb)
        # Corrupt stored sizes in backlog-priors.json raises ValueError
        pfile = self.c.CONFIG / "state/helm/backlog-priors.json"
        pfile.write_text(json.dumps(dict(b.PRIORS, sizes={"m": {"n": -1}}, sizes_n=1, sizes_date="2026-12-18")))
        with self.assertRaises(ValueError):
            b.priors(self.c)
        # Newer stored calibration stands over an older trim report
        pfile.write_text(json.dumps(dict(b.PRIORS, sizes=self.PROBE_SIZES, sizes_n=900, sizes_date="2026-12-20")))
        with patch.dict(os.environ, {"HELM_TRIM": str(stub)}):
            p_cal = b.priors(self.c)
        self.assertEqual((p_cal["sizes_n"], p_cal["sizes_date"]), (900, "2026-12-20"))

    def test_priors_falls_back_on_bad_trim_repos_and_a_raising_read(self):
        # An unknown user's `~name` and a folder the fence denies are skipped, never a failed build
        denied = self.root / "denied"
        (denied / "repo" / "trim").mkdir(parents=True)
        (denied / "repo" / "trim" / "coding.json").write_text("{}")
        good = self.root / "good"
        (good / "trim").mkdir(parents=True)
        (good / "trim" / "coding.json").write_text("{}")
        (self.c.CONFIG / "aurora").mkdir(parents=True, exist_ok=True)
        (self.c.CONFIG / "aurora" / "trim-repos").write_text(
            "~no-such-user-xyz/repo\n%s\n%s\n" % (denied / "repo", good))
        denied.chmod(0)
        try:
            repos = b._trim_repos(self.c)
        finally:
            denied.chmod(0o755)
        if os.geteuid() != 0:
            self.assertEqual(repos, [good])
        # Deep JSON from trim is unreadable output, not a crash
        deep = self.root / "deep-trim.py"
        deep.write_text("print('[' * 100000)\n")
        with patch.dict(os.environ, {"HELM_TRIM": str(deep)}):
            self.assertNotIn("sizes", b.priors(self.c))
        # Any other failure of trim's read keeps the stored or linear prior
        with patch.object(b, "read_trim_size", side_effect=RuntimeError("no home")):
            p = b.priors(self.c)
        self.assertNotIn("sizes", p)
        self.assertEqual(p["fixed_list"], b.PRIORS["fixed_list"])

    def test_a_row_under_the_priced_floor_prices_nothing(self):
        # One landing's cost is no median: a band or arm row under MIN_PRICED falls back to the linear prior
        thin = dict(self.prior, sizes=dict(copy.deepcopy(self.PROBE_SIZES),
                                           l={"n": 1, "priced_n": 1, "cost_list": 3.0, "wall_min": 60,
                                              "slot_hours": 0.5, "slot_n": 1}))
        e = b.estimate(self._item(lines=1500), thin, self.RATIOS, {})
        self.assertEqual((e["band"], e["basis"]["cost_list"]["basis"]), ("l", "prior"))
        self.assertEqual(e["cost_list"], round(b.PRIORS["fixed_list"] + b.PRIORS["per_line_list"] * 1500, 2))
        # nor is one landing's time a measure: the hours prior stands and the slot-hours stay unmeasured
        self.assertEqual((e["wall_hours"], e["basis"]["wall_hours"]["basis"]), (float(b.PRIORS["hours"][2]), "prior"))
        self.assertEqual((e["slot_hours"], e["basis"]["slot_hours"]["basis"]), (None, "unmeasured"))
        with self.assertRaisesRegex(ValueError, "invalid money item"):
            b.estimate(self._item(size="m"), self.prior, self.RATIOS, {}, money=5)
        thin["arms"] = {"codex": {"vendor": "codex", "n": 2, "priced_n": 2, "cost_list": 1.0, "vendor_list": 1.0}}
        ev = b.estimate(self._item(size="m"), thin, self.RATIOS, {}, arm="codex")
        self.assertIsNone(ev["vendor_tokens"])
        self.assertEqual(ev["cost_list"], 36.0)
        self.assertEqual(b.estimate(self._item(lines=1500), self.prior, self.RATIOS, {})["cost_list"], 85.0)

    def test_priors_checks_stored_arms_and_names_a_skipped_trim(self):
        pfile = self.c.CONFIG / "state/helm/backlog-priors.json"
        b.priors(self.c)
        # A stored `arms` block is checked even with no `sizes` beside it
        pfile.write_text(json.dumps(dict(b.PRIORS, arms={"codex": {"vendor": "codex", "n": 2, "vendor_list": "x"}})))
        with patch.dict(os.environ, {"HELM_TRIM": str(self.root / "absent-trim.py")}):
            with self.assertRaisesRegex(ValueError, "invalid arms"):
                b.priors(self.c)
        pfile.write_text(json.dumps(b.PRIORS))
        # Trim's skip is named, so the build's `sources` can say what it skipped
        why = []
        with patch.dict(os.environ, {"HELM_TRIM": ""}), patch.object(b.helmlib, "peer", return_value=None):
            self.assertIsNone(b.read_trim_size(self.c, why=why))
            p = b.priors(self.c)
        self.assertEqual(why, ["plumb's trim absent"])
        self.assertEqual(p["sizes_state"], "plumb's trim absent; size estimates use the linear prior")
        bad = self.root / "bad-trim.py"
        bad.write_text("print('not json')\n")
        with patch.dict(os.environ, {"HELM_TRIM": str(bad)}):
            p = b.priors(self.c)
        self.assertEqual(p["sizes_state"],
                         "trim gave no sized landings (refused, failed or empty); size estimates use the linear prior")
        pfile.write_text(json.dumps(dict(b.PRIORS, sizes=self.PROBE_SIZES, sizes_n=900, sizes_date="2026-12-20")))
        with patch.dict(os.environ, {"HELM_TRIM": str(bad)}):
            self.assertTrue(b.priors(self.c)["sizes_state"].endswith("; the stored calibration stands"))

    def test_a_thin_repo_never_hides_a_later_table_and_a_timeout_is_named(self):
        repos = []
        for name, n in (("thin", 1), ("full", 80)):
            repo = self.root / name
            (repo / "trim").mkdir(parents=True)
            (repo / "trim" / "coding.json").write_text("{}")
            (repo / "block.json").write_text(json.dumps({"version": 1, "date": "2026-12-18", "n": n, "arms": {}, "sizes": {
                "m": {"n": n, "priced_n": n, "cost_list": 36.0}}}))
            repos.append(str(repo))
        listed = self.c.CONFIG / "aurora" / "trim-repos"
        listed.parent.mkdir(parents=True, exist_ok=True)
        stub = self.root / "per-repo-trim.py"
        stub.write_text("import pathlib, sys\nprint((pathlib.Path(sys.argv[sys.argv.index('--repo') + 1]) / 'block.json').read_text())\n")
        with patch.dict(os.environ, {"HELM_TRIM": str(stub)}):
            listed.write_text("\n".join(repos) + "\n")
            self.assertEqual(b.read_trim_size(self.c)["sizes_n"], 80)
            listed.write_text(repos[0] + "\n")
            why = []
            self.assertIsNone(b.read_trim_size(self.c, why=why))
        self.assertEqual(why, ["trim has no size band with 5 priced landings"])
        slow = self.root / "slow-trim.py"
        slow.write_text("import time\ntime.sleep(20)\n")
        with patch.dict(os.environ, {"HELM_TRIM": str(slow)}):
            why = []
            self.assertIsNone(b.read_trim_size(self.c, timeout=0.5, why=why))
        self.assertEqual(why, ["trim's read ran out of time"])

    def test_priors_end_to_end_reads_real_trim(self):
        if not b.helmlib.peer("trim"):
            self.skipTest("plumb's trim is not in this checkout")
        repo = self.root / "tuned"
        udata = self.root / "udata"
        night = udata / "nightmac" / "trim" / "tuned" / "coding"
        (repo / "trim").mkdir(parents=True)
        night.mkdir(parents=True)
        (repo / "trim" / "coding.json").write_text(json.dumps({
            "vertical": "coding", "repo": "tuned", "since": "2026-12-01", "ledger": "ledger",
            "sources": {}, "jobs": {"builder": {"incumbent": "opus:high"}}, "floor": ["check"],
        }))
        def landings(name, day):   # MIN_PRICED alike landings: the floor a median prices from
            return "".join(json.dumps({
                "outcome_id": "%s#%d" % (name, k), "unit": "landing", "at": day + "T10:00:00Z", "join": "record",
                "arm": "gpt-6.1-sol:high", "code_added": 450,
                "cost": {"total": 28.0, "providers": {"anthropic": 10.0, "openai": 18.0},
                         "build_providers": {"anthropic": 0.0, "openai": 18.0}, "unmeasured": []},
                "time": {"wall_min": 720}, "graders": {}, "overhead": {"dispatched": True, "slot_hours": 8.0},
            }) + "\n" for k in range(1, b.MIN_PRICED + 1))
        (night / "2026-W50.jsonl").write_text(landings("tuned", "2026-12-12"))
        (self.c.CONFIG / "aurora").mkdir(parents=True, exist_ok=True)
        (self.c.CONFIG / "aurora" / "trim-repos").write_text(str(repo) + "\n")
        (self.c.CONFIG / "regatta").mkdir(parents=True, exist_ok=True)
        (self.c.CONFIG / "regatta" / "cost-ratio.json").write_text(json.dumps({"providers": {
            "anthropic": {"ratio": 0.0558}, "codex": {"ratio": 0.0399}}}))
        repos_json = self.root / "trim-repos.json"
        repos_json.write_text('{"repos": {"tuned": {}}, "scopes": {}}')
        env = {"USAGE_DATA": str(udata), "USAGE_HOST": "laptop", "TRIM_NOW": "2026-12-18T12:00:00Z",
               "CLAUDE_REPOS_JSON": str(repos_json), "COST_RATIO": str(self.c.CONFIG / "regatta" / "cost-ratio.json")}
        with patch.dict(os.environ, env):
            p = b.priors(self.c)
        self.assertEqual((p["sizes_n"], p["sizes_date"]), (b.MIN_PRICED, "2026-12-12"))
        e = b.estimate(self._item(lines=500), p, self.RATIOS, {}, arm="codex")
        self.assertEqual((e["band"], e["cost_list"], e["cost_eff"], e["wall_hours"], e["slot_hours"], e["hold_list_usd"]),
                         ("m", 28.0, round(18.0 * 0.0399 + 10.0 * 0.0558, 4), 12.0, 8.0, 56.0))
        self.assertEqual(e["vendor_tokens"]["list_usd"], 18.0)
        self.assertEqual(e["basis"]["vendor_tokens"]["basis"], "measured")
        # Same-day and next-day stored calibrations are preserved against an older/same-day trim ledger
        pfile = self.c.CONFIG / "state/helm/backlog-priors.json"
        for stored_date, now_ts in (("2026-12-12", "2026-12-18T12:00:00Z"), ("2026-12-18", "2026-12-19T12:00:00Z")):
            cal_sizes = copy.deepcopy(self.PROBE_SIZES)
            cal_sizes["m"]["cost_list"] = 42.0
            pfile.write_text(json.dumps(dict(b.PRIORS, sizes=cal_sizes, sizes_n=999, sizes_date=stored_date)))
            with patch.dict(os.environ, dict(env, TRIM_NOW=now_ts)):
                pc = b.priors(self.c)
            self.assertEqual((pc["sizes_n"], pc["sizes_date"], pc["sizes"]["m"]["cost_list"]), (999, stored_date, 42.0))
        pfile.unlink()
        # With aurora/trim-repos absent, config key `home` finds the tuned checkout
        (self.c.CONFIG / "aurora" / "trim-repos").unlink()
        (self.c.CONFIG / "home").write_text(str(repo) + "\n")
        with patch.dict(os.environ, env):
            ph = b.priors(self.c)
        self.assertEqual((ph["sizes_n"], ph["sizes_date"]), (b.MIN_PRICED, "2026-12-12"))
        # With aurora/trim-repos listing a confidential repo ahead of an open repo, read_trim_size skips the fenced one
        sealed = self.root / "sealed-tuned"
        (sealed / "trim").mkdir(parents=True)
        (sealed / "trim" / "coding.json").write_text(json.dumps({
            "vertical": "coding", "repo": "sealed-tuned", "since": "2026-12-01", "ledger": "ledger",
            "sources": {}, "jobs": {"builder": {"incumbent": "opus:high"}}, "floor": ["check"],
        }))
        # Its own night ledger, newer: a trim that read the fenced repo would return its date
        sealed_night = udata / "nightmac" / "trim" / "sealed-tuned" / "coding"
        sealed_night.mkdir(parents=True)
        (sealed_night / "2026-W51.jsonl").write_text(landings("sealed-tuned", "2026-12-15"))
        repos_json.write_text(json.dumps({
            "repos": {"tuned": {}, "sealed-tuned": {}},
            "scopes": {"vault": {"repos": ["sealed-tuned"], "confidential": True}},
        }))
        (self.c.CONFIG / "aurora" / "trim-repos").write_text(f"{sealed}\n{repo}\n")
        with patch.dict(os.environ, env):
            pm = b.priors(self.c)
        self.assertEqual((pm["sizes_n"], pm["sizes_date"]), (b.MIN_PRICED, "2026-12-12"))

    def test_public_projection_and_scrubbing_preserve_vocab_and_hide_secrets(self):
        # Scope is named "docs": vocab band="docs" and basis="measured" survive, while money text is scrubbed
        i = self._item(size="docs", group="ready", rank=1)
        i["est"] = b.estimate(i, self.prior, self.RATIOS, {}, money=[("docs secret domain", 25.0)])
        i["est"]["basis"]["extra_leak"] = {"basis": "measured", "raw_secret": "boom"}
        doc = b.empty("ok")
        doc.update(items=[i], items_real=1, counts=dict(doc["counts"], ready=1), fenced={"repos": 0, "items": 0},
                   accuracy=dict(b.PRIORS["accuracy"], sizes_n=819, sizes_date="2026-12-18"))
        out = b.public(doc, b.Fence(self.c))
        est = out["items"][0]["est"]
        self.assertEqual(est["band"], "docs")
        self.assertEqual(est["basis"]["cost_list"]["basis"], "measured")
        self.assertNotIn("extra_leak", est["basis"])
        self.assertIn("<scope>", est["money_items"][0]["what"])
        self.assertEqual((out["accuracy"]["sizes_n"], out["accuracy"]["sizes_date"]), (819, "2026-12-18"))
        # A size word is vocabulary in `band` alone: a step whose session names the confidential scope `docs` is scrubbed
        t = self._item(tier="docs", group="ready", rank=2)
        t["est"] = b.estimate(t, self.prior, self.RATIOS, {})
        doc["items"], doc["items_real"] = [t], 1
        self.assertEqual(b.public(doc, b.Fence(self.c))["items"][0]["tier"], "<scope>")
        t["tier"] = "Size docs"   # a lines_from phrase is no tier word either
        self.assertEqual(b.public(doc, b.Fence(self.c))["items"][0]["tier"], "Size <scope>")
        t["tier"] = "worker"      # a tier word still passes, and the docs-band item kept its lines_from phrase
        self.assertEqual(b.public(doc, b.Fence(self.c))["items"][0]["tier"], "worker")
        self.assertEqual(est["lines_from"], "Size docs")
        # A group word is vocabulary in `group` alone: a tier naming a confidential scope `ready` is scrubbed
        c_ready = Common(self.root, {"repos": {"demo": {}},
                                     "scopes": {"ready": {"repos": ["sealed-ready"], "confidential": True}}})
        t["tier"] = "ready"
        out_ready = b.public(doc, b.Fence(c_ready))["items"][0]
        self.assertEqual((out_ready["group"], out_ready["tier"]), ("ready", "<scope>"))

    def test_estimator_picks_the_size_band_median(self):
        # Samples set near trim's 2026-12-18 Size medians: the band estimate lands closer than the linear prior.
        # This proves the band is picked, not G3's accuracy, which the backlog's backtest.py on real ledgers judges.
        import statistics
        samples = [
            (0, 14.0), (0, 16.0), (40, 13.0), (80, 15.0), (150, 22.0), (250, 26.0),
            (400, 34.0), (600, 38.0), (800, 35.0), (1200, 82.0), (1800, 90.0), (2400, 84.0),
        ]
        def score(prior):
            errs, within = [], 0
            for lines, actual in samples:
                pred = b.estimate(self._item(lines=lines), prior, self.RATIOS, {})["cost_list"]
                errs.append(abs(pred - actual) / actual)
                within += 1 if 0.5 <= pred / actual <= 2.0 else 0
            return statistics.median(errs), within / len(samples)
        mdape_before, w2_before = score(b.PRIORS)
        mdape_after, w2_after = score(self.prior)
        self.assertLess(mdape_after, mdape_before)
        self.assertGreater(w2_after, w2_before)


if __name__ == "__main__":
    from backlog_idea_cases import cases
    Ideas = cases(sys.modules[__name__])
    unittest.main()
