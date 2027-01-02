#!/usr/bin/env python3
"""A confidential scope's daily report (scope_days, scope_brief, scope_page; docs/scope-console-2026-11-14.md S9): two
made-up scopes that share a repo, in a temp home, with a stand-in gh, claude and login pick, and a git that writes down
every command line. No network, no model. The shared Reports' rows are held to their bytes in reports_rows_cases.py."""
import base64
import contextlib
import copy
import csv
import datetime as dt
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SANDBOX = tempfile.TemporaryDirectory(prefix="scope-days-")
T = Path(SANDBOX.name).resolve()
HOME, P, CACHE, LOGS = T / "home", T / "home/projects", T / "cache", T / "logs"
for k in ("PLAN_NO_GH", "HELM_DAY_JOB", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_SESSION_ID", "CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "HELM_GH", "SCOPE_DOC_DEADLINE", "GIT_DIR"):
    os.environ.pop(k, None)
(T / "bin").mkdir()
GIT = subprocess.check_output(["sh", "-c", "command -v git"], text=True).strip()
os.environ.update({
    "HOME": str(HOME), "REGATTA_CONFIG": str(T / "config"), "REGATTA_HOME": str(ROOT), "CLAUDE_REPOS_JSON": str(T / "repos.json"), "PLANS_DIR": str(T / "plans"),
    "PLAN_CACHE_DIR": str(CACHE), "ASK_CACHE_DIR": str(T / "ask"), "PLAN_HOST": "testhost", "PLAN_NO_RENDER": "1", "PLAN_NO_DEPLOY": "1", "PLAN_NO_HOSTS": "1",
    "PLAN_NO_BACKLOG": "1", "PLAN_NO_MEMO": "1", "PLAN_NO_WHARF": "1", "STALLS_PEERS": "", "STALLS_REPOS": "", "STALLS_ORCA": "0", "STALLS_CANARY": "0",
    "USAGE_DATA": str(T / "usage"), "USAGE_HOST": "testhost", "COST_RATIO": str(T / "ratio.json"), "GIT_CONFIG_GLOBAL": str(T / "gitconfig"), "PLAN_PROJECTS_ROOT": str(P), "PLAN_PROJECTS_DIR": str(T / "pp"),
    "TZ": "America/Los_Angeles", "PATH": "%s:%s" % (T / "bin", os.environ["PATH"]), "HELM_GH": str(T / "bin/gh"), "CLAUDE_BIN": str(T / "bin/claude"), "KEEL_CHROME": str(T / "bin/chrome"), "KEEL_CACHE_DIR": str(T / "keel"),
    "GATE_ACCOUNT": str(T / "bin/account"), "GATE_LOG": str(LOGS / "gate.jsonl"), "PYTHONDONTWRITEBYTECODE": "1"})
time.tzset()
sys.path.insert(0, str(ROOT / "modules/regatta/tests"))
import own_config  # noqa: E402
own_config.own(str(T), "test_scope_days.py")
for d in ("config/regatta", "home/projects", "logs", "stub"):
    (T / d).mkdir(parents=True)
(T / "config/regatta/guarded").write_text("")
(T / "config/regatta/log-dir").write_text(str(LOGS) + "\n")
(T / "gitconfig").write_text("[user]\n\tname = Sam\n\temail = sam" + "@" + "example.invalid\n[init]\n\tdefaultBranch = main\n")
(T / "ratio.json").write_text('{"providers": {"anthropic": {"ratio": 0.5, "week_ending": "2026-11-01"}}}')
REG = {"machine_account": "fleet-hand", "repos": {k: {"github": "acme/" + k} for k in ("plain", "kestrel-notes", "kestrel-app", "osprey-notes", "duo-lib")},
       "scopes": {"everything": {"repos": ["*"]}, "kestrel": {"confidential": True, "repos": ["kestrel-notes", "kestrel-app", "duo-lib"]},
                  "osprey": {"confidential": True, "repos": ["osprey-notes", "duo-lib"]}}}
(T / "repos.json").write_text(json.dumps(REG))


def script(name, text):
    f = T / "bin" / name
    f.write_text("#!%s\n" % ("/bin/sh" if name == "git" else sys.executable) + text)
    f.chmod(f.stat().st_mode | stat.S_IXUSR)


# every command line git was started with: what any login of the host can read while it runs
script("git", 'printf "%%s\\n" "git $*" >> "%s/argv"\nexec "%s" "$@"\n' % (T / "stub", GIT))
script("gh", '''import json, os, sys, time
from pathlib import Path
S = Path(%r)
a = sys.argv[1:]
with (S / "argv").open("a") as f:
    f.write("gh %%s\\n" %% " ".join(a))
if (S / "gh-hangs").exists():
    time.sleep(120)
repo = a[a.index("--repo") + 1] if "--repo" in a else "the/parent"
got = json.loads((S / "prs.json").read_text()).get(repo, []) if "merged" in a else json.loads((S / "prs.json").read_text()).get("open " + repo, []) if "--search" in a else [{"headRefName": "claude/h/2026-11-01-gauge", "url": "https://github.com/acme/kestrel-app/pull/9"}]
print(json.dumps(got))
''' % str(T / "stub"))
script("chrome", '''import sys
with open(%r, "a") as f:
    f.write("chrome %%s\\n" %% " ".join(sys.argv[1:]))
''' % str(T / "stub/argv"))
script("account", '''import json, os, sys
from pathlib import Path
S = Path(%r)
with (S / "argv").open("a") as f:
    f.write("account %%s\\n" %% " ".join(sys.argv[1:]))
if (S / "no-room").exists():
    sys.exit(3)
repo = sys.argv[sys.argv.index("--repo") + 1]
print(json.dumps({"account": "a", "env": {"CLAUDE_CONFIG_DIR": str(S.parent / "logins" / repo.split("-")[0])}}))
''' % str(T / "stub"))
script("claude", '''import json, os, sys
from pathlib import Path
S = Path(%r)
with (S / "argv").open("a") as f:
    f.write("claude %%s\\n" %% " ".join(sys.argv[1:]))
said = sys.stdin.read()
day = json.loads(said[said.rindex('\\n\\n{"day"'):])
calls = json.loads((S / "calls").read_text()) if (S / "calls").exists() else []
calls.append({"env": dict(os.environ), "cwd": os.getcwd(), "day": day})
(S / "calls").write_text(json.dumps(calls))
print(json.dumps({"structured_output": {"headline": "The tidewords table prints", "achievements": [{"text": "The tidewords table prints", "big": True, "sources": [1]}],
      "issues": [], "anomalies": [], "ships": [], "others": [{"n": x["n"], "kind": "upkeep"} for x in day["no_ship"]]}}))
''' % str(T / "stub"))

sys.path.insert(0, str(HERE.parent / "bin"))
import backlog  # noqa: E402
import day_brief  # noqa: E402
import gh_prs  # noqa: E402
import helm_render as h  # noqa: E402
import helmlib  # noqa: E402
import scope_brief  # noqa: E402
import scope_days  # noqa: E402
import scope_doc  # noqa: E402
import scope_page  # noqa: E402
import scope_reports  # noqa: E402

HELM = HERE.parent / "libexec/helm"
DAYS = h.reports_view([], time.time(), empty=True)
DAY = DAYS[-2]["date"]          # yesterday's window: over, so every hour of it is past
AT = DAYS[-2]["starts"] + 5 * 3600
DOC = """# Tidewords — a table a person can read (design, %s)

Status: approved · owner: Sam · handed over %s · decisions: 1 of 1 answered

## Decisions

- **D1 — Which tidewords table?**
  - A — the long one
  - B — the short one

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:%s

## Action plan

- **S1 — Draw the tidewords table** · session `worker` · after: nothing · lines: 100 · status: done %s claude/h/%s-tidewords-s1
- **S2 — Print it beside osprey** · session `worker` · after: S1 · lines: 100 · status: %s
"""
# a finished ship with all three kinds of picture beside it: the image is the scope's own file, the other two need a Chrome
DRAWN = """# Gullwords — a strip of the harbour (design, %s)

Status: built · owner: Sam

![The strip at noon](gullwords-%s/strip.png)

```mermaid
flowchart LR
  gullwords --> quaywords
```

## Action plan

- **S1 — Draw the strip** · session `worker` · after: nothing · lines: 100 · status: done %s claude/h/%s-gullwords-s1
"""
PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + (4).to_bytes(4, "big") + (3).to_bytes(4, "big") + b"\x08\x02\x00\x00\x00gullwords"
# words of kestrel's that must stay in its console/: a title, a doc's path, a stopped landing's reason, a model's own words
WORDS = ("tidewords", "gullwords", "quaywords")
OTHERS = ("ospreywords", "duowords")


def iso(ts):
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(ts))


def commit(repo, at):
    env = dict(os.environ, GIT_AUTHOR_DATE="@%d +0000" % at, GIT_COMMITTER_DATE="@%d +0000" % at)
    for args in (["add", "-A"], ["commit", "-qm", "docs"]):
        subprocess.run([GIT, "-C", str(P / repo), *args], check=True, capture_output=True, env=env)


def pr(repo, n, branch, title):
    return {"number": n, "state": "MERGED", "headRefName": branch, "title": title, "url": "https://github.com/acme/%s/pull/%d" % (repo, n), "mergedAt": iso(AT + n), "author": {"login": "fleet-hand"},
            "body": "The kestrel harbour strip number %d now prints its whole week.\n\nIt was tried beside the osprey one, which is not ours to tell." % n}


def usage_rows(data, host, day, rows):
    """HOST's calls of DAY as usage-report keeps them: ROWS (project, branch, list dollars)."""
    fields = backlog.load_peer("usage-report").FIELDS
    f = data / host / "calls" / (day + ".csv")
    f.parent.mkdir(parents=True, exist_ok=True)
    with f.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for s, (proj, br, cost) in enumerate(rows):
            w.writerow(dict(dict.fromkeys(fields, ""), day=day, host=host, session="s%d" % s, project=proj, branch=br, cost=cost, input=10, output=5, cache_read=85, last=iso(AT)))


def build_scopes():
    for r in REG["repos"]:
        subprocess.run([GIT, "init", "-q", str(P / r)], check=True)
        subprocess.run([GIT, "-C", str(P / r), "config", "remote.origin.url", "https://github.com/acme/%s.git" % r], check=True)
        (P / r / "docs").mkdir()
        (P / r / ".git/claude").mkdir(exist_ok=True)
    app, other = P / "kestrel-app", P / "osprey-notes"
    doc = "docs/tidewords-%s.md" % DAY
    (app / doc).write_text(DOC % (DAY, DAY, "", DAY, DAY, "todo"))
    commit("kestrel-app", AT - 3600)
    (app / doc).write_text(DOC % (DAY, DAY, " A", DAY, DAY, "blocked — waits on the osprey key"))
    (other / "docs/ospreywords.md").write_text(DOC.replace("Tidewords", "Ospreywords").replace("tidewords", "ospreywords") % (DAY, DAY, " A", DAY, DAY, "todo"))
    (app / "docs/linked.md").symlink_to(other / "docs/ospreywords.md")
    commit("kestrel-app", AT)
    commit("osprey-notes", AT)
    notes = P / "kestrel-notes/docs"
    (notes / ("gullwords-%s/prototype" % DAY)).mkdir(parents=True)
    (notes / ("gullwords-%s/strip.png" % DAY)).write_bytes(PNG)
    (notes / ("gullwords-%s/prototype/index.html" % DAY)).write_text("<h1>gullwords</h1>")
    (notes / ("gullwords-%s.md" % DAY)).write_text(DRAWN % (DAY, DAY, DAY, DAY))
    commit("kestrel-notes", AT)
    (P / "duo-lib/docs/duo.md").write_text(DOC.replace("idewords", "uowords").replace("tuowords", "duowords") % (DAY, DAY, " A", DAY, DAY, "todo"))
    commit("duo-lib", AT)
    (app / ".git/claude/autofinished").write_text("%s stopped claude/h/2026-11-01-gauge ⚠ step 4 — the quaywords check is red\n%s launched claude/h/%s-tidewords-s1 #11\n" % (iso(AT), iso(AT), DAY))
    (T / "stub/prs.json").write_text(json.dumps({
        "acme/kestrel-app": [pr("kestrel-app", 11, "claude/h/%s-tidewords-s1" % DAY, "tidewords: draw it"), pr("kestrel-app", 12, "claude/h/x-door", "A gullwords door, not osprey's"),
                             pr("kestrel-app", 13, "claude/h/x-fix-clock", "helm: fix the gullwords clock"), dict(pr("kestrel-app", 14, "pat/reefwords", "reefwords by a colleague"), author={"login": "pat"})],
        "open acme/kestrel-app": [dict(pr("kestrel-app", 15, "claude/h/x-shoal", "A shoalwords gate, not osprey's"), createdAt=iso(AT), author={"login": "Fleet-Hand"}),
                                  dict(pr("kestrel-app", 16, "pat/reefwords-2", "reefwords again"), createdAt=iso(AT), author={"login": "pat"})],
        "acme/duo-lib": [pr("duo-lib", 21, "claude/h/x-duo", "duowords")], "the/parent": [pr("parent", 31, "claude/h/x-parent", "the parent's own")]}))
    usage_rows(T / "usage", "testhost", DAY, (("kestrel-app", "claude/h/%s-tidewords-s1" % DAY, 3.0), ("kestrel-notes", "", 1.0), ("osprey-notes", "", 50.0), ("duo-lib", "", 70.0), ("plain", "", 90.0)))
    (T / "usage/testhost/.collected-hour").write_text(json.dumps({"at": iso(time.time())}))
    CACHE.mkdir()
    (CACHE / "day-resources.json").write_text(json.dumps({"made": time.time(), "days": {DAY: {"at": time.time(), "fence": h._fence_key(*h._fence_state()[2:]), "attention": {
        "state": "ok", "why": "", "active_min": 300, "by_scope": [{"scope": "kestrel", "min": 42, "overhead": 6}, {"scope": "osprey", "min": 99, "overhead": 1}]}}}}))


build_scopes()
CONSOLE = P / "kestrel-notes/.git/console"


def cli(*args, cwd="kestrel-app", **env):
    return subprocess.run([sys.executable, str(HELM), "report", *args], cwd=str(P / cwd if isinstance(cwd, str) else cwd), capture_output=True, text=True, timeout=240, stdin=subprocess.DEVNULL,
                          env=dict({k: v for k, v in os.environ.items() if env.get(k, "") is not None}, **{k: v for k, v in env.items() if v is not None}))


def snapshot():
    page = (CONSOLE / "report.html").read_text(encoding="utf-8")
    return page, json.loads(re.search(r'id="snapshot">(.*?)</script>', page, re.S).group(1).replace("<\\/", "</"))


def calls():
    f = T / "stub/calls"
    return json.loads(f.read_text()) if f.exists() else []


# what a session's shell holds of the folder it is in: none of it may reach the model's own process
SHORT = "~/%s" % (P / "kestrel-app").relative_to(HOME)   # as a person types it
SHELL = {"PWD": str(P / "kestrel-app"), "OLDPWD": str(P / "kestrel-notes/docs"), "CLAUDE_PROJECT_DIR": str(P / "kestrel-app"), "SOME_NOTE": "at: %s" % (P / "kestrel-app"),
         "PATH": "%s:projects/kestrel-app/bin:%s/bin:%s" % (P / "kestrel-app/bin", SHORT, os.environ["PATH"]), "SHORT_NOTE": SHORT, "NODE_EXTRA_CA_CERTS": str(P / "kestrel-app/ca.pem"),
         "CLAUDE_CODE_CHILD_NOTES_DIR": str(T / "child" / re.sub(r"[^A-Za-z0-9]", "-", str(P / "kestrel-app/trees/tidewords-table")) / "started")}
# what the login, the network and the owner's opt-outs need of it, on a Mac and on Linux
NEEDED = {"HOME": str(HOME), "USER": "sam", "LOGNAME": "sam", "TMPDIR": str(T), "LANG": "en_US.UTF-8", "LC_ALL": "C.UTF-8", "TZ": "America/Los_Angeles", "https_proxy": "http://127.0.0.1:9", "SSL_CERT_FILE": str(T / "ca.pem"),
          "XDG_RUNTIME_DIR": str(T), "DISABLE_TELEMETRY": "1"}


def told(call):
    """The variables of a model's CALL that name a folder of the scope in any spelling, and what it lacks of NEEDED."""
    return sorted(k for k, v in call["env"].items() if re.search("kestrel-app|kestrel-notes|tidewords", v)), {k: v for k, v in NEEDED.items() if call["env"].get(k) != v}


# the page's own functions over each day of argv[2], out of the board's script, argv[1]
PAGE = """
const fs = require('fs'), vm = require('vm'), days = JSON.parse(process.argv[2]), out = {};
const source = fs.readFileSync(process.argv[1], 'utf8'), mark = '  /* ── the keys sheet';
if (source.split(mark).length !== 2) throw new Error('the board has no such place');
for (const k of Object.keys(days)) {
  const el = { classList: { add() {}, remove() {} }, textContent: '' }, window = {}, D = days[k];
  const document = { getElementById: id => id === 'snapshot' ? { textContent: JSON.stringify({ as_of: 1, columns: [], days: [D], reports: D.reports, header: D.header }) } : null,
    querySelector: () => el, querySelectorAll: () => [], addEventListener() {} };
  vm.runInNewContext(source.replace(mark, '  B.test = { dayData, weekHTML, seaHTML, listsHTML, decidedHTML, reportsHTML }; return;' + mark), {
    window, document, URLSearchParams, location: { search: '' }, setTimeout() {}, clearTimeout() {}, localStorage: { getItem() {}, setItem() {} } });
  const t = window.HELM.test, R = t.dayData(D.date);
  out[k] = { headline: R.headline, took: R.took3, week: t.weekHTML([D], D), sea: t.seaHTML(D, R), lists: t.listsHTML(D, R, {}), decided: t.decidedHTML(R), whole: t.reportsHTML() };
}
process.stdout.write(JSON.stringify(out));
"""


def reset(*flags):
    for n in ("calls", "argv", "gh-hangs", "no-room"):
        with contextlib.suppress(OSError):
            (T / "stub" / n).unlink()
    for n in flags:
        (T / "stub" / n).write_text("")
    with contextlib.suppress(OSError):
        (CONSOLE / "day/day-brief.json").unlink()


def spilled(words):
    """Every file outside the scopes' own checkouts, and every command line, that holds one of WORDS."""
    own = [P / "kestrel-app", P / "kestrel-notes", P / "osprey-notes", P / "duo-lib", T / "bin", T / "usage", T / "stub/prs.json", T / "stub/calls"]   # the last four: what the suite itself wrote
    out = []
    for f in T.rglob("*"):
        if f.is_file() and not any(o == f or o in f.parents for o in own):
            text = f.read_bytes().decode("utf-8", "replace").casefold()
            out += [(str(f.relative_to(T)), w) for w in words if w in text or w in f.name.casefold()]
    return out


class Report(unittest.TestCase):
    """The command, whole, from inside the scope."""

    @classmethod
    def setUpClass(cls):
        reset()
        cls.r = cli("--scope", "kestrel", "--day", DAY, **SHELL, **NEEDED)
        cls.argv, cls.calls = (T / "stub/argv").read_text(), calls()
        cls.page, cls.state = snapshot() if cls.r.returncode == 0 else ("", {"days": [{}] * 7})
        cls.day = cls.state["days"][-2]

    def test_it_prints_the_page_s_path_alone(self):
        self.assertEqual((self.r.returncode, self.r.stdout.strip(), self.r.stderr), (0, str(CONSOLE / "report.html"), ""))
        self.assertEqual({oct(stat.S_IMODE(f.stat().st_mode)) for f in CONSOLE.rglob("*") if f.is_file()}, {"0o600"})
        self.assertEqual({oct(stat.S_IMODE(f.stat().st_mode)) for f in (CONSOLE, CONSOLE / "day")}, {"0o700"})

    def test_the_landings_by_ship_fix_and_the_rest(self):
        d, sid = self.day, "doc:kestrel-app:docs/tidewords-%s.md" % DAY
        self.assertEqual([(r["what"], r["url"], r["repo"], r["kind"]) for r in d["landed"]],
                         [("#%d" % n, "https://github.com/acme/kestrel-app/pull/%d" % n, "kestrel-app", "pr") for n in (13, 12, 11)])
        self.assertTrue(all(r["t"] and r["branch"] and not any(k.startswith("_") for k in r) for r in d["landed"]))
        self.assertEqual([(g["id"], g["done"], g["of"], g["url"], [(s["step"], s["title"], [p["what"] for p in s["prs"]]) for s in g["steps"]]) for g in d["groups"] if g["repo"] == "kestrel-app"],
                         [(sid, 1, 2, "https://github.com/acme/kestrel-app/blob/main/docs/tidewords-%s.md" % DAY, [("S1", "Draw the tidewords table", ["#11"])])])
        self.assertEqual([r["title"] for r in d["fixes"]], ["helm: fix the gullwords clock"])
        self.assertEqual([r["title"] for r in d["upkeep"]], ["A gullwords door, not <scope>'s"])   # the model's word moved it off the orphans
        self.assertEqual((sorted(s["title"] for s in d["finished"]), [s["name"] for s in d["ships"]], d.get("prs_unread")), (["Draw the strip", "Draw the tidewords table"], ["Gullwords"], None))

    def test_other_people_s_work_is_a_count_and_ours_that_waits_is_listed(self):
        d = self.day
        self.assertEqual(([(r["what"], r["title"], r["repo"]) for r in d["sent"]], d["others"], d.get("sent_unread")), ([("#15", "A shoalwords gate, not <scope>'s", "kestrel-app")], 1, None))
        self.assertNotIn("reefwords", self.page + json.dumps(self.calls[0]["day"]))
        self.assertEqual([x["title"] for x in self.calls[0]["day"]["sent_waiting_for_merge"]], ["A shoalwords gate, not <scope>'s"])

    def test_what_stopped_what_is_blocked_and_what_was_decided(self):
        self.assertEqual([(s["what"], s["why"], s["url"]) for s in self.day["stopped"]], [("gauge", "the quaywords check is red", "https://github.com/acme/kestrel-app/pull/9")])
        self.assertEqual([(b["step"], b["why"]) for b in self.state["days"][-1]["blocked"]], [("S2", "blocked — waits on the <scope> key")])
        self.assertEqual([(e["d"], e["q"], e["pick"], e["who"], e["doc"]) for e in self.day["events"]], [("1", "Which tidewords table?", "A", "you", "docs/tidewords-%s.md" % DAY)])

    def test_the_resources_are_the_scope_s_own(self):
        res = self.day["resources"]
        claude, codex, agy = res["tokens"]["vendors"]
        self.assertEqual((claude["tokens"], claude["list"], claude["eff"], claude["state"]), (200, 4.0, 2.0, "ok"))
        self.assertEqual(([(v["state"], v["tokens"], v["eff"]) for v in (codex, agy)], res["tokens"]["state"]), ([("unread", None, None)] * 2, "partial"))
        self.assertEqual((res["attention"]["state"], res["attention"]["active_min"], res["attention"]["overhead_min"]), ("ok", 42, 6))
        self.assertNotIn("before", res["attention"])   # the key the shared board's job gives plumb is the one read here
        self.assertEqual((res["infra"]["state"], res["infra"]["usd"]), ("unread", None))
        self.assertTrue(res["infra"]["why"])
        self.assertEqual((self.day["spend"], self.day["spend_list"], self.day["spend_eff"]), ({"doc:kestrel-app:docs/tidewords-%s.md" % DAY: 3.0, "repo:kestrel-notes": 1.0}, 4.0, 2.0))
        old = self.state["days"][0]["resources"]
        self.assertEqual((old["attention"]["state"], old["tokens"]["vendors"][0]["state"]), ("unread", "ok"))   # its files reach past that day: it spent nothing

    def test_the_summary_is_written_on_the_scope_s_login(self):
        self.assertEqual(len(self.calls), 1)
        env, day = self.calls[0]["env"], json.dumps(self.calls[0]["day"], ensure_ascii=False)
        self.assertEqual(env["CLAUDE_CONFIG_DIR"], str(T / "logins/kestrel"))
        self.assertNotIn("CLAUDECODE", env)
        self.assertEqual(self.calls[0]["cwd"], str(CACHE))   # a neutral folder: a login's files note where a call ran
        self.assertEqual((told(self.calls[0]), env["PATH"], "PLAN_CACHE_DIR" in env, "CLAUDE_CODE_CHILD_NOTES_DIR" in env), (([], {}), os.environ["PATH"], False, False))
        self.assertEqual(self.state["reports"]["left_out"], 0)   # duo-lib is truly shared: no name alone keeps it out
        self.assertIn("gullwords", day)
        self.assertIn("The kestrel harbour strip number 11 now prints", day)   # a pull request's own words, but no paragraph naming another scope
        self.assertNotIn("ours to tell", day)
        self.assertEqual([w for w in OTHERS + ("osprey",) if w in day], [])
        self.assertEqual((self.day["brief"]["headline"], self.day["brief"]["state"], bool(self.day["brief"]["model"])), ("The tidewords table prints", "ok", True))
        self.assertEqual([r["kind"] for r in self.day["brief"]["achievements"][0]["refs"]][:1], ["ship"])

    def test_a_finished_ship_shows_its_doc_s_image_and_nothing_a_chrome_draws(self):
        ship, = self.day["ships"]
        self.assertEqual((ship["id"], [(f["kind"], f["caption"], f["w"], f["h"], "src" in f) for f in ship["figures"]]),
                         ("doc:kestrel-notes:docs/gullwords-%s.md" % DAY, [("image", "The strip at noon", 4, 3, False)]))
        shown = json.loads(re.search(r'<script type="application/json" id="figures-snapshot">(.*?)</script>', self.page, re.S).group(1))
        self.assertEqual(shown, {ship["figures"][0]["key"]: "data:image/png" + ";base64," + base64.b64encode(PNG).decode()})
        self.assertNotIn("chrome ", self.argv)
        self.assertEqual([str(f) for f in (T / "keel").rglob("*") if f.is_file()], [])   # keel's cache of diagrams: any session's

    def test_no_word_of_the_scope_leaves_it(self):
        self.assertEqual(spilled(WORDS), [])
        self.assertIn("gh pr list --repo acme/kestrel-app", self.argv)
        self.assertIn("git -C %s" % (P / "kestrel-app"), self.argv)
        self.assertEqual([w for w in WORDS + OTHERS if w in self.argv.casefold()], [])   # no title, path or word on a command line
        self.assertNotIn("duo-lib --state", self.argv)   # the shared repo is neither scope's: never asked about

    def test_no_word_of_another_scope_comes_in(self):
        kept = "".join(f.read_text(encoding="utf-8") for f in CONSOLE.rglob("*") if f.is_file())
        self.assertEqual([w for w in OTHERS + ("osprey",) if w in kept.casefold()], [])

    def test_the_page_is_the_report_alone(self):
        self.assertIn('window.__q = "?view=reports&day=%s"' % DAY, self.page)
        self.assertNotRegex(scope_page.READ_ONLY, r"\.sheet\b|\.scrim\b")   # a picture opens large in the board's own sheet
        self.assertIn('data-receipt="{}"', self.page.replace("&quot;", '"'))
        self.assertEqual((self.state["columns"], self.state["later"]), ([], []))


class Refused(unittest.TestCase):
    def said(self, r):
        return r.returncode, "refused" in r.stderr, str(T) in r.stderr, r.stdout

    def test_a_caller_outside_the_scope(self):
        before = sorted(str(f) for f in T.rglob("console*"))
        for cwd in (T, "plain", "osprey-notes", "duo-lib"):   # the last: both scopes take it
            self.assertEqual(self.said(cli("--scope", "kestrel", cwd=cwd)), (3, True, False, ""), cwd)
        self.assertEqual(self.said(cli("--scope", "nosuch")), (3, True, False, ""))
        (T / "torn.json").write_text('{"repos": {')
        self.assertEqual(self.said(cli("--scope", "kestrel", CLAUDE_REPOS_JSON=str(T / "torn.json"))), (3, True, False, ""))
        self.assertEqual(sorted(str(f) for f in T.rglob("console*")), before)
        r = subprocess.run([sys.executable, str(HERE.parent / "bin/scope_brief.py"), "run", "kestrel"], cwd=str(P / "osprey-notes"), capture_output=True, text=True)
        self.assertEqual(self.said(r), (3, True, False, ""))
        for kind in ("docs", "answers", "landings"):
            r = subprocess.run([sys.executable, str(HERE.parent / "bin/scope_reports.py"), kind, "kestrel"], cwd=str(P / "osprey-notes"), capture_output=True, text=True)
            self.assertEqual((r.returncode, r.stdout), (1, ""))

    def test_the_words_that_do_not_go_together(self):
        for args, why in ((("--scope", "kestrel", "--day", "1999-01-01"), "the report holds"), (("--scope", "kestrel", "--task", "x"), "--task"), ((), "--task"), (("--task", "x", "--open"), "--scope")):
            r = cli(*args)
            self.assertEqual((r.returncode, why in r.stderr, r.stdout), (2, True, ""), args)


class Unread(unittest.TestCase):
    def setUp(self):
        self.addCleanup(reset)

    def test_no_login_with_room_leaves_the_counted_summary(self):
        reset("no-room")
        self.assertEqual(cli("--scope", "kestrel", "--day", DAY).returncode, 0)
        b = snapshot()[1]["days"][-2]["brief"]
        self.assertEqual((calls(), b["model"], b["headline"], b["state"]), ([], None, "", "ok"))
        self.assertIn("quaywords", b["issues"][0]["text"])

    def test_a_reader_that_does_not_answer(self):
        reset("gh-hangs", "no-room")
        started = time.time()
        r = cli("--scope", "kestrel", "--day", DAY, SCOPE_DOC_DEADLINE=str(time.time() + 25), USAGE_DATA=str(T / "nowhere"))
        self.assertEqual((r.returncode, "landings, spend" in r.stderr), (0, True), r.stderr)
        self.assertLess(time.time() - started, 90)
        d = snapshot()[1]["days"][-2]
        self.assertEqual((d["landed"], d["prs_unread"], d["spend_list"], d["spend_pending"]), ([], True, None, True))
        self.assertEqual((d["resources"]["tokens"]["state"], "vendors" in d["resources"]["tokens"]), ("unread", False))
        self.assertTrue(d["groups"] and d["events"])   # the docs still read
        self.assertEqual(day_brief.figures(d).get("landings"), None)

    def test_docs_that_do_not_read_sort_nothing(self):
        days = copy.deepcopy(DAYS)
        landed = {"rows": [{"at": AT, "repo": "kestrel-app", "branch": "claude/h/x-door", "title": "A door", "number": "12", "url": None}]}
        scope_days.fill(days, {"landings": landed}, [], lambda _c: "mine", str)
        self.assertEqual((days[-2]["groups"], days[-2]["orphans"], len(days[-2]["landed"]), days[-1]["blocked"]), (None, [], 1, None))
        self.assertEqual({(d.get("docs_unread"), d.get("answers_unread"), d.get("prs_unread")) for d in days}, {(True, True, None)})
        days = copy.deepcopy(DAYS)
        scope_days.fill(days, {"docs": {"rows": []}, "answers": {"rows": []}}, [], lambda _c: "mine", str)
        self.assertEqual({(d.get("docs_unread"), d.get("answers_unread"), d.get("prs_unread")) for d in days}, {(None, None, True)})

    def test_a_day_whose_docs_did_not_read_is_summed_up_once_they_do(self):
        reset()
        c, reg, _, console = scope_doc.judge("kestrel", str(P / "kestrel-notes"))
        with _cwd(P / "kestrel-notes"), contextlib.redirect_stdout(io.StringIO()):
            got = {k: scope_reports.read("kestrel", k) for k in scope_reports.DAY_READERS}
            for docs, asked in ((None, 0), (got["docs"], 1)):
                days = copy.deepcopy(DAYS)
                for d in days:
                    d.update(spend_list=None, spend_eff=None)
                scope_days.report(days, "kestrel", c, reg, dict(got, docs=docs), [], scope_doc.membership(c, reg, "kestrel"), 0.5, console)
                self.assertTrue(days[-2]["landed"])
                self.assertEqual(days[-2]["blocked"], [] if docs else None)
                self.assertEqual((scope_brief.run("kestrel"), len(calls())), (0, asked))

    @unittest.skipUnless(shutil.which("node"), "node draws the page's own functions")
    def test_the_page_says_unread_and_never_zero(self):
        base = dict(copy.deepcopy(DAYS[-2]), landed=[{"what": "#1", "kind": "pr", "t": "10:00", "repo": "kestrel-app"}] * 3, groups=[], spend={})
        done = dict(base, ships_done=1, finished=[{"step": "S1", "ship": "p", "title": "x"}])
        clear = dict(base, brief={"state": "ok", "made": "09:00", "headline": "", "achievements": [], "issues": [], "anomalies": []})
        few = {"prs%d" % n: dict(clear, landed=base["landed"][:n], prs_unread=True, groups=None) for n in range(3)}
        team = {"team": dict(base, sent=[{"what": "#7", "kind": "pr", "t": "11:00", "repo": "kestrel-app", "title": "a gate"}], others=2), "dark": dict(base, sent_unread=True, others=1)}
        cases = {**team, "quiet": dict(base, landed=base["landed"][:1]), "clear": clear, "murky": dict(clear, groups=None, docs_unread=True, blocked=None), "one": dict(base, reports={"left_out": 1}),
                 "more": dict(base, reports={"left_out": 2}), "none": dict(base, reports={"left_out": 0}), **few, "read": base, "both": dict(base, groups=None, docs_unread=True, answers_unread=True), "plan": dict(done, groups=None, docs_unread=True)}
        r = subprocess.run(["node", "-e", PAGE, str(HERE.parent / "bin/board.js"), json.dumps(cases)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        got = {k: {f: re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", x)).strip() for f, x in v.items()} for k, v in json.loads(r.stdout).items()}
        self.assertIn("3 landed 3 PRs 0 ships finished 0 steps done 0 decided you 0 · the skippers 0", got["read"]["sea"])
        self.assertIn("Decided 0 you 0", got["read"]["lists"])
        self.assertIn("You answered nothing this day.", got["read"]["decided"])
        self.assertEqual([got["prs%d" % n]["headline"] for n in range(3)], ["The landings did not read.", "At least 1 change landed across 1 ship.", "At least 2 changes landed across 1 ship."])
        self.assertIn("Sent, not merged yet 1 opened this day, still waiting", got["team"]["lists"])
        self.assertIn("2 merges by other people in the same repos are left out.", got["team"]["lists"])
        self.assertIn("What was sent and still waits did not read.", got["dark"]["lists"])
        self.assertIn("1 merge by other people in the same repos is left out.", got["dark"]["lists"])
        self.assertNotRegex(got["read"]["lists"], "Sent|other people")
        self.assertRegex(got["quiet"]["headline"], r"^A quiet \w+: one landing\.$")
        self.assertEqual({k: "Clear water" in v["whole"] for k, v in got.items() if k in ("clear", "murky", "prs0")}, {"clear": True, "murky": False, "prs0": False})
        self.assertIn("the blocked steps did not read", got["murky"]["whole"])
        left = " not in this report: another scope uses the same folder name."
        self.assertEqual([("1 checkout of this scope is" + left) in got["one"]["whole"], ("2 checkouts of this scope are" + left) in got["more"]["whole"], left in got["none"]["whole"] + got["read"]["whole"]], [True, True, False])
        both = got["both"]
        self.assertIn("unread ships finished the docs did not read unread decided the docs’ history did not read", both["sea"])
        self.assertIn("Decided — unread", both["lists"])
        self.assertEqual((both["decided"], both["headline"]), ("The decisions did not read: no count, never zero.", "3 changes landed."))
        self.assertIn("3 landed, decisions unread,", json.loads(r.stdout)["both"]["week"])
        self.assertIn("at least 1 ship finished the docs did not read 0 decided", got["plan"]["sea"])
        self.assertIn("Steps done ≥1 the docs did not read", got["plan"]["lists"])

    def test_a_kept_file_of_another_shape_costs_itself_and_heals(self):
        reset()
        self.assertEqual(cli("--scope", "kestrel", "--day", DAY).returncode, 0)
        kept = CONSOLE / "day/day-brief.json"
        held = json.loads(kept.read_text())
        del held["days"][DAY]["out"]["anomalies"]   # as a release that adds a list finds the words of the one before
        for name, doc in ((day_brief.KEPT, held), (day_brief.KEPT, ["x"]), (day_brief.HELD, {"fence": held["fence"], "days": {DAY: ["x"]}}), (day_brief.FIGURES, ["x"]),
                          (day_brief.FIGURES, {"fence": held["fence"], "ships": {"doc:kestrel-notes:docs/gullwords-%s.md" % DAY: ["x"]}})):
            (CONSOLE / "day" / name).write_text(json.dumps(doc))
            r = cli("--scope", "kestrel", "--day", DAY, HELM_DAY_JOB="0")
            self.assertEqual((r.returncode, r.stderr), (0, "" if name == day_brief.FIGURES else "not read this time: summary\n"), (name, r.stderr))   # the pictures are drawn again first
            d = snapshot()[1]["days"][-2]
            self.assertEqual((len(d["landed"]), len(d["ships"]), d["brief"]["state"]), (3, 1, "ok"))
            r = cli("--scope", "kestrel", "--day", DAY, HELM_DAY_JOB="0")   # the pass after it reads clean
            self.assertEqual((r.returncode, r.stderr), (0, ""), name)
        reset()
        with _cwd(P / "kestrel-app"), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual((scope_brief.run("kestrel"), len(calls())), (0, 1))   # and the summary is asked for again

    def test_only_the_kept_file_that_fails_is_taken_away(self):
        reset()
        self.assertEqual(cli("--scope", "kestrel", "--day", DAY).returncode, 0)
        day, early = CONSOLE / "day", DAYS[2]["date"]
        fence = json.loads((day / day_brief.KEPT).read_text())["fence"]
        step = {"id": "doc:gone", "ship": "Gone", "step": "S9", "title": "t", "why": "waits", "repo": "kestrel-app"}
        (day / day_brief.HELD).write_text(json.dumps({"fence": fence, "days": {early: [step]}}))
        good = {n: (day / n).read_text() for n in (day_brief.HELD, day_brief.FIGURES, day_brief.KEPT)}
        bad = json.loads(good[day_brief.KEPT])
        del bad["days"][DAY]["out"]["anomalies"]
        ship = "doc:kestrel-notes:docs/gullwords-%s.md" % DAY
        c, reg, _, _ = scope_doc.judge("kestrel", str(P / "kestrel-notes"))
        raw = copy.deepcopy(DAYS)
        raw[-2]["ships"] = [{"id": ship, "name": "Gullwords", "brings": "", "repo": "kestrel-notes"}]

        def kept(name=None, text=None, fault=None):
            """The files left after a pass that found TEXT in NAME, the early day's steps and the ship's pictures as it shows them."""
            for n, t in good.items():
                (day / n).write_text(text if n == name else t)
            days = copy.deepcopy(raw)
            with scope_days.private(CONSOLE), contextlib.redirect_stderr(io.StringIO()), mock.patch.object(day_brief, "counted", fault or day_brief.counted):
                failed = scope_days._attach(days, raw, fence, str)
            self.assertEqual(list(day.glob("*.aside")), [])
            return failed, sorted(n for n in good if (day / n).exists() and json.loads((day / n).read_text()) == json.loads(text if n == name else good[n])), [b["step"] for b in days[2].get("blocked") or ()], len(days[-2]["ships"][0].get("figures") or ())
        every = sorted(good)
        self.assertEqual(kept(), (set(), every, ["S9"], 1))
        self.assertEqual(kept(day_brief.KEPT, json.dumps(bad)), ({"summary"}, [n for n in every if n != day_brief.KEPT], ["S9"], 1))
        self.assertEqual(kept(day_brief.FIGURES, json.dumps({"fence": fence, "ships": {ship: ["x"]}})), ({"summary"}, [n for n in every if n != day_brief.FIGURES], ["S9"], 0))
        self.assertEqual(kept(day_brief.HELD, json.dumps({"fence": fence, "days": {early: ["x"]}})), ({"summary"}, [n for n in every if n != day_brief.HELD], [], 1))
        self.assertEqual(kept(fault=mock.Mock(side_effect=KeyError("x")))[:2], ({"summary"}, every))   # the fault is in none of them

    def test_the_owner_s_time_of_another_shape_is_unread(self):
        shared = CACHE / "day-resources.json"
        held = shared.read_text()
        self.addCleanup(shared.write_text, held)
        for doc in (held.replace('"at": ', '"at": "noon", "was": '), "[]", '{"days": {"%s": {"attention": {"state": ["ok"]}}}}' % DAY):
            shared.write_text(doc)
            r = cli("--scope", "kestrel", "--day", DAY, HELM_DAY_JOB="0")
            self.assertEqual((r.returncode, "Traceback" in r.stderr), (0, False), r.stderr)
            res = snapshot()[1]["days"][-2]["resources"]
            self.assertEqual(res["attention"]["state"], "unread")

    def test_a_report_that_fails_leaves_the_scope_its_document(self):
        c, reg, _, console = scope_doc.judge("kestrel", str(P / "kestrel-notes"))
        got = {"landings": {"rows": []}, "usage": None, "docs": {"rows": []}, "answers": {"rows": []}}
        blind = mock.Mock(torn=False, blind=True)
        for what, new in (("ScopeFence", lambda *a: blind), ("fill", mock.Mock(side_effect=KeyError("tidewords"))), ("resources", mock.Mock(side_effect=TypeError("tidewords")))):
            days, said = copy.deepcopy(DAYS), io.StringIO()
            with _cwd(P / "kestrel-notes"), mock.patch.object(scope_days, what, new), contextlib.redirect_stderr(said):
                failed = scope_days.report(days, "kestrel", c, reg, got, [], scope_doc.membership(c, reg, "kestrel"), 0.5, console)
            self.assertNotIn("tidewords", said.getvalue())
            self.assertEqual({p["state"] for d in days for k, p in d["resources"].items() if what == "resources" or k != "attention"}, {"unread"}, what)
            if what == "resources":
                self.assertEqual((failed, days[-1].get("docs_unread")), ({"resources"}, None))
            else:
                self.assertEqual((failed, {(d["prs_unread"], d["docs_unread"], d["answers_unread"], d["groups"]) for d in days}), ({"landings", "docs", "answers"}, {(True, True, True, None)}))
        doc = P / ("kestrel-notes/docs/gullwords-%s.md" % DAY)
        ship = {"id": "doc:kestrel-notes:docs/gullwords-%s.md" % DAY}
        doc.chmod(0o200)
        self.addCleanup(doc.chmod, 0o644)
        with _cwd(P / "kestrel-notes"), scope_days.private(console) as d:
            day_brief._save(d / day_brief.FIGURES, {"fence": "key", "ships": {ship["id"]: [{"src": "kept"}]}})
            scope_days.draw([{"ships": [ship]}], "kestrel", c, reg, "key")   # the doc reads no more: its picture stands
            self.assertEqual(json.loads((d / day_brief.FIGURES).read_text())["ships"], {ship["id"]: [{"src": "kept"}]})

    def test_a_page_that_cannot_be_written_says_so_without_a_path(self):
        said = io.StringIO()
        with _cwd(P / "kestrel-app"), mock.patch.dict(os.environ, HELM_DAY_JOB="0"), contextlib.redirect_stderr(said), \
                mock.patch.object(scope_doc, "_write", side_effect=PermissionError(13, "Permission denied", str(CONSOLE / "report.html"))):
            self.assertEqual(scope_page.main("kestrel"), 1)
        self.assertEqual(("was not written" in said.getvalue(), str(T) in said.getvalue()), (True, False), said.getvalue())

    def test_a_picture_is_never_read_through_a_link(self):
        docs, there = P / "kestrel-notes/docs", P / "osprey-notes/docs"
        words = "![Harbour](%s/strip.png)\n"
        (there / "theirs").mkdir()
        self.addCleanup(shutil.rmtree, there / "theirs")
        (there / "theirs/strip.png").write_bytes(PNG)
        (there / "theirs.md").write_text(words % "theirs")
        made = [docs / "theirs.md", docs / "theirs", docs / "ours.md", docs / "ours", there / "theirs.md"]
        self.addCleanup(lambda: [f.unlink() for f in made])
        (docs / "theirs.md").symlink_to(there / "theirs.md")   # the doc is another scope's
        (docs / "theirs").symlink_to(there / "theirs")
        (docs / "ours.md").write_text(words % "ours")
        (docs / "ours").symlink_to(there / "theirs")           # its folder is
        for n, word in (("own", "kestrel"), ("told", "osprey")):   # an svg's words are read: one naming another scope is left out
            (docs / n).mkdir()
            self.addCleanup(shutil.rmtree, docs / n)
            (docs / n / "strip.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="9" height="9"><text>%s</text></svg>' % word)
            (docs / (n + ".md")).write_text("![Harbour](%s/strip.svg)\n" % n)
            made.append(docs / (n + ".md"))
        c, reg, _, console = scope_doc.judge("kestrel", str(P / "kestrel-notes"))
        ships = [{"id": "doc:%s:docs/%s.md" % x} for x in (("kestrel-notes", "theirs"), ("kestrel-notes", "ours"), ("osprey-notes", "theirs"), ("kestrel-notes", "gullwords-" + DAY), ("kestrel-notes", "own"), ("kestrel-notes", "told"))]
        with _cwd(P / "kestrel-notes"), scope_days.private(console) as d:
            scope_days.draw([{"ships": ships}], "kestrel", c, reg, "key")
            got = json.loads((d / day_brief.FIGURES).read_text())["ships"]
        self.assertEqual({k: len(v) for k, v in got.items()}, {ships[1]["id"]: 0, ships[3]["id"]: 1, ships[4]["id"]: 1, ships[5]["id"]: 0})

    def answered(self, kind="answers"):
        with _cwd(P / "kestrel-notes"):
            return scope_reports.read("kestrel", kind)

    def test_docs_or_answers_that_git_or_the_disk_would_not_tell(self):
        app, notes = P / "kestrel-app", P / "kestrel-notes"
        self.assertEqual([bool(self.answered(k)["rows"]) for k in ("docs", "answers")], [True, True])
        (app / ".git/refs/heads/gone").write_text("1" * 40 + "\n")   # `git log --all` stops there
        (CONSOLE / "day/answers.json").unlink()                        # else the rows a pass before saw are read again
        try:
            self.assertIsNone(self.answered())
        finally:
            (app / ".git/refs/heads/gone").unlink()
        self.assertTrue(self.answered()["rows"])
        doc, sub = notes / ("docs/gullwords-%s.md" % DAY), notes / ("docs/gullwords-%s" % DAY)
        for shut in (doc, sub, notes / "docs"):
            mode = shut.stat().st_mode
            shut.chmod(0o200 if shut != notes / "docs" else 0o400)   # the last lists its names and opens nothing
            try:
                self.assertIsNone(self.answered("docs"), shut)
            finally:
                shut.chmod(mode)
        (notes / "docs/dangling.md").symlink_to(notes / "docs/nowhere.md")   # a link to nothing is no doc, and no failure
        self.addCleanup((notes / "docs/dangling.md").unlink)
        self.assertTrue(self.answered("docs")["rows"])

    def early(self):
        """A doc with an answer, committed on a branch of its own that has not landed."""
        app, rel = P / "kestrel-app", "docs/early-%s.md" % DAY
        subprocess.run([GIT, "-C", str(app), "checkout", "-qb", "claude/h/x-early"], check=True)
        self.addCleanup(subprocess.run, [GIT, "-C", str(app), "branch", "-qD", "claude/h/x-early"], check=True)
        self.addCleanup(subprocess.run, [GIT, "-C", str(app), "checkout", "-q", "main"], check=True)
        (app / rel).write_text(DOC % (DAY, DAY, " B", DAY, DAY, "todo"))
        commit("kestrel-app", AT + 60)
        subprocess.run([GIT, "-C", str(app), "checkout", "-q", "main"], check=True)
        return app, rel

    def test_a_doc_on_its_own_branch_alone_has_no_link(self):
        app, rel = self.early()
        urls = {r["rel"]: r["url"] for r in self.answered()["rows"]}
        self.assertEqual((urls[rel], urls["docs/tidewords-%s.md" % DAY]), (None, "https://github.com/acme/kestrel-app/blob/main/docs/tidewords-%s.md" % DAY))
        (app / rel).write_text(DOC % (DAY, DAY, " B", DAY, DAY, "todo"))   # in the folder, not on main: a 404 all the same
        self.addCleanup((app / rel).unlink)
        self.assertEqual([r["url"] for r in self.answered("docs")["rows"] if r["rel"] == rel], [None])

    def test_an_old_version_git_will_not_give_leaves_the_answers_unread(self):
        app, rel, branch = P / "kestrel-app", "docs/older-%s.md" % DAY, "claude/h/x-older"

        def git(*args):
            return subprocess.run([GIT, "-C", str(app), *args], check=True, capture_output=True, text=True).stdout.strip()
        self.addCleanup(git, "branch", "-qD", branch)
        self.addCleanup(git, "reset", "-q", "--hard", git("rev-parse", "HEAD"))
        git("checkout", "-qb", branch)
        (app / rel).write_text(DOC % (DAY, DAY, " B", DAY, DAY, "todo"))
        commit("kestrel-app", AT - 20 * 86400)
        blob = git("rev-parse", "HEAD:" + rel)
        git("checkout", "-q", "main")
        (app / rel).write_text(DOC % (DAY, DAY, " B", DAY, DAY, "todo") + "\nLanded.\n")
        commit("kestrel-app", AT + 120)
        (CONSOLE / "day/answers.json").unlink(missing_ok=True)
        self.assertEqual([r for r in self.answered()["rows"] if r["rel"] == rel], [])   # given before the week, landed in it
        (CONSOLE / "day/answers.json").unlink()
        there = app / ".git/objects" / blob[:2] / blob[2:]
        there.rename(there.with_suffix(".held"))
        try:
            self.assertIsNone(self.answered())
        finally:
            there.with_suffix(".held").rename(there)

    def test_a_first_read_cut_short_goes_on_from_there(self):
        c, reg, _, console = scope_doc.judge("kestrel", str(P / "kestrel-notes"))
        self.early()
        kept, real, n = CONSOLE / "day/answers.json", {"_doc_answers": h._doc_answers, "_doc_held": h._doc_held}, []

        def cut(fn, after):
            n.clear()

            def one(*a):
                n.append(1)
                if len(n) > after:
                    raise KeyboardInterrupt   # the reader's child killed at its bound
                return real[fn](*a)
            return mock.patch.object(h, fn, one)
        kept.unlink()
        with _cwd(P / "kestrel-notes"), scope_days.private(console), mock.patch.object(h, "KEEP_S", 0):
            for fn, after, key in (("_doc_answers", 2, h.ANSWER_KEY), ("_doc_held", 2, "b7:")):   # a commit's doc, then a blob of its history
                with cut(fn, after), self.assertRaises(KeyboardInterrupt):
                    scope_reports.answers("kestrel", c, reg)
                self.assertTrue([k for k in json.loads(kept.read_text()) if k.startswith(key)], fn)
            self.assertTrue(scope_reports.answers("kestrel", c, reg)["rows"])

    def test_a_folder_name_two_scopes_use_costs_that_checkout_alone(self):
        keys = ("clients/app", "a-side/notes", "b-side/app", "both/lib")
        for k in keys:
            subprocess.run([GIT, "init", "-q", str(P / k)], check=True)
            self.addCleanup(shutil.rmtree, P / k.split("/")[0])
        reg = {"repos": dict.fromkeys(keys, {}), "scopes": {"ay": {"confidential": True, "repos": ["a-side/notes", "clients/app", "both/lib"]},
                                                            "bee": {"confidential": True, "repos": ["b-side/app", "both/lib"]}}}
        c = helmlib._common()
        judge = scope_doc.membership(c, reg, "ay")
        self.assertEqual([judge({"_cwd": str(P / k)}) for k in keys], ["split", "mine", "split", "split"])
        left = []
        self.assertEqual([t for _, t, _ in scope_reports.own_tops("ay", c, reg, left)], [P / "a-side/notes"])   # both/lib is truly shared
        self.assertEqual(left, [P / "clients/app"])
        (T / "names.json").write_text(json.dumps(reg))
        with _cwd(P / "a-side/notes"), mock.patch.dict(os.environ, CLAUDE_REPOS_JSON=str(T / "names.json")):
            self.assertEqual([scope_reports.read("ay", k)["left_out"] for k in ("docs", "landings")], [1, 1])   # each reader's own child says how many
        (P / "clients/app/.git").rename(P / "clients/app/.held")
        (P / "clients/app/.git").symlink_to(P / "b-side/app/.git")   # now git does read the other scope's repo there
        with self.assertRaises(ValueError):
            scope_reports.own_tops("ay", c, reg)

    def test_a_link_out_of_the_scope_is_never_followed(self):
        app, there = P / "kestrel-app/.git/claude/autofinished", P / "osprey-notes/.git/claude/autofinished"
        there.write_text("%s landed claude/h/x-ospreywords\n" % iso(AT))
        held = app.read_text()
        app.unlink()
        app.symlink_to(there)
        try:
            with _cwd(P / "kestrel-app"):
                self.assertIsNone(scope_reports.read("kestrel", "landings"))
        finally:
            app.unlink()
            app.write_text(held)
        gitdir = P / "kestrel-app/.git"
        gitdir.rename(P / "kestrel-app/.held")
        gitdir.symlink_to(P / "osprey-notes/.git")
        try:
            with _cwd(P / "kestrel-notes"):
                self.assertEqual([scope_reports.read("kestrel", k) for k in ("landings", "docs", "answers")], [None] * 3)
        finally:
            gitdir.unlink()
            (P / "kestrel-app/.held").rename(gitdir)
        day, out = CONSOLE / "day", T / "elsewhere"
        out.mkdir(exist_ok=True)
        if day.exists():
            day.rename(CONSOLE / "day.held")
        else:
            CONSOLE.mkdir(exist_ok=True)
        day.symlink_to(out)
        try:
            r = cli("--scope", "kestrel")
            self.assertEqual((r.returncode, list(out.iterdir())), (3, []))
        finally:
            day.unlink()
            if (CONSOLE / "day.held").exists():
                (CONSOLE / "day.held").rename(day)


@contextlib.contextmanager
def _cwd(path):
    was = os.getcwd()
    os.chdir(str(path))
    try:
        yield
    finally:
        os.chdir(was)


class Job(unittest.TestCase):
    """The five-minute pass's detached summary."""

    def setUp(self):
        reset()
        self.assertEqual(cli("--scope", "kestrel", HELM_DAY_JOB="0").returncode, 0)   # leaves the week in day/, asks no model
        self.assertEqual(calls(), [])

    def test_every_day_that_is_due_and_nothing_once_the_fence_moves(self):
        with _cwd(P / "kestrel-app"), contextlib.redirect_stdout(io.StringIO()):
            real = scope_doc.judge
            for moved in (scope_doc.Refused("no"), None):   # the scope was taken away, or its repos changed, after the week was kept
                seen = []

                def judge(name, *a, seen=seen, moved=moved, **kw):
                    seen.append(name)
                    if len(seen) > 1 and moved:
                        raise moved
                    c, reg, sc, con = real(name, *a, **kw)
                    return c, dict(reg, repos=dict(reg["repos"], more={})) if len(seen) > 1 else reg, sc, con
                with mock.patch.object(scope_doc, "judge", judge):
                    self.assertEqual(scope_brief.run("kestrel"), 0)
                self.assertEqual((len(seen), calls()), (2, []))
            self.assertEqual(scope_brief.run("kestrel"), 0)
        self.assertEqual([c["day"]["day"] for c in calls()], [DAYS[-2]["label"]])   # the one day anything landed
        self.assertEqual(os.environ["PLAN_CACHE_DIR"], str(CACHE))
        self.assertEqual(spilled(WORDS), [])

    def test_it_starts_by_itself_at_most_every_half_hour(self):
        with contextlib.suppress(OSError):
            (CONSOLE / "day/day-brief.started").unlink()
        with _cwd(P / "kestrel-app"), mock.patch.object(day_brief.subprocess, "Popen") as start:
            self.assertEqual([scope_brief.kick("kestrel", CONSOLE) for _ in range(2)], [True, False])
            with mock.patch.dict(os.environ, HELM_DAY_JOB="0"):
                self.assertFalse(scope_brief.kick("kestrel", CONSOLE))
        self.assertEqual(start.call_args[0][0][1:], [str(HERE.parent / "bin/scope_brief.py"), "run", "kestrel"])
        self.assertTrue(start.call_args[1]["start_new_session"])
        self.assertEqual(start.call_args[1]["stdout"].name, str(CONSOLE / "day/day-brief.log"))

    def test_the_job_it_starts_asks_from_a_neutral_folder(self):
        with contextlib.suppress(OSError):
            (CONSOLE / "day/day-brief.started").unlink()
        with _cwd(P / "kestrel-app"), mock.patch.dict(os.environ, SHELL, **NEEDED):
            self.assertTrue(scope_brief.kick("kestrel", CONSOLE))   # the child itself, as the pass starts it
        until = time.time() + 60
        while time.time() < until and not (CONSOLE / "day/day-brief.json").exists():
            time.sleep(0.1)
        self.assertTrue((CONSOLE / "day/day-brief.json").exists(), (CONSOLE / "day/day-brief.log").read_text())
        call, = calls()
        self.assertEqual((call["cwd"], told(call), "PLAN_CACHE_DIR" in call["env"]), (str(CACHE), ([], {}), False))

    def test_a_repo_the_registry_names_twice_has_no_route(self):
        c = helmlib._common()
        self.assertEqual(scope_brief.routes("kestrel", c, REG), {"kestrel-notes": "kestrel-notes", "kestrel-app": "kestrel-app"})   # never duo-lib
        with mock.patch.object(scope_doc, "membership", lambda *_a: lambda _c: "mine"):
            self.assertEqual(scope_brief.routes("kestrel", c, {"repos": {"a/x": {}, "b/x": {}, "y": {}}}), {"x": None, "y": "y"})


class Parts(unittest.TestCase):
    def test_a_fork_s_landings_are_its_own(self):
        reset()
        with _cwd(P / "kestrel-app"):
            self.assertEqual(sorted(scope_reports.merged_since(P / "kestrel-app", DAY)), ["11", "12", "13", "14"])
            with mock.patch.object(gh_prs, "origin_slug", lambda _t: None):   # no name GitHub knows: the folder's own, as before
                self.assertEqual(sorted(scope_reports.merged_since(P / "kestrel-app", DAY)), ["31"])

    def test_the_owner_s_time_is_optional(self):
        day = {"date": "2026-11-10", "ends": 100.0}

        def read(part, at=None):
            return scope_days.by_scope({"days": {"2026-11-10": {"at": time.time() if at is None else at, "fence": "k", "attention": part}}}, "kestrel", "mark", fence)(day)
        fence = "k"
        row = {"scope": "kestrel", "min": 0, "overhead": None}
        self.assertEqual([(r["state"], r.get("active_min")) for r in (
            scope_days.by_scope({}, "kestrel", "mark", fence)(day), read(None), read({"state": "unread", "why": "x"}), read({"state": "ok", "by_scope": None}), read({"state": "ok", "by_scope": []}),
            read({"state": "ok", "by_scope": [dict(row, min=None)]}), read({"state": "ok", "by_scope": [row]}), read({"state": "partial", "why": "y", "by_scope": [dict(row, scope="mark", min=7)]}),
            read({"state": "ok", "by_scope": [dict(row, min=7)]}, at=50.0))],
            [("unread", None)] * 6 + [("ok", 0), ("partial", 7), ("partial", 7)])
        same = read({"state": "ok", "by_scope": [dict(row, min=7)]})
        for fence in ("another", None):   # a finished day keeps the split of the registry it was read under
            got = read({"state": "ok", "by_scope": [dict(row, min=7)]})
            self.assertEqual((same.get("before"), same["state"], got["before"], got["state"], got["active_min"]), (None, "ok", True, "partial", 7))

    def test_the_page_shows_the_scope_s_time_and_no_more(self):
        """Its total and its overhead alone, through the reader every board's day goes through: nothing said of messages, sources or
        sessions, which no reader splits by scope, no empty bar, and a split from before the list changed never as exact."""
        def day(at=None, fence="k", **row):
            shared = {"days": {DAY: {"at": time.time(), "fence": "k", "attention": {"state": "ok", "active_min": 300, "parts": {"typing": {"min": 300, "state": "ok"}},
                      "by_session_top": [{"title": "the ospreywords plan", "scope": None, "min": 99, "url": None}], "by_scope": [dict({"scope": "kestrel", "min": 102, "overhead": 6}, **row)]}}}}
            part = day_brief.owner_time(scope_days.by_scope(shared, "kestrel", "mark", fence)(DAYS[-2]), str)
            tokens = {"state": "ok", "vendors": [{"vendor": "claude", "name": "Claude", "tokens": 9, "list": 1.0, "eff": 0.5, "state": "ok"}]}
            return dict(copy.deepcopy(DAYS[-2]), spend={"loose": 1.0}, spend_source="usage", spend_pending=False, spend_list=1.0, spend_eff=0.5, header={"ratio": 0.5}, resources={"attention": part, "tokens": tokens})
        cases = {"now": day(), "none": day(overhead=0), "unknown": day(overhead=None), "before": day(fence="another")}
        r = subprocess.run(["node", "-e", PAGE, str(HERE.parent / "bin/board.js"), json.dumps(cases)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        tile = {k: re.search(r'data-k="res-time">(.*?)<div class="tile part"', v["whole"], re.S).group(1) for k, v in json.loads(r.stdout).items()}
        said = {k: re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", v)).strip() for k, v in tile.items()}
        self.assertEqual(said, {"now": "Your time about 1 h 42 m 6 m of it in no one session", "none": "Your time about 1 h 42 m", "unknown": "Your time about 1 h 42 m",
                                "before": "Your time about 1 h 42 m 6 m of it in no one session As counted before the list of repos and scopes changed."})
        self.assertEqual([w for w in ("split", "tparts", "tsess", "ospreywords") for v in json.loads(r.stdout).values() if w in v["whole"].split('data-k="res-time"')[1].split('data-k="res-tokens"')[0]], [])
        self.assertEqual({k: v["took"] for k, v in json.loads(r.stdout).items() if k in ("now", "before")},
                         {"now": "$0.50e of tokens, 1 h 42 m of your time.", "before": "At least $0.50e of tokens, 1 h 42 m of your time as counted before the list changed."})

    def test_tokens_are_a_floor_until_every_host_has_the_day(self):
        day = {"starts": 100.0, "ends": 200.0}
        rows = [{"at": 150.0, "cost_list": 0.333333, "tokens": 7, "session": "s"}]

        def read(spent, ratio=0.3):
            t = scope_days._tokens(day, spent, ratio, 1000.0, str)
            return t["state"], (t.get("vendors") or [{}])[0].get("state"), (t.get("vendors") or [{}])[0].get("eff")
        self.assertEqual(read(None), ("unread", None, None))
        self.assertEqual(read({"rows": [], "read_to": 90.0}), ("unread", None, None))
        self.assertEqual(read({"rows": rows, "read_to": 180.0}), ("partial", "partial", 0.1))
        self.assertEqual(read({"rows": rows, "read_to": 300.0}), ("partial", "ok", 0.1))   # the other vendors are unread still
        self.assertEqual(read({"rows": rows, "read_to": 300.0}, None), ("partial", "partial", None))
        self.assertGreaterEqual(read({"rows": rows, "read_to": 300.0})[2] / 0.3, 0.333333)   # the page needs all of the day's list price
        self.assertEqual(read({"rows": rows, "read_to": 300.0, "fenced": True}), ("partial", "partial", 0.1))
        for fenced in (True, False):
            d = dict(day)
            scope_days._spend([d], {"rows": [], "read_to": 300.0, "fenced": fenced}, None, None, None)
            self.assertEqual(d["spend_pending"], fenced)
        why = [scope_days._tokens(day, dict({"rows": rows}, **kw), 0.3, 1000.0, str)["why"] for kw in ({"read_to": 300.0, "fenced": True}, {"read_to": 0}, {"read_to": 100.0}, {"read_to": 180.0})]
        self.assertEqual([w.split(";")[0] for w in why], ["Claude: " + w for w in ("other machines keep this scope's rows to themselves", "this machine's own calls are not collected",
                                                                                 "not every machine has collected this day", "counted up to 180.0")])

    def test_a_usage_file_s_day_says_how_far_it_reaches_never_its_time(self):
        today = dt.datetime.fromtimestamp(time.time() - 7 * 3600).date()   # the board's day, its windows from 07:00

        def day(n):
            return (today - dt.timedelta(days=n)).isoformat()

        def midnight(n):
            return dt.datetime.combine(today - dt.timedelta(days=n), dt.time()).timestamp()

        def read(hosts, pull=None):
            """usage()'s read_to and fenced over HOSTS {name: (its newest day, when it last collected by the hour)}."""
            cfg = T / "config/plumb/usage.json"
            cfg.parent.mkdir(exist_ok=True)
            with tempfile.TemporaryDirectory() as t, mock.patch.dict(os.environ, USAGE_DATA=t), _cwd(P / "kestrel-app"), contextlib.redirect_stderr(io.StringIO()):
                for host, (n, hour) in hosts.items():
                    for d in {n, 3}:   # each file is written now, whatever day it holds
                        usage_rows(Path(t), host, day(d), [("kestrel-app", "", 1.0)])
                    if hour:
                        (Path(t) / host / ".collected-hour").write_text(json.dumps({"at": iso(hour)}))
                if pull is not None:
                    cfg.write_text(pull if isinstance(pull, str) else json.dumps({"hosts": {"testhost": {"pull": pull}}}))
                    self.addCleanup(cfg.unlink, missing_ok=True)
                got = scope_reports.usage("kestrel", helmlib._common(), REG)
                return got["read_to"], got["fenced"]
        hour = float(int(time.time()) - 600)
        self.assertEqual(read({"testhost": (0, None)}), (midnight(0), False))
        self.assertEqual(read({"testhost": (0, hour)}), (hour, False))
        self.assertEqual(read({"testhost": (0, hour), "node": (1, None)}), (midnight(1), True))
        self.assertEqual(read({"testhost": (0, hour), "node": (3, None)}), (hour, True))    # it stopped: it holds no day back
        self.assertEqual(read({"node": (0, hour)}), (0, True))                              # nothing of this machine's own
        two = {"testhost": (0, hour), "node": (0, hour)}
        for pull, fenced in ((["me@node:logs/node/"], False), (["me@node:logs/export/node"], True), ([{"source": "me@node:logs/node", "records_only": True}], True),
                             (["me@node:logs/other"], True), ("{torn", True)):
            self.assertEqual(read(two, pull), (hour, fenced), pull)

    def plan(self, pid, repo, topic, steps, doc=None):
        """A plan.json ship as the launcher leaves it, its STEPS {id: repo} done at AT; its tasks as state() reads them."""
        d = T / "plans" / pid
        d.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, T / "plans", ignore_errors=True)
        self.assertTrue(helmlib.guarded(str(P / "kestrel-app")))   # as on a real host: state() names no doc of these
        (d / "plan.json").write_text(json.dumps({"id": pid, "topic": topic, "repo": str(P / repo) if repo else None, "salt": "s", "tasks": {
            i: dict({"title": "a %s" % i, "branch": "claude/b%s" % i, "repo": str(P / r)}, **({"doc": str(P / r / doc)} if doc else {})) for i, r in steps.items()}}))
        (d / "events.jsonl").write_text("".join(json.dumps({"task": i, "status": st, "t": at}) + "\n" for i in steps for st, at in (("running", AT - 86400), ("built", AT))))
        return scope_page.tasks_of(time.time())

    def filled(self, tasks, docs=()):
        days = copy.deepcopy(DAYS)
        landed = [{"at": AT, "repo": "kestrel-app", "branch": "claude/bS1", "outcome": "landed", "detail": ""}]
        scope_days.fill(days, {"landings": {"rows": landed}, "docs": {"rows": list(docs)}, "answers": {"rows": []}}, tasks, scope_doc.membership(helmlib._common(), REG, "kestrel"), str)
        return days

    def test_a_plan_ship_s_card_and_the_doc_it_was_compiled_from(self):
        rec = {"sid": "doc:kestrel-app:docs/covered.md", "name": "Covered", "repo": "kestrel-app", "rel": "docs/covered.md", "slug": "covered", "brings": "", "verdict": "", "decisions": None,
               "started": None, "impact": [], "url": None, "steps": [{"id": "S1", "title": "t", "status": "done", "stamp": AT, "why": None, "branch": None}]}
        d = self.filled(self.plan("p1", "kestrel-app", "Plan one", {"S1": "kestrel-app", "S2": "kestrel-app"}, "docs/covered.md"), [rec])[-2]
        self.assertEqual((d["ships_done"], [s["name"] for s in d["ships"]], [(g["name"], g["finished"]) for g in d["groups"]], sorted(s["step"] for s in d["finished"])),
                         (1, ["Plan one"], [("Plan one", True)], ["S1", "S2"]))
        shutil.rmtree(T / "plans/p1")
        d = self.filled(self.plan("p2", "kestrel-app", "Plan two", {"S1": "kestrel-app", "S2": "osprey-notes"}))[-2]
        self.assertEqual((d["ships"], [(g["name"], g["finished"]) for g in d["groups"]], "a S2" in json.dumps(d)), ([], [("Plan two", False)], False))

    def test_another_scope_s_ship_keeps_its_topic(self):
        for repo, steps in (("osprey-notes", {"S1": "kestrel-app"}), (None, {"S1": "kestrel-app", "S2": "osprey-notes"})):
            tasks = self.plan("harbour-buyout", repo, "The ospreywords harbour buyout", steps)
            days = self.filled(tasks)
            said = json.dumps([days, day_brief.packet(days, 5, {"kestrel-app"})[0]])
            self.assertEqual([w for w in ("ospreywords", "buyout") if w in said], [])
            g, = days[-2]["groups"]
            self.assertEqual((g["name"], g["finished"], days[-2]["ships"], [s["title"] for s in days[-2]["finished"]]), (scope_days.FOREIGN, False, [], ["a S1"]))
            shutil.rmtree(T / "plans/harbour-buyout")

    def test_another_board_s_receipts_stay_on_it(self):
        with mock.patch.object(h, "read_receipts", side_effect=AssertionError("the shared receipts were read")):
            self.assertIn("board", h.board_page({"columns": []}, "t", receipts={}))

    def test_the_page_opens_only_for_a_person(self):
        with mock.patch.object(scope_page, "write", return_value=(T / "x.html", [])), mock.patch("webbrowser.open") as shown, contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            for who, n in (("CLAUDE_UNATTENDED", 0), ("", 1)):
                with mock.patch.object(h, "_unattended", lambda who=who: who):
                    self.assertEqual((scope_page.main("kestrel", show=True), shown.call_count), (0, n))

    def test_the_shared_reports_rows_are_the_same_bytes(self):
        with tempfile.TemporaryDirectory() as t:
            r = subprocess.run([sys.executable, str(HERE / "reports_rows_cases.py"), t], capture_output=True, text=True, timeout=240)
        self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-3000:])


if __name__ == "__main__":
    unittest.main()
