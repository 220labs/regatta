#!/usr/bin/env python3
"""keel's commits and its wake host's branches on a host named after a confidential scope (scope-host-names).

    host_word_saves.py <bin> <core's hooks dir> <temp dir>     prints ok

A keel commit in an open repo carries a stand-in's identity, in the scope's own repo git's, and a torn registry stops
it with the doc uncommitted. A stand-in branch belongs to the one wake host it stands in for. Every name made up.
"""
import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import types
from pathlib import Path

B, HOOKS, T = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]) / "host-word-saves"
ADDRESS = "t@" + "zeta-agent.tail.test"   # built, never one address: the publish gate reads this file
P = T / "projects"
P.mkdir(parents=True)
(T / "config" / "regatta").mkdir(parents=True)
(T / "config" / "regatta" / "projects").write_text("%s\n" % P)
os.environ.update(REGATTA_CONFIG=str(T / "config"), CLAUDE_REPOS_JSON=str(T / "repos.json"),
                  MEMO_STATE_DIR=str(T / "state"), GIT_AUTHOR_NAME="t", GIT_COMMITTER_NAME="t",
                  GIT_AUTHOR_EMAIL=ADDRESS, GIT_COMMITTER_EMAIL=ADDRESS)
(T / "repos.json").write_text(json.dumps({"repos": {"open": {}, "inside": {}}, "scopes": {
    "zeta": {"confidential": True, "repos": ["inside"]}, "acme": {"confidential": True, "repos": []}}}))
sys.dont_write_bytecode = True
sys.path.insert(0, HOOKS)
import common  # noqa: E402

common._host = "zeta-agent"
keel = common.load_source("host_word_keel", str(B / "keel"))
stop_docs = keel.load_lib("stop_docs")


def saved(name, text):
    """The raw commit stop_docs' writer makes of a doc in NAME, by keel's own git()."""
    top = P / name
    if not top.exists():
        subprocess.run(["git", "init", "-q", "-b", "main", str(top)], check=True)
    (top / "d.md").write_text(text)
    stop_docs.commit(keel, top, "d.md", "Doc: d", [])
    return keel.git(top, "cat-file", "commit", "HEAD").stdout


raw = saved("open", "one\n")
assert "zeta" not in raw and "author node <node@node>" in raw and "committer node <node@node>" in raw, raw
assert ADDRESS in saved("inside", "one\n")

# a pull that rebases writes a new committer
top, far = P / "open", T / "far.git"


def git(*a):   # cq: git-wrapper the case's own scratch repos
    return subprocess.run(["git", "-C", str(top), *a], capture_output=True, text=True, check=True).stdout.strip()


git("init", "-q", "--bare", "-b", "main", str(far))
git("remote", "add", "origin", str(far))
git("switch", "-q", "-c", "claude/node/2026-01-02-d")
git("commit", "-q", "--allow-empty", "-m", "theirs")
(top / "e.md").write_text("theirs\n")
git("add", "e.md")
git("commit", "-q", "--amend", "-m", "theirs")
git("push", "-q", "-u", "origin", "HEAD")
git("reset", "-q", "--hard", "HEAD~1")
(top / "d.md").write_text("mine\n")
git("commit", "-q", "-am", "mine")
keel.locate = lambda memo: (memo, top, "claude/node/2026-01-02-d", "d.md", None)   # the origin is no GitHub
with contextlib.redirect_stdout(io.StringIO()):
    keel.pull(top / "d.md")
raw = git("cat-file", "commit", "HEAD")
assert "committer node <node@node>" in raw and git("log", "-2", "--format=%s") == "mine\ntheirs", raw

wakes = ["zeta-agent", "studio"]
keel.wake_words = lambda: wakes
fleet = {"zeta-agent": {}, "zeta-agent-gpt": {}, "studio": {}, "laptop": {}}
keel._hosts_rows = lambda: fleet


def read_fleet(rows):
    """The next pass's read of the hosts ref."""
    global fleet
    fleet = rows
    keel.PEER_MEMO.clear()


OPEN, STANDIN = str(P / "open"), "claude/node/2026-01-02-x"
assert keel.wake_branch(STANDIN, OPEN) == "zeta-agent" and keel.wake_branch("claude/studio/2026-01-02-x", OPEN) == "studio"
assert keel.wake_branch("claude/laptop/2026-01-02-x", OPEN) is None and keel.wake_branch(STANDIN, str(P / "inside")) is None
# a marked one (a day's memo, the backlog) is known the same way, and still where two wake hosts share the bare word
MARKED = ["claude/%s/2026-01-02-x" % common.own_word(OPEN, h) for h in ("zeta-agent", "acme-agent")]
assert MARKED[0].startswith("claude/node-x") and [keel.wake_branch(b, OPEN) for b in MARKED] == ["zeta-agent", None]
# a bare one may be of a host that is no wake host, or of one the fleet list does not show
for rows in ({**fleet, "acme-agent": {}}, {**fleet, "node": {}}, {}, None):
    read_fleet(rows)
    assert keel.wake_branch(STANDIN, OPEN) is None and keel.wake_branch(MARKED[0], OPEN) == "zeta-agent", rows
wakes.append("node")   # a machine so named: its own branch and a stand-in read alike
assert keel.wake_branch(STANDIN, OPEN) is None and keel.wake_branch(STANDIN, str(P / "inside")) == "node"
wakes.remove("node")
read_fleet({"zeta-agent": {}, "studio": {}})
assert keel.wake_branch(STANDIN, OPEN) == "zeta-agent"
wakes.append("acme-agent")
assert keel.wake_branch(STANDIN, OPEN) is None, "two wake hosts share the stand-in: neither is told from the other"
assert [keel.wake_branch(b, OPEN) for b in MARKED] == ["zeta-agent", "acme-agent"]

# lookout takes: in an open repo the host line uses this host's marked stand-in (no scope name, and two scope-named
# hosts never share one), in a scope's own repo the real name; readers know both spellings and reject every other host
inside_top, inside_far = P / "inside", T / "inside-far.git"
subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(inside_far)], check=True)
subprocess.run(["git", "-C", str(inside_top), "remote", "add", "origin", str(inside_far)], check=True)
REGISTRY = (T / "repos.json").read_text()
ZETA_WORD = common.own_word(OPEN, "zeta-agent")
ACME_WORD = common.own_word(OPEN, "acme-agent")
assert ZETA_WORD.startswith("node-x") and ACME_WORD.startswith("node-x") and ZETA_WORD != ACME_WORD
PRE = "refs/lookout/claude/node/2026-01-02-d/h0123456789abcdef/answer/a1"
# real push and read-back in an open repo: own new spelling and older real-name spelling both read as ours
made, said, tk = keel.take_make(top, [PRE], {}, "zeta-agent", "seed", "topic-r123456", 600, event="answer")
assert made and tk, said
raw_take = subprocess.run(["git", "-C", str(far), "log", "-1", "--format=%B", PRE + "/1"],
                          capture_output=True, text=True, check=True).stdout
assert "host: %s\n" % ZETA_WORD in raw_take and "zeta" not in raw_take, raw_take
assert keel.take_view(top, [PRE], "zeta-agent")[0] == "ours"
for other in ("studio", "node", "acme-agent"):
    assert keel.take_view(top, [PRE], other)[0] == "held", other
# another host's take (ordinary, literal node, or another scope-named host) is never taken as ours
for idx, (who, want_host) in enumerate((("studio", "studio"), ("node", "node"), ("acme-agent", ACME_WORD)), 2):
    p_other = "%s-o%d" % (PRE, idx)
    ok_o, err_o, _ = keel.take_make(top, [p_other], {}, who, "seed", "topic-r123456", 600, event="answer")
    assert ok_o, err_o
    raw_o = subprocess.run(["git", "-C", str(far), "log", "-1", "--format=%B", p_other + "/1"],
                           capture_output=True, text=True, check=True).stdout
    assert "host: %s\n" % want_host in raw_o, raw_o
    assert keel.take_view(top, [p_other], who)[0] == "ours", who
    assert keel.take_view(top, [p_other], "zeta-agent")[0] == "held", who
# an older take written with the real host name still reads back as ours on the new copy, and as held elsewhere
PRE_OLD = PRE + "-old"
assert keel.take_push(top, [PRE_OLD + "/1"], [keel.take_text(PRE_OLD, 1, "zeta-agent", "seed", "topic-r123456", 600, "answer")])[0]
assert keel.take_view(top, [PRE_OLD], "zeta-agent")[0] == "ours"
assert keel.take_view(top, [PRE_OLD], "acme-agent")[0] == "held" and keel.take_view(top, [PRE_OLD], "studio")[0] == "held"
# acted ref: uses the public word, retrying own acted (in either spelling) reports no double, another host's does
debt, double = keel.take_acted(top, tk, "zeta-agent", "seed")
assert (debt, double) == (None, None), (debt, double)
raw_act = subprocess.run(["git", "-C", str(far), "log", "-1", "--format=%B", PRE + "/acted"],
                         capture_output=True, text=True, check=True).stdout
assert "host: %s\n" % ZETA_WORD in raw_act and "zeta" not in raw_act, raw_act
assert keel.take_view(top, [PRE], "zeta-agent")[0] == "ours"
assert keel.take_view(top, [PRE], "acme-agent")[0] == "acted" and keel.take_view(top, [PRE], "studio")[0] == "acted"
assert keel.take_acted(top, tk, "zeta-agent", "seed") == (None, None)
assert keel.take_acted(top, tk, "acme-agent", "seed") == (None, ZETA_WORD)
assert keel.take_push(top, [PRE_OLD + "/acted"], [keel.take_text(PRE_OLD, 1, "zeta-agent", "seed", "topic-r123456", 600, "answer")])[0]
assert keel.take_acted(top, {"prefixes": [PRE_OLD], "ns": [1], "who": "topic-r123456", "event": "answer"}, "zeta-agent", "seed") == (None, None)
assert keel.take_acted(top, {"prefixes": [PRE_OLD], "ns": [1], "who": "topic-r123456", "event": "answer"}, "acme-agent", "seed") == (None, "zeta-agent")
# moved_notices: ignores this host's own acted take (either spelling) and reports another scope-named host's
DOC_H = "h" + hashlib.sha1(b"docs/d.md").hexdigest()[:16]
BR = "claude/node/2026-01-02-d"
M_ZETA = "refs/lookout/%s/%s/answer/m1" % (BR, DOC_H)
M_OLD = "refs/lookout/%s/%s/answer/m2" % (BR, DOC_H)
M_ACME = "refs/lookout/%s/%s/answer/m3" % (BR, DOC_H)
assert keel.take_acted(top, {"prefixes": [M_ZETA], "ns": [1], "who": "topic-r111111", "event": "answer"}, "zeta-agent", "seed") == (None, None)
assert keel.take_push(top, [M_OLD + "/acted"], [keel.take_text(M_OLD, 1, "zeta-agent", "seed", "topic-r222222", 600, "answer")])[0]
assert keel.take_acted(top, {"prefixes": [M_ACME], "ns": [1], "who": "topic-r333333", "event": "answer"}, "acme-agent", "seed") == (None, None)
mrefs = {p + "/acted": subprocess.run(["git", "-C", str(far), "rev-parse", p + "/acted"],
                                      capture_output=True, text=True, check=True).stdout.strip() for p in (M_ZETA, M_OLD, M_ACME)}
msaid, _ = keel.moved_notices(top, {BR: ["open@%s:docs/d.md" % BR]}, mrefs, "zeta-agent")
assert len(msaid) == 1 and ACME_WORD in msaid[0] and "acme" not in msaid[0] and "zeta" not in msaid[0], msaid
# one seed's two acted marks under two words of one host (its name, then its stand-in): the session is told once
M_TWO = ["refs/lookout/%s/%s/answer/n%d" % (BR, DOC_H, i) for i in (1, 2)]
for p_two, w_two in zip(M_TWO, ("acme-agent", ACME_WORD)):
    assert keel.take_push(top, [p_two + "/acted"], [keel.take_text(p_two, 1, w_two, "seed", "topic-r454545", 600, "answer")])[0]
two = {p + "/acted": subprocess.run(["git", "-C", str(far), "rev-parse", p + "/acted"],
                                    capture_output=True, text=True, check=True).stdout.strip() for p in M_TWO}
said_two, _ = keel.moved_notices(top, {BR: ["open@%s:docs/d.md" % BR]}, two, "zeta-agent")
assert sum("r454545" in x for x in said_two) == 1, said_two
sig_two = ["k\0%s\0topic-r454545" % w for w in ("acme-agent", ACME_WORD, ACME_WORD.replace("node-", "host-"), "studio")]
assert len({keel.moved_same(s) for s in sig_two[:3]}) == 1 and keel.moved_same(sig_two[3]) != keel.moved_same(sig_two[0])
# registry edit changing the stand-in prefix (node -> host): the mark still identifies our own take, never another's
(T / "repos.json").write_text(json.dumps({"repos": {"open": {}, "inside": {}}, "scopes": {
    "zeta": {"confidential": True, "repos": ["inside"]}, "acme": {"confidential": True, "repos": []},
    "node": {"confidential": True, "repos": []}}}))
assert keel.take_view(top, [PRE], "zeta-agent")[0] == "ours"
assert keel.take_view(top, [PRE], "acme-agent")[0] == "acted"
(T / "repos.json").write_text(json.dumps({"repos": {"open": {}, "inside": {}}, "scopes": {
    "zeta": {"confidential": True, "repos": ["inside"]}, "acme": {"confidential": True, "repos": []}}}))
# closed repo: the real host name stays in both take and acted, read back by its host and held from others
PRE_IN = "refs/lookout/claude/zeta-agent/2026-01-02-d/h0123456789abcdef/answer/in1"
made_in, said_in, tk_in = keel.take_make(inside_top, [PRE_IN], {}, "zeta-agent", "seed", "topic-r444444", 600, event="answer")
assert made_in and tk_in, said_in
raw_in = subprocess.run(["git", "-C", str(inside_far), "log", "-1", "--format=%B", PRE_IN + "/1"],
                        capture_output=True, text=True, check=True).stdout
assert "host: zeta-agent\n" in raw_in, raw_in
assert keel.take_view(inside_top, [PRE_IN], "zeta-agent")[0] == "ours"
assert keel.take_view(inside_top, [PRE_IN], "acme-agent")[0] == "held"
assert keel.take_acted(inside_top, tk_in, "zeta-agent", "seed") == (None, None)
raw_in_act = subprocess.run(["git", "-C", str(inside_far), "log", "-1", "--format=%B", PRE_IN + "/acted"],
                            capture_output=True, text=True, check=True).stdout
assert "host: zeta-agent\n" in raw_in_act, raw_in_act

(T / "repos.json").write_text('{"scopes":')
try:
    saved("open", "two\n")
except keel.Stop as e:
    assert "nothing committed" in str(e), e
else:
    raise AssertionError("a torn registry committed")
# a stop question under a torn registry: nothing written, so the same call works once it is mended
keel.git(top, "checkout", "-q", "-f", "HEAD")
keel.git(top, "reset", "-q", "--hard")
ask = types.SimpleNamespace(repo=str(top), source="e.md#x", doc=None, option=["A=one", "B=two"], recommend="A", question="which", why="w")
stop_docs.source = lambda *a: None
for registry in ('{"scopes":', json.dumps({"scopes": {"zeta": {"confidential": True, "repos": []}}})):
    (T / "repos.json").write_text(registry)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            stop_docs.add(keel, ask)
    except keel.Stop as e:
        assert registry == '{"scopes":' and "nothing committed" in str(e), e
        assert not git("status", "--porcelain"), git("status", "--porcelain")
assert git("log", "-1", "--format=%s %cn") == "keel: record a stop question node", git("log", "-1", "--format=%s %cn")
(T / "repos.json").write_text('{"scopes":')
assert keel.wake_branch(STANDIN, OPEN) is None
# torn registry: take_make and take_acted fail closed and push nothing
PRE_TORN = PRE + "-torn"
made_t, why_t, tk_t = keel.take_make(top, [PRE_TORN], {}, "zeta-agent", "seed", "topic-r555555", 600, event="answer")
assert not made_t and tk_t is None and "scope registry" in why_t, (made_t, why_t, tk_t)
assert subprocess.run(["git", "-C", str(far), "rev-parse", "-q", "--verify", PRE_TORN + "/1"], capture_output=True).returncode != 0
debt_t, dbl_t = keel.take_acted(top, {"prefixes": [PRE_TORN], "ns": [1], "who": "topic-r555555", "event": "answer"}, "zeta-agent", "seed")
assert debt_t and dbl_t is None and "scope registry" in debt_t, (debt_t, dbl_t)
assert subprocess.run(["git", "-C", str(far), "rev-parse", "-q", "--verify", PRE_TORN + "/acted"], capture_output=True).returncode != 0
# a tear after the take holds back neither its acted mark nor its renewal: both carry the word the take has on origin
for n_t, (who_t, want_t) in enumerate((("studio", "studio"), ("zeta-agent", ZETA_WORD))):
    (T / "repos.json").write_text(REGISTRY)
    p_t = "%s-tear%d" % (PRE, n_t)
    ok_t, err_t, tk_t = keel.take_make(top, [p_t], {}, who_t, "seed", "topic-r777777", 600, event="answer")
    assert ok_t and tk_t["word"] == want_t, (err_t, tk_t)
    v_t, t_t, state_t, _ = keel.take_view(top, [p_t], who_t)
    assert v_t == "ours" and keel.take_own(top, [p_t], state_t, t_t)["word"] == want_t
    (T / "repos.json").write_text('{"scopes":')
    assert keel.take_view(top, [p_t], who_t)[0] == "ours", who_t
    keel.lookout_host = lambda who_t=who_t: (who_t, None)
    req_t = {"top": top, "take": dict(tk_t, at=0)}
    keel.take_view, real_view = (lambda *a, **k: ("free", None, {p_t: {1: t_t}}, None)), keel.take_view
    keel.take_keep(req_t, "seed")
    keel.take_view = real_view
    assert req_t["take"]["ns"] == [2] and req_t["take"]["word"] == want_t, req_t
    assert keel.take_acted(top, req_t["take"], who_t, "seed") == (None, None)
    for ref_t in ("/2", "/acted"):
        raw_t = subprocess.run(["git", "-C", str(far), "log", "-1", "--format=%B", p_t + ref_t],
                               capture_output=True, text=True, check=True).stdout
        assert "host: %s\n" % want_t in raw_t and "zeta" not in raw_t, raw_t
    assert keel.take_view(top, [p_t], "laptop")[0] == "acted"
# a start file or a row an older copy wrote keeps no word: the renewal and the acted mark read it from origin's take, and a
# take of another host's lends none
for n_u, (who_u, want_u) in enumerate((("studio", "studio"), ("zeta-agent", ZETA_WORD))):
    (T / "repos.json").write_text(REGISTRY)
    p_u = "%s-noword%d" % (PRE, n_u)
    ok_u, err_u, tk_u = keel.take_make(top, [p_u], {}, who_u, "seed", "topic-r777779", 600, event="answer")
    assert ok_u and tk_u["word"] == want_u, (err_u, tk_u)
    del tk_u["word"]
    (T / "repos.json").write_text('{"scopes":')
    keel.lookout_host = lambda who_u=who_u: (who_u, None)
    real_u, at_u = keel.now_ts, keel.now_ts()
    keel.now_ts = lambda at_u=at_u: at_u + 400   # aged past half its lease
    try:
        req_u = {"top": top, "take": dict(tk_u)}
        assert keel.take_recheck(req_u, {"top": top}, "seed") is None and req_u["take"]["ns"] == [2], req_u
        assert req_u["take"]["word"] == want_u, req_u
        req_k = {"top": top, "take": dict(req_u["take"], at=0, word="")}
        keel.now_ts = lambda at_u=at_u: at_u + 800
        keel.take_keep(req_k, "seed")
        assert req_k["take"]["ns"] == [3] and req_k["take"]["word"] == want_u, req_k
    finally:
        keel.now_ts = real_u
    debt_o, _ = keel.take_acted(top, dict(tk_u), "acme-agent", "seed")
    assert debt_o and "scope registry" in debt_o, debt_o
    assert keel.take_acted(top, dict(tk_u), who_u, "seed") == (None, None)
    raw_u = subprocess.run(["git", "-C", str(far), "log", "-1", "--format=%B", p_u + "/acted"],
                           capture_output=True, text=True, check=True).stdout
    assert "host: %s\n" % want_u in raw_u and "zeta" not in raw_u, raw_u
# the same with a successor's take above this host's own: the word is read from its own number
p_s = PRE + "-noword-succ"
(T / "repos.json").write_text(REGISTRY)
ok_s, err_s, tk_s = keel.take_make(top, [p_s], {}, "zeta-agent", "seed", "topic-r777780", 600, event="answer")
assert ok_s, err_s
assert keel.take_make(top, [p_s], {p_s: {1: {"host": ZETA_WORD}}}, "studio", "seed", "topic-r777781", 600, event="answer")[2]["ns"] == [2]
del tk_s["word"]
(T / "repos.json").write_text('{"scopes":')
assert keel.take_acted(top, tk_s, "zeta-agent", "seed") == (None, None)
assert keel.take_view(top, [p_s], "studio")[0] == "acted"
# an owed mark keeps the word in its row, and take_owed pays it under a torn registry using that word
p_ow = PRE + "-owed"
(T / "repos.json").write_text(REGISTRY)
ok_ow, err_ow, tk_ow = keel.take_make(top, [p_ow], {}, "zeta-agent", "seed", "topic-r777778", 600, event="answer")
assert ok_ow and tk_ow["word"] == ZETA_WORD, (err_ow, tk_ow)
row_t = keel.take_owe({"doc": "open@%s:docs/d.md" % BR, "id": "ow1", "ts": keel.now_ts()},
                      dict(tk_ow, top=str(T / "gone")), "zeta-agent", "seed")
assert row_t["take_acted"] and row_t["take_word"] == ZETA_WORD, row_t
(T / "state").mkdir(parents=True, exist_ok=True)
(T / "state" / keel.LOOKOUT_LOG).write_text(json.dumps(dict(row_t, take_top=str(top))) + "\n")
(T / "repos.json").write_text('{"scopes":')
keel.take_owed("zeta-agent")
raw_ow = subprocess.run(["git", "-C", str(far), "log", "-1", "--format=%B", p_ow + "/acted"],
                        capture_output=True, text=True, check=True).stdout
assert "host: %s\n" % ZETA_WORD in raw_ow and "zeta" not in raw_ow, raw_ow
# take_hold, take_wait and take_recheck renew this host's own aged or expired take under a torn registry,
# while a first take and succeeding another host's expired take stay refused
(T / "config" / "keel").mkdir(parents=True, exist_ok=True)
(T / "config" / "keel" / "lookout-take").write_text("on\n")
real_now = keel.now_ts
base_ts = real_now()
try:
    for n_h, (who_h, want_h) in enumerate((("studio", "studio"), ("zeta-agent", ZETA_WORD))):
        (T / "repos.json").write_text(REGISTRY)
        keel.now_ts = lambda: base_ts
        ev_h = {"top": top, "branch": BR, "rel": "docs/d.md", "key": "answer/hold%d" % n_h,
                "doc": "open@%s:docs/d.md" % BR, "id": "hold%d" % n_h, "items": ["D1"], "kind": "answer"}
        stood_h, tk_h = keel.take_hold(ev_h, who_h, "seed", "topic-r888888", lease=600, event="answer")
        assert stood_h is None and tk_h and tk_h["ns"] == [1] and tk_h["word"] == want_h, (stood_h, tk_h)
        p_h = tk_h["prefix"]
        (T / "repos.json").write_text('{"scopes":')
        keel.now_ts = lambda: base_ts + 400   # aged (past half of a 600 s lease): take_holder is ours, take_view is free
        stood_r, tk_r = keel.take_hold(ev_h, who_h, "seed", "topic-r888888", lease=600, event="answer")
        assert stood_r is None and tk_r and tk_r["ns"] == [2] and tk_r["word"] == want_h, (stood_r, tk_r)
        keel.now_ts = lambda: base_ts + 1100   # past lease (700 s after /2): take_wait still renews under its word
        row_w = {"target": "topic-r888888"}
        assert keel.take_wait(ev_h, who_h, row_w) is None and row_w["take"] == p_h + "/3", row_w
        for ref_h in ("/2", "/3"):
            raw_h = subprocess.run(["git", "-C", str(far), "log", "-1", "--format=%B", p_h + ref_h],
                                   capture_output=True, text=True, check=True).stdout
            assert "host: %s\n" % want_h in raw_h and "zeta" not in raw_h, raw_h
    # under the same torn registry, a first take via take_hold is still refused
    ev_new = {"top": top, "branch": BR, "rel": "docs/d.md", "key": "answer/hold-new",
              "doc": "open@%s:docs/d.md" % BR, "id": "hold-new", "items": ["D1"], "kind": "answer"}
    stood_n, tk_n = keel.take_hold(ev_new, "zeta-agent", "seed", "topic-r888888", lease=600, event="answer")
    assert tk_n is None and stood_n and "scope registry" in stood_n.get("why", ""), (stood_n, tk_n)
    p_new = keel.take_prefix(ev_new)
    assert subprocess.run(["git", "-C", str(far), "rev-parse", "-q", "--verify", p_new + "/1"],
                          capture_output=True).returncode != 0
    # another host's expired take is no renewal for us: still refused under a torn registry
    (T / "repos.json").write_text(REGISTRY)
    keel.now_ts = lambda: base_ts
    ev_oth = {"top": top, "branch": BR, "rel": "docs/d.md", "key": "answer/hold-other",
              "doc": "open@%s:docs/d.md" % BR, "id": "hold-other", "items": ["D1"], "kind": "answer"}
    stood_o, tk_o = keel.take_hold(ev_oth, "studio", "seed", "topic-r888888", lease=600, event="answer")
    assert stood_o is None and tk_o and tk_o["ns"] == [1], (stood_o, tk_o)
    (T / "repos.json").write_text('{"scopes":')
    keel.now_ts = lambda: base_ts + 700
    stood_s, tk_s = keel.take_hold(ev_oth, "zeta-agent", "seed", "topic-r888888", lease=600, event="answer")
    assert tk_s is None and stood_s and "scope registry" in stood_s.get("why", ""), (stood_s, tk_s)
    assert subprocess.run(["git", "-C", str(far), "rev-parse", "-q", "--verify", tk_o["prefix"] + "/2"],
                          capture_output=True).returncode != 0
    # take_recheck renews its own aged take under a torn registry too
    (T / "repos.json").write_text(REGISTRY)
    keel.now_ts = lambda: base_ts
    p_rc = PRE + "-recheck"
    ok_rc, err_rc, tk_rc = keel.take_make(top, [p_rc], {}, "zeta-agent", "seed", "topic-r999999", 600, event="answer")
    assert ok_rc and tk_rc["word"] == ZETA_WORD, (err_rc, tk_rc)
    (T / "repos.json").write_text('{"scopes":')
    keel.now_ts = lambda: base_ts + 400
    keel.lookout_host = lambda: ("zeta-agent", None)
    req_rc = {"top": top, "take": tk_rc}
    assert keel.take_recheck(req_rc, ev_new, "seed") is None
    assert req_rc["take"]["ns"] == [2] and req_rc["take"]["word"] == ZETA_WORD, req_rc
    raw_rc = subprocess.run(["git", "-C", str(far), "log", "-1", "--format=%B", p_rc + "/2"],
                            capture_output=True, text=True, check=True).stdout
    assert "host: %s\n" % ZETA_WORD in raw_rc and "zeta" not in raw_rc, raw_rc
finally:
    keel.now_ts = real_now
# a confidential scope listing an absolute path through a symlink loop no longer breaks take_make or take_acted
loop_a, loop_b = T / "loop-a", T / "loop-b"
loop_a.symlink_to(loop_b)
loop_b.symlink_to(loop_a)
(T / "repos.json").write_text(json.dumps({"repos": {"open": {}, "inside": {}}, "scopes": {
    "zeta": {"confidential": True, "repos": ["inside", str(loop_a / "r")]},
    "acme": {"confidential": True, "repos": []}}}))
for n_lp, (who_lp, want_lp) in enumerate((("studio", "studio"), ("zeta-agent", ZETA_WORD))):
    p_lp = "%s-loop%d" % (PRE, n_lp)
    ok_lp, err_lp, tk_lp = keel.take_make(top, [p_lp], {}, who_lp, "seed", "topic-r121212", 600, event="answer")
    assert ok_lp and tk_lp and tk_lp["word"] == want_lp, (err_lp, tk_lp)
    assert keel.take_acted(top, tk_lp, who_lp, "seed") == (None, None)
# an entry no call can judge (a NUL): a first take is refused in words and a take on origin keeps its word, never a crash
p_nul = PRE + "-nul"
(T / "repos.json").write_text(REGISTRY)
ok_nul, err_nul, tk_nul = keel.take_make(top, [p_nul], {}, "zeta-agent", "seed", "topic-r131313", 600, event="answer")
assert ok_nul, err_nul
(T / "repos.json").write_text(json.dumps({"repos": {"open": {}}, "scopes": {
    "zeta": {"confidential": True, "repos": ["/srv/a\0b"]}}}))
for who_nul in ("studio", "zeta-agent"):
    ok_n, err_n, tk_n = keel.take_make(top, [PRE + "-nul-first"], {}, who_nul, "seed", "topic-r131313", 600, event="answer")
    assert not ok_n and tk_n is None and "scope registry" in err_n, (ok_n, err_n)
assert keel.take_acted(top, tk_nul, "zeta-agent", "seed") == (None, None)
(T / "repos.json").write_text(REGISTRY)
# a core that has own_word but lets such an entry's own error out: gated the same, and the entry never named
real_own = common.own_word
for err_o in (PermissionError(13, "no", "/srv/shut"), ValueError("/srv/shut"), RuntimeError("/srv/shut")):
    def common_raises(*_a, err_o=err_o):
        raise err_o
    common.own_word = common_raises
    ok_e, err_e, tk_e = keel.take_make(top, [PRE + "-old-core"], {}, "studio", "seed", "topic-r141414", 600, event="answer")
    assert not ok_e and tk_e is None and type(err_o).__name__ in err_e and "/srv" not in err_e, err_e
    assert keel.take_word(top, "zeta-agent", ZETA_WORD) == ZETA_WORD
common.own_word = real_own
# a core from before the rule (modules install apart): git's own identity, a wake host's branch and takes by real name alone
for name in ("commit_env", "may_stand_in", "standin_hosts", "host_word", "host_words", "own_word", "own_mark", "is_standin", "HostWordError"):
    delattr(common, name)
assert ADDRESS in saved("open", "three\n")
assert keel.wake_branch("claude/studio/2026-01-02-x", OPEN) == "studio" and keel.wake_branch(STANDIN, OPEN) is None
PRE_LEGACY = PRE + "-legacy"
made_l, said_l, tk_l = keel.take_make(top, [PRE_LEGACY], {}, "zeta-agent", "seed", "topic-r666666", 600, event="answer")
assert made_l and tk_l, said_l
raw_l = subprocess.run(["git", "-C", str(far), "log", "-1", "--format=%B", PRE_LEGACY + "/1"],
                       capture_output=True, text=True, check=True).stdout
assert "host: zeta-agent\n" in raw_l, raw_l
assert keel.take_view(top, [PRE_LEGACY], "zeta-agent")[0] == "ours"
assert keel.take_view(top, [PRE_LEGACY], "studio")[0] == "held"
assert not keel.take_is_ours(ZETA_WORD, "zeta-agent")
print("ok")
