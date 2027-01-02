"""`ops bound` shared reversible close, R10 logbook fence and recovery cases (ops-prune S1), the recurring
prune (S2), which commit of main may prove a bug over (S3), and the one judgment that reads it (S4).

Uses isolated config and a strict GitHub stand-in. Nothing live is read.
"""
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, unquote, urlsplit

OPS, ROOT = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(OPS.parents[2] / "regatta/tests"))
import own_config  # noqa: E402
own_config.own(ROOT, "ops_prune.sh")
sys.path.insert(0, str(OPS.parent.parent / "lib"))
import find_core  # noqa: E402
sys.path.insert(0, find_core.hooks())
import common  # noqa: E402

ops = common.load_source("ops_for_prune", str(OPS))
_REAL_READ_REGISTRY = common.read_registry
_REAL_PLACE_OF, _REAL_REPO_FENCED = ops.place_of, ops.repo_fenced
B, P = ops.ops_bound, ops.ops_bound.ops_prune
DAY_FIXED = OPS.parents[2] / "plumb/lib/day_fixed.py"
BOT, STRANGER = "acct-bot", "acct-else"
DAY = 86400
T0 = 1_800_000_000
iso = ops.iso


class Prune(unittest.TestCase):
    def setUp(self):
        self.root = ROOT / self._testMethodName
        shutil.rmtree(self.root, ignore_errors=True)
        self.logs = self.root / "logs"
        self.conf = self.root / "config"
        self.now, self.issues, self.comments, self.events, self.pulls = T0, {}, {}, {}, {}
        self.writes, self.reads, self.verdicts = [], [], []
        self.refuse, self.refuse_write, self.on_get = None, None, None
        self.arm, self.armed_at, self.places = True, T0, {}
        self.cfg, self.cfg_err = {"lighthouse/bug-bound-floor": ["2"]}, {}
        self.logbook = "ex/log"
        self.repos = {"demo": {"github": "ex/demo"}, "other": {"github": "ex/other"}, "log": {"github": "ex/log"}}
        self.scopes, self.reg_torn, self.reg_extra = {}, False, {}
        ask = SimpleNamespace(LOGBOOK_KEY="helm/logbook-repo", logbook=lambda: (self.logbook, None))
        for obj, name, value in (
                (ops.common, "read_registry", self._reg),
                (ops.common, "host_name", lambda: "server"),
                (ops.common, "tool", lambda *_: "ask"),
                (ops.common, "config_read", self._cfg_read),
                (ops.common, "note_logins", lambda: ({BOT}, None)),
                (ops.common, "LOG_DIR", self.logs),
                (ops.common, "CONFIG", self.conf),
                (B, "armed", self.bound_armed),
                (P, "READERS", {}),   # no clone here: a case that means one brings its reader
                (ops, "place_of", lambda key, reg: self.places.get(key) or ("ok" if key in reg["repos"] else ops.PLACE_GONE[0])),
                (ops, "repo_fenced", lambda *_: None),
                (ops, "helm_ask", lambda: (ask, None)),
                (ops, "armed", lambda: (self.arm, None if self.arm else "the desk is not armed")),
                (ops, "read_verdicts", lambda since: list(self.verdicts)),
                (ops, "append_verdicts", self.verdicts.extend),
                (ops, "gh_lines", self.lines),
                (ops, "gh_json", self.get),
                (ops, "gh_write", self.write)):
            p = patch.object(obj, name, value)
            p.start()
            self.addCleanup(p.stop)

    def _reg(self):
        return (None, True) if self.reg_torn else (
            dict({"machine_account": BOT, "repos": self.repos, "scopes": self.scopes}, **self.reg_extra), False)

    def _cfg_read(self, key):
        if key in self.cfg_err:
            return None, self.cfg_err[key]
        return ([self.logbook] if key == "helm/logbook-repo" else self.cfg.get(key)), None

    def bound_armed(self, _):
        return (self.armed_at, None) if self.armed_at else (None, "the bound is not armed")

    def issue(self, n, age=20, cls="A", labels=(), repo="demo", key=None, size="s", auto="yes", where="lib/x.py:3", imp=2, **kw):
        at, key = iso(T0 - age * DAY), key or "bug-%d" % n
        self.issues[n] = dict({
            "number": n, "repository_url": "https://api.github.com/repos/ex/log",
            "title": "%s: a fault [%s]" % (repo, key), "state": "open", "state_reason": None,
            "user": {"login": BOT}, "labels": [{"name": x} for x in ("bug",) + tuple(labels)],
            "comments": 0, "created_at": at, "updated_at": at, "closed_at": None,
            "body": "Repo: %s\nWhere: %s\nFound: f\nClass: %s\nSize: %s\nAuto: %s\nReversible: yes\n"
                    "Done means: d\nKey: %s\n\nIt fails." % (repo, where, cls, size, auto, key)}, **kw)
        if imp:
            self.verdicts.append({"ts": T0, "key": "log#%d" % n, "repo": "log", "number": n, "rung": 1,
                                  "held": [], "labels": {"importance": str(imp), "cost": "s"}})

    def recurring_issue(self, n, labels=(), age=10, repo=None, extra_head=""):
        at = iso(T0 - age * DAY)
        head = ("Repo: %s\n%s\n" % (repo, extra_head)) if repo is not None else ""
        self.issues[n] = {
            "number": n, "repository_url": "https://api.github.com/repos/ex/log",
            "title": "Recurring ci-red: nightly check failed", "state": "open", "state_reason": None,
            "user": {"login": BOT}, "labels": [{"name": x} for x in ("bug", "recurring") + tuple(labels)],
            "comments": 0, "created_at": at, "updated_at": at, "closed_at": None,
            "body": "%sRecurring ci-red outage: `nightly check failed` opened 3 times.\n" % head}

    def fixed(self, n, days=1, repo="demo"):
        self.issue(n, age=20, repo=repo)
        at = self.now - days * DAY
        self.pulls[100 + n] = {
            "number": 100 + n, "title": "fix", "body": "", "merged": True, "merged_at": iso(at - 60),
            "updated_at": iso(at - 60), "html_url": "https://github.com/ex/%s/pull/%d" % (repo, 100 + n),
            "head": {"ref": "claude/h/2027-01-01-x"}, "base": {"ref": "main", "repo": {"default_branch": "main"}}}
        self.say(n, "Fixed in https://github.com/ex/%s/pull/%d" % (repo, 100 + n), at=at)
        self.issues[n].update(state="closed", state_reason="completed", closed_at=iso(at), updated_at=iso(at))

    def say(self, n, body, at=None, by=BOT):
        at = self.now if at is None else at
        self.comments.setdefault(n, []).append({
            "id": len(self.reads) + len(self.comments.get(n, [])) + 1, "body": body, "user": {"login": by},
            "created_at": iso(at), "updated_at": iso(at),
            "issue_url": "https://api.github.com/repos/ex/log/issues/%d" % n})
        self.issues[n].update(comments=len(self.comments[n]), updated_at=iso(at))

    def seen(self, n, at=None):
        at = self.now if at is None else at
        self.say(n, "Seen again: a run\n\nKey: bug-%d\nSeen: %s\n\nIt fails again." % (n, iso(at)), at=at)

    def read(self, path):
        self.reads.append(path)
        if self.refuse and re.search(self.refuse, path):
            raise ops.Refused("refused " + path)

    def lines(self, path, paginate=True):
        self.read(path)
        u = urlsplit(path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "repos/%s/issues" % self.logbook:
            want = {x for x in q.get("labels", "").split(",") if x}
            return copy.deepcopy([i for i in self.issues.values() if q["state"] in (i["state"], "all")
                                  and i["updated_at"] >= q.get("since", "") and want <= set(B.labels_of(i))])
        if u.path == "repos/%s/issues/comments" % self.logbook:
            rows = sorted((c for cs in self.comments.values() for c in cs if c["updated_at"] >= q["since"]),
                          key=lambda c: c["updated_at"])
            page = int(q["page"])
            return copy.deepcopy(rows[(page - 1) * 100:page * 100])
        if re.fullmatch(r"repos/ex/(demo|other)/pulls", u.path):
            return []
        m = re.fullmatch(r"repos/%s/issues/(\d+)/(comments|events)" % re.escape(self.logbook), u.path)
        if m:
            return copy.deepcopy((self.comments if m[2] == "comments" else self.events).get(int(m[1]), []))
        if u.path == "repos/ex/demo/commits":
            return [{"sha": "a"}]
        raise AssertionError("unexpected GitHub read " + path)

    def get(self, path, jq=None):
        self.read(path)
        m = re.fullmatch(r"repos/%s/issues/(\d+)" % re.escape(self.logbook), path)
        if m:
            if self.on_get:
                self.on_get(int(m[1]))
            return copy.deepcopy(self.issues[int(m[1])])
        m = re.fullmatch(r"repos/ex/(demo|other)/pulls/(\d+)", path)
        if m:
            if int(m[2]) not in self.pulls:
                raise ops.Refused("gone", status=404)
            return copy.deepcopy(self.pulls[int(m[2])])
        if path.startswith("search/issues?"):
            return {"items": [], "total_count": 0, "incomplete_results": False}
        raise AssertionError("unexpected GitHub read " + path)

    def write(self, method, path, body):
        parts = path.split("/")
        n = int(parts[4])
        if self.refuse_write and re.search(self.refuse_write, method + " " + path):
            raise ops.Refused("gh exited 1: gh: Server Error (HTTP 502)")
        self.writes.append((method, "/".join(parts[4:]), body))
        i = self.issues[n]
        if parts[5:] == ["comments"]:
            return self.say(n, body["body"])
        if parts[5:6] == ["labels"]:
            have = B.labels_of(i)
            names = have + [x for x in body["labels"] if x not in have] if method == "POST" else [x for x in have if x != unquote(parts[6])]
            i["labels"] = [{"name": x} for x in names]
        else:
            assert method == "PATCH" and len(parts) == 5, path
            if body["state"] != i["state"]:
                self.events.setdefault(n, []).append({"event": "closed" if body["state"] == "closed" else "reopened",
                                                      "created_at": iso(self.now)})
            i.update(state=body["state"], state_reason=body.get("state_reason"),
                     closed_at=iso(self.now) if body["state"] == "closed" else None)
        i["updated_at"] = iso(self.now)

    def state(self, n):
        return self.issues[n]["state"], sorted(B.labels_of(self.issues[n]))

    def run_at(self, day, code=0, write=True):
        self.now = T0 + int(day * DAY)
        counts, rows, summary, got = B.bound(ops.OPS, self.now, write=write)
        self.assertEqual(got, code, (summary, rows))
        self.summary = summary
        return {c["bound_of"]: c for c in counts}, rows

    def close_via_writer(self, n, kind, day=20, detail="path `lib/x.py` gone at commit 0123456789ab)."):
        """Drive Pass.act + Pass.alone + Pass.expire / Pass.close_not_planned directly for one bug."""
        self.now = T0 + int(day * DAY)
        p, _, why = B.plan(ops.OPS, self.now, True)
        self.assertIsNotNone(p, why)
        b = next(x for x in p.open if x.n == n)
        if kind == B.EXPIRED:
            p.act(b, B.EXPIRED, lambda: p.alone(b, lambda: p.expire(b, 14)))
        else:
            p.act(b, B.PRUNED, lambda: p.alone(b, lambda: p.close_not_planned(
                b, B.PRUNED, lambda _c: None, B.prune_comment(ops.OPS, detail, self.now))))
        return p

    def undo(self, day):
        self.now = T0 + int(day * DAY)
        out = io.StringIO()
        with patch.object(ops, "ops_host", lambda: (0, None)), patch.object(ops.common, "unattended_caller", lambda: None), \
                patch.object(B.time, "time", lambda: self.now), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = ops.main(["bound", "--reopen", iso(T0)[:10]])
        return code, out.getvalue()

    # ---- S1: ops judge owed verdicts

    def test_judge_owed_verdict_skips_expire_and_prune(self):
        self.logs.mkdir(parents=True)
        for n in (1, 2, 3, 4):
            self.issue(n, age=30, cls="B", labels=["latent"])
        owed = {
            "1": {"verdict": "fixed", "at": T0 + 14 * DAY},
            "2": {"verdict": "gone", "at": T0 + 14 * DAY},
            "3": {"verdict": "gone", "at": T0, "tried": True},
            "4": {"verdict": "gone", "at": T0},
        }
        (self.logs / "ops-judge.json").write_text(json.dumps({"log": "ex/log", "owed": owed}))
        for kind in (B.EXPIRED, B.PRUNED):
            for n in (1, 2, 3):
                p = self.close_via_writer(n, kind, day=14.5)
                self.assertEqual(p.rows[-1]["event"], "left")
                self.assertEqual(self.state(n)[0], "open")
        # untried verdict past WEEK no longer blocks
        p = self.close_via_writer(4, B.PRUNED, day=14.5)
        self.assertEqual((p.rows[-1]["event"], self.state(4)[0]), ("pruned", "closed"))
        # torn ops-judge.json fails closed
        self.issue(5, age=30, cls="B", labels=["latent"])
        (self.logs / "ops-judge.json").write_text("{torn")
        p = self.close_via_writer(5, B.PRUNED, day=14.5)
        self.assertEqual((p.rows[-1]["event"], self.state(5)[0]), ("error", "open"))

    def test_judge_owed_bug_takes_no_slot_of_the_valve_or_the_expiries_dry_or_armed(self):
        self.logs.mkdir(parents=True)
        for n, age in ((1, 30), (2, 20), (3, 10)):
            self.issue(n, age=age)
        self.issue(4, age=30, cls="B", labels=["latent"])
        state = self.logs / "ops-judge.json"
        state.write_text(json.dumps({"log": "ex/log", "owed": {"1": {"verdict": "gone", "at": T0}}}))
        _, dry = self.run_at(0.1, write=False)
        self.assertEqual([r["number"] for r in dry if r.get("what") == "moved"], [2])
        self.run_at(0.1)
        self.assertEqual([B.LATENT in self.state(n)[1] for n in (1, 2, 3)], [False, True, False])
        state.write_text(json.dumps({"log": "ex/log", "owed": {"4": {"verdict": "gone", "at": T0 + 14 * DAY}}}))
        _, dry = self.run_at(15, write=False)
        self.assertNotIn(4, [r["number"] for r in dry if r.get("what") == "expired"])
        self.run_at(15)
        self.assertEqual(self.state(4)[0], "open")

    def test_reopening_while_the_comment_is_built_keeps_the_bug_open(self):
        self.issue(1, age=30, cls="B", labels=["latent"])
        real_lines = self.lines

        def lines(path, paginate=True):
            if "/commits?" in path and 1 not in self.events:   # a person closes and reopens it during the read
                self.events[1] = [{"event": e, "created_at": iso(self.now + 5)} for e in ("closed", "reopened")]
                self.issues[1]["updated_at"] = iso(self.now + 5)
            return real_lines(path, paginate)
        with patch.object(ops, "gh_lines", lines):
            _, rows = self.run_at(20)
        self.assertIn(1, self.events)
        self.assertEqual((rows[-1]["event"], self.state(1)), ("left", ("open", ["bug", "latent"])))
        self.run_at(20.05)
        self.assertEqual(self.state(1)[0], "open")

    # ---- S1: shared writer happy path, forbidden close labels & day_fixed proof

    def test_shared_writer_both_kinds_forbidden_labels_and_day_fixed(self):
        self.issue(1, age=30, cls="B", labels=["latent"])
        self.issue(2, age=30, cls="B", labels=["latent"])
        self.issue(3, age=30, cls="B", labels=["latent", "fixed"])
        self.issue(4, age=30, cls="B", labels=["latent", "expired"])
        self.close_via_writer(1, B.EXPIRED, day=20)
        self.close_via_writer(2, B.PRUNED, day=20)
        self.assertEqual(self.state(1), ("closed", ["bug", "expired", "latent"]))
        self.assertEqual(self.state(2), ("closed", ["bug", "latent", "pruned"]))
        for n in (3, 4):
            p = self.close_via_writer(n, B.PRUNED, day=20)
            self.assertEqual((p.rows[-1]["event"], self.state(n)[0]), ("left", "open"))
        if DAY_FIXED.exists():
            df = common.load_source("day_fixed_for_prune", str(DAY_FIXED))
            for n in (1, 2):
                self.assertTrue(df.proof_of(self.comments[n][-1]["body"], df.AFTER_CLOSE[1:]))

    # ---- S1: edit, label and sighting races + restoring prior debt

    def test_races_restore_prior_debt_and_drop_label_for_both_kinds(self):
        for kind in (B.EXPIRED, B.PRUNED):
            for race in ("edit", "label", "sighting"):
                with self.subTest(kind=kind, race=race):
                    self.setUp()
                    self.issue(1, age=30, cls="B", labels=["latent"])
                    prior = "Moved to `latent`: old debt.\n\n" + B.MARK % ("moved", iso(T0))
                    st = B.load_state(ops.OPS, "ex/log")
                    st["owed"]["1"] = prior
                    B.save_state(ops.OPS, st)
                    real, tripped = self.write, []

                    def write(method, path, body, race=race, real=real, tripped=tripped):
                        real(method, path, body)
                        if not tripped and method == "POST" and path.endswith("/labels"):
                            tripped.append(1)
                            if race == "edit":
                                self.issues[1]["body"] += "\nedited"
                            elif race == "label":
                                self.issues[1]["labels"].append({"name": "ops:auto"})
                            else:
                                self.seen(1)
                    with patch.object(ops, "gh_write", write):
                        p = self.close_via_writer(1, kind, day=20)
                    self.assertEqual((p.rows[-1]["event"], p.rows[-1]["why"]), ("left", "it changed as it was being closed"))
                    self.assertEqual(self.state(1)[0], "open")
                    self.assertNotIn(kind, self.state(1)[1])
                    saved = B.load_state(ops.OPS, "ex/log")
                    self.assertEqual((saved["owed"]["1"], saved[kind]), (prior, {}))

    # ---- S1: lost reply, uncertain write, wrong state_reason, missing comment & prior delivery

    def test_lost_reply_missing_comment_and_holds_for_both_kinds(self):
        for kind in (B.EXPIRED, B.PRUNED):
            with self.subTest(kind=kind, case="patch_fails_confirmed_open"):
                self.setUp()
                self.issue(1, age=30, cls="B", labels=["latent"])
                prior = "Moved to `latent`.\n\n" + B.MARK % ("moved", iso(T0))
                st = B.load_state(ops.OPS, "ex/log")
                st["owed"]["1"] = prior
                B.save_state(ops.OPS, st)
                self.refuse_write = "^PATCH"
                p = self.close_via_writer(1, kind, day=20)
                self.assertEqual((p.rows[-1]["event"], self.state(1)), ("error", ("open", ["bug", "latent"])))
                saved = B.load_state(ops.OPS, "ex/log")
                self.assertEqual((saved["owed"]["1"], saved[kind]), (prior, {}))

            with self.subTest(kind=kind, case="patch_and_readback_lost_recovers"):
                self.setUp()
                self.issue(1, age=30, cls="B", labels=["latent"])
                real = self.write

                def write(method, path, body, real=real):
                    real(method, path, body)
                    if method == "PATCH":
                        self.refuse = "issues/1$"
                with patch.object(ops, "gh_write", write):
                    self.close_via_writer(1, kind, day=20)
                self.assertEqual((self.state(1)[0], 1 in self.comments), ("closed", False))
                self.refuse = None
                self.run_at(21.1)
                self.assertEqual(len(self.comments[1]), 1)
                self.assertEqual(B.load_state(ops.OPS, "ex/log")["owed"], {})

            with self.subTest(kind=kind, case="comment_reply_lost_not_duplicated"):
                self.setUp()
                self.issue(1, age=30, cls="B", labels=["latent"])
                real = self.write

                def write(method, path, body, real=real):
                    real(method, path, body)
                    if path.endswith("/comments"):
                        raise ops.Refused("timeout after delivery")
                with patch.object(ops, "gh_write", write):
                    self.close_via_writer(1, kind, day=20)
                self.assertEqual((len(self.comments[1]), "1" in B.load_state(ops.OPS, "ex/log")["owed"]), (1, True))
                self.run_at(20.1)
                self.assertEqual((len(self.comments[1]), B.load_state(ops.OPS, "ex/log")["owed"]), (1, {}))

            with self.subTest(kind=kind, case="wrong_reason_on_readback_skips_comment"):
                self.setUp()
                self.issue(1, age=30, cls="B", labels=["latent"])
                real = self.write

                def write(method, path, body, real=real):
                    real(method, path, body)
                    if method == "PATCH":
                        self.issues[1]["state_reason"] = "completed"
                with patch.object(ops, "gh_write", write):
                    p = self.close_via_writer(1, kind, day=20)
                self.assertEqual((p.rows[-1]["event"], 1 in self.comments), ("error", False))
                self.run_at(21.1)   # holds() rejects completed -> drops owed comment
                self.assertEqual((1 in self.comments, B.load_state(ops.OPS, "ex/log")["owed"]), (False, {}))

        # A missing prune label drops debt; conflicting labels retain the landed close's audit trail.
        for extra in (None, B.FIXED, B.EXPIRED):
            self.setUp()
            self.issue(1, age=30, cls="B", labels=["latent"])
            self.refuse_write = "comments$"
            self.close_via_writer(1, B.PRUNED, day=20)
            self.refuse_write = None
            self.issues[1]["labels"] = [{"name": x} for x in ("bug", "latent") + ((B.PRUNED, extra) if extra else ())]
            self.run_at(20.1)
            self.assertEqual((1 in self.comments, B.load_state(ops.OPS, "ex/log")["owed"]), (bool(extra), {}))

    # ---- S1: crossing sighting, manual reopen and --reopen DATE

    def test_crossing_sighting_and_manual_reopen_both_kinds(self):
        for kind in (B.EXPIRED, B.PRUNED):
            with self.subTest(kind=kind, case="crossing_sighting"):
                self.setUp()
                self.issue(1, age=30, labels=["latent"])   # live class A moved to latent
                self.close_via_writer(1, kind, day=20)
                self.seen(1, self.now + 10)
                self.run_at(20.1)
                self.assertEqual(self.state(1), ("open", ["bug"]))   # latent dropped too
            with self.subTest(kind=kind, case="manual_reopen"):
                self.setUp()
                self.issue(1, age=30, cls="B", labels=["latent"])
                self.close_via_writer(1, kind, day=20)
                at = self.now + 600
                self.issues[1].update(state="open", state_reason=None, closed_at=None, updated_at=iso(at))
                self.events[1].append({"event": "reopened", "created_at": iso(at)})
                self.run_at(20.1)
                self.assertEqual(self.state(1), ("open", ["bug", "latent"]))   # stale kind label cleaned
                self.assertEqual(B.load_state(ops.OPS, "ex/log")["back"]["1"], at)
                self.assertEqual(B.load_state(ops.OPS, "ex/log")[kind], {})

    def test_reopen_cli_unions_dedups_leaves_human_and_judge_closes_alone(self):
        self.issue(1, age=30, cls="B", labels=["latent"])        # desk expired
        self.issue(2, age=30, labels=["latent"])                 # desk pruned (class A live)
        self.issue(3, age=30, size="m", labels=["held"], imp=3)  # desk pruned, comment missing (state record only)
        self.recurring_issue(4)                                  # desk pruned repo-less recurring
        self.issue(5, age=30, cls="B", labels=["latent"])        # desk pruned, then person adds expired too -> dedup
        self.issue(6, age=30, cls="B", labels=["latent", "pruned"], state="closed", state_reason="not_planned",
                   closed_at=iso(T0 + 20 * DAY), updated_at=iso(T0 + 20 * DAY))   # human close
        self.issue(7, age=30, cls="B", labels=["latent"])        # desk pruned, person reopens & recloses
        self.issue(8, age=30, cls="B", labels=["latent"], state="closed", state_reason="not_planned",
                   closed_at=iso(T0 + 20 * DAY), updated_at=iso(T0 + 20 * DAY))   # ops judge gone close
        self.say(8, "Closed as not planned: the code this bug is about is gone.\n\n<!-- regatta-judge: gone -->", at=T0 + 20 * DAY)
        self.close_via_writer(1, B.EXPIRED, day=20)
        self.close_via_writer(2, B.PRUNED, day=20)
        self.refuse_write = "comments$"
        self.close_via_writer(3, B.PRUNED, day=20)
        self.refuse_write = None
        self.close_via_writer(4, B.PRUNED, day=20, detail="recurring `ci-red` key quiet for 7 days).")
        self.close_via_writer(5, B.PRUNED, day=20)
        self.issues[5]["labels"].append({"name": "expired"})
        self.close_via_writer(7, B.PRUNED, day=20)
        self.events[7].append({"event": "reopened", "created_at": iso(T0 + 20 * DAY + 60)})
        code, said = self.undo(20.1)
        self.assertEqual(code, 0, said)
        self.assertIn("5 reopened", said)
        self.assertEqual(self.state(1), ("open", ["bug", "latent"]))
        self.assertEqual(self.state(2), ("open", ["bug"]))
        self.assertEqual(self.state(3), ("open", ["bug", "held"]))
        self.assertEqual(self.state(4), ("open", ["bug", "recurring"]))
        self.assertEqual(self.state(5), ("open", ["bug", "latent"]))
        self.assertEqual([self.state(n)[0] for n in (6, 7, 8)], ["closed", "closed", "closed"])

    # ---- S1: R10 confidential logbooks, overlapping scopes, torn config, unread counts & counts parity

    def test_confidential_logbooks_overlapping_scopes_torn_guard_and_undo(self):
        self.issue(1, age=30, cls="B", labels=["latent"])
        # 1) unregistered confidential slug, basename, case variant, glob & overlapping open umbrella scope
        for label, repos, scopes in (
            ("unregistered_slug", {"demo": {"github": "ex/demo"}}, {"qz-priv": {"confidential": True, "repos": ["ex/log"]}}),
            ("unregistered_basename", {"demo": {"github": "ex/demo"}}, {"qz-priv": {"confidential": True, "repos": ["log"]}}),
            ("case_variant", {"demo": {"github": "ex/demo"}}, {"qz-priv": {"confidential": True, "repos": ["EX/LOG"]}}),
            ("glob_variant", {"demo": {"github": "ex/demo"}}, {"qz-priv": {"confidential": True, "repos": ["ex/lo*"]}}),
            ("overlapping_open_first", {"demo": {"github": "ex/demo"}, "log": {"github": "ex/log"}},
             {"a-open": {"repos": ["*"]}, "z-priv": {"confidential": True, "repos": ["log"]}}),
            ("registered_alias", {"demo": {"github": "ex/demo"}, "alt/log": {"github": "ex/log"}},
             {"qz-priv": {"confidential": True, "repos": ["alt/log"]}}),
        ):
            with self.subTest(label=label):
                self.repos, self.scopes, self.reads = repos, scopes, []
                counts, rows = self.run_at(20, code=0)
                self.assertEqual((counts, rows, self.reads), ({}, [], []))
                self.assertIn("confidential", self.summary)
                code, said = self.undo(20.1)
                self.assertEqual((code, self.reads), (0, []), said)
                self.assertIn("confidential", said)
        # 2) torn guard (even unregistered), malformed scopes & invalid prune_calls fail closed (exit 3)
        self.repos, self.scopes = {"demo": {"github": "ex/demo"}}, {}
        self.cfg_err["regatta/guarded"] = "permission denied"
        self.reads = []
        self.run_at(20, code=3)
        self.assertEqual(self.reads, [])
        self.cfg_err.clear()
        self.scopes = {"qz-priv": {"confidential": True, "repos": "not-a-list"}}
        self.run_at(20, code=3)
        self.assertEqual(self.reads, [])
        self.scopes = []   # malformed non-dict scopes also fails closed on --reopen without crashing
        self.assertEqual((self.undo(20.1)[0], self.reads), (3, []))
        self.scopes, self.repos = {}, {"demo": {"github": "ex/demo"}, "log": {"github": "ex/log"}}
        self.logs.mkdir(parents=True, exist_ok=True)
        (self.logs / "ops-bound.json").write_text(json.dumps({"slug": "ex/log", "prune_calls": ["bad"]}))
        self.run_at(20, code=3)

    def test_unread_counts_bar_repairs_and_next_pass_counts_unchanged(self):
        # Unread fixed count on demo bars stale label cleanup, owed comment & crossing reopen on demo, not other
        self.issue(1, age=30, labels=["pruned"], repo="demo")
        self.issue(2, age=30, labels=["pruned"], repo="other")
        self.fixed(11, repo="demo")
        self.refuse = "pulls/111"
        counts, _ = self.run_at(0, code=3)
        self.assertIsNone(counts["demo"]["fixed"])
        self.assertEqual((self.state(1)[1], self.state(2)[1]), (["bug", "pruned"], ["bug"]))
        # Target distinction: guarded/invalid-head/alarm recurring bugs cannot become repo-less recurring
        self.refuse = None
        self.setUp()
        self.recurring_issue(10, labels=["pruned"])                                      # genuine repo-less recurring
        self.recurring_issue(11, labels=["pruned"], repo="guarded")                      # guarded repo
        self.recurring_issue(12, labels=["pruned"], repo="guarded", extra_head="Bad: x") # broken head with Repo:
        self.recurring_issue(13, labels=["pruned", "stall"])                             # alarm
        self.places["guarded"] = "a guarded repo"
        self.run_at(0)
        self.assertEqual(self.state(10)[1], ["bug", "recurring"])
        for n in (11, 12, 13):
            self.assertIn("pruned", self.state(n)[1])
            # undo_since also leaves closed guarded/broken-head/alarm recurring bugs untouched
            at = iso(self.now)
            self.issues[n].update(state="closed", state_reason="not_planned", closed_at=at, updated_at=at)
            self.say(n, B.prune_comment(ops.OPS, "recurring quiet).", self.now), at=self.now)
        code, said = self.undo(0.1)
        self.assertEqual((code, [self.state(n)[0] for n in (11, 12, 13)]), (0, ["closed", "closed", "closed"]), said)
        self.assertIn("3 left closed", said)
        # Pruned close counts in `pruned` only, leaving fixed, bound and forgotten unchanged on next pass
        self.setUp()
        self.now = T0 + 20 * DAY
        for n in (11, 12, 13):
            self.fixed(n, days=1)
        self.issue(1, age=30, cls="A", labels=["latent"])
        self.issue(3, age=30, cls="A", labels=["latent"])
        self.recurring_issue(2)
        self.close_via_writer(3, B.EXPIRED, day=20)
        self.close_via_writer(1, B.PRUNED, day=20)
        self.close_via_writer(2, B.PRUNED, day=20, detail="recurring `ci-red` key quiet for 7 days).")
        counts, _ = self.run_at(20.1)
        self.assertEqual((counts["demo"]["pruned"], counts["demo"]["forgotten"], counts["demo"]["fixed"], counts["demo"]["bound"]),
                         (1, 1, 3, 3))   # repo-less #2 out of counts; prune leaves fixed, bound and forgotten unchanged

    # ---- S1 review regressions

    def test_malformed_repo_headers_never_become_repoless_recurring(self):
        bodies = ("Repo:\n", "Repo:\tguarded\n", "Repo:guarded\n", "repo: guarded\n", " Repo: guarded\n", "\nRepo: guarded\n")
        for n, head in enumerate(bodies, 1):
            self.recurring_issue(n, labels=["pruned"])
            self.issues[n]["body"] = head + "Recurring ci-red outage.\n"
        self.recurring_issue(9, labels=["pruned"])
        self.issues[9]["body"] = "Recurring ci-red outage.\n\nRepo: prose-after-blank\n"
        self.places["guarded"] = "a guarded repo"
        self.run_at(0)
        for n in range(1, len(bodies) + 1):
            self.assertIn("pruned", self.state(n)[1], bodies[n - 1])
        self.assertEqual(self.state(9)[1], ["bug", "recurring"])

    def test_nonfinite_prune_calls_refused(self):
        self.issue(1, age=30, cls="B", labels=["latent"])
        self.logs.mkdir(parents=True, exist_ok=True)
        for raw in ('{"slug":"ex/log","prune_calls":[NaN]}',
                    '{"slug":"ex/log","prune_calls":[Infinity]}',
                    '{"slug":"ex/log","prune_calls":[-Infinity]}'):
            with self.subTest(raw=raw):
                (self.logs / "ops-bound.json").write_text(raw)
                self.reads = []
                self.run_at(20, code=3)
                self.assertEqual(self.reads, [])

    def test_close_not_planned_never_claims_human_close_before_patch(self):
        for kind in (B.EXPIRED, B.PRUNED):
            with self.subTest(kind=kind, case="pre_patch_read_fails_human_not_planned"):
                self.setUp()
                self.issue(1, age=30, cls="B", labels=["latent"])
                real_get, tripped = self.get, []

                def get(path, jq=None, real_get=real_get, tripped=tripped):
                    if path == "repos/ex/log/issues/1" and len(tripped) == 1:
                        tripped.append(1)
                        at = iso(self.now)
                        self.issues[1].update(state="closed", state_reason="not_planned", closed_at=at, updated_at=at)
                        raise ops.Refused("pre-patch read failed")
                    if path == "repos/ex/log/issues/1" and not tripped:
                        tripped.append(1)
                    return real_get(path, jq)
                with patch.object(ops, "gh_json", get):
                    p = self.close_via_writer(1, kind, day=20)
                self.assertEqual((p.rows[-1]["event"], 1 in self.comments), ("error", False))
                self.assertNotIn(kind, self.state(1)[1])
                self.assertEqual(B.load_state(ops.OPS, "ex/log")[kind], {})
                self.assertEqual((self.undo(20.1), self.state(1)[0]), ((0, "ops bound: 0 reopened\n"), "closed"))

            with self.subTest(kind=kind, case="add_label_fails_human_not_planned"):
                self.setUp()
                self.issue(1, age=30, cls="B", labels=["latent"])
                real_write = self.write

                def write(method, path, body, real_write=real_write):
                    if method == "POST" and path.endswith("/labels"):
                        at = iso(self.now)
                        self.issues[1].update(state="closed", state_reason="not_planned", closed_at=at, updated_at=at)
                        raise ops.Refused("label failed")
                    return real_write(method, path, body)
                with patch.object(ops, "gh_write", write):
                    p = self.close_via_writer(1, kind, day=20)
                self.assertEqual((p.rows[-1]["event"], B.load_state(ops.OPS, "ex/log")["owed"]), ("error", {}))
                self.run_at(21.2)
                self.assertNotIn(1, self.comments)

        with self.subTest(case="pre_patch_read_fails_human_completed_drops_pruned"):
            self.setUp()
            self.issue(1, age=30, cls="B", labels=["latent"])
            real_get, tripped = self.get, []

            def get(path, jq=None, real_get=real_get, tripped=tripped):
                if path == "repos/ex/log/issues/1" and len(tripped) == 1:
                    tripped.append(1)
                    at = iso(self.now)
                    self.issues[1].update(state="closed", state_reason="completed", closed_at=at, updated_at=at)
                    raise ops.Refused("pre-patch read failed")
                if path == "repos/ex/log/issues/1" and not tripped:
                    tripped.append(1)
                return real_get(path, jq)
            with patch.object(ops, "gh_json", get):
                self.close_via_writer(1, B.PRUNED, day=20)
            self.assertEqual(self.state(1), ("closed", ["bug", "latent"]))
            self.assertEqual(B.load_state(ops.OPS, "ex/log")["owed"], {})

    def test_unlisted_owed_comment_respects_guarded_and_unread_repos(self):
        self.cfg["lighthouse/bug-bound-days"] = ["1"]
        for case in ("guarded", "unread"):
            with self.subTest(case=case):
                self.setUp()
                self.cfg["lighthouse/bug-bound-days"] = ["1"]
                self.issue(1, age=30, cls="B", labels=["latent"])
                self.refuse_write = "comments$"
                self.close_via_writer(1, B.PRUNED, day=20)
                self.refuse_write = None
                if case == "guarded":
                    self.places["demo"] = "a guarded repo"
                    self.run_at(23)
                    self.assertEqual((1 in self.comments, B.load_state(ops.OPS, "ex/log")["owed"]), (False, {}))
                else:
                    self.now = T0 + 23 * DAY
                    self.fixed(11, days=0, repo="demo")
                    self.refuse = "pulls/111"
                    self.run_at(23, code=3)
                    self.assertEqual((1 in self.comments, "1" in B.load_state(ops.OPS, "ex/log")["owed"]), (False, True))

    def test_numeric_confidential_and_mixed_case_absolute_paths(self):
        self.issue(1, age=30, cls="B", labels=["latent"])
        for bad in (1, 0, 1.0, 0.0):
            with self.subTest(bad=bad):
                self.scopes, self.reads = {"qz-priv": {"confidential": bad, "repos": ["ex/log"]}}, []
                self.run_at(20, code=3)
                self.assertEqual(self.reads, [])
        with patch.object(ops.common, "PROJECTS", Path("/Opt/Qxci/projects")):
            for slug, entries in (("ex/log", ["/Opt/Qxci/projects/Log"]),
                                  ("ex/log", ["/Opt/Qxci/projects/Lo*"]),
                                  ("ex/MyLog", ["/Opt/Qxci/projects/mylog"]),
                                  ("ex/log", ["/Opt/*/projects/Lo*"])):
                with self.subTest(slug=slug, entries=entries):
                    self.logbook, self.repos, self.reads = slug, {"demo": {"github": "ex/demo"}}, []
                    self.scopes = {"qz-priv": {"confidential": True, "repos": entries}}
                    counts, rows = self.run_at(20, code=0)
                    self.assertEqual((counts, rows, self.reads), ({}, [], []))
                    self.assertIn("confidential", self.summary)

    def test_undo_since_refuses_invalid_and_duplicate_repo_heads(self):
        for n, body in ((1, "Repo: demo\nRepo: guarded\nClass: A\n\nIt fails."),
                        (2, "Repo: demo\nBad: x\nClass: A\n\nIt fails.")):
            self.issue(n, age=30, labels=["latent", "pruned"], state="closed", state_reason="not_planned",
                       closed_at=iso(T0 + 20 * DAY), updated_at=iso(T0 + 20 * DAY), body=body)
            self.say(n, B.prune_comment(ops.OPS, "gone).", T0 + 20 * DAY), at=T0 + 20 * DAY)
        code, said = self.undo(20.1)
        self.assertEqual((code, self.state(1)[0], self.state(2)[0]), (0, "closed", "closed"), said)
        self.assertIn("0 reopened", said)
        self.assertIn("2 left closed", said)

    def test_dry_pass_skips_contradictory_relabel_for_scheduled_expiry(self):
        self.issue(1, age=30, size="m", labels=["held", "latent"], imp=2)
        _, dry_rows, _, dry_code = B.bound(ops.OPS, T0 + 29 * DAY, write=False)
        self.assertEqual((dry_code, [(r["event"], r.get("what")) for r in dry_rows]), (0, [("would", "expired")]))
        _, armed_rows = self.run_at(29)
        self.assertEqual([(r["event"], r.get("what")) for r in armed_rows], [("expired", None)])

    def test_pre_patch_races_never_leave_close_debt_on_drop_or_readback_failure(self):
        # 1) Human closes between add_label and last, and drop_label fails: never claim the human close
        for kind in (B.EXPIRED, B.PRUNED):
            with self.subTest(kind=kind, case="human_close_at_last_with_drop_label_error"):
                self.setUp()
                self.issue(1, age=30, cls="B", labels=["latent"])
                real_write = self.write

                def write(method, path, body, real_write=real_write):
                    if method == "DELETE" and "/labels/" in path:
                        raise ops.Refused("drop failed")
                    real_write(method, path, body)
                    if method == "POST" and path.endswith("/labels"):
                        at = iso(self.now)
                        self.issues[1].update(state="closed", state_reason="not_planned", closed_at=at, updated_at=at)
                with patch.object(ops, "gh_write", write):
                    p = self.close_via_writer(1, kind, day=20)
                self.assertEqual(p.rows[-1]["event"], "error")
                saved = B.load_state(ops.OPS, "ex/log")
                self.assertEqual((saved["owed"], saved[kind]), ({}, {}))
                self.assertEqual((self.undo(20.1), self.state(1)[0]), ((0, "ops bound: 0 reopened\n"), "closed"))

            with self.subTest(kind=kind, case="pre_patch_read_and_readback_both_fail"):
                self.setUp()
                self.issue(1, age=30, cls="B", labels=["latent"])
                prior = "Moved to `latent`.\n\n" + B.MARK % ("moved", iso(T0))
                st = B.load_state(ops.OPS, "ex/log")
                st["owed"]["1"] = prior
                B.save_state(ops.OPS, st)
                real_get, seen_gets = self.get, []

                def get(path, jq=None, real_get=real_get, seen_gets=seen_gets):
                    if path == "repos/ex/log/issues/1":
                        seen_gets.append(1)
                        if len(seen_gets) >= 2:
                            raise ops.Refused("gh down before patch")
                    return real_get(path, jq)
                with patch.object(ops, "gh_json", get):
                    p = self.close_via_writer(1, kind, day=20)
                self.assertEqual(p.rows[-1]["event"], "error")
                self.assertNotIn(kind, self.state(1)[1])
                saved = B.load_state(ops.OPS, "ex/log")
                self.assertEqual((saved["owed"]["1"], saved[kind]), (prior, {}))

            with self.subTest(kind=kind, case="outage_after_the_label_never_restarts_the_clock"):
                self.setUp()
                self.issue(1, age=30, cls="B", labels=["latent"])
                real_get, real_write, seen_gets = self.get, self.write, []

                def get(path, jq=None, real_get=real_get, seen_gets=seen_gets):
                    if path == "repos/ex/log/issues/1":
                        seen_gets.append(1)
                        if len(seen_gets) >= 2:
                            raise ops.Refused("gh down before patch")
                    return real_get(path, jq)

                def write(method, path, body, real_write=real_write):
                    if method == "DELETE":
                        raise ops.Refused("gh down before patch")
                    real_write(method, path, body)
                with patch.object(ops, "gh_json", get), patch.object(ops, "gh_write", write):
                    self.close_via_writer(1, kind, day=20)
                self.assertIn(kind, self.state(1)[1])   # the label outlived its entry
                self.assertEqual(B.load_state(ops.OPS, "ex/log")[kind], {})
                for hour in range(1, 30):
                    self.run_at(20 + hour / 24)
                self.assertFalse(B.load_state(ops.OPS, "ex/log")["back"].get("1"))   # never opened again: no reopening is made up
                self.assertEqual(self.state(1)[0], "closed")   # its clock ran on: closed a day late, not a full wait late

    def test_unread_events_of_a_leftover_label_never_stop_the_pass(self):
        self.issue(1, age=30, cls="B", labels=["latent", "expired"])
        self.issue(2, age=30, cls="B", labels=["latent"])
        self.events[1] = [{"event": e, "created_at": iso(T0 + 19 * DAY)} for e in ("closed", "reopened")]
        self.refuse = "issues/1/events"
        _, rows = self.run_at(20, code=3)
        self.assertEqual((self.state(1)[0], self.state(2)[0]), ("open", "closed"), rows)
        self.refuse = None
        self.run_at(21.5)
        self.assertEqual((B.load_state(ops.OPS, "ex/log")["back"]["1"], self.state(1)[0]), (T0 + 19 * DAY, "open"))

    def test_registered_logbook_with_malformed_scope_fails_closed_on_undo(self):
        self.issue(1, age=30, cls="B", labels=["latent"])
        # Exercise real ops.place_of and ops.repo_fenced (no TypeError crash in undo_since)
        real_ops = common.load_source("ops_real_place_for_prune", str(OPS))
        for sc in ({"confidential": True, "repos": "not-a-list"},
                   {"confidential": True, "yard": "server", "repos": "not-a-list"}):
            with self.subTest(sc=sc):
                self.scopes, self.reads = {"qz-priv": sc}, []
                with patch.object(ops, "place_of", real_ops.place_of), patch.object(ops, "repo_fenced", real_ops.repo_fenced):
                    self.run_at(20, code=3)
                    self.assertEqual(self.reads, [])
                    code, said = self.undo(20.1)
                    self.assertEqual((code, self.reads), (3, []), said)

    def test_judge_owes_rejects_malformed_inner_fields_and_nonfinite_at(self):
        self.logs.mkdir(parents=True)
        bad_payloads = (
            '{"log":"ex/log","owed":"corrupt"}',
            '{"log":"ex/log","owed":[]}',
            '{"log":"ex/log","owed":{"1":"corrupt"}}',
            '{"log":123,"owed":{}}',
            '{"log":"ex/log","owed":{"1":{"verdict":"gone","at":NaN}}}',
            '{"log":"ex/log","owed":{"1":{"verdict":"gone","at":"bad"}}}',
            '{"log":"ex/log","owed":{"1":{"verdict":"gone","at":-Infinity}}}',
            '{"log":"ex/log","owed":{"1":{"verdict":"gone","at":Infinity}}}',
            '{"log":"ex/log","owed":{"1":{"verdict":"gone","at":true}}}',
            '{"log":"ex/log","owed":{"1":{"verdict":"gone"}}}',
        )
        for raw in bad_payloads:
            with self.subTest(raw=raw):
                self.setUp()
                self.logs.mkdir(parents=True)
                self.issue(1, age=30, cls="B", labels=["latent"])
                (self.logs / "ops-judge.json").write_text(raw)
                p = self.close_via_writer(1, B.PRUNED, day=20)
                self.assertEqual((p.rows[-1]["event"], self.state(1)[0]), ("error", "open"))

    def test_pre_patch_non_dict_readback_drops_label_and_preserves_back(self):
        for kind in (B.EXPIRED, B.PRUNED):
            with self.subTest(kind=kind):
                self.setUp()
                self.issue(1, age=30, cls="B", labels=["latent"])
                prior = "Moved to `latent`.\n\n" + B.MARK % ("moved", iso(T0))
                st = B.load_state(ops.OPS, "ex/log")
                st["owed"]["1"] = prior
                B.save_state(ops.OPS, st)
                real_get, seen_gets = self.get, []

                def get(path, jq=None, real_get=real_get, seen_gets=seen_gets):
                    if path == "repos/ex/log/issues/1":
                        seen_gets.append(1)
                        if len(seen_gets) == 2:
                            raise ops.Refused("pre-patch read failed")
                        if len(seen_gets) == 3:
                            return []
                    return real_get(path, jq)
                with patch.object(ops, "gh_json", get):
                    p = self.close_via_writer(1, kind, day=20)
                self.assertEqual(p.rows[-1]["event"], "error")
                self.assertEqual(self.state(1), ("open", ["bug", "latent"]))
                saved = B.load_state(ops.OPS, "ex/log")
                self.assertEqual((saved["owed"]["1"], saved[kind]), (prior, {}))
                self.run_at(21)
                self.assertEqual(B.load_state(ops.OPS, "ex/log")["back"].get("1", 0), 0)

    def test_symlink_loop_in_confidential_scope_fails_closed_on_bound_and_undo(self):
        self.issue(1, age=30, cls="B", labels=["latent"])
        self.root.mkdir(parents=True, exist_ok=True)
        loop_a, loop_b = self.root / "loop_a", self.root / "loop_b"
        os.symlink(str(loop_b), str(loop_a))
        os.symlink(str(loop_a), str(loop_b))
        for repos in ({"demo": {"github": "ex/demo"}}, {"demo": {"github": "ex/demo"}, "log": {"github": "ex/log"}}):
            with self.subTest(registered="log" in repos):
                self.repos, self.scopes, self.reads = repos, {"qz-priv": {"confidential": True, "repos": [str(loop_a)]}}, []
                self.run_at(20, code=3)
                self.assertEqual(self.reads, [])
                code, said = self.undo(20.1)
                self.assertEqual((code, self.reads), (3, []), said)

    def test_plan_rejects_dangling_guard_missing_overlay_guard_and_bad_registry_guarded(self):
        self.issue(1, age=30, cls="B", labels=["latent"])
        # 1) malformed registry `guarded` key
        for bad in ("secret", [123], {"a": 1}):
            with self.subTest(bad_reg_guarded=bad):
                self.reg_extra, self.reads = {"guarded": bad}, []
                self.run_at(20, code=3)
                self.assertEqual(self.reads, [])
                self.assertEqual((self.undo(20.1)[0], self.reads), (3, []))
        self.reg_extra = {}
        # 2) dangling regatta/guarded link or missing guard beside overlay (dangling or real)
        reg_dir = self.conf / "regatta"
        reg_dir.mkdir(parents=True, exist_ok=True)
        os.symlink(str(self.root / "gone-guarded"), str(reg_dir / "guarded"))
        self.reads = []
        self.run_at(20, code=3)
        self.assertEqual(self.reads, [])
        self.assertEqual((self.undo(20.1)[0], self.reads), (3, []))
        (reg_dir / "guarded").unlink()
        os.symlink(str(self.root / "gone-overlay"), str(reg_dir / "overlay"))
        self.reads = []
        self.run_at(20, code=3)
        self.assertEqual(self.reads, [])
        self.assertEqual((self.undo(20.1)[0], self.reads), (3, []))
        # explicitly empty regatta/guarded remains readable even with overlay marker
        self.cfg["regatta/guarded"] = []
        self.run_at(20, code=0)

    def test_manual_reopen_preserves_reopen_time_across_unread_pass(self):
        for kind in (B.EXPIRED, B.PRUNED):
            with self.subTest(kind=kind):
                self.setUp()
                self.issue(1, age=30, cls="B", labels=["latent"])
                self.close_via_writer(1, kind, day=20)
                at = T0 + 20 * DAY + 600
                self.issues[1].update(state="open", state_reason=None, closed_at=None, updated_at=iso(at))
                self.events[1].append({"event": "reopened", "created_at": iso(at)})
                self.now = T0 + 20 * DAY + 1000
                self.fixed(11, days=0, repo="demo")
                self.refuse = "pulls/111"
                self.run_at(20.1, code=3)
                self.assertIn(kind, self.state(1)[1])
                self.assertEqual(B.load_state(ops.OPS, "ex/log")["back"]["1"], at)
                self.refuse = None
                self.run_at(26)
                self.assertNotIn(kind, self.state(1)[1])
                self.assertEqual(B.load_state(ops.OPS, "ex/log")["back"]["1"], at)

    def test_absolute_alias_under_mixed_case_projects_matches_case_variant_scope(self):
        self.issue(1, age=30, cls="B", labels=["latent"])
        proj = Path("/Opt/Qxci/projects")
        alias = str(proj / "Sub" / "Log")
        with patch.object(ops.common, "PROJECTS", proj):
            for entry in ("sub/log", "sub/*"):
                with self.subTest(entry=entry):
                    self.repos = {"demo": {"github": "ex/demo"}, alias: {"github": "ex/log"}}
                    self.scopes = {"qz-priv": {"confidential": True, "repos": [entry]}}
                    self.reads = []
                    counts, rows = self.run_at(20, code=0)
                    self.assertEqual((counts, rows, self.reads), ({}, [], []))
                    self.assertIn("confidential", self.summary)
                    code, said = self.undo(20.1)
                    self.assertEqual((code, self.reads), (0, []), said)
                    self.assertIn("confidential", said)

    def test_symlinked_absolute_alias_matches_real_path_globs_and_case_variants(self):
        self.issue(1, age=30, cls="B", labels=["latent"])
        real_dir = self.root / "Real" / "Log"
        real_dir.mkdir(parents=True, exist_ok=True)
        link_log = self.root / "link_log"
        os.symlink(str(real_dir), str(link_log))
        entries = (
            str(self.root / "Real" / "*"),
            str(self.root / "real" / "log"),
            str(self.root / "real" / "*"),
        )
        for entry in entries:
            with self.subTest(entry=entry):
                self.repos = {"demo": {"github": "ex/demo"}, str(link_log): {"github": "ex/log"}}
                self.scopes = {"qz-priv": {"confidential": True, "repos": [entry]}}
                self.reads = []
                counts, rows = self.run_at(20, code=0)
                self.assertEqual((counts, rows, self.reads), ({}, [], []))
                self.assertIn("confidential", self.summary)
                code, said = self.undo(20.1)
                self.assertEqual((code, self.reads), (0, []), said)
                self.assertIn("confidential", said)

    def test_manual_reopen_preserves_reopen_time_across_deferred_label_drop_and_human_reclose(self):
        for kind in (B.EXPIRED, B.PRUNED):
            for mode in ("ops_arm_off", "delete_502", "fresh_race", "acts_max"):
                with self.subTest(kind=kind, mode=mode):
                    self.setUp()
                    self.issue(1, age=30, cls="B", labels=["latent"])
                    self.close_via_writer(1, kind, day=20)
                    at = T0 + 20 * DAY + 600
                    self.issues[1].update(state="open", state_reason=None, closed_at=None, updated_at=iso(at))
                    self.events[1].append({"event": "reopened", "created_at": iso(at)})
                    if mode == "ops_arm_off":
                        self.arm = False
                        self.run_at(20.1)
                        self.arm = True
                    elif mode == "delete_502":
                        self.refuse_write = "^DELETE "
                        self.run_at(20.1, code=3)
                        self.refuse_write = None
                    elif mode == "fresh_race":
                        real_get, bumped = self.get, []

                        def get(path, jq=None, real_get=real_get, bumped=bumped):
                            if path == "repos/ex/log/issues/1" and not bumped:
                                bumped.append(1)
                                self.issues[1]["updated_at"] = iso(self.now + 1)
                            return real_get(path, jq)
                        with patch.object(ops, "gh_json", get):
                            self.run_at(20.1)
                    else:
                        with patch.object(B, "ACTS_MAX", 0):
                            self.run_at(20.1)
                    self.assertIn(kind, self.state(1)[1])
                    self.assertIn("1", B.load_state(ops.OPS, "ex/log")[kind])
                    self.assertEqual(B.load_state(ops.OPS, "ex/log")["back"]["1"], at)
                    self.run_at(26)
                    self.assertNotIn(kind, self.state(1)[1])
                    self.assertNotIn("1", B.load_state(ops.OPS, "ex/log")[kind])
                    self.assertEqual(B.load_state(ops.OPS, "ex/log")["back"]["1"], at)
                    # Class B latent bug expires 14 days after original reopen (day 34.1), not day 26 + 14
                    self.run_at(34.1)
                    self.assertEqual(self.state(1)[0], "closed")
            # Retained st[kind][n] after deferred drop must NOT reopen a subsequent human close
            with self.subTest(kind=kind, mode="human_reclose_with_sighting"):
                self.setUp()
                self.issue(1, age=30, cls="B", labels=["latent"])
                self.close_via_writer(1, kind, day=20)
                at = T0 + 20 * DAY + 600
                self.issues[1].update(state="open", state_reason=None, closed_at=None, updated_at=iso(at))
                self.events[1].append({"event": "reopened", "created_at": iso(at)})
                self.arm = False
                self.run_at(20.008)
                self.arm = True
                # Human recloses within CLOSE_NEAR of original desk close and posts Seen again
                reclose = T0 + 20 * DAY + 700
                self.issues[1].update(state="closed", state_reason="not_planned", closed_at=iso(reclose), updated_at=iso(reclose))
                self.seen(1, reclose + 10)
                self.run_at(20.01)
                self.assertEqual(self.state(1)[0], "closed")

    def test_case_variant_projects_prefix_alias_matches_relative_confidential_scope(self):
        self.issue(1, age=30, cls="B", labels=["latent"])
        proj = Path("/Opt/Qxci/projects")
        alias = "/opt/qxci/projects/Sub/Log"
        with patch.object(ops.common, "PROJECTS", proj):
            for entry in ("sub/log", "sub/*"):
                with self.subTest(entry=entry):
                    self.repos = {"demo": {"github": "ex/demo"}, alias: {"github": "ex/log"}}
                    self.scopes = {"qz-priv": {"confidential": True, "repos": [entry]}}
                    self.reads = []
                    counts, rows = self.run_at(20, code=0)
                    self.assertEqual((counts, rows, self.reads), ({}, [], []))
                    self.assertIn("confidential", self.summary)
                    code, said = self.undo(20.1)
                    self.assertEqual((code, self.reads), (0, []), said)
                    self.assertIn("confidential", said)

    def test_relative_key_symlink_and_symlink_loop_under_projects(self):
        self.issue(1, age=30, cls="B", labels=["latent"])
        proj = self.root / "projects"
        proj.mkdir(parents=True, exist_ok=True)
        vault = self.root / "secret_vault" / "log"
        vault.mkdir(parents=True, exist_ok=True)
        os.symlink(str(vault), str(proj / "log"))
        with patch.object(ops.common, "PROJECTS", proj):
            for entry in (str(vault), str(self.root / "secret_vault" / "*"), str(self.root / "Secret_Vault" / "*")):
                with self.subTest(entry=entry):
                    self.repos = {"demo": {"github": "ex/demo"}, "log": {"github": "ex/log"}}
                    self.scopes = {"qz-priv": {"confidential": True, "repos": [entry]}}
                    self.reads = []
                    counts, rows = self.run_at(20, code=0)
                    self.assertEqual((counts, rows, self.reads), ({}, [], []))
                    self.assertIn("confidential", self.summary)
                    code, said = self.undo(20.1)
                    self.assertEqual((code, self.reads), (0, []), said)
                    self.assertIn("confidential", said)
            # Symlink loop at <PROJECTS>/log fails closed (exit 3, 0 reads) when a confidential scope exists
            (proj / "log").unlink()
            os.symlink(str(proj / "loop_b"), str(proj / "log"))
            os.symlink(str(proj / "log"), str(proj / "loop_b"))
            self.scopes = {"qz-priv": {"confidential": True, "repos": ["other-priv"]}}
            self.reads = []
            self.run_at(20, code=3)
            self.assertEqual(self.reads, [])
            self.assertEqual((self.undo(20.1)[0], self.reads), (3, []))

    def test_cross_host_absolute_confidential_scope_fences_logbook(self):
        self.issue(1, age=30, cls="B", labels=["latent"])
        linux_proj = Path("/opt/qxci-ops/projects")
        cases = (
            ("log", "/srv/qxci/projects/log"),
            ("org/log", "/srv/qxci/projects/org/*"),
            ("org/log", "/srv/qxci/projects/Org/*"),
        )
        with patch.object(ops.common, "PROJECTS", linux_proj):
            for key, entry in cases:
                with self.subTest(key=key, entry=entry):
                    self.repos = {"demo": {"github": "ex/demo"}, key: {"github": "ex/log"}}
                    self.scopes = {"qz-priv": {"confidential": True, "repos": [entry]}}
                    self.reads = []
                    counts, rows = self.run_at(20, code=0)
                    self.assertEqual((counts, rows, self.reads), ({}, [], []))
                    self.assertIn("confidential", self.summary)
                    code, said = self.undo(20.1)
                    self.assertEqual((code, self.reads), (0, []), said)
                    self.assertIn("confidential", said)

    def test_local_absolute_confidential_entries_do_not_fence_unrelated_open_logbooks(self):
        mac_proj = Path("/srv/qxci/projects")
        entries = (
            "/srv/qxci/projects/client-a/log",
            "/srv/qxci/projects/client-a/lo*",
            "/srv/qxci/projects/client-a/ops/*",
            "/srv/qxci/projects/client-a/app/%s/log" % "/".join((".claude", "worktrees")),
        )
        with patch.object(ops.common, "PROJECTS", mac_proj):
            for logkey in ("log", "ops/log"):
                for entry in entries:
                    with self.subTest(case="macos", logkey=logkey, entry=entry):
                        self.setUp()
                        self.issue(1, age=30, cls="B", labels=["latent"])
                        self.repos = {"demo": {"github": "ex/demo"}, logkey: {"github": "ex/log"}}
                        self.scopes = {"qz-priv": {"confidential": True, "repos": [entry]}}
                        self.run_at(20, code=0)
                        self.assertEqual(self.state(1)[0], "closed")
                        code, said = self.undo(20.1)
                        self.assertEqual((code, self.state(1)[0]), (0, "open"), said)
        # Symlinked lowercase PROJECTS must not leak resolved paths into cross-host tail matching
        real_proj = self.root / "real_projects"
        real_proj.mkdir(parents=True, exist_ok=True)
        link_proj = self.root / "projects"
        os.symlink(str(real_proj), str(link_proj))
        for entry in (str(link_proj / "client-a" / "log"), str(real_proj / "client-a" / "log")):
            with self.subTest(case="symlinked_projects", entry=entry):
                self.setUp()
                real_proj.mkdir(parents=True, exist_ok=True)
                if not link_proj.is_symlink():
                    os.symlink(str(real_proj), str(link_proj))
                self.issue(1, age=30, cls="B", labels=["latent"])
                with patch.object(ops.common, "PROJECTS", link_proj):
                    self.repos = {"demo": {"github": "ex/demo"}, "log": {"github": "ex/log"}}
                    self.scopes = {"qz-priv": {"confidential": True, "repos": [entry]}}
                    self.run_at(20, code=0)
                    self.assertEqual(self.state(1)[0], "closed")
                    code, said = self.undo(20.1)
                    self.assertEqual((code, self.state(1)[0]), (0, "open"), said)
        # Local symlink targeting an external path still fences a logbook pointing to that same target
        self.setUp()
        proj = self.root / "projects"
        ext = self.root / "outside_vault" / "log"
        proj.mkdir(parents=True, exist_ok=True)
        ext.mkdir(parents=True, exist_ok=True)
        (proj / "client-a").mkdir(parents=True, exist_ok=True)
        os.symlink(str(ext), str(proj / "client-a" / "log"))
        os.symlink(str(ext), str(proj / "log"))
        self.issue(1, age=30, cls="B", labels=["latent"])
        with patch.object(ops.common, "PROJECTS", proj):
            self.repos = {"demo": {"github": "ex/demo"}, "log": {"github": "ex/log"}}
            self.scopes = {"qz-priv": {"confidential": True, "repos": [str(proj / "client-a" / "log")]}}
            self.reads = []
            counts, rows = self.run_at(20, code=0)
            self.assertEqual((counts, rows, self.reads), ({}, [], []))
            self.assertIn("confidential", self.summary)

    def test_strip_bases_handles_length_changing_casefold_characters(self):
        self.assertEqual(B._strip_bases("/tmp/straße/projects/Sub/Log", ["/tmp/Straße/projects"]), ["Sub/Log"])
        self.assertEqual(B._strip_bases("/tmp/straße/projects/a", ["/tmp/Straße/projects"]), ["a"])
        proj = Path("/tmp/Straße/projects")
        alias = "/tmp/straße/projects/Sub/Log"
        with patch.object(ops.common, "PROJECTS", proj):
            self.issue(1, age=30, cls="B", labels=["latent"])
            self.repos = {"demo": {"github": "ex/demo"}, alias: {"github": "ex/log"}}
            self.scopes = {"qz-priv": {"confidential": True, "repos": ["/srv/qxci/projects/sub/*"]}}
            self.reads = []
            counts, rows = self.run_at(20, code=0)
            self.assertEqual((counts, rows, self.reads), ({}, [], []))
            self.assertIn("confidential", self.summary)
            code, said = self.undo(20.1)
            self.assertEqual((code, self.reads), (0, []), said)
            # Unrelated scope matching the old corrupted slice must stay open
            self.scopes = {"qz-priv": {"confidential": True, "repos": ["ub/*"]}}
            self.reads = []
            self.run_at(20, code=0)
            self.assertEqual(self.state(1)[0], "closed")

    def test_glob_confidential_scope_escapes_brackets_in_symlink_target_and_projects(self):
        # (a) Symlink target containing glob metacharacters (`vault[1]`)
        proj = self.root / "projects"
        vault = self.root / "vault[1]"
        (vault / "log").mkdir(parents=True, exist_ok=True)
        proj.mkdir(parents=True, exist_ok=True)
        os.symlink(str(vault), str(proj / "link_dir"))
        os.symlink(str(vault / "log"), str(proj / "log"))
        self.issue(1, age=30, cls="B", labels=["latent"])
        with patch.object(ops.common, "PROJECTS", proj):
            for entry in ("link_dir/*", str(proj / "link_dir" / "*")):
                with self.subTest(case="symlink_brackets", entry=entry):
                    self.repos = {"demo": {"github": "ex/demo"}, "log": {"github": "ex/log"}}
                    self.scopes = {"qz-priv": {"confidential": True, "repos": [entry]}}
                    self.reads = []
                    counts, rows = self.run_at(20, code=0)
                    self.assertEqual((counts, rows, self.reads), ({}, [], []))
                    self.assertIn("confidential", self.summary)
                    code, said = self.undo(20.1)
                    self.assertEqual((code, self.reads), (0, []), said)
            # Control: `vault1` must not match escaped `vault[1]`
            (proj / "log").unlink()
            plain = self.root / "vault1" / "log"
            plain.mkdir(parents=True, exist_ok=True)
            os.symlink(str(plain), str(proj / "log"))
            self.scopes = {"qz-priv": {"confidential": True, "repos": ["link_dir/*"]}}
            self.reads = []
            self.run_at(20, code=0)
            self.assertEqual(self.state(1)[0], "closed")
        # (b) PROJECTS itself containing glob metacharacters (`proj[1]`) with `../vault/*`
        self.setUp()
        bproj = self.root / "proj[1]" / "projects"
        bvault = self.root / "proj[1]" / "vault" / "log"
        bproj.mkdir(parents=True, exist_ok=True)
        bvault.mkdir(parents=True, exist_ok=True)
        os.symlink(str(bvault), str(bproj / "log"))
        self.issue(1, age=30, cls="B", labels=["latent"])
        with patch.object(ops.common, "PROJECTS", bproj):
            self.repos = {"demo": {"github": "ex/demo"}, "log": {"github": "ex/log"}}
            self.scopes = {"qz-priv": {"confidential": True, "repos": ["../vault/*"]}}
            self.reads = []
            counts, rows = self.run_at(20, code=0)
            self.assertEqual((counts, rows, self.reads), ({}, [], []))
            self.assertIn("confidential", self.summary)
            code, said = self.undo(20.1)
            self.assertEqual((code, self.reads), (0, []), said)
            # Absolute local glob under bracketed PROJECTS through a symlink targeting a bracketed dir
            v2 = self.root / "vault[2]"
            (v2 / "log").mkdir(parents=True, exist_ok=True)
            os.symlink(str(v2), str(bproj / "link_dir"))
            (bproj / "log").unlink()
            os.symlink(str(v2 / "log"), str(bproj / "log"))
            self.scopes = {"qz-priv": {"confidential": True, "repos": [str(bproj / "link_dir" / "*")]}}
            self.reads = []
            counts, rows = self.run_at(20, code=0)
            self.assertEqual((counts, rows, self.reads), ({}, [], []))
            self.assertIn("confidential", self.summary)

    def test_settle_events_refused_preserves_state_past_mend_drop_stale(self):
        # (a) Latent class B bug: Pass 1 events failure drops label without losing st[kind][n]
        for kind in (B.EXPIRED, B.PRUNED):
            with self.subTest(case="latent", kind=kind):
                self.setUp()
                self.armed_at = T0 + (6 if kind == B.EXPIRED else 10) * DAY
                self.issue(1, age=30, cls="B", labels=["latent"])
                self.issue(2, age=30, cls="B", labels=["latent"])
                if kind == B.EXPIRED:
                    self.seen(2, T0 + 10 * DAY)
                self.close_via_writer(1, kind, day=20)
                self.assertEqual(self.state(1)[0], "closed")
                at = T0 + 20 * DAY + 600
                self.issues[1].update(state="open", state_reason=None, closed_at=None, updated_at=iso(at))
                self.events.setdefault(1, []).append({"event": "reopened", "created_at": iso(at)})
                self.refuse = "issues/1/events"
                self.run_at(20.1, code=3 if kind == B.EXPIRED else 0)
                self.assertNotIn(kind, self.state(1)[1])
                saved = B.load_state(ops.OPS, "ex/log")
                self.assertIn("1", saved[kind])
                self.assertEqual(saved["back"].get("1", 0), 0)
                # Pass 2 dry report at day 25: only #2 would expire, not #1
                self.refuse = None
                _, dry_rows = self.run_at(25, write=False, code=0)
                self.assertEqual([(r["number"], r["event"], r.get("what")) for r in dry_rows], [(2, "would", "expired")])
                # Armed Pass 2 with ACTS_MAX=1 spends its sole act on #2, not #1
                with patch.object(B, "ACTS_MAX", 1):
                    self.run_at(25, code=0)
                self.assertEqual((self.state(1)[0], self.state(2)[0]), ("open", "closed"))
                saved = B.load_state(ops.OPS, "ex/log")
                self.assertEqual(saved["back"]["1"], at)
                self.assertNotIn("1", saved[kind])
        # (b) Live class A bug over bound=2: Pass 2 valve picks #2, not reopened #1
        self.setUp()
        self.issue(1, age=30, cls="A")
        self.issue(2, age=25, cls="A")
        self.issue(3, age=20, cls="A")
        self.close_via_writer(1, B.PRUNED, day=20)
        self.assertEqual(self.state(1)[0], "closed")
        at = T0 + 20 * DAY + 600
        self.issues[1].update(state="open", state_reason=None, closed_at=None, updated_at=iso(at))
        self.events.setdefault(1, []).append({"event": "reopened", "created_at": iso(at)})
        self.refuse = "issues/1/events"
        self.run_at(20.1, code=0)
        self.assertNotIn(B.PRUNED, self.state(1)[1])
        self.assertIn("1", B.load_state(ops.OPS, "ex/log")[B.PRUNED])
        self.refuse = None
        _, dry_rows = self.run_at(20.2, write=False, code=0)
        self.assertEqual([(r["number"], r["event"], r.get("what")) for r in dry_rows], [(2, "would", "moved")])
        self.run_at(20.2, code=0)
        self.assertNotIn(B.LATENT, self.state(1)[1])
        self.assertIn(B.LATENT, self.state(2)[1])
        saved = B.load_state(ops.OPS, "ex/log")
        self.assertEqual(saved["back"]["1"], at)
        self.assertNotIn("1", saved[B.PRUNED])

    def test_lone_surrogate_in_confidential_scope_fails_closed_on_bound_and_undo(self):
        self.issue(1, age=30, cls="B", labels=["latent"])
        entries = ("/tmp/bad\ud800path", "/tmp/\ud800/*", "sub/\ud800")
        for repos in ({"demo": {"github": "ex/demo"}}, {"demo": {"github": "ex/demo"}, "log": {"github": "ex/log"}}):
            for entry in entries:
                with self.subTest(registered="log" in repos, entry=repr(entry)):
                    self.repos, self.scopes, self.reads = repos, {"qz-priv": {"confidential": True, "repos": [entry]}}, []
                    self.run_at(20, code=3)
                    self.assertEqual(self.reads, [])
                    code, said = self.undo(20.1)
                    self.assertEqual((code, self.reads), (3, []), said)

    def test_bracketed_projects_absolute_parent_traversal_and_literal_entry(self):
        # (a) Absolute parent traversal `<PROJECTS>/../vault/*` under bracketed PROJECTS fences `<PROJECTS>/log -> vault/log`
        bproj = self.root / "proj[1]" / "projects"
        bvault = self.root / "proj[1]" / "vault" / "log"
        bproj.mkdir(parents=True, exist_ok=True)
        bvault.mkdir(parents=True, exist_ok=True)
        os.symlink(str(bvault), str(bproj / "log"))
        self.issue(1, age=30, cls="B", labels=["latent"])
        with patch.object(ops.common, "PROJECTS", bproj):
            self.repos = {"demo": {"github": "ex/demo"}, "log": {"github": "ex/log"}}
            self.scopes = {"qz-priv": {"confidential": True, "repos": [str(bproj) + "/../vault/*"]}}
            self.reads = []
            counts, rows = self.run_at(20, code=0)
            self.assertEqual((counts, rows, self.reads), ({}, [], []))
            self.assertIn("confidential", self.summary)
            code, said = self.undo(20.1)
            self.assertEqual((code, self.reads), (0, []), said)
        # (b) Literal confidential entry `<PROJECTS>/client-a/log` must not treat `[1]` as a glob matching `proj1`
        self.setUp()
        bproj = self.root / "proj[1]" / "projects"
        other_target = self.root / "proj1" / "projects" / "client-a" / "log"
        bproj.mkdir(parents=True, exist_ok=True)
        other_target.mkdir(parents=True, exist_ok=True)
        os.symlink(str(other_target), str(bproj / "open_log"))
        self.issue(1, age=30, cls="B", labels=["latent"])
        with patch.object(ops.common, "PROJECTS", bproj):
            self.repos = {"demo": {"github": "ex/demo"}, "open_log": {"github": "ex/log"}}
            self.scopes = {"qz-priv": {"confidential": True, "repos": [str(bproj / "client-a" / "log")]}}
            self.run_at(20, code=0)
            self.assertEqual(self.state(1)[0], "closed")
            code, said = self.undo(20.1)
            self.assertEqual((code, self.state(1)[0]), (0, "open"), said)

    def test_symlink_target_with_glob_metacharacters_does_not_fence_unrelated_logbooks(self):
        proj = self.root / "projects"
        v_br = proj / "vault[1]" / "log"
        v_star = proj / "foo*" / "log"
        v_br.mkdir(parents=True, exist_ok=True)
        v_star.mkdir(parents=True, exist_ok=True)
        os.symlink(str(v_br), str(proj / "link_log"))
        os.symlink(str(v_br), str(self.root / "outside_link"))
        os.symlink(str(v_star), str(proj / "link_star"))
        cases = (
            (str(proj / "link_log"), "vault1/log", "vault[1]/log"),
            (str(self.root / "outside_link"), "vault1/log", "vault[1]/log"),
            (str(proj / "link_star"), "foobar/log", "foo*/log"),
        )
        for entry, open_key, secret_key in cases:
            with self.subTest(entry=entry, open_key=open_key):
                self.setUp()
                v_br.mkdir(parents=True, exist_ok=True)
                v_star.mkdir(parents=True, exist_ok=True)
                for dst, src in ((v_br, proj / "link_log"), (v_br, self.root / "outside_link"), (v_star, proj / "link_star")):
                    if not src.is_symlink():
                        os.symlink(str(dst), str(src))
                self.issue(1, age=30, cls="B", labels=["latent"])
                with patch.object(ops.common, "PROJECTS", proj):
                    self.repos = {"demo": {"github": "ex/demo"}, open_key: {"github": "ex/log"}}
                    self.scopes = {"qz-priv": {"confidential": True, "repos": [entry]}}
                    self.run_at(20, code=0)
                    self.assertEqual(self.state(1)[0], "closed")
                    code, said = self.undo(20.1)
                    self.assertEqual((code, self.state(1)[0]), (0, "open"), said)
                    # Actual symlink target key IS fenced
                    self.repos = {"demo": {"github": "ex/demo"}, secret_key: {"github": "ex/log"}}
                    self.reads = []
                    counts, rows = self.run_at(20, code=0)
                    self.assertEqual((counts, rows, self.reads), ({}, [], []))
                    self.assertIn("confidential", self.summary)

    def test_dotdot_past_symlink_does_not_lexically_fold_onto_projects(self):
        proj = self.root / "projects"
        outside = self.root / "outside" / "sub" / "dir"
        proj.mkdir(parents=True, exist_ok=True)
        outside.mkdir(parents=True, exist_ok=True)
        os.symlink(str(outside), str(proj / "link_dir"))
        entries = (
            "link_dir/../*",
            "link_dir/../open_log",
            "link_dir/../secret/*",
            str(proj) + "/link_dir/../*",
            str(proj) + "/link_dir/../open_log",
        )
        for logkey in ("open_log", "secret/log"):
            for entry in entries:
                with self.subTest(logkey=logkey, entry=entry):
                    self.setUp()
                    proj.mkdir(parents=True, exist_ok=True)
                    outside.mkdir(parents=True, exist_ok=True)
                    if not (proj / "link_dir").is_symlink():
                        os.symlink(str(outside), str(proj / "link_dir"))
                    self.issue(1, age=30, cls="B", labels=["latent"])
                    with patch.object(ops.common, "PROJECTS", proj):
                        self.repos = {"demo": {"github": "ex/demo"}, logkey: {"github": "ex/log"}}
                        self.scopes = {"qz-priv": {"confidential": True, "repos": [entry]}}
                        self.run_at(20, code=0)
                        self.assertEqual(self.state(1)[0], "closed")
                        code, said = self.undo(20.1)
                        self.assertEqual((code, self.state(1)[0]), (0, "open"), said)
        # Control: logbook pointing to the real parent of link_dir's target IS fenced
        self.setUp()
        proj.mkdir(parents=True, exist_ok=True)
        outside.mkdir(parents=True, exist_ok=True)
        real_log = self.root / "outside" / "sub" / "log"
        real_log.mkdir(parents=True, exist_ok=True)
        os.symlink(str(outside), str(proj / "link_dir"))
        os.symlink(str(real_log), str(proj / "log"))
        self.issue(1, age=30, cls="B", labels=["latent"])
        with patch.object(ops.common, "PROJECTS", proj):
            for entry in ("link_dir/../*", str(proj) + "/link_dir/../*"):
                with self.subTest(control=entry):
                    self.repos = {"demo": {"github": "ex/demo"}, "log": {"github": "ex/log"}}
                    self.scopes = {"qz-priv": {"confidential": True, "repos": [entry]}}
                    self.reads = []
                    counts, rows = self.run_at(20, code=0)
                    self.assertEqual((counts, rows, self.reads), ({}, [], []))
                    self.assertIn("confidential", self.summary)
                    code, said = self.undo(20.1)
                    self.assertEqual((code, self.reads), (0, []), said)

    def test_symlinked_ancestor_and_parent_traversal_into_bracketed_projects(self):
        real_root = Path(os.path.realpath(str(self.root)))
        real_a = real_root / "real_a"
        link_a = real_root / "link_a"
        bproj = real_a / "proj[1]" / "projects"
        bvault = real_a / "proj[1]" / "vault"
        out_sub = real_root / "outside" / "sub"
        out_dir = out_sub / "dir"
        out_vault = real_root / "outside_vault"
        proj1_root = real_a / "proj1" / "projects"

        def seed_tree():
            self.setUp()
            for d in (
                bvault / "mylog",
                bproj / "client-a" / "secret",
                bproj / "vault[2]" / "log",
                bproj / "vault2" / "log",
                proj1_root / "client-a" / "other",
                out_dir,
                out_sub / "log",
                out_vault / "log",
                real_a / "projects",
            ):
                d.mkdir(parents=True, exist_ok=True)
            links = (
                (real_a, link_a),
                (bvault / "mylog", bproj / "mylog"),
                (bproj / "client-a" / "secret", bproj / "link_secret"),
                (bproj / "vault[2]" / "log", bproj / "link_v2"),
                (proj1_root / "client-a" / "other", bproj / "open_log"),
                (proj1_root, bproj / "open_proj1"),
                (bproj, bproj / "same_proj"),
                (out_dir, bproj / "link_out"),
                (out_dir, real_a / "projects" / "link_dir"),
                (out_vault, real_a / "projects" / "link_vault"),
                (out_sub / "log", real_a / "projects" / "sub_target"),
                (out_vault / "log", real_a / "projects" / "vault_target"),
            )
            for dst, src in links:
                if not src.is_symlink():
                    os.symlink(str(dst), str(src))
            self.issue(1, age=30, cls="B", labels=["latent"])

        # (a)-(b) R10 fence holds via symlinked ancestor and vault/../projects traversal
        fenced_cases = (
            ("mylog", str(link_a) + "/proj[1]/projects/../vault/*"),
            ("mylog", str(real_a) + "/proj[1]/vault/../projects/../vault/*"),
            ("client-a/secret", str(link_a) + "/proj[1]/projects/link_secret"),
            ("vault[2]/log", str(link_a) + "/proj[1]/projects/link_v2"),
            ("same_proj", str(real_a) + "/proj[1]/projects"),
            ("same_proj", str(link_a) + "/proj[1]/projects"),
        )
        for logkey, entry in fenced_cases:
            with self.subTest(fenced=True, logkey=logkey, entry=entry):
                seed_tree()
                with patch.object(ops.common, "PROJECTS", bproj):
                    self.repos = {"demo": {"github": "ex/demo"}, logkey: {"github": "ex/log"}}
                    self.scopes = {"qz-priv": {"confidential": True, "repos": [entry]}}
                    self.reads = []
                    counts, rows = self.run_at(20, code=0)
                    self.assertEqual((counts, rows, self.reads), ({}, [], []))
                    self.assertIn("confidential", self.summary)
                    code, said = self.undo(20.1)
                    self.assertEqual((code, self.reads), (0, []), said)

        # (c), (e), and bracketed link_out/../* must not falsely fence open logbooks
        open_cases = (
            ("open_log", str(link_a) + "/proj[1]/projects/client-a/other"),
            ("vault2/log", str(link_a) + "/proj[1]/projects/link_v2"),
            ("open_proj1", str(real_a) + "/proj[1]/projects"),
            ("open_proj1", str(real_a) + "/proj[1]/projects/"),
            ("open_proj1", str(link_a) + "/proj[1]/projects"),
            ("plain_open", str(link_a) + "/proj[1]/projects/link_out/../*"),
        )
        for logkey, entry in open_cases:
            with self.subTest(fenced=False, logkey=logkey, entry=entry):
                seed_tree()
                with patch.object(ops.common, "PROJECTS", bproj):
                    self.repos = {"demo": {"github": "ex/demo"}, logkey: {"github": "ex/log"}}
                    self.scopes = {"qz-priv": {"confidential": True, "repos": [entry]}}
                    self.run_at(20, code=0)
                    self.assertEqual(self.state(1)[0], "closed")
                    code, said = self.undo(20.1)
                    self.assertEqual((code, self.state(1)[0]), (0, "open"), said)

        # (d) Non-bracketed PROJECTS via symlinked ancestor must not leak external tail matches
        plain_proj = real_a / "projects"
        for logkey, entry, fenced in (
            ("sub/log", str(link_a) + "/projects/link_dir/../*", False),
            ("outside_vault/log", str(link_a) + "/projects/link_vault/*", False),
            ("sub_target", str(link_a) + "/projects/link_dir/../*", True),
            ("vault_target", str(link_a) + "/projects/link_vault/*", True),
        ):
            with self.subTest(case="non_bracketed_link_ancestor", logkey=logkey, entry=entry, fenced=fenced):
                seed_tree()
                with patch.object(ops.common, "PROJECTS", plain_proj):
                    self.repos = {"demo": {"github": "ex/demo"}, logkey: {"github": "ex/log"}}
                    self.scopes = {"qz-priv": {"confidential": True, "repos": [entry]}}
                    self.reads = []
                    counts, rows = self.run_at(20, code=0)
                    if fenced:
                        self.assertEqual((counts, rows, self.reads), ({}, [], []))
                        self.assertIn("confidential", self.summary)
                        code, said = self.undo(20.1)
                        self.assertEqual((code, self.reads), (0, []), said)
                    else:
                        self.assertEqual(self.state(1)[0], "closed")
                        code, said = self.undo(20.1)
                        self.assertEqual((code, self.state(1)[0]), (0, "open"), said)

    def test_case_variant_raw_prefix_dotdot_past_symlink_on_case_sensitive_fs(self):
        real_lstat, real_stat, real_readlink = os.lstat, os.stat, os.readlink

        class _Redirect:
            def __init__(self, fn, src, dst):
                self.fn, self.src, self.dst = fn, src, dst

            def __call__(self, path, *a, **kw):
                sp = os.fsdecode(path)
                if sp == self.src or sp.startswith(self.src + "/"):
                    if self.dst is None:
                        raise FileNotFoundError(2, "No such file or directory", sp)
                    path = self.dst + sp[len(self.src):]
                return self.fn(path, *a, **kw)

        # (a) Nonexistent lowercase raw_pre `<root>/projects` while PROJECTS is `<root>/Projects`
        for logkey, tail, fenced in (
            ("open_log", "link_dir/../*", False),
            ("secret/log", "link_dir/../*", False),
            ("open_log", "link_dir/../open_log", False),
            ("target_log", "link_dir/../*", True),
        ):
            with self.subTest(mode="absent_raw_pre", logkey=logkey, tail=tail):
                self.setUp()
                real_root = Path(os.path.realpath(str(self.root)))
                cs_root = real_root / "cs_a"
                proj = cs_root / "Projects"
                out_sub = real_root / "outside" / "sub"
                out_dir = out_sub / "dir"
                (out_sub / "target_log").mkdir(parents=True, exist_ok=True)
                out_dir.mkdir(parents=True, exist_ok=True)
                proj.mkdir(parents=True, exist_ok=True)
                os.symlink(str(out_dir), str(proj / "link_dir"))
                os.symlink(str(out_sub / "target_log"), str(proj / "target_log"))
                self.issue(1, age=30, cls="B", labels=["latent"])
                bad_pre = str(cs_root / "projects")
                with patch.object(ops.common, "PROJECTS", proj), \
                        patch.object(os, "lstat", _Redirect(real_lstat, bad_pre, None)), \
                        patch.object(os, "stat", _Redirect(real_stat, bad_pre, None)):
                    self.repos = {"demo": {"github": "ex/demo"}, logkey: {"github": "ex/log"}}
                    self.scopes = {"qz-priv": {"confidential": True, "repos": [bad_pre + "/" + tail]}}
                    self.reads = []
                    counts, rows = self.run_at(20, code=0)
                    if fenced:
                        self.assertEqual((counts, rows, self.reads), ({}, [], []))
                        self.assertIn("confidential", self.summary)
                        code, said = self.undo(20.1)
                        self.assertEqual((code, self.reads), (0, []), said)
                    else:
                        self.assertEqual(self.state(1)[0], "closed")
                        code, said = self.undo(20.1)
                        self.assertEqual((code, self.state(1)[0]), (0, "open"), said)

        # (b) Distinct existing `<root>/projects` holding `link_dir` while `<root>/Projects` lacks `link_dir`
        for logkey, fenced in (("open_log", False), ("target_log", True)):
            with self.subTest(mode="distinct_raw_pre", logkey=logkey):
                self.setUp()
                real_root = Path(os.path.realpath(str(self.root)))
                cs_root = real_root / "cs_b"
                proj = cs_root / "Projects"
                distinct = cs_root / "distinct_projects"
                out_sub = real_root / "outside" / "sub"
                out_dir = out_sub / "dir"
                (out_sub / "target_log").mkdir(parents=True, exist_ok=True)
                out_dir.mkdir(parents=True, exist_ok=True)
                proj.mkdir(parents=True, exist_ok=True)
                distinct.mkdir(parents=True, exist_ok=True)
                os.symlink(str(out_dir), str(distinct / "link_dir"))
                os.symlink(str(out_sub / "target_log"), str(proj / "target_log"))
                self.issue(1, age=30, cls="B", labels=["latent"])
                low_pre = str(cs_root / "projects")
                with patch.object(ops.common, "PROJECTS", proj), \
                        patch.object(os, "lstat", _Redirect(real_lstat, low_pre, str(distinct))), \
                        patch.object(os, "stat", _Redirect(real_stat, low_pre, str(distinct))), \
                        patch.object(os, "readlink", _Redirect(real_readlink, low_pre, str(distinct))):
                    self.repos = {"demo": {"github": "ex/demo"}, logkey: {"github": "ex/log"}}
                    self.scopes = {"qz-priv": {"confidential": True, "repos": [low_pre + "/link_dir/../*"]}}
                    self.reads = []
                    counts, rows = self.run_at(20, code=0)
                    if fenced:
                        self.assertEqual((counts, rows, self.reads), ({}, [], []))
                        self.assertIn("confidential", self.summary)
                        code, said = self.undo(20.1)
                        self.assertEqual((code, self.reads), (0, []), said)
                    else:
                        self.assertEqual(self.state(1)[0], "closed")
                        code, said = self.undo(20.1)
                        self.assertEqual((code, self.state(1)[0]), (0, "open"), said)

    def test_external_symlink_scope_entries_do_not_tail_match_open_logbooks(self):
        real_root = Path(os.path.realpath(str(self.root)))
        proj = real_root / "projects"
        vault_ops = real_root / "vault" / "ops"
        client_leaf = real_root / "client_link_leaf"
        client_dir = real_root / "client_link_dir"
        client_sub = real_root / "client_link_sub"

        def seed():
            self.setUp()
            for d in (proj, vault_ops / "log", vault_ops / "dir"):
                d.mkdir(parents=True, exist_ok=True)
            for dst, src in (
                (vault_ops / "log", client_leaf),
                (vault_ops, client_dir),
                (vault_ops / "dir", client_sub),
                (vault_ops / "log", proj / "target_log"),
                (vault_ops, proj / "target_ops"),
            ):
                if not src.is_symlink():
                    os.symlink(str(dst), str(src))
            self.issue(1, age=30, cls="B", labels=["latent"])

        open_cases = (
            ("ops/log", "ex/log", str(client_leaf)),
            ("ops/log", "ex/log", str(client_dir) + "/*"),
            ("ops/log", "ex/log", str(client_leaf) + "/../*"),
            ("ops/log", "ex/log", str(client_sub) + "/../*"),
            ("ops", "ex/ops", str(client_leaf) + "/.."),
        )
        for logkey, slug, entry in open_cases:
            with self.subTest(fenced=False, logkey=logkey, entry=entry):
                seed()
                self.logbook = slug
                with patch.object(ops.common, "PROJECTS", proj):
                    self.repos = {"demo": {"github": "ex/demo"}, logkey: {"github": slug}}
                    self.scopes = {"qz-priv": {"confidential": True, "repos": [entry]}}
                    self.run_at(20, code=0)
                    self.assertEqual(self.state(1)[0], "closed")
                    code, said = self.undo(20.1)
                    self.assertEqual((code, self.state(1)[0]), (0, "open"), said)

        # Controls: local logbooks actually targeting the resolved external paths ARE fenced,
        # and cross-host dotdot paths with no local symlink still tail-match.
        fenced_cases = (
            ("target_log", "ex/log", str(client_leaf)),
            ("target_log", "ex/log", str(client_dir) + "/*"),
            ("target_log", "ex/log", str(client_sub) + "/../*"),
            ("target_ops", "ex/log", str(client_leaf) + "/.."),
            ("org/log", "ex/log", "/opt/qxci-other/projects/client-a/../org/*"),
        )
        for logkey, slug, entry in fenced_cases:
            with self.subTest(fenced=True, logkey=logkey, entry=entry):
                seed()
                self.logbook = slug
                with patch.object(ops.common, "PROJECTS", proj):
                    self.repos = {"demo": {"github": "ex/demo"}, logkey: {"github": slug}}
                    self.scopes = {"qz-priv": {"confidential": True, "repos": [entry]}}
                    self.reads = []
                    counts, rows = self.run_at(20, code=0)
                    self.assertEqual((counts, rows, self.reads), ({}, [], []))
                    self.assertIn("confidential", self.summary)
                    code, said = self.undo(20.1)
                    self.assertEqual((code, self.reads), (0, []), said)

    def test_open_logbook_paths_do_not_match_unrelated_relative_globs(self):
        real_root = Path(os.path.realpath(str(self.root)))
        # (1) Symlinked PROJECTS -> <tmp>/Data/projects
        for entry in ("*/projects/*", "*/*/*"):
            with self.subTest(case="symlinked_projects", entry=entry):
                self.setUp()
                real_proj = real_root / "Data" / "projects"
                link_proj = real_root / "projects"
                real_proj.mkdir(parents=True, exist_ok=True)
                os.symlink(str(real_proj), str(link_proj))
                self.issue(1, age=30, cls="B", labels=["latent"])
                with patch.object(ops.common, "PROJECTS", link_proj):
                    self.repos = {"demo": {"github": "ex/demo"}, "log": {"github": "ex/log"}}
                    self.scopes = {"qz-priv": {"confidential": True, "repos": [entry]}}
                    self.run_at(20, code=0)
                    self.assertEqual(self.state(1)[0], "closed")
                    code, said = self.undo(20.1)
                    self.assertEqual((code, self.state(1)[0]), (0, "open"), said)
        # (2) Mixed-case PROJECTS with absolute alias under PROJECTS
        self.setUp()
        mc_proj = real_root / "Work" / "Qxci" / "projects"
        mc_proj.mkdir(parents=True, exist_ok=True)
        self.issue(1, age=30, cls="B", labels=["latent"])
        with patch.object(ops.common, "PROJECTS", mc_proj):
            self.repos = {"demo": {"github": "ex/demo"}, str(mc_proj / "log"): {"github": "ex/log"}}
            self.scopes = {"qz-priv": {"confidential": True, "repos": ["*/projects/*"]}}
            self.run_at(20, code=0)
            self.assertEqual(self.state(1)[0], "closed")
            code, said = self.undo(20.1)
            self.assertEqual((code, self.state(1)[0]), (0, "open"), said)
        # (3) PROJECTS under a symlinked ancestor (like macOS /var -> /private/var)
        self.setUp()
        real_var = real_root / "real_var"
        link_var = real_root / "link_var"
        (real_var / "T" / "plain_proj").mkdir(parents=True, exist_ok=True)
        os.symlink(str(real_var), str(link_var))
        self.issue(1, age=30, cls="B", labels=["latent"])
        with patch.object(ops.common, "PROJECTS", link_var / "T" / "plain_proj"):
            self.repos = {"demo": {"github": "ex/demo"}, "log": {"github": "ex/log"}}
            self.scopes = {"qz-priv": {"confidential": True, "repos": ["*/*/*"]}}
            self.run_at(20, code=0)
            self.assertEqual(self.state(1)[0], "closed")
            code, said = self.undo(20.1)
            self.assertEqual((code, self.state(1)[0]), (0, "open"), said)
        # (4) Open logbook symlinked outside PROJECTS must not match relative globs or target basename
        for entry, fenced in (("*/open_team/*", False), ("other_name", False), (str(real_root / "srv" / "open_team" / "*"), True)):
            with self.subTest(case="external_logbook_symlink", entry=entry):
                self.setUp()
                proj = real_root / "plain_projects"
                ext = real_root / "srv" / "open_team" / "other_name"
                proj.mkdir(parents=True, exist_ok=True)
                ext.mkdir(parents=True, exist_ok=True)
                os.symlink(str(ext), str(proj / "log"))
                self.issue(1, age=30, cls="B", labels=["latent"])
                with patch.object(ops.common, "PROJECTS", proj):
                    self.repos = {"demo": {"github": "ex/demo"}, "log": {"github": "ex/log"}}
                    self.scopes = {"qz-priv": {"confidential": True, "repos": [entry]}}
                    self.reads = []
                    counts, rows = self.run_at(20, code=0)
                    if fenced:
                        self.assertEqual((counts, rows, self.reads), ({}, [], []))
                        self.assertIn("confidential", self.summary)
                        code, said = self.undo(20.1)
                        self.assertEqual((code, self.reads), (0, []), said)
                    else:
                        self.assertEqual(self.state(1)[0], "closed")
                        code, said = self.undo(20.1)
                        self.assertEqual((code, self.state(1)[0]), (0, "open"), said)

    def test_close_not_planned_cleans_up_rejected_closed_readback(self):
        # (a) PRUNED with concurrent `fixed` or `expired` label landing between `last` and `back`
        for race_label in (B.FIXED, B.EXPIRED):
            with self.subTest(case="concurrent_label", race_label=race_label):
                self.setUp()
                self.issue(1, age=30, cls="B", labels=["latent"])
                self.now = T0 + 20 * DAY
                real_write = self.write

                def race_write(method, path, body):
                    res = real_write(method, path, body)
                    if method == "PATCH" and path == "repos/ex/log/issues/1":
                        self.issues[1]["labels"].append({"name": race_label})
                    return res

                with patch.object(ops, "gh_write", race_write):
                    p, _, _ = B.plan(ops, self.now, True)
                    p.act(p.open[0], B.PRUNED, lambda b=p.open[0]: p.alone(
                        b, lambda: p.close_not_planned(b, B.PRUNED, lambda _c: None, B.prune_comment(ops, "proof", self.now))))
                self.assertEqual(self.state(1)[0], "closed")
                self.assertIn(B.PRUNED, self.state(1)[1])
                self.assertIn(race_label, self.state(1)[1])
                saved = B.load_state(ops.OPS, "ex/log")
                self.assertEqual((saved[B.PRUNED], saved["owed"]), ({"1": self.now}, {}))
                self.assertEqual(len(self.comments[1]), 1)
                self.assertIn("ops-bound: pruned", self.comments[1][0]["body"])
                counts, _ = self.run_at(20.1, write=False, code=0)
                self.assertEqual(counts["demo"]["pruned"], 0)
                counts, _ = self.run_at(20.1)
                self.assertEqual(counts["demo"]["pruned"], 0)
                self.assertIn(race_label, self.state(1)[1])
                self.assertEqual(len(self.comments[1]), 1)
                code, said = self.undo(20.1)
                self.assertEqual((code, self.state(1)[0]), (0, "open"), said)
        # (b) PATCH raises HTTP 422 while a person closes #1 as `completed`
        for kind in (B.EXPIRED, B.PRUNED):
            with self.subTest(case="patch_422_person_completed", kind=kind):
                self.setUp()
                self.issue(1, age=30, cls="B", labels=["latent"])
                self.now = T0 + 20 * DAY
                st0 = B.load_state(ops.OPS, "ex/log")
                st0["owed"]["1"] = "prior owed"
                B.save_state(ops, st0)
                real_write = self.write

                def fail_patch(method, path, body):
                    if method == "PATCH" and path == "repos/ex/log/issues/1":
                        self.issues[1].update(state="closed", state_reason="completed", closed_at=iso(self.now))
                        raise ops.Refused("HTTP 422", status=422)
                    return real_write(method, path, body)

                with patch.object(ops, "gh_write", fail_patch):
                    p, _, _ = B.plan(ops, self.now, True)
                    p.act(p.open[0], kind, lambda b=p.open[0]: p.alone(
                        b, lambda: p.close_not_planned(b, kind, lambda _c: None, B.prune_comment(ops, "proof", self.now))))
                self.assertEqual(self.state(1)[0], "closed")
                self.assertNotIn(kind, self.state(1)[1])
                saved = B.load_state(ops.OPS, "ex/log")
                self.assertEqual((saved[kind], saved["owed"].get("1")), ({}, "prior owed"))

    def test_glob_or_bracketed_dir_before_dotdot_under_projects_fences_logbook(self):
        real_root = Path(os.path.realpath(str(self.root)))
        proj = real_root / "projects"
        # (a) Real bracketed directory `<PROJECTS>/vault[1]` and glob `client-*` before `..`
        entries = (
            str(proj) + "/vault[1]/../secret",
            str(proj) + "/vault[1]/../*",
            str(proj) + "/client-*/../secret",
            "vault[1]/../secret",
            "vault[1]/../*",
        )
        for entry in entries:
            with self.subTest(mode="real_dir", entry=entry):
                self.setUp()
                (proj / "vault[1]").mkdir(parents=True, exist_ok=True)
                (proj / "secret").mkdir(parents=True, exist_ok=True)
                self.logbook = "ex/secret"
                self.issue(1, age=30, cls="B", labels=["latent"])
                with patch.object(ops.common, "PROJECTS", proj):
                    self.repos = {"demo": {"github": "ex/demo"}, "secret": {"github": "ex/secret"}}
                    self.scopes = {"qz-priv": {"confidential": True, "repos": [entry]}}
                    self.reads = []
                    counts, rows = self.run_at(20, code=0)
                    self.assertEqual((counts, rows, self.reads), ({}, [], []))
                    self.assertIn("confidential", self.summary)
                    code, said = self.undo(20.1)
                    self.assertEqual((code, self.reads), (0, []), said)
        # (b) Symlink `<PROJECTS>/vault[1] -> <outside>/sub/dir` must not collapse onto `<PROJECTS>`
        for entry in (str(proj) + "/vault[1]/../secret", str(proj) + "/vault[1]/../*", "vault[1]/../secret", "vault[1]/../*"):
            for logkey, fenced in (("secret", False), ("mylog", True)):
                with self.subTest(mode="symlink_bracketed_dir", entry=entry, logkey=logkey):
                    self.setUp()
                    out_sub = real_root / "outside" / "sub"
                    (out_sub / "dir").mkdir(parents=True, exist_ok=True)
                    (out_sub / "secret").mkdir(parents=True, exist_ok=True)
                    (proj / "secret").mkdir(parents=True, exist_ok=True)
                    os.symlink(str(out_sub / "dir"), str(proj / "vault[1]"))
                    os.symlink(str(out_sub / "secret"), str(proj / "mylog"))
                    self.logbook = "ex/secret"
                    self.issue(1, age=30, cls="B", labels=["latent"])
                    with patch.object(ops.common, "PROJECTS", proj):
                        self.repos = {"demo": {"github": "ex/demo"}, logkey: {"github": "ex/secret"}}
                        self.scopes = {"qz-priv": {"confidential": True, "repos": [entry]}}
                        self.reads = []
                        counts, rows = self.run_at(20, code=0)
                        if fenced:
                            self.assertEqual((counts, rows, self.reads), ({}, [], []))
                            self.assertIn("confidential", self.summary)
                            code, said = self.undo(20.1)
                            self.assertEqual((code, self.reads), (0, []), said)
                        else:
                            self.assertEqual(self.state(1)[0], "closed")
                            code, said = self.undo(20.1)
                            self.assertEqual((code, self.state(1)[0]), (0, "open"), said)

    def test_nested_logbook_does_not_resolve_its_basename_as_a_local_alias(self):
        proj = self.root / "projects"
        (proj / "priv_other").mkdir(parents=True)
        (proj / "open_team" / "log").mkdir(parents=True)
        (proj / "log").symlink_to(proj / "priv_other")
        self.repos = {"demo": {"github": "ex/demo"}, "open_team/log": {"github": "ex/log"}}
        self.scopes = {"qz-priv": {"confidential": True, "repos": ["priv_other"]}}
        self.issue(1, age=30, cls="B", labels=["latent"])
        with patch.object(common, "PROJECTS", proj):
            self.assertFalse(common.confidential_takes(self._reg()[0], "open_team/log", proj))
            self.assertFalse(B.logbook_confidential(ops, self.logbook, "open_team/log", self._reg()[0]))
            self.run_at(20)
            self.assertTrue(self.reads)
            self.assertEqual(self.state(1)[0], "closed")
            self.assertEqual((self.undo(20.1)[0], self.state(1)[0]), (0, "open"))

    def test_relative_glob_parent_is_not_folded_into_a_projects_wildcard(self):
        proj = self.root / "projects"
        proj.mkdir(parents=True)
        self.issue(1, age=30, cls="B", labels=["latent"])
        with patch.object(common, "PROJECTS", proj):
            for entry in ("client-*/../*", "client-*/../log"):
                with self.subTest(entry=entry):
                    self.scopes = {"qz-priv": {"confidential": True, "repos": [entry]}}
                    self.assertFalse(common.confidential_takes(self._reg()[0], "log", proj))
                    self.assertFalse(B.logbook_confidential(ops, self.logbook, "log", self._reg()[0]))
            self.run_at(20)
            self.assertEqual(self.state(1)[0], "closed")
            self.assertEqual((self.undo(20.1)[0], self.state(1)[0]), (0, "open"))

    def test_missing_close_label_restores_prior_debt_and_stamp_for_both_kinds(self):
        for kind in (B.PRUNED, B.EXPIRED):
            with self.subTest(kind=kind):
                self.setUp()
                self.issue(1, age=30, cls="B", labels=["latent"])
                prior = "Moved to `latent`: old debt.\n\n" + B.MARK % ("moved", iso(T0))
                st = B.load_state(ops, self.logbook)
                st[kind]["1"], st["owed"]["1"] = T0 - DAY, prior
                B.save_state(ops, st)
                real = self.write

                def lose_label(method, path, body):
                    real(method, path, body)
                    if method == "PATCH" and body.get("state") == "closed":
                        self.issues[1]["labels"] = [x for x in self.issues[1]["labels"] if x["name"] != kind]

                with patch.object(ops, "gh_write", lose_label):
                    self.close_via_writer(1, kind)
                saved = B.load_state(ops, self.logbook)
                self.assertEqual((saved[kind].get("1"), saved["owed"].get("1")), (T0 - DAY, prior))
                self.assertEqual(self.state(1), ("closed", ["bug", "latent"]))
                if kind == B.EXPIRED:
                    self.assertIn("ops-bound: expired", self.comments[1][0]["body"])
                else:
                    self.assertNotIn(1, self.comments)

    def test_reopened_prune_completed_by_a_proven_fix_gets_its_fixed_label(self):
        self.issue(1, age=30, cls="B", labels=["latent"])
        self.close_via_writer(1, B.PRUNED)
        self.now = T0 + 20 * DAY + 600
        self.write("PATCH", "repos/ex/log/issues/1", {"state": "open"})
        self.now = T0 + 21 * DAY
        self.fixed(1, days=0)
        self.issues[1]["labels"].append({"name": B.PRUNED})
        counts, rows = self.run_at(21.1)
        self.assertEqual((counts["demo"]["fixed"], counts["demo"]["pruned"]), (1, 0))
        self.assertIn(B.FIXED, self.state(1)[1])
        self.assertIn(B.FIXED, [row["event"] for row in rows])
        self.run_at(21.2)
        self.assertIn(B.FIXED, self.state(1)[1])

    def test_local_worktree_scope_fences_parent_logbooks_before_bound_and_undo_reads(self):
        for shape in ("primary", "traverse", "consume", "alias"):
            for registered in (True, False) if shape != "alias" else (True,):
                for topic in ("topic", "*"):
                    with self.subTest(shape=shape, registered=registered, topic=topic):
                        self.setUp()
                        proj = self.root / "projects"
                        (proj / "log").mkdir(parents=True)
                        tree = str(proj / "log" / ".claude" / "worktrees")
                        key = "secret" if shape == "traverse" else "log"
                        entry = tree + "/" + topic
                        if shape == "traverse":
                            entry += "/../../../../" + ("secret" if topic == "topic" else "secr*")
                        elif shape == "consume":
                            entry = str(proj / "other" / ".claude" / "worktrees") + "/../../../" + (
                                "log" if topic == "topic" else "lo*")
                        self.repos.pop("log")
                        logkey = tree + "/topic" if shape == "alias" else key
                        self.logbook = "ex/" + key
                        if registered:
                            self.repos[logkey] = {"github": self.logbook}
                        self.issue(1, age=30, cls="B", labels=["latent"])
                        self.scopes = {"qz-priv": {"confidential": True, "repos": [entry]}}
                        with patch.object(common, "PROJECTS", proj), patch.object(ops, "place_of", _REAL_PLACE_OF), \
                                patch.object(ops, "repo_fenced", _REAL_REPO_FENCED):
                            self.assertTrue(common.confidential_takes(self._reg()[0], logkey, proj))
                            for caller in ("bound", "undo"):
                                with self.subTest(caller=caller):
                                    self.reads, self.writes = [], []
                                    if caller == "bound":
                                        self.now = T0 + 20 * DAY
                                        counts, rows, said, code = B.bound(ops, self.now)
                                        self.assertEqual((counts, rows), ([], []))
                                    else:
                                        code, said = self.undo(20.1)
                                    self.assertIn(code, (0, 3), said)
                                    self.assertEqual((self.reads, self.writes), ([], []))
                                    self.assertRegex(said, "confidential|the logbook is fenced here")
                                    self.assertEqual(self.state(1)[0], "open")

    def test_in_projects_symlink_keys_fence_foreign_scopes_before_issue_reads(self):
        for absolute in (False, True):
            for pattern in ("bin", "bi*"):
                with self.subTest(absolute=absolute, pattern=pattern):
                    self.setUp()
                    proj = self.root / "projects"
                    (proj / "bin").mkdir(parents=True)
                    (proj / "bin" / "X11").symlink_to(proj / "bin", target_is_directory=True)
                    key = str(proj / "bin" / "X11") if absolute else "bin/X11"
                    self.logbook = "ex/audit"
                    self.repos = {key: {"github": self.logbook}}
                    self.scopes = {"qz-priv": {"confidential": True, "repos": [
                        str(self.root / "foreign" / "projects" / pattern)]}}
                    self.issue(1, repo=None)
                    with patch.object(common, "PROJECTS", proj), patch.object(ops, "place_of", _REAL_PLACE_OF), \
                            patch.object(ops, "repo_fenced", _REAL_REPO_FENCED):
                        reg = self._reg()[0]
                        self.assertTrue(common.confidential_takes(reg, "bin", proj))
                        self.assertEqual(ops.place_of(key, reg), "ok")
                        self.assertIsNone(ops.repo_fenced(key, reg, "server"))
                        for caller in ("bound", "undo"):
                            with self.subTest(caller=caller):
                                self.reads, self.writes = [], []
                                if caller == "bound":
                                    counts, rows, said, code = B.bound(ops, self.now)
                                    self.assertEqual((counts, rows), ([], []))
                                else:
                                    code, said = self.undo(20.1)
                                self.assertEqual(code, 0, said)
                                self.assertEqual((self.reads, self.writes), ([], []))
                                self.assertIn("confidential", said)

    def test_expiry_without_label_still_delivers_its_comment(self):
        self.issue(1, age=30, cls="B", labels=["latent"])
        real = self.write

        def lose_label(method, path, body):
            real(method, path, body)
            if method == "PATCH" and body.get("state") == "closed":
                self.issues[1]["labels"] = [x for x in self.issues[1]["labels"] if x["name"] != B.EXPIRED]

        with patch.object(ops, "gh_write", lose_label):
            p = self.close_via_writer(1, B.EXPIRED)
        self.assertEqual((p.rows[-1]["event"], self.state(1)), (B.EXPIRED, ("closed", ["bug", "latent"])))
        self.assertIn("ops-bound: expired", self.comments[1][0]["body"])
        self.assertEqual(B.load_state(ops, self.logbook)["owed"], {})

    def test_expiry_without_label_still_delivers_its_comment_after_a_failed_post(self):
        self.issue(1, age=30, cls="B", labels=["latent"])
        real = self.write

        def lose_label(method, path, body):
            real(method, path, body)
            if method == "PATCH" and body.get("state") == "closed":
                self.issues[1]["labels"] = [x for x in self.issues[1]["labels"] if x["name"] != B.EXPIRED]

        self.refuse_write = "comments$"
        with patch.object(ops, "gh_write", lose_label):
            self.close_via_writer(1, B.EXPIRED)
        self.assertIn("1", B.load_state(ops, self.logbook)["owed"])
        self.refuse_write = None
        self.run_at(21.1)
        self.assertIn("ops-bound: expired", self.comments[1][0]["body"])
        self.assertEqual(B.load_state(ops, self.logbook)["owed"], {})

    def test_plan_refuses_missing_registry_when_overlay_or_env_requires_it(self):
        for mode in ("overlay_installed", "claude_repos_json"):
            with self.subTest(mode=mode):
                self.setUp()
                self.logbook = "ex/secret-log"
                self.recurring_issue(10, labels=[B.EXPIRED, B.PRUNED], age=10)
                if mode == "overlay_installed":
                    (self.conf / "regatta").mkdir(parents=True, exist_ok=True)
                    (self.conf / "regatta" / "overlay").write_text("1\n", encoding="utf-8")
                    (self.conf / "regatta" / "guarded").write_text("", encoding="utf-8")
                env_patch = {"CLAUDE_REPOS_JSON": str(self.root / "missing-repos.json")} if mode == "claude_repos_json" else {}
                with patch.object(ops.common, "read_registry", _REAL_READ_REGISTRY), \
                        patch.dict(os.environ, env_patch, clear=False):
                    if mode == "overlay_installed":
                        os.environ.pop("CLAUDE_REPOS_JSON", None)
                    self.reads, self.writes = [], []
                    self.run_at(20, code=3)
                    self.assertEqual((self.reads, self.writes), ([], []))
                    self.assertIn(B.EXPIRED, self.state(10)[1])
                    self.assertIn(B.PRUNED, self.state(10)[1])
                    # Closed repo-less recurring bug must not be reopened either
                    at = T0 + 19 * DAY
                    self.issues[10].update(state="closed", state_reason="not_planned", closed_at=iso(at))
                    self.say(10, B.prune_comment(ops, "proof", at), at=at)
                    self.reads, self.writes = [], []
                    code, said = self.undo(18)
                    self.assertEqual((code, self.reads, self.writes, self.state(10)[0]), (3, [], [], "closed"), said)

    # ---- S2: a recurring bug whose S13 key was quiet for seven days

    TITLE, SUBJ = "stall on demo: Night run · S1 run gone", "night run"

    def recurring(self, n=1, age=20, bound=True, **ent):
        """Recurring bug N of class S1 and its entry in S13's table; the key."""
        cls, subj, sha = ops.ops_s13.issue_classes.recur_key(self.TITLE)
        self.recurring_issue(n, age=age, repo=ent.pop("repo", None), labels=ent.pop("labels", ()))
        i = self.issues[n]
        i["body"] = i["body"].split("Recurring ")[0] + ops.ops_s13._recur_body(cls["id"], cls["census_class"], subj, [])
        entry = {"class_id": cls["id"], "openings": [{"ts": T0 - 20 * DAY}]}
        if bound:
            entry["bug"] = {"repo": "EX/log", "number": n, "opened_at": T0 - 20 * DAY}
        self.table(dict(getattr(self, "keys", {}), **{sha: dict(entry, **ent)}))
        return sha

    def intake(self, **log):
        self.logs.mkdir(parents=True, exist_ok=True)
        (self.logs / "intake-state.json").write_text(json.dumps({"repos": {"log": dict({"since": iso(T0)}, **log)}}))

    def table(self, keys):
        self.keys = keys
        self.intake()
        (self.logs / "ops-recur.json").write_text(json.dumps({"keys": keys}))

    def opening(self, ts, title=None, name="ops-recur-pending.jsonl"):
        self.logs.mkdir(parents=True, exist_ok=True)
        with (self.logs / name).open("a") as f:
            f.write(json.dumps({"ts": ts, "issue": {"title": title or self.TITLE, "labels": []}}) + "\n")

    def prunes(self, day, code=0, write=True):
        """The rows of a pass on DAY that speak of a prune."""
        rows = self.run_at(day, code=code, write=write)[1]
        return [(r["number"], r["event"]) for r in rows if B.PRUNED in (r["event"], r.get("what")) or "recurring" in str(r.get("what"))]

    def test_quiet_key_closes_at_seven_days_exactly_with_its_proof_and_no_model(self):
        sha = self.recurring()
        with patch.object(ops.subprocess, "run", side_effect=AssertionError("a model or a clone was asked")):
            self.assertEqual(self.prunes(7 - 1 / DAY), [])
            self.assertEqual(self.prunes(7, write=False), [(1, "would")])
            self.assertEqual((self.state(1)[0], self.prunes(7)), ("open", [(1, "pruned")]))
        self.assertEqual(self.state(1), ("closed", ["bug", "pruned", "recurring"]))
        said = self.comments[1][-1]["body"]
        self.assertTrue(said.startswith(B.PRUNE_HEAD + "recurring `S1`, key `%s`" % sha), said)
        self.assertIn("Its latest activity was %s and its seven days run from %s, no later than the cutoff %s," % (
            iso(T0 - 20 * DAY), iso(T0), iso(T0)), said)   # the arming starts the clock and is no activity
        self.assertIn(iso(T0 + 7 * DAY), said)
        if DAY_FIXED.exists():
            df = common.load_source("day_fixed_for_recur", str(DAY_FIXED))
            self.assertTrue(df.proof_of(said, df.AFTER_CLOSE[1:]))
        self.table({})   # rolled over: the state still says what it was judged on
        self.assertEqual(self.prunes(8), [])
        proof = B.load_state(ops.OPS, "ex/log")["proof"]["1"]
        self.assertEqual((proof["key"], proof["last"], proof["at"]), (sha, T0, T0 + 7 * DAY))
        self.assertEqual((proof["dates"]["openings"], proof["dates"]["armed"]), ([T0 - 20 * DAY], [T0]))

    def test_either_arm_missing_writes_nothing(self):
        self.recurring()
        self.arm = False
        rows = self.run_at(8, write=False)[1]
        self.assertEqual([(r["number"], r["event"], r.get("what"), r.get("why")) for r in rows if r.get("what") == B.PRUNED],
                         [(1, "would", B.PRUNED, None)])
        self.arm, self.armed_at = True, None
        old_title = self.TITLE
        self.TITLE = "stall on demo: Day run · S1 run gone"
        self.recurring(n=2, age=3, openings=[{"ts": T0 - 3 * DAY}])
        self.TITLE = old_title
        counts, rows = self.run_at(0, write=False)
        want = [(1, "would", B.PRUNED, "seven days start at the arming")]
        self.assertEqual([(r["number"], r["event"], r.get("what"), r.get("why")) for r in rows if r.get("what") == B.PRUNED], want)
        buf = io.StringIO()
        with patch.object(sys, "stdout", buf):
            B.say(counts, rows, "1 would", 0, every=True)
        self.assertIn("ops bound: #1 would pruned: seven days start at the arming\n", buf.getvalue())
        self.assertEqual((self.prunes(0), self.prunes(1), self.writes), ([(1, "would")], [], []))   # hourly tells once, writes nothing
        self.arm = False
        self.assertEqual([(r["number"], r["event"], r.get("why")) for r in self.run_at(0, write=False)[1] if r.get("what") == B.PRUNED],
                         [(1, "would", "seven days start at the arming")])
        self.arm, self.armed_at = True, T0 + 30 * DAY
        self.assertEqual((self.prunes(36.9), self.prunes(37)), ([], [(1, "pruned"), (2, "pruned")]))

    def test_every_later_activity_restarts_the_seven_days(self):
        at = T0 + 2 * DAY
        said = []   # S13's own words, from its own writer
        ask = SimpleNamespace(gh_api=lambda *_: (200, {"state": "open"}, None), issue_comment=lambda r, n, note, op: (said.append(note) or 1, None))
        ops.ops_s13._flush_item(ops.OPS, {"bug": {"repo": "ex/log", "number": 1}}, "k", {"number": 7, "ts": at}, ask, at, [])
        for name, do in {
                "filing": lambda: self.recurring(age=-2),
                "opening": lambda: self.recurring(openings=[{"ts": at}, {"ts": T0}]),
                "bug opened": lambda: self.recurring(bug={"repo": "ex/log", "number": 1, "opened_at": at}),
                "queued": lambda: self.recurring(queue=[{"ts": at, "kind": "comment"}]),
                "pending": lambda: self.opening(at),
                "take": lambda: self.opening(at, name="ops-recur-pending.jsonl.take-5"),
                "seen again": lambda: self.seen(1, at),
                "occurred again": lambda: self.say(1, said[0], at),
                "a fix run's rider": lambda: B.save_state(ops.OPS, dict(B.load_state(ops.OPS, "ex/log"), rides={"1": at})),
                "reopened": lambda: self.events.update({1: [{"event": "reopened", "created_at": iso(at)}]})}.items():
            with self.subTest(name):
                self.setUp()
                self.recurring()
                do()
                self.assertNotIn((1, "pruned"), self.prunes(9 - 1 / DAY))
                self.assertEqual((self.state(1)[0], self.prunes(9)), ("open", [(1, "pruned")]))
        self.setUp()
        self.recurring()
        self.opening(at, title="stall on demo: day run · S1 run gone")   # another key's
        self.assertEqual(self.prunes(7), [(1, "pruned")])

    def outage(self, n, at, title=None, updated=None):
        """Outage issue N on the logbook, opened AT: GitHub has it, S13 not yet."""
        self.issues[n] = {"number": n, "id": n, "repository_url": "https://api.github.com/repos/ex/log", "title": title or self.TITLE,
                          "state": "open", "state_reason": None, "user": {"login": BOT}, "labels": [], "comments": 0, "closed_at": None,
                          "created_at": iso(at), "updated_at": iso(updated or at), "body": "It stands."}

    def test_outage_opened_after_the_intakes_read_keeps_the_bug_open(self):
        self.recurring()
        self.intake(since=iso(T0 + 8 * DAY - 900), edge=["7"])
        self.outage(7, T0 - 20 * DAY, updated=T0 + 8 * DAY - 900)   # the cursor's own issue, read by that intake
        self.outage(8, T0 + 8 * DAY - 600, title="stall on demo: day run · S1 run gone")   # another key's
        self.outage(9, T0 + 8 * DAY - 600)
        self.assertEqual((self.prunes(8), self.writes, self.state(1)[0]), ([(1, "left")], [], "open"))
        del self.issues[9]
        self.refuse = "state=all"
        self.assertEqual((self.prunes(8, code=3), self.writes), ([(1, "unread")], []))
        self.refuse = None
        self.assertEqual(self.prunes(8), [(1, "pruned")])

    def test_intake_that_restarted_starts_the_seven_days_anew(self):
        self.recurring()
        self.outage(7, T0 + 7 * DAY - 60)
        read = [[self.issues[7]], [], BOT]
        rows, first = ops.repo_rows("log", "ex/log", None, {}, *read, T0 + 7 * DAY)   # its state file was lost
        self.assertEqual(([r["event"] for r in rows], first["began"]), (["seen"], T0 + 7 * DAY))
        after = ops.repo_rows("log", "ex/log", None, first, *read, T0 + 8 * DAY)[1]
        self.assertEqual(after["began"], T0 + 7 * DAY)   # later passes carry it
        self.assertNotIn("began", ops.repo_rows("log", "ex/log", None, {"since": iso(T0)}, *read, T0 + 8 * DAY)[1])
        self.intake(**after)
        self.assertEqual((self.prunes(14 - 1 / DAY), self.prunes(14)), ([], [(1, "pruned")]))
        self.setUp()
        self.recurring()
        self.intake(began="soon")
        self.assertEqual(self.prunes(8, code=3), [(1, "unread")])

    def test_refused_close_keeps_no_proof_and_an_uncertain_one_does(self):
        self.recurring()
        self.refuse_write = "PATCH"
        self.assertEqual(self.prunes(8, code=3), [(1, "error")])
        self.assertEqual(B.load_state(ops.OPS, "ex/log")["proof"], {})
        self.setUp()
        self.recurring()
        real = self.write

        def write(method, path, body):   # the close lands, and nothing after it reads
            real(method, path, body)
            if method == "PATCH":
                self.refuse = r"issues/1$"
        with patch.object(ops, "gh_write", write):
            self.assertEqual(self.prunes(8, code=3), [(1, "error")])
        self.assertIn("1", B.load_state(ops.OPS, "ex/log")["proof"])

    def test_unarmed_bound_reports_unread_s13(self):
        self.recurring()
        self.armed_at = None
        self.intake(skip="HTTP 502")
        self.assertEqual((self.prunes(8, code=3), self.prunes(8, code=3, write=False)), ([(1, "unread")], [(1, "unread")]))

    def test_activity_that_lands_after_the_selection_keeps_the_bug_open(self):
        for name, do in (("append", lambda: self.opening(self.now)),
                         ("comment", lambda: self.say(1, ops.ops_s13.SAID_AGAIN + "opened #7).")),
                         ("key gone", lambda: self.table({}))):
            with self.subTest(name):
                self.setUp()
                self.recurring()
                real = B.Pass.alone
                with patch.object(B.Pass, "alone", lambda p, b, act, do=do, real=real: (do(), real(p, b, act))[1]):
                    self.assertEqual(self.prunes(8), [(1, "left")])
                self.assertEqual((self.state(1), self.writes), (("open", ["bug", "recurring"]), []))
        self.setUp()
        self.recurring()
        fresh = B.Pass.fresh
        with patch.object(B.Pass, "fresh", lambda p, b: (self.issues[b.n].update(updated_at=iso(self.now)), fresh(p, b))[1]):
            self.assertEqual(self.prunes(8), [(1, "left")])   # edited at the last look, its proof told: kept of no bug left open
        self.assertEqual(B.load_state(ops.OPS, "ex/log")["proof"], {})

    def test_state_that_does_not_read_prunes_nothing_and_is_asked_again(self):
        sha = self.recurring()
        table, pending = self.logs / "ops-recur.json", self.logs / "ops-recur-pending.jsonl"
        good = table.read_text()
        for path, text in ((table, "{torn"), (table, "[]"), (table, '{"keys": []}'), (table, json.dumps({"keys": {sha: 3}})),
                           (table, good.replace(str(T0 - 20 * DAY), '"soon"')), (table, good.replace(str(T0 - 20 * DAY), "NaN")),
                           (pending, "{torn\n"), (pending, "3\n"), (pending, json.dumps({"issue": {"title": self.TITLE}}) + "\n")):
            with self.subTest(text):
                path.write_text(text)
                self.assertEqual(self.prunes(8, code=3), [(1, "unread")])
                self.assertEqual((self.state(1)[0], self.writes), ("open", []))
                table.write_text(good)
                pending.unlink(missing_ok=True)
        for log in ({"skip": "HTTP 502"}, {"since": None}):   # an opening may stand that no intake kept
            self.intake(**log)
            self.assertEqual((self.prunes(8, code=3), self.writes), ([(1, "unread")], []))
        self.intake()
        real = B.Pass.alone

        def torn(p, b, do):   # between the selection and the close: no failed write that would rest a day
            table.write_text("{torn")
            return real(p, b, do)
        with patch.object(B.Pass, "alone", torn):
            self.assertEqual(self.prunes(8, code=3), [(1, "unread")])
        table.write_text(good)
        self.opening(T0, name="ops-recur-pending.jsonl.take-5")
        read = Path.read_text

        def vanish(path, *a, **kw):   # a drain that ends as the take is opened
            if ".take-" in path.name:
                path.unlink()
            return read(path, *a, **kw)
        with patch.object(Path, "read_text", vanish):
            self.assertEqual(self.prunes(8, code=3), [(1, "unread")])
        self.assertEqual(self.prunes(8), [(1, "pruned")])

    def test_only_the_one_key_that_is_the_bugs_own_counts(self):
        mine, other = {"repo": "ex/log", "number": 1, "opened_at": T0}, {"repo": "ex/log", "number": 9, "opened_at": T0}
        sha = self.recurring(bound=False)
        self.assertEqual(self.prunes(8, write=False), [(1, "would")])   # by its body, no bug bound to it
        entry, body = self.keys[sha], self.issues[1]["body"]
        for name, keys, text in (("bound to another", {sha: dict(entry, bug=other)}, body),
                                 ("another repo's", {sha: dict(entry, bug=dict(mine, repo="ex/x"))}, body),
                                 ("bound twice", {sha: dict(entry, bug=mine), "b": dict(entry, bug=mine)}, body),
                                 ("two subjects", {sha: entry}, body + "\n- key: `another`\n"),
                                 ("two classes", {sha: entry}, body + "\nRecurring S2 outage: `%s` opened" % self.SUBJ),
                                 ("no key line", {sha: entry}, body.replace("- key:", "- subject:")),
                                 ("no table", {}, body)):
            with self.subTest(name):
                self.table(keys)
                self.issues[1]["body"] = text
                self.assertEqual(self.prunes(8), [])
        self.table({"b": dict(entry, bug=mine)})   # S13's own binding needs no word of the body
        self.assertEqual(self.prunes(8), [(1, "pruned")])

    def test_s13_locks_are_held_through_the_close_and_a_busy_one_defers(self):
        self.recurring()
        locks = (ops.intake_lock, lambda: ops.ops_s13.recur_lock(ops.OPS))
        for take in locks:
            busy = take()
            self.assertEqual((self.prunes(8), self.writes), ([(1, "left")], []))
            busy.close()
        real, free = self.write, []

        def write(method, path, body):
            free.extend(take() for take in locks)
            real(method, path, body)
        with patch.object(ops, "gh_write", write):
            self.assertEqual(self.prunes(8), [(1, "pruned")])
        self.assertEqual(set(free), {None})
        for take in locks:   # and let go
            take().close()

    def test_alarms_guarded_targets_busy_and_expiring_bugs_are_not_pruned(self):
        for name, kw in (("alarm", {"labels": [sorted(ops.ALARM_KINDS)[0]]}), ("unknown repo", {"repo": "gone"}),
                         ("fix running", {"labels": [ops.TAKEABLE]}), ("guarded", {"repo": "other"})):
            with self.subTest(name):
                self.setUp()
                self.places["other"] = ops.PLACE_GONE[0]
                self.recurring(**kw)
                self.assertEqual((self.prunes(8), self.state(1)[0]), ([], "open"))
        self.setUp()
        self.recurring(repo="demo")
        with patch.object(B.Pass, "judge_fixed", lambda p: {"demo": 1}):   # its repo's fixes are not all counted
            self.assertEqual((self.prunes(8), self.prunes(8, write=False)), ([], []))
        self.assertEqual(self.prunes(8), [(1, "pruned")])
        self.setUp()
        sha = self.recurring(repo="demo", labels=["latent"])
        self.issues[1]["body"] = self.issues[1]["body"].replace("Repo: demo\n", "Repo: demo\nClass: B\n", 1)
        self.assertEqual(self.keys[sha]["bug"]["number"], 1)
        for write in (False, True):   # the expiry takes it, once
            rows = self.run_at(20, write=write)[1]
            self.assertEqual([r.get("what", r["event"]) for r in rows], ["expired"])
        self.assertEqual(self.state(1)[1], ["bug", "expired", "latent", "recurring"])

    def test_repoless_prune_counts_nowhere_is_undone_and_waits_seven_days_anew(self):
        self.recurring(labels=["pruned"])
        self.issue(2, age=1)
        self.assertEqual(self.prunes(8), [])   # a stale label is taken off first
        counts, _ = self.run_at(8.1)
        self.assertEqual((self.state(1)[0], counts["demo"]["pruned"]), ("closed", 0))
        self.assertEqual(self.run_at(8.2)[0]["demo"]["pruned"], 0)
        self.assertEqual((self.undo(9)[0], self.state(1)), (0, ("open", ["bug", "recurring"])))
        self.assertEqual((self.prunes(15.9), self.prunes(16)), ([], [(1, "pruned")]))

    # ---- S3: which commit of main may prove a bug over

    def git(self, *args, at=None):
        """git in the clone of `demo`, its commits dated AT."""
        env = dict({k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, GIT_CONFIG_GLOBAL=os.devnull,   # a hook's GIT_DIR
                   GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t",
                   GIT_COMMITTER_DATE="@%d +0000" % (at or T0))
        return subprocess.run(["git", "-C", str(self.clone), *args], env=env, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, name, days, message=None):
        (self.clone / name).write_text("%s\n" % name)
        self.git("add", name)
        self.git("commit", "-q", "-m", message or name, at=T0 + days * DAY)
        return self.git("rev-parse", "HEAD")

    def push(self):
        """origin/main and GitHub's main at the clone's main."""
        self.head = self.git("rev-parse", "main")
        self.git("update-ref", "refs/remotes/origin/main", self.head)

    def repo(self, found="review round 2 of claude/h/2027-01-01-rep, PR #7", key="bug-1"):
        """Bug 1, filed at T0 - 20 days, and a clone of `demo`: `side` (day -5), merged at day -3 over `main` (day -4)."""
        self.setUp()
        self.issue(1, key=key)
        self.issues[1]["body"] = self.issues[1]["body"].replace("Found: f", "Found: " + found)
        self.clone = self.root / "projects/demo"
        self.clone.mkdir(parents=True)
        for obj, name, value in ((ops.common, "PROJECTS", self.root / "projects"), (ops, "gh_json", self.github)):
            p = patch.object(obj, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.git("init", "-q", "-b", "main")
        self.git("config", "remote.origin.url", "https://github.com/Ex/demo.git")
        self.old = self.commit("old", -30)
        self.git("checkout", "-q", "-b", "side")
        self.side = self.commit("side", -5)
        self.git("checkout", "-q", "main")
        self.main = self.commit("main", -4)
        self.git("merge", "-q", "--no-ff", "-m", "Merge side", "side", at=T0 - 3 * DAY)
        self.merge = self.git("rev-parse", "HEAD")
        self.push()
        self.assoc, self.renamed = {}, "Ex/demo"

    def pr(self, number, ref="claude/h/2027-01-02-fix", body=None, base="ex/demo"):
        return {"number": number, "body": body, "head": {"ref": ref}, "base": {"repo": {"full_name": base}}}

    def github(self, path, jq=None):
        if path == "repos/ex/demo/git/ref/heads/main":
            self.read(path)
            return {"ref": "refs/heads/main", "url": "https://api.github.com/repos/%s/git/refs/heads/main" % self.renamed,
                    "object": {"type": "commit", "sha": self.head}}
        m = re.fullmatch(r"repos/ex/demo/commits/([0-9a-f]{40})/pulls\?per_page=100&page=(\d+)", path)
        if not m:
            return self.get(path, jq)
        self.read(path)
        got = self.assoc.get(m[1], [])
        return copy.deepcopy(got[(int(m[2]) - 1) * 100:int(m[2]) * 100] if isinstance(got, list) else got)

    def fact(self, kind="key", sha=None, **kw):
        sha = sha or self.main
        return dict({"kind": kind, "target": "demo", "commit": sha, "tip": self.head, "parent": self.git("rev-parse", sha + "^")}, **kw)

    def judge(self, fact, holds=lambda snap, fact: None, between=lambda: None):
        """What the two checks of FACT say: before a judgment, then as the writer closes bug 1, BETWEEN run in between."""
        p, _, why = B.plan(ops.OPS, self.now, True)
        self.assertIsNotNone(p, why)
        b = p.open[0]
        said = []
        try:
            snap, why = P.repo_git(p, b.repo)
            said.append(why or P.eligible_commit(p, b, fact, snap))
        except P.Unread as e:
            said.append("unread: %s" % e)
        between()
        p.act(b, B.PRUNED, lambda: p.alone(b, lambda: p.close_not_planned(
            b, B.PRUNED, lambda _c: P.still_proves(p, b, fact, holds), B.prune_comment(ops.OPS, "a proof).", self.now))))
        row = p.rows[-1]
        self.assertEqual(self.state(1)[0], "closed" if row["event"] == B.PRUNED else "open")
        if row["event"] == "unread":   # no failed write, so no day's rest: the next pass asks again
            self.assertEqual((p.fails, p.st["failed"], self.writes), (0, {}, []))
        return said + [{"unread": "unread: %s" % row.get("why"), B.PRUNED: None}.get(row["event"], row.get("why"))]

    def assertSaid(self, got, *want):
        self.assertEqual(len(got), len(want))
        for g, w in zip(got, want):
            self.assertTrue(g is None if w is None else g and re.search(w, g), (got, want))

    def test_every_kind_passes_both_checks_on_an_open_commit_and_closes(self):
        for kind in P.KINDS:
            for name in ("main", "side", "merge"):
                with self.subTest(kind, commit=name):
                    self.repo()
                    self.assoc = {getattr(self, name): [self.pr(8, body="Left: issue [bug-2] - later")]}
                    asked = []
                    self.assertSaid(self.judge(self.fact(kind, getattr(self, name)), lambda *a: asked.append(a)), None, None)
                    self.assertEqual([(s.tip, f["kind"]) for s, f in asked], [(self.head, kind)])
        self.repo()
        self.assertSaid(self.judge(self.fact(), lambda *_: "its path is back"), None, "its path is back")
        self.repo()

        def torn(*_):
            raise ops.Refused("git ls-tree exited 128")
        self.assertSaid(self.judge(self.fact(), torn), None, "unread: a key proof .*exited 128")
        self.repo()
        self.assertSaid(self.judge(self.fact(), lambda *_: False), None, "unread: a key proof .*neither")

    def test_reporting_branch_and_left_exclude_every_kind_before_and_at_close(self):
        left = "Fix.\n\nLeft: issue [bug-1] - not this one"
        for kind in P.KINDS:
            for name, on, pull, want in (
                    ("branch", "main", self.pr(8, ref="claude/h/2027-01-01-rep"), "reported it"),
                    ("number", "main", self.pr(7), "reported it"),
                    ("number, by the side branch's merge", "side", self.pr(7), "reported it"),
                    ("left", "main", self.pr(8, body=left), "left the bug"),
                    ("left, by the side branch's merge", "side", self.pr(8, body=left), "left the bug")):
                with self.subTest(kind, by=name):
                    self.repo()
                    at = self.merge if on == "side" else self.main
                    late = {at: [self.pr(9)] * 100 + [pull]}   # on the second page
                    self.assertSaid(self.judge(self.fact(kind, getattr(self, on)), between=lambda late=late: self.assoc.update(late)), None, want)
                    self.assertEqual(self.writes, [])
                    self.assertSaid(self.judge(self.fact(kind, getattr(self, on))), want, want)
        for text, want in ((left, "left the bug"), ("Covers: issue [bug-1]\n" + left, None), ("```\n%s\n```" % left, None),
                           ("Left: ex/log#1 - no", "left the bug"), ("Left: ex/other#1 - no", None)):
            with self.subTest(text):
                self.repo()
                sha = self.commit("said", -2, text)
                self.push()
                self.assertSaid(self.judge(self.fact(sha=sha)), want, want)
        self.repo()
        self.git("commit", "-q", "--amend", "-m", left, at=T0 - 3 * DAY)   # the merge's own words
        self.push()
        self.assertSaid(self.judge(self.fact(sha=self.side)), *["left the bug"] * 2)
        for words, pull, want in ((left, 8, "left the bug"), ("Merge inner", 7, "reported it"), ("Merge inner", 8, None)):
            with self.subTest("a branch merged into another first", words=words, pull=pull):
                self.repo()
                self.git("checkout", "-q", "-b", "inner", self.old)
                sha = self.commit("inner", -2)
                self.git("checkout", "-q", "-b", "outer", self.old)
                self.commit("outer", -2)
                self.git("merge", "-q", "--no-ff", "-m", words, "inner", at=T0 - DAY)
                nested = self.git("rev-parse", "HEAD")
                self.commit("later", -1)
                self.git("checkout", "-q", "-b", "sync", self.old)
                self.commit("own", -2)
                self.git("merge", "-q", "--no-ff", "-m", left, "outer", at=T0 - DAY)   # takes the commit in, and carries it nowhere
                self.git("checkout", "-q", "outer")
                self.git("merge", "-q", "--no-ff", "-m", "Merge sync", "sync", at=T0 - DAY)
                self.git("checkout", "-q", "main")
                self.git("merge", "-q", "--no-ff", "-m", "Merge outer", "outer", at=T0 - DAY)
                self.push()
                self.assoc = {nested: [self.pr(pull)]}
                self.assertEqual(P.landings(B.plan(ops.OPS, self.now, True)[0], self.clone, sha, self.head), [self.head, nested])
                self.assertSaid(self.judge(self.fact(sha=sha)), want, want)

    def test_found_line_is_matched_from_the_pull_requests_side(self):
        own, others = P.names_of("ex/demo", "demo-key"), P.names_of("ex/log", "ex/other", "ex/site", "_name")
        for found in ("PR 7", "PRs 5 and 7", "PR 5, 7", "PRs #5/#7", "PR 5/7", "PR-7", "PR#7", "PR: 7", "PR no. 7", "PR `7`", "pull requests 7",
                      "2026-12-18, PRs 1712 and 7 on x, z", "ex/demo#7", "demo#7", "Demo-Key#7", "ex/demo PR 7", "(stall #7)", "codex/x PR 7",
                      "https://github.com/Ex/demo/pull/7", "pull/7", "repos/ex/demo/pulls/7", "other#7, #7",
                      "review, PR7", "PRs7", "PR no.7", "PR.7", "_PR 7_", "from the log PR 7", "PRs 2..7", "_ex/demo#7_", "landing/PR#7",
                      "triage of ex/log. PR 7, round 2", "sweep of log.#7"):
            self.assertTrue(P.reported_from(found, "fix-it", 7, own, others), found)
            self.assertFalse(P.reported_from(found, "fix-it", None, own, others), found)
        for found in ("branch fix-it", "branch `fix-it`", "branch 'fix-it'", "**fix-it**", "the fix-it branch", "branches a and fix-it.", "origin/fix-it", "_fix-it_",
                      "claude/x/2027-01-01-fix-it-s2"):
            self.assertTrue(P.reported_from(found, "fix-it", 7, own, others), found)
        for found in ("", "f", "2027-07-07T07:07:07Z", "PR 77", "PR 5.7", "S7", "ex/other#7", "other#7", "log#7", "up/stream#7", "else/demo#7", "_ex/other#7_", "_name#7", "Ex/Other PR 7",
                      "https://github.com/ex/other/pull/7", "branch fix-it-2", "branch prefix-it", "the review of fix"):
            self.assertFalse(P.reported_from(found, "fix-it", 7, own, others), found)
        for ref, yes, no in (   # shapes filers write: the topic alone, a step of it, the whole name
                ("claude/h/2027-01-01-rep-s3", ("landing review of rep", "rep S3's build review, 2027-01-01", "claude/h/2027-01-01-rep-s3", "rep-s4"),
                 ("reps", "a prep run", "rep-two S3", "the S3 review")),
                ("claude/h/2027-01-01-sail-cutting-s5", ("sail-cutting S5's narrow review round, 2026-12-24", "sail cutting, the landing"), ("cutting sail", "sail")),
                ("claude/h/2027-01-01-bl-bug-12-torn-read", ("the build review of torn-read", "bl-bug-12-torn-read, the build review",
                  "claude/h/2027-01-01-bl-bug-12-torn-read, the landing review", "bl-bug-12's landing review", "bl-bug-12-other"), ("torn", "bug 12", "bl-bug-1", "bl-bug-123", "bl-bug-13-other")),
                ("claude/h/2027-01-01-bl-bug-12-torn-read-1f2e", ("bl-bug-12-torn-read, the build review", "torn read, the landing", "bl-bug-12"), ("torn", "1f2e")),
                ("claude/h/2027-01-01-bl-bug-12-torn-read-1f2e3a4b5c6d", ("bl-bug-12-torn-read, the build review", "torn-read's landing review"), ("torn", "1f2e3a4b5c6d")),
                ("claude/h/2027-01-03-bl-bug-12-torn-read-redo", ("claude/h/2027-01-01-bl-bug-12-torn-read, its landing review", "torn-read's landing review"),
                 ("torn", "redo", "bl-bug-13-torn-read-two")),
                ("claude/h/2027-01-03-bl-bug-12-torn-read-1f2e3a4b5c6d", ("bl-bug-12-torn-read-1f2e", "bl-bug-12-torn-read-of-the-log-1f2e",
                  "bl-bug-12-torn-read-1f2e99887766, its review", "bl-bug-12-torn-read-of-the-log-1f2e99887766-redo", "bl-bug-12-torn-read-ffff", "bl-bug-12-a-b-1f2e9988"), ("bl-bug-13-torn-read-1f2e", "bl-bug-123-torn-read-1f2e")),
                ("claude/h/2027-01-03-bl-bug-12-torn-read-redo-redo", ("bl-bug-12-torn-read-redo", "torn-read-redo", "bl-bug-12-torn-read"), ("redo",)),
                ("claude/h/2027-01-03-bl-bug-12-torn-read-1f2e-r3", ("bl-bug-12-torn-read-1f2e-r2",), ("r2",)),
                ("claude/h/2027-01-03-bl-ops-prune-1f2e-redo-r2", ("bl-ops-prune-1f2e-redo",), ("redo",)),
                ("claude/h/2027-01-03-dry-dock-edges-redo", ("dry-dock-edges", "the landing review of dry dock edges", "bl-bug-12-dry-dock-edges, its review"),
                 ("dry-dock", "dry-dock-edges-two")),
                ("claude/h/2027-01-03-knots-tied-redo", ("knots tied, the landing review",), ("knots", "tied")),
                ("claude/h/2027-01-03-dry-dock-redo-s2", ("dry-dock-redo", "claude/h/2027-01-01-dry-dock, the landing review"), ("dry", "dock-redo-two")),
                ("claude/h/2027-01-03-dry-dock-redo-s7-redo", ("dry-dock, the landing review",), ("dry",)),
                ("claude/h/2027-01-03-bl-bug-12-found-late-redo", ("claude/h/2027-01-01-bl-bug-12-held-too-long, the landing review", "bl-bug-12-found-late-1f2e, build review"),
                 ("bl-bug-13-held-too-long",)),
                # a word before the topic: a doc's, a session's, a queue's
                ("claude/h/2027-01-01-deck-ux-s7-measure", ("ship-deck-ux S7's measure, 2027-01-01: x",), ("ship-deck-ux S8's measure", "shipdeck-ux S7")),
                ("claude/h/2027-01-01-dry-dock-s3", ("finish-dry-dock-s3, the landing review",), ("finish-dry, the landing review",)),
                ("claude/h/2027-01-01-dry-dock-draft", ("fleet:demo--dry-dock-draft on the first rows",), ("fleet:demo--dry-dock",)),
                ("claude/h/2027-01-03-dry-dock-2", ("branch claude/h/2027-01-01-dry-dock, the landing review",), ("dry", "dry-dock-3")),
                ("claude/h/2027-01-03-dry-dock-land", ("dry-dock' landing review", "dry dock, build review"), ("dry", "land")),
                ("claude/h/2027-01-03-dry-dock-landing", ("dry-dock, build review",), ("landing",)),
                ("claude/h/2027-01-03-dry-dock-edges-redo-2", ("dry-dock-edges-redo, the landing review", "dry-dock-edges, build review"), ("redo-2", "dry-dock")),
                ("claude/h/2027-01-03-dry-dock-edges-redo2", ("dry-dock-edges, build review",), ("redo2",)),
                ("claude/h/2027-01-03-bl-ops-prune-1f2e-redo-2", ("ops-prune's build review", "ops-prune-redo"), ("ops",)),
                ("claude/h/2027-01-03-dry-dock-redo-2027", ("dry-dock-redo-2027",), ("dry-dock",)),   # a word of the topic, no second try
                ("claude/h/2027-01-03-bl-bug-12-nightly-2026-12-18-fails-1f2e-redo", ("claude/h/2027-01-01-bl-bug-12-nightly-2026-12-18-fails-1f2e, its landing review",), ("nightly",)),
                ("claude/h/2027-01-03-audit-2027-01-01-redo", ("claude/h/2027-01-02-audit-2027-01-01, review",), ("audit", "claude/h/2027-01-01-audit-two")),
                ("claude/h/2027-01-03-bl-bug-12-torn-read-1f2e-r2", ("bl-bug-12-torn-read-1f2e's review", "bl-bug-12-torn-read, the build review"), ("torn", "r2")),
                ("claude/h/2027-01-03-bl-ops-prune-1f2e-redo", ("ops-prune's build review", "bl-ops-prune-1f2e"), ("ops", "redo")),
                ("claude/h/2027-01-01-bl-ops-prune-s3-1f2e-redo", ("ops-prune S3's build review", "bl-ops-prune-s3-1f2e-redo", "bl-ops-prune-s3-1f2e, its review"), ("ops-prune S4's build review", "redo")),
                ("claude/h/2027-01-01-bl-ops-prune-s3-1f2e-r2", ("ops-prune S3's build review",), ("ops-prune S4's build review",)),
                ("claude/h/2027-01-01-bl-doc-idea-v2-rollout-s3-1f2e", ("the review of idea-v2-rollout S3",), ("rollout S3", "doc-idea")),
                ("claude/h/2027-01-01-bl-bug-loop-s3-1f2e", ("bug-loop S3's build review",), ("loop S3",)),
                ("claude/h/2027-01-01-ballast-s3-s7-seed", ("ballast S3's build review", "ballast S7's build review"), ("ballast S8's review", "ballast S70", "ballast")),
                ("claude/h/2027-01-01-qv-s8-backlog-s3", ("qv-s8-backlog S3's review", "qv S8's review"), ("qv S3's review",)),
                ("claude/h/2027-01-01-pr45-followup", ("review of claude/h/2027-01-01-pr45-followup", "pr45-followup"), ("PR 45",)),
                ("claude/h/2027-01-01-audit-2027-01-01", ("claude/h/2027-01-01-audit-2027-01-01", "audit-2027-01-01, the review"), ("2027-01-01", "audit")),
                ("claude/h/2027-01-01-qv-s10-bug-starter", ("qv S10's build review", "qv-s10-bug-starter", "qv's S10 build review", "qv, S10",
                  "docs/qv-2026-12-18.md S10, build review", "S10 of docs/qv-2026-12-18.md, build review", "docs/qv-2026-12-18.md#S10, build review",
                  "`qv` S10, build review", "qv: S10's review", "qv step S10"), ("qv", "qv S1's review", "qv, S100", "bug-starter")),
                ("claude/h/2027-01-01-zj-s5a", ("zj, the landing review", "zj S5a's build review"), ("z", "s5a", "zj-two")),
                ("claude/h/2027-01-01-kw-s8b-design", ("kw S8b's design pass", "docs/kw-2026-12-18.md S8b"), ("kw", "kw S8's design pass", "s8b")),
                ("claude/h/2027-01-01-bl-kw-s8b-1f2e-redo", ("kw S8b's build review", "bl-kw-s8b-1f2e"), ("kw S8c",)),
                ("claude/h/2027-01-01-guard-s2-redo-s13", ("guard-s2-redo, the landing review", "docs/guard-s2-redo-2026-12-22.md S13, build review",
                  "guard-s2-redo S13's build review"), ("guard", "guard S3's review", "s2-redo")),
                ("claude/h/2027-01-01-bl-ops-prune-s3-1f2e", ("ops-prune S3's build review", "docs/ops-prune-2026-12-26.md S3, build review",
                  "bl-ops-prune-s3-1f2e, the build review"), ("ops", "prune S3", "1f2e")),
                ("claude/h/2027-01-01-fix-bl-ops-1f2e-x", ("fix-bl-ops-1f2e-x, the review",), ("fix-ops-x",)),
                ("claude/h/2027-01-01-two-parts-s3", ("docs/two-parts-2026-12-26.md S3, build review",), ("docs/two-parts-more-2026-12-26.md",)),
                ("fix#12", ("branch fix#12",), ("fix 1",)),
                ("claude/h/2027-01-01-a+b", ("review of claude/h/2027-01-01-a+b.",), ("a",)), ("___", ("anything",), ())):
            for found in yes + no:
                self.assertEqual(P.reported_from(found, ref, None, own, others), found in yes, (ref, found))
        # every way to end a later go, by every way to write a go before it
        wide = ("nightly-2026-12-18-fails", "torn-read", "bl-torn-read-1f2e", "bl-torn-read-s3-1f2e", "torn-read-s3", "bl-bug-12-torn-read",
                "bl-bug-12-torn-read-1f2e", "bl-bug-12-torn-read-1f2e3a4b5c6d", "bl-bug-12-nightly-2026-12-18-fails-1f2e")
        ends = ("", "-redo", "-redo-2", "-redo2", "-r2", "-redo-redo", "-redo-r2", "-r2-redo-3")
        for base, end in ((b, e) for b in wide for e in ends):
            bare = re.sub(r"^bl-(bug-\d+-)?|-1f2e(3a4b5c6d)?$", "", base)
            for go in (n + e for n in (base, bare) for e in ends if end.startswith(e)):
                for found in (go, "claude/x/2027-01-01-" + go, "origin/claude/x/2027-01-01-" + go, go.replace("-", " "), go.replace("-", "_").title()):
                    self.assertTrue(P.reported_from("2027-01-02, the review of `%s`." % found, "claude/h/2027-01-03-" + base + end, None, own, others), (base + end, found))
        for found, base, want in (("log#7", "ex/demo", None), ("ex/other PR 7", "ex/demo", None), ("PRs 5 and 7", "ex/demo", "reported it"),
                                  ("demo-old#7", "ex/demo", "reported it"), ("landing review of rep", "up/stream", "reported it"), ("", "ex/demo", "names no source"), ("PR 7", "up/stream", None), ("PR 7", "EX/Demo", "reported it"),
                                  ("review of up/stream#7", "up/stream", "reported it"), ("https://github.com/up/stream/pull/7", "up/stream", "reported it"),
                                  ("up/stream#8", "up/stream", None), ("demo#7", "up/demo", None), ("ex/demo#7", "up/demo", None)):
            with self.subTest(found, base=base):
                self.repo(found=found)
                self.repos["demo-old"] = {"github": "Ex/Demo"}
                self.assoc = {self.main: [self.pr(7, base=base, ref="claude/h/2027-01-02-%s" % ("rep-s2" if " rep" in found else "fix"))]}
                self.assertSaid(self.judge(self.fact()), want, want)

    def test_commit_must_follow_the_last_word_by_its_own_time(self):
        for kind in P.KINDS:
            removed = kind in P.REMOVED
            with self.subTest(kind):
                self.repo()
                self.git("checkout", "-q", "-b", "early", self.old)
                early = self.commit("early", -21)   # before the filing, merged after it
                self.git("checkout", "-q", "main")
                self.git("merge", "-q", "--no-ff", "-m", "Merge early", "early", at=T0 - DAY)
                self.push()
                want = None if removed else "since its commit"
                self.assertSaid(self.judge(self.fact(kind, early)), want, want)
                self.repo()
                self.seen(1, T0 - 4 * DAY)   # at the commit's own second
                self.assertSaid(self.judge(self.fact(kind)), *["since its commit"] * 2)
                self.repo()
                self.say(1, ops.ops_s13.SAID_AGAIN + "opened #9).", at=T0 - 2 * DAY)
                self.assertSaid(self.judge(self.fact(kind)), *["since its commit"] * 2)
                self.repo()
                self.events[1] = [{"event": "reopened", "created_at": iso(T0 - 2 * DAY)}]   # the list of issues says nothing of it
                self.assertSaid(self.judge(self.fact(kind)), None, "since its commit")

    def test_commit_of_the_future_is_unread(self):
        for ahead, want in ((60, None), (2 * DAY, "unread: .*dated in the future")):
            for kind in P.KINDS:
                with self.subTest(kind, ahead=ahead):
                    self.repo()
                    sha = self.commit("late", ahead / DAY)
                    self.push()
                    self.seen(1, T0 - DAY)
                    self.assertSaid(self.judge(self.fact(kind, sha)), want, want)

    def test_clone_behind_absent_or_of_another_repo_proves_nothing(self):
        def url(value):
            self.git("config", "--replace-all", "remote.origin.url", value)
        for name, do, want in (
                ("stale", lambda: setattr(self, "head", "a" * 40), "not at main's head"),
                ("absent", lambda: shutil.rmtree(self.clone), "not cloned here"),
                ("another origin", lambda: url("https://github.com/ex/other.git"), "unread: .*origin is not"),
                ("two origins", lambda: self.git("config", "--add", "remote.origin.url", "x"), "unread: .*origin is not"),
                ("renamed", lambda: setattr(self, "renamed", "ex/new"), "unread: .*no head of it"),
                ("no head", lambda: setattr(self, "head", None), "unread: .*TypeError"),
                ("GitHub", lambda: setattr(self, "refuse", "git/ref"), "unread: .*refused"),
                ("no origin/main", lambda: self.git("update-ref", "-d", "refs/remotes/origin/main"), "unread: .*rev-parse exited"),
                ("shallow", lambda: (self.clone / ".git/shallow").write_text(self.old + "\n"), "unread: .*cut short")):
            with self.subTest(name):
                self.repo()
                self.assertSaid(self.judge(self.fact(), between=do), None, want)
                if name != "absent":
                    self.assertSaid(self.judge(self.fact()), want, want)
        self.repo()
        fact = self.fact()
        self.assertSaid(self.judge(fact, between=lambda: (self.commit("next", -1), self.push())), None, None)   # main moved, and the clone with it

    def test_clone_that_cannot_be_looked_up_is_unread_and_not_absent(self):
        real = os.lstat

        def shut(path, *args, **kw):
            if str(path) == str(self.clone / ".git"):
                raise PermissionError(13, "denied")
            return real(path, *args, **kw)
        self.repo()
        with patch.object(P.os, "lstat", shut):
            self.assertSaid(self.judge(self.fact()), *["unread: .*PermissionError"] * 2)

    def test_unread_or_malformed_evidence_is_unread_at_both_checks(self):
        whole = self.pr(8)
        for bad in ({"message": "x"}, None, [3], [dict(whole, number="8")], [dict(whole, number=True)], [dict(whole, head={"ref": None})],
                    [dict(whole, head=None)], [dict(whole, base={"repo": None})], [{k: v for k, v in whole.items() if k != "body"}],
                    [dict(whole, body=3)], [whole] * 100 * P.PULL_PAGES):
            with self.subTest(str(bad)[:60]):
                self.repo()
                self.assertSaid(self.judge(self.fact(), between=lambda bad=bad: self.assoc.update({self.main: bad})), None, "unread: ")
                self.assertSaid(self.judge(self.fact()), "unread: ", "unread: ")
        self.repo()
        for bad in ({"kind": "touch"}, {"kind": None}, {"target": "other"}, {"commit": "f" * 40}, {"commit": self.main[:12]}, {"commit": None},
                    {"commit": self.git("rev-parse", self.main + "^{tree}")}, {"parent": self.main}, {"parent": None}):
            with self.subTest(bad):
                self.assertSaid(self.judge(self.fact(**bad)), "unread: ", "unread: ")
        for gone in ("commit", "parent", "kind", "target"):
            fact = self.fact()
            del fact[gone]
            with self.subTest(gone), self.assertRaises(P.Unread):
                p = B.plan(ops.OPS, self.now, True)[0]
                P.eligible_commit(p, p.open[0], fact, P.repo_git(p, "demo")[0])
        aside = self.git("commit-tree", "-m", "aside", self.main + "^{tree}", "-p", self.main, at=T0)
        self.assertSaid(self.judge(self.fact(sha=aside)), "not on main", "not on main")

    def test_ancestry_that_times_out_or_exits_128_defers_one_bug(self):
        real = subprocess.run
        for name, fail in (("timeout", subprocess.TimeoutExpired("git", 1)), ("128", subprocess.CompletedProcess([], 128, b"", b""))):
            def run(cmd, *a, fail=fail, **kw):
                if "merge-base" in cmd:
                    if isinstance(fail, Exception):
                        raise fail
                    return fail
                return real(cmd, *a, **kw)
            with self.subTest(name):
                self.repo()
                late = patch.object(P.ops_judge.subprocess, "run", run)
                self.addCleanup(late.stop)
                self.assertSaid(self.judge(self.fact(), between=late.start), None, "unread: .*merge-base")
                late.stop()
                self.assertSaid(self.judge(self.fact()), None, None)

    # ---- S4: one judgment for each new evidence, on facts a stand-in reader finds

    def judging(self, answer=None, shas=None, **kw):
        """`repo()` with a reader of kind `key` that finds SHAS (else `main`) for every bug, and a gate that answers ANSWER(item)."""
        self.doCleanups()   # what an earlier subtest stubbed
        self.repo(**kw)
        self.cfg["lighthouse/bug-bound-floor"] = ["50"]   # the valve takes none
        self.calls, self.vets, self.row, self.shas = [], [], {"site": P.SITE}, shas or [self.main]
        self.answer = answer or (lambda item: ("prune", "commit %s fixed it" % item["evidence"][0]["commit"]))
        self.holds = lambda p, b, snap, fact: None
        test = self

        class Gate:   # as the core's gate takes it: other arguments are an error
            def resolve(site):
                assert site == P.SITE
                return test.row

            def vet(row, source):
                test.vets.append(source)

            def classify(site, items, ask, labels, context=None, source=None, caller=None, reason=False, attempts=None, timeout=None):
                assert (site, source, reason, attempts, timeout) == (P.SITE, "demo", True, 1, P.ASK_S)
                (n, item), = items.items()
                spent = json.loads((test.logs / "ops-bound.json").read_text())["prune_calls"]
                test.calls.append((int(n), item, len(spent)))   # the state on disk, before any answer
                got = test.answer(item)
                return got and {"items": {n: {"label": got[0], "p": None, "reason": got[1]}}, "cost_usd": 0.0}
        for obj, name, value in ((ops, "gate_module", lambda: Gate), (P, "READERS", {"key": (self.find, lambda *a: self.holds(*a))})):
            q = patch.object(obj, name, value)
            q.start()
            self.addCleanup(q.stop)

    def find(self, p, b, snap):
        return [self.fact(sha=sha, shows="commit names `%s`" % b.key, diff="-old\n+new", replay="git show %s" % sha) for sha in self.shas]

    def acts(self, day=0, code=0, write=True):
        return [(r["number"], r["event"]) for r in self.run_at(day, code=code, write=write)[1]]

    def kept(self):
        return B.load_state(ops.OPS, self.logbook)

    def test_cited_commit_closes_on_one_judgment_and_is_undone(self):
        self.judging()
        self.issues[1]["body"] += "x" * P.BODY_MAX
        self.assoc = {self.main: [self.pr(8)]}
        self.assertEqual((self.acts(write=False), self.calls, self.writes), ([(1, "would")], [], []))
        self.assertFalse((self.logs / "ops-bound.json").exists())
        self.assertEqual(self.acts(), [(1, "pruned")])
        (n, item, spent), = self.calls
        self.assertEqual((n, spent, set(self.vets)), (1, 1, {"log", "ex/log", "demo"}))
        self.assertEqual((item["repo"], item["title"], len(item["body"])), ("demo", self.issues[1]["title"], P.BODY_MAX + len(" (cut here)")))
        self.assertEqual(item["evidence"], [{"commit": self.main, "shows": "commit names `bug-1`", "diff": "-old\n+new", "made": iso(T0 - 4 * DAY),
                                             "pull_requests": [{"repo": "ex/demo", "number": 8, "branch": "claude/h/2027-01-02-fix"}]}])
        self.assertEqual(self.state(1), ("closed", ["bug", "pruned"]))
        said = self.comments[1][-1]["body"]
        self.assertTrue(said.startswith(B.PRUNE_HEAD + "commit names `bug-1`, commit %s of `demo`). Read again on its main at %s," % (self.main, self.head)), said)
        self.assertIn("To see it: git show %s." % self.main, said)
        self.assertNotIn("fixed it", said)   # none of the model's words
        if DAY_FIXED.exists():
            df = common.load_source("day_fixed_for_judge", str(DAY_FIXED))
            self.assertTrue(df.proof_of(said, df.AFTER_CLOSE[1:]))
        self.assertEqual({k: self.kept()["proof"]["1"][k] for k in ("commit", "target", "tip")}, {"commit": self.main, "target": "demo", "tip": self.head})
        self.assertEqual((self.undo(1)[0], self.state(1)[0]), (0, "open"))
        self.assertEqual((self.acts(1.1), len(self.calls)), ([], 1))   # reopened since its commit

    def test_only_one_shown_commit_the_reason_cites_closes(self):
        for name, reason, want in (
                ("a start of it", lambda: "see %s." % self.main[:7].upper(), "pruned"), ("the tip beside it", lambda: "%s, on main at %s" % (self.main, self.head), "pruned"),
                ("none", lambda: "it was fixed", "kept"), ("no reason", lambda: None, "kept"), ("invented", lambda: "f" * 40, "kept"),
                ("the tip alone", lambda: self.head, "kept"), ("too short", lambda: self.main[:6], "kept"), ("inside a word", lambda: "x" + self.main, "kept"),
                ("two", lambda: "%s and %s" % (self.main, self.side), "kept"), ("one not shown", lambda: self.big, "kept")):
            with self.subTest(name):
                self.judging(lambda item, reason=reason: ("prune", reason()))
                self.big = self.commit("big", -2)
                self.commit("tip", -1)
                self.push()
                self.shas = [self.main, self.side, self.big]
                find = self.find
                with patch.dict(P.READERS, key=(lambda *a, find=find: [dict(f, diff="+" * (P.SHOWN_MAX - 200)) if f["commit"] == self.big else f
                                                                       for f in find(*a)], P.READERS["key"][1])):
                    self.assertEqual(self.acts(), [(1, want)])
                    self.assertEqual([e["commit"] for e in self.calls[0][1]["evidence"]], [self.main, self.side])
                    self.assertEqual((self.acts(0.1), len(self.calls)), ([], 1))   # a missing citation is an answer too
        self.assertIsNone(P.cited_commit("abcdef0", [{"commit": "abcdef0" + "1" * 33}], ["abcdef0" + "2" * 33]))
        self.judging(lambda item: ("prune", ("so " * 200)[:P.REASON_MAX]))   # the gate cut it: no answer, so asked again
        self.assertEqual((self.acts(code=3), self.kept()["prune_checked"]), ([(1, "unread")], {}))
        self.answer = lambda item: ("prune", (self.main + " so" * 200)[:P.REASON_MAX])
        self.assertEqual(self.acts(0.1), [(1, "pruned")])
        self.judging(lambda item: ("keep", "commit %s only moved it" % self.main))
        self.assertEqual((self.acts(), self.writes), ([(1, "kept")], []))

    def test_answer_outlives_unrelated_commits_and_falls_with_its_evidence(self):
        self.judging(lambda item: ("keep", "no"))
        self.assertEqual(self.acts(), [(1, "kept")])
        self.commit("unrelated", -1)
        self.push()
        out = io.StringIO()
        with patch.object(ops, "ops_host", lambda: (0, None)), patch.object(B.time, "time", lambda: self.now), contextlib.redirect_stdout(out):
            self.assertEqual((ops.main(["bound"]), ops.main(["bound", "--json"])), (0, 0))
        self.assertNotIn("pruned", out.getvalue().replace('"pruned": 0', ""))
        self.assertEqual((self.acts(0.1), len(self.calls)), ([], 1))
        for name, do in (("a commit more", lambda: self.shas.append(self.side)), ("its words", lambda: self.issues[1].update(title="other [bug-1]")),
                         ("a pull request's word", lambda: self.assoc.update({self.side: [self.pr(8, body="Left: issue [bug-1] - no")]})),
                         ("a pull request more", lambda: self.assoc.update({self.main: [self.pr(9)]})),
                         ("a sighting before them", lambda: self.seen(1, T0 - 10 * DAY)), ("the policy", lambda: setattr(P, "POLICY", P.POLICY + 1))):
            with self.subTest(name), patch.object(P, "POLICY", P.POLICY):
                asked = len(self.calls)
                do()
                self.assertEqual((self.acts(0.2, write=False), self.acts(0.2), self.acts(0.3), len(self.calls)), ([(1, "would")], [(1, "kept")], [], asked + 1))

    def test_prune_answer_whose_close_waits_is_not_paid_again(self):
        for name, late, code in (
                ("a land pass", lambda: locks.append(ops.OPS.land_lock()), 0), ("disarmed", lambda: setattr(self, "arm", False), 0),
                ("an unread ancestry", lambda: setattr(self, "holds", torn), 3), ("GitHub", lambda: setattr(self, "refuse", "git/ref"), 3)):
            with self.subTest(name):
                locks = []

                def torn(*_):
                    raise ops.Refused("git merge-base exited 128")

                def answer(item, late=late):
                    late()
                    return "prune", self.main
                self.judging(answer)
                self.issue(2)   # the pass goes on: another repo's bug, a recurring one and the labels
                self.recurring(3)
                self.issue(4, cls="B", repo="other")
                rows = self.acts(8, code=code)
                self.assertEqual((self.state(1)[0], len(self.calls), self.kept()["failed"]), ("open", 1 + (code == 3), {}), rows)
                self.assertEqual(self.state(3)[0], "closed")
                self.assertEqual("latent" in self.state(4)[1], name != "disarmed")
                for lock in locks:
                    lock.close()
                self.arm, self.refuse, self.holds = True, None, lambda *_: None
                asked = len(self.calls)
                self.answer = lambda item: ("prune", self.main)
                self.assertIn((1, "pruned"), self.acts(8.1))
                self.assertEqual([c[0] for c in self.calls[asked:]], [] if code else [2])

    def test_evidence_lost_during_the_judgment_closes_nothing(self):
        for name, late in (("left", lambda: self.assoc.update({self.main: [self.pr(8, body="Left: issue [bug-1] - no")]})),
                           ("reporting branch", lambda: self.assoc.update({self.main: [self.pr(7)]})),
                           ("its own proof", lambda: setattr(self, "holds", lambda *_: "its path is back")),
                           ("seen", lambda: self.seen(1, T0)), ("guarded", lambda: self.places.update(demo="a guarded repo")),
                           ("logbook guarded", lambda: self.places.update(log="a guarded repo")),
                           ("target renamed", lambda: self.repos.update(demo={"github": "ex/other"}))):
            with self.subTest(name):
                self.judging(lambda item, late=late: (late(), ("prune", self.main))[1])
                self.assertEqual((self.acts(), self.writes, len(self.calls)), ([(1, "left")], [], 1))
        self.judging(lambda item: (setattr(self, "reg_torn", True), ("prune", self.main))[1])
        self.assertEqual((self.acts(code=3), self.writes), ([(1, "unread")], []))
        self.judging(lambda item: ("prune", "%s" % self.main))   # every fact shown of the commit is proved again
        self.shas, two = [self.main] * 2, []
        self.holds = lambda *a: "gone" if two.append(a) or len(two) == 2 else None
        self.assertEqual((self.acts(), len(two)), ([(1, "left")], 2))

    def test_no_words_leave_for_a_guarded_source_a_fix_or_a_busy_pass(self):
        def refuse(*_):
            raise RuntimeError("lighthouse.prune: refused: data from log")

        def owe(p, n):
            raise ops.Refused("ops-judge.json does not read")
        for name, do, code in (("logbook", lambda: self.places.update(log="a guarded repo"), 0), ("vet", lambda: setattr(ops.gate_module(), "vet", refuse), 0),
                               ("a logbook of no registry entry", lambda: (self.repos.pop("log"), self.cfg.update({"regatta/guarded": ["log"]})), 0),
                               ("a fix", lambda: self.stub(ops.ops_land, "handed", lambda *a, **kw: {"hand": 1}), 0),
                               ("a verdict", lambda: self.stub(P.ops_judge, "owes_fix", lambda *a: True), 0),
                               ("no verdict file", lambda: self.stub(B.Pass, "alone", owe), 3),
                               ("a land pass", lambda: self.locks.append(ops.OPS.land_lock()), 0)):
            with self.subTest(name):
                self.judging()
                self.locks = []
                do()
                if "logbook" in name:   # the report says so too
                    self.assertEqual(self.acts(write=False), [(1, "left")])
                self.assertEqual((self.acts(code=code), self.calls, self.writes), ([(1, "unread" if code else "left")], [], []))
                self.assertEqual((self.kept()["prune_calls"], self.kept()["prune_checked"]), ([], {}))
                for lock in self.locks:
                    lock.close()

    def stub(self, obj, name, value):
        q = patch.object(obj, name, value)
        q.start()
        self.addCleanup(q.stop)

    def test_twenty_judgments_start_in_any_day_failed_ones_too(self):
        self.judging(lambda item: ("keep", "no"))
        self.stub(B.time, "monotonic", lambda: 1000)   # a day's edge, to the second
        for n in range(2, 23):
            self.issue(n)
        rows = self.acts()
        self.assertEqual((len(self.calls), rows[-1]), (20, (21, "left")))
        self.assertEqual([c[2] for c in self.calls], list(range(1, 21)))
        self.logbook = "ex/log2"   # another logbook spends no second day
        self.assertEqual(self.kept()["prune_calls"][:1], [T0])
        self.logbook = "ex/log"
        self.assertEqual((self.acts(1 - 1 / DAY), len(self.calls)), ([(21, "left")], 20))
        self.assertEqual((len(self.acts(1 + 60 / DAY)), len(self.calls)), (2, 22))
        self.judging(lambda item: 1 / 0)
        for n in range(2, 6):
            self.issue(n)
        self.assertEqual(self.acts(code=3), [(1, "unread"), (2, "unread"), (3, "unread"), (4, "left")])   # a gate that fails is not asked on
        self.assertEqual((len(self.kept()["prune_calls"]), self.kept()["prune_checked"]), (3, {}))
        self.answer = lambda item: ("maybe", self.main)
        self.assertEqual((self.acts(0.1, code=3)[0], len(self.kept()["prune_calls"])), ((4, "unread"), 6))   # the one that was not asked about comes first
        self.answer = lambda item: ("keep", "")
        self.assertEqual((sorted(self.acts(0.2)), len(self.kept()["prune_calls"])), ([(n, "kept") for n in range(1, 6)], 11))

    def test_off_spends_nothing_and_the_recurring_prune_runs(self):
        self.judging()
        self.recurring(3)
        self.row = None
        self.assertEqual((self.acts(8), self.calls), ([(3, "pruned")], []))
        self.assertFalse([r for r in self.reads if "git/ref" in r])
        self.row = {"site": P.SITE}
        self.answer = lambda item: None   # switched off between the two reads of the row
        self.assertEqual((self.acts(8.1), self.kept()["prune_calls"], self.kept()["prune_checked"]), ([(1, "left")], [], {}))
        self.stub(ops, "gate_module", lambda: 1 / 0)
        self.assertEqual(self.acts(8.2, code=3), [(1, "unread")])
        self.arm = False
        self.assertEqual(self.acts(8.3, code=3, write=False), [(1, "unread")])

    def test_pass_out_of_time_asks_nothing(self):
        for left, want in ((P.TAIL + P.ASK_S - 5, [(1, "left")]), (P.TAIL - 1, [(1, "left")]), (P.TAIL + P.ASK_S + 30, [(1, "pruned")])):
            with self.subTest(left):
                self.judging()
                with patch.object(B, "BOUND_DEADLINE", left):
                    self.assertEqual((self.acts(), len(self.calls)), (want, int(want == [(1, "pruned")])))

    def test_gate_that_hangs_leaves_the_pass_its_last_writes(self):
        self.judging(lambda item: (tick.append(P.ASK_S + 15), 1 / 0))   # its own login walk comes on top
        tick = [1000]
        for n in (2, 3, 4):
            self.issue(n)
        self.issue(5, cls="B")
        with patch.object(B.time, "monotonic", lambda: sum(tick)):
            self.assertEqual(self.acts(code=3), [(1, "unread"), (2, "unread"), (3, "left"), (5, "label latent")])
            self.assertEqual(self.kept()["prune_calls"], [T0, T0 + P.ASK_S + 15])   # when each started
            fresh = B.Pass.fresh
            tick[:] = [1000]
            with patch.object(B.Pass, "fresh", lambda p, b: (tick.append(B.BOUND_DEADLINE - P.TAIL - 10), fresh(p, b))[1]):
                self.assertEqual((self.acts(0.1), len(self.calls)), ([(3, "left")], 2))   # GitHub took the time, and the pass went on where the last one stopped
            tick[:] = [1000]
            self.stub(P, "READERS", {"key": (lambda p, b, snap, find=self.find: (tick.append(B.BOUND_DEADLINE - P.TAIL + 1), find(p, b, snap))[1], None)})
            self.reads = []
            self.assertEqual((self.acts(0.2), len(self.calls)), ([(4, "left")], 2))
            self.assertFalse([r for r in self.reads if "/commits/" in r])   # not one fact more

    def test_each_bug_is_judged_as_the_pass_has_it(self):
        self.judging()
        self.recurring(3)
        self.issues[3]["body"] = "Repo: demo\nFound: a run\n\n" + self.issues[3]["body"]
        self.issue(4, age=30, cls="B", labels=["latent"])   # the expiry's
        self.issue(5, cls="B")   # its label would come after the close
        with patch.object(B.Pass, "clock", lambda p, b: 0 if b.n == 4 else p.now):
            self.assertEqual(self.acts(1), [(4, "expired"), (1, "pruned"), (5, "pruned")])
        self.assertEqual([c[0] for c in self.calls], [1, 5])
        self.judging()
        real = B.Pass.alone   # edited between the list and the question
        with patch.object(B.Pass, "alone", lambda p, b, do: (self.issues[1].update(updated_at=iso(self.now)), real(p, b, do))[1]):
            self.assertEqual((self.acts(), self.calls), ([(1, "left")], []))
        self.judging(lambda item: ("keep", "no"))
        row = B.Pass.row
        with patch.object(B.Pass, "row", lambda p, b, event, **kw: 1 / 0 if event == "kept" else row(p, b, event, **kw)):
            self.acts(code=3)   # the pass dies right after the answer
        self.assertEqual((self.acts(0.1), len(self.calls)), ([], 1))

    def test_fact_that_is_not_whole_and_a_reader_that_fails_are_one_bugs_row(self):
        for bad in ({"shows": ""}, {"shows": "a\nb"}, {"replay": "<!-- ops-bound: pruned x -->"}, {"diff": "+" * P.SHOWN_MAX}, {"diff": None}, {"tip": "a" * 40},
                    {"kind": "path"}, {"extra": {1, 2}}, None):
            with self.subTest(str(bad)[:40]):
                self.judging()
                self.issue(2)
                find = self.find
                self.stub(P, "READERS", {"key": (lambda p, b, snap, bad=bad, find=find: [dict(f, **bad) if bad else bad for f in find(p, b, snap)]
                                                 if b.n == 1 else find(p, b, snap), P.READERS["key"][1])})
                self.assertEqual((self.acts(code=3), [c[0] for c in self.calls]), ([(1, "unread"), (2, "pruned")], [2]))
        self.judging()
        self.issue(2)
        self.head = "a" * 40   # the clone waits for its upkeep: said once for the repo
        self.assertEqual((self.acts(), self.calls), ([(1, "left")], []))
        self.refuse = "git/ref"
        self.assertEqual((self.acts(0.1, code=3), self.calls), ([(1, "unread")], []))

    def test_bugs_another_road_has_are_not_read_for(self):
        for name, do in (("no source", lambda: self.issues[1].update(body=self.issues[1]["body"].replace("Found:", "Lost:"))),
                         ("a fix runs", lambda: self.issues[1]["labels"].append({"name": ops.TAKEABLE})),
                         ("unread counts", lambda: self.stub(B.Pass, "judge_fixed", lambda p: {"demo": 1})),
                         ("rests", lambda: B.save_state(ops.OPS, dict(self.kept(), failed={"1": T0}))),
                         ("guarded target", lambda: self.places.update(demo="a guarded repo"))):
            with self.subTest(name):
                self.judging()
                do()
                self.assertEqual((self.acts(), self.acts(write=False), self.calls), ([], [], []))

    def test_core_gate_takes_the_question(self):
        self.judging()
        g = common.load_source("gate_for_prune", str(OPS.parents[2] / "regatta/bin/gate"))
        seen = []

        def run(cmd, input=None, **kw):
            if cmd[0] == "claude-stand-in":   # its table's name asks git where it lies
                seen.append((cmd, input))
            return SimpleNamespace(stdout=json.dumps({"structured_output": {"1": {"label": "prune", "reason": "%s did" % self.main}}, "total_cost_usd": 0.04}), stderr="")
        self.stub(ops, "gate_module", lambda: g)
        self.stub(g, "claude_env", lambda repo=None: {})
        self.stub(g, "subprocess", SimpleNamespace(run=run, TimeoutExpired=subprocess.TimeoutExpired))
        with patch.dict(os.environ, {"GATE_LOG": str(self.root / "gate.jsonl"), "CLAUDE_BIN": "claude-stand-in"}):
            self.assertEqual(self.acts(), [(1, "pruned")])
        self.assertEqual(len(seen), 1, seen)
        cmd, said = seen[0]
        self.assertIn("sonnet", cmd)
        self.assertIn(P.CONTEXT, said)
        self.assertIn('"diff": "-old\\n+new"', said)   # its lines stay apart: the item is one line of JSON


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
