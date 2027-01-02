#!/usr/bin/env bash
# `ask apply` row by row (answer-road-redo S1): the shapes of an answer that take, each row's outcome with --json, and a
# bad row that stops no other. Local scratch repositories only, each case its own, so the cases run side by side.
set -u
B="$(cd "$(dirname "$0")/../bin" && pwd)"
# checked before it is resolved: `cd ""` stays put, and the trap would then remove the caller's own folder
T=$(mktemp -d) && [ -n "$T" ] && T=$(cd "$T" && pwd -P) && [ -n "$T" ] || { echo "FAIL: no temp folder"; exit 2; }
trap 'rm -rf "$T"' EXIT
. "$B/../tests/config_fixture.sh"; fixture_config "$T/config"
set -e
export HOME="$T/fin" PYTHONDONTWRITEBYTECODE=1 GIT_CONFIG_GLOBAL="$T/gitconfig"
mkdir -p "$HOME" "$(cfg_own helm)"; echo o/logbook > "$(cfg_own helm/logbook-repo)"
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$GIT_CONFIG_GLOBAL"
python3 - "$B" "$T" <<'PY'
import concurrent.futures
import fcntl
import importlib.machinery
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path

b, root = map(Path, sys.argv[1:])
ask = importlib.machinery.SourceFileLoader("ask_rows", str(b / "ask")).load_module()
k = ask.memo()
env = {key: os.environ[key] for key in ("HOME", "REGATTA_CONFIG", "GIT_CONFIG_GLOBAL")}
env.update(PATH="/usr/bin:/bin", PYTHONDONTWRITEBYTECODE="1")
branch, S = "claude/test/rows", "docs/s.md"
OWN = "Relayed from Sam (Sam, chat, 2026-12-22): "
SKIP = "Relayed from sk (skipper, 2026-12-22): "
PROSE = "Prose below the list with no heading.\n"
qstub = root / "queue-stub.py"
# the store: its words, whether apply.lock is free while it is asked, and the answers kept aside by then
qstub.write_text("""import fcntl, os, sys
if sys.argv[2] == "get":
    sys.exit(print(os.environ.get("STUB_ROWS", "[]")))
gd = os.path.join(os.getcwd(), ".git", "claude")
aside = os.path.join(gd, "answers-dropped.jsonl")
open(os.environ["STUB_CALLS"], "a").write(" ".join(sys.argv[1:]) + "\\n")
fcntl.flock(open(os.path.join(gd, "apply.lock"), "a"), fcntl.LOCK_EX | fcntl.LOCK_NB)
open(os.environ["STUB_CALLS"] + ".aside", "w").write(str(len(open(aside).readlines()) if os.path.exists(aside) else 0))
sys.exit(int(os.environ.get("STUB_RC", "0")))
""")
gstub = root / "gh"
gstub.write_text("""#!%s
import json, os, sys
body = json.load(sys.stdin)
open(os.environ["STUB_CALLS"] + ".gh", "a").write(" ".join(sys.argv[2:5]) + " " + json.dumps(body) + "\\n")
if os.environ.get("STUB_GH_DOWN"):
    sys.exit("no route")
print(json.dumps({"number": 7} if sys.argv[3] == "POST" else []))
""" % sys.executable)
gstub.chmod(0o755)
# a confidential scope whose entry is no registered repo: helmlib.guarded() alone reads such a repo as open
cfg = Path(env["REGATTA_CONFIG"])
(cfg / "wharf").mkdir(exist_ok=True)
(cfg / "wharf/repos.json").write_text(json.dumps({"repos": {}, "scopes": {"sealed": {"confidential": True, "repos": ["qzsealed-*"]}}}))


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True,
                          timeout=60).stdout.strip()


def item(did, answer="", rev="yes"):
    return ("- **%s — x?**\n  - A — a\n  - B — b\n\n  Reversible: %s\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n%s\n"
            % (did, rev, answer))


def fresh(name, *items, tail="## End\n", **docs):
    repo = root / name
    subprocess.run(["git", "init", "-q", "-b", branch, str(repo)], check=True, capture_output=True, timeout=60)
    (repo / "docs").mkdir()
    (repo / S).write_text("# D\n\n" + "\n".join(items) + "\n" + tail)
    (repo / "other.txt").write_text("x\n")
    for doc, text in docs.items():
        (repo / "docs" / (doc + ".md")).write_text(text)
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "the list")
    return repo


def box(repo, did):
    return next(i for i in k.parse((repo / S).read_text())[1] if i["id"] == did)


def pend(repo, did, line, key=None, rel=S, **more):
    ask.add_pending(repo, rel, did, line, "Sam", k=key, **more)


def rows_of(repo, *args, rc=0, **more):
    """`ask apply --json`'s rows by item (stdout must be JSON lines alone), its stderr, and its calls to the store."""
    calls = root / (repo.name + ".calls")
    calls.write_text("")
    r = subprocess.run([sys.executable, "-B", str(b / "ask"), "apply", "--json", *args], cwd=repo, capture_output=True,
                       text=True, timeout=120, env=dict(env, ASK_DISPATCH_QUEUE=str(qstub), ASK_GH_API=str(gstub), STUB_CALLS=str(calls), **more))
    assert r.returncode == rc, (r.returncode, r.stdout, r.stderr)
    return {x["item"]: x for x in map(json.loads, r.stdout.splitlines())}, r.stderr, calls.read_text()


def posted(repo):
    """The logbook issues opened for REPO's rows, as their bodies' text."""
    gh = root / (repo.name + ".calls.gh")
    return [x for x in gh.read_text().splitlines() if x.startswith("--method POST")] if gh.exists() else []


def shape(name, words):
    def case():
        repo = fresh("shape-" + name.split()[-1], item("D1"), item("D2"))
        pend(repo, "D1", OWN + words)
        rows, err, _ = rows_of(repo)
        assert rows["D1"]["status"] == "applied" and rows["D1"]["commit"] == git(repo, "rev-parse", "HEAD"), (rows, err)
        assert box(repo, "D1")["answer"].splitlines()[0] == " ".join((OWN + words).split()), box(repo, "D1")
        assert not box(repo, "D2")["answer"] and git(repo, "status", "--porcelain") == ""
    return "an answer with %s in it takes, folded to one line" % name, case


def lines_kept():
    repo = fresh("lines", item("D1"), "- **D2 — old shape?**\n  - A — a\n\n  ➤ Answer:\n")
    pend(repo, "D1", OWN + "B \n\na second paragraph")
    pend(repo, "D2", OWN + "A,\nas  said")
    rows, err, _ = rows_of(repo)
    assert [rows[d]["status"] for d in ("D1", "D2")] == ["applied"] * 2, (rows, err)
    assert box(repo, "D1")["answer"].splitlines()[:3] == [OWN + "B", "", "a second paragraph"], box(repo, "D1")
    assert box(repo, "D2")["answer"] == OWN + "A, as said", box(repo, "D2")


def reply_quote():
    # keel's parser is as it was: a quote under an empty box is a session's reply, never the owner's answer
    for name, reply in (("plain", "I would take B here."), ("reopened", "**Reopened.** I would take B here.")):
        repo = fresh("reply-" + name, item("D1", "\n  > %s\n" % reply, rev="no"))
        it, m, text = ask.item_of(repo / S, "D1")
        assert it["answer"] == "" and not m.item_pick(it), (m.item_pick(it), it)
        if name == "reopened":
            assert ask.item_open(m, repo, S, text, it), it
            pend(repo, "D1", SKIP + "B", "key-1")
            rows, err, _ = rows_of(repo)
            assert rows["D1"]["status"] == "dropped" and box(repo, "D1")["answer"] == "", (rows, err)
            pend(repo, "D1", OWN + "A")
            rows, err, _ = rows_of(repo)
            assert rows["D1"]["status"] == "applied" and "> " + reply in (repo / S).read_text(), (rows, err)


def one_bad():
    bad = "# B\n\n" + item("D7") + "\n" + PROSE
    repo = fresh("one-bad", item("D1"), item("D2"), item("D3", rev="no"), bad=bad)
    (repo / "other.txt").write_text("the caller's staged edit\n")
    git(repo, "add", "other.txt")
    pend(repo, "D7", OWN + "PRIVATEWORDS", "key-7", rel="docs/bad.md")
    pend(repo, "D1", OWN + "see ➤ Answer: above", "key-1")
    pend(repo, "D3", SKIP + "A", "key-3")
    pend(repo, "D4", OWN + "A", "key-4", rel="docs/gone.md")
    pend(repo, "D2", OWN + "B", "key-2")
    rows, err, calls = rows_of(repo)
    assert {d: (r["status"], r["store"]) for d, r in rows.items()} == {
        "D7": ("dropped", "dropped"), "D1": ("dropped", "dropped"), "D3": ("dropped", "dropped"),
        "D4": ("may_pass_next_time", "kept"), "D2": ("applied", "kept")}, (rows, err)
    assert calls == "answers drop --repo %s --branch %s --key key-3 --key key-7 --key key-1\n" % (repo, branch), calls
    assert (repo / "docs/bad.md").read_text() == bad and not box(repo, "D1")["answer"], err
    assert git(repo, "show", "--name-only", "--format=", "HEAD") == S, "the staged file went into the commit"
    assert git(repo, "diff", "--cached", "--name-only") == "other.txt" and git(repo, "diff", "--name-only") == ""
    assert "PRIVATEWORDS" not in json.dumps(rows) and rows["D2"]["k"] == "key-2", rows
    lost = [json.loads(x) for x in (repo / ".git/claude/answers-dropped.jsonl").read_text().splitlines()]
    assert [x["item"] for x in lost] == ["D7", "D1"] and "PRIVATEWORDS" in lost[0]["line"], lost
    assert (root / (repo.name + ".calls.aside")).read_text() == "2", "the words were not kept before the store let go"
    assert err.count("notice #7") == 2 and len(posted(repo)) == 2, err   # one per lost answer, none for the skipper's D3
    assert "PRIVATEWORDS" not in "".join(posted(repo)) and "docs/bad.md D7" in posted(repo)[0], posted(repo)
    assert rows_of(repo)[0] == {}, "a refused row came back"


def store_kept():
    repo = fresh("store-kept", item("D3", rev="no"))
    git(repo, "checkout", "-q", "--detach")
    named = ("--repo", "/srv/r", "--branch", "claude/x")
    for args, code, want, called in (((), "0", "kept", ""), (named, "4", "kept", "--key key-3"),
                                     (named, "0", "dropped", "answers drop --repo /srv/r --branch claude/x --key key-3")):
        pend(repo, "D3", SKIP + "A", "key-3")
        rows, err, calls = rows_of(repo, *args, STUB_RC=code)
        assert (rows["D3"]["status"], rows["D3"]["store"]) == ("dropped", want), (rows, err)
        assert called in calls and bool(calls) == bool(called), calls


def commit_fails():
    repo = fresh("commit-fails", item("D1"))
    pend(repo, "D1", OWN + "B", "key-1")
    before, lock, hook = (repo / S).read_text(), repo / ".git/index.lock", repo / ".git/hooks/pre-commit"
    lock.write_text("")
    rows, err, calls = rows_of(repo)
    assert (rows["D1"]["status"], rows["D1"]["commit"], calls) == ("may_pass_next_time", None, ""), (rows, err)
    lock.unlink()
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\necho 'mkdir: cannot create directory build: File exists' >&2\nexit 1\n")   # its words, not git's
    hook.chmod(0o755)
    rows, err, calls = rows_of(repo)
    assert (rows["D1"]["status"], calls, (repo / S).read_text()) == ("will_recur", "", before), (rows, err)
    hook.unlink()
    with (repo / ".git/claude/apply.lock").open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        assert rows_of(repo, rc=5)[0] == {}
    rows, err, _ = rows_of(repo)
    assert (rows["D1"]["status"], rows["D1"]["k"]) == ("applied", "key-1"), (rows, err)


def guarded():
    repo = fresh("transcripts", item("D1"))   # the fixture's guarded name
    pend(repo, "D1", OWN + "see ➤ Answer: above")
    rows, err, calls = rows_of(repo)
    assert rows["D1"]["status"] == "dropped" and "a guarded repo's branch and doc stay on this machine" in err, (rows, err)
    assert not (root / "transcripts.calls.gh").exists() and calls == ""
    assert "see" in (repo / ".git/claude/answers-dropped.jsonl").read_text()


def sealed():
    repo = fresh("fin/projects/qzsealed-x", item("D1"))
    pend(repo, "D1", OWN + "see ➤ Answer: above")
    rows, err, _ = rows_of(repo)
    assert rows["D1"]["status"] == "dropped" and "a guarded repo's branch and doc stay on this machine" in err, (rows, err)
    assert not (root / "qzsealed-x.calls.gh").exists(), "a confidential scope's repo reached the logbook"


def untold():
    # the store lets go of a lost answer only once somebody was told of it
    repo = fresh("untold", item("D1"))
    for more, store, called in (({"STUB_GH_DOWN": "1"}, "kept", False), ({}, "dropped", True)):
        pend(repo, "D1", OWN + "see ➤ Answer: above", "key-1")
        rows, err, calls = rows_of(repo, **more)
        assert (rows["D1"]["status"], rows["D1"]["store"], "--key key-1" in calls) == ("dropped", store, called), (rows, err, calls)
    # one store row pending twice, a killed apply's batch beside a later fire's write: the outranked copy drops no key either
    for name in ("", ask.BATCH_PREFIX + "dead"):
        pend(repo, "D1", OWN + "see ➤ Answer: above", "key-1")
        if not name:
            ask.pending_file(repo).rename(ask.pending_file(repo).with_name(ask.BATCH_PREFIX + "dead"))
    _, err, calls = rows_of(repo, STUB_GH_DOWN="1")
    assert "superseded" in err and calls == "", (err, calls)
    # a row with no store key waits here instead, marked, without its reservation
    pend(repo, "D1", OWN + "see ➤ Answer: above", first=True, t=100)
    rows, err, _ = rows_of(repo, STUB_GH_DOWN="1")
    assert rows["D1"]["status"] == "may_pass_next_time", (rows, err)
    told = len(posted(repo))
    again = json.loads(ask.pending_file(repo).read_text())
    assert (again["t"], again["lost"], "first" in again) == (100, True, False), again
    rows, err, _ = rows_of(repo)
    assert rows["D1"]["status"] == "dropped" and len(posted(repo)) == told + 1 and rows_of(repo)[0] == {}, (rows, err)
    # a host with no guard list still tells of a keyed row, whose repo the store's own fence passed
    bare = root / "no-guard-list"
    shutil.copytree(cfg, bare)
    (bare / "regatta/guarded").unlink()
    pend(repo, "D1", OWN + "see ➤ Answer: above", "key-2")
    rows, err, calls = rows_of(repo, REGATTA_CONFIG=str(bare))
    assert "notice #7" in err and "--key key-2" in calls, (rows, err, calls)
    # with no key nothing there vouches for the repo, and nobody ever will be told: dropped, never kept for good
    pend(repo, "D1", OWN + "see ➤ Answer: above")
    rows, err, _ = rows_of(repo, REGATTA_CONFIG=str(bare))
    assert rows["D1"]["status"] == "dropped" and "there is no guard list here" in err, (rows, err)


def reserved_lost():
    # a reserved row wins by intake order, so the row it outranked can be the owner's newer, good word (a tie on `t`: the
    # file's order says which is newer)
    for t in (200, 100):
        repo = fresh("reserved-%d" % t, item("D1"))
        pend(repo, "D1", OWN + "see ➤ Answer: above", first=True, t=100)
        pend(repo, "D1", OWN + "A", "key-newer", t=t)
        _, err, calls = rows_of(repo)
        assert calls == "" and "key-newer" in ask.pending_file(repo).read_text(), (err, calls)
        assert rows_of(repo)[0]["D1"]["status"] == "applied" and box(repo, "D1")["answer"].startswith(OWN + "A")


def lost_waits():
    # a refused row waiting for its notice holds up no other answer of the owner's: one of the same second, or a later one
    for name, key in (("lost-tie", None), ("lost-tie-keyed", "key-newer")):
        repo = fresh(name, item("D1"))
        pend(repo, "D1", OWN + "see ➤ Answer: above", first=True, t=100)
        pend(repo, "D1", OWN + "A", key, t=100)
        rows_of(repo, STUB_GH_DOWN="1")
        _, err, calls = rows_of(repo, STUB_GH_DOWN="1")
        assert box(repo, "D1")["answer"].startswith(OWN + "A") and calls == "" and rows_of(repo)[0] == {}, (name, err, calls)
    repo = fresh("lost-next", item("D1"))
    pend(repo, "D1", OWN + "see ➤ Answer: above", first=True, t=100)
    rows_of(repo, STUB_GH_DOWN="1")
    pend(repo, "D1", OWN + "A", first=True, event="ev-2", t=300)
    _, err, _ = rows_of(repo)
    assert box(repo, "D1")["answer"].startswith(OWN + "A") and rows_of(repo)[0] == {}, err


def notice_cut():
    # the apply is stopped while its notice is on the wire: the row is still here, and the next apply tells of it once
    repo, asked, slow = fresh("notice-cut", item("D1")), root / "notice-cut.asked", root / "gh-slow"
    slow.write_text("#!%s\nimport time\nopen(%r, 'w').close()\ntime.sleep(5)\n" % (sys.executable, str(asked)))
    slow.chmod(0o755)
    pend(repo, "D1", OWN + "see ➤ Answer: above")
    p = subprocess.Popen([sys.executable, "-B", str(b / "ask"), "apply"], cwd=repo, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, env=dict(env, ASK_GH_API=str(slow)))
    until = time.monotonic() + 60
    while not asked.exists() and p.poll() is None and time.monotonic() < until:
        time.sleep(0.05)
    p.terminate()
    assert p.wait(timeout=30) and asked.exists(), "the apply ended before its notice"
    _, err, _ = rows_of(repo)
    assert len(posted(repo)) == 1 and rows_of(repo)[0] == {}, err


def lost_resent():
    # while a refused row's notice is on the wire the doc is mended and the owner sends the same words: a row of its own.
    # A second apply meanwhile sends no notice of its own. Until then the refused row is no answer that waits here
    repo, asked, go = fresh("resent", item("D1"), tail=PROSE), root / "resent.asked", root / "resent.go"
    slow = root / "gh-held"
    slow.write_text("#!%s\nimport os, subprocess, sys, time\nopen(%r, 'w').close()\nend = time.monotonic() + 60\n"
                    "while not os.path.exists(%r) and time.monotonic() < end:\n    time.sleep(0.05)\n"
                    "sys.exit(subprocess.run([%r, *sys.argv[1:]]).returncode)\n" % (sys.executable, str(asked), str(go), str(gstub)))
    slow.chmod(0o755)
    line, calls = OWN + "B", root / "resent.calls"
    pend(repo, "D1", line, first=True, event="ev-1", t=100)
    assert ask.pending_for(repo / S, "D1") and len(ask.worktree_rows(repo)) == 1
    p = subprocess.Popen([sys.executable, "-B", str(b / "ask"), "apply"], cwd=repo, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, env=dict(env, ASK_GH_API=str(slow), STUB_CALLS=str(calls)))
    try:
        until = time.monotonic() + 60
        while not asked.exists() and p.poll() is None and time.monotonic() < until:
            time.sleep(0.05)
        assert asked.exists() and not ask.pending_for(repo / S, "D1") and not ask.worktree_rows(repo)
        rows, err, _ = rows_of(repo)
        assert rows["D1"]["status"] == "may_pass_next_time" and posted(repo) == [], (rows, err)
        assert len((repo / ".git/claude/answers-dropped.jsonl").read_text().splitlines()) == 1, "its words were kept twice"
        (repo / S).write_text((repo / S).read_text().replace(PROSE, "## End\n"))
        git(repo, "commit", "-q", "-am", "mended")
        pend(repo, "D1", line, first=True, event="ev-2", t=300)
    finally:
        go.write_text("")
        p.wait(timeout=60)
    assert len(posted(repo)) == 1 and ask.pending_for(repo / S, "D1"), "the resent answer went with the refused one"
    rows, err, _ = rows_of(repo)
    assert rows["D1"]["status"] == "applied" and rows_of(repo)[0] == {}, (rows, err)


def other_answer():
    # another writer's answer to the same item lands first: its commit, with the same trailer, is not this answer's
    repo = fresh("other-answer", item("D1"))
    hook = repo / ".git/hooks/pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nexport GIT_INDEX_FILE=\"$PWD/.git/other-index\"\ngit read-tree HEAD\n"
                    "blob=$(git show HEAD:docs/s.md | sed 's/➤ Answer:$/➤ Answer: %sB/' | git hash-object -w --stdin)\n"
                    "git update-index --cacheinfo \"100644,$blob,docs/s.md\"\n"
                    "git update-ref HEAD \"$(printf 'Answer\\n\\nAsk-Answered: docs/s.md#D1\\n' | "
                    "git commit-tree \"$(git write-tree)\" -p HEAD)\"\n" % SKIP)
    hook.chmod(0o755)
    pend(repo, "D1", OWN + "A")
    rows, err, _ = rows_of(repo)
    assert SKIP + "B" in git(repo, "show", "HEAD:" + S) and git(repo, "log", "-1", "--format=%s") == "Answer", err
    assert (rows["D1"]["status"], rows["D1"]["commit"]) == ("may_pass_next_time", None), (rows, err)
    hook.unlink()
    rows, err, _ = rows_of(repo)
    assert rows["D1"]["status"] == "applied" and OWN + "A" in git(repo, "show", "HEAD:" + S), (rows, err)


def half_character():
    # half an emoji: no doc can hold it, so intake refuses the row as it always did, and the good one beside it applies
    repo = fresh("half", item("D1"), item("D2"))
    try:
        pend(repo, "D1", OWN + "see ➤ Answer: above \ud83d")
    except UnicodeEncodeError:
        pass
    else:
        raise AssertionError("intake took a row no doc can hold")
    pend(repo, "D2", OWN + "B")
    rows, err, _ = rows_of(repo)
    assert {d: r["status"] for d, r in rows.items()} == {"D2": "applied"}, (rows, err)


def folder_name():
    # the repo is judged, never the doc's folder: an open repo's docs/transcripts/ is no guarded repo
    repo = fresh("folder", item("D1"))
    (repo / "docs/transcripts").mkdir()
    (repo / "docs/transcripts/plan.md").write_text("# D\n\n" + item("D5") + "\n## End\n")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "a doc")
    pend(repo, "D5", OWN + "see ➤ Answer: above", rel="docs/transcripts/plan.md")
    _, err, _ = rows_of(repo)
    assert len(posted(repo)) == 1, err


def guarded_later():
    # the repo became guarded after its answer was stored: neither the apply nor the run's end tells the logbook
    repo, bare, conf = fresh("later", item("D1")), root / "later-origin.git", root / "later-config"
    git(repo, "clone", "-q", "--bare", str(repo), str(bare))
    git(repo, "remote", "add", "origin", str(bare))
    shutil.copytree(cfg, conf)
    row = {"k": "key-1", "rel": S, "item": "D1", "line": OWN + "see ➤ Answer: above", "from": "Sam", "t": 1766400000,
           "taken": {"entry": "e1"}}
    calls = root / "later.calls"
    for names, told in (("transcripts\nlater\n", 0), ("transcripts\n", 1)):   # the second: the same row, in an open repo
        (conf / "regatta/guarded").write_text(names)
        r = subprocess.run([sys.executable, "-B", str(b / "ask"), "stored", "--repo", str(repo), "--branch", branch,
                            "--worktree", str(repo), "--end", "--entry", "e1"], cwd=repo, capture_output=True, text=True,
                           timeout=120, stdin=subprocess.DEVNULL,
                           env=dict(env, ASK_DISPATCH_QUEUE=str(qstub), ASK_GH_API=str(gstub), STUB_CALLS=str(calls),
                                    STUB_ROWS=json.dumps([row]), REGATTA_CONFIG=str(conf)))
        assert "never applied" in r.stderr and len(posted(repo)) == told, (names, r.stdout, r.stderr, posted(repo))


def replayed():
    # a run cut after its commit leaves its batch: the store keeps the row until origin has that commit
    repo = fresh("replayed", item("D1"))
    pend(repo, "D1", SKIP + "neither, something else", "key-1")
    batch = ask.pending_file(repo).read_text()
    assert rows_of(repo)[0]["D1"]["status"] == "applied"
    ask.pending_file(repo).write_text(batch)
    rows, err, calls = rows_of(repo)
    assert (rows["D1"]["status"], rows["D1"]["store"], calls) == ("dropped", "kept", ""), (rows, err, calls)


def odd_breaks():
    # str.splitlines() cuts at these too, so written raw such a row was lost with no word
    repo = fresh("odd-breaks", item("D1"), item("D2"))
    pend(repo, "D1", OWN + "B\u2028end")
    pend(repo, "D2", OWN + "B\x85end")
    rows, err, _ = rows_of(repo)
    assert {d: r["status"] for d, r in rows.items()} == {"D1": "applied", "D2": "applied"}, (rows, err)


def outranked():
    repo = fresh("outranked", item("D1"))
    pend(repo, "D1", SKIP + "A", "k-old")
    pend(repo, "D1", OWN + "B, not A; see ➤ Answer: above", "k-new")
    _, err, calls = rows_of(repo)
    assert "--key k-new --key k-old\n" in calls and "superseded by the owner's answer — dropped" in err, (calls, err)
    assert box(repo, "D1")["answer"] == "", "the older answer went in against the newer word"


def outranked_own():
    # the outranked row is the Answer here already, from a commit origin may lack: the store keeps it for that commit
    repo = fresh("outranked-own", item("D1"))
    pend(repo, "D1", OWN + "neither, something else", "k-held", t=100)
    batch = ask.pending_file(repo).read_text()
    assert rows_of(repo)[0]["D1"]["status"] == "applied"
    ask.pending_file(repo).write_text(batch)
    pend(repo, "D1", OWN + "see ➤ Answer: above", "k-new", t=200)
    _, err, calls = rows_of(repo)
    assert "--key k-new\n" in calls and "k-held" not in calls, (calls, err)


def landed_anyway():
    # git moves the branch and then cannot write its index: the answer is committed, and the next commit keeps it
    repo = fresh("landed-anyway", item("D1"))
    hook = repo / ".git/hooks/commit-msg"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nrm -f .git/index.lock\n")
    hook.chmod(0o755)
    pend(repo, "D1", OWN + "B")
    rows, err, _ = rows_of(repo)
    assert "the answer is committed all the same" in err, err
    assert (rows["D1"]["status"], rows["D1"]["commit"]) == ("applied", git(repo, "rev-parse", "HEAD")), (rows, err)
    assert git(repo, "status", "--porcelain") == "" and rows_of(repo)[0] == {}


def slow_feedback():
    # a feedback row's git read times out with words on stderr, which are bytes: the good row after it still applies
    repo = fresh("slow-feedback", item("D1"))
    stall = repo / ".git/stall"
    stall.write_text("#!/bin/sh\necho fetching >&2\nexec sleep 20\n")
    stall.chmod(0o755)
    (repo / "docs/two.md").write_text("# Two\n")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "two")
    pend(repo, "feedback", "a word", rel="docs/two.md", event="ev-1", kind="feedback", branch=branch)
    pend(repo, "D1", OWN + "B")
    (repo / ".git/info/attributes").write_text("docs/two.md filter=stall\n")
    git(repo, "config", "filter.stall.smudge", str(stall))
    script = root / "ask-short"   # the tool's own 30 s bound, cut to 2
    code = "import subprocess, sys, importlib.machinery as m\nrun = subprocess.run\n" \
           "def short(*a, **k):\n    return run(*a, **dict(k, timeout=2) if '--filters' in a[0] else k)\n" \
           "subprocess.run = short\nask = m.SourceFileLoader('ask_short', %r).load_module()\n" \
           "sys.exit(ask.main(sys.argv[1:]))\n" % str(b / "ask")
    script.write_text(code)
    r = subprocess.run([sys.executable, "-B", str(script), "apply", "--json"], cwd=repo, capture_output=True, text=True,
                       timeout=60, env=dict(env, ASK_DISPATCH_QUEUE=str(qstub), STUB_CALLS=str(root / "slow.calls")))
    rows = {x["item"]: x["status"] for x in map(json.loads, r.stdout.splitlines())}
    assert (r.returncode, rows) == (0, {"feedback": "may_pass_next_time", "D1": "applied"}), (r.stdout, r.stderr)
    assert "timed out" in r.stderr, r.stderr


def merging():
    repo = fresh("merging", item("D1"), tail="## End\n\nmain's line\n")
    git(repo, "checkout", "-q", "-b", "side")
    (repo / S).write_text((repo / S).read_text() + "SIDE EDIT\n")
    git(repo, "commit", "-q", "-am", "side")
    git(repo, "checkout", "-q", branch)
    (repo / "other.txt").write_text("y\n")
    git(repo, "commit", "-q", "-am", "ours")
    git(repo, "merge", "-q", "--no-commit", "--no-ff", "side")
    pend(repo, "D1", OWN + "B")
    rows, err, _ = rows_of(repo)
    assert rows["D1"]["status"] == "may_pass_next_time", (rows, err)
    git(repo, "commit", "-q", "-m", "the session ends its merge")
    assert "SIDE EDIT" in git(repo, "show", "HEAD:" + S) and git(repo, "status", "--porcelain") == ""
    assert rows_of(repo)[0]["D1"]["status"] == "applied"


def half_merged():
    # a merge with nothing unmerged: the doc as the other side has it is no ground to refuse a row for good
    repo = fresh("half-merged", item("D1"))
    git(repo, "checkout", "-q", "-b", "side")
    (repo / S).write_text((repo / S).read_text().replace("Reversible: yes", "Reversible: no"))
    git(repo, "commit", "-q", "-am", "side")
    git(repo, "checkout", "-q", branch)
    git(repo, "merge", "-q", "--no-commit", "--no-ff", "side")
    pend(repo, "D1", SKIP + "A", "key-1")
    rows, err, calls = rows_of(repo)
    assert (rows["D1"]["status"], calls) == ("may_pass_next_time", ""), (rows, err, calls)
    git(repo, "merge", "--abort")
    assert rows_of(repo)[0]["D1"]["status"] == "applied"
    # a revert resolved and staged: the answer's commit would clear REVERT_HEAD under the session
    (repo / "other.txt").write_text("y\n")
    git(repo, "commit", "-q", "-am", "ours")
    git(repo, "revert", "--no-commit", "HEAD")
    head = git(repo, "rev-parse", "HEAD")
    (repo / ".git/REVERT_HEAD").write_text(head + "\n")
    pend(repo, "D1", OWN + "B")
    rows, err, _ = rows_of(repo)
    assert rows["D1"]["status"] == "may_pass_next_time" and (repo / ".git/REVERT_HEAD").exists(), (rows, err)


def conflicted(name):
    """A repo whose branch and `side` changed other.txt apart, with D1 open on both."""
    repo = fresh(name, item("D1"))
    for on, text in (("side", "theirs\n"), (branch, "ours\n")):
        git(repo, "checkout", "-q", *(["-b", on] if on == "side" else [on]))
        (repo / "other.txt").write_text(text)
        git(repo, "commit", "-q", "-am", on)
    return repo


def rebasing():
    # `commit --only` goes through a stopped rebase, and --abort would then leave the answer behind: kept, resolved or not
    repo = conflicted("rebasing")
    assert subprocess.run(["git", "-C", str(repo), "rebase", "side"], capture_output=True, timeout=60).returncode
    pend(repo, "D1", OWN + "B")
    pend(repo, "feedback", "a word", event="ev-1", kind="feedback", branch=branch)
    for resolve in (False, True):
        if resolve:
            git(repo, "add", "other.txt")
        head = git(repo, "rev-parse", "HEAD")
        rows, err, _ = rows_of(repo)
        assert {x["status"] for x in rows.values()} == {"may_pass_next_time"} and len(rows) == 2, (rows, err)
        assert git(repo, "rev-parse", "HEAD") == head, err
    git(repo, "rebase", "--abort")
    assert {x["status"] for x in rows_of(repo)[0].values()} == {"applied"}
    assert "Answer: " in git(repo, "log", "-2", "--format=%s", branch)


def unmerged():
    # a stash popped onto a conflict: no commit is held up by git, and the doc would go in with its markers
    repo = conflicted("unmerged")
    for text in ("## Stashed\n", "## Ended\n"):
        (repo / S).write_text((repo / S).read_text().replace("## End\n", text))
        git(repo, *(("stash", "push", "-q") if "Stashed" in text else ("commit", "-q", "-am", "the end")))
    assert subprocess.run(["git", "-C", str(repo), "stash", "pop"], capture_output=True, timeout=60).returncode
    before = (repo / S).read_text()
    assert "<<<<<<<" in before
    pend(repo, "D1", OWN + "B")
    rows, err, _ = rows_of(repo)
    assert rows["D1"]["status"] == "may_pass_next_time" and (repo / S).read_text() == before, (rows, err)
    assert "<<<<<<<" not in git(repo, "show", "HEAD:" + S) and git(repo, "ls-files", "-u")
    rows, err, _ = rows_of(repo, "--no-commit")
    assert rows["D1"]["status"] == "may_pass_next_time" and (repo / S).read_text() == before, (rows, err)


def conflict_midway():
    # the conflict opens under D2 while D1 is committed: no verdict on D2's line, which the markers alone would refuse
    repo = fresh("midway", item("D1"), item("D2"))
    (repo / S).write_text((repo / S).read_text().replace("## End\n", "## Stashed\n"))
    git(repo, "stash", "push", "-q")
    hook = repo / ".git/hooks/post-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nrm -f .git/hooks/post-commit\nunset GIT_INDEX_FILE\n"
                    "sed 's/^## End/## Ended/' docs/s.md > .git/new && cat .git/new > docs/s.md\n"
                    "git commit -q -am theirs\ngit stash pop >&2\nexit 0\n")
    hook.chmod(0o755)
    pend(repo, "D1", OWN + "B", "key-1")
    pend(repo, "D2", OWN + "B", "key-2")
    rows, err, calls = rows_of(repo)
    assert "<<<<<<<" in (repo / S).read_text() and git(repo, "ls-files", "-u"), ("no conflict opened", err)
    assert [rows[d]["status"] for d in ("D1", "D2")] == ["applied", "may_pass_next_time"] and calls == "", (rows, err, calls)


def nameless():
    repo = fresh("nameless", item("D1"))
    git(repo, "checkout", "-q", "--detach")
    pend(repo, "D1", OWN + "see ➤ Answer: above")
    rows_of(repo)
    assert "on a detached worktree did not go" in posted(repo)[0] and "``" not in posted(repo)[0], posted(repo)


def hooks():
    repo = fresh("hooks", item("D1"), item("D2"))
    hook = repo / ".git/hooks"
    hook.mkdir(exist_ok=True)
    # a hook's own patterns still match; and the doc loses D2 while D1 is committed, so D2's line was never judged
    (hook / "pre-commit").write_text("#!/bin/sh\ngit diff --cached --name-only -- '*.md' > .git/seen\n")
    (hook / "post-commit").write_text("#!/bin/sh\n: > docs/s.md\n")
    for name in ("pre-commit", "post-commit"):
        (hook / name).chmod(0o755)
    pend(repo, "D1", OWN + "B", "key-1")
    pend(repo, "D2", OWN + "B", "key-2")
    rows, err, calls = rows_of(repo)
    assert (repo / ".git/seen").read_text() == S + "\n", "the commit's hook saw no doc"
    assert [rows[d]["status"] for d in ("D1", "D2")] == ["applied", "may_pass_next_time"] and calls == "", (rows, err, calls)
    assert "key-2" in ask.pending_file(repo).read_text()


def head_moved():
    # another commit lands while the answer's own is being made: ours fails, and the doc goes back for the next try
    repo = fresh("head-moved", item("D1"))
    before, hook = (repo / S).read_text(), repo / ".git/hooks/pre-commit"
    hook.parent.mkdir(exist_ok=True)
    # its own lines come before git's words, which sit past what the row's `why` prints
    hook.write_text("#!/bin/sh\nunset GIT_INDEX_FILE\n"
                    "for i in 1 2 3 4 5 6 7 8 9 10 11 12; do echo \"check $i of the hook ........ Passed\" >&2; done\n"
                    "git update-ref HEAD $(git commit-tree 'HEAD^{tree}' -p HEAD -m 'another writer')\n")
    hook.chmod(0o755)
    pend(repo, "D1", OWN + "B")
    rows, err, _ = rows_of(repo)
    assert rows["D1"]["status"] == "may_pass_next_time" and (repo / S).read_text() == before, (rows, err)
    assert git(repo, "status", "--porcelain") == "" and git(repo, "log", "-1", "--format=%s") == "another writer"
    hook.unlink()
    rows, err, _ = rows_of(repo)
    assert rows["D1"]["status"] == "applied" and rows["D1"]["commit"] == git(repo, "rev-parse", "HEAD"), (rows, err)


def torn_doc():
    # the doc stops reading (an id twice) while the row before is committed: no verdict on the next row's line
    repo = fresh("torn-doc", item("D1"), item("D2"))
    hook = repo / ".git/hooks/post-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nprintf '%s\\n' '- **D2 — twice?**' '' '  ➤ Answer:' >> docs/s.md\n")
    hook.chmod(0o755)
    pend(repo, "D1", OWN + "B", "key-1")
    pend(repo, "D2", OWN + "B", "key-2")
    rows, err, calls = rows_of(repo)
    assert [rows[d]["status"] for d in ("D1", "D2")] == ["applied", "may_pass_next_time"] and calls == "", (rows, err, calls)


def doc_gone():
    # the next row's doc goes while the row before is committed: kept as one that is not here yet, no fault of the tree
    repo = fresh("doc-gone", item("D1"), two="# D\n\n" + item("D5") + "\n## End\n")
    hook = repo / ".git/hooks/post-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nrm -f docs/two.md\n")
    hook.chmod(0o755)
    pend(repo, "D1", OWN + "B", "key-1")
    pend(repo, "D5", OWN + "B", "key-5", rel="docs/two.md")
    rows, err, calls = rows_of(repo)
    assert [rows[d]["status"] for d in ("D1", "D5")] == ["applied", "may_pass_next_time"] and calls == "", (rows, err, calls)


def odd_rows():
    repo = fresh("odd-rows", item("D1"))
    ask.pending_file(repo).parent.mkdir(exist_ok=True)
    ask.pending_file(repo).write_text(json.dumps({"rel": 7, "item": "D9", "line": "x"}) + "\n")
    pend(repo, "D1", OWN + "B")
    rows, err, _ = rows_of(repo)
    assert {d: r["status"] for d, r in rows.items()} == {"D9": "dropped", "D1": "applied"}, (rows, err)


STOOD = "> **Applied.** Stood 2026-12-21: no skipper reached, stood at once — A\n"   # keel stand --apply's own record


def answering(repo, did, *args):
    """`ask answer` typed for the owner in a terminal: (exit code, what it said)."""
    r = subprocess.run([sys.executable, "-B", str(b / "ask"), "answer", str(repo / S), did, *args, "--no-send"], cwd=repo,
                       capture_output=True, text=True, timeout=120, env=env)
    return r.returncode, r.stdout + r.stderr


def stood_answered():
    repo = fresh("stood-answer", item("D1") + "\n" + STOOD, item("D2", "\n  " + OWN + "A\n") + "\n")
    was = git(repo, "rev-parse", "HEAD")
    assert not ask.item_open(k, repo, S, (repo / S).read_text(), box(repo, "D1")), "a stood item is no open ask"
    rc, said = answering(repo, "D1", "B", "--from", "sk", "--source", "skipper")
    assert rc and "D1 is answered already" in said and git(repo, "rev-parse", "HEAD") == was, said
    rc, said = answering(repo, "D2", "B", "--from", "Sam", "--source", "Sam, form")
    assert rc and "D2 is answered already" in said and git(repo, "rev-parse", "HEAD") == was, said
    rc, said = answering(repo, "D1", "B", "--from", "Sam", "--source", "Sam, form")
    assert rc == 0 and git(repo, "rev-parse", "HEAD^") == was, said
    got = box(repo, "D1")
    assert got["answer"].startswith("Relayed from Sam (Sam, form, ") and got["answer"].endswith("): B"), got
    assert STOOD in (repo / S).read_text(), "the stand's record stays under the answer"
    assert k.stood_answer(got, (repo / S).read_text().splitlines())[0] != "stood", "the owner's other pick overrules the stand"
    rc, said = answering(repo, "D1", "A", "--from", "Sam", "--source", "Sam, form")
    assert rc and "D1 is answered already" in said, said


def stood_rows():
    repo = fresh("stood-rows", item("D1") + "\n" + STOOD, item("D2") + "\n" + STOOD, item("D3") + "\n" + STOOD)
    pend(repo, "D1", OWN + "B", first=True)
    pend(repo, "D2", SKIP + "B")
    pend(repo, "D3", OWN + "B", unattended=True)
    try:
        pend(repo, "D2", SKIP + "A", first=True)
        raise RuntimeError("a skipper's word was reserved over a stand")
    except ask.PendingAnswered:
        pass
    rows, err, _ = rows_of(repo)
    assert [rows[d]["status"] for d in ("D1", "D2", "D3")] == ["applied", "dropped", "dropped"], (rows, err)
    assert box(repo, "D1")["answer"] == OWN + "B" and not box(repo, "D2")["answer"] and not box(repo, "D3")["answer"]


def stood_origin():
    repo = fresh("stood-origin", item("D1") + "\n" + STOOD)
    git(repo, "update-ref", "refs/remotes/origin/" + branch, "HEAD")
    def origin(line):
        return ask.origin_item_answered(repo, branch, S, "D1", owner_line=line, fetch=False)[0]
    assert (origin(OWN + "B"), origin(None)) == (False, True), "origin's stand stops a skipper's fresh run, never the owner's"
    def keeps(line):
        return ask.origin_verdict(repo, branch, {"rel": S, "item": "D1", "line": line}, {}, {}) is None
    assert (keeps(OWN + "B"), keeps(SKIP + "B")) == (True, False), "…and the store keeps the owner's row alone"
    def takes(line):
        return ask.would_apply(repo, {"rel": S, "item": "D1", "line": line}, {}, {})
    assert (takes(OWN + "B"), takes(SKIP + "B")) == (True, False), "…which the next run applies"


CASES = [shape("a quote", "B\n> as you said\nyes"), shape("a fence", "B\n```\nrm x\n```\nyes"),
         shape("a heading", "B\n\n## Why\nyes"), shape("a rule", "B\n---\nyes"), shape("an item line", "B\n- **D2 — same**\nyes"),
         ("an answer that takes as given keeps its paragraphs; an old-shape item takes two lines", lines_kept),
         ("a reply quote under an empty Reversible: no box is no answer: reopened, only the owner's goes in, above it", reply_quote),
         ("one bad row beside a good one: the good commits alone, the bad leaves the store once, its words kept", one_bad),
         ("a store that keeps the row, or a detached HEAD with no --branch, is said in the row's outcome", store_kept),
         ("a locked index may pass, a refused commit will recur, both kept, then applied; a held lock is 5", commit_fails),
         ("a guarded repo's lost answer opens no logbook issue; its words are kept in its own git dir", guarded),
         ("a confidential scope's unregistered repo opens no logbook issue either", sealed),
         ("a lost answer whose notice did not go out stays in the store; it leaves once somebody was told", untold),
         ("a reserved answer the doc will not take leaves the owner's newer one, which applies next", reserved_lost),
         ("a lost answer waiting for its notice holds up no answer of the same second or a later one", lost_waits),
         ("an apply stopped while its notice is on the wire keeps the row, and the next one tells of it once", notice_cut),
         ("the same answer sent again while its refused copy's notice is out is a row of its own, and applies", lost_resent),
         ("another writer's answer to the item, landed first, is not taken for this one", other_answer),
         ("half a character is refused at intake, and stops no other row", half_character),
         ("a lost answer in an open repo's docs/transcripts/ is told of", folder_name),
         ("a repo guarded since its answer was stored gets no notice at the run's end; an open one does", guarded_later),
         ("a batch replayed after its commit keeps the row in the store until origin has it", replayed),
         ("an answer holding U+2028 or U+0085 applies", odd_breaks),
         ("a winner the doc will not take takes the rows it outranked out of the store with it", outranked),
         ("an outranked row that is the Answer here already stays in the store until origin has its commit", outranked_own),
         ("a commit that lands though git then fails on its index is an applied answer, and stays in", landed_anyway),
         ("a feedback row whose git read times out stops no answer after it", slow_feedback),
         ("an apply during a merge keeps the merge's staged doc, and its row for after it", merging),
         ("an open merge or revert with nothing unmerged keeps the row, here and in the store", half_merged),
         ("an apply in a stopped rebase keeps the row; it applies on the branch after --abort", rebasing),
         ("an apply beside an unmerged doc commits no conflict markers and keeps the row", unmerged),
         ("a conflict that opens while the row before is committed keeps the next row, here and in the store", conflict_midway),
         ("a lost answer's notice from a detached worktree with no --branch names no empty branch", nameless),
         ("a commit hook's own patterns still match, and an item gone at its turn keeps its row", hooks),
         ("another commit made meanwhile fails the answer's: the doc goes back, the row applies next time", head_moved),
         ("a doc that stops reading before a row's turn keeps the row, here and in the store", torn_doc),
         ("a doc gone before its row's turn keeps the row, here and in the store", doc_gone),
         ("a row that names no answer is dropped and said; the next one applies", odd_rows),
         ("an item that only stood takes the owner's answer with no --force, once; a skipper's is refused as before", stood_answered),
         ("a pending row of the owner's goes over a stand; a skipper's or an unattended caller's is dropped", stood_rows),
         ("a stand on origin stops neither the owner's fresh run nor their stored answer", stood_origin)]


def run(case):
    try:
        case[1]()
    except BaseException:   # noqa: BLE001 — a failure is printed whole beside the other cases'
        return traceback.format_exc()
    return None


with concurrent.futures.ThreadPoolExecutor(4) as pool:
    failed = 0
    for (title, _), why in zip(CASES, pool.map(run, CASES)):
        print("  %s %s%s" % ("FAIL" if why else "ok  ", title, "\n" + why if why else ""))
        failed += bool(why)
sys.exit(1 if failed else 0)
PY
