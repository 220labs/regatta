"""The board's reading of day-report (the issue loop's S16), run by test_board.sh: plumb's own day-report writes a
report from fixture usage rows, and helm_render.day_reports() reads it back as the poll does. No network, no model.
    python3 day_view_cases.py <T> <helm/bin>"""
import csv
import json
import os
import shutil
import subprocess
import sys

T, B = sys.argv[1], sys.argv[2]
ROOT = os.path.abspath(os.path.join(B, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "modules", "regatta", "tests"))
import own_config  # noqa: E402

own_config.own(T, "test_board.sh")   # before any write: the caller's config dir and HOME are under the suite's own T
DR = os.path.join(T, "dayview")
CFG = os.path.join(DR, "config")
shutil.rmtree(DR, ignore_errors=True)
shutil.copytree(os.environ["REGATTA_CONFIG"], CFG, symlinks=True)   # a config dir of this file's own
os.environ["REGATTA_CONFIG"] = CFG

fails = 0


def check(got, want, label):
    global fails
    if got == want:
        print("  ok   " + label)
    else:
        print("  FAIL %s: expected [%s] got [%s]" % (label, want, got))
        fails += 1


def w(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


REPOS = os.path.join(DR, "repos.json")
REPORTS = os.path.join(DR, "reports")
BASE = os.path.join(REPORTS, "day")
OPEN_REG = {"repos": {"demo": {}, "loft": {}, "vaultrepo": {}},
            "scopes": {"s-hidden": {"repos": ["loft"], "confidential": True, "login": "acct-loftie"}}}
w(REPOS, json.dumps(OPEN_REG))
GUARDED = os.path.join(CFG, "regatta", "guarded")
w(GUARDED, "transcripts\nvaultrepo\n")
w(os.path.join(CFG, "regatta", "projects"), os.path.join(DR, "projects") + "\n")
w(os.path.join(CFG, "regatta", "log-dir"), os.path.join(DR, "logs") + "\n")
w(os.path.join(DR, "ratio.json"), json.dumps({"providers": {"anthropic": {"ratio": 0.04, "week_ending": "2026-11-16"}}}))
for _env_k in ("XDG_STATE_HOME", "REGATTA_BUG_FILINGS", "DAY_REPORT_OPS_VERDICTS"):
    os.environ.pop(_env_k, None)
os.environ.update(CLAUDE_REPOS_JSON=REPOS, USAGE_LOCAL_REPORTS=REPORTS, USAGE_CONFIG=os.path.join(DR, "none.json"),
                  USAGE_DATA=os.path.join(DR, "data"), USAGE_HOST="mac-a", DAY_REPORT_HOST="mac-a",
                  DAY_REPORT_TZ="America/Los_Angeles", DAY_REPORT_NOW="2026-11-21T07:10:00-08:00",
                  DAY_REPORT_RUNS=os.path.join(DR, "runs"), DAY_REPORT_NO_DEPLOY="1",
                  COST_RATIO=os.path.join(DR, "ratio.json"), ACCOUNTS_FILE=os.path.join(DR, "no-registry.json"))

FIELDS = ["day", "host", "source", "session", "title", "project", "model", "effort", "skill", "agent", "entry", "calls", "input",
          "output", "cache_read", "cache_write_5m", "cache_write_1h", "calls_over_200k", "calls_over_400k", "cost", "first", "last",
          "account", "branch"]
DISPATCH = "“You are an unattended session started by dispatch on mac-a at 2026-11-20 11:00 UTC; nobody is watching”"


def row(session, title, project, cost, hour, day="2026-11-20", branch=""):
    r = dict.fromkeys(FIELDS, 0)
    r.update(day=day, host="mac-a", source="claude-code", session=session, title=title, project=project, model="claude-opus-5-5",
             effort="high", skill="", agent="main", entry="cli", calls=3, cost=cost, account="", branch=branch,
             first="%sT%02d:00:00Z" % (day, hour), last="%sT%02d:30:00Z" % (day, hour))
    return r


def csv_file(day, rows):
    path = os.path.join(DR, "data", "mac-a", "calls", day + ".csv")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=FIELDS)
        wr.writeheader()
        wr.writerows(rows)


csv_file("2026-11-18", [row("old-0001", "“An older read”", "demo", 1.0, 18, "2026-11-18")])
csv_file("2026-11-19", [])
csv_file("2026-11-20", [
    row("own-0001", "“Look at the harbour clock”", "demo", 5.0, 18, branch="claude/x/clock-own"),
    row("dispa001", DISPATCH, "demo", 12.5, 19, branch="claude/x/clock-fix"),
    row("guard001", DISPATCH, "vaultrepo", 2.0, 20),
    row("secret01", "“The loft plan”", "loft", 7.0, 17),
])
csv_file("2026-11-21", [])
w(os.path.join(DR, "runs", "a.json"), json.dumps(
    {"session": "dispa001", "topic": "build-clock-fix", "branch": "claude/x/clock-fix", "repo": os.path.join(DR, "projects", "demo"),
     "started": 1795201200, "ended": 1795204800, "closing": "done", "why": {"kind": "step", "ref": "S4", "text": "the clock reads one zone"}}))

DAY_REPORT = os.path.join(ROOT, "modules", "plumb", "bin", "day-report")
for d in ("2026-11-18", "2026-11-20"):
    # public-deps: optional — test_board.sh starts this file only where day-report is there
    r = subprocess.run([sys.executable, DAY_REPORT, "--day", d, "--no-ssh", "--no-gh"], capture_output=True, text=True, timeout=120)
    check(r.returncode, 0, "day-report writes %s%s" % (d, "" if r.returncode == 0 else ": " + r.stderr[-300:]))
w(os.path.join(BASE, "space.json"), json.dumps({"space": "u-1", "url": "https://example.invalid/s/day"}))

READ = "import json, sys; sys.path.insert(0, sys.argv[1]); import helm_render as h; print(json.dumps(h.day_reports(h._fence_state()[0])))"


def board(**env):
    """What the poll puts in the state, in a process of its own: the guarded list is read once a process."""
    r = subprocess.run([sys.executable, "-c", READ, B], capture_output=True, text=True, timeout=120, env=dict(os.environ, **env))
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {"state": "crashed", "why": r.stderr[-600:], "days": []}


def day(doc, d):
    return next((x for x in doc.get("days") or () if x.get("day") == d), {})


def keys(v):
    if isinstance(v, dict):
        return set(v) | {k for x in v.values() for k in keys(x)}
    return {k for x in v for k in keys(x)} if isinstance(v, list) else set()


print("the days the board shows")
doc = board()
check((doc.get("state"), doc.get("url")), ("ok", "https://example.invalid/s/day"), "the report reads, with the page's stable link")
check(doc.get("tz"), "San Francisco", "  …and its zone, so an unread day is not labelled with another")
check([x["day"] for x in doc["days"]], ["2026-11-18", "2026-11-19", "2026-11-20"], "the day switch: from the oldest written day to the newest due one")
check(day(doc, "2026-11-19").get("unread"), "no report was written for this day on this Mac", "a day never written says unread (R15), never an empty one")
R = day(doc, "2026-11-20")
d1 = (R.get("dispatched") or [{}])[0]
check(([o.get("name", "").strip("“”") for o in R.get("owner") or ()], d1.get("name"), (d1.get("reason") or {}).get("ref")),
      (["Look at the harbour clock"], "build-clock-fix", "S4"), "the owner's and the dispatched rows, the reason from the run record (G5)")
check(d1.get("cost_text"), "$12 ($0.50 effective)", "a cost is the report's own string, list and effective (R14)")
text = json.dumps(doc)
check(((R.get("guarded") or {}).get("sessions"), (R.get("confidential") or {}).get("sessions"), "vaultrepo" in text, "loft" in text),
      (1, 1, False, False), "the guarded run and the confidential session are counted, never named")
print("the field allowlist")
check(sorted(keys(doc) & {"session", "sid", "branch", "branches", "fence", "guard", "cost", "_fenced", "_named", "ratio"}), [],
      "no session id, branch, digest or raw cost reaches the board")
check([s in text for s in ("own-0001", "dispa001")], [False, False], "  …nor a session's id")   # an outcome may say "on <branch>": the report's words
f20 = os.path.join(BASE, "2026-11-20", "report.json")
kept = open(f20, encoding="utf-8").read()
j = json.loads(kept)
j["dispatched"][0].update(pr_url="javascript:alert(1)", extra_field="a field day-report adds later")
j["owner"][0]["pr_url"] = "https://github.com/acme/demo/pull/7"
j["fixed"] = {"headline": "Fixed unattended 1 of 2 issues; last week 3 of 4", "state": "ok",
              "rows": [{"kind": "issue", "ref": "acme/logbook#42", "title": "Fix the clock", "road": "backlog",
                        "landing": "unattended", "pr_url": "javascript:alert(1)", "branch": "private-branch"}]}
j["machine_open"] = {"state": "ok", "count": 2, "confidential": 1, "guarded": 0, "unread_held": 0,
                     "rows": [{"ref": "acme/logbook#77", "class": "S1", "kind": "run gone or failed (S1)",
                               "title": "stall on mac-a: clock · S1 gone", "opened": "09:15", "secret_field": "drop-me"}]}
j["backlog"] = {"state": "ok", "why": "", "days": 14, "hidden": 1, "filer_state": "ok", "filer_why": "", "extra": "drop",
                "repos": [{"repo": "demo", "line": "demo: 90 takeable live, bound 40 · 14 days: 99 filed, 33 fixed, 0 forgotten · latent 600 · held 165",
                           "state": "ok", "armed": True, "days": 14, "live": 90, "bound": 40, "fixed": 33, "over": 50,
                           "over_twice": False, "latent": 600, "held": 165, "unsorted": 0, "filed": 99, "forgotten": 0,
                           "unread": "", "as_of": "23:10", "stale": False, "secret_field": "drop-me",
                           "filer": {"state": "ok", "line": "filer (14 days): not_here 3 (host 1, landed 2, brief 0) · own-diff B 4 · comment-left 1 · unfixed refusals 1 of 2",
                                     "not_here": {"host": 1, "landed": 2, "brief": 0}, "own_diff_b": 4, "comment_left": 1,
                                     "refusals": 2, "unfixed_refusals": 1, "unread_refusals": 0, "patch": "drop-patch"}}]}
w(f20, json.dumps(j))
R = day(board(), "2026-11-20")
check((R["dispatched"][0].get("pr_url"), "extra_field" in R["dispatched"][0], R["owner"][0].get("pr_url")),
      (None, False, "https://github.com/acme/demo/pull/7"), "only a GitHub pull request's address is a link, and an unlisted field is dropped")
check((R["fixed"]["headline"], R["fixed"]["rows"][0].get("pr_url"), "branch" in R["fixed"]["rows"][0]),
      (j["fixed"]["headline"], None, False), "S20: completion rows reach the board through its field and link allowlists")
check((R["machine_open"]["count"], R["machine_open"]["confidential"], R["machine_open"]["rows"][0]["ref"],
       "secret_field" in R["machine_open"]["rows"][0]),
      (2, 1, "acme/logbook#77", False), "S22: open machine-class issues reach the board through DAY_ALLOW, unlisted fields dropped")
check((R["backlog"]["state"], R["backlog"]["hidden"], R["backlog"]["repos"][0]["live"], R["backlog"]["repos"][0]["bound"],
       R["backlog"]["repos"][0]["filer"]["not_here"], R["backlog"]["repos"][0]["filer"]["unfixed_refusals"],
       "extra" in R["backlog"], "secret_field" in R["backlog"]["repos"][0], "patch" in R["backlog"]["repos"][0]["filer"]),
      ("ok", 1, 90, 40, {"host": 1, "landed": 2, "brief": 0}, 1, False, False, False),
      "backlog-flow S6: backlog bound and filer counts reach the board through DAY_ALLOW, unlisted fields dropped")
w(f20, kept)

print("a stored day that may no longer be shown")


def held(label):
    got = board()
    R = day(got, "2026-11-20")
    check((sorted(R), str(R.get("unread", "")).startswith("held back"), "harbour clock" in json.dumps(got)),
          (["day", "unread"], True, False), label)


w(REPOS, json.dumps(dict(OPEN_REG, scopes={"s-hidden": {"repos": ["loft", "demo"], "confidential": True, "login": "acct-loftie"}})))
held("a repo made confidential since the day was written takes the day off the board")
w(REPOS, json.dumps(OPEN_REG))
w(GUARDED, "transcripts\nvaultrepo\ndemo\n")
held("a repo guarded since does too")
w(GUARDED, "transcripts\nvaultrepo\n")
listing = os.path.join(BASE, "site", "reports.js")
page = open(listing, encoding="utf-8").read()
days = json.loads(page.split("=", 1)[1].strip().rstrip(";"))
days.pop("2026-11-20")
w(listing, "window.REPORTS = " + json.dumps(days) + ";\n")
held("a day day-report's own page dropped stays off")
w(listing, page)
w(f20, "{torn")
check(day(board(), "2026-11-20").get("unread"), "its report.json did not read", "a torn day file says unread")
w(f20, kept)

print("a source that does not read")
w(listing, "not the page's data")
got = board()
check((got["state"], got["days"], "reports.js" in got["why"]), ("unread", [], True), "no page data, no day")
w(listing, page)
got = board(USAGE_LOCAL_REPORTS=os.path.join(DR, "elsewhere"))
check((got["state"], "rendering Mac" in got["why"]), ("unread", True), "a Mac with no report folder says unread, and which Mac writes it")
w(REPOS, "{torn")
got = board()
check((got["state"], got["days"], "harbour" in json.dumps(got)), ("unread", [], False), "a torn registry: nothing of any day")
w(REPOS, json.dumps(OPEN_REG))
os.makedirs(os.path.join(BASE, "2026-11-31"))   # a hand-made folder named like a day no calendar has
got = board()
check((got["state"], [x["day"] for x in got["days"]], day(got, "2026-11-20").get("unread")),
      ("ok", ["2026-11-18", "2026-11-19", "2026-11-20"], None), "a folder named for no real day is skipped, never the whole view")
os.rmdir(os.path.join(BASE, "2026-11-31"))
os.makedirs(os.path.join(BASE, "2026-12-30"))   # a day after today: a mistyped --day, or made by hand
got = board()
check([x["day"] for x in got["days"]], ["2026-11-18", "2026-11-19", "2026-11-20"], "a folder dated after today never moves the switch's end")
os.rmdir(os.path.join(BASE, "2026-12-30"))
w(listing, "not the page's data")
check((board(DAY_REPORT_TZ="Europe/Berlin").get("tz"), board().get("tz")), ("Europe/Berlin", "San Francisco"),
      "an unread view still names day-report's zone, never the board's guess")
w(listing, page)

LABELS = ("import json, sys; sys.path.insert(0, sys.argv[1]); import helm_render as h; "
          "print(json.dumps([h._day_repo(x) for x in sys.argv[2:]]))")
r = subprocess.run([sys.executable, "-c", LABELS, B, "~acct-a/projects/harbor", "~acct-a/projects",
                    os.path.join(DR, "projects", "loftly", "sub"), os.path.join(DR, "outside"), "~acct-a/.local/share/y", "demo"], capture_output=True, text=True, timeout=120)
check(json.loads(r.stdout or "null"),
      ["harbor", "(projects folder)", "loftly", "(outside a repo)", "(outside a repo)", "demo"],
      "an owner row's path-shaped repo becomes a label, never one `<path>` group")

print("what a read leaves behind")
QUIET = """import json, subprocess, sys; sys.path.insert(0, sys.argv[1]); import helm_render as h
ran, real = [], subprocess.run
subprocess.run = lambda *a, **k: (ran.append(str(a[0])), real(*a, **k))[1]
flag, path = sys.dont_write_bytecode, list(sys.path)
state = h.day_reports(False)["state"]
print(json.dumps([state, [c for c in ran if "account" in c], sys.dont_write_bytecode == flag, sys.path == path]))"""
r = subprocess.run([sys.executable, "-c", QUIET, B], capture_output=True, text=True, timeout=120)
try:
    got = json.loads(r.stdout.strip().splitlines()[-1])
except (ValueError, IndexError):
    got = r.stderr[-600:]
check(got, ["ok", [], True, True], "a read asks no login's config dir and leaves the process as it found it")

print("the board's state and its signature")
STATE = """import json, sys; sys.path.insert(0, sys.argv[1]); import helm_render as h
st = h.overview_state()
other = json.loads(json.dumps(st)); other["day_report"]["days"][-1]["made"] = "a later write"
later = json.loads(json.dumps(st)); later["as_of"] += 60
print(json.dumps([st["day_report"]["state"], h.board_sig(st) != h.board_sig(other), h.board_sig(st) == h.board_sig(later)]))"""
r = subprocess.run([sys.executable, "-c", STATE, B], capture_output=True, text=True, timeout=300)
try:
    got = json.loads(r.stdout.strip().splitlines()[-1])
except (ValueError, IndexError):
    got = r.stderr[-600:]
check(got, ["ok", True, True], "overview_state carries the day report; a rewritten day redeploys the board, a poll's clock does not")
sys.exit(1 if fails else 0)
