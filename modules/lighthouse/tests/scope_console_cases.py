"""Run through scope_console.sh: every write is under its scratch root."""
import importlib.util
import json
import os
import subprocess
import sys
import time
from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT, T = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))   # the core's suite guard, found without ROOT
import own_config  # noqa: E402
own_config.own(str(T), "scope_console.sh")
cfg = Path(os.environ["REGATTA_CONFIG"])
(cfg / "regatta").mkdir(parents=True)
P = T / "projects"
(cfg / "regatta/projects").write_text(str(P))
(cfg / "regatta/guarded").write_text("")
(cfg / "home").write_text(str(ROOT))
os.environ["GIT_CONFIG_GLOBAL"] = str(T / "gitconfig")
(T / "gitconfig").write_text("[user]\nname = t\nemail = t@example.invalid\n")
for key in ("secret-notes", "secret-app", "other-notes", "plain", "shared", "clients/secret-app"):
    subprocess.run(["git", "init", "-q", str(P / key)], check=True)
reg = {"repos": {k: {} for k in ("secret-notes", "secret-app", "other-notes", "plain", "shared")},
       "scopes": {"umbrella": {"repos": ["*"]},
                  "secret": {"confidential": True, "repos": ["secret-notes", "secret-app", "shared"], "login": "acct-work"},
                  "other": {"confidential": True, "repos": ["other-notes", "shared", "clients/*"]},
                  "open": {"repos": ["plain"]}}}
registry = Path(os.environ["CLAUDE_REPOS_JSON"])
registry.write_text(json.dumps(reg))
sys.path.insert(0, str(ROOT / "modules/lighthouse/lib"))
import scope_console as s  # noqa: E402
real_remote = s.remote

ld = SourceFileLoader("scope_hosts_test", str(ROOT / "modules/lighthouse/bin/hosts"))
h = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
sys.modules[ld.name] = h
ld.exec_module(h)
os.environ["HOSTS_NOW"] = "100"   # equality checks compare facts, not the wall clock between CLI calls
real_login_rows = h.login_rows
os.chdir(P / "secret-app")
doc = s.scope_module()
live = [{"topic": "ours", "repo": str(P / "secret-app"), "session": "1234567890", "login": "acct-work", "started": 12},
        {"topic": "open-run", "repo": str(P / "plain"), "login": "acct-spare"},
        {"topic": "split-run", "repo": str(P / "shared")},
        {"topic": "other-run", "repo": str(P / "clients/secret-app")},
        {"topic": "foreign-origin", "repo": str(P / "secret-app"), "origin": s.common.scope_marker("other")},
        {"topic": "foreign-store", "repo": str(P / "secret-app"), "queue": "scope=other:x"},
        {"topic": "foreign-worktree", "repo": str(P / "secret-app"), "wt": str(P / "other-notes")},
        {"topic": "unknown"}]
h.rc_mod = lambda: SimpleNamespace(live=lambda *args: [(None, r) for r in live], warm=lambda r: False, parked=lambda r: False)
h.login_rows = lambda **kwargs: [{"label": "acct-work", "home": str(T / "private-seat"), "email": "acct@example.invalid",
                         "sampled": 100, "limits": {"seven_day": 13, "five_hour": 7, "email": "acct@example.invalid"}},
                        {"label": "acct-spare", "limits": {"seven_day": 95}}]
entries = [dict(r, qid="local=secret:%d" % i, state="queued", args=["private-arg"], env={"private": True},
                note="private-note", log="/private/log") for i, r in enumerate(live)]
# A node-local/store restriction must narrow, even when its repo is ours.
entries[5]["qid"] = "scope=other:x"
entries.append(dict(entries[0], qid="fleet:ended", state="ended"))
h.run_json = lambda *args, **kw: {"entries": entries}
got = s.read_hosts(h, "secret", local=True)
assert [r["topic"] for r in got["hosts"][h.host_here()]["runs"]] == ["ours"]
assert [r["topic"] for r in got["queue"]["entries"]] == ["ours"]
assert [r["label"] for r in got["logins"]] == ["acct-work"]
text = json.dumps(got)
for word in (str(T), "private-arg", "private-note", "acct@example.invalid", "acct-spare", "other-run", "1234567890"):
    assert word not in text, word
print("  ok   scoped runs, queue and login: only ours, cut session ids, no paths, homes, env or other work")
live[0]["topic"] = "ours /outside/path"
assert "/outside" not in json.dumps(s.read_hosts(h, "secret", local=True))
live[0]["topic"] = "ours"
# Exercise the real command with strict source stand-ins, including the queue's hashed shared-store name.
entries[0]["qid"] = "scope=" + s.common.scope_marker("secret").split(":")[1] + ":ours"
got = s.read_hosts(h, "secret", local=True)
(T / "runs.json").write_text(json.dumps(live))
(T / "queue.json").write_text(json.dumps({"entries": entries}))
(T / "rc.py").write_text("import json\nfrom pathlib import Path\ndef live(*args): return [(None, r) for r in json.loads(Path(__file__).with_name('runs.json').read_text())]\ndef warm(r): return False\ndef parked(r): return False\n")
(T / "account.py").write_text("import sys\nassert sys.argv[1:] == ['limits', '--all', '--parked', '--json', '--cached']\nprint('[{\"label\":\"acct-work\",\"limits\":{\"seven_day\":13,\"five_hour\":7}}]')\n")
(T / "queue.py").write_text("import sys\nfrom pathlib import Path\nassert sys.argv[1:] == ['list', '--all', '--json']\nprint(Path(__file__).with_name('queue.json').read_text())\n")
cli_env = dict(os.environ, HOSTS_TOOL_DISPATCH_RC=str(T / "rc.py"), HOSTS_TOOL_ACCOUNT=str(T / "account.py"),
               HOSTS_TOOL_DISPATCH_QUEUE=str(T / "queue.py"))
r = subprocess.run([sys.executable, str(ROOT / "modules/lighthouse/bin/hosts"), "--json", "--scope", "secret"],
                   capture_output=True, text=True, env=cli_env)
assert r.returncode == 0, r.stderr
cli = json.loads(r.stdout)
assert [e["topic"] for e in cli["queue"]["entries"]] == ["ours"]
assert [r["topic"] for host in cli["hosts"].values() for r in host["runs"]] == ["ours"]
print("  ok   real scoped CLI reads its strict sources and the queue's hashed shared-store id")
(T / "ssh").write_text("#!/usr/bin/env python3\nimport shlex, subprocess, sys\nassert sys.argv[1:5] == ['-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10']\nassert sys.argv[5] == 'buildbox-ssh'\nsys.exit(subprocess.run(shlex.split(sys.argv[6]), input=sys.stdin.read(), text=True).returncode)\n")
(T / "ssh").chmod(0o700)
os.environ.update({k: v for k, v in cli_env.items() if k.startswith("HOSTS_TOOL_")})
os.environ["HOSTS_SCOPE_SSH"] = str(T / "ssh")
assert s.remote("buildbox-ssh", "secret", "hosts")["scope"] == "secret"
print("  ok   the real peer bootstrap runs the authorized CLI inside the peer's own clone")
# a peer whose only clone is an unlisted member a glob entry takes still holds the scope's work: never "not here"
subprocess.run(["git", "init", "-q", str(P / "teams/qz-x")], check=True)
reg["scopes"]["qzglob"] = {"confidential": True, "repos": ["teams/*"]}
registry.write_text(json.dumps(reg))
assert real_remote("buildbox-ssh", "qzglob", "hosts")["scope"] == "qzglob"
# the core's rule takes a dot-named member too; a members folder that will not list is unread, never "not here"
(P / "teams/qz-x").rename(P / "teams/.qz-x")
assert real_remote("buildbox-ssh", "qzglob", "hosts")["scope"] == "qzglob"
if os.geteuid() != 0:   # root lists any folder
    (P / "teams").chmod(0o300)
    try:
        assert real_remote("buildbox-ssh", "qzglob", "hosts") is None
    finally:
        (P / "teams").chmod(0o755)
# a member behind a link the rule takes is never followed, so the peer is unread, never "not here"
(P / "teams/.qz-x").rename(T / "qz-linked")
(P / "teams/qz-l").symlink_to(T / "qz-linked")
assert real_remote("buildbox-ssh", "qzglob", "hosts") is None
(P / "teams/qz-l").unlink()
# fnmatch's `*` crosses `/`: a member deeper than the entry's parts is found at any depth
subprocess.run(["git", "init", "-q", str(P / "nest/a/b/app")], check=True)
reg["scopes"]["qzglob"] = {"confidential": True, "repos": ["nest/*/app"]}
registry.write_text(json.dumps(reg))
assert real_remote("buildbox-ssh", "qzglob", "hosts")["scope"] == "qzglob"
# a link partway down a deep entry's path could lead to its member: never followed, so unread, never "not here"
(P / "nest/a").rename(T / "qz-deep")
(P / "nest/l").symlink_to(T / "qz-deep" / "b")
assert real_remote("buildbox-ssh", "qzglob", "hosts") is None
(P / "nest/l").unlink()
(T / "qz-deep").rename(P / "nest/a")
if os.geteuid() != 0:
    # the walk lists only folders a member could sit under: an unlistable sibling no key of `teams/qz-*` starts with
    # is never opened; and a listed member that is here is taken before any glob folder is walked
    subprocess.run(["git", "init", "-q", str(P / "teams/qz-a")], check=True)
    (P / "teams/big").mkdir()
    reg["scopes"]["qzglob"] = {"confidential": True, "repos": ["teams/qz-*"]}
    registry.write_text(json.dumps(reg))
    (P / "teams/big").chmod(0o000)
    try:
        assert real_remote("buildbox-ssh", "qzglob", "hosts")["scope"] == "qzglob"
    finally:
        (P / "teams/big").chmod(0o755)
    subprocess.run(["git", "init", "-q", str(P / "qz-anchor")], check=True)
    reg["scopes"]["qzglob"] = {"confidential": True, "repos": ["qz-anchor", "teams/*"]}
    registry.write_text(json.dumps(reg))
    (P / "teams").chmod(0o300)
    try:
        assert real_remote("buildbox-ssh", "qzglob", "hosts")["scope"] == "qzglob"
    finally:
        (P / "teams").chmod(0o755)
    # a registered member under a folder that will not open is unread on every Python (3.14's is_dir says False)
    subprocess.run(["git", "init", "-q", str(P / "vault/qz-r")], check=True)
    reg["scopes"]["qzglob"] = {"confidential": True, "repos": ["vault/qz-r"]}
    registry.write_text(json.dumps(reg))
    (P / "vault").chmod(0o000)
    try:
        assert real_remote("buildbox-ssh", "qzglob", "hosts") is None
    finally:
        (P / "vault").chmod(0o755)
del reg["scopes"]["qzglob"]
registry.write_text(json.dumps(reg))
print("  ok   a peer whose only clone is an unlisted glob member (dot-named or deep too) reads its facts; an unlistable members folder, a linked member or an unopenable registered one is unread, never not-here")
# a peer's reply nested past the recursion limit is unread, never a crash that loses every other source
(T / "deep-ssh").write_text("#!/usr/bin/env python3\nimport sys\nsys.stdin.read()\nprint('[' * 200000)\n")
(T / "deep-ssh").chmod(0o700)
os.environ["HOSTS_SCOPE_SSH"] = str(T / "deep-ssh")
assert real_remote("buildbox-ssh", "secret", "hosts") is None
os.environ["HOSTS_SCOPE_SSH"] = str(T / "ssh")
print("  ok   a peer's reply nested too deep for json reads unread")
for where, name in ((T, "secret"), (P / "plain", "secret"), (P / "other-notes", "secret"),
                    (P / "shared", "secret"), (P / "secret-app", "open"), (P / "secret-app", "absent")):
    os.chdir(where)
    try:
        s.read_hosts(h, name, local=True)
        raise AssertionError("outside scoped read allowed")
    except s.Refused as exc:
        assert str(T) not in str(exc)
os.chdir(P / "secret-app")
registry.write_text("{")
try:
    s.read_hosts(h, "secret", local=True)
    raise AssertionError("torn registry allowed")
except s.Refused:
    pass
registry.write_text(json.dumps(reg))
print("  ok   outside, wrong, open, shared and missing scope plus torn registry all refused")
# A worker can hold only a member clone. Reading runs does not require the writer's anchor.
reg["scopes"]["secret"]["repos"][0] = "absent-anchor"
registry.write_text(json.dumps(reg))
assert s.read_hosts(h, "secret", local=True)["hosts"]
assert s.remote("buildbox-ssh", "secret", "hosts")["scope"] == "secret"
reg["scopes"]["secret"]["repos"][0] = "secret-notes"
registry.write_text(json.dumps(reg))
print("  ok   a worker with a member clone can read facts without the document writer's anchor")
for args in (("--scope", "secret"), ("sample", "--scope", "secret", "--json"),
             ("--scope", "secret", "--json", "--put")):
    r = subprocess.run([sys.executable, str(ROOT / "modules/lighthouse/bin/hosts"), *args], capture_output=True)
    assert r.returncode == 2
print("  ok   scope sampling, publishing and non-JSON calls refused")
# A remote receives the scope and the local-only flag; failures never read as empty successful hosts.
peer = json.loads(json.dumps(got))
peer.update(here="buildbox", hosts={"buildbox": {"host": "buildbox", "at": 123, "runs": [{"topic": "peer-work"}]}})
peer["queue"]["entries"] = [dict(peer["queue"]["entries"][0], qid="scope=secret:peer", topic="peer-queued", state="parked")]
peer["queue"]["parked"] = 1
os.environ["HOSTS_SCOPE_PEERS"] = "buildbox=buildbox-ssh,sleeping=sleeping-ssh"
s.remote = lambda alias, name, mode, **kwargs: peer if alias == "buildbox-ssh" else None
merged = s.read_hosts(h, "secret")
assert merged["hosts"]["buildbox"]["runs"][0]["topic"] == "peer-work"
assert merged["sources"]["sleeping"]["state"] == "unread"
assert len(merged["queue"]["entries"]) == 2
assert merged["queue"]["parked"] == 1 + got["queue"]["parked"], merged["queue"]   # the counts follow the merged entries
print("  ok   scoped peer work merged once, its queue counted; sleeping peers unread")
with patch.object(s, "remote", lambda alias, name, mode, **kw: s.NOT_HERE if alias == "sleeping-ssh" else peer):
    absent = s.read_hosts(h, "secret")
assert "sleeping" not in absent["sources"] and absent["sources"]["buildbox"]["state"] == "ok"
print("  ok   a peer holding no member clone carries none of the scope's work: no source, never unread")
# The peer's budget ends inside the caller's ssh call, so its finished facts arrive before the call is cut.
seen = []
def ssh_run(cmd, **kw):
    seen.append(cmd[-1])
    return SimpleNamespace(returncode=1, stdout="")
with patch.object(s.subprocess, "run", ssh_run):
    real_remote("buildbox-ssh", "secret", "hosts", timeout=49)
assert seen == ["python3 - secret hosts 34"], seen
# The peer's bootstrap (its registry and member reads) spends the caller's budget too: the exec'd reader gets what is left.
ticks, execs = iter([1000.0]), []
def bootstrap_clock():
    return next(ticks, 1030.0)
with patch.object(sys, "argv", ["-", "secret", "hosts", "75"]), patch.object(time, "monotonic", bootstrap_clock), \
        patch.object(os, "execv", lambda exe, args: execs.append((args[-4:], os.environ["HOSTS_SCOPE_BUDGET"]))), \
        patch.dict(os.environ):
    exec(compile(s.REMOTE, "<remote>", "exec"), {"__name__": "__main__"})
assert execs == [(["--json", "--scope", "secret", "--scope-local"], "45.0")], execs
with patch.dict(os.environ, HOSTS_SCOPE_BUDGET="39"):
    assert s.collect_seconds(True) == 39 and s.collect_seconds(False) == s.COLLECT_SECONDS
for given in ("", "0", "junk", "900"):
    with patch.dict(os.environ, HOSTS_SCOPE_BUDGET=given):
        assert s.collect_seconds(True) == s.COLLECT_SECONDS
print("  ok   a peer collects within its caller's ssh call, less the margin")
# Reject a whole malformed peer before it can overwrite the local facts or partially merge.
for field, value in (("queue", [1]), ("queue", {"entries": [1], "unreadable": False}),
                     ("logins", {}), ("logins", [1]), ("logins", [dict(peer["logins"][0], limits=[1])]), ("sources", [1]),
                     ("sources", {"buildbox": []}), ("hosts", {"buildbox": {"runs": [1]}})):
    bad = dict(peer, **{field: value})
    with patch.object(s, "remote", return_value=bad):
        kept = s.read_hosts(h, "secret")
    assert kept["hosts"] == got["hosts"] and kept["queue"]["entries"] == got["queue"]["entries"]
    assert kept["logins"] == got["logins"] and kept["sources"]["buildbox"]["state"] == "unread"
print("  ok   malformed peer queues, login lists, sources and run rows preserve all local facts")
# A single budget covers local overhead and all peers, leaving the caller time to receive the facts.
clock, calls = [0.0], []
saved_logins = h.login_rows
def local_logins(**kwargs):
    clock[0] += 10
    return saved_logins(**kwargs)
def timed_peer(alias, name, mode, timeout=90):
    calls.append((alias, timeout))
    if alias == "buildbox-ssh":
        clock[0] += 1
        return peer
    clock[0] += timeout
    return None
with patch.object(s, "time", SimpleNamespace(monotonic=lambda: clock[0])), patch.object(s, "remote", timed_peer), \
        patch.object(h, "login_rows", local_logins), patch.dict(os.environ, HOSTS_SCOPE_PEERS=(
            "skipped=skipped-ssh,late=late-ssh,hung=hung-ssh,buildbox=buildbox-ssh")):
    bounded = s.read_hosts(h, "secret")
assert clock[0] == s.COLLECT_SECONDS and clock[0] < 180
assert calls == [("buildbox-ssh", 90), ("hung-ssh", 90), ("late-ssh", 49)], calls   # by name, whatever the given order
assert bounded["hosts"][h.host_here()] == got["hosts"][h.host_here()] and "buildbox" in bounded["hosts"]
assert all(bounded["sources"][host]["state"] == "unread" for host in ("hung", "late", "skipped"))
print("  ok   the shared deadline preserves local and completed peer facts; later peers stay unread")
# The remaining budget also reaches both local commands. Membership may consume most of it.
clock, command_timeouts = [0.0], []
def slow_login(**kwargs):
    command_timeouts.append(kwargs["timeout"])
    clock[0] += min(59, kwargs["timeout"])
    return saved_logins()
def slow_queue(*args, **kwargs):
    command_timeouts.append(kwargs["timeout"])
    clock[0] += min(59, kwargs["timeout"])
    return None
def slow_membership(*args):
    def take(card):
        clock[0] += 90
        return "mine"
    return take
with patch.object(s, "time", SimpleNamespace(monotonic=lambda: clock[0])), patch.object(h, "login_rows", slow_login), \
        patch.object(h, "run_json", slow_queue), patch.object(doc, "membership", slow_membership), \
        patch.object(h, "rc_mod", return_value=SimpleNamespace(live=lambda *a: [(None, live[0])], warm=lambda r: False, parked=lambda r: False)):
    local_cut = s.read_hosts(h, "secret", local=True)
assert clock[0] == 150 and command_timeouts == [60, 1]
assert local_cut["hosts"][h.host_here()]["runs"][0]["topic"] == "ours"
assert local_cut["logins"] and local_cut["queue"]["unreadable"]
assert local_cut["sources"][h.host_here()]["state"] == "unread"
# An alarm inside a Git membership read escapes even broad Exception handlers, preserving prior rows.
real_git = s.common.git_checkout
def expired_git(path):
    if str(path) == str(P / "plain"):
        import signal
        assert 0 < signal.getitimer(signal.ITIMER_REAL)[0] <= s.COLLECT_SECONDS
        signal.getsignal(signal.SIGALRM)(signal.SIGALRM, None)
    return real_git(path)
with patch.object(s.common, "git_checkout", expired_git):
    membership_cut = s.read_hosts(h, "secret", local=True)
assert [r["topic"] for r in membership_cut["hosts"][h.host_here()]["runs"]] == ["ours"]
assert membership_cut["sources"][h.host_here()]["state"] == "unread"
print("  ok   local command budgets and an interrupted Git membership read retain completed facts")
# Peers are the hosts the scope names (yard, berths, else its repos' hosts), never the whole fleet: a builder
# login or another scope's node never hears this scope's name.
with patch.dict(os.environ):
    os.environ.pop("HOSTS_SCOPE_PEERS", None)
    (cfg / "wharf-runs").mkdir(exist_ok=True)
    (cfg / "wharf-runs/ssh").write_text("studio: studio-ssh\nqz-agent: qz-agent\nwide: wide-ssh\n")
    (cfg / "regatta/fleet-ssh").write_text("desk-codex: codex@localhost\nqz-agent: root@qz-agent\nlab: ops@lab\n")
    one = dict(reg["scopes"]["secret"], berths=["studio", "desk-codex", "lab", "gone"])
    assert s.peers("secret", one, reg) == {"studio": "studio-ssh", "desk-codex": None, "lab": "ops@lab", "gone": None}
    assert s.peers("secret", dict(reg["scopes"]["secret"], berths=[]), reg) == {}
    assert s.peers("secret", dict(reg["scopes"]["secret"], berths=[]), reg, also=("Studio",)) == {"studio": "studio-ssh"}
    hosted = json.loads(json.dumps(reg))
    hosted["repos"]["secret-app"]["hosts"] = ["Studio"]
    hosted["repos"]["plain"]["hosts"] = ["wide"]
    assert s.peers("secret", hosted["scopes"]["secret"], hosted) == {"studio": "studio-ssh"}
    calls = []
    with patch.object(s, "remote", lambda alias, name, mode, **kw: calls.append(alias)), \
            patch.object(doc, "judge", lambda *a, **kw: (s.common, reg, one, None)):
        s.read_hosts(h, "secret")
    assert sorted(calls) == ["ops@lab", "studio-ssh"], calls
    (cfg / "wharf-runs/ssh").unlink()
    (cfg / "regatta/fleet-ssh").unlink()
print("  ok   peers come from the scope's own yard, berths or repo hosts; builder logins and other nodes never")
# The peer bootstrap reads `home` as the core does: its first line, `~` expanded.
(Path(os.environ["HOME"]) / "rg").symlink_to(ROOT)
(cfg / "home").write_text("~" + "/rg\n\n")   # split: the publish gate reads a literal home path
assert real_remote("buildbox-ssh", "secret", "hosts")["scope"] == "secret"
(cfg / "home").write_text(str(ROOT))
(Path(os.environ["HOME"]) / "rg").unlink()
print("  ok   a peer whose home key starts with ~ still runs the authorized reader")
# Resolve real node and Mac yard config through sendlib for both facts and health.
node = cfg / "wharf-runs/nodes/team"
node.mkdir(parents=True)
(node / "scope").write_text("secret\n")
(node / "ssh").write_text("team-ssh\n")
original_reg = json.loads(registry.read_text())
reg["scopes"]["secret"]["yard"] = "team-agent"
registry.write_text(json.dumps(reg))
alias_calls = []
def node_peer(alias, name, mode, **kwargs):
    alias_calls.append((alias, name, mode))
    return peer if mode == "hosts" else {"state": "ok", "age_min": 2, "team": "none"}
with patch.dict(os.environ), patch.object(s, "remote", node_peer):
    os.environ.pop("HOSTS_SCOPE_PEERS", None)
    assert s.read_hosts(h, "secret")["sources"]["team-agent"]["state"] == "ok"
    assert any(line.split(":")[0] == "secret" and " document ok" in line for line in s.health())
    assert ("team-ssh", "secret", "hosts") in alias_calls and ("team-ssh", "secret", "health") in alias_calls
    # A confidential scope may use the configured shared guest whenever its berths name it (any fence),
    # never its Incus host's alias, and never when berths leave it out.
    shared = cfg / "wharf-runs/node"
    shared.mkdir()
    (shared / "name").write_text("sharebox\n")
    (shared / "ssh").write_text("incus-host\n")
    (shared / "agent-ssh").write_text("share-guest\n")
    reg["scopes"]["secret"].update(yard="sharebox-agent", fence="logins", berths=["sharebox-agent"])
    registry.write_text(json.dumps(reg))
    s.read_hosts(h, "secret")
    s.health()
    assert ("share-guest", "secret", "hosts") in alias_calls and ("share-guest", "secret", "health") in alias_calls
    reg["scopes"]["secret"]["fence"] = "hosts"
    registry.write_text(json.dumps(reg))
    assert s.peers("secret", reg["scopes"]["secret"])["sharebox-agent"] == "share-guest"
    reg["scopes"]["secret"]["berths"] = ["other-host"]
    registry.write_text(json.dumps(reg))
    assert s.peers("secret", reg["scopes"]["secret"])["sharebox-agent"] is None
    unresolved = s.read_hosts(h, "secret")
    assert unresolved["sources"]["sharebox-agent"]["state"] == "unread"
    assert unresolved["sources"][h.host_here()]["state"] == "ok"
    assert unresolved["hosts"][h.host_here()] == got["hosts"][h.host_here()]
    assert not any(alias == "incus-host" for alias, _, _ in alias_calls)
    # A confidential scope whose yard is a Mac in its berths resolves through wharf-runs/ssh too.
    (cfg / "wharf-runs/ssh").write_text("studio:studio-ssh\n")
    reg["scopes"]["secret"].update(yard="studio", berths=["studio"])
    registry.write_text(json.dumps(reg))
    assert s.peers("secret", reg["scopes"]["secret"])["studio"] == "studio-ssh"
    (cfg / "wharf-runs/ssh").unlink()
    for p in shared.iterdir():
        p.unlink()
    shared.rmdir()
(node / "scope").unlink()
(node / "ssh").unlink()
node.rmdir()
reg = original_reg
registry.write_text(json.dumps(reg))
print("  ok   scoped facts and health use named-node, authorized shared-guest and berthed Mac yard aliases")
peer["sources"] = {"buildbox": {"state": "unread", "at": 123}}
assert s.read_hosts(h, "secret")["sources"]["buildbox"]["state"] == "unread"
print("  ok   a peer's failed login read remains unread after merging its healthy runs and queue")
saved_logins = h.login_rows
h.login_rows = lambda **kwargs: None
blind_login = s.read_hosts(h, "secret", local=True)
assert blind_login["sources"][h.host_here()]["state"] == "unread"
assert blind_login["hosts"][h.host_here()]["runs"] and not blind_login["queue"]["unreadable"]
assert blind_login["logins"] == []
h.login_rows = saved_logins
# Validate login rows before sanitization can turn malformed limits into an empty object.
for answer in ([{}], [{"label": ""}], [{"label": 1}],
               [{"label": "acct-work", "limits": ["invalid"]}],
               [{"label": "acct-work", "limits": "invalid"}]):
    with patch.object(h, "run_json", return_value=answer):
        assert real_login_rows(unread=True) is None
    with patch.object(h, "login_rows", side_effect=lambda **kw: real_login_rows(**kw)), \
            patch.object(h, "run_json", side_effect=lambda cmd, *a, **kw: answer if cmd == "account" else {"entries": entries}):
        invalid_login = s.read_hosts(h, "secret", local=True)
    assert invalid_login["sources"][h.host_here()]["state"] == "unread" and invalid_login["logins"] == []
print("  ok   missing login labels and malformed supplied limits are unread before sanitization")
# account's own "no reading" (a parked or never-probed login's null limits) is no malformed answer
nulls = [{"label": "acct-work", "limits": {"seven_day": 13}}, {"label": "acct-parked", "limits": None}, {"label": "acct-new"}]
with patch.object(h, "run_json", return_value=nulls):
    assert [r["label"] for r in real_login_rows(unread=True)] == ["acct-work", "acct-parked", "acct-new"]
with patch.object(h, "login_rows", side_effect=lambda **kw: real_login_rows(**kw)), \
        patch.object(h, "run_json", side_effect=lambda cmd, *a, **kw: nulls if cmd == "account" else {"entries": entries}):
    null_read = s.read_hosts(h, "secret", local=True)
assert null_read["sources"][h.host_here()]["state"] == "ok" and [r["label"] for r in null_read["logins"]] == ["acct-work"]
print("  ok   another login's null limits keep the scope's own login windows and a readable source")
# Another scope's broken queue store says nothing about this scope's; its own, the fleet's or an unnamed one does.
mark = s.common.scope_marker("secret").split(":")[1]
for bad, want in (([{"store": "scope=" + s.common.scope_marker("other").split(":")[1]}, {"store": "local=other"}], False),
                  ([{"store": "scope=" + mark}], True), ([{"store": "local=secret"}], True), ([{"store": "fleet"}], True),
                  ([{"store": "*"}], True), ([{"store": "scope=*"}], True), ([], True), (None, True), ([1], True)):
    answer = {"entries": entries, "unreadable": True}
    if bad is not None:
        answer["bad_stores"] = bad
    with patch.object(h, "run_json", side_effect=lambda cmd, *a, **kw: answer):
        q = s.read_hosts(h, "secret", local=True)
    assert q["queue"]["unreadable"] is want, (bad, q["queue"]["unreadable"])
    assert q["queue"]["entries"]
print("  ok   only this scope's, the fleet's or an unnamed broken queue store makes its queue unread")
# Cover the actual source reader too: an unavailable account command is not a verified empty list.
(T / "account.py").write_text("raise SystemExit(1)\n")
r = subprocess.run([sys.executable, str(ROOT / "modules/lighthouse/bin/hosts"), "--json", "--scope", "secret", "--scope-local"],
                   capture_output=True, text=True, env=cli_env)
assert r.returncode == 0, r.stderr
cli = json.loads(r.stdout)
assert cli["sources"][cli["here"]]["state"] == "unread" and cli["logins"] == []
assert cli["hosts"][cli["here"]]["runs"] and not cli["queue"]["unreadable"]
print("  ok   failed login reads stay unread while the scope's healthy runs and queue remain visible")
h.rc_mod = lambda: None
h.run_json = lambda *args, **kw: None
blind = s.read_hosts(h, "secret", local=True)
assert blind["hosts"][h.host_here()]["runs"] is None and blind["queue"]["unreadable"]
h.run_json = lambda *args, **kw: {"error": "no queue answer"}
assert s.read_hosts(h, "secret", local=True)["queue"]["unreadable"]
print("  ok   absent run and queue readers are unread, never empty")
# Header and engine integration use precisely the scoped response, not the public redacted reader.
import helm_render as hr  # noqa: E402
original = doc.scoped_hosts
doc.scoped_hosts = lambda name: got
hr.overview_state = lambda **kw: {"header": {}}
c, snap, sc, folder = doc.judge("secret")
reg = snap
state, engine, _ = doc.build("secret", c, snap, sc)
assert state["header"]["login"] == {"label": "acct-work", "week": 13, "five_hour": 7, "sampled": 100}
assert engine["hosts"] == got and engine["sources"]["hosts"]["state"] == "ok"
doc.scoped_hosts = lambda name: unresolved
_, unread_engine, _ = doc.build("secret", c, snap, sc)
assert unread_engine["sources"]["hosts"]["state"] == "unread"
doc.scoped_hosts = lambda name: blind_login
_, unread_engine, _ = doc.build("secret", c, snap, sc)
assert unread_engine["sources"]["hosts"]["state"] == "unread"
assert unread_engine["hosts"] == blind_login
doc.scoped_hosts = lambda name: merged
_, unread_engine, _ = doc.build("secret", c, snap, sc)
assert unread_engine["sources"]["hosts"]["state"] == "unread"
two_hosts = json.loads(json.dumps(got))
two_hosts["logins"].append(dict(two_hosts["logins"][0], host="peer-host", limits={"seven_day": 95, "five_hour": 90}))
doc.scoped_hosts = lambda name: two_hosts
no_pin = dict(sc, yard=got["here"])
no_pin.pop("login")
header = {"header": {"login": {"label": None}}}
doc.scope_engine("secret", no_pin, header, time.time())
assert header["header"]["login"]["week"] == 13
header = {"header": {"login": {"label": None}}}
doc.scope_engine("secret", dict(no_pin, yard=got["here"].upper()), header, time.time())
assert header["header"]["login"]["week"] == 13, header   # a registry's mixed-case yard still finds its lower-case row
# the scope names its login: another login's lone row (one of the scope's runs used it) never stands in for it
header = {"header": {"login": {"label": "acct-work"}}}
other_only = dict(got, logins=[dict(got["logins"][0], label="acct-other", limits={"seven_day": 91, "five_hour": 40})])
doc.scoped_hosts = lambda name: other_only
doc.scope_engine("secret", dict(sc, yard="sleeping-yard"), header, time.time())
assert header["header"]["login"]["label"] == "acct-work" and header["header"]["login"]["week"] is None, header
doc.scoped_hosts = original
print("  ok   scope engine and header carry the authorized runs and windows, attributed to the writer's host")
# Health never opens the document: invalid JSON still ages by metadata.
folder.mkdir(exist_ok=True)   # the document's own readers above may have made it (its day/ folder)
(folder / "state.json").write_text("private document: never parse me")
now = time.time()
os.utime(folder / "state.json", (now - 1801, now - 1801))
assert s.health_one("secret", sc, at=now, reg=reg)["state"] == "stale"
os.utime(folder / "state.json", (now, now))
assert s.health_one("secret", sc, at=now, reg=reg)["state"] == "ok"
(folder / "team.json").write_text(json.dumps({"space": "page-a", "team": "team-a"}))
assert s.health_one("secret", sc, at=now, reg=reg)["team"] == "orphan"
sc["sheep"] = {"publish": "pages", "team": "team-a"}
assert s.health_one("secret", sc, at=now, reg=reg)["team"] == "ok"
# repo-sheep-team S1: health_one uses explicit scope mode so a repo_teams override keeps scope default ok,
# while scope-wide faults (unknown field, malformed map), status-only and legacy core with map fail closed
sc["sheep"] = {"publish": "pages", "team": "team-a", "repo_teams": {"secret-notes": "team-repo"}}
assert s.common.scope_sheep(str(P / "secret-notes"), reg=reg) is None
assert s.common.scope_sheep(str(P / "secret-notes"), reg=reg, mode="document") == {
    "publish": "pages", "team": "team-repo", "repo_team": True}
assert s.health_one("secret", sc, at=now, reg=reg)["team"] == "ok"
sc["sheep"] = {"publish": "pages", "team": "team-a", "repo_teams": "broken"}
assert s.health_one("secret", sc, at=now, reg=reg)["team"] == "orphan"
sc["sheep"] = {"publish": "pages", "team": "team-a", "repo_team": {"secret-notes": "team-repo"}}
assert s.health_one("secret", sc, at=now, reg=reg)["team"] == "orphan"
_orig_ss = s.common.scope_sheep
s.common.scope_sheep = lambda p, reg=None: _orig_ss(p, reg=reg)
try:
    sc["sheep"] = {"publish": "pages", "team": "team-a", "repo_teams": {"secret-notes": "team-repo"}}
    assert s.health_one("secret", sc, at=now, reg=reg)["team"] == "orphan"
    sc["sheep"] = {"publish": "pages", "team": "team-a"}
    assert s.health_one("secret", sc, at=now, reg=reg)["team"] == "ok"
finally:
    s.common.scope_sheep = _orig_ss
sc["sheep"] = {"publish": "status", "team": "team-a", "repo_teams": {"secret-notes": "team-repo"}}
assert s.health_one("secret", sc, at=now, reg=reg)["team"] == "orphan"
sc["sheep"] = {"publish": "pages", "team": "team-b"}
assert s.health_one("secret", sc, at=now, reg=reg)["team"] == "orphan"
sc.pop("sheep")
os.environ["HOSTS_SCOPE_PEERS"] = ""
s.common.primary_laptop = lambda: s.common.host_name()
lines = s.health()
assert {line.split(":")[0] for line in lines} == {"secret", "other"}, lines
assert all(str(T) not in line and s.common.SCOPE_MARK not in line for line in lines), lines
assert any("left without" in line for line in lines)
s.common.primary_laptop = lambda: "buildbox"
os.environ["HOSTS_SCOPE_PEERS"] = "buildbox=buildbox-ssh"
s.remote = lambda alias, name, mode, **kwargs: {"state": "ok", "age_min": 2, "team": "none"}
assert all("document ok (2 min old)" in line for line in s.health())
print("  ok   health reads a scope with no yard on the configured primary laptop")
guard, marks = cfg / "regatta/guarded", {n: s.common.scope_marker(n) for n in ("secret", "other")}
guard.write_text("secret\n")
want_health = sorted(f"{n}: document ok (2 min old)" for n in ("secret", "other"))
assert sorted(s.health()) == want_health
reg["scopes"]["acme:legal"] = {"confidential": True, "repos": ["plain"], "yard": 7}
reg["scopes"]["stale"] = {"confidential": True, "repos": ["plain"]}
registry.write_text(json.dumps(reg))
hl = s.health()
assert "acme:legal: document unread; its yard does not read" in hl and "stale: document ok (2 min old)" in hl, hl
del reg["scopes"]["acme:legal"]
del reg["scopes"]["stale"]
registry.write_text(json.dumps(reg))
guard.unlink()
guard.mkdir()   # the list lost after the core loaded: labels still print directly (names-open S19)
assert sorted(s.health()) == want_health
guard.rmdir()
guard.write_text("")
assert s.health_one("secret", sc, reg=reg)["marker"] == marks["secret"]
print("  ok   health prints scope labels directly even when guard-listed or guard lost, keeping health_one's marker")
(folder / "state.json").unlink()
assert s.health_one("secret", sc, reg=reg)["state"] == "unread"
registry.write_text("{")
assert s.health() == ["scope console: registry unreadable"]
registry.unlink()
assert s.health() == ["scope console: registry unreadable"], "a configured registry that is missing"
del os.environ["CLAUDE_REPOS_JSON"]
assert s.health() == [], "no registry and no overlay: nothing to say"
print("  ok   fresh, stale, missing document; lost, status-only or changed Team block; health by scope name and torn registry")
