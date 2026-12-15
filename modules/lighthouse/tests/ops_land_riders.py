#!/usr/bin/env python3
"""lighthouse's lib/ops_land.py, the issue loop's S23: a fix's pull request names the related bugs its run fixed
(`Covers:`) or found one defect with its lead (`Duplicate:`), and on the lead's own proof the desk closes each, with its
own comment and state reason, at most helm/bug-group-max of them, and only those the starter's marker on the lead
lists; a `Left:` one, one on another file, a failed one, one in another repo or one off the marker stays open; no
proof, no close; the lead closes only once each named ref is settled, an unread rider or cap waiting for the next pass;
a closed rider is watched for a reopen as its lead is.
A stand-in for bin/ops (`o`): GitHub's answers from dicts, every write recorded. No network, no config dir.
    python3 modules/lighthouse/tests/ops_land_riders.py"""
import datetime
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import ops_land  # noqa: E402

os.environ["USAGE_DATA"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "no-such-usage-data")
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
        self.common, self.writes, self.comments, self.refuse = Common(), [], {}, set()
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
        if "/compare/" in path:
            return {"status": "ahead" if path.rsplit("...", 1)[1] in self.holds else "behind"}
        if "/actions/workflows/" in path:
            return {"workflow_runs": self.runs}
        if "/actions/runs/" in path:
            run = next(r for r in self.runs if "/runs/%s/" % r["id"] in path)
            return {"jobs": [{"name": "check", "conclusion": run["conclusion"]}]}
        raise self.Refused("unread: " + path)

    def gh_lines(self, path, paginate=True):
        n = int(path.split("/issues/")[1].split("/")[0])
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


def marker(ns, who=BOT, branch=BRANCH):
    return {"user": {"login": who}, "body": "Riders: this fix run carries the bugs below.\n\n<!-- helm-riders: %s -->\n%s"
            % (branch, "\n".join("Rider: %s#%d [k%d]" % (LOG, n, n) for n in ns))}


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
o.comments[12].insert(0, marker((13, 14), who=OWNER))   # an older marker: the newest wins
bugs = {"log#12": lead()}
mkpass(o, T0 + 8000, True, bugs).one("log#12", bugs["log#12"], TARGET)
check((closes(o), bugs["log#12"]["rode"]["ex/log#14"], bugs["log#12"]["carried"]),
      ([(12, "completed"), (13, "completed")], "refused: not on the lead's riders marker", ["ex/log#13"]),
      "a named bug the start never carried stays open; the newest marker is the record")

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

print("unarmed: it says what it would close, and closes nothing")
o = O(BODY, runs=[run(5, "success", "main", T0 + 7200)])
bugs = {"log#12": lead()}
p = mkpass(o, T0 + 8000, False, bugs)
p.one("log#12", bugs["log#12"], TARGET)
check((o.writes, sorted(e["event"] for e in p.events if e["event"] == "would")[:1]), ([], ["would"]), "no write, a would row")

print()
if fails:
    print("ops_land_riders: %d FAILED" % fails)
    sys.exit(1)
print("ops_land_riders: all ok")
