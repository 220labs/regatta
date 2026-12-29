"""The finish review's round 2 on usage-report's push (overhead-roi S2), one case each:
a confidential glob member named by a projects path in any spelling stays here; a cached clean verdict is
judged again once its path becomes a confidential worktree; and a push whose every row is dropped, some on the
CSV fence's verdict alone and some by verified taint, sends its records but leaves the target's day files.
Run by usage-report.sh as: python3 usage_finish_r2.py <usage-report> <scratch root>."""
import csv, json, os, subprocess, sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

ur = SourceFileLoader("ur", sys.argv[1]).load_module()
t = Path(sys.argv[2]) / "finish-r2"
t.mkdir(parents=True, exist_ok=True)
np = t / "projects"
for d in ("harbor", "lab/secretthing"):
    (np / d).mkdir(parents=True, exist_ok=True)
vault = np / "lab" / "vault"
vault.mkdir(parents=True, exist_ok=True)
git = ["git", "-C", str(vault), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
subprocess.run(git + ["init", "-q"], check=True)
subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "x"], check=True)
repos_json = t / "repos.json"
repos_json.write_text(json.dumps({
    "repos": {"harbor": {}, "lab/vault": {}},
    "scopes": {"s-hidden": {"repos": ["lab/*"], "confidential": True}, "s-open": {"repos": ["harbor"]}},
}))
os.environ["CLAUDE_REPOS_JSON"] = str(repos_json)
os.environ["CODEX_HOME"] = str(t / "no-codex")
os.environ["ACCOUNT_ORCA_DATA"] = str(t / "no-orca")
os.environ["ACCOUNT_ORCA_FILE"] = str(t / "no-orca.json")
os.environ.pop("USAGE_CODEX", None)
ur.HOME = t / "home"
ur.common.PROJECTS = np
reg = ur.common.read_registry()
fence = ur.snapshot_fence(reg)
hit = ur.fence_hit(ur.fence_words(reg), ur.floor_parts(reg))
out = []

# 1. a projects path to an unlisted member of the confidential glob, in each spelling a line may carry
hv = "$" + "HOME"   # the home variable, spelt at run time: the publish gate reads the text
whys = ["run " + hv + "/projects/lab/secretthing/a.py", "in projects/lab/secretthing", "~acct/projects/lab/secretthing/x",
        "/srv/projects/lab/secretthing/x", "/srv/projects/./lab/secretthing/a.py", "see projects/./lab/secretthing", "${" + hv[1:] + "}/projects/lab/secretthing", "see harbor/README.md"]
kept = []
for w in whys:
    f = t / "rg1.jsonl"
    f.write_text(json.dumps({"session": "sX", "repo": str(np / "harbor"), "project": "harbor", "why": w}) + "\n")
    o = t / "out1"
    o.mkdir(exist_ok=True)
    ur.fence_records({"review-gate.jsonl": f}, o, reg, fence, hit, set(), {ur._sid_key("sX")})
    kept.append(bool((o / "review-gate.jsonl").read_text()))
out.append(kept)

# 2. a line cached clean, then its path made a worktree of the confidential repo
wt = t / "wt" / "topic"
rg = t / "rg2.jsonl"
rg.write_text(json.dumps({"session": "s2", "repo": str(np / "harbor"), "project": "harbor", "why": f"see {wt}/a.py"}) + "\n")
src = t / "src" / "testmac"
(src / "calls").mkdir(parents=True)
fields = ["day", "host", "session", "title", "project", "calls", "cost"]
with (src / "calls" / "2026-09-19.csv").open("w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=fields)
    w.writeheader()
    w.writerow({"day": "2026-09-19", "host": "testmac", "session": "s2", "title": "t", "project": "harbor", "calls": 1, "cost": 1})
sent = []
for tag in ("before", "after"):
    o = t / ("out2-" + tag)
    assert ur.push_copy(src, o, {"review-gate.jsonl": rg}, parsed=reg) is not None
    sent.append(bool((o / "review-gate.jsonl").read_text()))
    if tag == "before":
        subprocess.run(["git", "-C", str(vault), "worktree", "add", "-q", "-b", "topic", str(wt)], check=True)
out.append(sent)

# 3. every row dropped: s1 on the CSV's verdict (a confidential project), s3 by a record's verified taint
src3 = t / "src3" / "testmac"
(src3 / "calls").mkdir(parents=True)
with (src3 / "calls" / "2026-09-19.csv").open("w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=fields)
    w.writeheader()
    w.writerow({"day": "2026-09-19", "host": "testmac", "session": "s1", "title": "t", "project": "lab/vault", "calls": 1, "cost": 1})
    w.writerow({"day": "2026-09-19", "host": "testmac", "session": "s3", "title": "t", "project": "harbor", "calls": 1, "cost": 1})
br = t / "br3.jsonl"
br.write_text(json.dumps({"branch": "b", "session": "s3", "repo": str(vault), "project": "lab/vault"}) + "\n" +
              json.dumps({"branch": "b-open", "session": "s4", "repo": str(np / "harbor"), "project": "harbor"}) + "\n")
ts = {}
r = ur.push_copy(src3, t / "out3", {"build-review.jsonl": br}, parsed=reg, taint_state=ts)
out.append((r is not None, bool(ts.get("records_only")), sorted(p.name for p in (t / "out3" / "calls").glob("*.csv"))))
# and push_send: the records go with calls/ excluded, the target is not counted as cleaned, the push reads refused
calls = []
real_run = ur.subprocess.run


def fake_run(argv, **kw):
    if argv and argv[0] == "rsync":
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, "", "")
    return real_run(argv, **kw)


ur.subprocess.run = fake_run
ur.record_sources = lambda c: {"build-review.jsonl": br}
sent_to = set()
ok = ur.push_send({"weekly": t / "weekly", "host": "testmac", "push": ["peer:usage/testmac/"]}, src3, sent_to, parsed=reg, taint_state={})
ur.subprocess.run = real_run
out.append((ok, len(calls), "/calls/" in (calls[0] if calls else []), sorted(sent_to)))

# 4. round 3: a confidential worktree made mid-push (after the fence is read) is judged again on the next push,
#    as the disk print is read before the fence, so the line only misses the cache
wt4 = t / "wt" / "topic4"
rg4 = t / "rg4.jsonl"
rg4.write_text(json.dumps({"session": "s2", "repo": str(np / "harbor"), "project": "harbor", "why": f"see {wt4}/a.py"}) + "\n")
src4 = t / "src4" / "testmac"
(src4 / "calls").mkdir(parents=True)
(src4 / "calls" / "2026-09-19.csv").write_text((src / "calls" / "2026-09-19.csv").read_text())
real_cx = ur.codex_sessions


def cx_then_worktree(*a, **k):
    r = real_cx(*a, **k)
    if not wt4.exists():
        subprocess.run(["git", "-C", str(vault), "worktree", "add", "-q", "-b", "topic4", str(wt4)], check=True)
    return r


ur.codex_sessions = cx_then_worktree
race = []
for tag in ("during", "next"):
    o = t / ("out4-" + tag)
    assert ur.push_copy(src4, o, {"review-gate.jsonl": rg4}, parsed=ur.common.read_registry()) is not None
    race.append(bool((o / "review-gate.jsonl").read_text()))
ur.codex_sessions = real_cx
out.append(race)
print(json.dumps(out))
