"""The shared board's Reports over one synthetic week, against the bytes it wrote before a scope's report shared its row
builders (scope_days, 2026-12-29): reports_rows.json holds the rows as helm_render wrote them before the lift. Run by
test_scope_days.py, in a folder of its own.
    python3 reports_rows_cases.py ROOT          compare
    python3 reports_rows_cases.py ROOT --print  the rows, to keep (only where the shared page's rows change on purpose)"""
import datetime as dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(sys.argv[1]).resolve()
REPO = HERE.parents[2]
AT = 1794600000.0   # 2026-11-13 12:00 in the board's zone
HOME, P = ROOT / "home", ROOT / "home/projects"
KEPT = HERE / "reports_rows.json"
SHOWN = ("date", "landed", "sent", "others", "finished", "ships_done", "events", "ship_names", "ships", "groups", "fixes", "upkeep", "orphans", "stopped", "blocked", "brief")

DOC = """# %s tables — a table a person can read (design, 2026-11-08)

Status: approved · owner: Sam · handed over 2026-11-08 · decisions: 1 of 1 answered

## Decisions

- **D1 — Which table?**
  - A — the long one
  - B — the short one

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:%s

## Action plan

- **S1 — Draw the table** · session `worker` · after: nothing · lines: 100 · status: %s
- **S2 — Print it** · session `worker` · after: S1 · lines: 100 · status: %s
"""


def git(top, *args, day=None):
    env = dict(os.environ)
    if day:
        env.update(GIT_AUTHOR_DATE=day + "T18:00:00Z", GIT_COMMITTER_DATE=day + "T18:00:00Z")
    subprocess.run(["git", "-C", str(top), *args], check=True, capture_output=True, env=env, timeout=60)


def week():
    """One open repo with a finished ship, one it still builds, an answer, landings by pull request and by the lander's
    log, and one that stopped; a confidential repo beside it, whose every word must stay out."""
    for r in ("delta", "sealed-app"):
        top = P / r
        (top / "docs").mkdir(parents=True)
        git(P, "init", "-q", str(top))
        git(top, "config", "remote.origin.url", "https://github.com/acme/%s.git" % r)
        done = "done 2026-11-1%d claude/h/2026-11-1%d-tide-s%d"
        for name, said, two, day in (("tide", "", "todo", "2026-11-09"), ("tide", " A", done % (2, 2, 2), "2026-11-11"),
                                     ("ebb", " B, the sealed-app way", "blocked — waits on the sealed-app key", "2026-11-12")):
            (top / ("docs/%s-2026-11-08.md" % name)).write_text(DOC % (name.title(), said, done % (0, 0, 1), two))
            git(top, "add", "-A", day=day)
            git(top, "commit", "-qm", "docs: %s" % name, day=day)
        (top / ".git/claude").mkdir(exist_ok=True)
        (top / ".git/claude/autofinished").write_text("\n".join((
            "2026-11-10T20:00:00+00:00 launched claude/h/2026-11-10-tide-s1 #11", "2026-11-11T20:00:00+00:00 landed claude/h/2026-11-11-a-new-door", "2026-11-12T18:00:05+00:00 launched pat/logged #28",
            "2026-11-12T21:00:00+00:00 stopped claude/h/2026-11-12-gauge ⚠ step 4 — the check of sealed-app is red",
            "2026-11-12T22:00:00+00:00 stopped claude/h/2026-11-12-again a red check", "2026-11-12T23:00:00+00:00 landed claude/h/2026-11-12-again")) + "\n")
    return {str(P / r): team(r) + [{"number": n, "state": "MERGED", "headRefName": br, "title": title, "url": "https://github.com/acme/%s/pull/%d" % (r, n),
                          "mergedAt": at} for n, br, title, at in (
        (12, "claude/h/2026-11-12-tide-s2", "tide: print it", "2026-11-12T19:00:00Z"), (13, "claude/h/2026-11-12-fix-clock", "helm: fix the clock", "2026-11-12T19:30:00Z"),
        (14, "claude/h/2026-11-12-words", "Docs: S2 is done", "2026-11-12T19:40:00Z"), (15, "claude/h/2026-11-13-open-door", "A new door", "2026-11-13T17:00:00Z"))] for r in ("delta", "sealed-app")}


def team(r):
    """What a repo shared with other people lists beside the fleet's own: their merge, one of ours from no fleet branch under
    the login's other spelling, one of theirs named as our step and one our lander landed, one a stale read still has open, and four still open, of which one is ours and offered for its merge."""
    return [{"number": n, "state": "OPEN" if opened else "MERGED", "isDraft": draft, "headRefName": br, "title": title, "author": {"login": who},
             "url": "https://github.com/acme/%s/pull/%d" % (r, n), "createdAt": opened, "mergedAt": None if opened else "2026-11-12T18:00:00Z"} for n, who, br, title, draft, opened in (
        (21, "pat", "pat/their-work", "Their own work", False, None), (22, "Fleet-Hand", "by-hand", "A change made by hand", False, None),
        (27, "pat", "pat/tide-s1-words", "Their words on our step", False, None), (28, "pat", "pat/logged", "Theirs, landed by our lander", False, None),
        (29, "fleet-hand", "claude/h/2026-11-12-both", "Merged a moment ago", False, None), (29, "fleet-hand", "claude/h/2026-11-12-both", "Merged a moment ago", False, "2026-11-12T17:00:00Z"),
        (23, "fleet-hand", "claude/h/2026-11-12-gate", "A gate that waits", False, "2026-11-12T18:30:00Z"), (24, "fleet-hand", "claude/h/2026-11-12-wip", "WIP: gate", False, "2026-11-12T18:31:00Z"),
        (25, "fleet-hand", "claude/h/2026-11-12-draft", "A draft", True, "2026-11-12T18:32:00Z"), (26, "pat", "pat/open", "Their open one", False, "2026-11-12T18:33:00Z"))]


def setup():
    cfg = ROOT / "config"
    (cfg / "regatta").mkdir(parents=True)
    (cfg / "regatta/guarded").write_text("")
    P.mkdir(parents=True)
    (ROOT / "repos.json").write_text(json.dumps({"machine_account": "fleet-hand", "owner_account": "sam-owner", "repos": {"delta": {"github": "acme/delta"}, "sealed-app": {"github": "acme/sealed-app"}},
                                                 "scopes": {"sealed": {"confidential": True, "repos": ["sealed-app"]}}}))
    (ROOT / "gitconfig").write_text("[user]\n\tname = Sam\n\temail = sam" + "@" + "example.invalid\n[init]\n\tdefaultBranch = main\n")
    for k in ("PLAN_NO_PEER", "CLAUDE_CONFIG_DIR", "HELM_GH", "GIT_DIR", "CLAUDE_CODE_SESSION_ID"):
        os.environ.pop(k, None)
    os.environ.update(HOME=str(HOME), REGATTA_CONFIG=str(cfg), REGATTA_HOME=str(REPO), CLAUDE_REPOS_JSON=str(ROOT / "repos.json"), PLANS_DIR=str(ROOT / "plans"),
                      ASK_CACHE_DIR=str(ROOT / "ask"), PLAN_CACHE_DIR=str(ROOT / "cache"), PLAN_HOST="testhost", PLAN_NO_GH="1", PLAN_NO_RENDER="1", PLAN_NO_DEPLOY="1",
                      HELM_DAY_JOB="0", GIT_CONFIG_GLOBAL=str(ROOT / "gitconfig"), PLAN_PROJECTS_ROOT=str(P), ATTENTION_LOG_DIR=str(ROOT / "attention"),
                      USAGE_DATA=str(ROOT / "usage"), MEMO_SHEEP_STATE=str(ROOT / "pins"), TZ="America/Los_Angeles")
    time.tzset()
    sys.path.insert(0, str(REPO / "modules/regatta/tests"))
    import own_config
    own_config.own(str(ROOT), "reports_rows_cases.py")
    sys.path.insert(0, str(HERE.parent / "bin"))


def rows():
    prs = week()
    import helm_render as h
    # the docs' files are this run's: their age says nothing here, so every one is this week's
    for f in P.glob("*/docs/*.md"):
        os.utime(str(f), (AT, AT))
    days = h.reports_view(prs, AT)
    return [{k: d.get(k) for k in SHOWN} for d in days]


def main():
    setup()
    text = json.dumps(rows(), ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    if "--print" in sys.argv:
        sys.stdout.write(text)
        return 0
    want = KEPT.read_text(encoding="utf-8")
    if text != want:
        import difflib
        sys.stdout.writelines(list(difflib.unified_diff(want.splitlines(True), text.splitlines(True), "kept", "now"))[:80])
        return 1
    print("the shared rows are the same %d bytes; the confidential repo is in none: %s" % (len(want.encode()), "sealed" not in text))
    return 0 if "sealed" not in text else 1


if __name__ == "__main__":
    sys.exit(main())
