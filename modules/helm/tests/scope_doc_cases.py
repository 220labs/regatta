"""The in-process cases of test_scope_doc.sh: one board pass with a fixture's cards from confidential scopes, an open
one and an umbrella `*` listed first, the suite's real ship and two sessions' folders; the shared files before and after
the scopes' documents are written; each document's cards, fields and keys. Prints one `ok`/`FAIL` line per case. It
writes boards and documents, so it refuses (exit 2) unless HOME, the board cache and the config dir lie under ROOT,
the suite's own temp folder.
    python3 scope_doc_cases.py <helm bin> <placeholders probe> <root>"""
import json
import datetime as dt
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import patch

B, PROBE, ROOT = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, str(Path(B).resolve().parent.parent / "regatta" / "tests"))
import own_config  # noqa: E402
own_config.own(ROOT, "test_scope_doc.sh", extra=("PLAN_CACHE_DIR",))
sys.path.insert(0, B)
import helm_render as h  # noqa: E402
import helmlib  # noqa: E402
import scope_days  # noqa: E402
import scope_doc  # noqa: E402
import scope_reports  # noqa: E402

fails = 0


def check(got, want, label):
    global fails
    if got == want:
        print("  ok   " + label)
    else:
        fails += 1
        print("  FAIL %s: expected [%s] got [%s]" % (label, want, got))


owner = helmlib.columns()[0]
now = time.time()
P = Path.home() / "projects"


def report_reader(name, kind):
    if kind == "usage":
        return {"rows": [{"at": now, "cost_list": 12.5}], "sampled": now}
    if kind == "landings":
        return {"rows": [{"at": now, "repo": name + "-app", "branch": "claude/landed"}]}
    if kind in ("docs", "answers"):
        return {"rows": []}
    if kind == "weekly":
        return {"rows": [{"what": "Evolve", "day": "2026-11-01", "word": "quiet", "note": name + " pass", "cost_list": 1.0}]}
    return {"items": [{"project": name + "-app", "group": "ready", "title": name + " backlog"},
                      {"project": "duo-lib", "group": "ready", "title": "overlap"},
                      {"project": "plain", "group": "ready", "title": "outside"}],
            "projects": [], "counts": {"ready": 3}, "sources": {"steps": "ok"}}


scope_reports.read = report_reader


def mk(kind, title, col, repo, **kw):
    return h._card(kind, title, col, repo=repo, guarded=helmlib.guarded(repo) or None, **kw)


FIX = [
    mk("human", "kestrel: read the draft", owner, "kestrel-notes", by="sam"),
    mk("human", "kestrel: read the draft", owner, "kestrel-notes", by="sam"),   # a tie: key_cards numbers it ~2
    mk("stall", "kestrel-app stalled", "Blocked", "kestrel-app", by="buildbox", evidence="no reply", stall="S2", rule="r1", updated=now),
    mk("task", "kestrel-app: build it", "Running", "kestrel-app", cost=2.0, updated=now, status="running"),
    mk("human", "osprey: pick a name", owner, "osprey-notes", by="sam"),
    mk("human", "duo: two scopes take it", owner, "duo-lib", by="sam"),
    mk("human", "plain: open work", owner, "plain", by="sam"),
]
h.todo_cards = lambda: json.loads(json.dumps(FIX))
# two sessions waiting on the owner: kestrel's in a subfolder of its repo, and osprey's in a folder of osprey's
# checkout that is named like kestrel's repo (the card's `repo` is the folder's last part in both)
_waiting = h.waiting_cards
h.waiting_cards = lambda judged, here=None: _waiting({"waiting": [
    {"host": "testhost", "session_id": "s-kestrel", "cwd": str(P / "kestrel-app" / "src"), "branch": "claude/ks", "since": now},
    {"host": "testhost", "session_id": "s-osprey", "cwd": str(P / "osprey-notes" / "kestrel-app"), "branch": "claude/os", "since": now}],
    "prompts": []}, here)
# a stall of another scope's run in a folder named like kestrel's repo: its card names only that last part
import stalls  # noqa: E402
stalls.judge = lambda **kw: {"stalls": [{
    "class": "S2", "title": "osprey's run stalled", "column": owner, "repo": "kestrel-app", "host": "testhost",
    "since": now, "evidence": ["no reply"], "action": "raise", "rule": "r2", "run": "o-run", "session": "s-ostall",
    "guarded": True, "dispatch": {"repo": str(P / "osprey-notes" / "kestrel-app")}}], "waiting": [], "prompts": []}
DEPLOYED = h.BOARD_DEPLOYED
# the clocks alone: an epoch (as_of, at, ages) and the backlog's ISO as_of
EPOCH = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:[+-]\d\d:\d\d|Z)?|1[0-9]{9}(?:\.[0-9]+)?")


def shared_files():
    h.overview()
    d = h.cache_root() / "overview"
    return {f: EPOCH.sub("T", (d / f).read_text(encoding="utf-8")) for f in DEPLOYED}


def masked(st):
    return EPOCH.sub("T", json.dumps(st, sort_keys=True))


def scribble(cards, owner, private):   # a take that wrecks what it is handed
    for c in cards + list(private["cards"].values()) + private["tasks"]:
        c.clear()


check(masked(h.overview_state(scope_take=scribble)), masked(h.overview_state()),
      "a scope's take changes nothing in the shared pass's state, whatever it does with its copy")
before = shared_files()
check(sum(1 for c in json.loads((h.cache_root() / "overview" / "state.json").read_text())["columns"][0]["cards"] if c.get("guarded")), 9,
      "the shared pass strips the nine scope cards of the owner's column to placeholders")

os.chdir(P / "kestrel-app")
line = scope_doc.write("kestrel")
os.chdir(P / "osprey-notes")
scope_doc.write("osprey")
after = shared_files()
check([f for f in DEPLOYED if before[f] != after[f]], [], "the four deployed files are the same with and without scope documents")
common = helmlib._common()
reg, _ = common.read_registry()
judge_k = scope_doc.membership(common, reg, "kestrel")
judge_a = scope_doc.membership(common, reg, "acme")
for kind in ("task", "stall"):
    check(judge_k({"kind": kind, "repo": "clients/kestrel-app"}), None,
          "a relative %s key keeps its parent: the unlisted glob member is not kestrel's" % kind)
    check(judge_a({"kind": kind, "repo": "clients/kestrel-app"}), "mine",
          "a relative %s key belongs to its glob scope" % kind)
    check(judge_k({"kind": kind, "repo": "kestrel-app", "_cwd": "clients/kestrel-app"}), None,
          "a relative %s source key wins over its shortened display repo" % kind)
    check(judge_a({"kind": kind, "repo": "kestrel-app", "_cwd": "/".join(("clients/kestrel-app", ".claude", "worktrees", "x"))}), "mine",
          "a relative %s key's worktree is judged as its checkout's key" % kind)
    check(judge_a({"kind": kind, "repo": "kestrel-app", "_cwd": "~" + "/clients/kestrel-app"}),
          judge_a({"kind": kind, "repo": "kestrel-app", "_cwd": str(Path.home() / "clients/kestrel-app")}),
          "a %s folder spelled with ~ is judged as the folder it names" % kind)
    peer = {"kind": kind, "repo": "kestrel-app", "_cwd": "/peer/projects/clients/kestrel-app"}
    check(judge_k(peer), "split", "a peer %s path's trailing key prevents a same-name leak" % kind)
    check(judge_a(peer), "split", "a peer %s path split between scopes goes in neither" % kind)
# a ship's task named by a relative key reaches the judge whole through _ship_private, not as its card's last part
_pv, _pc = h.plan_view, h.plan_cards
h.plan_view = lambda raw, at, public=False: raw
h.plan_cards = lambda st, *a, **k: [{"kind": "task", "task": "t1", "repo": "kestrel-app"}]
into = {}
try:
    h._ship_private([{"kind": "task", "repo": "kestrel-app"}], {"id": "p1", "repo": "kestrel-app",
                    "tasks": [{"id": "t1", "repo": "clients/kestrel-app"}]}, now, into)
finally:
    h.plan_view, h.plan_cards = _pv, _pc
card = into.get("p1#0") or {}
check((card.get("_cwd"), judge_k(card), judge_a(card)), ("clients/kestrel-app", None, "mine"),
      "a ship task's relative key is judged whole: the unlisted glob member goes to its glob scope, not the same-named one")
words = ["kestrel", "osprey", "heron", '"_cwd":', '"_ship":'] + [common.scope_marker(n) for n in ("kestrel", "osprey", "heron")]
check([(f, w) for f in DEPLOYED for w in words if w.casefold() in after[f].casefold()], [],
      "no confidential scope's name or scope_marker, and no field the take alone reads, in any deployed file")
check(("kestrel" in line, common.scope_marker("kestrel") in line), (False, True), "the pass's line names the scope by its marker")

gd = Path(subprocess.check_output(["git", "-C", str(P / "kestrel-notes"), "rev-parse", "--path-format=absolute",
                                   "--git-common-dir"], text=True).strip())
con = gd / "console"
check(sorted(x.name for x in con.iterdir()), ["backlog.json", "day", "engine.json", "figures.json", "key", "state.json"],
      "the document is three files, a key and the daily report's folder, in the anchor's git common dir's console/")
check(({oct(x.stat().st_mode & 0o777) for x in con.rglob("*") if x.is_file()}, {oct(x.stat().st_mode & 0o777) for x in (con, con / "day")}), ({"0o600"}, {"0o700"}),
      "the folders are 0700 and every file 0600")
key = (con / "key").read_text().strip()
check((len(key), set(key) <= set("0123456789abcdef")), (32, True), "the key is 32 hex")
os.chdir(P / "kestrel-app")
scope_doc.write("kestrel")
check((con / "key").read_text().strip(), key, "a second pass keeps the key")

st = json.loads((con / "state.json").read_text())
cards = [c for col in st["columns"] for c in col["cards"]]
check(sorted(c["title"] for c in cards if c["kind"] != "waiting"),
      ["docs/d.md#D1", "kestrel-app stalled", "kestrel-app: build it", "kestrel-app: ship it", "kestrel-notes: decide", "kestrel: read the draft", "kestrel: read the draft"],
      "kestrel's document holds its cards whole, and nothing of another scope, the open repo or the split repo")
check([c.get("session") for c in cards if c["kind"] in ("waiting", "stall") and c.get("session")], ["s-kestrel"],
      "a session and a stall are judged by their folders: kestrel's in a subfolder is its; osprey's in a folder named like kestrel's repo is not")
check(sorted(c.get("title") for c in cards if "secret" in str(c.get("title"))), [],
      "another scope's ships named like kestrel's repo (a plain folder of osprey's, a clone acme's glob takes) are not kestrel's")
ship = next((c for c in cards if c.get("title") == "kestrel-app: ship it"), {})
check((ship.get("kind"), ship.get("repo"), ship.get("cost"), ship.get("plan_id"), "_ship" in ship), ("task", "kestrel-app", 1.5, "k1", False),
      "the scope's ship card is its private copy (the shared pass's reads `guarded`), its ids the shared pass's")
check(ship.get("blockers"), ["waits on guarded"],
      "a blocker naming the ship's task in another confidential scope reads `guarded` in this scope's document")
check("tax-return" in json.dumps(cards), False, "  … and that task's id is nowhere in kestrel's document")
docs = (st.get("queue") or {}).get("docs") or []
check([(d.get("rel"), d.get("title"), d.get("open")) for d in docs], [("docs/d.md", "docs/d.md", 1)],
      "the scope's decision (its ship's ask, made by `helm report --ask`) is grouped under its doc, titled by its path")
check((st["kind"], st["scope"], st["header"]["split"], st["header"]["marker"]), ("scope", "kestrel", 4, common.scope_marker("kestrel")),
      "its header: kind, scope, the four cards it shares with another scope (a session, a stall, two ships), its marker")
stall = next(c for c in cards if c["kind"] == "stall")
check((stall.get("host"), "by" in stall), ("buildbox", False), "a stall's host is a typed field, out of `by`")
task = next(c for c in cards if c.get("title") == "kestrel-app: build it")
check((task.get("cost"), task.get("cost_eff")), (2.0, round(2.0 * 0.0166, 4)), "a cost in list and effective dollars, each its own field")
hdr = st["header"]
check((hdr["host"], sorted(hdr["login"]), hdr["login"]["label"], hdr["login"]["five_hour"], hdr["today_cost"], hdr["today_cost_eff"]),
      ("testhost", ["five_hour", "label", "week"], "acct-k", None, 2.0, round(2.0 * 0.0166, 4)),
      "the header's host, login label, week and 5-hour figures and today's cost (its ships' tasks, a planned one with no card too) are typed fields")
owned = [c for c in cards if c["column"] == owner]
check((len({c["shared_key"] for c in owned}), all(c["shared_key"].startswith("guarded:") for c in owned)), (len(owned), True),
      "the tied pair carries two shared keys, each a placeholder's salted key")
shared_st = json.loads((h.cache_root() / "overview" / "state.json").read_text())
ph = {c.get("key") or c.get("hash") for col in shared_st["columns"] for c in col["cards"] if c.get("guarded")}
check(sorted(c["kind"] for c in cards if c.get("shared_key") in ph), ["ask", "human", "human", "stall", "task", "task", "task", "waiting"],
      "every kestrel card's shared_key is a placeholder on the shared page (a keyless column's by its hash)")
ost = json.loads((gd.parent.parent / "osprey-notes" / ".git" / "console" / "state.json").read_text())
check(([c["title"] for col in ost["columns"] for c in col["cards"]], ost["header"]["split"]), (["osprey: pick a name", "osprey-notes: cross"], 4),
      "osprey's document holds its cards (kestrel's ship's task in its repo included); the repo three scopes take and its session, stall and ship in kestrel's name are in neither, counted")
cross = next(c for col in ost["columns"] for c in col["cards"] if c["title"] == "osprey-notes: cross")
check((cross["plan"], cross["plan_id"].startswith("ship-"), "kwork" in json.dumps(ost), '"k1' in json.dumps(ost), ":k1/" in json.dumps(ost), cross["shared_key"] in ph),
      (scope_days.FOREIGN, True, False, False, False, True),
      "  … that step's ship is a token there, its topic and id kestrel's own, and its shared_key is still the shared page's placeholder")
eng = json.loads((con / "engine.json").read_text())
check(eng["sources"]["hosts"]["state"], "unread", "the engine document reads unread until S2's hosts --scope")
rep = st["reports"]
check((rep["spend_list"], rep["spend_eff"], rep["landed_week"], rep["weekly"][0]["note"]),
      (12.5, round(12.5 * 0.0166, 4), 1, "kestrel pass"),
      "the private reports keep scope spend in two typed fields, its landing and its weekly note")
bl = json.loads((con / "backlog.json").read_text())
check(([i["title"] for i in bl["items"]], bl["counts"], bl["items_real"]), (["kestrel backlog"], {"ready": 1}, 1),
      "the scoped backlog is judged again: open and overlapping items do not enter the document")

if not Path(PROBE).is_file():   # the design's folder is private: the public twin's copy has no probe to run
    print("  skip placeholders.py's keyed match: no design folder here (the public twin)")
else:
    out = subprocess.run([sys.executable, PROBE, str(h.cache_root() / "overview" / "state.json"), str(con / "state.json"),
                          str(gd.parent.parent / "osprey-notes" / ".git" / "console" / "state.json")],
                         capture_output=True, text=True).stdout.strip().splitlines()[-1]
    check(re.sub(r"written -?\d+ min", "written N min", out), "board written N min ago: 16 cards, 15 placeholders, 10 readable (2 scope documents read)",
          "placeholders.py: every placeholder a scope document holds is readable by its shared_key; the split card is not")

# a done given on the shared page names the placeholder: it holds the card in the document too
shared_st = json.loads((h.cache_root() / "overview" / "state.json").read_text())
draft = next(c for c in shared_st["columns"][0]["cards"] if c.get("guarded") and c.get("key") in {x.get("shared_key") for x in cards})
h.board_state_file().write_text(json.dumps({"later": [{"key": draft["key"], "hash": draft["hash"], "kind": "done", "until": None, "at": now}]}))
os.chdir(P / "kestrel-app")
scope_doc.write("kestrel")
st2 = json.loads((con / "state.json").read_text())
check((len(st2["later"]), st2["header"]["needs_owner"]), (1, st["header"]["needs_owner"] - 1),
      "a done on a placeholder holds its card in the scope's document, which then needs the owner once less")
# an ask of a kestrel step on osprey's ship: keyed by that ship, so the token is in its key and in the queue, and a done on
# its placeholder must still find it
for args in (("ship", "harbour buyout", "--id", "o9", "--repo", str(P / "osprey-notes")),
             ("task", "o9", "t", "--title", "kestrel-notes: which door", "--repo", str(P / "kestrel-notes"), "--branch", "claude/ko"),
             ("report", "o9", "--task", "t", "--status", "waiting", "--ask", "docs/e.md#D2")):
    subprocess.run([sys.executable, str(Path(B).parent / "libexec" / "helm"), *args], check=True, stdout=subprocess.DEVNULL)
asked = {}
for n in range(2):
    shared_files()
    scope_doc.write("kestrel")
    st3 = json.loads((con / "state.json").read_text())
    ask = next(c for col in st3["columns"] for c in col["cards"] if c.get("ref") == "docs/e.md#D2")
    shown = next(c for col in json.loads((h.cache_root() / "overview" / "state.json").read_text())["columns"] for c in col["cards"] if c.get("key") == ask["shared_key"])
    group = next((g for g in st3["queue"]["docs"] if g["rel"] == "docs/e.md"), {})
    asked[n] = (ask["key"].startswith("ask:%s/" % ask["plan_id"]), group.get("items") == [ask["key"]], group.get("ship"), group.get("ship_id") == ask["plan_id"],
                [r["key"] for r in st3["later"]] == [ask["key"]], [w for w in ("o9", "harbour buyout") if w in json.dumps(st3)])
    h.board_state_file().write_text(json.dumps({"later": [{"key": shown["key"], "hash": shown["hash"], "kind": "done", "until": None, "at": now}]}))
check(asked, {n: (True, True, scope_days.FOREIGN, True, bool(n), []) for n in range(2)},
      "an ask on another scope's ship: a token in its card, key, doc group and held row, no word of that ship; a done on its placeholder holds it")
# a link planted at the old guessable temp name is never followed: the files are written under fresh names
victim = Path(ROOT) / "victim"
victim.write_text("untouched")
for f in scope_doc.FILES:
    (con / (".%s.%d.tmp" % (f, os.getpid()))).symlink_to(victim)
scope_doc.write("kestrel")
check((victim.read_text(), any((con / f).is_symlink() for f in scope_doc.FILES)), ("untouched", False),
      "a link planted at a temp name is neither written through nor renamed onto a document file")
for x in con.glob(".*.tmp"):
    x.unlink()

# At 06:00 the current report window still owns yesterday's 22:00 completion, although the shared
# board's calendar-day retention has already removed that ship. Older windows retain their ships too.
clock = dt.datetime.now(h._tz_info()).replace(hour=6, minute=0, second=0, microsecond=0).timestamp()
windows = h.reports_view([], clock, empty=True)
plans, states = {}, {}
for i, day in enumerate(windows):
    built = dt.datetime.fromisoformat(day["date"]).replace(hour=22, tzinfo=h._tz_info()).timestamp()
    pid = "past-%d" % i
    plans[pid] = {"id": pid, "repo": "kestrel-app"}
    states[pid] = dict(plans[pid], tasks=[{"id": pid, "title": pid, "status": "done", "built_at": built, "updated": built}])
plans["private-adopted"] = {"id": "private-adopted", "repo": "kestrel-app", "adopted": {"confidential": True}}
states["private-adopted"] = dict(plans["private-adopted"], tasks=[
    {"id": "adopted-task", "title": "adopted-task", "status": "done", "built_at": clock - 3600, "updated": clock}])
old_built = states["past-5"]["tasks"][0]["built_at"]
states["private-adopted"]["tasks"] += [
    {"id": "updated-later", "title": "updated-later", "status": "done", "built_at": old_built, "updated": clock},
    {"id": "outside", "title": "outside", "repo": "osprey-notes", "status": "done", "updated": clock}]
taken = []
with patch.object(helmlib, "list_plans", return_value=list(plans)), \
        patch.object(helmlib, "load_plan", side_effect=plans.get), patch.object(helmlib, "state", side_effect=lambda pid, at: states[pid]), \
        patch.object(h.time, "time", return_value=clock):
    shared = h.overview_state(scope_take=lambda cards, owner, private: taken.extend(private["tasks"]))
check(len(taken), 10, "private report tasks are collected before confidential adoption and calendar-day exclusions")
check(any(c.get("plan_id") in plans for col in shared["columns"] for c in col["cards"]), False,
      "collecting private report tasks restores no excluded ship to the shared board")
reported = {"as_of": clock}
scope_reports.attach(reported, "kestrel", common, reg, reg["scopes"]["kestrel"], taken, 0.1)
check([[t["task"] for t in d["finished"]] for d in reported["days"]],
      [["past-0"], ["past-1"], ["past-2"], ["past-3"], ["past-4"], ["past-5", "updated-later"], ["adopted-task", "past-6"]],   # newest first, as the shared Reports list them
      "all seven report windows keep completed ships, prefer built_at over later updates and exclude other scopes")
print("FAILS %d" % fails)
