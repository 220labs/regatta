#!/usr/bin/env python3
"""The guard in collect.py (bin/session_status.py), pinned: the two misses of 2026-10-02 and the
shapes around them. Run: python3 bench/sessions/test_collect.py (bin/test_pickup.sh runs it too)."""
import atexit
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

# A scratch home, config and registry of its own, read before collect loads session_status and bin/jev:
# the guarded repos and projects root are the fixture's, never this host's.
_tmp = tempfile.mkdtemp(prefix="test-collect-")
atexit.register(shutil.rmtree, _tmp, True)
H = os.path.join(_tmp, "u")
P = os.path.join(H, "projects")
_cfg = os.path.join(_tmp, "cfg")
os.makedirs(os.path.join(_cfg, "regatta"), exist_ok=True)
os.makedirs(P, exist_ok=True)
with open(os.path.join(_cfg, "regatta", "projects"), "w") as fh:
    fh.write(P + "\n")
with open(os.path.join(_cfg, "regatta", "guarded"), "w") as fh:
    fh.write("_vault\n")
_reg = os.path.join(_tmp, "repos.json")
with open(_reg, "w") as fh:
    json.dump({"repos": {"open": {}, "studio/pipeline": {}, "team/locked": {}},
               "scopes": {"priv": {"confidential": True, "repos": ["team/locked"]}},
               "guarded": ["_vault", "transcripts", "diary", "taxes"]}, fh)
os.environ["HOME"] = H
os.environ["REGATTA_CONFIG"] = _cfg
os.environ["CLAUDE_REPOS_JSON"] = _reg
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collect  # noqa: E402

S = collect.slug_of(P)  # this fixture's root slug, so the cases hold on any host
CASES = [
    # (project_dir slug, first cwd, last cwd, guarded?)  — why
    (S + "-diary", P + "/diary", P, True),                       # b352b002: ended at the root
    (S + "-harbor", P + "/harbor", P + "/transcripts/household", True),  # 430da882: subfolder of a guarded repo
    (S + "--overlay", H + "/Library/Application Support/Claude/scratch-workspaces/x/y", P + "/_overlay", True),  # outside ~/projects
    (S + "--vault", P + "/_vault", P + "/_vault", True),  # the slug alone must fire
    (S + "--vault-me", None, None, True),                       # a subfolder slug
    (S + "-diary--claude-worktrees-entries", P + "/diary", P + "/diary/.claude/worktrees/entries", True),
    (S, P, P, True),                                               # the root itself
    (S + "-harbor", P + "/harbor", P + "/harbor/.claude/worktrees/x", False),
    (S + "--overlay--claude-worktrees-jev-sessions", P + "/_overlay/.claude/worktrees/jev-sessions", P + "/_overlay", False),
    (S + "-studio-pipeline", P + "/studio/pipeline", P + "/studio/pipeline", False),
    (S + "-taxes", P + "/taxes", P + "/taxes", True),
]
bad = 0
for slug, first, last, want in CASES:
    got = collect.is_guarded(slug, first, last)
    mark = "ok  " if got == want else "FAIL"
    bad += got != want
    print("  %s guarded=%-5s slug=%s first=%s last=%s" % (mark, got, slug, first, last))
assert collect.slug_of("/Users/sam/projects/_vault") == "-Users-sam-projects--vault"
# the cases above build slugs with slug_of itself, so these pin it to folder names Claude Code wrote
# (as Claude Code wrote them on the laptop, 2026-10-05): a worktree, a path with a space
assert collect.slug_of("/Users/sam/projects/_overlay/.claude/worktrees/sessions-status") == \
    "-Users-sam-projects--overlay--claude-worktrees-sessions-status"
assert collect.slug_of("/Users/sam/Library/Application Support/Claude/scratch-workspaces") == \
    "-Users-sam-Library-Application-Support-Claude-scratch-workspaces"
assert collect.repo_of(P + "/harbor/.claude/worktrees/x") == "harbor"
# S18: subfolder and worktree cwds resolve via bin/jev named() (row 02; closes collect.py:110)
WT_SEG = ".claude" "/worktrees"
for rel, sub in (("open", "sub/dir"), ("studio/pipeline", "sub")):
    repo = os.path.join(P, rel)
    os.makedirs(os.path.join(repo, sub), exist_ok=True)
    subprocess.run(["git", "init", "-q", repo], check=True, timeout=15)
    subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "--allow-empty", "-qm", "init"], check=True, timeout=15)
    assert collect.repo_of(os.path.join(repo, sub)) == rel
_wt = os.path.join(P, "open", WT_SEG, "wt1")
subprocess.run(["git", "-C", os.path.join(P, "open"), "worktree", "add", "-q", _wt, "-b", "wt1"], check=True, timeout=15)
os.makedirs(os.path.join(_wt, "sub"), exist_ok=True)
assert collect.repo_of(os.path.join(_wt, "sub")) == "open" and collect.repo_of(None) is None and collect.repo_of(P) is None
for _gone in ("open", "studio/pipeline"):  # a removed worktree's subfolder keeps its repo's label, never the path
    assert collect.repo_of(os.path.join(P, _gone, WT_SEG, "gone", "src", "api")) == _gone
_cwd0 = os.getcwd()
try:
    os.makedirs(os.path.join(P, "open", "~sub"), exist_ok=True)
    os.chdir(os.path.join(P, "open"))
    assert collect.repo_of("~sub") == "open"
finally: os.chdir(_cwd0)
# Guarded first cwd keeps guarded=True even when last assistant cwd moved to an open subfolder
_tdir = os.path.join(_tmp, "proj", S + "-diary"); os.makedirs(_tdir, exist_ok=True)
_tfile, _sub = os.path.join(_tdir, "sess-g1.jsonl"), os.path.join(P, "open", "sub", "dir")
open(_tfile, "w").write("\n".join((
    json.dumps({"type": "user", "cwd": P + "/diary", "timestamp": "2026-10-01T10:00:00Z", "message": {"content": "hi"}}),
    json.dumps({"type": "assistant", "cwd": _sub, "timestamp": "2026-10-01T10:01:00Z", "gitBranch": "main",
                "message": {"model": "opus", "content": [{"type": "text", "text": "still checking"}]}}),
)) + "\n")
_gr = collect.read(_tfile)
assert _gr["guarded"] is True and _gr["repo"] == "open" and _gr["cwd"] == _sub, _gr
# S18: arms.py eligibility (incl. empty old names), old rows, prior claims, guarded declaration and real jev.ask veto
import arms, questions as sq  # noqa: E402
_seen = []
class _StubJev:
    def check(self, q: object, s: object) -> tuple: return [], []
    def ask(self, s: object, q: object, source: object = None, approved: object = None, caller: object = None, prior: object = None) -> dict:
        _seen.append((source, prior, s["session"]["project"]))
        return {"answers": {"status": {"choice": "done", "probabilities": {}}, "needs_owner": {"noul": 0.1}, "handoff": {"noul": 0.1}}, "model": "jev-1.14.0", "ms": 1, "cost_usd": 0.0}
_bdir = os.path.join(_tmp, "bench"); os.makedirs(_bdir, exist_ok=True)
_base = {"rule": "none", "text": "ok", "branch": "main", "title": "t", "last_prompt": "p", "n_assistant": 1, "pending_tool_calls": 0}
_srows = [dict(_base, session="s1", repo="open", cwd=_sub, guarded=False), dict(_base, session="s2", repo="open", cwd=_sub, guarded=True),
          dict(_base, session="s3", repo=collect.repo_of(P), cwd=P, guarded=True), dict(_base, session="s4-old", repo="open", guarded=False),
          dict(_base, session="s5-root", repo=None, cwd="/", guarded=False)]
assert sq.state_for(_srows[0])["session"]["project"] == "open" and _sub not in json.dumps(sq.state_for(_srows[0])) and P not in json.dumps(sq.state_for(_srows[2]))
open(os.path.join(_bdir, "sessions.jsonl"), "w").write("\n".join(json.dumps(r) for r in _srows) + "\n")
_real_load, _old_argv = arms.load_jev, sys.argv
arms.load_jev = lambda: _StubJev()
try:
    sys.argv = ["arms.py", "--arm", "jev", "--bench", _bdir, "--include-guarded"]
    try: arms.main(); assert False
    except SystemExit as _se: assert _se.code
    sys.argv = ["arms.py", "--arm", "jev", "--bench", _bdir, "--include-guarded", "--approved", "owner, 2026-12-26: ok"]
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()): arms.main()
finally: sys.argv, arms.load_jev = _old_argv, _real_load
assert _seen == [(_sub, ("session-cwd", _sub), "open"), (_sub, "_vault", "open"), (P, "_vault", None), ("open", "open", "open")], _seen
os.environ.update(JEV_LOG=os.path.join(_tmp, "jev.jsonl"), TYPESAFE_API_KEY="sk-test")
_team_sub = os.path.join(P, "open", "team"); os.makedirs(_team_sub, exist_ok=True)
_jev_mod, _sent = _real_load(), []
_jev_mod._request = lambda *a: (_sent.append(a[2]), ({"model": "jev-1.14.0", "usage": {"input_tokens": 10}, "answers": {"status": {"choice": "done", "probabilities": {"done": 0.9}}, "needs_owner": {"noul": 0.1}, "handoff": {"noul": 0.1}}}, "r1", 1))[1]
arms.load_jev = lambda: _jev_mod
_bdir2 = os.path.join(_tmp, "bench2"); os.makedirs(_bdir2, exist_ok=True)
open(os.path.join(_bdir2, "sessions.jsonl"), "w").write("\n".join(json.dumps(r) for r in (
    dict(_base, session="g-move", repo="open", cwd=_sub, guarded=True),
    dict(_base, session="prior-veto", repo="open", cwd=_team_sub, guarded=False),
    dict(_base, session="ok-open", repo="open", cwd=_sub, guarded=False))) + "\n")
try:
    sys.argv = ["arms.py", "--arm", "jev", "--bench", _bdir2]
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()): arms.main()
finally: sys.argv = _old_argv
_preds = {r["session"]: r for r in (json.loads(l) for l in open(os.path.join(_bdir2, "pred-jev.jsonl")))}
assert "g-move" not in _preds and "refused:" in _preds["prior-veto"].get("error", "") and P not in _preds["prior-veto"]["error"]
assert "error" not in _preds["ok-open"] and len(_sent) == 1 and P not in json.dumps(_sent[0])
try:
    _jev_mod.ask(sq.state_for(_gr), sq.JEV_QUESTIONS, source=_sub, approved=None, caller="bench/sessions/arms.py", prior="_vault")
    assert False
except _jev_mod.JevError as _e:
    assert _e.refused and _e.refused.reason == "guarded" and _e.refused.by_prior is True and P not in str(_e)
print("all passed" if not bad else "%d FAILED" % bad)
sys.exit(1 if bad else 0)
