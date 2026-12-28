"""`ops bound` shared reversible close, R10 logbook fence and recovery cases (ops-prune S1), and the recurring prune (S2).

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
B = ops.ops_bound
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

        # pruned holds() requires `pruned` label and rejects `fixed`/`expired`; removing/adding drops owed comment
        for bad_labels in ([{"name": "bug"}, {"name": "latent"}],
                           [{"name": "bug"}, {"name": "latent"}, {"name": "pruned"}, {"name": "fixed"}],
                           [{"name": "bug"}, {"name": "latent"}, {"name": "pruned"}, {"name": "expired"}]):
            self.setUp()
            self.issue(1, age=30, cls="B", labels=["latent"])
            self.refuse_write = "comments$"
            self.close_via_writer(1, B.PRUNED, day=20)
            self.refuse_write = None
            self.issues[1]["labels"] = bad_labels
            self.run_at(20.1)
            self.assertEqual((1 in self.comments, B.load_state(ops.OPS, "ex/log")["owed"]), (False, {}))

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
                self.assertNotIn(B.PRUNED, self.state(1)[1])
                self.assertIn(race_label, self.state(1)[1])
                saved = B.load_state(ops.OPS, "ex/log")
                self.assertEqual((saved[B.PRUNED], saved["owed"]), ({}, {}))
                counts, _ = self.run_at(20.1, write=False, code=0)
                self.assertEqual(counts["demo"]["pruned"], 0)
                code, said = self.undo(20.1)
                self.assertEqual((code, self.state(1)[0]), (0, "closed"), said)
                self.seen(1, T0 + 20 * DAY + 600)
                self.run_at(20.2, code=0)
                self.assertEqual(self.state(1)[0], "closed")
                self.assertIn(race_label, self.state(1)[1])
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
            "client-*/../secret",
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
        self.assertEqual(self.prunes(8), [(1, "would")])
        self.arm, self.armed_at = True, None
        self.assertEqual((self.prunes(30), self.writes), ([], []))   # no clock has started
        self.armed_at = T0 + 30 * DAY
        self.assertEqual((self.prunes(36.9), self.prunes(37)), ([], [(1, "pruned")]))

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

    def test_unarmed_bound_reads_nothing_of_s13(self):
        self.recurring()
        self.armed_at = None
        self.intake(skip="HTTP 502")
        self.assertEqual((self.prunes(8), self.prunes(8, write=False)), ([], []))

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


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
