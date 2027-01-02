#!/usr/bin/env python3
"""S20: raw stall groups, vetted exact Claude routes, real account on synthetic homes; no vendor requests."""
import contextlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]


def run(root):
    for k in list(os.environ):
        if k.startswith(("CLAUDE", "ANTHROPIC_", "GATE_", "ACCOUNT_", "STALLS_", "DISPATCH_", "MEMO_", "JEV_")):
            os.environ.pop(k)
    cfg = root / "cfg"
    hm = root / "hm"
    os.environ.update(HOME=str(hm), REGATTA_CONFIG=str(cfg), PYTHONDONTWRITEBYTECODE="1")
    sys.path.insert(0, str(ROOT / "modules/regatta/tests"))
    import own_config
    own_config.own(str(root), "test_classify_paths.py")
    for d in ("regatta", "wharf", "lighthouse"):
        (cfg / d).mkdir(parents=True)
    hm.mkdir()
    projects = root / "projects"
    (cfg / "regatta/projects").write_text(str(projects))
    (cfg / "regatta/guarded").write_text("transcripts\n")
    (cfg / "lighthouse/drain").write_text("*:mode=advise\n")
    (cfg / "lighthouse/logins.json").write_text('{"logins": {}}')
    homes = [root / name for name in ("acct-open", "acct-priv")]
    for h in homes:
        h.mkdir()
        (h / ".claude.json").write_text(json.dumps({"oauthAccount": {"accountUuid": h.name}}))
        (h / ".credentials.json").write_text('{"claudeAiOauth": {"accessToken": "t", "refreshToken": "t"}}')
        (h / "usage-probe.json").write_text(json.dumps({"at": time.time(), "account": h.name,
            "limits": {"five_hour": 10, "seven_day": 10, "locked": []}}))
    accounts, reg, table = [root / (n + ".json") for n in ("accounts", "repos", "models")]
    accounts.write_text(json.dumps({"accounts": [{"label": h.name, "provider": "claude", "home": str(h),
        "rules": {"week_max": 95, "window_max": 80}} for h in homes]}))
    table.write_text(json.dumps({"defaults": {"claude": {"model": "sonnet"}}, "sites": {
        "plan.stall": {"kind": "classify", "provider": "claude", "when_off": "skip"}}}))
    calls, picks = root / "calls.jsonl", root / "picks.jsonl"
    cli, account = root / "claude", root / "account"
    cli.write_text("#!" + sys.executable + "\nimport json, os, re, sys\n"
        "p = sys.stdin.read()\nopen(%r, 'a').write(json.dumps([os.environ.get('CLAUDE_CONFIG_DIR'), p]) + '\\n')\n"
        "print(json.dumps({'structured_output': {i: 'yes' for i in re.findall(r'^(u\\d+): ', p, re.M)}, 'total_cost_usd': 0}))\n" % str(calls))
    real_account = str(ROOT / "modules/lighthouse/bin/account")
    account.write_text("#!" + sys.executable + "\nimport json, os, sys\n"
        "open(%r, 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n"
        "os.execv(%r, [%r] + sys.argv[1:])\n" % (str(picks), real_account, real_account))
    cli.chmod(0o755)
    account.chmod(0o755)
    os.environ.update(HOME=str(hm), REGATTA_CONFIG=str(cfg), REGATTA_HOME=str(ROOT),
        CLAUDE_REPOS_JSON=str(reg), GATE_TABLE=str(table), GATE_LOG=str(root / "gate.jsonl"),
        CLAUDE_BIN=str(cli), GATE_ACCOUNT=str(account), ACCOUNTS_FILE=str(accounts),
        ACCOUNT_LOGINS=str(cfg / "lighthouse/logins.json"), ACCOUNT_ORCA=str(root / "no-orca"),
        ACCOUNT_CODE=str(root / "no-code"), ACCOUNT_AGY=str(root / "no-agy"), ACCOUNT_CLAUDE=str(root / "no-claude"),
        TENANTS_FILE=str(root / "tenants.json"), PLAN_HOST="testhost", STALLS_STATE_DIR=str(root / "state"),
        STALLS_LOG=str(root / "stalls.jsonl"), MEMO_STATE_DIR=str(root / "memo"), MEMO_SHEEP_STATE=str(root / "pins.json"))
    sys.path.insert(0, str(ROOT / "modules/helm/bin"))
    import classify_tick as ct
    import helmlib
    import stalls
    import stalls_tick as st
    gate = st._load("s20_gate", ROOT / "modules/regatta/bin/gate")
    jev = gate._jev_module()
    peer, wt = "/s20-peer/projects/", ".claude" + "/worktrees/t"
    base = {k: {} for k in ("org/app", "other/app", "app", "client/secret", "lit/sec")}

    def rows(p):
        return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []

    def seed(scopes, repos=None):
        reg.write_text(json.dumps({"repos": base if repos is None else repos, "scopes": scopes}))
        gate._PICKS.clear()
        calls.write_text("")
        picks.write_text("")
        (root / "gate.jsonl").write_text("")

    def item(n, path=None, repo="app", **kw):
        s = dict(host=helmlib.host(), repo=repo, topic=n, branch="claude/test/" + n, tip="abc", run=n,
                 key_kind="step", key=["testhost", repo, n, "b"], depth=1, end_reason="idle", reply="checking",
                 action="classify", rule="unsure", evidence=[],
                 **kw)
        s["class"] = None
        if path is not None:
            s["repo_path"] = path
        return st.ident(s), s

    def classify(items):
        return ct.classify(items, 1760500000, lambda *a: gate, [])

    # OLD round 2 findings 2/5: no parent key, scope glob or tenant file proves registration.
    for config in ("A", "B"):
        sc = {"confidential": True, "repos": ["client/*", "lit/sec", "other/app", "app"]}
        sc.update({"login": "acct-priv"} if config == "A" else {"fence": "logins"})
        (root / "tenants.json").write_text(json.dumps({"priv": {"repos": sc["repos"], "logins": ["acct-priv"]}}))
        seed({"priv": sc})
        good = [item("dispatch", repo="app", dispatch={"repo": peer + "org/app"}),
                item("repeat", peer + "org/app", dispatch={"repo": peer + "other/app"}),
                item("other", peer + "other/app"), item("worktree", peer + "org/app/" + wt),
                item("secret", peer + "client/secret", "secret"), item("single", peer + "app")]
        bad = [item("sub", peer + "lit/sec/sub", "sub"),
               item("nested", peer + "client/secret/" + wt + "/nested", "nested"),
               item("unlisted", peer + "client/unlisted", "unlisted"), item("foreign", "/s20-foreign/app"),
               item("error-words", peer + "unreadable:/child", "child")]
        with patch.object(jev, "named", wraps=jev.named) as naming:
            out = classify(good + bad)
        assert all(out[i].get("label") == "retry" for i, _ in good), out
        assert all("registered key" in out[i]["error"] and not out[i].get("key_unreadable") for i, _ in bad), out
        assert naming.call_count == 20, naming.call_count  # ten groups, path plus prior; no routing lookup
        assert not ct.key_streak()
        sent = rows(calls)
        assert len(sent) == 5, sent
        assert all("repo app." in p and peer not in p for _, p in sent if "Topic repeat," in p), sent
        routes = [r[r.index("--repo") + 1] for r in rows(picks)]
        assert sorted(routes) == ["app", "client/secret", "org/app", "other/app"], routes
        assert sorted(r["source"] for r in rows(root / "gate.jsonl")) == ["app", "client/secret", "org/app", "org/app", "other/app"]
        assert all(h == str(homes[1] if any("Topic " + n + "," in p for n in ("secret", "other", "single")) else homes[0])
                   for h, p in sent), sent
    # Same raw path, different prior veto: never share a batch or its failure; guarded first, Jev confidential too.
    seed({"priv": {"confidential": True, "repos": ["team/locked"]}})
    good, guard = item("open", peer + "org/app"), item("guard", peer + "org/app", "transcripts")
    out = classify([good, guard])
    assert out[good[0]]["label"] == "retry" and "refused:" in out[guard[0]]["error"], out
    assert len(rows(calls)) == 1
    for s in (item("guard-path", peer + "transcripts", "transcripts"), item("void", "?")):
        assert "error" in classify([s])[s[0]]
    with patch.dict(os.environ, {"GATE_PLAN_STALL_PROVIDER": "jev"}), patch.object(jev, "ask") as ask:
        assert jev._verdict(peer + "org/app", "typesafe").reason is None
        for s in (item("conf", peer + "org/app", "team"), item("unknown-prior", peer + "org/app", "?")):
            assert "refused:" in classify([s])[s[0]]["error"]
        assert not ask.called
    # Bare input keeps main's agreement checks and fallback; other sites never opt into the stall-only rule.
    seed({})
    bare = item("bare", repo="bare")
    assert classify([bare])[bare[0]]["label"] == "retry" and not rows(picks)
    assert gate._routes("app", {"repos": base}, jev.common) == ["app", "org/app", "other/app"]
    with patch.object(gate, "_pick_one", side_effect=lambda tool, route, *a: str(homes[route != "org/app"])) as pick:
        b = item("bare-agreement", repo="app")
        assert classify([b])[b[0]]["label"] == "retry" and rows(calls)[-1][0] is None
        assert [c.args[1] for c in pick.call_args_list] == ["app", "org/app"]
    # Replay the token-child routing controls here too: this fixture needs no loopback server.
    mal = {"note": "comment", "integer": {"repos": 5}, "string": {"repos": "client/*"},
           "range": {"repos": ["client/[b-a]"]}, "wild": {"repos": ["*/*", "**"]},
           "valid": {"login": "acct-open", "repos": ["org/app"]}}
    seed(mal)
    assert all(gate._routes(s, {"repos": base, "scopes": mal}, jev.common) == []
               for s in ("stranger/app", "owner/unknown", "c"))
    with patch.object(gate, "_pick_one", return_value=str(homes[0])) as pick:
        assert gate.claude_env({}, repo=["org/app", "owner/unknown"])["CLAUDE_CONFIG_DIR"] == str(homes[0])
        assert pick.call_count == 1 and pick.call_args.args[1] == "org/app"
    # A local clone shared by two keys is ambiguous; an unlisted clone and a torn registry also refuse when pre-bound.
    checkout = projects / "org/app"
    (checkout / ".git").mkdir(parents=True)
    (projects / "alias").symlink_to(checkout, target_is_directory=True)
    for repos in ({"org/app": {}, "alias": {}}, {}):
        seed({}, repos)
        with patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(homes[0])}):
            s = item("local", str(checkout))
            assert "error" in classify([s])[s[0]], repos
    seed({})
    with patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(homes[1])}), patch.object(gate, "_pick_one") as pick:
        assert classify([good])[good[0]]["label"] == "retry" and not pick.called
    with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "t"}), patch.object(gate, "_pick_one") as pick:
        assert classify([good])[good[0]]["label"] == "retry" and not pick.called
    reg.write_text("{")
    with patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(homes[1])}):
        assert "error" in classify([good])[good[0]]
    seed({})
    for picked in (None, "", str(homes[0])):
        with patch.object(gate, "_pick_one", return_value=picked) as pick:
            out = classify([good])[good[0]]
            assert ("error" in out) == (picked is None), out
            assert pick.call_count == 1 and pick.call_args.args[1] == "org/app", pick.call_args_list
    # A folder of the tick's cwd named like the key is no second meaning of it: the real account still picks.
    (root / "cwd/org/app").mkdir(parents=True)
    gate._PICKS.clear()
    was = os.getcwd()
    os.chdir(root / "cwd")
    try:
        out = classify([good])[good[0]]
    finally:
        os.chdir(was)
    assert out.get("label") == "retry" and rows(calls)[-1][0] == str(homes[0]), out
    with patch.dict(os.environ, {"GATE_ACCOUNT": ""}):
        assert "no Claude login pick" in classify([good])[good[0]]["error"]
    # One real tick: root, peer and worktree groups; repeat uses the cached stall identity even if its path changes.
    seed({})
    worktree = root / "worktree"
    subprocess.run(["git", "-C", str(checkout), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(checkout), "-c", "user.name=Test", "-c", "user.email=t",
                    "commit", "--allow-empty", "-qm", "fixture"], check=True)
    subprocess.run(["git", "-C", str(checkout), "worktree", "add", "-qb", "test-wt", str(worktree)], check=True)
    sample = [item("tick-root", str(checkout)), item("tick-peer", peer + "org/app"),
              item("tick-wt", str(worktree)), item("tick-refused", peer + "client/unlisted", "unlisted")]
    class Queue:
        bad = None
        last_bad = False

        def retry_why(self, *a):
            return None
    with contextlib.ExitStack() as stack:
        for obj, name, value in [(st, "mode", ("armed", "fixture")), (st, "road_open", (False, "fixture")),
                (st, "acted_elsewhere", set()), (st, "follow_up", []), (st, "escalate", []),
                (st, "charter_pass", []), (st, "digest_pass", []), (st, "yard_drops", []),
                (st, "report", None), (st, "note_brake", []), (helmlib, "brake_refusal", None),
                (st.lander_tick, "live", (False, None)), (stalls, "keep_judged", None),
                (stalls, "judge", {"hosts": [helmlib.host()], "stalls": [], "unsure": [s for _, s in sample], "notes": [], "runs": []})]:
            stack.enter_context(patch.object(obj, name, return_value=value))
        stack.enter_context(patch.object(st, "_load", return_value=gate))
        stack.enter_context(patch.object(stalls, "LAST_QUEUE_READ", Queue()))
        stack.enter_context(patch.object(st, "clock", return_value=1760500000))
        groups = stack.enter_context(patch.object(gate, "classify", wraps=gate.classify))
        start = time.perf_counter()
        st.tick(peer=False)
        elapsed = (time.perf_counter() - start) * 1000
        count = len(rows(calls))
        sample[1][1]["repo_path"] = peer + "other/app"
        st.tick(peer=False)
        assert len(rows(calls)) == count == 3 and groups.call_count == 4, (rows(calls), groups.call_args_list)
        with patch.dict(os.environ, {"GATE_PLAN_STALL_PROVIDER": "jev", "STALLS_LOG": str(root / "jev-stalls.jsonl")}), \
                patch.object(jev, "_key_and_path", return_value=("k", None)), \
                patch.object(jev, "_request", side_effect=lambda method, path, body, *a: (
                    {"answers": {k: {"noul": 0.82} for k in body["questions"]}, "model": "fixture"}, "fixture", 1)) as request, \
                patch.object(jev, "named", wraps=jev.named) as naming:
            start = time.perf_counter()
            st.tick(peer=False)
            jev_elapsed = (time.perf_counter() - start) * 1000
            assert request.call_count == 4 and naming.call_count == 16, (request.call_count, naming.call_count)
            assert all(r["source"] in ("org/app", "other/app", "client/unlisted") for r in rows(root / "gate.jsonl"))
    log = rows(root / "stalls.jsonl")
    assert len(log) == 5 and all(r["action"] == "raise" for r in log), log
    assert all(r["classifier"] == {"label": "retry", "p": None, "provider": "claude", "model": "sonnet"}
               for r in log if r["topic"] != "tick-refused"), log
    assert "classifier_error" in next(r for r in log if r["topic"] == "tick-refused")
    assert not ct.key_streak()
    # Replay B3's actual fixture setup: its run records use a checkout outside PROJECTS.
    source = (ROOT / "modules/helm/tests/test_helm.sh").read_text()
    begin, end = "# S20 B3 classifier fixture: begin", "# S20 B3 classifier fixture: end"
    assert source.count(begin) == source.count(end) == 1
    fixture = source.split(begin, 1)[1].split(end, 1)[0]
    demo, b3, stubs = root / "b3-repos/demo", root / "b3", root / "b3-stubs"
    for d in (demo, b3, stubs):
        d.mkdir(parents=True)
    subprocess.run(["git", "-C", str(demo), "init", "-q"], check=True)
    subprocess.run(["bash", "--norc", "-ec", 'X=$1; D=$2; S=$3\n' + fixture,
                    "b3-fixture", str(b3), str(demo), str(stubs)], check=True)
    with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(b3 / "classifier-repos.json"),
                                "GATE_ACCOUNT": str(stubs / "classifier-account")}):
        named = jev.named(str(demo))
        assert named.keys == (str(demo),) and named.label == "demo", named
        b3_item = item("unsure-two", str(demo), "demo")
        before = len(rows(calls))
        assert classify([b3_item])[b3_item[0]]["label"] == "retry"
        assert len(rows(calls)) == before + 1 and rows(calls)[-1][0] is None
        assert rows(root / "gate.jsonl")[-1]["source"] == "demo"
    # Real key failures retain their shared cooldown, unlike refusals whose labels contain "unreadable:".
    with patch.object(gate, "classify", side_effect=RuntimeError("fixture .env unreadable: denied")) as failed:
        out = classify([good, bare])
        assert failed.call_count == 1 and all(a.get("key_unreadable") for a in out.values()), out
        assert ct.key_hold(1760500010) and len(out) == 2
    print("ok S20: grouping, prior veto, configs A/B, exact routes, login failures, cache, shadow raises")
    print("S20 tick: %.1f ms; 4 groups (root, peer, worktree, refused); 3 stub vendor calls; repeat 0 calls" % elapsed)
    print("S20 Jev tick: %.1f ms; 4 groups; 4 stub requests; 16 namings (source/prior, vet/send)" % jev_elapsed)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="s20-classify-") as tmp:
        run(Path(tmp).resolve())
