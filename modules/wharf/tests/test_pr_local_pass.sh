#!/usr/bin/env bash
# pr merge's local-pass road (hosted-ci-never-blocks, 2026-11-29): a required context whose Actions job GitHub never
# started takes check --verify's VERIFIED pass, recorded on the PR; only status-only contexts get a status. A job that ran
# and failed, one still running, or a pass not verified keeps GitHub's verdict. A scratch repo and bare origin;
# GitHub and check are stand-ins; no network.   bash modules/wharf/tests/test_pr_local_pass.sh
set -eu
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_SESSION_ID
B="$(cd "$(dirname "$0")/../libexec" && pwd)"
T=$(mktemp -d); T=$(cd "$T" && pwd -P); trap 'rm -rf "$T"' EXIT
export CLAUDE_CONFIG_DIR="$T/claude-config"
export REGATTA_CONFIG="${REGATTA_CONFIG:-$T/regatta-config}"; unset REGATTA_HOME REGATTA_LEGACY
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
export GIT_CONFIG_GLOBAL="$T/gitconfig"; printf '[init]\n\tdefaultBranch = main\n' > "$GIT_CONFIG_GLOBAL"
O="$T/origin.git"; R="$T/repo"
git init -q --bare -b main "$O"
git clone -q "$O" "$R" 2>/dev/null
echo base > "$R/base.md"; git -C "$R" add -A; git -C "$R" commit -qm base; git -C "$R" push -q origin main
git -C "$R" checkout -q -b claude/t/topic
echo mine > "$R/mine.md"; git -C "$R" add -A; git -C "$R" commit -qm "Docs: mine"
git -C "$R" push -q origin claude/t/topic
# check's stand-in: records its argv, says what VERIFY_SAYS says, exits VERIFY_RC
cat > "$T/check" <<'SH'
#!/bin/sh
printf '%s\n' "$*" >> "$VERIFY_CALLS"
printf '%s\n' "$VERIFY_SAYS"
exit "$VERIFY_RC"
SH
chmod +x "$T/check"
export PR_BIN="$B/pr" CHECK_STUB="$T/check" VERIFY_CALLS="$T/verify-calls"
cd "$R"
python3 - <<'PY'
import importlib.machinery, importlib.util, io, os, subprocess, sys, unittest, urllib.parse
from contextlib import redirect_stderr, redirect_stdout

loader = importlib.machinery.SourceFileLoader("prmod", os.environ["PR_BIN"])
spec = importlib.util.spec_from_loader("prmod", loader); pr = importlib.util.module_from_spec(spec); loader.exec_module(pr)
HEAD = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
BILLING = ("The job was not started because recent account payments have failed or your spending limit needs to be "
           "increased. Please check the 'Billing & plans' section in your settings")
UNSTARTED = dict(id=30, status="completed", conclusion="failure", steps=[], runner_name=None, runner_id=None)
RAN = dict(id=31, status="completed", conclusion="failure", steps=[dict(name="Set up job")], runner_name="hosted-7")


class Hub:
    """GitHub's answers by path; every write recorded."""
    def __init__(self, runs=None, statuses=None, jobs=None, run_jobs=None, notes=None, comments=None, merge=200,
                 later=None, later_after=None, later_statuses=None, later_statuses_after=2,
                 moved_to=None, run_status=None, repo=None, auto_merge=None, branch=None, attempts=None, history=None):
        self.runs, self.statuses = runs or {}, statuses or []
        self.later, self.later_after, self.moved_to, self.reads = later or {}, later_after, moved_to, 0
        self.later_statuses, self.later_statuses_after, self.status_reads = later_statuses, later_statuses_after, 0
        self.jobs, self.run_jobs, self.notes = jobs or {}, run_jobs or {}, notes or {}
        self.comments, self.merge, self.writes = list(comments or []), merge, []
        self.run_status = run_status or {}   # an Actions run's status by id, "completed" unless said
        self.repo = repo or {"allow_rebase_merge": True, "allow_merge_commit": False, "allow_squash_merge": False}
        self.auto_merge = auto_merge
        self.branch = branch   # GET /branches/main, the branch's own read of its protection
        self.attempts = attempts or {}   # a run's jobs of every attempt (filter=all), by run id
        self.history = history   # GET /commits/<sha>/statuses: every status, newest first (None: the combined list)

    def __call__(self, m, path, body=None, tok=None, **k):
        if m != "GET":
            self.writes.append((m, path, body))
        if m == "GET" and "/check-runs?check_name=" in path:
            name = urllib.parse.unquote(path.split("check_name=")[1].split("&")[0])
            self.reads += 1
            after = len(self.runs) if self.later_after is None else self.later_after
            runs = self.later if self.later and self.reads > after else self.runs
            return 200, {"check_runs": runs.get(name, [])}
        if m == "GET" and "/check-runs?filter=all" in path:
            rows = [dict(r, name=c) for c, rs in self.runs.items() for r in rs]
            page = int(urllib.parse.parse_qs(urllib.parse.urlsplit(path).query).get("page", ["1"])[0])
            return 200, {"check_runs": rows[(page - 1) * 100:page * 100]}
        if m == "GET" and "/status?" in path:
            page = int(urllib.parse.parse_qs(urllib.parse.urlsplit(path).query).get("page", ["1"])[0])
            self.status_reads += page == 1
            st = self.later_statuses if self.later_statuses is not None and self.status_reads > self.later_statuses_after else self.statuses
            return 200, {"statuses": st[(page - 1) * 100:page * 100]}
        if m == "GET" and "/statuses?per_page=100" in path:
            # every status of the head, newest first (a context's history): the combined list's unless a case says
            page = int(urllib.parse.parse_qs(urllib.parse.urlsplit(path).query).get("page", ["1"])[0])
            rows = self.history if self.history is not None else self.statuses
            return 200, list(rows[(page - 1) * 100:page * 100])
        if m == "GET" and "/actions/jobs/" in path:
            j = self.jobs.get(path.rsplit("/", 1)[1])
            return (200, j) if j else (404, {})
        if m == "GET" and path == "/repos/o/r":   # the merge method merge_method reads (else a GraphQL read)
            return 200, self.repo
        if m == "GET" and "/actions/runs/" in path and path.rsplit("/", 1)[1].isdigit():
            rid = path.rsplit("/", 1)[1]
            return 200, {"id": int(rid), "status": self.run_status.get(rid, "completed"), "created_at": "2026-11-29T00:00:00Z"}
        if m == "GET" and "/actions/runs/" in path and "/jobs?filter=all&per_page=100" in path:
            rid = path.split("/")[6]
            return (200, {"jobs": self.attempts[rid]}) if rid in self.attempts else (404, {})
        if m == "GET" and "/actions/runs/" in path and "/jobs?per_page=100" in path:
            return 200, {"jobs": [self.jobs[i] for i in self.run_jobs.get(path.split("/")[6], [])]}
        if m == "GET" and path.endswith("/annotations"):
            # GitHub's billing words unless a case says otherwise (every hosted job's, 2026-11-28); None: no read
            notes = self.notes.get(path.split("/")[5], [dict(message=BILLING)])
            return (404, {}) if notes is None else (200, notes)
        if m == "GET" and "/issues/7/comments" in path:
            return 200, self.comments
        if m == "POST" and path == "/repos/o/r/issues/7/comments":
            c = {"body": body["body"], "html_url": "https://github.com/o/r/pull/7#issuecomment-%d" % (len(self.comments) + 1)}
            self.comments.append(c)
            return 201, c
        if m == "POST" and path.startswith("/repos/o/r/statuses/"):
            # GitHub's combined status then lists the newest per context: a posted one reads first
            s = dict(context=body["context"], state=body["state"], target_url=body.get("target_url"))
            self.statuses = [s] + list(self.statuses)
            if self.later_statuses is not None:
                self.later_statuses = [s] + list(self.later_statuses)
            return 201, {}
        if m == "GET" and path == "/repos/o/r/branches/main":
            return 200, self.branch or {}
        if m == "PUT" and path.endswith("/merge"):
            if self.merge == 200:
                return 200, {"message": "Pull Request successfully merged"}
            if self.merge == 409:
                return 409, {"message": "Head branch was modified. Review and try the merge again."}
            return self.merge, {"message": "Required status check \"check\" is failing."}
        if m == "GET" and path == "/repos/o/r/pulls/7":
            return 200, {"state": "open", "head": {"sha": self.moved_to or HEAD}, "merged_at": None,
                         "auto_merge": self.auto_merge}
        return 200, {}

    def posted(self, kind):
        return [w for w in self.writes if w[0] in ("POST", "PUT") and kind in w[1]]


def check_run(conclusion="failure", status="completed", id=30):
    return dict(id=id, status=status, conclusion=conclusion, details_url="https://github.com/o/r/actions/runs/9/job/%d" % id)


class LocalPass(unittest.TestCase):
    def setUp(self):
        from unittest import mock
        for name in ("token", "forge", "repo_slug", "find_pr", "required_contexts", "tool", "api"):
            self.addCleanup(setattr, pr.common, name, getattr(pr.common, name))
        self.addCleanup(setattr, pr, "carried", pr.carried)
        p = mock.patch.object(pr.common.time, "sleep", lambda s: None); p.start(); self.addCleanup(p.stop)
        pr.common.token = lambda: "tok"
        pr.common.forge = lambda *a, **k: "github"
        pr.common.repo_slug = lambda url: "o/r"
        pr.common.find_pr = lambda slug, name, tok=None: {"number": 7, "title": "t", "html_url": "u7",
                                                        "head": {"sha": HEAD}, "body": ""}
        pr.common.required_contexts = lambda slug, base, tok=None: list(self.contexts)
        real_tool = pr.common.tool
        pr.common.tool = lambda name, *a, **k: os.environ["CHECK_STUB"] if name == "check" else real_tool(name, *a, **k)
        pr.carried = lambda *a, **k: []
        self.contexts = ["check"]
        os.environ.update(VERIFY_SAYS="PASSED 2026-11-29 09:00 bash t.sh\nVERIFIED 1/1 abc", VERIFY_RC="0")
        open(os.environ["VERIFY_CALLS"], "w").close()

    def merge(self, hub):
        pr.common.api = hub
        out, sys.argv = io.StringIO(), ["pr", "merge"]
        code = 0
        with redirect_stdout(out), redirect_stderr(out):
            try:
                pr.main()
            except SystemExit as e:
                code = e.code if isinstance(e.code, int) else 1
                out.write(str(e.code))
        return code, out.getvalue()

    def verify_calls(self):
        return open(os.environ["VERIFY_CALLS"]).read().splitlines()

    def test_not_started_lands_on_local_pass(self):
        hub = Hub(runs={"check": [check_run()]}, jobs={"30": UNSTARTED}, notes={"30": [dict(message=BILLING)]})
        code, out = self.merge(hub)
        self.assertEqual(code, 0, out)
        self.assertIn("hosted CI did not start (`check` The job was not started because", out)
        self.assertIn("on a local pass, said at https://github.com/o/r/pull/7#issuecomment-1", out)
        # read against the head's fork point from origin/main (round 2: GitHub rebases at the PUT)
        fork = subprocess.check_output(["git", "merge-base", "origin/main", HEAD], text=True).strip()
        self.assertEqual(self.verify_calls(), ["%s --verify --commit %s --base %s" % (os.getcwd(), HEAD, fork)])
        (c,) = hub.posted("/comments")
        self.assertIn("<!-- wharf pr merge: local pass %s -->" % HEAD, c[2]["body"])
        self.assertIn("**This head is landing on a local pass, not on GitHub's CI.**", c[2]["body"])
        self.assertNotIn("Landed", c[2]["body"])
        self.assertIn("VERIFIED 1/1 abc", c[2]["body"])
        self.assertEqual(hub.posted("/statuses/"), [])
        self.assertIn("A status never clears a check run", c[2]["body"])
        (m,) = hub.posted("/merge")
        self.assertEqual(m[2], {"merge_method": "rebase", "sha": HEAD})
        # the writes in order: the record first, then the merge
        self.assertEqual([w[1].rsplit("/", 1)[-1] for w in hub.writes if w[0] in ("POST", "PUT")],
                         ["comments", "merge"])

    def test_status_only_context_posts_a_useful_success(self):
        self.contexts = ["linux"]
        hub = Hub(statuses=[dict(context="linux", state="failure", target_url="https://github.com/o/r/actions/runs/12")],
                  jobs={"30": UNSTARTED}, run_jobs={"12": ["30"]})
        code, out = self.merge(hub)
        self.assertEqual(code, 0, out)
        (s,) = hub.posted("/statuses/")
        self.assertEqual((s[2]["state"], s[2]["context"], s[2]["target_url"]),
                         ("success", "linux", hub.comments[0]["html_url"]))
        self.assertLessEqual(len(s[2]["description"]), 140)
        self.assertIn("local pass (VERIFIED 1/1", s[2]["description"])
        self.assertEqual(len(hub.posted("/merge")), 1)

    def test_repair_and_stuck_share_never_started_classification(self):
        from unittest.mock import patch
        status = dict(context="linux", state="failure", target_url="https://github.com/o/r/actions/runs/12")
        cases = (
            ("never started", {"check": [check_run()]}, [], {"30": UNSTARTED}, {}, [], ["check"]),
            ("really failed", {"check": [check_run(id=31)]}, [], {"31": RAN}, {}, ["check"], []),
            ("both", {"check": [check_run()], "other": [check_run(id=31)]}, [],
             {"30": UNSTARTED, "31": RAN}, {}, ["other"], ["check"]),
            ("posted status cannot clear an unstarted check", {"check": [check_run()]},
             [dict(context="check", state="success", id=100)], {"30": UNSTARTED}, {}, [], ["check"]),
            ("posted status cannot clear a real failure", {"check": [check_run(id=31)]},
             [dict(context="check", state="success", id=100)], {"31": RAN}, {}, ["check"], []),
            ("real status beside unstarted check", {"check": [check_run()]},
             [dict(context="check", state="failure", target_url="https://github.com/o/r/actions/runs/12")],
             {"30": UNSTARTED, "31": RAN}, {"12": ["31"]}, ["check"], []),
            ("both sources never started", {"check": [check_run()]},
             [dict(context="check", state="failure", target_url="https://github.com/o/r/actions/runs/12")],
             {"30": UNSTARTED}, {"12": ["30"]}, [], ["check"]),
            ("status only", {}, [status], {"30": UNSTARTED}, {"12": ["30"]}, [], ["linux"]),
            ("no job proof", {"check": [check_run()]}, [], {}, {}, ["check"], []),
        )
        for name, runs, statuses, jobs, run_jobs, reds, dead in cases:
            with self.subTest(name=name):
                contexts = list(dict.fromkeys(list(runs) + [s["context"] for s in statuses]))
                hub = Hub(runs=runs, statuses=statuses, jobs=jobs, run_jobs=run_jobs)
                pr.common.api = hub
                self.assertEqual(set(pr.unstarted_contexts("o/r", HEAD, contexts, "tok")), set(dead))
                self.assertEqual([r[0] for r in pr.red_checks("o/r", HEAD, contexts, "tok")], reds)
                rows = [dict(r, name=c) for c, rs in runs.items() for r in rs]
                p = dict(number=7, head=dict(ref="claude/t/topic", sha=HEAD), labels=[],
                         auto_merge=None, mergeable_state="blocked")
                with patch.object(pr, "stuck_local", return_value=(os.getcwd(), HEAD, None, False)), \
                     patch.object(pr, "stuck_pages", side_effect=lambda s, path, t, key: rows if key == "check_runs" else statuses), \
                     patch.object(pr, "_stuck_main_red", return_value=False), \
                     patch.object(pr, "stuck_rerun", side_effect=AssertionError("never-started jobs must spend no rerun")):
                    row = pr.stuck_one("o/r", "tok", p, os.getcwd(), "main", contexts)
                self.assertEqual([r["context"] for r in row["red"]], reds)
                self.assertEqual(set(row["unstarted"]), set(dead))
                self.assertEqual(row["kind"], "red" if reds else "never-started")
                if not reds:
                    self.assertIn("`pr merge`", row["reason"])
                    self.assertIsNone(row["request"])
                self.assertEqual(hub.writes, [])

    def test_conflict_recovery_exempts_only_proven_never_started_checks(self):
        self.contexts = ["check", "other"]
        for name, peer, notes, want in (
                ("green peer", check_run("success", id=31), {}, None),
                ("running peer", check_run(None, "in_progress", id=31), {}, "a push would cancel it"),
                ("failed peer", check_run(id=31), {}, "its own fix comes first"),
                ("unread proof", check_run("success", id=31), {"30": None}, "its own fix comes first")):
            with self.subTest(name=name):
                pr.common.api = Hub(runs={"check": [check_run()], "other": [peer]},
                                    jobs={"30": UNSTARTED, "31": RAN}, notes=notes)
                why = pr.checks_settled("o/r", HEAD, "main", "tok")
                if want is None:
                    self.assertIsNone(why)
                else:
                    self.assertIn(want, why)

    def test_conflict_recovery_judges_a_failed_status_beside_a_green_check(self):
        from unittest.mock import patch
        p = dict(number=7, state="open", draft=False, labels=[], user=dict(login="me"),
                 mergeable_state="dirty", base=dict(ref="main"),
                 head=dict(ref="claude/t/topic", sha=HEAD, repo=dict(full_name="o/r")))
        red = dict(context="check", state="failure", target_url="https://github.com/o/r/actions/runs/12")
        for name, job, want in (("never started", "30", 0), ("ran and failed", "31", 2)):
            with self.subTest(name=name):
                pr.common.api = Hub(runs={"check": [check_run("success", id=32)]}, statuses=[red], jobs={"30": UNSTARTED, "31": RAN},
                                    run_jobs={"12": [job]})
                with patch.object(pr, "gh_pull", return_value=p), \
                     patch.object(pr.common, "merge_theirs", return_value=(None, None)), \
                     patch.object(pr, "restack_tree", return_value=(0, "restacked", HEAD)) as tree:
                    code, why = pr.restack_one("o/r", "tok", 7, "main", os.getcwd(), dry=True, logins={"me"})
                self.assertEqual((code, tree.called), (want, want == 0), why)
                if want:
                    self.assertIn("its own fix comes first", why)
        # the status's proof excuses the status alone: a same-name check that ran and failed keeps the veto
        pr.common.api = Hub(runs={"check": [check_run(id=31)]}, statuses=[red], jobs={"30": UNSTARTED, "31": RAN},
                            run_jobs={"12": ["30"]})
        self.assertIn("its own fix comes first", pr.checks_settled("o/r", HEAD, "main", "tok"))

    def test_conflict_recovery_waits_for_status_beside_green_check(self):
        from unittest.mock import patch
        p = dict(number=7, state="open", draft=False, labels=[], user=dict(login="me"),
                 mergeable_state="dirty", base=dict(ref="main"),
                 head=dict(ref="claude/t/topic", sha=HEAD, repo=dict(full_name="o/r")))
        for contexts in (["check", "other"], ["other", "check"]):
            for page in (1, 2):
                with self.subTest(contexts=contexts, page=page):
                    self.contexts = contexts
                    filler = [dict(context="advisory-%d" % i, state="success") for i in range((page - 1) * 100)]
                    pr.common.api = Hub(runs={"check": [check_run()], "other": [check_run("success", id=31)]},
                                        jobs={"30": UNSTARTED},
                                        statuses=filler + [dict(context="other", state="pending")])
                    with patch.object(pr, "gh_pull", return_value=p), \
                         patch.object(pr.common, "merge_theirs", return_value=(None, None)), \
                         patch.object(pr, "restack_tree", return_value=(0, "restacked", HEAD)) as tree:
                        code, why = pr.restack_one("o/r", "tok", 7, "main", os.getcwd(), dry=True, logins={"me"})
                    self.assertEqual(code, 2, why)
                    self.assertIn("a push would cancel it", why)
                    tree.assert_not_called()

    def test_same_name_status_on_page_two_keeps_its_real_failure(self):
        from unittest.mock import patch
        filler = [dict(context="other-%d" % i, state="success") for i in range(100)]
        red = dict(context="check", state="failure", target_url="https://github.com/o/r/actions/runs/12")
        hub = Hub(runs={"check": [check_run()]}, statuses=filler + [red],
                  jobs={"30": UNSTARTED, "31": RAN}, run_jobs={"12": ["31"]})
        reads = []
        def api(method, path, *a, **kw):
            reads.append(path)
            return hub(method, path, *a, **kw)
        pr.common.api = api
        self.assertIsNone(pr.never_started("o/r", HEAD, ["check"], "tok"))
        self.assertIn("/repos/o/r/commits/%s/status?per_page=100&page=2" % HEAD, reads)
        p = dict(number=7, head=dict(ref="claude/t/topic", sha=HEAD), labels=[],
                 auto_merge=None, mergeable_state="blocked")
        with patch.object(pr, "stuck_local", return_value=(os.getcwd(), HEAD, None, False)), \
             patch.object(pr, "_stuck_main_red", return_value=False):
            row = pr.stuck_one("o/r", "tok", p, os.getcwd(), "main", ["check"])
        self.assertEqual((row["kind"], row["unstarted"], [r["context"] for r in row["red"]]), ("red", {}, ["check"]))
        code, out = self.merge(api)
        self.assertEqual(code, 1, out)
        self.assertEqual(self.verify_calls(), [])
        self.assertEqual(hub.posted(""), [])

        # Absence is proved only after page two reads; a page that does not read grants no exemption.
        hub.statuses = filler
        pr.common.api = api
        self.assertEqual(pr.never_started("o/r", HEAD, ["check"], "tok"), {"check": BILLING})
        def unread(method, path, *a, **kw):
            if "/status?per_page=100&page=2" in path:
                return 503, {}
            return api(method, path, *a, **kw)
        pr.common.api = unread
        self.assertIsNone(pr.never_started("o/r", HEAD, ["check"], "tok"))

    def test_no_steps_no_runner_without_annotation(self):
        # D1-A (2026-12-01): the landing road needs GitHub's not-started words; the shape alone may be a PR that broke
        # its own `runs-on`, and annotations that do not read are no words: GitHub's verdict stands, nothing verified
        for road, notes in (("no annotation", []), ("another annotation", [dict(message="Error when evaluating 'runs-on'")]),
                            ("annotations do not read", None)):
            with self.subTest(road=road):
                open(os.environ["VERIFY_CALLS"], "w").close()
                hub = Hub(runs={"check": [check_run()]}, jobs={"30": UNSTARTED}, notes={"30": notes})
                code, out = self.merge(hub)
                self.assertEqual(code, 1, out)
                self.assertIn("merge refused — the required check `check` ended", out)
                self.assertEqual(self.verify_calls(), [])
                self.assertEqual(hub.posted(""), [])
        # a run link (a status a workflow posted): one job of the run without the words keeps the red
        self.contexts = ["check", "ci/circleci: check-linux"]
        st = [dict(context="ci/circleci: check-linux", state="failure", target_url="https://github.com/o/r/actions/runs/12")]
        pr.common.api = Hub(runs={"check": [check_run("success")]}, statuses=st, run_jobs={"12": ["30", "32"]},
                            jobs={"30": UNSTARTED, "32": dict(UNSTARTED, id=32)}, notes={"32": []})
        self.assertIsNone(pr.never_started("o/r", HEAD, self.contexts, "tok"))

    def test_not_verified_refuses(self):
        os.environ.update(VERIFY_SAYS="MISSING bash t.sh\nNOT VERIFIED 1 of 1 without a pass", VERIFY_RC="1")
        hub = Hub(runs={"check": [check_run()]}, jobs={"30": UNSTARTED})
        code, out = self.merge(hub)
        self.assertEqual(code, 1, out)
        self.assertIn("NOT merged — no pass of the whole check line for this tree (hosted CI did not start", out)
        self.assertIn("NOT VERIFIED 1 of 1", out)
        self.assertEqual(hub.posted(""), [])
        # a zero exit that says no VERIFIED line is no pass either
        os.environ.update(VERIFY_SAYS="something else", VERIFY_RC="0")
        code, out = self.merge(hub)
        self.assertEqual(code, 1, out)
        self.assertEqual(hub.posted(""), [])

    def test_ran_and_failed_keeps_github_verdict(self):
        for road, hub in (
                ("steps, a runner", Hub(runs={"check": [check_run(id=31)]}, jobs={"31": RAN})),
                ("a runner, no steps", Hub(runs={"check": [check_run()]}, jobs={"30": dict(UNSTARTED, runner_name="r")})),
                ("cancelled", Hub(runs={"check": [check_run("cancelled")]}, jobs={"30": UNSTARTED})),
                ("job does not read", Hub(runs={"check": [check_run()]}))):
            with self.subTest(road=road):
                open(os.environ["VERIFY_CALLS"], "w").close()
                code, out = self.merge(hub)
                self.assertEqual(code, 1, out)
                self.assertIn("merge refused — the required check `check` ended", out)
                self.assertEqual(self.verify_calls(), [])
                self.assertEqual(hub.posted(""), [])

    def test_running_or_partly_unstarted_never_lands_locally(self):
        # one required context never started, the other still running, or failed for real: GitHub's verdict waits
        self.contexts = ["check", "ci/circleci: check-linux"]
        for road, statuses in (("running", [dict(context="ci/circleci: check-linux", state="pending")]),
                               ("not reported", []),
                               ("failed, no run link", [dict(context="ci/circleci: check-linux", state="failure",
                                                             target_url="https://circleci.com/x")])):
            with self.subTest(road=road):
                hub = Hub(runs={"check": [check_run()]}, jobs={"30": UNSTARTED}, statuses=statuses)
                pr.common.api = hub
                self.assertIsNone(pr.never_started("o/r", HEAD, self.contexts, "tok"))
                self.assertEqual(hub.posted(""), [])
        hub = Hub(runs={"check": [check_run(status="in_progress")]})
        pr.common.api = hub
        self.assertIsNone(pr.never_started("o/r", HEAD, ["check"], "tok"))

    def test_status_from_a_run_whose_jobs_never_started(self):
        self.contexts = ["check", "ci/circleci: check-linux"]
        link = "https://github.com/o/r/actions/runs/12"
        st = [dict(context="ci/circleci: check-linux", state="failure", target_url=link)]
        jobs = {"30": UNSTARTED, "32": dict(UNSTARTED, id=32), "31": RAN, "33": dict(RAN, id=33, conclusion="success"),
                "34": dict(RAN, id=34, conclusion="timed_out"), "35": dict(RAN, id=35, conclusion="cancelled")}
        # the poster (check-linux's gather, green since round 1) beside suites that never started: the local road
        pr.common.api = Hub(runs={"check": [check_run("success")]}, statuses=st, jobs=jobs, run_jobs={"12": ["30", "32", "33"]})
        self.assertEqual(pr.never_started("o/r", HEAD, self.contexts, "tok"),
                         {"ci/circleci: check-linux": BILLING})
        for ran in ("31", "34", "35"):   # ran and failed, timed out, cancelled: each keeps the red
            pr.common.api = Hub(runs={"check": [check_run("success")]}, statuses=st, jobs=jobs, run_jobs={"12": ["30", ran]})
            self.assertIsNone(pr.never_started("o/r", HEAD, self.contexts, "tok"), ran)
        pr.common.api = Hub(runs={"check": [check_run("success")]}, statuses=st, jobs=jobs, run_jobs={"12": []})
        self.assertIsNone(pr.never_started("o/r", HEAD, self.contexts, "tok"))
        # every required context passed: nothing to stand in for
        pr.common.api = Hub(runs={"check": [check_run("success")]},
                            statuses=[dict(context="ci/circleci: check-linux", state="success")])
        self.assertIsNone(pr.never_started("o/r", HEAD, self.contexts, "tok"))

    def test_status_from_a_run_still_going_keeps_github_verdict(self):
        # one suite rerun by hand: the run is in progress, its other jobs still the never-started failures
        self.contexts = ["check", "ci/circleci: check-linux"]
        st = [dict(context="ci/circleci: check-linux", state="failure", target_url="https://github.com/o/r/actions/runs/12")]
        jobs = {"30": UNSTARTED, "32": dict(UNSTARTED, id=32, status="in_progress", conclusion=None)}
        hub = Hub(runs={"check": [check_run("success")]}, statuses=st, jobs=jobs, run_jobs={"12": ["30", "32"]},
                  run_status={"12": "in_progress"})
        pr.common.api = hub
        self.assertIsNone(pr.never_started("o/r", HEAD, self.contexts, "tok"))

    def test_running_beside_never_started_posts_the_local_pass(self):
        # one context still running (a runner Mac's `check`), the other status-only never started on GitHub, in either
        # order: the never-started one's local pass is posted now and the merge waits on the rest alone, so automerge
        # lands it once they pass and never meets the never-started red for good; a real red beside it keeps GitHub's verdict
        link = "https://github.com/o/r/actions/runs/12"
        for road, contexts in (("running first", ["check", "ci/circleci: check-linux"]),
                               ("never-started status first", ["ci/circleci: check-linux", "check"])):
            with self.subTest(road=road):
                open(os.environ["VERIFY_CALLS"], "w").close()
                self.contexts = contexts
                hub = Hub(runs={"check": [check_run(status="in_progress", conclusion=None, id=40)]}, jobs={"30": UNSTARTED},
                          statuses=[dict(context="ci/circleci: check-linux", state="failure", target_url=link)],
                          run_jobs={"12": ["30"]})
                code, out = self.merge(hub)
                self.assertEqual(code, 1, out)
                self.assertIn("is still running", out)
                self.assertIn("landing on check --verify's local pass", out)
                self.assertEqual(len(self.verify_calls()), 1)
                (st,) = hub.posted("/statuses/")
                self.assertEqual((st[2]["context"], st[2]["state"]), ("ci/circleci: check-linux", "success"))
                self.assertEqual(hub.posted("/merge"), [])
        # the never-started context is a check run (`check`, in either order): a posted status may not clear it while
        # the peer runs, so nothing is verified or posted and the road is pr merge again once the rest end (never
        # matching `is still running` that finish/SKILL.md reads as automerge landing it)
        for road, contexts in (("check-run first", ["check", "ci/circleci: check-linux"]),
                               ("running first", ["ci/circleci: check-linux", "check"])):
            with self.subTest(road=road):
                self.contexts = contexts
                open(os.environ["VERIFY_CALLS"], "w").close()
                hub = Hub(runs={"check": [check_run()]}, jobs={"30": UNSTARTED},
                          statuses=[dict(context="ci/circleci: check-linux", state="pending")])
                code, out = self.merge(hub)
                self.assertEqual(code, 1, out)
                self.assertIn("`check` never started on GitHub and is a check run; a status never clears a check run", out)
                self.assertIn("`ci/circleci: check-linux` is pending", out)
                self.assertNotIn("is still running", out)
                self.assertNotIn("ended failure", out)
                self.assertNotIn("lands it when the check passes", out)
                self.assertEqual(self.verify_calls(), [])
                self.assertEqual(hub.posted(""), [])
        # a real red beside the never-started one: nothing verified or posted, GitHub's verdict stands
        self.contexts = ["check", "ci/circleci: check-linux"]
        open(os.environ["VERIFY_CALLS"], "w").close()
        hub = Hub(runs={"check": [check_run(id=31)]}, jobs={"30": UNSTARTED, "31": RAN},
                  statuses=[dict(context="ci/circleci: check-linux", state="failure", target_url=link)], run_jobs={"12": ["30"]})
        code, out = self.merge(hub)
        self.assertEqual(code, 1, out)
        self.assertIn("merge refused — the required check `check` ended", out)
        self.assertEqual(self.verify_calls(), [])
        self.assertEqual(hub.posted(""), [])

    def test_peer_finishes_or_all_unstarted_during_wait_lands_now(self):
        # a running peer passes while merge_pr_waiting polls while `check` never started: nothing is pending anymore, so
        # the local road runs immediately and lands instead of telling the caller to wait for running checks
        self.contexts = ["ci/circleci: check-linux", "check"]
        hub = Hub(runs={"check": [check_run()]}, jobs={"30": UNSTARTED},
                  statuses=[dict(context="ci/circleci: check-linux", state="pending")],
                  later_statuses=[dict(context="ci/circleci: check-linux", state="success")], later_statuses_after=2)
        code, out = self.merge(hub)
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.verify_calls()), 1)
        self.assertEqual(hub.posted("/statuses/"), [])
        self.assertEqual(len(hub.posted("/merge")), 1)
        # a single context that was queued at the start transitions to never-started while merge_pr_waiting polls:
        # rest is empty, so local_road runs and merges rather than refusing as a real failure
        self.contexts = ["check"]
        open(os.environ["VERIFY_CALLS"], "w").close()
        hub = Hub(runs={"check": [check_run(status="queued", conclusion=None)]},
                  later={"check": [check_run()]}, later_after=2, jobs={"30": UNSTARTED})
        code, out = self.merge(hub)
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.verify_calls()), 1)
        self.assertEqual(len(hub.posted("/merge")), 1)
        # an unarmed squash-only repo refuses before verify, comment/status writes, or rerun advice across all orders
        squash = {"allow_rebase_merge": False, "allow_merge_commit": False, "allow_squash_merge": True}
        for road, contexts, st in (
                ("status-first, running peer", ["ci/circleci: check-linux", "check"],
                 [dict(context="ci/circleci: check-linux", state="pending")]),
                ("unstarted check-run first, pending status", ["check", "ci/circleci: check-linux"],
                 [dict(context="ci/circleci: check-linux", state="pending")]),
                ("unstarted single check", ["check"], [])):
            with self.subTest(road=road):
                self.contexts = contexts
                open(os.environ["VERIFY_CALLS"], "w").close()
                hub = Hub(runs={"check": [check_run()]}, jobs={"30": UNSTARTED}, statuses=st, repo=squash)
                code, out = self.merge(hub)
                self.assertEqual(code, 1, out)
                self.assertIn("allows squash only", out)
                self.assertNotIn("never started on GitHub", out)
                self.assertNotIn("once the running checks end", out)
                self.assertEqual(self.verify_calls(), [])
                self.assertEqual(hub.posted(""), [])
        # an armed auto-merge on a squash-only repo records the local pass, but no useless check-run status
        self.contexts = ["check"]
        open(os.environ["VERIFY_CALLS"], "w").close()
        hub = Hub(runs={"check": [check_run()]}, jobs={"30": UNSTARTED}, repo=squash, auto_merge={"enabled_by": {}})
        code, out = self.merge(hub)
        self.assertEqual(code, 1, out)
        self.assertIn("allows squash only", out)
        self.assertEqual(len(self.verify_calls()), 1)
        self.assertEqual(hub.posted("/statuses/"), [])
        # peer ends with a real failure during check --verify: reread catches it before writing comment or statuses
        link = "https://github.com/o/r/actions/runs/12"
        self.contexts = ["ci/circleci: check-linux", "check"]
        open(os.environ["VERIFY_CALLS"], "w").close()
        hub = Hub(runs={"check": [check_run(status="in_progress", conclusion=None, id=40)]},
                  later={"check": [check_run(id=31)]}, later_after=8,
                  jobs={"30": UNSTARTED, "31": RAN},
                  statuses=[dict(context="ci/circleci: check-linux", state="failure", target_url=link)],
                  run_jobs={"12": ["30"]})
        code, out = self.merge(hub)
        self.assertEqual(code, 1, out)
        self.assertIn("the required checks changed while the local pass was read", out)
        self.assertEqual(len(self.verify_calls()), 1)
        self.assertEqual(hub.posted(""), [])
        # peer transitions to never-started after local_road while merge_pr_waiting polls: recovers and lands cleanly
        open(os.environ["VERIFY_CALLS"], "w").close()
        hub = Hub(runs={"check": [check_run(status="in_progress", conclusion=None, id=40)]},
                  later={"check": [check_run()]}, later_after=9,
                  jobs={"30": UNSTARTED},
                  statuses=[dict(context="ci/circleci: check-linux", state="failure", target_url=link)],
                  run_jobs={"12": ["30"]})
        code, out = self.merge(hub)
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.verify_calls()), 1)
        self.assertEqual([(w[2]["context"], w[2]["state"]) for w in hub.posted("/statuses/")],
                         [("ci/circleci: check-linux", "success")])
        # the peer found never-started later gets a record that names it, never a link to one that does not (round 1)
        first, second = hub.posted("/comments")
        self.assertIn("- `ci/circleci: check-linux`:", first[2]["body"])
        self.assertNotIn("- `check`:", first[2]["body"])
        self.assertIn("- `check`:", second[2]["body"])
        self.assertEqual([w[2]["target_url"] for w in hub.posted("/statuses/")],
                         [hub.comments[0]["html_url"]])
        self.assertEqual(len(hub.posted("/merge")), 1)
        # a still-running peer shares one AUTOMERGE_WAIT budget rather than sleeping twice (180s + 180s)
        from unittest import mock
        slept, real_wait = [], pr.common.merge_pr_waiting
        def rec_wait(*a, **k):
            return real_wait(*a, **dict(k, sleep=slept.append))
        self.contexts = ["check", "ci/circleci: check-linux"]
        open(os.environ["VERIFY_CALLS"], "w").close()
        hub = Hub(runs={"check": [check_run(status="in_progress", conclusion=None, id=40)]}, jobs={"30": UNSTARTED},
                  statuses=[dict(context="ci/circleci: check-linux", state="failure", target_url=link)],
                  run_jobs={"12": ["30"]})
        with mock.patch.object(pr.common, "merge_pr_waiting", rec_wait):
            code, out = self.merge(hub)
        self.assertEqual(code, 1, out)
        self.assertEqual(sum(slept), pr.common.AUTOMERGE_WAIT)

    def test_landing_review_round_fixes(self):
        # the order of the contexts decides nothing: a never-started check run listed first waits on its pending peer
        # within the one budget and lands once it passes, as the reverse order does
        for contexts in (["check", "ci/circleci: check-linux"], ["ci/circleci: check-linux", "check"]):
            with self.subTest(order=contexts[0]):
                self.contexts = contexts
                open(os.environ["VERIFY_CALLS"], "w").close()
                hub = Hub(runs={"check": [check_run()]}, jobs={"30": UNSTARTED},
                          statuses=[dict(context="ci/circleci: check-linux", state="pending")],
                          later_statuses=[dict(context="ci/circleci: check-linux", state="success")], later_statuses_after=2)
                code, out = self.merge(hub)
                self.assertEqual(code, 0, out)
                self.assertEqual(len(self.verify_calls()), 1)
                self.assertEqual(len(hub.posted("/merge")), 1)
        # a peer that had passed and reads pending again after the verify (a rerun) is no settled peer: nothing posted
        self.contexts = ["check", "ci/circleci: check-linux"]
        open(os.environ["VERIFY_CALLS"], "w").close()
        hub = Hub(runs={"check": [check_run()]}, jobs={"30": UNSTARTED},
                  statuses=[dict(context="ci/circleci: check-linux", state="success")],
                  later_statuses=[dict(context="ci/circleci: check-linux", state="pending")], later_statuses_after=2)
        code, out = self.merge(hub)
        self.assertEqual(code, 1, out)
        self.assertIn("the required checks changed while the local pass was read", out)
        self.assertEqual(hub.posted(""), [])
        # a rerun of the never-started status-only context, its trigger's `pending` posted after the local pass: the
        # merge waits on it with the rest and merges nothing while the hosted suites run
        link = "https://github.com/o/r/actions/runs/12"
        class Rerun(Hub):
            def __call__(self, m, path, body=None, tok=None, **k):
                if m == "GET" and "/status?" in path and self.posted("/statuses/"):
                    return 200, {"statuses": [dict(context="ci/circleci: check-linux", state="pending")] + self.statuses}
                return super().__call__(m, path, body, tok, **k)
        self.contexts = ["ci/circleci: check-linux", "check"]
        open(os.environ["VERIFY_CALLS"], "w").close()
        hub = Rerun(runs={"check": [check_run(conclusion="success")]}, jobs={"30": UNSTARTED},
                    statuses=[dict(context="ci/circleci: check-linux", state="failure", target_url=link)],
                    run_jobs={"12": ["30"]})
        code, out = self.merge(hub)
        self.assertEqual(code, 1, out)
        self.assertEqual(len(self.verify_calls()), 1)
        self.assertEqual(hub.posted("/merge"), [])
        self.assertIn("ci/circleci: check-linux", out)
        # a token the protection endpoint answers 404 (the machine account) reads the required list from the branch:
        # the local road runs, where it once went straight to a PUT protection refuses
        self.contexts = []
        open(os.environ["VERIFY_CALLS"], "w").close()
        hub = Hub(runs={"check": [check_run()]}, jobs={"30": UNSTARTED}, merge=405,
                  branch={"protection": {"required_status_checks": {"checks": [{"context": "check", "app_id": None}],
                                                                    "contexts": ["check"]}}})
        code, out = self.merge(hub)
        self.assertEqual(code, 1, out)
        self.assertEqual(len(self.verify_calls()), 1)
        self.assertEqual(hub.posted("/statuses/"), [])
        self.assertIn("A status never clears a check run", out)

    def test_queue_bound_waits_for_a_self_hosted_lane(self):
        import time as _t
        old = dict(status="queued", runner_name=None, runner_id=None,
                   created_at=_t.strftime("%Y-%m-%dT%H:%M:%SZ", _t.gmtime(_t.time() - 660)))
        for labels in (["macOS", "box"], ["self-hosted", "macOS"], ["Self-Hosted"], []):
            self.assertEqual(pr.common.job_not_started(dict(old, labels=labels), (), queue_bound=600), "", labels)
        for labels in (["ubuntu-latest"], ["Ubuntu-24.04"]):
            self.assertIn("with no runner taking it", pr.common.job_not_started(dict(old, labels=labels), (), queue_bound=600))

    def test_second_merge_reuses_the_record(self):
        said = {"body": "<!-- wharf pr merge: local pass %s -->\nearlier\n- `check`: billing" % HEAD,
                "html_url": "https://github.com/o/r/pull/7#issuecomment-5"}
        hub = Hub(runs={"check": [check_run()]}, jobs={"30": UNSTARTED}, comments=[said])
        code, out = self.merge(hub)
        self.assertEqual(code, 0, out)
        self.assertEqual(hub.posted("/comments"), [])
        self.assertEqual(hub.posted("/statuses/"), [])
        self.assertIn("https://github.com/o/r/pull/7#issuecomment-5", out)
        # a record of this head that never names `check` is not its record: a new one is said (round 1, 2026-12-01)
        other = dict(said, body="<!-- wharf pr merge: local pass %s -->\n- `ci/circleci: check-linux`: billing" % HEAD)
        hub = Hub(runs={"check": [check_run()]}, jobs={"30": UNSTARTED}, comments=[other])
        code, out = self.merge(hub)
        self.assertEqual(code, 0, out)
        (c,) = hub.posted("/comments")
        self.assertIn("- `check`:", c[2]["body"])
        self.assertEqual(hub.posted("/statuses/"), [])
        self.assertIn(hub.comments[-1]["html_url"], out)

    def test_rerun_never_started_keeps_an_earlier_attempts_red(self):
        # attempt 1 ran and failed; its rerun never started (a billing stop beginning between them): GitHub's verdict
        # stands. Attempt 1 never started either: the local road; history that does not read: GitHub's verdict
        rerun = dict(UNSTARTED, name="check", run_id=9, run_attempt=2)
        ran = dict(RAN, id=29, name="check", run_id=9, run_attempt=1)
        for road, attempts, code_want in (("attempt 1 ran", {"9": [ran, rerun]}, 1),
                                          ("attempt 1 never started", {"9": [dict(rerun, id=29, run_attempt=1), rerun]}, 0),
                                          ("history does not read", {}, 1)):
            with self.subTest(road=road):
                open(os.environ["VERIFY_CALLS"], "w").close()
                hub = Hub(runs={"check": [check_run()]}, jobs={"30": rerun}, attempts=attempts)
                code, out = self.merge(hub)
                self.assertEqual(code, code_want, out)
                self.assertEqual(len(self.verify_calls()), 1 if code_want == 0 else 0, out)

    def test_attempt_history_past_one_page_is_read(self):
        # three whole runs of a 39-job matrix list 117 jobs: the attempt that ran and failed sits past row 100, and a
        # first page alone read it as no history (the landing review's S1, 2026-12-01). Every page is read; a page
        # that does not read refuses
        rerun = dict(UNSTARTED, name="check", run_id=9, run_attempt=3)
        ran = dict(RAN, id=29, name="check", run_id=9, run_attempt=1)
        filler = [dict(UNSTARTED, id=1000 + i, name="suite (%d)" % i, run_id=9, run_attempt=2) for i in range(108)]
        rows = filler + [ran, rerun]
        def paged(hub):
            def call(m, path, *a, **k):
                if m == "GET" and "/jobs?filter=all&per_page=100" in path:
                    page = int(path.rsplit("page=", 1)[1])
                    return 200, {"total_count": len(rows), "jobs": rows[(page - 1) * 100:page * 100]}
                return hub(m, path, *a, **k)
            return call
        hub = Hub(runs={"check": [check_run()]}, jobs={"30": rerun})
        pr.common.api = paged(hub)
        self.assertTrue(pr.earlier_attempt_ran("o/r", rerun, "tok"))
        self.assertIsNone(pr.never_started("o/r", HEAD, self.contexts, "tok"))
        rows = filler + [dict(ran, steps=[], runner_name=None), rerun]   # attempt 1 never started either
        self.assertFalse(pr.earlier_attempt_ran("o/r", rerun, "tok"))
        def page2_fails(m, path, *a, **k):
            if m == "GET" and "/jobs?filter=all&per_page=100&page=2" in path:
                return 502, {}
            return paged(hub)(m, path, *a, **k)
        pr.common.api = page2_fails
        self.assertTrue(pr.earlier_attempt_ran("o/r", rerun, "tok"))

    def test_earlier_run_on_the_head_that_ran_keeps_the_red(self):
        # a run that ran and failed, then a later run on the same head (a reopen, a draft toggle) GitHub never started:
        # GitHub's latest alone hid the first, and the local road landed over it (the landing review's S1, 2026-12-01).
        # Every run of the context on the head is judged back to its newest green
        later = check_run(id=40)
        jobs = {"40": dict(UNSTARTED, id=40), "30": dict(RAN, id=30), "31": dict(UNSTARTED, id=31)}
        for road, runs, want in (("an earlier check run ran and failed", [later, check_run(id=30)], None),
                                 ("an earlier check run never started either", [later, check_run(id=31)], {"check": BILLING}),
                                 ("a green between them", [later, check_run("success", id=35), check_run(id=30)], {"check": BILLING}),
                                 ("an earlier one still running", [later, check_run(status="in_progress", conclusion=None, id=30)], None)):
            with self.subTest(road=road):
                pr.common.api = Hub(runs={"check": runs}, jobs=jobs)
                self.assertEqual(pr.never_started("o/r", HEAD, self.contexts, "tok"), want)
        # a status-only context: check-linux's gather re-posts over the earlier run's red
        self.contexts = ["check", "ci/circleci: check-linux"]
        run = lambda r: "https://github.com/o/r/actions/runs/%s" % r
        st = [dict(context="ci/circleci: check-linux", state="failure", target_url=run(22))]
        sjobs = {"30": UNSTARTED, "31": RAN, "32": dict(UNSTARTED, id=32)}
        for road, history, run_jobs, want in (
                ("an earlier run ran and failed", st + [dict(st[0], target_url=run(11))], {"22": ["30"], "11": ["31"]}, None),
                ("an earlier run never started either", st + [dict(st[0], target_url=run(11))], {"22": ["30"], "11": ["32"]},
                 {"ci/circleci: check-linux": BILLING}),
                ("a green between them", st + [dict(st[0], state="success", target_url=run(15)), dict(st[0], target_url=run(11))],
                 {"22": ["30"], "11": ["31"]}, {"ci/circleci: check-linux": BILLING}),
                ("pending rows pass by", [dict(st[0], state="pending", target_url=run(22))] + st + [dict(st[0], target_url=run(11))],
                 {"22": ["30"], "11": ["31"]}, None),
                ("an earlier red with no run link", st + [dict(st[0], target_url="https://example.com/x")], {"22": ["30"]}, None)):
            with self.subTest(road=road):
                pr.common.api = Hub(runs={"check": [check_run("success")]}, statuses=st, history=history, jobs=sjobs,
                                    run_jobs=run_jobs)
                self.assertEqual(pr.never_started("o/r", HEAD, self.contexts, "tok"), want)
        hub = Hub(runs={"check": [check_run("success")]}, statuses=st, jobs=sjobs, run_jobs={"22": ["30"]})
        pr.common.api = lambda m, path, *a, **k: (502, {}) if "/statuses?per_page=100" in path else hub(m, path, *a, **k)
        self.assertIsNone(pr.never_started("o/r", HEAD, self.contexts, "tok"))

    def test_posted_check_run_is_judged_again_before_the_put(self):
        # a posted check run is left out of the merge's wait (its status may not be what check_state reads), so a rerun
        # of it that ran and failed during the wait was merged past (the landing review's round 2, probed): just before
        # the PUT it must still be a job GitHub never started, or its newest run green
        hub = Hub(runs={"check": [check_run()]}, jobs={"30": UNSTARTED, "45": dict(RAN, id=45)})
        pr.common.api = hub
        kw = pr.posted_runs_hold("o/r", HEAD, {"check": BILLING}, "tok")
        hold = kw["before_put"]
        self.assertEqual(hold(), "")
        hub.runs = {"check": [check_run(id=45), check_run()]}   # a rerun that ran and failed
        self.assertIn("NOT merged — `check` changed on GitHub after its local pass was recorded", hold())
        hub.runs = {"check": [check_run(status="in_progress", conclusion=None, id=45), check_run()]}
        self.assertIn("changed on GitHub", hold())
        hub.runs = {"check": [check_run("success", id=45), check_run()]}   # a rerun that passed
        self.assertEqual(hold(), "")
        # a status-only context needs no hold: the wait watches it
        self.assertEqual(pr.posted_runs_hold("o/r", HEAD, {"ci/circleci: check-linux": BILLING}, "tok"), {})
        # the core refuses with the hold's line and never PUTs
        hub.runs = {"check": [check_run(id=45), check_run()]}
        ok, msg = pr.common.merge_pr_waiting("o/r", 7, "tok", head=HEAD, contexts=None, before_put=hold)
        self.assertFalse(ok)
        self.assertIn("changed on GitHub", msg)
        self.assertEqual(hub.posted("/merge"), [])
        # through pr merge: the rerun lands between the post and the PUT
        open(os.environ["VERIFY_CALLS"], "w").close()
        hub = Hub(runs={"check": [check_run()]}, jobs={"30": UNSTARTED, "45": dict(RAN, id=45)})
        real = hub.__call__
        def rerun_after_post(m, path, *a, **k):
            r = real(m, path, *a, **k)
            if m == "POST" and "/comments" in path:
                hub.runs = {"check": [check_run(id=45), check_run()]}
            return r
        code, out = self.merge(rerun_after_post)
        self.assertEqual(code, 1, out)
        self.assertIn("changed on GitHub", out)
        self.assertEqual(hub.posted("/merge"), [])

    def test_earlier_run_cancelled_before_it_started_is_no_verdict(self):
        # cancel-in-progress on a reopen cancels the earlier run before a runner took it: no steps, no runner. It is no
        # verdict, as check --ci reads it; one cancelled after it ran keeps the red (the landing review's round 2)
        jobs = {"40": dict(UNSTARTED, id=40), "30": dict(UNSTARTED, id=30, conclusion="cancelled"),
                "31": dict(RAN, id=31, conclusion="cancelled")}
        for road, older, want in (("cancelled before it started", check_run("cancelled", id=30), {"check": BILLING}),
                                  ("cancelled after it ran", check_run("cancelled", id=31), None)):
            with self.subTest(road=road):
                pr.common.api = Hub(runs={"check": [check_run(id=40), older]}, jobs=jobs)
                self.assertEqual(pr.never_started("o/r", HEAD, self.contexts, "tok"), want)
        self.contexts = ["check", "ci/circleci: check-linux"]
        run = lambda r: "https://github.com/o/r/actions/runs/%s" % r
        st = [dict(context="ci/circleci: check-linux", state="failure", target_url=run(22))]
        history = st + [dict(st[0], target_url=run(11))]
        sjobs = {"30": UNSTARTED, "32": dict(UNSTARTED, id=32, conclusion="cancelled"),
                 "33": dict(RAN, id=33, conclusion="cancelled")}
        for road, earlier, want in (("an earlier run cancelled before it started", "32", {"ci/circleci: check-linux": BILLING}),
                                    ("an earlier run cancelled after it ran", "33", None)):
            with self.subTest(road=road):
                pr.common.api = Hub(runs={"check": [check_run("success")]}, statuses=st, history=history, jobs=sjobs,
                                    run_jobs={"22": ["30"], "11": [earlier]})
                self.assertEqual(pr.never_started("o/r", HEAD, self.contexts, "tok"), want)

    def test_unread_check_run_kind_stays_watched(self):
        # a status-only context just posted stays in the merge's wait when the check-runs read of its name fails:
        # True there would drop it and the merge would wait on nothing (round 1's verified finding, 2026-12-01)
        self.assertTrue(pr.has_check_run.__defaults__ == (True,))
        hub = Hub()
        pr.common.api = lambda m, path, *a, **k: (502, {}) if "/check-runs?check_name=" in path else hub(m, path, *a, **k)
        self.assertTrue(pr.has_check_run("o/r", HEAD, "ci/circleci: check-linux", "tok"))
        self.assertFalse(pr.has_check_run("o/r", HEAD, "ci/circleci: check-linux", "tok", unread=False))
        self.contexts = ["ci/circleci: check-linux"]
        st = [dict(context="ci/circleci: check-linux", state="failure", target_url="https://github.com/o/r/actions/runs/12")]
        seen = []
        real_wait = pr.common.merge_pr_waiting
        def rec_wait(*a, **k):
            seen.append(k.get("contexts"))
            return real_wait(*a, **k)
        from unittest import mock
        # every later kind read fails (never_started's own reads are untouched): its `unread` answer is what is said
        pr.common.api = Hub(statuses=st, jobs={"30": UNSTARTED}, run_jobs={"12": ["30"]})
        with mock.patch.object(pr.common, "merge_pr_waiting", rec_wait), \
             mock.patch.object(pr, "has_check_run", lambda *a, unread=True, **k: unread):
            out, sys.argv = io.StringIO(), ["pr", "merge"]
            with redirect_stdout(out), redirect_stderr(out):
                try:
                    pr.main()
                except SystemExit as e:
                    out.write(str(e.code))
        self.assertIn(["ci/circleci: check-linux"], seen, out.getvalue())

    def test_same_name_check_run_refuses_regardless_of_app_binding(self):
        self.contexts = []   # read each binding from the branch's required-check list
        for app_id in (None, -1, 123):
            with self.subTest(app_id=app_id):
                hub = Hub(runs={"check": [check_run()]}, jobs={"30": UNSTARTED}, merge=405,
                          branch={"protection": {"required_status_checks": {
                              "checks": [{"context": "check", "app_id": app_id}]}}})
                code, out = self.merge(hub)
                self.assertEqual(code, 1, out)
                self.assertIn("merge refused — Required status check", out)
                self.assertIn("A status never clears a check run of the same required name, regardless of app binding", out)
                self.assertIn("the owner's admin merge, or a rerun that starts and passes", out)
                self.assertEqual(hub.posted("/statuses/"), [])

    def test_head_behind_base_verifies_against_its_fork(self):
        # main moved on during the whole local line: GitHub rebases at the PUT (strict off), so the pass is read against
        # the head's fork point and lands, never a second whole line (the build review's round 2, 2026-12-01)
        top = os.getcwd()
        old = subprocess.check_output(["git", "rev-parse", "origin/main"], text=True).strip()
        bare = subprocess.check_output(["git", "remote", "get-url", "origin"], text=True).strip()
        other = os.path.join(os.path.dirname(top), "ahead")
        subprocess.run(["git", "clone", "-q", bare, other], check=True, capture_output=True)
        with open(os.path.join(other, "later.md"), "w") as f:
            f.write("later\n")
        for cmd in (["add", "-A"], ["commit", "-qm", "later"], ["push", "-q", "origin", "main"]):
            subprocess.run(["git", "-C", other, *cmd], check=True, capture_output=True)
        self.addCleanup(subprocess.run, ["git", "fetch", "-q", "origin"], capture_output=True)
        self.addCleanup(subprocess.run, ["git", "-C", bare, "update-ref", "refs/heads/main", old], capture_output=True)
        hub = Hub(runs={"check": [check_run()]}, jobs={"30": UNSTARTED})
        code, out = self.merge(hub)
        self.assertEqual(code, 0, out)
        (call,) = self.verify_calls()
        self.assertTrue(call.endswith("--base " + old), call)
        self.assertEqual(len(hub.posted("/merge")), 1)

    def test_rerun_during_verify_refuses(self):
        # the second read (after the verify) finds the rerun going: hosted CI answering is never landed past
        hub = Hub(runs={"check": [check_run()]}, jobs={"30": UNSTARTED},
                  later={"check": [check_run(status="in_progress", conclusion=None)]})
        code, out = self.merge(hub)
        self.assertEqual(code, 1, out)
        self.assertIn("the required checks changed while the local pass was read", out)
        self.assertEqual(len(self.verify_calls()), 1)
        self.assertEqual(hub.posted(""), [])

    def test_head_moved_keeps_its_own_refusal(self):
        hub = Hub(runs={"check": [check_run()]}, jobs={"30": UNSTARTED}, merge=409, moved_to="f" * 40)
        code, out = self.merge(hub)
        self.assertEqual(code, 1, out)
        self.assertIn("pr: NOT merged — the PR's head moved after the check", out)
        self.assertNotIn("Actions app", out)

    def test_older_core_keeps_github_verdict(self):
        job_not_started = pr.common.job_not_started
        try:
            del pr.common.job_not_started
            pr.common.api = Hub(runs={"check": [check_run()]}, jobs={"30": UNSTARTED})
            self.assertIsNone(pr.never_started("o/r", HEAD, ["check"], "tok"))
        finally:
            pr.common.job_not_started = job_not_started


result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(LocalPass))
print("test_pr_local_pass: all %d cases passed" % result.testsRun if result.wasSuccessful() else "test_pr_local_pass: FAILED")
sys.exit(not result.wasSuccessful())
PY
