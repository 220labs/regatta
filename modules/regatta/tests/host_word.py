#!/usr/bin/env python3
"""The core's host word (scope-host-names): what a branch, an attribution line and a commit of a repo may call this host.

    python3 -I host_word.py rule <core's hooks dir>     the rule's cases, every name made up; prints ok
    python3 -I host_word.py roads <checkout>            each line that names a branch by this host's real name

`roads` is the wall behind the rule: a module line that puts host_name() (or a module's own reader of it) into a
`claude/<host>/` name, or in the commit lines the seed roads write, has gone round host_word(). Stdlib, 3.9.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock


def scratch(top, *names):
    """Repos NAMES under the scratch projects folder TOP, each with one commit."""
    for n in names:
        subprocess.run(["git", "init", "-q", "-b", "main", str(top / n)], check=True)
        subprocess.run(["git", "-C", str(top / n), "-c", "user.name=t", "-c", "user.email=t", "commit", "-q",
                        "--allow-empty", "-m", "init"], check=True)


def rule(hooks):
    tmp = Path(os.path.realpath(tempfile.mkdtemp()))
    try:
        projects, cfg = tmp / "projects", tmp / "config"
        (cfg / "regatta").mkdir(parents=True)
        (cfg / "regatta" / "projects").write_text("%s\n" % projects)
        (tmp / "gitconfig").write_text("[user]\n\tname = Robin\n\temail = robin\n")
        for k in [k for k in os.environ if k.startswith("GIT_")]:
            del os.environ[k]
        os.environ.update(HOME=str(tmp), REGATTA_CONFIG=str(cfg), GIT_CONFIG_NOSYSTEM="1",
                          GIT_CONFIG_GLOBAL=str(tmp / "gitconfig"), CLAUDE_REPOS_JSON=str(tmp / "repos.json"))
        scratch(projects, "open", "secret", "other")
        sys.path.insert(0, hooks)
        import common
        cases(common, projects, tmp)
    finally:
        subprocess.run(["rm", "-rf", str(tmp)], check=True)
    print("ok")


def cases(common, projects, tmp):
    reg = tmp / "repos.json"

    def scopes(*names, **more):
        body = {n: {"confidential": True, "repos": []} for n in names}
        body.update(more)
        reg.write_text(json.dumps({"repos": {"open": {}, "secret": {}, "other": {}}, "scopes": body}))

    op, sec = projects / "open", projects / "secret"
    # the word: edges, case, two scopes, a stand-in that is itself a scope's name, ordinary hosts
    for names, host, want in (
        (("acme",), "acme-agent", "node"), (("acme",), "Acme", "node"), (("acme",), "x-acme-2", "node"),
        (("acme",), "acmeish", "acmeish"), (("acme",), "studio", "studio"), ((), "acme-agent", "acme-agent"),
        (("acme", "zeta"), "zeta-agent", "node"), (("acme", "node"), "acme-agent", "host"),
        (("acme", "Node", "host", "invalid"), "acme-agent", "node1"),
        (("acme", "node", "host", "node1"), "acme-agent", "node2"),
        (("node",), "node-agent", "host"), (("host",), "host", "node"),
        (("a_b",), "a-b-agent", "node"),   # a host's name folds what a scope's may hold
    ):
        scopes(*names)
        got = common.host_word(op, host)
        assert got == want, (names, host, got, want)
        assert got == host or not common.names_scope(got, names), got
    # a scope's own repo, a worktree of it too, keeps the host's name; one of another confidential scope as well
    scopes("acme", acme={"confidential": True, "repos": ["secret"]})
    assert common.host_word(sec, "acme-agent") == "acme-agent"
    subprocess.run(["git", "-C", str(sec), "worktree", "add", "-q", str(sec / ".claude" / "worktrees" / "w"), "-b", "w"], check=True)
    assert common.host_word(sec / ".claude" / "worktrees" / "w", "acme-agent") == "acme-agent"
    assert common.host_words(op, "acme-agent") == {"acme-agent", "node"} and common.host_words(op, "studio") == {"studio"}
    # a branch of a topic every host uses: the stand-in with a mark of its host, the same each time and no other host's
    own = common.own_word(op, "acme-agent")
    assert re.fullmatch(r"node-x[0-9a-f]{8}", own) and own == common.own_word(op, "Acme-Agent") != common.own_word(op, "x-acme-2"), own
    assert common.own_word(op, "studio") == "studio" and common.own_word(sec, "acme-agent") == "acme-agent"
    # whose branch a stand-in may be: every host the bare word is for, the one host of a marked word, a host itself so named
    fleet = ["studio", "acme-agent", "x-acme-2", "node", "acme-agent"]
    assert common.standin_hosts(op, "node", fleet) == ["acme-agent", "x-acme-2", "node"]
    assert common.standin_hosts(op, own, fleet) == ["acme-agent"] and common.standin_hosts(op, "host", fleet) == []
    rows = ["studio-gpt", "acme-agent-gpt", "acme-agent"]
    assert common.standin_hosts(op, "node", rows) == ["acme-agent"], "a builder's row is its machine"
    marked = common.own_word(op, "acme-agent-gpt")
    assert marked != own and common.standin_hosts(op, marked, rows) == ["acme-agent-gpt"], "a builder's own mark: the row itself"
    assert common.standin_hosts(op, own, rows) == ["acme-agent"] == common.standin_hosts(op, own, rows[:2]), "its machine's: the machine"
    assert common.standin_hosts(op, marked, rows[2:]) == [] and common.standin_hosts(op, "studio", rows) == ["studio"]
    assert common.may_stand_in(op, "node") and common.may_stand_in(op, own) and not common.may_stand_in(op, "studio")
    assert not common.may_stand_in(sec, "node"), "in the scope's own repo it is a machine's own name"
    assert common.standin_hosts(sec, "node", fleet) == ["node"], "in the scope's own repo no host has a stand-in"
    assert all(map(common.is_standin, (own, "node", "node12", "host")))
    assert not any(map(common.is_standin, ("node-a", "node-12345678", "studio", "", None)))
    # an open clone inside the scope's folder is still open: what is pushed goes to its own origin
    subprocess.run(["git", "clone", "-q", str(op), str(sec / "copy")], check=True, stderr=subprocess.DEVNULL)
    assert common.host_word(sec / "copy", "acme-agent") == "node"
    # an open scope's name is no secret
    scopes(acme={"repos": ["open"]})
    assert common.host_word(op, "acme-agent") == "acme-agent"

    # the identity: judged as git would write it, name and address, whatever the host is called
    scopes("acme", acme={"confidential": True, "repos": ["secret"]})
    standin = {"GIT_AUTHOR_NAME": "node", "GIT_COMMITTER_NAME": "node",
               "GIT_AUTHOR_EMAIL": "node" + "@node", "GIT_COMMITTER_EMAIL": "node" + "@node"}
    assert common.commit_identity(op) == {}
    for key, value in (("GIT_AUTHOR_EMAIL", "t" + "@acme-agent.tail.test"), ("GIT_COMMITTER_EMAIL", "Acme" + "@x.test"),
                       ("GIT_AUTHOR_NAME", "acme node")):
        os.environ[key] = value
        assert common.commit_identity(op) == standin, (key, common.commit_identity(op))
        assert common.commit_identity(sec) == {}, "work inside the scope stays attributable"
        del os.environ[key]
    subprocess.run(["git", "-C", str(op), "config", "user.email", "t" + "@acme-agent.tail.test"], check=True)
    assert common.commit_identity(op) == standin, "the repo's own setting"
    os.environ["GIT_DIR"] = str(sec / ".git")   # a hook's own repo never answers for the one asked about
    assert common.commit_identity(op) == standin
    del os.environ["GIT_DIR"]

    # a run begun in an open repo wears the stand-in: its commit in the scope's own repo drops it, one here keeps it
    subprocess.run(["git", "-C", str(op), "config", "--unset", "user.email"], check=True)
    os.environ.update(standin)
    assert not set(standin) & set(common.commit_env(sec)) and standin.items() <= common.commit_env(op).items()
    # a caller that only adds what commit_identity gives puts it off too: git's own names, a name of several words whole
    for key, value in (("user.name", "acme yard agent"), ("user.email", "t" + "@acme-agent.tail.test")):
        subprocess.run(["git", "-C", str(sec), "config", key, value], check=True)
    got = common.commit_identity(sec)
    assert got == {"GIT_AUTHOR_NAME": "acme yard agent", "GIT_COMMITTER_NAME": "acme yard agent",
                   "GIT_AUTHOR_EMAIL": "t" + "@acme-agent.tail.test", "GIT_COMMITTER_EMAIL": "t" + "@acme-agent.tail.test"}, got
    assert common.commit_names(sec, "tool") == got and common.commit_identity(op) == {}
    # git has no identity there: the added settings leave the stand-in on, so the work is saved; the whole environment refuses
    with mock.patch.object(common, "_git_out", lambda *a, **k: None):
        assert common.commit_identity(sec) == {} and not set(standin) & set(common.commit_env(sec))
    os.environ["GIT_COMMITTER_NAME"] = "t"
    assert common.commit_env(sec) == dict(os.environ), "names of the caller's own are not a stand-in's"
    for key in standin:
        del os.environ[key]
    # a fallback taken while the registry did not read is put off once it does, in the scope's own repo and in an open one
    for word in common.COMMIT_FALLBACKS:
        os.environ.update(common.standin_identity(word))
        assert common.commit_identity(sec) == got, word
        assert common.commit_env(sec).get("GIT_AUTHOR_NAME") is None, word
        assert common.commit_identity(op)["GIT_AUTHOR_NAME"] != word != common.commit_env(op)["GIT_AUTHOR_NAME"], word
    for key in standin:
        del os.environ[key]
    text = (Path(common.__file__).parents[2] / "wharf-runs" / "bin" / "dispatch")
    if text.is_file():
        line = next(ln for ln in text.read_text(encoding="utf-8").splitlines() if ln.startswith("  host | node |"))
        assert set(common.COMMIT_FALLBACKS) <= {w.strip() for w in line.rstrip(")").split("|")}, "dispatch's case: " + line
    assert own.endswith("-" + common.own_mark("acme-agent"))

    # a confidential scope listing an absolute path through a symlink loop: host_word, own_word and commit_env still answer
    # before Python 3.13 (where repo_key raises on it) as since
    loop_a, loop_b = tmp / "loop-a", tmp / "loop-b"
    loop_a.symlink_to(loop_b)
    loop_b.symlink_to(loop_a)
    try:
        loop_a.resolve(strict=True)
    except (OSError, RuntimeError):
        pass
    else:
        raise AssertionError("fixture is not a symlink loop")
    loop_repo = str(loop_a / "r")
    scopes("acme", acme={"confidential": True, "repos": [loop_repo, "secret"]})
    assert common.host_word(op, "acme-agent") == "node" and common.own_word(op, "acme-agent") == own
    assert common.own_word(op, "studio") == "studio" and common.own_word(sec, "acme-agent") == "acme-agent"
    assert common.commit_identity(op) == {} and common.commit_env(op) == dict(os.environ)
    # a fence judges such an entry itself: before 3.13 it refuses, as it did
    if sys.version_info < (3, 13):
        for ask in (lambda: common.repo_key(loop_repo), lambda: common.scope_of_repo(op, reg=json.loads(reg.read_text()))):
            try:
                got = ask()
            except RuntimeError:
                pass
            else:
                raise AssertionError("a looped entry was judged: %r" % (got,))
        assert "does not walk" in str(common.vendor_refusal(str(op), "codex")), common.vendor_refusal(str(op), "codex")
    # a glob is matched by its text: no lookup under a share that may not answer
    real_stat, seen = os.stat, []
    with mock.patch.object(os, "stat", side_effect=lambda p, *a, **k: (seen.append(str(p)), real_stat(p, *a, **k))[1]):
        assert not common._looped("/net-share/x/*") and not common._looped("open") and common._looped(loop_repo)
    assert seen == [loop_repo], seen

    # an entry no call can judge, or a registry nested too deep: HostWordError, whose words name no entry, never a crash
    shut = tmp / "shut"
    shut.mkdir()
    shut.chmod(0)

    def told(ask):   # the word, or None where HostWordError says it cannot be told; anything else is a crash
        try:
            return ask(op, "studio")
        except common.HostWordError as e:
            assert "scope registry" in str(e) and str(shut) not in str(e) and "/srv" not in str(e), str(e)
            return None

    asks = (common.own_word, common.host_word)
    try:
        scopes("acme", acme={"confidential": True, "repos": [str(shut / "r" / "s"), "secret"]})
        # a newer Python answers for a folder it may not search, an older one raises: the word or None, never a crash
        assert all(told(ask) in ("studio", None) for ask in asks)
    finally:
        shut.chmod(0o700)
    scopes("acme", acme={"confidential": True, "repos": ["/srv/a\0b", "secret"]})
    assert [told(ask) for ask in asks] == [None, None]
    scopes("acme", acme={"confidential": True, "repos": ["secret"]})
    for where, err in (("scope_resolver", PermissionError(13, "no", str(shut))), ("read_registry", RecursionError("deep"))):
        with mock.patch.object(common, where, side_effect=err):
            assert [told(ask) for ask in asks] == [None, None], where

    # a registry that does not read: no word, no identity; none at all: today's
    for torn in ('{"scopes":', '{"scopes": {"acme": {"confidential": true, "repos": 5}}}'):
        reg.write_text(torn)
        for ask in (lambda: common.host_word(op, "studio"), lambda: common.own_word(op, "studio"), lambda: common.commit_identity(op),
                    lambda: common.standin_hosts(op, "node", ["studio"]),
                    lambda: common.may_stand_in(op, "node")):
            try:
                ask()
            except common.HostWordError:
                continue
            raise AssertionError("a torn registry gave a word")
        assert common.host_words(op, "studio") == {"studio"}
        assert common.commit_names(op, "tool")["GIT_COMMITTER_EMAIL"] == "tool" + "@tool"
    # a run that keeps the answer asks again: a registry caught mid-write names no commit of it
    with mock.patch.object(common.time, "sleep", lambda s: reg.write_text('{"scopes": {}}')):
        assert common.commit_names(op, "tool", wait=6) == {}
    reg.unlink()
    assert common.host_word(op, "acme-agent") == "acme-agent" and common.commit_identity(op) == {}

    # the words run out only where the caller refuses each one; its reason is told
    try:
        common.neutral_word({"acme"}, lambda w: "said no to " + w)
    except common.HostWordError as e:
        assert "said no to node2" in str(e), e
    else:
        raise AssertionError("every stand-in was refused, and one was given")


# host_name() and what the modules call it: a module's own host(), a class's here, orca's ctx.machine, core_host's old form
REAL = r"(?:common|core|c)\.host_name\(\)|helmlib\.host\(\)|\bap\.here\b|\bself\.here\b|\bctx\.machine\b|(?<![\w.])host_name\(\)|socket\.gethostname"
NAMED = re.compile(r"""claude/(?:%%s|\{)[^#]*(?:%s)|claude/\{(?:%s)|(?:Seeded|Briefed|Restamped)-By:[^#]*(?:%s)|\bon \{(?:%s)\}\"$"""
                   % (REAL, REAL, REAL, REAL))


def roads(checkout):
    for f in sorted((Path(checkout) / "modules").glob("*/*/**/*")):
        if not f.is_file() or f.is_symlink() or {"tests", "bench", "node_modules"} & set(f.relative_to(checkout).parts):
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if NAMED.search(line):
                print("%s:%d: a branch or an attribution line by the host's real name (common.host_word)"
                      % (f.relative_to(checkout), n))


if __name__ == "__main__":
    {"rule": rule, "roads": roads}[sys.argv[1]](sys.argv[2])
