"""S3's readers and scheduler over the test_scope_doc fixture; no network, model or live job."""
import contextlib
import csv as csvlib
import datetime as dt
import hashlib
import io
import json
import os
import plistlib
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

B, ROOT = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(B.parents[1] / "regatta/tests"))
import own_config  # noqa: E402
own_config.own(str(ROOT), "test_scope_doc.sh")
sys.path.insert(0, str(B))
import backlog  # noqa: E402
import helmlib  # noqa: E402
import scope_doc  # noqa: E402
import scope_job  # noqa: E402
import scope_reports as r  # noqa: E402

now = time.time()
c = helmlib._common()
reg, _ = c.read_registry()
anchor = c.PROJECTS / "kestrel-notes"
os.chdir(anchor)


def check(value, message):
    assert value, message
    print("  ok   " + message)


# Run the actual usage adapter against synthetic plumb rows. The selected project is kept whole;
# open work, an overlap, another scope and a peer path with an ambiguous basename all stay out.
data = ROOT / "usage"
stamp = time.strftime("%Y-%m-%d")
csv = data / "host/calls" / (stamp + ".csv")
csv.parent.mkdir(parents=True)
csv.write_text("fixture")
base = {"last": "2026-11-01T12:00:00Z", "cost": 2.0, "host": "host", "day": stamp}
rows = [dict(base, session=str(i), project=p) for i, p in enumerate([
    "kestrel-app", "plain", "duo-lib", "osprey-notes", "/peer/projects/clients/kestrel-app"])]
ur = NS(data_dir=lambda: data, load_rows=lambda *a: rows, project_path=lambda p: str(c.PROJECTS / p), this_host=lambda: "host",
        day_stems=lambda h: [f.stem for f in (h / "calls").glob("*.csv")])
with patch.object(backlog, "load_peer", return_value=ur):
    got = r.usage("kestrel", c, reg)
check([x["cost_list"] for x in got["rows"]] == [2.0], "usage is restricted by folder, never the global numbers total")
check(got["pending"] and got["sampled"] > 0, "partial CSV spend carries its sample time and pending state")
with patch.object(backlog, "load_peer", return_value=None):
    check(r.usage("kestrel", c, reg) is None, "an absent plumb peer is unread")
judged = []
real_membership = scope_doc.membership
def counting(*a):
    judge = real_membership(*a)
    return lambda card: judged.append(card) or judge(card)
many = [dict(base, session=str(i), project=p) for i, p in enumerate(["kestrel-app", "plain"] * 20)]
with patch.object(backlog, "load_peer", return_value=NS(**dict(vars(ur), load_rows=lambda *a: many))), \
        patch.object(scope_doc, "membership", counting):
    got = r.usage("kestrel", c, reg)
check(len(got["rows"]) == 20 and len(judged) == 2, "usage judges each distinct folder once, not each row")
other = data / "hostb/calls"
other.mkdir(parents=True)
(other / (stamp + ".csv")).write_text("fixture")
other.chmod(0o300)
try:
    if os.access(other, os.R_OK):
        print("  skip an unlistable calls folder (this user reads mode 0300)")
    else:
        with patch.object(backlog, "load_peer", return_value=ur):
            try:
                r.usage("kestrel", c, reg)
            except OSError:
                check(True, "an unlistable host calls folder leaves spend unread, never a smaller total")
            else:
                raise AssertionError("an unlistable calls folder read as ok")
finally:
    other.chmod(0o700)
    (other / (stamp + ".csv")).unlink()
    other.rmdir()
    other.parent.rmdir()
real_usage = backlog.load_peer("usage-report")
with csv.open("w", newline="") as f:
    w = csvlib.DictWriter(f, fieldnames=real_usage.FIELDS)
    w.writeheader()
    for row in rows:
        w.writerow({k: row.get(k, "") for k in real_usage.FIELDS})
with patch.dict(os.environ, USAGE_DATA=str(data)):
    got = r.read("kestrel", "usage")
check(got is not None and [x["cost_list"] for x in got["rows"]] == [2.0],
      "the bounded child reads real plumb CSVs through its authorized scope CLI")
outside = subprocess.run([sys.executable, str(B / "scope_reports.py"), "usage", "kestrel"],
                         cwd=c.PROJECTS / "plain", capture_output=True, text=True, timeout=30)
check(outside.returncode != 0 and not outside.stdout, "a private report child refuses a caller outside the scope")

state = {"as_of": now}
def reader(name, kind):
    if kind == "backlog":
        return {"items": [], "projects": [], "counts": {}, "sources": {"steps": "unread"}}
    if kind == "weekly":
        return {"rows": [{"what": "Evolve", "word": "quiet"}]}
    return None
with patch.object(r, "read", side_effect=reader):
    doc = r.attach(state, "kestrel", c, reg, reg["scopes"]["kestrel"], [
        {"_cwd": "kestrel-app", "id": "t", "title": "done", "updated": now, "status": "done"},
        {"_cwd": "osprey-notes", "id": "x", "title": "outside", "updated": now, "status": "done"},
        {"_cwd": "kestrel-app", "id": "k", "title": "loose", "updated": now, "status": "landed", "skipper_record": True},
        {"_cwd": "kestrel-app", "id": "ms", "title": "millis", "updated": now * 1000, "status": "done"}], 0.1)
check(state["reports"]["spend_list"] is None and state["reports"]["sources"]["spend"]["state"] == "unread",
      "an unread usage read never becomes zero dollars")
check(state["reports"]["sources"]["landings"]["state"] == "unread" and state["reports"]["landed_week"] is None,
      "an unread landing log is never reported as zero landed branches")
check([t["title"] for t in state["reports"]["done"]] == ["done"],
      "done today retains only this scope's tasks, never a skipper record's runs")
def no_backlog(name, kind):
    return None if kind == "backlog" else reader(name, kind)
with patch.object(r, "read", side_effect=no_backlog):
    nb = r.attach({"as_of": now}, "kestrel", c, reg, reg["scopes"]["kestrel"], [], 0.1)
check(nb["sources"] == {"backlog": "the scope's backlog reader is unread"},
      "an unread backlog reader is named as itself, never as a registry failure")
check(state["reports"]["sources"]["weekly"]["state"] == "ok" and doc["sources"]["steps"] == "unread",
      "one failed reader preserves the other readers and backlog's own source states")
with patch.dict(os.environ):
    os.environ.pop("PLAN_NO_BACKLOG", None)
    actual_backlog = r.read("kestrel", "backlog")
check(actual_backlog is not None and isinstance(actual_backlog["sources"], dict),
      "the existing scoped backlog CLI answers the document reader inside its anchor")

# A bounded child past its time takes its whole process group with it: no git or gh read outlives the bound.
pidfile = ROOT / "grandchild.pid"
try:
    scope_doc.bounded(["sh", "-c", "sleep 30 & echo $! > %s; wait" % pidfile], 5)
except subprocess.TimeoutExpired:
    pass
check(pidfile.exists(), "the bounded case's child started its own child")
gpid = int(pidfile.read_text())
for _ in range(50):
    st = subprocess.run(["ps", "-o", "stat=", "-p", str(gpid)], capture_output=True, text=True).stdout.strip()
    if not st or st.startswith("Z"):
        break
    time.sleep(0.1)
check(not st or st.startswith("Z"), "a timed-out reader's own children are killed with it")
# A bounded call inside a bounded child (merged_since's gh in the landings reader) stays in the child's group,
# so the outer bound's kill takes it too.
inner = ROOT / "inner.pid"
code = ("import sys; sys.path.insert(0, %r); import scope_doc; "
        "scope_doc.bounded(['sh', '-c', 'echo $$ > %s; exec sleep 30'], 30, session=False)" % (str(B), inner))
try:
    scope_doc.bounded([sys.executable, "-c", code], 5)
except subprocess.TimeoutExpired:
    pass
check(inner.exists(), "the nested bounded call started")
ipid = int(inner.read_text())
for _ in range(50):
    st = subprocess.run(["ps", "-o", "stat=", "-p", str(ipid)], capture_output=True, text=True).stdout.strip()
    if not st or st.startswith("Z"):
        break
    time.sleep(0.1)
check(not st or st.startswith("Z"), "a nested bounded call dies with its outer bound")
check("\ufffd" in scope_doc.bounded(["printf", "a\\377b"], 10).stdout,
      "a non-UTF-8 byte in a child's output is replaced, never an exception")
with patch.dict(os.environ, {scope_doc.DEADLINE_ENV: str(time.time() + 30)}):
    check(scope_doc.time_left(60) <= 25 and scope_doc.time_left(10) == 10, "a reader gets only the job's time left")
with patch.dict(os.environ, {scope_doc.DEADLINE_ENV: str(time.time() - 1)}), \
        patch.object(scope_doc.subprocess, "Popen", side_effect=AssertionError("started past the deadline")):
    check(r.read("kestrel", "weekly") is None, "past the job's deadline a reader is unread without starting")
with patch.object(scope_doc, "bounded", side_effect=subprocess.TimeoutExpired("fixture", 60)):
    check(r.read("kestrel", "weekly") is None, "a timed-out peer is unread")
with patch.object(scope_doc, "bounded", return_value=NS(returncode=0, stdout="[1]")):
    check(r.read("kestrel", "usage") is None, "a malformed peer document is unread")
with patch.object(scope_doc, "bounded", return_value=NS(returncode=0, stdout="{}")):
    check(r.read("kestrel", "usage") is None, "a peer document missing its required fields is unread")

app = c.PROJECTS / "kestrel-app"
landing_log = app / ".git/claude" / c.AUTOFINISHED
landing_log.parent.mkdir(exist_ok=True)
local_at = int(now) - 3600
merged_at = int(now) - 1200
iso = lambda at: dt.datetime.fromtimestamp(at, dt.timezone.utc).isoformat()
merged = {"31": {"number": 31, "headRefName": "claude/merged", "state": "MERGED", "mergedAt": iso(merged_at)}}
searched = []
def landed_rows(found, tops=None, scopes=reg, waiting=()):
    def search(top, day):
        searched.append(day)
        return found
    with patch.object(r, "registry_tops", return_value=tops or {"kestrel-app": [app]}), \
            patch.object(r, "merged_since", search), patch.object(r, "forge_of", return_value="github"), \
            patch.object(r, "_pr_list", side_effect=waiting if isinstance(waiting, type) else None, return_value=waiting), \
            patch.dict(os.environ):
        os.environ.pop("PLAN_NO_GH", None)
        return r.landings("kestrel", c, scopes)
landing_log.write_text("\n".join([
    iso(local_at) + " landed claude/local",
    iso(local_at) + " launched claude/merged #31",
    iso(local_at) + " launched claude/pending #32",
    iso(local_at) + " launched claude/unproved"]) + "\n")
got = landed_rows(merged)
check({row["branch"]: row["at"] for row in got["rows"]}
      == {"claude/local": local_at, "claude/merged": merged_at, "claude/unproved": local_at},
      "pending launches stay out; merged launches use the PR's actual merge time; a line naming no PR counts at its time")
# `landed` is `launched` before the switch (the core's LAUNCHED_OUTCOMES): a numbered one is its PR, counted once
landing_log.write_text(iso(local_at) + " landed claude/merged #31\n")
got = landed_rows(merged)
check(got is not None and [(row["branch"], row["at"]) for row in got["rows"]] == [("claude/merged", merged_at)],
      "a numbered `landed` line and its merged PR are one landing, never two")
# a line dated before the windows is skipped before it is judged: an undatable old line never unreads the report
landing_log.write_text("1999-13-40T99:99 launched claude/torn #9\n" + iso(local_at - 90 * 86400) + " landed claude/old\n")
got = landed_rows({})
check(got == {"rows": [], "stopped": [], "left_out": 0, "others": [], "sent": []}, "an undatable or old line adds nothing and never unreads the landings")
# Review fix rounds: old launches past any listing, a launch naming another branch's PR, and PRs merged with no
# autofinish line (an attended /finish, a hand merge) neither unread the report nor go uncounted.
landing_log.write_text("\n".join([
    iso(local_at - 90 * 86400) + " launched claude/ancient #1",
    iso(local_at - 40 * 86400) + " launched claude/old #2",
    iso(local_at) + " launched claude/wrong #640",
    iso(local_at) + " launched claude/merged #31"]) + "\n")
searched.clear()
found = dict(merged, **{"640": {"number": 640, "headRefName": "claude/other", "mergedAt": iso(merged_at - 60)},
                        "12": {"number": 12, "headRefName": "claude/by-hand", "mergedAt": iso(merged_at - 120)}})
got = landed_rows(found)
check(got is not None and {row["branch"]: row["at"] for row in got["rows"]}
      == {"claude/merged": merged_at, "claude/other": merged_at - 60, "claude/by-hand": merged_at - 120}
      and len(searched) == 1,
      "old launches and another branch's #N add no row; every PR merged in the windows counts once, one search per repo")
# Two clones of one repo report each PR once; two PRs of one head branch are two landings.
two = {"31": dict(merged["31"], url="https://github.com/o/app/pull/31"),
       "33": {"number": 33, "headRefName": "claude/merged", "mergedAt": iso(merged_at - 30),
              "url": "https://github.com/o/app/pull/33"}}
with patch.object(r, "scope_tops", return_value=[("kestrel-app", app), ("app-clone", app)]):
    got = landed_rows(two)
check(got is not None and sorted(row["at"] for row in got["rows"]) == [merged_at - 30, merged_at],
      "a PR seen through two clones counts once, and each PR of a reused head branch counts")
with patch.object(r, "registry_tops", return_value={"kestrel-app": [app]}), \
        patch.object(r, "forge_of", return_value="none"), \
        patch.object(r, "merged_since", side_effect=AssertionError("off GitHub nothing asks gh")), patch.dict(os.environ):
    os.environ.pop("PLAN_NO_GH", None)
    landing_log.write_text("\n".join([iso(local_at - 90 * 86400) + " launched claude/ancient #1",
                                      iso(local_at) + " launched claude/local-merge",
                                      iso(local_at) + " launched claude/numbered #7",
                                      iso(local_at) + " landed claude/numbered #7"]) + "\n")
    got = r.landings("kestrel", c, reg)
    check(got is not None and sorted(row["branch"] for row in got["rows"]) == ["claude/local-merge", "claude/numbered"],
          "off GitHub (forge none or git) each launch in the windows is a landing at its own time, a number counted once")
window0 = __import__("helm_render").reports_view([], time.time(), empty=True)[0]["date"]
check(searched[0] < window0, "the merged-since search starts before the first report window")
check(landed_rows(None) is None, "a merged-since search that may have been cut leaves the landings unread")
landing_log.unlink()
got = landed_rows(merged)
check(got is not None and [row["branch"] for row in got["rows"]] == ["claude/merged"],
      "a scope repo with no landing log still counts its merged PRs")
# A repo shared with a team lists everyone's pull requests: the fleet's own are rows, the rest a count (report-own-work).
fleet = dict(reg, machine_account="Fleet-Hand", owner_account="sam-owner")
by = lambda n, who, **kw: dict({"number": n, "headRefName": "b%d" % n, "title": "t%d" % n, "author": {"login": who}, "url": "https://github.com/o/app/pull/%d" % n}, **kw)
team = {"41": by(41, "fleet-hand", mergedAt=iso(merged_at)), "42": by(42, "pat", mergedAt=iso(merged_at - 5))}
opened = [by(51, "sam-owner", createdAt=iso(merged_at)), by(52, "pat", createdAt=iso(merged_at)), by(53, "fleet-hand", createdAt=iso(merged_at), title="WIP: x"), by(54, "fleet-hand")]
got = landed_rows(team, scopes=fleet, waiting=opened)
check([row["branch"] for row in got["rows"]] == ["b41"] and got["others"] == [merged_at - 5]
      and [(row["at"], row["number"], row["title"]) for row in got["sent"]] == [(merged_at, "51", "t51")] and r.shape(got, "landings"),
      "other people's merges are counted and never listed; ours that wait for a merge are listed apart")
for what, waiting in (("does not answer", RuntimeError), ("may have been cut", opened * r.MERGED_MAX)):
    got = landed_rows(team, scopes=fleet, waiting=waiting)
    check(got["sent"] is None and len(got["rows"]) == 1 and r.shape(got, "landings"), "a list of open pull requests that %s leaves the landings standing" % what)
took = []
def slow(_top, _fields, state, _limit, _search=None, cap=60):
    took.append(cap)
    time.sleep(min(cap, 0.1))
    if cap < 0.1:
        raise subprocess.TimeoutExpired("gh", cap)
    return []
with patch.object(r, "_pr_list", slow):
    many = [("r%d" % n, app) for n in range(3 * r.SENT_AT_ONCE)]
    got = r._sent(many, "2026-11-01", set(), set(), str, time.monotonic() + 0.15)
    check(got is None and len(took) < len(many) and max(took, default=0) <= 0.15, "the open lists share one short budget: past it they are unread and no more are asked")
    started = time.monotonic()
    check(r._sent(many, "2026-11-01", set(), set(), str, started + 30) == [] and time.monotonic() - started < 0.1 * len(many), "they are asked several at a time")
got = landed_rows(team, scopes=fleet, waiting=opened)
check(not any(r.shape(dict(got, **bad), "landings") for bad in ({"others": None}, {"others": ["x"]}, {"sent": [{"at": "x", "repo": "a"}]}, {"sent": {}})),
      "an answer with another shape of either list is none")
ext = ROOT / "abs-kestrel"
subprocess.run(["git", "init", "-q", str(ext)], check=True)
abs_reg = json.loads(json.dumps(reg))
abs_reg["scopes"]["kestrel"]["repos"] = list(abs_reg["scopes"]["kestrel"]["repos"]) + [str(ext)]
plain_dir = ROOT / "abs-plain"
plain_dir.mkdir(exist_ok=True)
abs_reg["scopes"]["kestrel"]["repos"].append(str(plain_dir))
check(all(t != plain_dir for _, t in r.scope_tops("kestrel", c, abs_reg)),
      "a scope's plain absolute folder, no checkout of its own, is no landing top")
check([str(t) for _, t in r.scope_tops("kestrel", c, abs_reg) if t == ext] == [str(ext)]
      and len([t for _, t in r.scope_tops("kestrel", c, abs_reg) if os.path.realpath(t) == os.path.realpath(app)]) <= 1,
      "a scope's absolute entry is a landing top beside the registry clones, each real path once")
with patch.object(c, "git_checkout", return_value=None):
    try:
        r.scope_tops("kestrel", c, abs_reg)
    except ValueError:
        check(True, "an absolute checkout whose git read fails leaves the landings unread, never left out")
    else:
        raise AssertionError("a failed git read dropped the checkout")
with patch.object(r, "registry_tops", return_value={"kestrel-app": [app]}), patch.dict(os.environ, PLAN_NO_GH="1"), \
        patch.object(r, "forge_of", return_value="github"):
    check(r.landings("kestrel", c, reg) is None, "with GitHub unread, a scope repo's landings are unread, never zero")
with patch.object(r, "registry_tops", return_value={"kestrel-app": [app]}), patch.dict(os.environ, PLAN_NO_GH="1"), \
        patch.object(r, "forge_of", return_value="none"):
    check(r.landings("kestrel", c, reg) is not None, "off GitHub, no GitHub to ask never unreads the landings")
stub = ROOT / "gh-merged-stub"
stub.write_text("#!/bin/sh\necho \"$@\" > \"$0.args\"\nprintf '[{\"number\": 3, \"headRefName\": \"claude/late\"}]'\n")
stub.chmod(0o755)
with patch.dict(os.environ, {"HELM_GH": str(stub)}):
    found = r.merged_since(app, "2026-12-01")
check(set(found) == {"3"} and "merged:>=2026-12-01" in Path(str(stub) + ".args").read_text(),
      "merged_since asks gh for the PRs merged since the day, keyed by number")
stub.write_text("#!/bin/sh\npython3 -c 'import json; print(json.dumps([{\"number\": n} for n in range(1, %d)]))'\n"
                % (r.MERGED_MAX + 1))
with patch.dict(os.environ, {"HELM_GH": str(stub)}):
    check(r.merged_since(app, "2026-12-01") is None, "a search answering its whole limit reads as cut")
landing_log.write_text(iso(local_at) + " landed claude/local\n")
read_text = Path.read_text
def unread_log(path, *args, **kwargs):
    # git names the log by its real path (a Mac's temp root is a link into /private)
    if os.path.realpath(str(path)) == os.path.realpath(str(landing_log)):
        raise PermissionError("fixture unread")
    return read_text(path, *args, **kwargs)
with patch.object(r, "registry_tops", return_value={"kestrel-app": [app]}), \
        patch.object(Path, "read_text", unread_log), patch.object(sys, "argv", ["scope_reports.py", "landings", "kestrel"]), \
        patch.object(r, "forge_of", return_value="none"), \
        contextlib.redirect_stdout(io.StringIO()):
    check(r.main() == 1, "a landing-log read failure survives the child boundary as unread")
landing_log.unlink()

ev = NS(state_dir=lambda: ROOT / "evolve-state")
records = {}
sp_reader = NS(committed=lambda info, day, rel: records.get(rel))
def weekly_peer(name):
    return ev if name == "evolve" else sp_reader
wday = __import__("helm_render").reports_view([], time.time(), empty=True)[-1]["date"]   # the board's own day
receipt = ev.state_dir() / "receipts" / c.scope_marker("kestrel").replace(":", "-") / (wday + "-receipt.json")
receipt.parent.mkdir(parents=True)
receipt.write_text(json.dumps({"scope": c.scope_marker("kestrel"), "day": wday, "receipt": "quiet"}))
with patch.object(backlog, "load_peer", side_effect=weekly_peer), patch.object(helmlib, "peer", return_value=ROOT / "scope-pass"):
    got = r.weekly("kestrel", c, anchor)
    check([(w["what"], w["word"]) for w in got["rows"]] == [("Evolve", "quiet")],
          "weekly passes come from the scope's own recorded verdicts")
    receipt.write_text("{")
    try:
        r.weekly("kestrel", c, anchor)
    except ValueError:
        check(True, "a torn weekly receipt keeps the reader unread")
    else:
        raise AssertionError("torn weekly receipt accepted")
receipt.unlink()
raw = json.dumps({"scope": c.scope_marker("kestrel"), "day": wday, "receipt": "complete"})
records.update({"evolve/" + wday + "-receipt.json": raw, "dreams/" + wday + "-receipt.json": raw})
with patch.object(backlog, "load_peer", side_effect=weekly_peer), patch.object(helmlib, "peer", return_value=ROOT / "scope-pass"), \
        patch.object(r, "dream_word", return_value="complete"):
    got = r.weekly("kestrel", c, anchor)
check([(w["what"], w["word"]) for w in got["rows"]] == [("Evolve", "complete"), ("Dream", "complete")],
      "weekly passes remain visible from their records branch after the working copies are removed")
records.clear()
# The real pass's reader also finds a receipt committed only on a records branch.
sp_module = backlog.load_peer("scope-pass")
dream_file = anchor / "dreams" / (wday + "-receipt.json")
dream_file.parent.mkdir()
dream_file.write_text(raw)
for args in (["symbolic-ref", "HEAD", "refs/heads/claude/testhost/" + wday + "-scope-pass"],
             ["add", "dreams/" + wday + "-receipt.json"], ["commit", "-qm", "fixture receipt"]):
    subprocess.run(["git", "-C", str(anchor), *args], check=True, capture_output=True, timeout=20)
dream_file.unlink()
check(r.recorded(sp_module, {"anchor": anchor, "main": "main"}, wday, "dreams/" + wday + "-receipt.json") == raw,
      "the real scope-pass ref reader finds a branch-only receipt without fetching")
dream_file.parent.rmdir()

# The vault's singleton inbox now holds today's export, while yesterday's is still in main's history.
vault = ROOT / "vault-fixture"
subprocess.run(["git", "init", "-q", str(vault)], check=True, capture_output=True)
export_file = vault / "inbox/upstream/kestrel.md"
export_file.parent.mkdir(parents=True)
info = {"scope": "kestrel", "confidential": True, "vault": vault, "anchor": anchor, "main": "main"}
old_day = (dt.date.fromisoformat(wday) - dt.timedelta(days=1)).isoformat()
dream_records = {}
for day in (old_day, wday):
    export = ("# Upstream — " + day + "\n\nA judged export.\n").encode()
    export_file.write_bytes(export)
    for args in (["add", "inbox/upstream/kestrel.md"], ["commit", "-qm", "export " + day]):
        subprocess.run(["git", "-C", str(vault), *args], check=True, capture_output=True)
    dream_records["dreams/" + day + "-receipt.json"] = json.dumps({
        "scope": c.scope_marker("kestrel"), "day": day, "receipt": "complete", "sha256": hashlib.sha256(export).hexdigest()})
with patch.object(sp_module, "resolve", return_value=(info, None)), \
        patch.object(sp_module, "committed", side_effect=lambda info, day, rel: dream_records.get(rel)):
    dw = lambda day: r.dream_word(sp_module, "kestrel", day, dream_records.get("dreams/" + day + "-receipt.json"))
    check([dw(day) for day in (wday, old_day)] == ["complete", "complete"],
          "today's export does not erase yesterday's verified complete pass")
    bad = json.loads(dream_records["dreams/" + old_day + "-receipt.json"])
    bad["sha256"] = "0" * 64
    dream_records["dreams/" + old_day + "-receipt.json"] = json.dumps(bad)
    check(dw(old_day) == "unread", "a receipt without its matching committed export stays unread")
    for word in ("held", "failed"):
        bad["receipt"] = word
        dream_records["dreams/" + old_day + "-receipt.json"] = json.dumps(bad)
        check(dw(old_day) == word, "a historical Dream keeps its recorded " + word + " verdict")
for said, word in ((True, "unverified"), (False, "unread")):
    with patch.object(sp_module, "resolve", return_value=(dict(info, vault=None), None)), \
            patch.object(r, "vault_missing", return_value=said):
        check(r.dream_word(sp_module, "kestrel", wday, dream_records["dreams/" + wday + "-receipt.json"]) == word,
              "no vault said plainly reads a complete Dream as unverified; a vault read that failed stays unread")

(anchor / "dreams").symlink_to(ROOT / "outside-dreams")
try:
    with patch.object(backlog, "load_peer", side_effect=weekly_peer), patch.object(helmlib, "peer", return_value=ROOT / "scope-pass"):
        try:
            r.weekly("kestrel", c, anchor)
        except ValueError:
            check(True, "a linked weekly folder is refused before reading outside the anchor")
        else:
            raise AssertionError("linked weekly folder accepted")
finally:
    (anchor / "dreams").unlink()

def writer(host, sc):
    with patch.dict(os.environ, PLAN_HOST=host):
        return scope_job.writer(c, sc)
check(writer("laptop", {}) and not writer("buildbox", {}), "a scope without a yard writes on the configured primary laptop only")
check(writer("buildbox", {"yard": "buildbox"}) and not writer("laptop", {"yard": "buildbox"}),
      "a scope with a yard writes there alone, even when the laptop holds its clone")
check(not writer("laptop", {"yard": []}), "an unread yard never falls back to the laptop")
check(writer("laptop", {"yard": ""}) and writer("laptop", {"yard": "  "}) and not writer("buildbox", {"yard": ""}),
      "an empty or blank yard is no yard, as health reads it: the primary laptop writes")
check(r.registry_tops(c, {"repos": {"kestrel-app": {}, "not-cloned-here": {}}}) == {"kestrel-app": [c.PROJECTS / "kestrel-app"]},
      "registry tops come from the registry already read, cloned repos only")
check(writer("laptop", {"yard": None}) and not writer("buildbox", {"yard": None}),
      "a scope whose yard is null (the core's no yard) writes on the primary laptop")
with patch.object(c, "primary_laptop", return_value=None):
    check(not writer("laptop", {}), "an unread primary laptop authorizes no writer")

scope_reg = {"scopes": {"kestrel": dict(reg["scopes"]["kestrel"], yard="testhost"),
                        "osprey": dict(reg["scopes"]["osprey"], yard="otherhost")}, "repos": reg["repos"]}
out = io.StringIO()
with patch.object(c, "read_registry", return_value=(scope_reg, False)), contextlib.redirect_stdout(out):
    with patch.object(scope_job, "refresh") as child:
        check(scope_job.run(dry=True) == 0 and not child.called, "the job's dry run starts no child or model")
    with patch.object(scope_doc, "main") as write, contextlib.redirect_stderr(io.StringIO()):
        check(scope_job.run(dry=True, name="kestrel") == 2 and not write.called,
              "a named dry run is rejected before it can invoke the document writer")
    with patch.object(scope_job, "refresh", return_value=True) as child:
        check(scope_job.run() == 0, "the scheduled pass refreshes its scope")
        check(child.call_args.args == ("kestrel", anchor), "the scope child starts inside its anchor")
check("kestrel" not in out.getvalue() and "osprey" not in out.getvalue(), "the job log carries markers and fixed words only")
with patch.object(c, "read_registry", return_value=(None, True)):
    with patch.object(scope_job, "refresh") as child, contextlib.redirect_stderr(io.StringIO()):
        check(scope_job.run() == scope_job.REGISTRY_UNREAD and not child.called, "a torn registry starts no scoped pass")
with patch.object(scope_doc, "bounded", return_value=NS(returncode=0)) as child:
    check(scope_job.refresh("kestrel", anchor), "the child exit is checked")
    call = child.call_args
    deadline = float(call.kwargs["env"][scope_doc.DEADLINE_ENV])
    check(call.kwargs["cwd"] == anchor and call.args[0][-2:] == ["--scope", "kestrel"] and call.args[1] == 280
          and time.time() + 250 < deadline < time.time() + 280,
          "the real refresh starts a bounded child with the scope as an argument, its readers' deadline before its kill")

env = dict(os.environ, HELM_LOG=str(ROOT / "shared.log"))
p = subprocess.run(["sh", str(B.parent / "install.sh"), "--plist-scope"], env=env, capture_output=True, check=True)
plist = plistlib.loads(p.stdout)
check(plist["StartInterval"] == 300 and plist["RunAtLoad"] and plist["Label"] == "dev.regatta.helm.scope-console",
      "the scope console has its own five-minute standing job")
check(plist["ProgramArguments"][-1].endswith("/bin/scope_job.py") and plist["StandardOutPath"].endswith("/scope-console.log"),
      "the job runs its own entry point and log, apart from the shared poll")
check(not (anchor / ".git/console/team.json").exists(), "S3 creates no Team deployment receipt")
