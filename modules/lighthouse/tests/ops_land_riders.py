#!/usr/bin/env python3
"""lighthouse's lib/ops_land.py, the issue loop's S23: a fix's pull request names the related bugs its run fixed
(`Covers:`) or found one defect with its lead (`Duplicate:`), and on the lead's own proof the desk closes each, with its
own comment and state reason, at most helm/bug-group-max of them, and only those the starter's marker on the lead
lists; a `Left:` one, one on another file, a failed one, one in another repo or one off the marker stays open; no
proof, no close; the lead closes only once each named ref is settled, an unread rider or cap waiting for the next pass;
a closed rider is watched for a reopen as its lead is. A claim in its key form resolves through the marker's keys
(claim-lines-edges), and a hand-seeded fix's `Lead:` line closes its own bug on its proof (hand-seed-close). Any other
merged pull request's `Covers:` lines close the bugs they name on its proof (S27).
A stand-in for bin/ops (`o`): GitHub's answers from dicts, every write recorded. No network, no config dir.
    python3 modules/lighthouse/tests/ops_land_riders.py"""
import datetime
import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import ops_land  # noqa: E402

os.environ["USAGE_DATA"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "no-such-usage-dir")
fails = 0
LOG, TARGET, LANDED = "ex/log", "ex/demo", "a" * 40
T0 = 1_765_000_000
BOT, OWNER, BRANCH = "machine-acct", "owner-acct", "claude/h/2026-12-01-bl-bug-12-x"


def check(got, want, label):
    global fails
    if got == want:
        print("  ok   %s" % label)
    else:
        print("  FAIL %s: expected [%s] got [%s]" % (label, want, got))
        fails += 1


def iso(t):
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def head(n, where="modules/demo/bin/parse.py near split()", repo="demo"):
    return "Repo: %s\nWhere: %s\nSize: s\nAuto: yes\nReversible: yes\nDone means: fixed\nKey: k%d\n\nprose" % (repo, where, n)


class Common:
    def __init__(self):
        self.cfg, self.why = {}, None

    def config_read(self, name):
        v = self.cfg.get(name)
        return (None, self.why) if self.why else ([v], None) if v is not None else (None, None)

    def cost_text(self, c):
        return "$%.2f" % c


class O:
    """bin/ops as ops_land reads it: its GitHub reads and writes, its labels, its core."""
    FAILED, AUTO, TAKEABLE = "ops:failed", "ops:auto", "ops:takeable"
    ALARM_KINDS = ("contact", "stall", "deadman", "budget", "override")

    class Refused(Exception):
        pass

    def __init__(self, body, runs, holds=(LANDED,), carried=(13, 14, 16, 17, 19)):
        self.common, self.writes, self.comments, self.refuse, self.pulls = Common(), [], {}, set(), {}
        self.reopens = {}   # {issue: when a person last reopened it}
        # the starter's marker on the lead: the seed branch and one Rider line each, the machine account's
        self.comments[12] = [marker(carried)] if carried is not None else []
        self.issues = {12: self.issue(12, head(12, where="modules/demo/bin/parse.py:40"), ["bug", "ops:auto"])}
        for n, labels, where, repo in ((13, ["bug"], None, "demo"), (14, ["bug", "ops:takeable"], None, "demo"),
                                       (15, ["bug"], None, "demo"), (16, ["bug"], "modules/demo/bin/other.py", "demo"),
                                       (17, ["bug", "ops:failed"], None, "demo"), (19, ["bug"], None, "other")):
            self.issues[n] = self.issue(n, head(n, **({"where": where} if where else {}), repo=repo), labels)
        self.pr = {"number": 7, "merged": True, "state": "closed", "merge_commit_sha": LANDED, "merged_at": iso(T0),
                   "html_url": "https://github.com/ex/demo/pull/7", "body": body, "head": {"ref": BRANCH},
                   "base": {"ref": "main"}}
        self.runs, self.holds = runs, set(holds) | {"main"}

    @staticmethod
    def issue(n, body, labels):
        return {"number": n, "state": "open", "repository_url": "https://api.github.com/repos/" + LOG, "body": body,
                "labels": [{"name": x} for x in labels]}

    def epoch(self, s):
        try:
            return datetime.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc).timestamp()
        except (TypeError, ValueError):
            return None

    def gh_json(self, path, jq=None):
        if path.startswith("repos/%s/issues/" % LOG):
            n = int(path.rsplit("/", 1)[1])
            if n in self.refuse:
                raise self.Refused("HTTP 502")
            if n not in self.issues:
                raise self.Refused("HTTP 404")
            return self.issues[n]
        if path == "repos/%s/pulls/7" % TARGET:
            return self.pr
        if path.startswith("repos/%s/pulls/" % TARGET) and int(path.rsplit("/", 1)[1]) in self.pulls:
            return self.pulls[int(path.rsplit("/", 1)[1])]
        if "/compare/" in path:
            return {"status": "ahead" if path.rsplit("...", 1)[1] in self.holds else "behind"}
        if "/actions/workflows/" in path:
            return {"workflow_runs": self.runs}
        if "/actions/runs/" in path:
            run = next(r for r in self.runs if "/runs/%s/" % r["id"] in path)
            return {"jobs": [{"name": "check", "conclusion": run["conclusion"]}]}
        raise self.Refused("unread: " + path)

    def gh_lines(self, path, paginate=True):
        if "/pulls?" in path:   # hand-seed-close's look: a target's pull requests, the most recently updated first
            if path in self.refuse:
                raise self.Refused("HTTP 502")
            return list(self.pulls.values()) if path.startswith("repos/%s/" % TARGET) else []
        n = int(path.split("/issues/")[1].split("/")[0])
        if "/events" in path:
            if ("events", n) in self.refuse:
                raise self.Refused("HTTP 502")
            return [{"event": "closed", "created_at": iso(T0 + 10**6)}] + [
                {"event": "reopened", "created_at": iso(t)} for t in self.reopens.get(n, ())]
        if ("comments", n) in self.refuse:
            raise self.Refused("HTTP 502")
        return list(self.comments.get(n, []))

    def gh_write(self, method, path, body):
        self.writes.append((method, path, body))
        n = int(path.split("/issues/")[1].split("/")[0])
        if method == "POST" and path.endswith("/comments"):
            self.comments.setdefault(n, []).append(body)
        elif method == "PATCH":
            self.issues[n]["state"] = body["state"]


def marker(ns, who=BOT, branch=BRANCH, edited=False):
    """A riders marker as GitHub's comments API gives it: `created_at` and `updated_at` alike unless EDITED."""
    return {"user": {"login": who}, "body": "Riders: this fix run carries the bugs below.\n\n<!-- helm-riders: %s -->\n%s"
            % (branch, "\n".join("Rider: %s#%d [k%d]" % (LOG, n, n) for n in ns)),
            "created_at": "2026-12-01T10:00:00Z", "updated_at": "2026-12-01T11:00:00Z" if edited else "2026-12-01T10:00:00Z"}


def mkpass(o, now, arm, bugs):
    p = ops_land.Pass(o, now, arm, bugs)
    p.trusted = (BOT, OWNER)   # land() sets it from the registry's machine_account and the owner's login
    return p


def run(n, conclusion, head_sha, at):
    return {"id": n, "run_number": n, "run_attempt": 1, "event": "schedule", "head_branch": "main", "status": "completed",
            "conclusion": conclusion, "head_sha": head_sha, "created_at": iso(at), "html_url": "https://ci/run/%d" % n}


def lead():
    return {"slug": LOG, "number": 12, "repo": "log", "target": "demo", "state": "linked", "pr": 7,
            "pr_url": "https://github.com/ex/demo/pull/7", "branch": BRANCH, "base": "main",
            "taken_at": T0 - 86400, "since": T0 - 86400,
            "done": {"taken comment": True, "pr label": True, "linked comment": True}}


BODY = "\n".join(["Fixed the parser.", "", "Covers: ex/log#12 [k12]", "Covers: ex/log#13 [k13]",
                  "Duplicate: ex/log#14 of ex/log#12", "Left: ex/log#15 — another defect",
                  "Covers: ex/log#16 [k16]", "Covers: ex/log#17 [k17]", "Covers: other/repo#18 [k18]",
                  "Covers: ex/log#19 [k19]", "  Covers: ex/log#15 [k15]", "Duplicate: ex/log#15 of ex/log#99"])


def closes(o):
    return sorted((int(p.split("/")[-1]), b.get("state_reason")) for m, p, b in o.writes if m == "PATCH")


print("named: what a merged body names, the lead's logbook alone")
check(ops_land.named(BODY, LOG, 12), [["covers", 13], ["duplicate", 14], ["covers", 16], ["covers", 17], ["covers", 19]],
      "Covers and Duplicate of the lead, in body order; never the lead, a Left, an indented line, another repo or a "
      "Duplicate of another bug")
check(ops_land.where_files("modules/demo/bin/parse.py:40 (split); `modules/demo/bin/other.py`, modules/*/tests/x.sh"),
      ["modules/demo/bin/parse.py", "modules/demo/bin/other.py"], "where_files: paths in order, a glob is none")
for where, want in (("Mac/Linux: modules/x/bin/y.py", ["modules/x/bin/y.py"]),
                    ("S10/S19 starter, modules/helm/bin/backlog_start.py", ["modules/helm/bin/backlog_start.py"]),
                    ("and/or read/write in the parser", []),
                    ("modules/x/y.py/ near the top", ["modules/x/y.py"]),
                    ("modules/helm/bin/backlog (the reader)", ["modules/helm/bin/backlog"]),
                    ("bin/parse.py:40:3, ./tools/x.sh#L4. See https://example.com/a/b.py", ["bin/parse.py", "tools/x.sh"]),
                    ("1.5/2.0 or ../up/x.py", [])):
    check(ops_land.where_files(where), want, "where_files(%r): file-like words only" % where)
check(ops_land.named("Covers: ex/log#13\nCovers: ex/log#14 []\nCovers: ex/log#15 [k15]", LOG, 12), [["covers", 13], ["covers", 15]],
      "a Covers line's key is optional, as the brief's Rider line's is; an empty one is no line")
check(ops_land.named("Duplicate: ex/log#14 [k14] of ex/log#12\nDuplicate: ex/log#15 [k15]", LOG, 12), [["duplicate", 14]],
      "a Duplicate line may carry the rider's key before `of <lead>`; one with no `of <lead>` names nothing")

print("no proof: the lead waits, and no rider is touched")
o = O(BODY, runs=[])
bugs = {"log#12": lead()}
p = mkpass(o, T0 + 3600, True, bugs)
p.one("log#12", bugs["log#12"], TARGET)
check((bugs["log#12"]["state"], sorted(bugs), closes(o)), ("landed", ["log#12"], []), "the lead landed, waiting; nothing closed")
check(bugs["log#12"]["lead_head"], {"repo": "demo", "file": "modules/demo/bin/parse.py", "key": "k12", "related": None},
      "…its head read at the merge")

print("the lead's proof closes it and each bug its body names, on the same proof")
o.runs = [run(5, "success", "main", T0 + 7200)]
# 14 the desk labelled takeable and follows: it is that entry the close takes, never a second one
bugs["log#14"] = taken = {"slug": LOG, "number": 14, "repo": "log", "target": "demo", "state": "takeable",
                          "since": T0 - 9000, "verdict_ts": T0 - 9000, "noted": {"x": "y"}}
p = mkpass(o, T0 + 8000, True, bugs)
p.one("log#12", bugs["log#12"], TARGET)
check(closes(o), [(12, "completed"), (13, "completed"), (14, "duplicate")],
      "the lead and its fixed rider close as completed, the duplicate as duplicate")
check([o.issues[n]["state"] for n in (15, 16, 17, 19)], ["open"] * 4,
      "Left, another file, ops:failed and another target stay open")
check((bugs["log#13"]["state"], bugs["log#13"]["lead"], bugs["log#13"]["role"], bugs["log#14"] is taken,
       taken["state"], taken["lead"], "verdict_ts" in taken), ("closed", "log#12", "covers", True, "closed", "log#12", False),
      "each rider is followed, closed, as the lead's; a followed candidate is the same entry")
c13, c14 = o.comments[13][0]["body"], o.comments[14][0]["body"]
check(("Closed on proof with ex/log#12" in c13, "https://ci/run/5" in c13, "<!-- ops-desk: log#13 close comment:0 -->" in c13),
      (True, True, True), "the fixed rider's own comment: the lead, the proof, its marker")
check(c14.startswith("Closed as a duplicate of ex/log#12"), True, "the duplicate's comment names the lead")
rode = bugs["log#12"]["rode"]
check((rode["ex/log#13"], rode["ex/log#14"], rode["ex/log#16"], rode["ex/log#17"], rode["ex/log#19"]),
      ("covers", "duplicate", "refused: its Where names another file, and no Related line links it to the lead",
       "refused: labelled ops:failed",
       "refused: another target"), "the lead keeps each named ref's outcome")
check(sorted((e["key"], e["event"]) for e in p.events if e["event"] in ("rides", "rider refused")),
      [("log#12", "rider refused"), ("log#12", "rider refused"), ("log#12", "rider refused"),
       ("log#13", "rides"), ("log#14", "rides")], "rides and refusals are events")
n = len(o.writes)
p = mkpass(o, T0 + 9000, True, bugs)
for k in sorted(bugs):
    p.one(k, bugs[k], TARGET)
check(len(o.writes), n, "a later pass writes nothing again")

print("a closed rider that reopens is followed as the lead's reopen is")
o.runs = [run(6, "failure", "red", T0 + 90000), run(5, "success", "main", T0 + 7200)]
o.holds = {"red"}   # the red's range holds the landed commit, the green before it does not
p = mkpass(o, T0 + 91000, True, bugs)
p.one("log#13", bugs["log#13"], TARGET)
check((o.issues[13]["state"], bugs["log#13"]["state"], bugs["log#13"]["reopened"]), ("open", "landed", 1),
      "main red over the merge: the rider reopened by the desk, followed again")
check(any("Reopened: main's scheduled check failed" in c["body"] for c in o.comments[13]), True, "…with its comment")
bugs["log#14"]["state"] = "closed"
o.issues[14]["state"] = "open"   # a person reopened it
p.one("log#14", bugs["log#14"], TARGET)
check(bugs["log#14"]["state"], "gone", "a rider a person reopened is theirs, as a lead is")

print("helm/bug-group-max holds the closes; a value that does not read waits, closing nothing")
for cap, want in (("1", [(12, "completed"), (13, "completed")]), ("x", []), ("\u00b2", []),
                  (None, [(12, "completed"), (13, "completed"), (14, "duplicate")])):
    o = O(BODY, runs=[run(5, "success", "main", T0 + 7200)])
    if cap is not None:
        o.common.cfg[ops_land.GROUP_KEY] = cap
    bugs = {"log#12": lead()}
    mkpass(o, T0 + 8000, True, bugs).one("log#12", bugs["log#12"], TARGET)
    check(closes(o), want, "cap %r" % (cap or "unset (the default, 4)"))
    if not want:
        check(("rode" in bugs["log#12"] and bugs["log#12"]["rode"], bugs["log#12"]["state"]), ({}, "landed"),
              "…nothing recorded for cap %r: the lead waits" % cap)
c = Common()
check(ops_land.read_group_max(c), (4, None), "read_group_max: the default is 4")
for v, want in (("3", 3), ("0", 0), ("\u00b2", None), ("x", None), ("-1", None)):
    c.cfg[ops_land.GROUP_KEY] = v
    check(ops_land.read_group_max(c)[0], want, "read_group_max(%r): ASCII digits alone" % v)
c.why = "a placeholder"
check(ops_land.read_group_max(c)[0], None, "read_group_max: a config read that fails is unread, never 0")

print("an unread cap or rider is judged on a later pass, and the lead closes after its riders")
o = O(BODY, runs=[run(5, "success", "main", T0 + 7200)])
o.common.why = "a placeholder"
bugs = {"log#12": lead()}
mkpass(o, T0 + 8000, True, bugs).one("log#12", bugs["log#12"], TARGET)
check((closes(o), bugs["log#12"].get("rode")), ([], {}), "the cap unread: nothing refused, the lead open")
o.common.why, o.refuse = None, {13}
mkpass(o, T0 + 8600, True, bugs).one("log#12", bugs["log#12"], TARGET)
check((closes(o), "ex/log#13" in bugs["log#12"]["rode"], bugs["log#12"]["state"]), ([(14, "duplicate")], False, "landed"),
      "issue 13 unread: 14 closes, 13 is unjudged, and the lead waits for it")
o.refuse = set()
p = mkpass(o, T0 + 9200, True, bugs)
p.one("log#12", bugs["log#12"], TARGET)
check((closes(o), bugs["log#12"]["state"]), ([(12, "completed"), (13, "completed"), (14, "duplicate")], "closed"),
      "read again: 13 closes, then the lead")
o = O(BODY, runs=[run(5, "success", "main", T0 + 7200)])
bugs = {"log#12": lead()}
o.refuse = {("comments", 12)}
mkpass(o, T0 + 8000, True, bugs).one("log#12", bugs["log#12"], TARGET)
check((closes(o), bugs["log#12"].get("rode"), "carried" in bugs["log#12"]), ([], {}, False),
      "the lead's comments unread: nothing judged, nothing closed")
o = O(BODY, runs=[run(5, "success", "main", T0 + 7200)])
bugs = {"log#12": lead()}
o.issues[13]["state"] = "closed"
p = mkpass(o, T0 + 8000, True, bugs)
p.tried = lambda b, name: False
real = p.act
p.act = lambda key, b, name, *a, **kw: False if key == "log#14" and name.startswith("close:") else real(key, b, name, *a, **kw)
p.one("log#12", bugs["log#12"], TARGET)
check((closes(o), bugs["log#14"]["state"], bugs["log#12"]["state"]), ([], "landed", "landed"),
      "a rider's close that failed holds the lead's, 13 (closed by a person) refused for good")
bugs["log#14"]["tries"] = {"close:0": [T0 - 3 * 86400, T0, 2]}
p = mkpass(o, T0 + 8000 + ops_land.WRITE_RETRY, True, bugs)
p.act = lambda key, b, name, *a, **kw: False if key == "log#14" and name.startswith("close:") else real(key, b, name, *a, **kw)
p.one("log#12", bugs["log#12"], TARGET)
check(closes(o), [(12, "completed")], "…until the rider's close is spent: then the lead closes")

print("only the riders the starter's marker lists ride: the machine account's or the owner's, of the seed branch")
for label, comments in (("no marker", []), ("a stranger's marker", [marker((13, 14), who="someone")]),
                        ("another branch's marker", [marker((13, 14), branch="claude/h/2026-11-01-bl-bug-12-x")])):
    o = O(BODY, runs=[run(5, "success", "main", T0 + 7200)], carried=None)
    o.comments[12] = comments
    bugs = {"log#12": lead()}
    mkpass(o, T0 + 8000, True, bugs).one("log#12", bugs["log#12"], TARGET)
    check((closes(o), bugs["log#12"]["rode"]["ex/log#13"]), ([(12, "completed")], "refused: not on the lead's riders marker"),
          "%s: every named ref refused for good, the lead closes alone" % label)
o = O(BODY, runs=[run(5, "success", "main", T0 + 7200)], carried=(13,))
o.comments[12].append(marker((13, 14), who=BOT))   # a newer marker by the machine account, as a build could post one
bugs = {"log#12": lead()}
mkpass(o, T0 + 8000, True, bugs).one("log#12", bugs["log#12"], TARGET)
check((closes(o), bugs["log#12"]["rode"]["ex/log#14"], bugs["log#12"]["carried"]),
      ([(12, "completed"), (13, "completed")], "refused: not on the lead's riders marker", ["ex/log#13"]),
      "a named bug the start never carried stays open; the oldest marker is the record, a newer one adds no rider")
check(ops_land.marker_riders([{"user": {"login": "someone"}, "body": marker((13, 14))["body"]}, marker((13,)),
                              marker((13, 14, 16))], BRANCH, (BOT,)), [(LOG, 13, "k13")],
      "  marker_riders: the oldest trusted marker of the branch, a stranger's before it skipped")
# review round desk2: the machine account could PATCH the starter's marker to list more riders; an edited oldest marker
# is no record, and the next one (which a build could have posted) never stands in for it
check(ops_land.marker_riders([marker((13, 14), edited=True), marker((13,))], BRANCH, (BOT,)), [],
      "  marker_riders: an edited oldest marker gives no riders, and a later one does not stand in")
unstamped = marker((13,)); del unstamped["updated_at"]
check(ops_land.marker_riders([unstamped], BRANCH, (BOT,)), [], "  marker_riders: one with no updated_at reads as edited")
o = O(BODY, runs=[run(5, "success", "main", T0 + 7200)])
o.comments[12] = [marker((13, 14), edited=True)]
bugs = {"log#12": lead()}
mkpass(o, T0 + 8000, True, bugs).one("log#12", bugs["log#12"], TARGET)
check((closes(o), bugs["log#12"]["rode"]["ex/log#13"]), ([(12, "completed")], "refused: not on the lead's riders marker"),
      "an edited marker: every named rider refused, the lead closes alone")

print("a rider whose own entry ended with no attempt rides; one taken on its own road does not")
o = O(BODY, runs=[run(5, "success", "main", T0 + 7200)])
bugs = {"log#12": lead(), "log#13": {"slug": LOG, "number": 13, "repo": "log", "target": "demo", "state": "gone",
                                     "gone_at": T0 - 5000, "why": "no longer labelled takeable, and nothing took it"},
        "log#14": {"slug": LOG, "number": 14, "repo": "log", "target": "demo", "state": "gone", "taken_at": T0 - 9000}}
mkpass(o, T0 + 8000, True, bugs).one("log#12", bugs["log#12"], TARGET)
check((closes(o), bugs["log#13"]["state"], "gone_at" in bugs["log#13"], bugs["log#12"]["rode"]["ex/log#14"]),
      ([(12, "completed"), (13, "completed")], "closed", False, "refused: followed on its own road"),
      "gone with no take and no pull request: it rides; gone after a take: refused")

print("S24: a rider on another file rides when a Related line links it to its lead, either way")
for body, want in (("Repo: demo\nKey: k20\n\nRelated: issue [k12] (#12)\n\nprose", {"key": "k12", "number": 12}),
                   ("Repo: demo\n\nRelated: #12", {"key": None, "number": 12}),
                   ("Repo: demo\n\nprose\nRelated: #12", None), ("Repo: demo\nRelated: #12\n\nprose", None),
                   ("Repo: demo\n\nRelated: issue [k12]", None), ("Repo: demo\n\nRelated: other/log#12", None), ("", None)):
    check(ops_land.related_of(body), want, "related_of(%r): the evidence's first line alone, in todo-md's shape" % body)


def linked_body(n, line, where="modules/demo/bin/other.py"):
    return head(n, where=where).replace("\n\nprose", "\n\n%s\n\nprose" % line)


o = O("\n".join(["Covers: ex/log#20 [k20]", "Covers: ex/log#21 [k21]", "Covers: ex/log#22 [k22]", "Covers: ex/log#23 [k23]"]),
      runs=[], carried=(20, 21, 22, 23))
o.issues[12] = O.issue(12, linked_body(12, "Related: issue [k23] (#23)", where="modules/demo/bin/parse.py:40"),
                       ["bug", "ops:auto"])                                       # the lead names 23
o.issues[20] = O.issue(20, linked_body(20, "Related: issue [k12] (#12)"), ["bug"])   # names the lead by key and number
o.issues[21] = O.issue(21, linked_body(21, "Related: #12"), ["bug"])                 # by number alone
o.issues[22] = O.issue(22, linked_body(22, "Related: issue [k99] (#99)"), ["bug"])   # another bug: no link
o.issues[23] = O.issue(23, head(23, where="modules/demo/bin/other.py"), ["bug"])
bugs = {"log#12": lead()}
mkpass(o, T0 + 3600, True, bugs).one("log#12", bugs["log#12"], TARGET)
check(bugs["log#12"]["lead_head"], {"repo": "demo", "file": "modules/demo/bin/parse.py", "key": "k12",
                                    "related": {"key": "k23", "number": 23}}, "the lead's head and its Related line, read at the merge")
o.runs = [run(5, "success", "main", T0 + 7200)]
mkpass(o, T0 + 8000, True, bugs).one("log#12", bugs["log#12"], TARGET)
check(closes(o), [(12, "completed"), (20, "completed"), (21, "completed"), (23, "completed")],
      "a rider naming its lead, and one its lead names, close on the lead's proof though their Where names another file")
check((bugs["log#12"]["rode"]["ex/log#22"], o.issues[22]["state"]),
      ("refused: its Where names another file, and no Related line links it to the lead", "open"),
      "a Related line to another bug links nothing: refused, open")
o = O("Covers: ex/log#20 [k20]", runs=[run(5, "success", "main", T0 + 7200)], carried=(13,))
o.issues[20] = O.issue(20, linked_body(20, "Related: #12"), ["bug"])
bugs = {"log#12": lead()}
for t in (T0 + 3600, T0 + 8000):
    mkpass(o, t, True, bugs).one("log#12", bugs["log#12"], TARGET)
check((o.issues[20]["state"], 20 in [n for n, _ in closes(o)]), ("open", False),
      "a linked bug the starter's marker does not list stays open: the link widens the file check, never the marker")

print("claim-lines-edges: a key-form claim resolves through the starter's marker, every host's record")
MARKS = [(LOG, 13, "k13"), (LOG, 14, "k14"), (LOG, 18, None)]
check(ops_land.claims("Covers: issue [k13]\nDuplicate: issue [k14] of issue [k12]", LOG, 12, MARKS, "k12"),
      ([["covers", 13], ["duplicate", 14]], []), "key-form Covers and Duplicate, the lead's key from its own head")
check(ops_land.claims("Duplicate: issue [k14] of ex/log#12\nDuplicate: ex/log#13 [k13] of issue [k12]", LOG, 12, MARKS, "k12"),
      ([["duplicate", 14], ["duplicate", 13]], []), "  a ref and a key mixed across `of`")
check(ops_land.named("Left: issue [k13] — still broken\nCovers: ex/log#13 [k13]\nCovers: issue [k14]", LOG, 12, MARKS),
      [["covers", 14]], "a key-form Left first decides its bug: the older Covers of it names nothing")
check(ops_land.named("Left: issue [k16] — same cause as issue [k13]\nCovers: issue [k13]", LOG, 12, MARKS + [(LOG, 16, "k16")]),
      [["covers", 13]], "  a key inside a Left line's why decides nothing (round-6 review)")
check(ops_land.named("Left: ex/log#16, [k13] — both still broken\nCovers: ex/log#13", LOG, 12, MARKS),
      [], "  the list right after the keyword decides each bug it names")
check(ops_land.named("Duplicate: issue [k13] of issue [k99]\nCovers: issue [k13]", LOG, 12, MARKS + [(LOG, 99, "k99")], "k12"),
      [], "  a Duplicate of another bug decides its own bug, names nothing")
check(ops_land.claims("Left: issue [kzz] — filed for later\nCovers: issue [k13]\nCovers: ex/log#18\nCovers: ex/log#14",
                      LOG, 12, MARKS), ([["covers", 13], ["covers", 14]], ["kzz"]),
      "a key the marker does not map: a rider it gives no key for (18) is named no more; keyed ones are")
check(ops_land.claims("Covers: issue [k13]", LOG, 12, None), ([], ["k13"]), "  no marker read: a key resolves nothing")
# round desk1: the body pr ready writes for test_pr.sh's covers case, every Left in its resolved `<ref> [<key>]` form
PRBODY = "\n".join(["Fixed.", "", "Covers: ex/log#6 [rider-a]", "Duplicate: ex/log#7 [rider-b] of ex/log#5",
                    "Left: ex/log#8 [rider-c] — not this file", "Left: ex/log#9 [rider-d] — another cause"])
PRMARKS = [(LOG, 6, "rider-a"), (LOG, 7, "rider-b"), (LOG, 8, "rider-c"), (LOG, 9, "rider-d")]
check(ops_land.needs_marker(PRBODY), False, "pr ready's resolved body: every key follows its ref, no marker read")
check(ops_land.claims(PRBODY, LOG, 5, None, "lead-k"), ([["covers", 6], ["duplicate", 7]], []),
      "  a Left's ref-carried key is decided by its ref: the Covers and Duplicate stand, no marker read")
check(ops_land.claims(PRBODY, LOG, 5, PRMARKS, "lead-k"), ([["covers", 6], ["duplicate", 7]], []), "  …and with one read")
check(ops_land.claims("Covers: ex/log#5 [k5]\nLeft: ex/log#7 [k7] — not this file", LOG, 1, None, "lead"),
      ([["covers", 5]], []), "  a Covers beside a ref-and-key Left, no marker")
check(ops_land.claims("Left: ex/log#8 [k8], [k13] — both open\nCovers: ex/log#13\nCovers: ex/log#6", LOG, 5, None),
      ([], ["k13"]), "  a bare key beside a ref-carried one still goes through the marker: unread, nothing named")
check(ops_land.claims("Covers: ex/log#13 of other/x#5\nCovers: ex/log#16", LOG, 12, None, "k12"),
      ([["covers", 16]], []), "a `Covers: … of <ref elsewhere>` names nothing: an `of` written, whatever it resolves to")
check((ops_land.needs_marker("Covers: ex/log#13 [k13]\nLeft: ex/log#15 — x"), ops_land.needs_marker("Covers: issue [k13]"),
       ops_land.needs_marker("Left: ex/log#8, [k13] — x"), ops_land.needs_marker("prose [k13]")), (False, True, True, False),
      "needs_marker: only a claim line holding a key no ref carries")
KBODY = "Fixed.\n\nCovers: issue [k13]\nDuplicate: issue [k14] of issue [k12]\nLeft: issue [k16] — another file"
o = O(KBODY, runs=[run(5, "success", "main", T0 + 7200)])
o.refuse = {("comments", 12)}
bugs = {"log#12": lead()}
mkpass(o, T0 + 8000, True, bugs).one("log#12", bugs["log#12"], TARGET)
check((closes(o), "named" in bugs["log#12"]), ([], False), "the marker unread: nothing named yet, nothing closed")
o.refuse = set()
mkpass(o, T0 + 8600, True, bugs).one("log#12", bugs["log#12"], TARGET)
check((closes(o), bugs["log#12"]["carried"]), ([(12, "completed"), (13, "completed"), (14, "duplicate")],
                                              ["ex/log#13", "ex/log#14", "ex/log#16", "ex/log#17", "ex/log#19"]),
      "read again: the key-form riders close on the lead's proof, through the marker read once")
check(o.issues[16]["state"], "open", "  the key-form Left stays open")
o = O(KBODY.replace("[k13]", "[k99]") + "\nCovers: ex/log#13", runs=[run(5, "success", "main", T0 + 7200)])
o.comments[12] = [{"user": {"login": BOT}, "body": "<!-- helm-riders: %s -->\nRider: %s#13\nRider: %s#14 [k14]" % (BRANCH, LOG, LOG),
                   "created_at": "2026-12-01T10:00:00Z", "updated_at": "2026-12-01T10:00:00Z"}]
bugs = {"log#12": lead()}
p = mkpass(o, T0 + 8000, True, bugs)
p.one("log#12", bugs["log#12"], TARGET)
check((closes(o), [e.get("keys") for e in p.events if e["event"] == "riders unresolved"]),
      ([(12, "completed"), (14, "duplicate")], [["k99", "k16"]]),
      "an unmapped key: the keyless rider it could be stays open, a keyed one closes, the lead closes")

print("hand-seed-close: a hand-seeded fix's own bug closes on its Lead line, on the lead's proof")
check(ops_land.lead_line("Fixed.\n\nLead: ex/log#30 [k30]\n"), ("ex/log", 30, "k30"), "lead_line: the one strict line")
for body in ("Lead: ex/log#30", "Lead: ex/log#30 [k30]\nLead: ex/log#31 [k31]", "Lead: ex/log#30 [k30]\nLead: see above",
             "  Lead: ex/log#30 [k30]", "Closes ex/log#30", ""):
    check(ops_land.lead_line(body), None, "lead_line(%r): none, a second, a keyless or an indented one names no bug" % body)
HB = "claude/h/2026-12-01-fix-parser"


def hand_o(**pr):
    o = O("", runs=[])
    o.issues[30] = O.issue(30, head(30), ["bug"])
    o.issues[30]["created_at"] = iso(T0 - 86400)
    o.common.cfg["helm/logbook-repo"] = LOG
    o.place_of = lambda key, reg: "ok" if key in ("demo", "log") else "not a registry repo"
    o.repo_fenced = lambda key, reg, host: None
    o.pulls[9] = dict({"number": 9, "merged": True, "state": "closed", "merge_commit_sha": LANDED, "merged_at": iso(T0),
                       "html_url": "https://github.com/ex/demo/pull/9", "body": "Fixed.\n\nLead: ex/log#30 [k30]",
                       "head": {"ref": HB, "repo": {"full_name": TARGET}}, "base": {"ref": "main"},
                       "user": {"login": OWNER}}, **pr)
    return o


REPOS = {"log": {"github": LOG}, "demo": {"github": TARGET, "issues": "logbook"}, "nohub": {}}
o, bugs = hand_o(), {}
p = mkpass(o, T0 + 3600, True, bugs)
p.hand({"repos": REPOS}, REPOS, "h")
check((sorted(bugs), bugs.get("log#30", {}).get("hand"), bugs.get("log#30", {}).get("pr"), bugs.get("log#30", {}).get("state")),
      (["log#30"], True, 9, "linked"), "a merged hand fix's Lead line joins its bug, linked to its pull request")
p.one("log#30", bugs["log#30"], TARGET)
check(closes(o), [], "  no proof yet: it waits")
o.runs = [run(5, "success", "main", T0 + 7200)]
p = mkpass(o, T0 + 8000, True, bugs)
p.hand({"repos": REPOS}, REPOS, "h")
p.one("log#30", bugs["log#30"], TARGET)
check((closes(o), bugs["log#30"]["state"], any("/issues/9/labels" in w[1] for w in o.writes)),
      ([(30, "completed")], "closed", False), "on proof it closes as a lead does; no ops:auto label on a hand seed's PR")
check("Closed on proof: its pull request https://github.com/ex/demo/pull/9 merged" in o.comments[30][-1]["body"], True,
      "  its comment names its pull request and the proof")
for label, change in (("another key", {"body": "Lead: ex/log#30 [k99]"}),
                      ("a bl-bug branch", {"head": {"ref": "claude/h/2026-12-01-bl-bug-30-x", "repo": {"full_name": TARGET}}}),
                      ("a fork's branch", {"head": {"ref": HB, "repo": {"full_name": "someone/demo"}}}),
                      ("a stranger's pull request", {"user": {"login": "someone"}}),
                      ("two Lead lines", {"body": "Lead: ex/log#30 [k30]\nLead: ex/log#31 [k31]"}),
                      ("no merge", {"merged_at": None, "merged": False}),
                      ("a merge past HAND_DAYS", {"merged_at": iso(T0 - (ops_land.HAND_DAYS + 1) * 86400)}),
                      ("another logbook", {"body": "Lead: other/log#30 [k30]"})):
    o, bugs = hand_o(**change), {}
    mkpass(o, T0 + 3600, True, bugs).hand({"repos": REPOS}, REPOS, "h")
    check(sorted(bugs), [], "  %s: nothing joins (fails closed)" % label)
for label, fix in (("labelled ops:auto", lambda i: i["labels"].append({"name": "ops:auto"})),
                   ("labelled ops:takeable (review round desk2: the desk's own road)",
                    lambda i: i["labels"].append({"name": "ops:takeable"})),
                   ("an alarm", lambda i: i["labels"].append({"name": "stall"})),
                   ("closed", lambda i: i.update(state="closed")),
                   ("on another target", lambda i: i.update(body=head(30, repo="other"))),
                   ("filed after the merge", lambda i: i.update(created_at=iso(T0 + 3600)))):
    o, bugs = hand_o(), {}
    fix(o.issues[30])
    mkpass(o, T0 + 3600, True, bugs).hand({"repos": REPOS}, REPOS, "h")
    check(sorted(bugs), [], "  a bug %s: nothing joins" % label)
o, bugs = hand_o(), {"log#30": dict(lead(), number=30, pr=8)}
mkpass(o, T0 + 3600, True, bugs).hand({"repos": REPOS}, REPOS, "h")
check(bugs["log#30"]["pr"], 8, "  a bug followed on its own road keeps it")
o, bugs = hand_o(), {}
o.repo_fenced = lambda key, reg, host: "sealed" if key == "log" else None
mkpass(o, T0 + 3600, True, bugs).hand({"repos": REPOS}, REPOS, "h")
check(sorted(bugs), [], "  the logbook's repo fenced here: no look at all")
o, bugs = hand_o(), {}
o.common.cfg.pop("helm/logbook-repo")
mkpass(o, T0 + 3600, True, bugs).hand({"repos": REPOS}, REPOS, "h")
check(sorted(bugs), [], "  no logbook key: no look")
# round desk1: the live registry lists no logbook; bin/ops' extra_repos keys it by its slug, as classify keys its bugs
LIVE = {"demo": {"github": TARGET, "issues": "logbook"}, "nohub": {}}
o, bugs = hand_o(), {}
asked = []
o.repo_fenced = lambda key, reg, host: asked.append(key)
mkpass(o, T0 + 3600, True, bugs).hand({"repos": LIVE}, LIVE, "h")
check((sorted(bugs), bugs.get(LOG + "#30", {}).get("repo"), bugs.get(LOG + "#30", {}).get("state"), asked),
      ([LOG + "#30"], LOG, "linked", []), "the logbook off the registry: its bug joins as `<slug>#<n>`, no fence asked of the slug")
o.runs = [run(5, "success", "main", T0 + 7200)]
p = mkpass(o, T0 + 8000, True, bugs)
check(p.due(LOG + "#30", bugs[LOG + "#30"], {"repos": LIVE}, LIVE, "h"), TARGET, "  …and `due` follows it")
p.one(LOG + "#30", bugs[LOG + "#30"], TARGET)
check(closes(o), [(30, "completed")], "  …and it closes on proof")
for label, reg in (("no `issues` key", {"demo": {"github": TARGET}}),
                   ("`issues` off", {"demo": {"github": TARGET, "issues": "off"}}),
                   ("`issues` another repo", {"demo": {"github": TARGET, "issues": "ex/elsewhere"}})):
    o, bugs, reads = hand_o(), {}, []
    real_lines = o.gh_lines
    o.gh_lines = lambda path, paginate=True, real=real_lines, reads=reads: reads.append(path) or real(path, paginate)
    mkpass(o, T0 + 3600, True, bugs).hand({"repos": reg}, reg, "h")
    check((sorted(bugs), reads), ([], []), "  a target whose bugs the registry routes elsewhere (%s): not read" % label)
check(ops_land.logbook_routed("demo", {"repos": {"demo": {"issues": LOG.upper()}}}, LOG, None), True,
      "logbook_routed: `issues` naming the logbook's own slug routes there")


class ScopeCommon(Common):
    def scope_of_repo(self, key, reg):
        sc = next(iter(reg["scopes"].values()))
        return (next(iter(reg["scopes"])) if key in sc.get("repos", []) else None, None)


SC = ScopeCommon()
for scopes, want, label in (({"a": {"repos": ["demo"], "issues": "logbook"}}, True, "one scope that takes it"),
                            ({"a": {"repos": ["demo"], "issues": "logbook"}, "b": {"repos": ["demo"], "issues": "off"}},
                             False, "two scopes that disagree"),
                            ({"a": {"repos": ["other"], "issues": "logbook"}}, False, "a scope that does not take it")):
    check(ops_land.logbook_routed("demo", {"repos": {"demo": {}}, "scopes": scopes}, LOG, SC), want,
          "  the scopes' `issues` when its row has none: %s" % label)
check(ops_land.logbook_routed("demo", {"repos": {"demo": {}}, "scopes": {"a": {"repos": ["demo"], "issues": "logbook"}}},
                              LOG, Common()), False, "  a scope that does not read routes nothing")
for body in ("Fixed half.\n\nLeft: ex/log#30 [k30] — the Linux half\nLead: ex/log#30 [k30]",
             "Left: issue [k30] — still open\nLead: ex/log#30 [k30]",
             "Left: ex/log#8, ex/log#30 — later\nLead: ex/log#30 [k30]"):
    o, bugs = hand_o(body=body), {}
    mkpass(o, T0 + 3600, True, bugs).hand({"repos": REPOS}, REPOS, "h")
    check(sorted(bugs), [], "  a body whose Left names the Lead's bug joins nothing: %r" % body.splitlines()[-2])
o, bugs = hand_o(body="Left: ex/log#8 [k8] — same cause as ex/log#30\nLead: ex/log#30 [k30]"), {}
mkpass(o, T0 + 3600, True, bugs).hand({"repos": REPOS}, REPOS, "h")
check(sorted(bugs), ["log#30"], "  a Left of another bug, its why naming the lead, takes nothing back")
# review round desk2: the newest word on the bug decides, the first claim line naming it (pr ready writes newest first)
for body, want, label in (
        ("Covers: issue [k30]\nLeft: ex/log#30 [k30] — the Linux half\nLead: ex/log#30 [k30]", ["log#30"],
         "a newer Covers over an older Left of the Lead's bug: it joins"),
        ("Covers: ex/log#30\nLeft: issue [k30] — later\nLead: ex/log#30 [k30]", ["log#30"],
         "  by ref over a key-form Left: it joins"),
        ("Left: ex/log#30 [k30] — the Mac half\nCovers: issue [k30]\nLead: ex/log#30 [k30]", [],
         "  a newer Left over an older Covers: nothing joins")):
    o, bugs = hand_o(body=body), {}
    mkpass(o, T0 + 3600, True, bugs).hand({"repos": REPOS}, REPOS, "h")
    check(sorted(bugs), want, label)

print("S27: a merged pull request's Covers lines close the bugs they name, whoever started its run")
KEYS = "Fixed the parser.\n\nCovers: issue [k30]\nCovers: issue [k31]"


def covers_o(body=KEYS, **pr):
    """hand_o's pull request with a `Covers:` body, its bugs 30 and 31, each on the logbook's list of open bugs."""
    o = hand_o(**dict({"body": body}, **pr))
    o.issues[31] = dict(O.issue(31, head(31, where="modules/demo/bin/other.py"), ["bug"]), created_at=iso(T0 - 86400))
    o.listed, o.reads, inner = (30, 31), [], o.gh_lines

    def lines(path, paginate=True):
        o.reads.append(path)
        if path in o.refuse:
            raise o.Refused("HTTP 502")
        if path.startswith("repos/%s/issues?state=open&labels=bug" % LOG):
            return [o.issues[n] for n in o.listed if o.issues[n]["state"] == "open"]
        return inner(path, paginate)
    o.gh_lines = lines
    return o


def clocked(ticks, fn):
    """FN with the monotonic clock reading TICKS in turn, then 99 for good."""
    it, real = iter(ticks), ops_land.time.monotonic
    ops_land.time.monotonic = lambda: next(it, 99)
    try:
        return fn()
    finally:
        ops_land.time.monotonic = real


def look(o, bugs, cursors, now=T0 + 3600, arm=True, deadline=None):
    p = mkpass(o, now, arm, bugs)
    p.covers({"repos": REPOS}, REPOS, "h", cursors, deadline)
    return p


o, bugs, cur = covers_o(), {}, {}
p = look(o, bugs, cur)
check([(k, b["pr"], b["state"]) for k, b in sorted(bugs.items())], [("log#30", 9, "linked"), ("log#31", 9, "linked")],
      "an untaken bug a merged body names by key joins, linked to that pull request; two on one body")
check((cur["demo"]["done"], cur["demo"]["wait"], cur["demo"]["at"]), ({"9": T0}, {}, T0 - ops_land.COVERS_LAP),
      "  the cursor stands an hour behind the merge, the pull request judged")
for k in sorted(bugs):
    p.one(k, bugs[k], TARGET)
check((closes(o), sum(1 for r in o.reads if "labels=bug" in r)), ([], 1), "  no proof yet: both wait; the open bugs read once")
o.runs = [run(5, "success", "main", T0 + 7200)]
p = look(o, bugs, cur, T0 + 8000)
for k in sorted(bugs):
    p.one(k, bugs[k], TARGET)
check((closes(o), any("/issues/9/labels" in w[1] for w in o.writes), [e["event"] for e in p.events if "covers" in e["event"]]),
      ([(30, "completed"), (31, "completed")], False, []), "on R9's proof each closes; the pull request is not judged twice")
check("Closed on proof: its pull request https://github.com/ex/demo/pull/9 merged" in o.comments[30][-1]["body"], True,
      "  with a taken bug's own comment")
o.runs, o.holds = [run(6, "failure", "r6", T0 + 90000)] + o.runs, {"main", "r6"}
real_json = o.gh_json
o.gh_json = lambda path, jq=None: {"status": "behind"} if path.endswith("...main") and "/compare/" in path else real_json(path, jq)
p = mkpass(o, T0 + 91000, True, bugs)
p.one("log#30", bugs["log#30"], TARGET)
check((bugs["log#30"]["state"], bugs["log#30"].get("reopened"), o.issues[30]["state"], o.issues[31]["state"]),
      ("landed", 1, "open", "closed"), "a red run over the merge reopens it, as a taken bug")

for label, body in (("by ref and key", "Covers: ex/log#30 [k30]"), ("by ref alone", "Covers: ex/log#30"),
                    ("beside a Left of the other", "Covers: issue [k30]\nLeft: issue [k31] — later"),
                    ("a newer Covers over an older Left", "Covers: issue [k30]\nLeft: ex/log#30 — later"),
                    ("beside a ref elsewhere", "Covers: other/log#31\nCovers: issue [k30]"),
                    ("a keyless ref whose own key is not the unknown one beside it", "Covers: issue [k99]\nCovers: ex/log#30"),
                    ("in a CRLF body", "Fixed.\r\n\r\nCovers: issue [k30]\r\n")):
    o, bugs = covers_o(body), {}
    look(o, bugs, {})
    check(sorted(bugs), ["log#30"], "  %s: joins" % label)
for label, body in (("a GitHub closing keyword", "Fixes ex/log#30\nCloses issue [k30]"), ("an indented line", "  Covers: issue [k30]"),
                    ("prose", "Covers: the parser"), ("a Left", "Left: issue [k30] — later"),
                    ("a newer Left over an older Covers", "Left: issue [k30] — later\nCovers: issue [k30]"),
                    ("a line in a fenced block", "Shown:\n```text\nCovers: issue [k30]\n```\nend"),
                    ("one in a fence never closed", "~~~\nCovers: issue [k30]\n```\n"),
                    ("a Duplicate", "Duplicate: ex/log#30 of ex/log#31"), ("another bug's key", "Covers: ex/log#30 [k31]"),
                    ("a key no open bug carries", "Covers: issue [k99]"),
                    ("a keyless ref of no open bug beside an unknown key", "Covers: issue [k99]\nCovers: ex/log#77")):
    o, bugs, cur = covers_o(body), {}, {}
    look(o, bugs, cur)
    check((sorted(bugs), cur["demo"]["done"]), ([], {"9": T0}), "  %s: nothing joins, judged for good" % label)
for label, change in (("an untrusted author's pull request", {"user": {"login": "someone"}}),
                      ("an unmerged pull request", {"merged_at": None, "merged": False}),
                      ("one merged into another branch", {"base": {"ref": "side", "repo": {"default_branch": "main"}}}),
                      ("a starter's fix (S23's road)", {"head": {"ref": "claude/h/2026-12-01-bl-bug-12-x"}})):
    o, bugs = covers_o(**change), {}
    look(o, bugs, {})
    check((sorted(bugs), o.writes), ([], []), "%s closes nothing" % label)
for ref in ("claude/h/2026-12-01-redo-bl-bug-12-x", "side"):
    o, bugs = covers_o(head={"ref": ref}), {}
    look(o, bugs, {})
    check(sorted(bugs), ["log#30", "log#31"], "  %s is no starter's fix: its lines are read" % ref)
for label, fix in (("labelled ops:auto", lambda i: i["labels"].append({"name": "ops:auto"})),
                   ("labelled ops:takeable", lambda i: i["labels"].append({"name": "ops:takeable"})),
                   ("labelled ops:failed", lambda i: i["labels"].append({"name": "ops:failed"})),
                   ("an alarm", lambda i: i["labels"].append({"name": "stall"})),
                   ("on another target", lambda i: i.update(body=head(30, repo="other"))),
                   ("filed after the merge", lambda i: i.update(created_at=iso(T0 + 3600)))):
    o, bugs = covers_o("Covers: ex/log#30"), {}
    fix(o.issues[30])
    p = look(o, bugs, {})
    check((sorted(bugs), [e["event"] for e in p.events]), ([], ["covers refused"]), "  a bug %s: refused, one row" % label)
taken = {"slug": LOG, "number": 30, "repo": "log", "target": "demo", "state": "takeable", "taken_at": T0 - 100}
for label, old in (("taken", taken), ("linked to its own pull request", dict(taken, pr=8, state="linked")),
                   ("another's rider", dict(taken, lead="log#12"))):
    o, bugs = covers_o("Covers: issue [k30]"), {"log#30": dict(old)}
    p = look(o, bugs, {})
    check((bugs["log#30"], [e.get("why") for e in p.events]), (old, ["followed on its own road"]), "a bug %s keeps its road" % label)

# a bug whose first fix did not hold: closed, then reopened by a person, is free for a pull request merged after that reopen
gone = {"slug": LOG, "number": 30, "repo": "log", "target": "demo", "state": "gone", "pr": 5, "landed": "b" * 40,
        "closed_at": T0 - 5000, "gone_at": T0 + 100, "done": {"close comment:0": True}, "lead": "log#12"}
o, bugs = covers_o("Covers: issue [k30]"), {"log#30": dict(gone)}
o.reopens[30] = [T0 - 4000, T0 - 2000]
o.comments[30] = [{"body": ops_land.MARK % ("log#30", "close comment:0")}, {"body": ops_land.MARK % ("log#30", "linked comment")}]
look(o, bugs, {})
o.runs = [run(5, "success", "main", T0 + 7200)]
mkpass(o, T0 + 8000, True, bugs).one("log#30", bugs["log#30"], TARGET)
check((bugs["log#30"]["pr"], bugs["log#30"]["landed"], "lead" in bugs["log#30"], closes(o), len(o.comments[30])),
      (9, LANDED, False, [(30, "completed")], 4), "a second fix of a bug a person reopened joins and closes on its own merge, commented anew")
for label, change in (("merged before that close", {"closed_at": T0 + 50}), ("of that same pull request", {"pr": 9}),
                      ("whose attempt failed", {"state": "failed"})):
    o, bugs = covers_o("Covers: issue [k30]"), {"log#30": dict(gone, **change)}
    look(o, bugs, {})
    check(bugs["log#30"], dict(gone, **change), "  one %s: the entry stands" % label)
for state in ("gone", "closed"):
    for body, road in (("Covers: issue [k30]", lambda p, cur: p.covers({"repos": REPOS}, REPOS, "h", cur)),
                       ("Lead: ex/log#30 [k30]", lambda p, cur: p.hand({"repos": REPOS}, REPOS, "h"))):
        o, bugs = covers_o(body), {"log#30": dict(gone, state=state)}
        o.reopens[30] = [T0 + 50]
        road(mkpass(o, T0 + 3600, True, bugs), {})
        check(bugs["log#30"], dict(gone, state=state), "  one merged before a person reopened it (%s, %s): no proof against that reopen" % (state, body[:5]))
o, bugs, cur = covers_o("Covers: issue [k30]"), {"log#30": dict(gone)}, {}
o.refuse = {("events", 30)}
look(o, bugs, cur)
check((bugs["log#30"], sorted(cur["demo"]["wait"])), (gone, ["9"]), "  the reopen unread: it waits")
o, bugs, cur = covers_o("Covers: ex/log#30\nCovers: ex/log#31"), {"log#30": dict(gone)}, {}
o.refuse = {("events", 30)}
for day in range(4):
    p = look(o, bugs, cur, T0 + 3600 + day * 86400)
check((bugs["log#30"], bugs.get("log#31", {}).get("pr"), cur["demo"]["wait"], [e.get("why") for e in p.events if e["event"] == "covers refused"]),
      (gone, 9, {}, ["its issue does not read"]), "  still unread on the last look: refused, and the other bug joins")
o, bugs = covers_o("Covers: ex/log#30\nCovers: issue [k31]"), {}
o.reopens[30], o.reopens[31] = [T0 + 50], [T0 - 50]
p = look(o, bugs, {})
check((sorted(bugs), [e["why"] for e in p.events if e["event"] == "covers refused"]), (["log#31"], ["reopened after the merge"]),
      "  a bug with no entry, reopened after the merge: refused; one reopened before it joins")

# an earlier fix's markers on the issue, whatever its entry holds or none left: the second fix comments under its own
OLD = [{"body": ops_land.MARK % ("log#30", m)} for m in ("linked comment", "close comment:0", "reopen comment:1")]
for label, had in (("the desk reopened, then a person closed and reopened", {"log#30": dict({k: v for k, v in gone.items() if k != "closed_at"}, reopened=1, gone_at=T0 - 50)}),
                   ("whose entry was pruned", {})):
    o, bugs = covers_o("Covers: issue [k30]"), had
    o.comments[30], o.reopens[30] = list(OLD), [T0 - 40]
    look(o, bugs, {})
    o.runs = [run(5, "success", "main", T0 + 7200)]
    mkpass(o, T0 + 8000, True, bugs).one("log#30", bugs["log#30"], TARGET)
    check((closes(o), len(o.comments[30])), ([(30, "completed")], 5), "  a bug %s: linked and closed with comments of its own" % label)


def landings(unread, passes=3, bad=(None, "Input/output error")):
    """land() itself PASSES times on the owner's pull request, the first UNREAD reads of helm/mention giving BAD, each
    asked by any road: [(bugs followed, unread rows naming it, the cursor's done)] a pass."""
    o, real, reads, out = covers_o("Covers: issue [k30]"), None, [], []
    real = o.common.config_read

    def config_read(name):
        if name != "helm/mention":
            return real(name)
        reads.append(name)
        return bad if len(reads) <= unread else (["@" + OWNER], None)

    with tempfile.TemporaryDirectory() as d:
        o.common.config_read, o.common.CONFIG, o.common.LOG_DIR = config_read, Path(d), Path(d)
        o.common.owner_login = lambda line=None: OWNER if (line or (config_read("helm/mention")[0] or [""])[0]) == "@" + OWNER else None
        o.owner_login = o.common.owner_login
        o.common.read_registry = lambda: ({"repos": REPOS, "machine_account": BOT}, False)
        o.common.host_name, o.armed, o.ops_config = lambda: "h", lambda: (True, None), lambda: ({}, None)
        o.classify_state_file, o.append_verdicts = lambda: Path(d) / "none.json", lambda rows: None
        for i in range(passes):
            events, _said, _code = ops_land.land(o, now=T0 + 3600 + 600 * i)
            st = json.loads(ops_land.state_file(o).read_text(encoding="utf-8"))
            out.append((sorted(st["bugs"]), sum("helm/mention" in str(e.get("why")) for e in events if e["event"] == "unread"),
                        (st["covers"].get("demo") or {}).get("done")))
    return out


check(landings(0, 1), [(["log#30"], 0, {"9": T0})], "land(): the owner's own pull request joins its bug")
check(landings(1, 2), [([], 1, None), (["log#30"], 0, {"9": T0})],
      "the owner's login unread as the pass starts, readable a moment later: nothing is judged, one row says so, the next pass joins it")
check(landings(2), [([], 1, None), ([], 0, None), (["log#30"], 0, {"9": T0})],
      "  unread for two passes: no cursor moves, and it is said once")
check(landings(1, 2, bad=(["@org/team"], None)), [([], 1, None), (["log#30"], 0, {"9": T0})],
      "  a line that names no login (a team): the same")

print("S27: the cursor: a list or an issue that does not read is asked again, and a merge past HAND_DAYS is still found")
LIST, BUGS = "repos/%s/pulls?state=all&sort=updated&direction=desc&per_page=30" % TARGET, "repos/%s/issues?state=open&labels=bug&per_page=100" % LOG


def start(**kw):
    return {"demo": dict({"at": T0 - 500, "done": {}, "wait": {}}, **kw)}


o, bugs, cur = covers_o(), {}, start()
o.refuse = {LIST}
look(o, bugs, cur)
check((bugs, cur), ({}, start()), "the list unread: the cursor stays")
o.refuse = {31}
look(o, bugs, cur)
check((bugs, cur), ({}, start(wait={"9": [T0 + 3600, 1, T0]})), "one of two bugs unread: neither joins, the pull request waits")
o.pulls[10] = dict(o.pulls[9], number=10, body="no claim", merged_at=iso(T0 + 50000))
look(o, bugs, cur, T0 + 60000)
check((cur["demo"]["at"], cur["demo"]["done"], cur["demo"]["wait"]), (T0, {"10": T0 + 50000}, {"9": [T0 + 3600, 2, T0]}),
      "  a later merge judged never moves the cursor past the one owed")
look(o, bugs, cur, T0 + 3601 + ops_land.COVERS_WAIT)
check((sorted(bugs), cur["demo"]["wait"], cur["demo"]["at"]), (["log#30"], {}, T0 + 50000 - ops_land.COVERS_LAP),
      "  still unread two days and three looks on: it is refused, the other joins and the cursor moves")
o, bugs, cur = covers_o(), {}, start(wait={"9": [T0 + 10, 1, T0]})
o.refuse = {31}
look(o, bugs, cur, T0 + 9 * 86400)
check((bugs, cur["demo"]["wait"]), ({}, {"9": [T0 + 10, 2, T0]}), "a desk off for days spends no try: its second look is not the last")
o, bugs, cur = covers_o("Covers: issue [k30]\nCovers: ex/log#777 [k31]"), {}, {}
real_json = o.gh_json


def no_777(path, jq=None):
    if path.endswith("/issues/777"):
        e = o.Refused("HTTP 404")
        e.status = 404
        raise e
    return real_json(path, jq)


o.gh_json = no_777
look(o, bugs, cur)
check((sorted(bugs), cur["demo"]["wait"]), (["log#30"], {}), "a number no issue has holds no other bug back")
bugs, cur, o.refuse = {}, {}, {BUGS}
o.pulls[9]["body"] = "Covers: ex/log#30\nCovers: ex/log#777"
look(o, bugs, cur)
check((bugs, sorted(cur["demo"]["wait"])), ({}, ["9"]), "  but where the logbook itself does not read, a 404 proves nothing")
o, bugs, cur = covers_o(), {}, {}
o.refuse = {BUGS}
look(o, bugs, cur)
check((bugs, cur["demo"]["wait"]), ({}, {"9": [T0 + 3600, 1, T0]}), "the open bugs unread: a key waits")
o, bugs, cur = covers_o(), {}, start()
look(o, bugs, cur, T0 + 20 * 86400)
check(sorted(bugs), ["log#30", "log#31"], "a desk off for 20 days: its cursor still finds the merge")
o, bugs, cur = covers_o(), {}, {}
o.issues[32] = dict(O.issue(32, head(30), ["bug"]), created_at=iso(T0 - 86400))
o.listed = (30, 31, 32)
look(o, bugs, cur)
check(sorted(bugs), ["log#31"], "a key two open bugs carry names neither")
# the crash is a stand-in's: a number of 5,000 digits raises in newer Pythons alone, and the Macs' own 3.9.6 reads it
def crashing(*a, **k):
    raise ValueError("a body no parser takes")


real_claims, ops_land.claims = ops_land.claims, crashing
o, bugs, cur = covers_o(), {}, {}
p = look(o, bugs, cur)
check((bugs, [e["event"] for e in p.events], sorted(cur["demo"]["wait"])), ({}, ["unread"], ["9"]), "a body that crashes the look is its own row and wait")
clocked([1, 1], lambda: look(o, bugs, cur, T0 + 4200, deadline=5))   # put off: what its row named is kept
p = look(o, bugs, cur, T0 + 4800)
check(([e["event"] for e in p.events], cur["demo"]["wait"]["9"]), ([], [T0 + 3600, 2, T0, "ValueError"]), "  said once, not on every pass")
ops_land.claims = real_claims
o, bugs, cur = covers_o(), {}, {}
twins = {"aaa": {"github": TARGET, "issues": "logbook"}, **REPOS}
o.place_of = lambda key, reg: "ok"
mkpass(o, T0 + 3600, True, bugs).covers({"repos": twins}, twins, "h", cur)
check((sorted(bugs), sorted(cur)), (["log#30", "log#31"], ["aaa", "demo"]), "two registry keys on one repo: each has its own cursor")


o, bugs, cur = covers_o(), {}, {}
clocked([1, 1], lambda: look(o, bugs, cur, deadline=5))
check((bugs, cur["demo"]["done"], cur["demo"]["wait"]), ({}, {}, {"9": [None, 0, T0]}), "past its deadline: not judged, no try spent")
look(o, bugs, cur)
check(sorted(bugs), ["log#30", "log#31"], "  and the next look takes it")


def paged(pulls):
    """A desk whose list is PULLS, 30 a page as GitHub pages it; a test changes PULLS between looks."""
    o = covers_o()
    o.asked, inner = [], o.gh_lines

    def lines(path, paginate=True):
        if "/pulls?" not in path:
            return inner(path, paginate)
        n = int(path.split("&page=")[1]) if "&page=" in path else 1
        o.asked.append(n)
        listed = [p for p in pulls if "state=all" in path or p["state"] == "closed"]
        return listed[(n - 1) * 30:n * 30]
    o.gh_lines = lines
    return o


def pull(n, body="", at=T0, upd=None):
    return dict(hand_o().pulls[9], number=n, body=body, merged_at=iso(at), updated_at=iso(upd if upd is not None else at))


many = [pull(100 + i, at=T0 + 9000 - i) for i in range(75)] + [pull(9, "Covers: issue [k30]"), pull(8, at=T0 - 900)]
o, bugs, cur = paged(many), {}, start()
look(o, bugs, cur, T0 + 9999)
check((sorted(bugs), o.asked, cur["demo"]["at"]), (["log#30"], [1, 2, 3, 1], T0 + 9000 - ops_land.COVERS_LAP),
      "three pages back to the cursor, page 1 read again for one updated meanwhile")
twin = [pull(100 + i, at=T0 + 9000 - i) for i in range(75)]
twin[29] = pull(9, "Covers: issue [k30]", at=T0 + 9000 - 29)   # the last of page 1
o, bugs, cur = paged(twin), {}, {}
o.place_of, inner = (lambda key, reg: "ok"), o.gh_lines


def bumped(path, paginate=True):
    if "&page=3" in path and twin[0]["number"] != 160:
        twin.insert(0, twin.pop(60))   # updated as the first key's look reads on: the rest move one place later
    return inner(path, paginate)


o.gh_lines = bumped
mkpass(o, T0 + 9999, True, bugs).covers({"repos": twins}, twins, "h", cur)
check(sorted(bugs), ["log#30"], "  and what moved between two pages meanwhile is hidden from neither")
pages, ops_land.COVERS_PAGES = ops_land.COVERS_PAGES, 2   # then 3
o, bugs, cur = paged(many), {}, start()
look(o, bugs, cur, T0 + 9999)
check((bugs, cur["demo"]["at"], cur["demo"]["page"], len(cur["demo"]["done"])), ({}, T0 - 500, 3, 60),
      "a list longer than one look reads: the cursor stays, and the page to go on from is kept")
many.insert(0, pull(200, "Covers: issue [k31]", at=T0 + 9500))
o.asked.clear()
ops_land.COVERS_PAGES = 3
look(o, bugs, cur, T0 + 10999)
check((sorted(bugs), o.asked, "page" in cur["demo"], cur["demo"]["at"]), (["log#30", "log#31"], [1, 3, 1], False, T0 + 9500 - ops_land.COVERS_LAP),
      "  the next look reads what is new, jumps to that page, and the cursor moves")


def reopen(pulls, i):
    """The pull request at I reopened: no longer closed, and the most recently updated."""
    pulls.insert(0, dict(pulls.pop(i), state="open", merged_at=None, updated_at=iso(T0 + 9999)))


moved = [pull(300 + i, at=T0 + 9000 - i) for i in range(120)]
moved[90] = pull(9, "Covers: issue [k30]", at=T0 + 9000 - 90)   # the first of page 4
o, bugs, cur = paged(moved), {}, start()
look(o, bugs, cur, T0 + 9999)
reopen(moved, 5)
o.asked.clear()
clocked([1], lambda: look(o, bugs, cur, T0 + 10999, deadline=9))
check((sorted(bugs), o.asked, "page" in cur["demo"]), (["log#30"], [1, 4], True),
      "a closed one reopened between two looks hides none, and a slow look still reads the page it had not")
ops_land.COVERS_PAGES = pages
during = [pull(300 + i, at=T0 + 9000 - i) for i in range(75)]
during[60] = pull(9, "Covers: issue [k30]", at=T0 + 9000 - 60)   # the first of page 3
o, bugs, cur = paged(during), {}, start()
seen_by, once = o.gh_lines, [5]


def meanwhile(path, paginate=True):
    if "&page=3" in path and once:
        reopen(during, once.pop())
    return seen_by(path, paginate)


o.gh_lines = meanwhile
look(o, bugs, cur, T0 + 9999)
check(sorted(bugs), ["log#30"], "  nor does one reopened between two pages of one look")
o, bugs, cur = paged(many), {}, start()
clocked([1, 1], lambda: look(o, bugs, cur, T0 + 10999, deadline=9))
check((cur["demo"].get("page"), o.asked), (3, [1, 2]), "a slow list stops at half its time, its page kept")
o = paged([pull(5000 + i, at=T0 + 91000 - i) for i in range(40)] + [pull(500 + i, at=T0 + 50000 - i) for i in range(600)])
_prs, page, _seen = clocked([], lambda: ops_land.GitHub(o).merged_since(TARGET, T0, 12, T0 + 50000, 5))
check((o.asked, page), ([1, 2, 12], 13), "a slow look goes on past its saved page, however many new updates stand before it")


def slow_looks(secs, n, looks):
    """The bugs joined after each of LOOKS looks at a list of N pull requests over the claim, each read of a page taking
    SECS s, HAND_BUDGET s a look."""
    clock, real, bugs, cur, out = [1000.0], ops_land.time.monotonic, {}, start(), []
    o = paged([pull(100 + i, at=T0 + 9000 - i) for i in range(n)] + [pull(9, "Covers: issue [k30]"), pull(8, at=T0 - 900)])
    inner = o.gh_lines

    def lines(path, paginate=True):
        clock[0] += secs if "/pulls?" in path else 0
        return inner(path, paginate)
    o.gh_lines, ops_land.time.monotonic = lines, lambda: clock[0]
    try:
        for i in range(looks):
            look(o, bugs, cur, T0 + 10999 + 600 * i, deadline=clock[0] + ops_land.HAND_BUDGET)
            out.append(sorted(bugs))
    finally:
        ops_land.time.monotonic = real
    return out


for secs, n in ((25, 100), (25, 400), (59, 100)):
    check(slow_looks(secs, n, 15)[-1], ["log#30"], "  a list at %d s a page, %d over the claim: it still joins" % (secs, n))

print("unarmed: it says what it would close, and closes nothing")
o = O(BODY, runs=[run(5, "success", "main", T0 + 7200)])
bugs = {"log#12": lead()}
p = mkpass(o, T0 + 8000, False, bugs)
p.one("log#12", bugs["log#12"], TARGET)
check((o.writes, sorted(e["event"] for e in p.events if e["event"] == "would")[:1]), ([], ["would"]), "no write, a would row")

print("fix_costs (backlog-flow S5): what helm's starter prices a landed fix by")
with tempfile.TemporaryDirectory() as d:
    old, now = os.environ["USAGE_DATA"], datetime.datetime(2026, 12, 20, 12).timestamp()
    FIX = "claude/h/2026-12-%02d-bl-bug-%d-x"

    def day(host, name, *rows):
        p = Path(d) / host / "calls" / (name + ".csv")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("title,skill,branch,cost\n" + "".join("%s,%s,%s,%s\n" % r for r in rows))

    os.environ["USAGE_DATA"] = d
    try:
        day("h1", "2026-12-10", ("a build", "", FIX % (10, 1), 20), ("a build", "", FIX % (9, 2), 50), ("x", "", "claude/h/2026-12-10-other", 9))
        day("export/h1", "2026-12-10", ("a stale copy", "", FIX % (10, 1), 900))
        day("export/h2", "2026-12-10", ("x", "", "claude/h/2026-12-10-other", 1))
        day("h4", "2026-12-14", ("a build", "", FIX % (13, 7), 12), ("/finish it", "", FIX % (13, 7), 1))   # its 12-13 is unread
        day("h1", "2026-12-15", ("more of it", "", FIX % (13, 7), 2))
        day("export/h2", "2026-12-11", ("/finish it", "", FIX % (10, 1), 10.5), ("more", "wharf:finish", FIX % (11, 3), 4), ("fix the finish loop", "code-review", FIX % (11, 4), 7),
            ("\u201c/finish claude/h/x", "code-review", FIX % (11, 6), 3))
        got = ops_land.fix_costs(None, now - 30 * 86400)
        check(got, {FIX % (10, 1): (30.5, True), FIX % (11, 3): (4.0, True), FIX % (11, 4): (7.0, False), FIX % (11, 6): (3.0, True)},
              "each fix branch over every host, a landing told by the finish skill or a /finish session, one begun before the first day of a host it ran on left out")
        check(sorted(ops_land.fix_costs(None, datetime.datetime(2026, 12, 12, 12).timestamp())), [FIX % (11, 3), FIX % (11, 4), FIX % (11, 6)],
              "one begun before the window is left out")
        day("h3", "2026-12-12", ("a", "", FIX % (12, 5), "much"))
        check(ops_land.fix_costs(None, now - 30 * 86400), None, "a cost that does not read: unread, never a cheaper fix")
        os.environ["USAGE_DATA"] = d + "/none"
        check(ops_land.fix_costs(None, 0), None, "no usage data: unread")
    finally:
        os.environ["USAGE_DATA"] = old

print()
if fails:
    print("ops_land_riders: %d FAILED" % fails)
    sys.exit(1)
print("ops_land_riders: all ok")
