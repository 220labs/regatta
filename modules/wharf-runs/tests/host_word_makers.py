#!/usr/bin/env python3
"""The branch makers beside pickup, on a host named after a confidential scope (scope-host-names): each takes the
core's word for the repo it writes, so the name it plans is the one pickup's seed gets.

    host_word_makers.py <bin> <open repo> <the scope's own repo> <a torn registry>

test_seed_from.sh calls it with its scratch registry (scopes `node` and `else`) in CLAUDE_REPOS_JSON; prints ok.
"""
import ast
import io
import os
import sys
import tempfile
import types
from pathlib import Path
from unittest import mock

B, OPEN, INSIDE, TORN = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
sys.dont_write_bytecode = True
os.environ["PICKUP_HOST"] = "else-agent"
for d in (B.parents[1] / "regatta" / "hooks", B, B / "harness_adapters"):
    sys.path.insert(0, str(d))
import common  # noqa: E402

common._host = "else-agent"
import blueprintlib  # noqa: E402
import orca  # noqa: E402
import shipqueue  # noqa: E402

tidy = common.load_source("host_word_tidy", str(B.parent / "libexec" / "tidy"))
afr = common.load_source("host_word_afr", str(B / "autofinish-run"))


def step(repo, host="here", **raw):
    st = {"id": "one", "kind": "session", "raw": dict({"provider": "claude-code", "host": host}, **raw)}
    return blueprintlib.branch_of({"meta": {"repo": repo, "created": "2026-01-02"}}, st, "else-agent")


assert step("demo") == "claude/host/2026-01-02-one", step("demo")
assert step("demo", host="node-agent") == "claude/host/2026-01-02-one", "a step on another host named after a scope"
assert step("demo", host="studio") == "claude/studio/2026-01-02-one"
assert step("other-conf") == "claude/else-agent/2026-01-02-one", "the scope's own repo keeps the host's name"
# a pinned ship is of its pin's repo, whatever path of the caller's Mac its `repo:` names; the pin is not in the digest
OWN = common.own_word(OPEN)   # the marked stand-in: an Orca step's, as two ships may share its day and id
PATHED = "---\nship: b\nrepo: /elsewhere/other-conf\ncreated: 2026-01-02\nsteps:\n  - id: one\n    provider: orca\n    agent: claude\n---\n## one\n" + \
    "".join(k + ": x\n" for k in ("Task", "Tier", "Why", "Start here", "Done means", "Not this"))
pinned, unpinned = (blueprintlib.load("2026-01-02-b.md", text=PATHED, key=k) for k in ("other-conf", None))
assert blueprintlib.branch_of(pinned, pinned["steps"][0], "else-agent") == "claude/else-agent/2026-01-02-one"
assert blueprintlib.branches_of(pinned, pinned["steps"][0], "else-agent") == {"claude/else-agent/2026-01-02-one"}
assert blueprintlib.branch_of(unpinned, unpinned["steps"][0], "else-agent") == "claude/%s/2026-01-02-one" % OWN
assert blueprintlib.digest(pinned) == blueprintlib.digest(unpinned)
assert step("demo", branch="claude/else-agent/2026-01-01-old") == "claude/else-agent/2026-01-01-old", "a named branch stays"
assert shipqueue.host_word(OPEN) == "host" and shipqueue.host_word(INSIDE) == "else-agent"
marked = [orca._host_word(str(OPEN), h)[0] for h in ("else-agent", "node-agent")]   # two such hosts, one topic, one day
assert all(w.startswith("host-x") for w in marked) and marked[0] != marked[1], marked
assert orca._host_word(str(INSIDE), "else-agent") == ("else-agent", None)
assert tidy.branch_host(OPEN, "else-agent") == "host" and tidy.branch_host(OPEN, "studio") == "studio"

# a branch made before the host had a stand-in: still this step's, and its worktree goes on under its own name
import subprocess  # noqa: E402

ship_tool = common.load_source("host_word_wharf", str(B / "wharf"))
one = {"id": "one", "kind": "session", "raw": {"provider": "orca", "host": "here"}}
plan = {"name": "b", "meta": {"repo": "demo", "created": "2026-01-02"}}
assert blueprintlib.branches_of(plan, one, "else-agent") == {"claude/%s/2026-01-02-one" % OWN, "claude/else-agent/2026-01-02-one"}
seeded = dict(one, raw={"provider": "claude-code", "host": "here"})
assert blueprintlib.branches_of(plan, seeded, "else-agent") == {"claude/host/2026-01-02-one", "claude/else-agent/2026-01-02-one"}
made = [blueprintlib.branch_of(plan, one, h) for h in ("else-agent", "node-agent")]   # two such hosts, one day, one id
assert len(set(made)) == 2 and not blueprintlib.branches_of(plan, one, "node-agent") & {made[0], "claude/host/2026-01-02-one"}, made
assert blueprintlib.branches_of(plan, one, "studio") == {"claude/studio/2026-01-02-one"}
ship = types.SimpleNamespace(bp=plan, here="else-agent", pid="p", repo=OPEN, p={})
ship.named = lambda st: ship_tool.Ship.named(ship, st)
old = OPEN / ".claude" / "worktrees" / "one"
subprocess.run(["git", "-C", str(OPEN), "worktree", "add", "-q", "-b", "claude/else-agent/2026-01-02-one", str(old), "HEAD"], check=True)
gd = subprocess.run(["git", "-C", str(old), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True, check=True).stdout.strip()
(Path(gd) / "wharf-ship").write_text("p/b\n")
assert ship_tool.Ship.worktree(ship, one) == (old, "claude/else-agent/2026-01-02-one")

# the same branch read by the ship's own readers, by the gate's, and by the recipe another host runs
known = types.SimpleNamespace(p={}, bp=plan, here="else-agent", repo=OPEN)
assert ship_tool.Ship.branch(known, one) == "claude/else-agent/2026-01-02-one", ship_tool.Ship.branch(known, one)
assert ship_tool.known_branch(OPEN, ship_tool.step_names(plan, one, "studio")) is None
new = dict(one, id="two")
known.p = {"tasks": {"two": {"orca_branch": "claude/else-agent/2026-01-02-two"}}}
assert ship_tool.Ship.branch(known, new) == "claude/else-agent/2026-01-02-two", "its branch is gone, its record stays"
assert ship_tool.Ship.branch(types.SimpleNamespace(p={}, bp=plan, here="else-agent", repo=OPEN), new) == "claude/%s/2026-01-02-two" % OWN


# the plan's record of a step under way keeps the name it is on, so its ship's mode still holds that landing: an apply
# writes the other fields and leaves it; a step not begun, or begun again on the stand-in, is recorded under that
OLD_ONE, NEW_ONE = "claude/else-agent/2026-01-02-one", "claude/%s/2026-01-02-one" % OWN
full = {"name": "b", "path": "x", "meta": plan["meta"], "steps": [dict(one, deps=[], line=1, section="x")], "waves": [["one"]], "warnings": []}
full["by_id"] = {"one": full["steps"][0]}


class Saved(Exception):
    pass


def applied(torn=False, **have):
    """The branch the plan holds for the step after the plan side of a real apply."""
    task = dict({"title": "one", "ship": "b", "step": "one", "provider": "orca", "host": "else-agent", "mode": "ask"}, **have)
    s = object.__new__(ship_tool.Ship)
    s.__dict__.update(bp=full, here="else-agent", pid="p", dry=False, repo_key="demo", rec={}, p={"tasks": {"one": task}})
    s.save = mock.Mock(side_effect=Saved)
    with mock.patch.object(ship_tool, "plan_status", lambda pid: {}), mock.patch.object(ship_tool, "memo_answered", lambda *a: {}), \
            mock.patch.object(ship_tool, "ship_mode", lambda *a: "ask"), \
            mock.patch.dict(os.environ, {"CLAUDE_REPOS_JSON": TORN} if torn else {}):
        try:
            s.one_pass(None, None, None)
        except Saved:
            return task["branch"]
    raise AssertionError("the pass saved nothing")


assert applied(branch=OLD_ONE) == applied(branch=OLD_ONE, orca_branch=OLD_ONE) == applied(branch=NEW_ONE, orca_branch=OLD_ONE) == OLD_ONE
assert applied() == applied(branch="claude/studio/2026-01-02-one") == applied(branch=OLD_ONE, orca_branch=NEW_ONE) == NEW_ONE
assert applied(branch="claude/x/1", seeded_branch="claude/x/2") == "claude/x/2" and applied(torn=True, branch=OLD_ONE) == OLD_ONE
# a registry edit gives the host another stand-in: a step its worker began on goes on under the old one, a planned one moves
EARLIER = "claude/node/2026-01-02-one"
assert applied(branch=EARLIER, orca_branch=EARLIER) == EARLIER and applied(branch=EARLIER) == NEW_ONE
assert applied(orca_branch="claude/node/2026-01-03-one") == applied(orca_branch="claude/studio/2026-01-02-one") == NEW_ONE
assert ship_tool.step_names(plan, one, "else-agent", {"orca_branch": EARLIER}) == [EARLIER, NEW_ONE, OLD_ONE]
assert "orca_branch" in ship_tool.Ship.WHARF_KEYS, "a save keeps the record"


# a claude-code step not begun has the bare stand-in every such host shares: another host's landed branch of that name neither
# ends it nor is recorded as its own, and its own seed's is
SHARED, own_seed = "claude/host/2026-01-02-nine", {"seeded_branch": "claude/host/2026-01-02-nine"}
for here, have, raw, want in (("else-agent", {}, {}, None), ("else-agent", {"branch": SHARED}, {}, None), ("else-agent", own_seed, {}, SHARED),
                              ("else-agent", {"orca_branch": "claude/studio/2026-01-02-nine"}, {}, None),   # a record on another branch is none on this
                              ("studio", {}, {}, "claude/studio/2026-01-02-nine"), ("host", {}, {}, SHARED),
                              ("else-agent", {}, {"branch": SHARED}, SHARED), ("else-agent", {}, {"provider": "orca"}, NEW_ONE[:-3] + "nine")):
    st = dict(seeded, id="nine", kind="block", deps=[], raw=dict(seeded["raw"], **raw))
    assert blueprintlib.plan_fields(plan, st, here, "demo", have)["branch"] == want, (here, have, raw)
    s, asked_of = object.__new__(ship_tool.Ship), []
    s.__dict__.update(bp=plan, here=here, pid="p", dry=False, repo=OPEN, p={"tasks": {"nine": have}})
    s.dw_parts, s.wt_of, s.onmain_log = lambda st: None, lambda sid: None, lambda why: None
    s.prove_branch = lambda br, wt, ref, _a=asked_of: _a.append(br)
    s.branch_obj = lambda br, **k: None
    with mock.patch.object(common, "repo_slug", lambda url: "o/r"), mock.patch.dict(os.environ), \
            mock.patch.object(common, "api", lambda m, path, _a=asked_of: (_a.append(path.rsplit(":", 1)[1].replace("%2F", "/")), (200, []))[1]):
        os.environ.pop("PLAN_NO_GH", None)
        assert s.read_merged_pr(st, "main") is None and s.read_proved(st, "main") is None
    assert asked_of == ([want] * 2 if want else []), (here, have, raw, asked_of)


def held_ship(**kw):
    """A ship of steps a (seeded) and b (an Orca one), and `end`, which launches both."""
    dep = {"kind": "session", "deps": []}
    by_id = {"a": dict(dep, id="a", raw={"provider": "claude-code", "host": "here"}), "b": dict(dep, id="b", raw={"provider": "orca", "host": "here"})}
    s = object.__new__(ship_tool.Ship)
    s.__dict__.update(bp={"meta": plan["meta"], "by_id": by_id}, here="else-agent", pid="p", dry=False, repo=OPEN, **kw)
    s.pr_state = lambda br: (br == "claude/host/2026-01-02-a", 11)
    s.launch_wt = s.prove_branch = lambda *a: None
    return s


# a registry that does not read: a recorded branch stands, and a launch never ends on the predecessors it can name
SEEDED, B_ON = {"seeded_branch": "claude/host/2026-01-02-a"}, "claude/host/2026-01-02-b"
end, said = {"id": "end", "kind": "session", "deps": ["a", "b"], "raw": {"provider": "claude-code", "launch": "finish"}}, []
with mock.patch.dict(os.environ, {"CLAUDE_REPOS_JSON": TORN}), mock.patch.object(ship_tool, "report", lambda *a: said.append(a)), \
        mock.patch.object(ship_tool, "plan_status", lambda pid: {}):
    s = held_ship(p={"tasks": {"a": SEEDED, "b": {"branch": B_ON, "orca_branch": B_ON}}})
    assert s.branch(s.bp["by_id"]["b"]) == B_ON and s.dep_branches(end) == (["claude/host/2026-01-02-a", B_ON], [])
    assert s.start_launch(end, None).startswith("not started: launch: finish needs")
    s = held_ship(p={"tasks": {"a": SEEDED, "b": {}}}, main_ref=lambda: 1 / 0, onmain_log=lambda why: said.append(why))
    assert s.start_launch(end, None).startswith("not started: the branch of b cannot be told")
    assert s.launch_on_main(end) is None
assert not said, said

# the registry reads and a predecessor of claude-code has no seed recorded: its bare name may be another host's work, which
# neither the launch answers for nor the sibling read counts as this ship's own
with mock.patch.object(ship_tool, "report", lambda *a: said.append(a)), mock.patch.object(ship_tool, "plan_status", lambda pid: {}):
    s = held_ship(p={"tasks": {"a": {}, "b": {"branch": B_ON, "orca_branch": B_ON}}}, main_ref=lambda: 1 / 0, onmain_log=lambda why: None)
    assert s.dep_branches(end)[1] == ["a"] and s.launch_on_main(end) is None
    refused = s.start_launch(end, None)
    assert "cannot be told, no seed of it is recorded" in refused and "give a a `branch:`" in refused, refused
    # nor does a record on another branch (Orca's, on another host, before the step moved here) make the bare name its own
    s.p["tasks"]["a"] = {"orca_branch": "claude/studio/2026-01-02-a"}
    assert s.dep_branches(end)[1] == ["a"] and s.launch_on_main(end) is None
assert not said, said
for have, want in (({}, []), (SEEDED, [SEEDED["seeded_branch"]])):
    s, looked = held_ship(p={"tasks": {"a": have}}, main_at_created=lambda ref: None), []
    s.bp.update(name="b", steps=[dict(s.bp["by_id"]["a"], kind="block")])
    s.branch_obj = lambda br, _l=looked, **k: _l.append(br)
    with mock.patch.dict(ship_tool._cache, {"onmain_own": {}}):
        s.own_commit_ids("main")
    assert [b for b in looked if b] == want, (have, looked)

# a seed cut off mid-call is found by its stand-in, whatever the registry says by then
today = ship_tool.time.strftime("%Y-%m-%d")
subprocess.run(["git", "-C", str(OPEN), "branch", "claude/node/%s-S8" % today], check=True)
for env in ({}, {"CLAUDE_REPOS_JSON": TORN}):
    with mock.patch.dict(os.environ, env):
        s, line = held_ship(p={"tasks": {}}), {"state": "unknown", "at": ship_tool.time.time() - 1}
        s.dry = True
        assert s.seed_branch_found("S8", line) and not s.seed_branch_found("S9", line), env
# a host that names no scope never wore one: another host's branch of the step is not its seed, and its own comes first
OTHERS = "claude/node/%s-S8" % today
for here, own, want in (("alpha", None, None), ("alpha", "claude/alpha/%s-S8" % today, "claude/alpha/%s-S8" % today),
                        ("else-agent", None, OTHERS), ("else-agent", "claude/else-agent/%s-S8" % today, "claude/else-agent/%s-S8" % today)):
    s, line = held_ship(p={"tasks": {}}), {"state": "unknown", "at": ship_tool.time.time() - 1}
    s.here, s.save, s.task = here, lambda: None, lambda sid, _s=s: _s.p["tasks"].setdefault(sid, {})
    if own:
        subprocess.run(["git", "-C", str(OPEN), "branch", own], check=True)
    assert s.seed_branch_found("S8", line) is bool(want) and line["state"] == ("unknown" if want else "failed"), (here, own, line)
    assert line.get("id") == want and s.p["tasks"].get("S8", {}).get("seeded_branch") == want, (here, own, line)
    if own:
        subprocess.run(["git", "-C", str(OPEN), "branch", "-q", "-D", own], check=True)
subprocess.run(["git", "-C", str(OPEN), "branch", "-q", "-D", OTHERS], check=True)
kept_task = dict(blueprintlib.plan_fields(full, full["steps"][0], "else-agent", "demo"), branch=OLD_ONE)
assert [r[0] for r in blueprintlib.diff(full, "else-agent", {"one": kept_task}, None)["plan"]] == ["ok"], "no update on every pass"


def remote(*names, topic="one", fixed=""):
    r = subprocess.run(["sh", "-s", "--", OPEN.name, topic, *names[:1], "p/b", fixed, *names[1:]], input=ship_tool.REMOTE_WORKTREE,
                       capture_output=True, text=True, env=dict(os.environ, HOME=str(home)))
    return r.returncode, r.stdout.strip().splitlines()


home = OPEN / ".claude" / "home"
(home / "projects").mkdir(parents=True)
(home / "projects" / OPEN.name).symlink_to(OPEN)
code, lines = remote("claude/host/2026-01-02-one", "claude/else-agent/2026-01-02-one")
assert code == 0 and lines[0] == "branch=claude/else-agent/2026-01-02-one", (code, lines)
assert remote("claude/host/2026-01-02-one")[0] == 4
# the ship's own folder there on an earlier stand-in, with no record of it: taken up as here, another ship's or step's not
for on, mark, want in (("node/2026-01-02-one", "p/b\n", 0), ("node-x0a1b2c3d/2026-01-02-one", "p/b\n", 0),
                       ("node/2026-01-02-one", "p/a\n", 4), ("node/2026-01-02-one", None, 4),
                       ("node/2026-01-03-one", "p/b\n", 4), ("nodeling/2026-01-02-one", "p/b\n", 4),
                       ("nodeling-x0a1b2c3d/2026-01-02-one", "p/b\n", 4)):
    subprocess.run(["git", "-C", str(old), "checkout", "-q", "-b", "claude/" + on], check=True)
    (Path(gd) / "wharf-ship").write_text(mark) if mark else (Path(gd) / "wharf-ship").unlink()
    code, lines = remote("claude/host/2026-01-02-one", "claude/else-agent/2026-01-02-one")
    assert code == want and (code or lines[0] == "branch=claude/" + on), (on, mark, code, lines)
    assert remote("claude/build/2026-01-02-one", fixed="claude/build/2026-01-02-one")[0] == 4, "the step names its own branch: refused, as here"
    subprocess.run(["git", "-C", str(old), "checkout", "-q", "claude/else-agent/2026-01-02-one"], check=True)
    subprocess.run(["git", "-C", str(old), "branch", "-q", "-D", "claude/" + on], check=True)
(Path(gd) / "wharf-ship").write_text("p/b\n")
# its folder gone and its branch still there: what the gate judges is what the worker starts on, here and over ssh
three, wt = dict(one, id="three"), OPEN / ".claude" / "worktrees" / "three"
THREE = ["claude/%s/2026-01-02-three" % OWN, "claude/else-agent/2026-01-02-three"]


def demo(*a):   # cq: git-wrapper the case's own scratch repo
    return subprocess.run(["git", "-C", str(OPEN), *a], capture_output=True, text=True, check=True).stdout.strip()


work = demo("-c", "user.name=t", "-c", "user.email=t", "commit-tree", "HEAD^{tree}", "-p", "HEAD", "-m", "earlier work")
demo("update-ref", "refs/heads/" + THREE[1], work)
demo("update-ref", "refs/remotes/origin/claude/host/2026-01-02-three", "HEAD")   # another host's, or a seed's: not this step's
assert ship_tool.step_names(plan, three, "else-agent") == THREE
assert ship_tool.known_branch(OPEN, THREE) == THREE[1], ship_tool.known_branch(OPEN, THREE)
assert ship_tool.Ship.worktree(ship, three) == (wt, THREE[1]) and demo("rev-parse", "HEAD") != work
assert subprocess.run(["git", "-C", str(wt), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip() == work
demo("worktree", "remove", "--force", str(wt))
code, lines = remote(*THREE, topic="three")
assert code == 0 and lines[-2] == "branch=" + THREE[1] and Path(lines[-1]).resolve() == wt.resolve(), (code, lines)
assert subprocess.run(["git", "-C", str(wt), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip() == work
demo("worktree", "remove", "--force", str(wt))
demo("update-ref", "-d", "refs/remotes/origin/claude/host/2026-01-02-three")


# an Orca step begun on the stand-in of the day, by the real start; then the registry gives the host another word
def orca_ship(sid, **kw):
    """A ship p/b of one Orca step SID and `end`, which launches it; nothing asked of Orca, a login or GitHub."""
    st = {"id": sid, "kind": "session", "deps": [], "raw": {"provider": "orca", "host": "here"}}
    s = object.__new__(ship_tool.Ship)
    s.__dict__.update(bp={"name": "b", "meta": plan["meta"], "by_id": {sid: st}}, here="else-agent", pid="p", dry=False, repo=OPEN, **kw)
    s.save, s.ledger, s.worktree_known, s.ensure_trusted = lambda: None, lambda _l=[]: _l, lambda *a: True, lambda env: None
    s.task = lambda sid: s.p["tasks"].setdefault(sid, {})
    return s, st


asked = []   # what the spawn gate is asked
no_orca = types.SimpleNamespace(_login=lambda *a: ("acct-a", {}), start=lambda *a, **k: ("d1", None, True))
no_harness = types.SimpleNamespace(Ctx=lambda: None, Failed=ValueError, spawn_refusal=lambda req, *a, **k: asked.append(req.get("branch")))
BEFORE = Path(TORN).with_name("before-the-edit.json")   # no scope is named `node` yet, so that is the stand-in
registry = ship_tool.json.loads(Path(os.environ["CLAUDE_REPOS_JSON"]).read_text())
BEFORE.write_text(ship_tool.json.dumps(dict(registry, scopes={k: v for k, v in registry["scopes"].items() if k != "node"})))
ON, FOLDER = "claude/node-%s/2026-01-02-four" % common.own_mark("else-agent"), OPEN / ".claude" / "worktrees" / "four"
end = {"id": "end", "kind": "session", "deps": ["four"], "raw": {"provider": "claude-code", "launch": "finish"}}


def gate_branch(s, st, **kw):
    """The branch start_refusal hands the spawn gate for ST, a start of S."""
    del asked[:]
    assert ship_tool.start_refusal(s.bp, st, OPEN, **dict({"task": ship_tool.task_of(s.p, st), "mine": "p/b"}, **kw)) is None
    return asked[0]


def takes(s, st):
    """The branch worktree() takes up in ST's folder, or None where it refuses."""
    try:
        return s.worktree(st)[1]
    except ship_tool.Refused as e:
        assert "is on " + ON in str(e) or "'s worktree, not " in str(e), e
        return None


with mock.patch.dict(ship_tool._cache, {"orca": no_orca, "harness": no_harness}), mock.patch.object(ship_tool, "report", lambda *a, **k: None), \
        mock.patch.object(ship_tool, "session_launcher", lambda *a: "x"), mock.patch.object(ship_tool, "plan_status", lambda pid: {}), \
        mock.patch.object(ship_tool.helmlib, "host", lambda: "else-agent"), mock.patch.object(ship_tool.core(), "unattended", lambda: False), \
        mock.patch.dict(os.environ, {"WHARF_NO_WEEK": "1", "DISPATCH_DEPTH": "0"}):
    s, four = orca_ship("four", p={"tasks": {}})
    with mock.patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(BEFORE)}):
        out = s.start_orca(four, None, "r", "c")
        assert out.startswith("started dispatch d1 on " + ON), out
        assert gate_branch(s, four) == ON
    began = s.p["tasks"]["four"]
    assert began["orca_branch"] == began["branch"] == ON, began
    # the folder there: the gate judges the branch the worker goes on, by the record or by the ship's mark alone
    mark = Path(demo("-C", str(FOLDER), "rev-parse", "--absolute-git-dir")) / "wharf-ship"
    assert mark.read_text() == "p/b\n" and gate_branch(s, four) == takes(s, four) == ON
    unsaid, _ = orca_ship("four", p={"tasks": {"four": {}}})
    assert gate_branch(unsaid, four) == takes(unsaid, four) == ON
    # another ship's, or no ship's, under a stand-in this step has no record of: neither taken up nor judged as its own
    for made_by in ("p/a\n", None):
        mark.write_text(made_by) if made_by else mark.unlink()
        assert takes(unsaid, four) is None and unsaid.p["tasks"]["four"] == {}, made_by
        assert gate_branch(unsaid, four) is None, made_by
    assert gate_branch(s, four) == takes(s, four) == ON, "no mark, but the record says so"
    # a whole start hands the gate the step's record, by which alone that folder is its own
    s.dry, s.built_before_retry, s.on_main, s.spent = True, lambda *a: None, lambda *a: None, lambda *a: None
    del asked[:]
    with mock.patch.object(ship_tool, "brake_refusal", lambda: None):
        assert s.start(four, "t", "r", "c") == "would start (orca)" and asked == [ON], asked
    s.dry = False
    # the folder gone: the record comes first for every reader, beside another ship's branch under today's word
    TODAYS = "claude/%s/2026-01-02-four" % OWN
    demo("worktree", "remove", "--force", str(FOLDER))
    demo("branch", "-q", TODAYS)
    assert gate_branch(s, four) == s.branch(four) == takes(s, four) == ON
    demo("worktree", "remove", "--force", str(FOLDER))
    # on another host, by the real method: the record goes along, and the name the recipe answers comes back
    far = OPEN / ".claude" / "far-ssh"
    far.write_text("#!/bin/sh\nfor last; do :; done\nexec sh -c \"$last\"\n")
    far.chmod(0o755)
    no_harness.peers = lambda: {"far": "far"}
    with mock.patch.dict(os.environ, {"WHARF_SSH": str(far)}):
        path, on = s.remote_worktree(four, "far")
        assert on == ON and Path(path).resolve() == FOLDER.resolve(), (path, on)
        far.write_text(far.read_text().replace("exec", "exit 4; exec"))
        try:
            raise AssertionError(s.remote_worktree(four, "far"))
        except ship_tool.Refused:
            pass
    far.unlink()
    demo("worktree", "remove", "--force", str(FOLDER))
    demo("branch", "-q", "-D", TODAYS)
    # then the branch too: the plan, the launch and the gate still know it
    demo("branch", "-q", "-D", ON)
    assert s.branch(four) == blueprintlib.kept_branch(s.bp, four, "else-agent", began) == ON
    assert ship_tool.step_names(s.bp, four, "else-agent", began) == [ON, TODAYS, "claude/else-agent/2026-01-02-four"]
    s.pr_state = lambda br: (br == ON, 7)
    assert s.start_launch(end, None) == "launched: %s merged (#7)" % ON
    # seeded as claude-code on the bare stand-in, then moved to Orca: the worker starts on the seed's branch, its commit held,
    # its folder there or not, after a registry edit too; with no record that name may be another host's, and is left alone
    SEED, SEED_WT = "claude/host/2026-01-02-five", OPEN / ".claude" / "worktrees" / "five"
    for word, folder in [(w, f) for w in (SEED, SEED.replace("/host/", "/node/")) for f in (False, True)]:
        demo("update-ref", "refs/heads/" + word, work)
        if folder:
            demo("worktree", "add", "-q", str(SEED_WT), word)
        s, five = orca_ship("five", p={"tasks": {"five": {"seeded_branch": word, "branch": word}}})
        bare, _ = orca_ship("five", p={"tasks": {}})
        if folder:
            try:
                raise AssertionError(bare.worktree(five))
            except ship_tool.Refused as e:
                assert "is on " + word in str(e), e
        assert word not in ship_tool.step_names(bare.bp, five, "else-agent") and gate_branch(s, five) == word
        assert s.start_orca(five, None, "r", "c").startswith("started dispatch d1 on " + word), (word, folder)
        assert demo("-C", str(SEED_WT), "rev-parse", "HEAD") == work and s.branch(five) == s.p["tasks"]["five"]["orca_branch"] == word
        demo("worktree", "remove", "--force", str(SEED_WT))
        demo("branch", "-q", "-D", word)
    # seeded another day, main moved since, or a seed this clone has no head of: the worker starts on a branch of its own, and
    # the gate, the plan and every reader go by that one, on an ordinary host too
    was = demo("rev-parse", "HEAD")
    demo("-c", "user.name=t", "-c", "user.email=t", "commit", "-q", "--allow-empty", "-m", "landed since")
    LATER = SEED.replace("-02-", "-05-")
    for at, word, ref in (("else-agent", LATER, "refs/heads/"), ("studio", LATER.replace("/host/", "/studio/"), "refs/heads/"),
                          ("else-agent", LATER, "refs/remotes/origin/"), ("else-agent", SEED, "refs/remotes/origin/")):
        demo("update-ref", ref + word, work)
        s, five = orca_ship("five", p={"tasks": {"five": {"seeded_branch": word, "branch": word}}})
        s.here, NEW = at, blueprintlib.branch_of(s.bp, five, at)
        ship_tool.helmlib.host = lambda _at=at: _at   # the outer patch puts the real one back
        assert s.branch(five) == word and gate_branch(s, five) is None, (at, word, ref, asked)
        out = s.start_orca(five, None, "r", "c")
        assert out.startswith("started dispatch d1 on " + NEW) and NEW != word, (at, word, ref, out)
        assert gate_branch(s, five) == s.branch(five) == blueprintlib.kept_branch(s.bp, five, at, s.p["tasks"]["five"]) == NEW
        # moved back to claude-code: the seed's again
        assert s.branch(dict(five, raw={"provider": "claude-code", "host": "here"})) == word
        demo("worktree", "remove", "--force", str(SEED_WT))
        demo("branch", "-q", "-D", NEW)
        demo("update-ref", "-d", ref + word)
    demo("reset", "-q", "--soft", was)

# pickup: a stand-in branch of this host's own reads as this machine's
pickup = common.load_source("host_word_pickup", str(B / "pickup"))
assert pickup.made_on({"host": "host"}, OPEN) == "a host unnamed here (host)" and pickup.made_on({"host": "studio"}, OPEN) == "studio"
assert pickup.made_on({"host": OWN}, OPEN) == "this machine" and pickup.made_on({"host": "host-x00000000"}, OPEN) == "host-x00000000"
# the bare stand-in may be another such host's, whose session there is asked for; the marked word is this machine's alone
with mock.patch.object(pickup, "PEERS", {"far": "far"}):
    for on, asks in (("host", True), ("node", True), (OWN, False), ("else-agent", False), ("far", True)):
        b = {"name": "claude/%s/2026-01-02-x" % on, "host": on, "elsewhere": [], "sessions": [{}]}
        assert bool(pickup.peers_for(b, OPEN)) is asks, on
assert pickup.own_standin(OWN, OPEN) and not pickup.own_standin("host-x00000000", OPEN) and not pickup.own_standin("studio", OPEN)
# tidy's report and cleanup branches are this host's own, and it takes no window from a report that is not
assert OWN.startswith("host-x") and tidy.branch_host(OPEN, "else-agent", own=True) == OWN, OWN
# a pass begun in a session that wears an open repo's stand-in: its commit there keeps it, one in the scope's own repo not.
# A neutral name the caller injects by GIT_CONFIG_* does not reach the commit, so it hides nothing
FAR = "t@" + "else-agent.tail.test"   # built, never one address: the publish gate reads this file
WORN = common.standin_identity("host")
INJECTED = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "user.email", "GIT_CONFIG_VALUE_0": "n" + "@example.test"}
for repo, worn, want in ((OPEN, {}, "host <host@host>"), (OPEN, WORN, "host <host@host>"), (OPEN, INJECTED, "host <host@host>"), (INSIDE, WORN, "t <%s>" % FAR)):
    with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, dict(worn, GIT_CONFIG_GLOBAL=tmp + "/gitconfig")):
        for key in set(WORN) - set(worn):
            os.environ.pop(key, None)
        Path(tmp, "gitconfig").write_text("[user]\n\tname = t\n\temail = %s\n" % FAR)
        subprocess.run(["git", "init", "-q", tmp + "/r"], check=True)
        real, common._outbound_scopes = common._outbound_scopes, lambda _r, path=None, _repo=repo: real(_repo, path)
        try:
            done = tidy.Apply("else-agent", 1).git(tmp + "/r", "commit", "-q", "--allow-empty", "-m", "x")
        finally:
            common._outbound_scopes = real
        said = subprocess.run(["git", "-C", tmp + "/r", "log", "-1", "--format=%an <%ae>|%cn <%ce>"], capture_output=True, text=True)
        assert done.returncode == 0 and said.stdout.strip() == want + "|" + want, (repo, worn, said.stdout, done.stderr)
# a stand-in names no host: with each host it may stand for read, its branch is as busy as they say; one not read, or
# none known, may be its maker
FLEET = {"studio": {}, "den": {}, "x-else-1": {"age_min": 1800}, "x-else-1-gpt": {"builder": True}}
busy = lambda hosts, word="host", fleet=FLEET, **k: tidy.busy_refusal(
    "claude/%s/2026-01-02-x" % word, OPEN, [OPEN], hosts, "studio", fleet=fleet, **k) or ""
unread = {"studio": {"complete": True}, "den": {"complete": True, "busy_branches": []}}
read = {**unread, "x-else-1": {"complete": True}}
MARK = common.own_word(OPEN, "x-else-1")
assert busy(read) == busy(read, word=MARK) == "", "a builder row and an ordinary host with no road hold nothing back"
assert "did not read" in busy(read, fenced=1) and "did not read" in busy({}) and "did not read" in busy(None)
assert "did not read" in busy(unread) and "did not read" in busy(unread, word=MARK), "its fleet row is stale: never probed"
assert "did not read" in busy({**unread, "x-else-1": {"complete": False, "source": "github-standin"}})
assert "did not read" in busy(read, fleet=None) and "did not read" in busy(read, fleet={}), "a fleet list torn or absent"
assert "did not read" in busy(unread, fleet={"studio": {}, "den": {}}), "no host known that it may stand for"
assert "did not read" in busy(read, fleet={**FLEET, "else-2-x": {"unknown": True}}), "two may share it, one unread"
assert "did not read" not in busy(read, word=MARK, fleet={**FLEET, "else-2-x": {}}), "a marked word is one host's"
assert busy(read, word=MARK, fenced=1) == busy(read, word=MARK, fleet=None) == "", "so no other host's fence or row holds it back"
assert "did not read" in busy(unread, word=MARK, fenced=1), "but its own does"
assert "did not read" in busy(read, word=common.own_word(OPEN, "x-else-1-gpt")), "a builder's own clones are not its machine's"
assert busy({**read, "lap": {"complete": True, "source": "github-standin"}}) == "", "the laptop has a name of its own"
assert "did not read" in busy({**read, "x-else-1": {"complete": True, "source": "github-standin"}})
# a machine itself called by the word hides no other maker; in the scope's own repo it is that machine alone
named = {**unread, "host": {"complete": True}}
assert "did not read" in busy(named, fleet={**FLEET, "host": {}}) and busy({**named, **read}, fleet={**FLEET, "host": {}}) == ""
assert tidy.busy_refusal("claude/host/2026-01-02-x", INSIDE, [INSIDE], named, "studio", fleet=None) is None
held = {"den": {"complete": True, "busy_branches": [{"repo": str(OPEN), "branch": "claude/host/2026-01-02-x"}]}}
assert "a live session" in busy(held) and "den" in busy(held)



def c1_skip(hosts, fleet):
    """What an apply pass over one C1 item on the stand-in branch says of it, given the fleet list as the census read it."""
    item = {"repo": str(OPEN), "number": 7, "branch": "claude/host/2026-01-02-x", "slug": "o/r"}   # no fix topic: stops after the guard
    none = {"items": []}
    report = {"github": {"status": "run"}, "confidential": {"hosts": 0}, "classes": {
        "C1": {"items": [item]}, "C2": none, "C4": {"hosts": hosts, "unread_peers": 0}, "C8": none, "C9": {}}}
    with mock.patch.object(tidy, "act_worktrees", lambda *a: None), \
            mock.patch.object(tidy.Apply, "week_refusal", lambda *a: None):
        return tidy.run_apply(report, [OPEN], "studio", 1767312000, 1, {}, fleet=fleet)[1]["skipped"][0]["why"]


assert "no fix topic" in c1_skip(read, FLEET), c1_skip(read, FLEET)
assert "did not read" in c1_skip(unread, FLEET) and "did not read" in c1_skip(read, None)
tidy.host_here = lambda: "else-agent"
seen = []
REPORTS = ["claude/%s/2026-01-0%d-tidy-report" % x for x in ((OWN, 2), ("else-agent", 1), ("else-agent", 3), ("host", 4), ("studio", 5))]
refs_text = "\n".join("refs/remotes/origin/" + b for b in REPORTS)
with mock.patch.object(tidy, "git_out", lambda repo, *a: refs_text if a[0] == "for-each-ref" else seen.append(a)), \
        mock.patch.object(tidy, "git_run", lambda *a: types.SimpleNamespace(returncode=0)):
    assert tidy.report_window_until(OPEN) is None
# its newest, under its old name, and no other host's
assert [a[2] for a in seen if a[0] == "ls-tree"] == ["refs/remotes/origin/" + REPORTS[2]], seen
# a report worktree kept under that old name: its branch is found on origin, so what origin gained is taken in first
demo("update-ref", "refs/heads/" + REPORTS[2], "HEAD")
demo("worktree", "add", "-q", str(OPEN / ".claude" / "worktrees" / "tidy-report"), REPORTS[2])
report_wt = OPEN / ".claude" / "worktrees" / "tidy-report"
(report_wt / tidy.REPORT_MARK).parent.mkdir(parents=True)
(report_wt / tidy.REPORT_MARK).write_text(tidy.REPORT_MARK_TEXT)
tidy_git = tidy.git_out
answers = {"remote": "https://github.com/o/r.git", "ls-remote": "".join("%s\trefs/heads/%s\n" % ("0" * 40, b) for b in REPORTS)}
ap = types.SimpleNamespace(here="else-agent", git=lambda *a: types.SimpleNamespace(returncode=0))
with mock.patch.object(tidy, "git_out", lambda repo, *a: answers.get(a[0]) or tidy_git(repo, *a)), \
        mock.patch.object(tidy, "own_branch_why", lambda *a: None):
    assert tidy.report_branch(ap, OPEN, "2026-01-06") == (report_wt, REPORTS[2], True, None)
# kept, and origin's copy taken down: the branch takes the stand-in before a push could name the host again
kept = "claude/%s/2026-01-03-tidy-report" % OWN
answers["ls-remote"] = "\n"
ap.git = lambda repo, *a: tidy.git_run(repo, *a) if a[0] == "branch" else types.SimpleNamespace(returncode=0)
with mock.patch.object(tidy, "git_out", lambda repo, *a: answers.get(a[0]) or tidy_git(repo, *a)), \
        mock.patch.object(tidy, "own_branch_why", lambda *a: None):
    assert tidy.report_branch(ap, OPEN, "2026-01-06") == (report_wt, kept, False, None)
    assert tidy_git(report_wt, "symbolic-ref", "--short", "HEAD") == kept
    demo("branch", "-q", REPORTS[2])
    demo("-C", str(report_wt), "checkout", "-q", REPORTS[2])
    assert "did not take" in tidy.report_branch(ap, OPEN, "2026-01-06")[3]   # the name is taken here: refused, never pushed
    # an earlier stand-in of this host's (the registry gives it another word since) goes on as its own; another host's not
    earlier = "claude/node9-%s/2026-01-02-tidy-report" % common.own_mark("else-agent")
    demo("-C", str(report_wt), "checkout", "-q", "-b", earlier)
    assert tidy.report_branch(ap, OPEN, "2026-01-06") == (report_wt, kept.replace("01-03", "01-02"), False, None)
    demo("-C", str(report_wt), "checkout", "-q", "-b", "claude/node9-x00000000/2026-01-02-tidy-report")
    assert "not this host's report branch" in tidy.report_branch(ap, OPEN, "2026-01-06")[3]
demo("worktree", "remove", "--force", str(report_wt))
demo("branch", "-q", "-D", kept, kept.replace("01-03", "01-02"), "claude/node9-x00000000/2026-01-02-tidy-report")
# its folder gone: the branch origin has goes on; one only here (origin's taken down) is never pushed again by that name
added = []
# every git call answers well but the worktree's add, which is kept and stops the road there
ap.git = lambda repo, *a: types.SimpleNamespace(returncode=int(a[:2] == ("worktree", "add") and not added.append(a)), stderr="stop")
for heads, want in ((REPORTS[2:3], REPORTS[2]), ([], "claude/%s/2026-01-06-tidy-report" % OWN)):
    answers["ls-remote"] = "".join("%s\trefs/heads/%s\n" % ("0" * 40, b) for b in heads) or "\n"
    with mock.patch.object(tidy, "git_out", lambda repo, *a: answers.get(a[0]) or tidy_git(repo, *a)), \
            mock.patch.object(tidy, "own_branch_why", lambda *a: None):
        assert "no worktree" in tidy.report_branch(ap, OPEN, "2026-01-06")[3]
    assert want in added[-1] and (want == REPORTS[2] or REPORTS[2] not in added[-1]), added
demo("branch", "-q", "-D", REPORTS[2])
# a sleeping laptop named after a scope: its pushed branches, whichever of its names they carry
pushed = ["claude/%s/2026-01-02-lap" % w for w in ("else-agent", "host", OWN, "studio")]
for b in pushed:
    demo("update-ref", "refs/remotes/origin/" + b, "HEAD")
got = tidy.laptop_github_standin("else-agent", [OPEN], {str(OPEN): [{"headRefName": "claude/host/2026-01-03-pr"}]})["standin_branches"]
assert sorted(b for b in got if b.endswith(("-lap", "-pr"))) == sorted([*pushed[:3], "claude/host/2026-01-03-pr"]), got
for b in pushed:
    demo("update-ref", "-d", "refs/remotes/origin/" + b)
assert pickup.own_standin("host", OPEN) and not pickup.own_standin("node", OPEN) and not pickup.own_standin("host", INSIDE)

# build-review and vault_commit: the process's commits take the stand-in's identity in the open repo alone
reviews = common.load_source("host_word_reviews", str(B / "build-review"))
address = "t@" + "else-agent.tail.test"   # built, never one address: the publish gate reads this file
IDENT = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
sys.path.insert(0, str(B.parents[1] / "atlas" / "lib"))
vault = common.load_source("host_word_vault", str(B.parents[1] / "atlas" / "hooks" / "vault_commit.py"))


def identity(repo):
    os.environ.update({k: "t" if k.endswith("NAME") else address for k in IDENT})
    got = vault.identity(repo)
    reviews.commit_as(repo)
    return got.get("GIT_COMMITTER_EMAIL"), os.environ["GIT_AUTHOR_EMAIL"], os.environ["GIT_COMMITTER_NAME"]


assert identity(OPEN) == ("host@host", "host@host", "host"), identity(OPEN)
assert identity(INSIDE) == (None, address, "t"), identity(INSIDE)
# `stands` names the repo, not a worktree, and may commit a round again and push it
os.environ.update({k: "t" if k.endswith("NAME") else address for k in IDENT})
with mock.patch.object(reviews, "stands", lambda *a: os.environ["GIT_COMMITTER_EMAIL"]):
    assert reviews.main(["stands", str(OPEN), "claude/host/2026-01-02-one"]) == "host@host"
# a core that is there and does not load has judged nothing: the fixed name, said; with no core at all git's own stand
for hooks, want in ((str(B), "build-review@build-review"), (None, address)):
    os.environ.update({k: "t" if k.endswith("NAME") else address for k in IDENT})
    with mock.patch.object(reviews, "_CORE", [None]), mock.patch.object(reviews._core_path(), "find_hooks", lambda _h=hooks: _h), \
            mock.patch.object(sys, "stderr", io.StringIO()) as told:
        reviews.commit_as(OPEN)
    assert os.environ["GIT_AUTHOR_EMAIL"] == os.environ["GIT_COMMITTER_EMAIL"] == want, (hooks, os.environ["GIT_AUTHOR_EMAIL"])
    assert ("the core does not load" in told.getvalue()) is bool(hooks), told.getvalue()

# `check --ci`'s merge of main and the vendor launcher's whole run: the same, set for the process's own git calls
check_ci = common.load_source("host_word_check_ci", str(B / "check_ci.py"))
vendor = common.load_source("host_word_vendor", str(B / "run-vendor"))


def merged(repo):
    """The raw merge commit CI.merge_origin_main makes in REPO, whose branch and origin/main each hold a commit."""
    def g(*a):   # cq: git-wrapper the case's own scratch worktree
        return subprocess.run(["git", "-C", str(wt), *a], capture_output=True, text=True, check=True).stdout.strip()
    os.environ.update({k: "t" if k.endswith("NAME") else address for k in IDENT})
    wt = repo / ".claude" / "worktrees" / "merged"
    subprocess.run(["git", "-C", str(repo), "worktree", "add", "-q", "--detach", str(wt), "HEAD"], check=True)
    old = g("for-each-ref", "--format=%(objectname)", "refs/remotes/origin/main")
    g("commit", "-q", "--allow-empty", "-m", "main's")
    g("update-ref", "refs/remotes/origin/main", "HEAD")
    g("reset", "-q", "--hard", "HEAD~1")
    g("commit", "-q", "--allow-empty", "-m", "the branch's")
    assert check_ci.CI(wt, repo, 1, True).merge_origin_main(common) is None
    raw = g("cat-file", "commit", "HEAD")
    g("update-ref", *(["refs/remotes/origin/main", old] if old else ["-d", "refs/remotes/origin/main"]))
    subprocess.run(["git", "-C", str(repo), "worktree", "remove", "--force", str(wt)], check=True)
    return raw


def launched(repo):
    """The committer's address a run of the vendor launcher on REPO works under."""
    os.environ.update({k: "t" if k.endswith("NAME") else address for k in IDENT})
    vendor.push_guard_verb = lambda *a: os.environ["GIT_COMMITTER_EMAIL"]
    with mock.patch.object(sys, "argv", ["run-vendor", str(repo), "--cli", "codex", "--push-guard"]):
        return vendor.main()


raw = merged(OPEN)
assert raw.count("parent ") == 2 and "committer host <host@host>" in raw and "else-agent" not in raw, raw
assert "committer t <" + address in merged(INSIDE)
assert launched(OPEN) == "host@host" and launched(INSIDE) == address
# a name neither git nor the environment gives is the vendor's, as `identity_args` would have it; a scope's is the stand-in
with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": tmp + "/none", "GIT_CONFIG_NOSYSTEM": "1"}), \
        mock.patch.object(vendor.v.common, "commit_names", lambda *a, **k: common.standin_identity("host")):
    for k in IDENT:
        os.environ.pop(k, None)
    demo("init", "-q", tmp + "/r")
    vendors = vendor.launcher_names(tmp + "/r", "codex")
    assert vendors == dict(zip(IDENT, vendor.vendor_identity("codex") * 2))
    # they are the launcher's own commits': a suite its check runs sets its names in its own git config
    assert vendor.check_env(dict(vendors, A="b"), "codex") == {"A": "b"}
    for own in (dict(vendors, GIT_AUTHOR_NAME="sam"), common.standin_identity("host"), {"A": "b"}):
        assert vendor.check_env(own, "codex") == own, own
    demo("-C", tmp + "/r", "config", "user.email", address)
    whole = vendor.launcher_names(tmp + "/r", "codex")   # one of the two set: the stand-in whole, so a scope's own repo takes it off
    assert whole == common.standin_identity("host") and common._worn(whole) == whole, whole

said = []
afr.slug, afr.post_comment = lambda t: "o/r", lambda s, pr, body: said.append(body)
afr.common.find_pr = lambda *a: {"number": 1}
t = types.SimpleNamespace(primary=str(OPEN), branch="claude/host/2026-01-02-one", tip="0" * 40)
afr.comment(t, {"mode": "vendor", "session": "s"}, "stopped", "G1", ["it stopped"])
assert said and "Host: `host`" in said[0] and "else-agent" not in said[0], said
# the host that put the finish, quoted with the prompt; and in the prompt itself, which a checkpoint quotes
stop = {"session": "s", "from": "else-agent", "by": "handed"}
afr.comment(t, stop, "stopped", "G4", ["it stopped"])
assert "--from=host`" in said[1] and "else-agent" not in said[1], said[1]
assert afr.said_from(types.SimpleNamespace(primary=str(INSIDE)), "else-agent") == "else-agent"
# every prompt it prints or quotes says the word the run was given, its `started:` line too
prompts = [c for c in ast.walk(ast.parse((B / "autofinish-run").read_text())) if isinstance(c, ast.Call) and getattr(c.func, "id", "") == "finish_prompt"]
senders = [ast.unparse(a) for c in prompts for a in [*c.args[4:5], *(k.value for k in c.keywords if k.arg == "sent_from")]]
assert len(senders) >= 3 and all(x.startswith("said_from(t, ") for x in senders), senders
with mock.patch.object(afr, "finish_prompt", mock.Mock(side_effect=Saved)) as prompted:
    try:
        afr.start_cmd(t, "s", by="handed", sent_from="else-agent")
    except Saved:
        assert prompted.call_args.kwargs["sent_from"] == "host", prompted.call_args
# a ship's merge yes: a stand-in its step began under counts in the worktree the ship made (wharf's mark), and by its
# name alone nowhere: another ship's branch of the same day and step id, or a step that has no branch
D, SAID_YES = "d" * 64, {"value": "yes"}
blocks = [dict(full["steps"][0], id="one", kind="session", raw={"provider": "orca"}), dict(full["steps"][0], id="ask", kind="session", raw={"provider": "shell"}),
          dict(full["steps"][0], id="pick", kind="decision", raw={})]
laid = {"tasks": {}, "blueprints": {"b": {"file": "x", "pin": {"digest": D, "repo": "demo"}, "laid_by": {"mode": "attended"}, "merge": SAID_YES}}}
store = types.SimpleNamespace(list_plans=lambda: ["p"], load_plan=lambda pid: laid, host=lambda: SHIPS_ON[-1])
SHIPS_ON = ["studio"]


def ship_says(topic, mark, by="node", day="02"):
    """ship_refusal's answer for a worktree on TOPIC's branch under the word BY, marked as MARK's."""
    with tempfile.TemporaryDirectory() as gd, mock.patch.object(afr, "_helm_and_blueprints", lambda: (store, blueprintlib)), \
            mock.patch.object(blueprintlib, "load", lambda *a, **k: dict(full, steps=blocks)), \
            mock.patch.object(blueprintlib, "digest", lambda bp: D), mock.patch.object(afr, "same_repo", lambda *a: True):
        if mark:
            Path(gd, "wharf-ship").write_text(mark + "\n")
        return afr.ship_refusal(types.SimpleNamespace(primary=str(OPEN), path="w", gitdir=gd, branch="claude/%s/2026-01-%s-%s" % (by, day, topic)), D)


assert ship_says("one", "p/b") is None and ship_says("one", None, by="studio") is None
for topic, mark, by in (("one", None, "node"), ("one", "p/a", "node"), ("ask", "p/b", "node"), ("pick", "p/b", "node"), ("two", "p/b", "node"), ("one", "p/b", "other")):
    assert "is no step branch of ship b" in (ship_says(topic, mark, by) or ""), (topic, mark, by)
# a step begun under the host's own name, before the rule, or under its marked word; the bare one may be another host's
SHIPS_ON.append("else-agent")
assert ship_says("one", None, by="else-agent") is None and ship_says("one", None, by=OWN) is None
assert "is no step branch" in ship_says("one", None, by="host")
# a claude-code step's is the bare one, so it counts by the seed the plan records alone
blocks.append(dict(full["steps"][0], id="nine", kind="session", raw={"provider": "claude-code"}))
assert "is no step branch" in ship_says("nine", None, by="host") and ship_says("nine", None, by="else-agent") is None
laid["tasks"] = {"nine": {"ship": "b", "seeded_branch": "claude/host/2026-01-02-nine"}}
assert ship_says("nine", None, by="host") is None
# seeded on a later day: that branch is its own, and the created day's bare name is still any host's
laid["tasks"]["nine"]["seeded_branch"] = "claude/host/2026-01-05-nine"
assert "is no step branch" in ship_says("nine", None, by="host") and ship_says("nine", None, by="host", day="05") is None
# a name the pinned blueprint spells out counts, whichever step's `branch:` it is: wharf starts a launch step's own
laid["tasks"] = {}
blocks.append(dict(full["steps"][0], id="end", kind="session", raw={"provider": "claude-code", "launch": "finish", "branch": SHARED}))
assert ship_says("nine", None, by="host") is None
blocks.pop()
blocks.pop()
SHIPS_ON.pop()
# the plan's own record is proof beside the mark, of this ship's steps alone
laid["tasks"] = {"one": {"ship": "b", "orca_branch": "claude/node/2026-01-02-one"}}
assert ship_says("one", None) is None and "is no step branch" in ship_says("one", None, by="node1")
laid["tasks"]["one"]["ship"] = "a"
assert "is no step branch" in ship_says("one", None)
# a registry that does not read: a recorded branch stands on any host; with none, the claim goes back and is not ended
with mock.patch.dict(os.environ, {"CLAUDE_REPOS_JSON": TORN}):
    laid["tasks"] = {"one": {"ship": "b", "branch": "claude/studio/2026-01-02-one"}}
    assert ship_says("one", None, by="studio") is None
    assert "is no step branch" in ship_says("two", None, by="studio"), "every step's branch is known, and it is none"
    laid["tasks"] = {}
    unsaid = ship_says("one", None, by="studio")
    assert unsaid.store_unread and unsaid.rc == 3 and "registry does not read" in unsaid and not afr.claim_final(3, False, "ship", unsaid), unsaid
# a claimed finish carries that reason to the queue's road (`refused`, a wait), and any other no ends as before
for no, rc in ((unsaid, 3), ("--by ship: x is no step branch of y", 2)):
    claimed = types.SimpleNamespace(worktree=str(OPEN), by="ship", merge=True, hold=False, digest=D, queue="q", dry=False, road=None,
                                    priority=None, account=None, force=False, signed=None, session=None, rule="C")
    with mock.patch.object(afr, "ship_refusal", lambda *a, _no=no: _no), mock.patch.object(afr, "ship_caller_refusal", lambda: None), \
            mock.patch.object(afr, "lease_refusal", lambda dry: None), mock.patch.object(afr, "PRIO_UNATTENDED", ()), \
            mock.patch.object(afr.Tree, "problem", lambda self: None), mock.patch.object(sys, "stderr", open(os.devnull, "w")):
        assert afr.run_main(claimed) == rc and getattr(claimed, "refused_why", None) is (no if rc == 3 else None), claimed
laid["tasks"] = {}
assert afr.said_from(t, None) is None and afr.said_from(t, "studio") == "studio"

# `pickup next`: the commit of the next stage's brief, by the real writer with dispatch stood in
nexts = OPEN / ".claude" / "worktrees" / "nexts"
demo("worktree", "add", "-q", "-b", "claude/host/2026-01-02-nexts", str(nexts), "HEAD")
os.environ.update({k: "t" if k.endswith("NAME") else address for k in IDENT})
with mock.patch.object(pickup, "run", lambda cmd, _run=pickup.run, **k: _run(cmd, **k) if cmd[0] == "git" else
                       types.SimpleNamespace(returncode=0, stdout="started", stderr="")), mock.patch.object(sys, "stdout", open(os.devnull, "w")):
    pickup.seed_next({"id": "s" * 8}, types.SimpleNamespace(dry_run=False, note=None, effort=None, model=None, account=None), nexts,
                     "claude/host/2026-01-02-nexts", "the next stage", OPEN)
raw = demo("cat-file", "commit", "claude/host/2026-01-02-nexts")
assert "Seed: the next stage of nexts" in raw and "committer host <host@host>" in raw and "else-agent" not in raw, raw
demo("worktree", "remove", "--force", str(nexts))
demo("branch", "-q", "-D", "claude/host/2026-01-02-nexts")

# `/move`: the commit of what the session left, its queued prompt quoted, names no scope, whichever end holds the name
assert pickup.said_host(OPEN, "else-agent") == "host" and pickup.said_host(OPEN, "studio") == "studio"
assert pickup.said_host(INSIDE, "else-agent") == "else-agent"
os.environ.update({k: "t" if k.endswith("NAME") else address for k in IDENT})
sys.path.insert(0, str(B.parents[1] / "wharf" / "hooks"))
moved = OPEN / ".claude" / "worktrees" / "moved"
BR = "claude/host/2026-01-02-moved"
demo("worktree", "add", "-q", "-b", BR, str(moved), "HEAD")
(moved / "left.txt").write_text("left\n")
# The identity case needs the real checkpoint commit, not its detached usage writer racing admin-dir cleanup.
with mock.patch("checkpoint.publish", lambda *a, **k: None), mock.patch.dict(os.environ, {"CLAUDE_HOOK_NO_BRANCH_LOG": "1"}):
    try:
        pickup.save_and_push(OPEN, "main", {"name": BR}, moved, "s" * 8, "else-agent", [], False)
    except pickup.Stop:
        pass   # no origin takes the push here; the commit before it is what is read
raw = demo("cat-file", "commit", BR)
assert "wip: moved to host" in raw and "else-agent" not in raw, raw
demo("worktree", "remove", "--force", str(moved))
demo("branch", "-q", "-D", BR)

os.environ["CLAUDE_REPOS_JSON"] = TORN
assert launched(OPEN) == "vendor-build@vendor-build"
assert pickup.said_host(OPEN, "else-agent") == "another host" and afr.said_from(t, "else-agent") == "another-host"
assert identity(OPEN) == ("vault-commit@vault-commit", "build-review@build-review", "build-review"), identity(OPEN)
try:
    ship_tool.Ship.worktree(ship, one)
except ship_tool.Refused as e:
    assert "registry does not read" in str(e), e
else:
    raise AssertionError("a torn registry gave a worktree")
assert step("demo") is None and tidy.branch_host(OPEN, "studio") is None
assert orca._host_word(str(OPEN), "studio")[0] is None
try:
    shipqueue.host_word(OPEN)
except shipqueue.Stop:
    pass
else:
    raise AssertionError("a torn registry planned a branch")
print("ok")
