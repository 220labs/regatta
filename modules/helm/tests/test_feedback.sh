#!/usr/bin/env bash
# Feedback intake regression cases: isolated commits, unchanged owner holds, and interrupted applies.
# Local scratch repositories only; no sockets, remote service, or caller config.
set -u
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(cd "$(mktemp -d)" && pwd -P); trap 'rm -rf "$T"' EXIT
. "$B/../tests/config_fixture.sh"; fixture_config "$T/config"
set -e
export HOME="$T/fin" PYTHONDONTWRITEBYTECODE=1 GIT_CONFIG_GLOBAL="$T/gitconfig"
mkdir -p "$HOME"
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$GIT_CONFIG_GLOBAL"
python3 - "$B" "$T" <<'PY'
import importlib.machinery
import json
import os
import subprocess
import sys
import time
from pathlib import Path

b, root = map(Path, sys.argv[1:])
ask = importlib.machinery.SourceFileLoader("ask_feedback", str(b / "ask")).load_module()
k = ask.memo()
repo = root / "repo"
branch, rel = "claude/test/feedback", "docs/d.md"

def git(*args, cwd=repo):
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True, timeout=20).stdout.strip()

git("init", "-q", "-b", branch, str(repo), cwd=root)
doc = repo / rel
doc.parent.mkdir()
text = """# Design

## Decisions

- **D1 — Which road?**
  - A — fast
  - B — safe

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:
  Please explain the trade-off.

  > **Reopened.** no listed option picked

## Open feedback
"""
doc.write_text(text)
other = repo / "other.txt"
other.write_text("before\n")
git("add", ".")
git("commit", "-q", "-m", "owner asks for an explanation")
held = k.nopick_holds(repo, "HEAD", rel)
assert "D1" in held, held
p = ask.pending_file(repo)

def enqueue(eid, line=None):
    ask.add_pending(repo, rel, "feedback", line or eid, "Sam", event=eid, kind="feedback")

# The scheduled road has only its own identity and config in a minimal launchd-style environment.
env = {key: os.environ[key] for key in ("HOME", "REGATTA_CONFIG", "GIT_CONFIG_GLOBAL")}
env.update(PATH="/usr/bin:/bin", PYTHONDONTWRITEBYTECODE="1")
apply_cmd = [sys.executable, "-B", str(b / "ask"), "apply"]

def apply(*args):
    return subprocess.run(apply_cmd + list(args), cwd=repo, env=env, capture_output=True, text=True, check=True, timeout=30).stdout

def batches():
    return list(p.parent.glob(p.name + "*")) + list(p.parent.glob(ask.BATCH_PREFIX + "*"))

def index():
    return (repo / ".git/index").read_bytes()

def event_count(eid):
    return git("log", "--format=%B").splitlines().count("Board-Event: " + eid)

other.write_text("staged work\n")
git("add", "other.txt")
staged = git("diff", "--cached", "--binary")
enqueue("isolated")
apply()
assert git("diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD") == rel
assert git("diff", "--cached", "--binary") == staged
assert k.nopick_holds(repo, "HEAD", rel) == held
assert not batches()
print("  ok   feedback commits only its document, keeps unrelated staged files, and never releases a no-pick hold")

enqueue("failed-commit")
hook = repo / ".git/hooks/pre-commit"
hook.write_text("#!/bin/sh\nexit 1\n"); hook.chmod(0o755)
before, before_index, head = doc.read_bytes(), index(), git("rev-parse", "HEAD")
assert "not applied" in apply()
assert doc.read_bytes() == before and index() == before_index and git("rev-parse", "HEAD") == head
assert p.exists() and k.landing_feedback(repo)
hook.unlink()
apply()
assert event_count("failed-commit") == 1 and not batches()
print("  ok   a failed feedback commit preserves the original index and worktree, keeps intake, and retries once")

enqueue("dirty-doc")
before = doc.read_text()
edited = before.replace("Please explain the trade-off.", "B")
doc.write_text(edited)
head, before_index = git("rev-parse", "HEAD"), index()
assert "clean document" in apply()
assert doc.read_text() == edited and index() == before_index and git("rev-parse", "HEAD") == head
git("add", "--", rel)
staged_doc = git("show", ":" + rel)
before_index = index()
assert "clean document" in apply()
assert index() == before_index and git("show", ":" + rel) == staged_doc
# Even when the worktree is back at HEAD, a staged replacement answer must stay out of the feedback commit.
doc.write_text(before)
before_index = index()
assert "clean document" in apply()
assert index() == before_index and git("show", ":" + rel) == staged_doc and p.exists()
assert git("rev-parse", "HEAD") == head and k.nopick_holds(repo, "HEAD", rel) == held
git("reset", "-q", "--", rel)
apply()
assert event_count("dirty-doc") == 1 and k.nopick_holds(repo, "HEAD", rel) == held
print("  ok   unstaged and staged answers retain intake and their exact index, including a staged answer hidden by HEAD text")

# Pause the real consumer with its apply lock held, either after rotation or just after its commit.
child_code = r'''
import importlib.machinery, sys, time
from pathlib import Path
from types import SimpleNamespace
a = importlib.machinery.SourceFileLoader("ask_child", sys.argv[1]).load_module()
ready, phase = Path(sys.argv[2]), sys.argv[3]
def pause():
    ready.write_text("ready")
    time.sleep(60)
    raise SystemExit("test supervisor did not stop the paused consumer")
if phase == "rotated":
    a.memo = pause
elif phase == "written":
    real = a.git
    def git(top, *args, **kwargs):
        if args and args[0] == "commit":
            raise KeyboardInterrupt("interrupted after the journaled document write")
        return real(top, *args, **kwargs)
    a.git = git
else:
    real = a.git
    def git(top, *args, **kwargs):
        result = real(top, *args, **kwargs)
        if args and args[0] == "commit":
            pause()
        return result
    a.git = git
a.cmd_apply(SimpleNamespace(plan=None, gen=None, answer=None, no_commit=False))
'''

def interrupt(phase, while_active):
    ready = root / (phase + ".ready")
    proc = subprocess.Popen([sys.executable, "-B", "-c", child_code, str(b / "ask"), str(ready), phase],
                            cwd=repo, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        limit = time.monotonic() + 15
        while not ready.exists() and proc.poll() is None and time.monotonic() < limit:
            time.sleep(0.02)
        assert ready.exists(), "consumer did not reach its pause"
        assert not p.exists() and batches()
        active = {q: q.read_bytes() for q in batches()}
        assert "being applied" in apply()
        assert all(q.read_bytes() == data for q, data in active.items())
        while_active()
    finally:
        proc.kill()
        proc.communicate(timeout=10)

enqueue("interrupted")
def while_rotated():
    assert k.landing_feedback(repo)
    enqueue("arrived-during-apply")
interrupt("rotated", while_rotated)
assert p.exists()
apply()
assert not batches() and not k.landing_feedback(repo)
assert event_count("interrupted") == event_count("arrived-during-apply") == 1
print("  ok   an active apply is protected; after its death the abandoned batch and concurrent arrival both commit once")

enqueue("written-before-interrupt")
before, before_index, head = doc.read_bytes(), index(), git("rev-parse", "HEAD")
stopped = subprocess.run([sys.executable, "-B", "-c", child_code, str(b / "ask"), str(root / "written.ready"), "written"],
                         cwd=repo, env=env, capture_output=True, text=True, timeout=30)
assert stopped.returncode and "KeyboardInterrupt" in stopped.stderr
journal = ask.feedback_journal(repo, "written-before-interrupt")
transaction = json.loads(journal.read_text())
proposed = transaction["proposed"].encode("utf-8")
assert transaction["original"].encode("utf-8") == before and doc.read_bytes() == proposed
assert not p.exists() and batches() and index() == before_index and k.landing_feedback(repo)
# A later edit or a staged replacement must never be mistaken for this exact abandoned write.
doc.write_bytes(proposed + b"\nLater agent work.\n")
assert "journal differs" in apply()
assert doc.read_bytes().endswith(b"Later agent work.\n") and git("rev-parse", "HEAD") == head
doc.write_bytes(proposed)
git("add", "--", rel)
changed_index = index()
assert "journal differs" in apply() and index() == changed_index
git("reset", "-q", "--", rel)
apply()
assert event_count("written-before-interrupt") == 1 and doc.read_bytes() == proposed
assert not batches() and not journal.exists() and not k.landing_feedback(repo)
assert k.nopick_holds(repo, "HEAD", rel) == held and git("diff", "--cached", "--binary") == staged
print("  ok   a journaled append interrupted during commit recovers exactly once; changed document and index states are preserved")

enqueue("committed-before-crash")
interrupt("committed", lambda: None)
assert not p.exists() and batches() and not k.landing_feedback(repo)
committed_journal = ask.feedback_journal(repo, "committed-before-crash")
assert committed_journal.exists()
head = git("rev-parse", "HEAD")
doc.unlink()   # event reconciliation precedes a document read and the --no-commit refusal
apply("--no-commit")
assert not batches() and git("rev-parse", "HEAD") == head and event_count("committed-before-crash") == 1
assert not committed_journal.exists()
git("restore", "--", rel)
print("  ok   a crash after commit leaves no landing hold, and retry consumes the batch without recommitting or needing the doc")

# A copied/requeued batch may repeat the same event. Local commits deduplicate within a recovered batch too.
enqueue("abandoned-only")
old = p.with_name(ask.BATCH_PREFIX + "123")
p.rename(old)
apply()
assert event_count("abandoned-only") == 1 and not batches()
print("  ok   an uncommitted abandoned batch is applied even when the canonical intake file is absent")
enqueue("replayed")
old.write_bytes(p.read_bytes())
apply()
assert event_count("replayed") == 1 and not batches()

# Another clone delivered an event; the local checkout still lacks that commit.
origin, clone = root / "origin.git", root / "clone"
git("init", "-q", "--bare", str(origin), cwd=root)
git("remote", "add", "origin", str(origin))
git("push", "-q", "origin", branch)
git("clone", "-q", "--no-local", "--branch", branch, str(origin), str(clone), cwd=root)
clone_doc = clone / rel
clone_doc.write_text(clone_doc.read_text() + "\nDelivered on origin.\n")
git("add", "--", rel, cwd=clone)
git("commit", "-q", "-m", "Feedback\n\nBoard-Event: on-origin", cwd=clone)
git("push", "-q", "origin", branch, cwd=clone)
git("fetch", "-q", "origin")
enqueue("on-origin")
p.rename(old)
head, before = git("rev-parse", "HEAD"), doc.read_bytes()
assert not k.landing_feedback(repo)
apply()
assert not batches() and git("rev-parse", "HEAD") == head and doc.read_bytes() == before
assert git("diff", "--cached", "--binary") == staged
print("  ok   recovered duplicates commit once; an event already on origin is consumed without a local duplicate")

# Recovery uses the existing answer ranking as well: the owner's older board answer beats a newer skipper row.
answers = root / "answers"
git("init", "-q", "-b", branch, str(answers), cwd=root)
answer_doc = answers / rel
answer_doc.parent.mkdir()
answer_doc.write_text(text.replace("  Please explain the trade-off.\n", "").replace("  > **Reopened.** no listed option picked\n", ""))
git("add", ".", cwd=answers)
git("commit", "-q", "-m", "open answer", cwd=answers)
ask.add_pending(answers, rel, "D1", "Relayed from Sam (Sam, board, 2026-11-25): B", "Sam", t=100, event="owner-answer")
answer_pending = ask.pending_file(answers)
answer_pending.rename(answer_pending.with_name(ask.BATCH_PREFIX + "123"))
ask.add_pending(answers, rel, "D1", "Relayed from skipper (skipper, 2026-11-25): A", "skipper", t=200)
subprocess.run(apply_cmd, cwd=answers, env=env, capture_output=True, text=True, check=True, timeout=30)
assert k.parse(answer_doc.read_text())[1][0]["answer"] == "Relayed from Sam (Sam, board, 2026-11-25): B"
assert not list(answer_pending.parent.glob(answer_pending.name + "*")) + list(answer_pending.parent.glob(ask.BATCH_PREFIX + "*"))
print("  ok   ordinary answer intake retains its owner-first ranking when recovering multiple batches")

# Replaying append-only feedback must search beyond the latest 200 document commits, on both roads.
from types import SimpleNamespace
import helmlib
import helm_render as h
history = root / "history"
git("init", "-q", "-b", branch, str(history), cwd=root)
hist_doc = history / rel
hist_doc.parent.mkdir()
hist_doc.write_text(k.merge(text, {"items": {}, "feedback": "Ancient feedback."})[0])
git("add", ".", cwd=history)
git("commit", "-q", "-m", "feedback\n\nBoard-Event: ancient-feedback", cwd=history)
h._keel = lambda: k
h._ask_mod = lambda: SimpleNamespace(branch_run_going=lambda *a: None)
helmlib.repo_tops = lambda: {"demo": [history]}
hist_key = "demo@%s:%s" % (branch, rel)
def replay_history():
    state = {"drained": {}, "receipts": {}}
    action = {"id": "ancient-feedback", "kind": "feedback", "key": hist_key, "text": "Ancient feedback."}
    original, head = hist_doc.read_bytes(), git("rev-parse", "HEAD", cwd=history)
    h._drain_doc_saves(hist_key, [(action, True, "Sam", "demo", branch, rel, "feedback")], state, time.time())
    assert state["receipts"]["ancient-feedback"]["state"] in ("committed", "pushed"), state
    assert hist_doc.read_bytes() == original and git("rev-parse", "HEAD", cwd=history) == head
    assert hist_doc.read_text().count("Ancient feedback.") == 1

for n in range(200):
    hist_doc.write_text(hist_doc.read_text() + "\n<!-- revision %s -->\n" % n)
    git("commit", "-q", "-am", "revision %s" % n, cwd=history)
    if n in (198, 199):
        replay_history()
assert "ancient-feedback" not in h._board_events_on(history, branch, rel)   # demonstrate the old window was exceeded
hist_origin = root / "history-origin.git"
git("init", "-q", "--bare", str(hist_origin), cwd=root)
git("remote", "add", "origin", str(hist_origin), cwd=history)
git("push", "-q", "origin", branch, cwd=history)
replay_history()
git("mv", rel, "docs/renamed.md", cwd=history)
git("commit", "-q", "-m", "rename document", cwd=history)
rel = "docs/renamed.md"
hist_doc = history / rel
hist_key = "demo@%s:%s" % (branch, rel)
git("push", "-q", "origin", branch, cwd=history)
replay_history()
# Unread complete history is a retry, never permission for a duplicate append.
real_run = h.subprocess.run
def failed_history(cmd, *args, **kwargs):
    if "log" in cmd and "--grep=Board-Event:" in cmd:
        raise subprocess.TimeoutExpired(cmd, 15)
    return real_run(cmd, *args, **kwargs)
h.subprocess.run = failed_history
try:
    state = {"drained": {}, "receipts": {}}
    action = {"id": "ancient-feedback", "kind": "feedback", "key": hist_key, "text": "Ancient feedback."}
    before, head = hist_doc.read_bytes(), git("rev-parse", "HEAD", cwd=history)
    h._drain_doc_saves(hist_key, [(action, True, "Sam", "demo", branch, rel, "feedback")], state, time.time())
    assert not state["drained"] and hist_doc.read_bytes() == before and git("rev-parse", "HEAD", cwd=history) == head
finally:
    h.subprocess.run = real_run
print("  ok   old feedback replays deduplicate beyond 200 commits, on origin and after renaming; an unread history waits")

# course-priority: the drain takes a conditional recommendation as written (`= recommended`, the builder settles the
# condition); the rest of keel's yours (here an unmarked item) still refuses it.
cond = root / "cond"
git("init", "-q", "-b", branch, str(cond), cwd=root)
crel = "docs/cond.md"
(cond / "docs").mkdir()
def cond_item(n, rec, rev):
    return "- **%s — Which road?**\n  - A — fast\n  - B — safe\n\n%s  ➤ Recommended: %s\n\n  ➤ Answer:\n\n" % (
        n, "  Reversible: yes\n\n" if rev else "", rec)
(cond / crel).write_text("# Cond\n\n## Decisions\n\n" + cond_item("D1", "A if the probe passes, else B", True)
                         + cond_item("D2", "A", False) + cond_item("D3", "A if the probe passes, else B", False))
git("add", ".", cwd=cond)
git("commit", "-q", "-m", "open", cwd=cond)
helmlib.repo_tops = lambda: {"demo": [cond]}
ckey = "demo@%s:%s" % (branch, crel)
_, cf = helmlib.doc_decisions(k, (cond / crel).read_text(), {"D1", "D2", "D3"})
assert list(cf["D1"]["tier"])[:2] == ["yours", "conditional"] and list(cf["D2"]["tier"])[:2] == ["yours", "unmarked"], cf
assert list(cf["D3"]["tier"]) == ["yours", "conditional", "unmarked"], cf
cstate = {"drained": {}, "receipts": {}}
crows = [({"id": "c-" + i, "kind": "answer", "key": ckey + "#" + i, "hash": cf[i]["hash"], "text": "= recommended"},
          True, "Sam", "demo", branch, crel, i) for i in ("D1", "D2", "D3")]
h._drain_doc_saves(ckey, crows, cstate, time.time())
assert cstate["receipts"]["c-D1"]["state"] in ("committed", "pushed"), cstate
assert cstate["receipts"]["c-D2"]["state"] == "refused" and "unmarked" in cstate["receipts"]["c-D2"]["why"], cstate
# an unmarked conditional is refused as an unmarked plain pick is
assert cstate["receipts"]["c-D3"]["state"] == "refused" and "unmarked" in cstate["receipts"]["c-D3"]["why"], cstate
canswers = {i["id"]: (i["answer"] or "").strip() for i in k.parse(git("show", "%s:%s" % (branch, crel), cwd=cond))[1]}
assert "recommended" in canswers["D1"] and not canswers["D2"] and not canswers["D3"], canswers
# held-worktree drain takes a reversible conditional and refuses an unmarked one too
hcond = root / "cond-held"
git("init", "-q", "-b", branch, str(hcond), cwd=root)
(hcond / "docs").mkdir()
(hcond / crel).write_text("# Cond\n\n## Decisions\n\n" + cond_item("D1", "A if the probe passes, else B", True)
                          + cond_item("D3", "A if the probe passes, else B", False))
git("add", ".", cwd=hcond)
git("commit", "-q", "-m", "open", cwd=hcond)
_, hcf = helmlib.doc_decisions(k, (hcond / crel).read_text(), {"D1", "D3"})
hcstate = {"drained": {}, "receipts": {}}
hcrows = [({"id": "hc-" + i, "kind": "answer", "key": ckey + "#" + i, "hash": hcf[i]["hash"], "text": "= recommended"},
           True, "Sam", "demo", branch, crel, i) for i in ("D1", "D3")]
prev_ask, prev_hail = h._ask_mod, h._hail_holder
h._ask_mod, h._hail_holder = (lambda: ask), (lambda *a: "hailed")
try:
    h._drain_held_worktree(hcond, {"session": "sess-cond"}, ckey, hcrows, hcstate, time.time())
finally:
    h._ask_mod, h._hail_holder = prev_ask, prev_hail
assert hcstate["receipts"]["hc-D1"]["state"] == "pending" and hcstate["receipts"]["hc-D3"]["state"] == "refused" and "unmarked" in hcstate["receipts"]["hc-D3"]["why"], hcstate
print("  ok   the drain takes a conditional pick's = recommended as written; an unmarked item's, conditional or not, still waits for the owner")

# The landing review's picks: this branch's feedback left in a sibling on another branch is taken by this branch's
# apply, and a prune's `<file>.<pid>` leftover is no batch (only BATCH_PREFIX names one).
rel = "docs/adopt.md"
(repo / rel).write_text("# Adopt\n\n## Open feedback\n")
git("add", rel)
git("commit", "-q", "--only", "-m", "a doc for the sibling case", "--", rel)
sib = root / "sib"
git("worktree", "add", "-q", "-b", "claude/test/sib", str(sib))
ask.add_pending(sib, rel, "feedback", "words left in a sibling", "Sam", event="adopted", kind="feedback", branch=branch)
ask.add_pending(sib, rel, "feedback", "the sibling's own words", "Sam", event="sib-own", kind="feedback")
ghost = p.with_name(p.name + ".999")
ghost.write_text(json.dumps({"kind": "feedback", "branch": branch, "rel": rel, "item": "feedback", "line": "pruned",
                             "event": "pruned-ghost", "from": "Sam"}) + "\n")
# ASK_NO_ADOPT (a launcher's scripted apply in a worktree it throws away): a sibling's row stays where it is
env["ASK_NO_ADOPT"] = "1"
try:
    apply()
finally:
    env.pop("ASK_NO_ADOPT")
assert event_count("adopted") == 0, git("log", "--format=%B")
assert "adopted" in [json.loads(x)["event"] for x in ask.pending_file(sib).read_text().splitlines()]
print("  ok   ASK_NO_ADOPT=1 leaves a sibling's rows of this branch where they are")
out = apply()
assert "took 1 feedback row" in out, out
assert event_count("adopted") == 1 and event_count("pruned-ghost") == 0, (out, git("status", "--short"), p.read_text() if p.exists() else None)
sib_rows = [json.loads(x) for x in ask.pending_file(sib).read_text().splitlines()]
assert [r["event"] for r in sib_rows] == ["sib-own"], sib_rows
assert ghost.exists() and not list(p.parent.glob(ask.BATCH_PREFIX + "*"))
ghost.unlink()
assert not k.landing_feedback(repo)
print("  ok   a sibling's rows of this branch are taken and applied once; its own stay; a prune leftover is no batch")

# Round 2's review: a journaled row in a sibling is taken and its journal retired; a sibling that will not lock and a
# batch cut mid-character end no apply; a same-day line identical to one in the doc is no proof the write landed.
ask.add_pending(sib, rel, "feedback", "journaled words", "Sam", event="journaled", kind="feedback", branch=branch)
sib_journal = ask.pending_file(sib).parent / "feedback-writes" / "journaled.json"
sib_journal.parent.mkdir(exist_ok=True)
sib_journal.write_text("{}")
apply()
assert event_count("journaled") == 1 and not sib_journal.exists()
print("  ok   a journaled row in a sibling on another branch is taken, applied once, and its journal retired")
sib_claude = ask.pending_file(sib).parent
ask.add_pending(sib, rel, "feedback", "kept with the sib's own", "Sam", event="in-locked", kind="feedback", branch=branch)
for f in sib_claude.glob("*.lock"):
    f.unlink()   # a lock file the folder's mode then forbids creating
sib_claude.chmod(0o555)
try:
    enqueue("own-past-a-locked-sibling")
    out = apply()
    assert event_count("own-past-a-locked-sibling") == 1, out
    assert "not read" in out or "not taken" in out, out
finally:
    sib_claude.chmod(0o755)
apply()
assert event_count("in-locked") == 1
print("  ok   a sibling whose intake will not lock ends no apply: this tree's own row applies")
p.parent.joinpath(ask.BATCH_PREFIX + "cut").write_bytes(b'{"line": "caf\xc3\n')
enqueue("own-past-a-cut-batch")
apply()
assert event_count("own-past-a-cut-batch") == 1 and not list(p.parent.glob(ask.BATCH_PREFIX + "*"))
print("  ok   a batch cut mid-character is skipped line by line: later applies go on")
original = "x\n**Sam, 2026-11-27:** ok\n\nlater\n"
proposed = original + "**Sam, 2026-11-27:** ok\n\n"
assert not ask.journal_block_in(original, proposed, original.encode())
assert ask.journal_block_in(original, proposed, proposed.encode())
print("  ok   a same-day line identical to one in the doc counts as written only once it stands once more")
PY
# The landing's review, round 1: a failed feedback commit after which HEAD moves, a doc renamed after the drain,
# and a doc keel cannot read each end on their own; none holds the intake or the landing for good.
python3 - "$B" "$T" <<'PY'
import importlib.machinery
import json
import os
import subprocess
import sys
from pathlib import Path

b, root = map(Path, sys.argv[1:])
ask = importlib.machinery.SourceFileLoader("ask_heal", str(b / "ask")).load_module()
k = ask.memo()
env = {key: os.environ[key] for key in ("HOME", "REGATTA_CONFIG", "GIT_CONFIG_GLOBAL")}
env.update(PATH="/usr/bin:/bin", PYTHONDONTWRITEBYTECODE="1")
branch, rel = "claude/test/heal", "docs/d.md"

def fresh(name):
    repo = root / name
    subprocess.run(["git", "init", "-q", "-b", branch, str(repo)], check=True, capture_output=True, timeout=20)
    (repo / "docs").mkdir()
    (repo / rel).write_text("# Design\n\n## Open feedback\n")
    (repo / "other.txt").write_text("x\n")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "init")
    return repo

def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True,
                          timeout=20).stdout.strip()

def apply(repo):
    return subprocess.run([sys.executable, "-B", str(b / "ask"), "apply"], cwd=repo, env=env, capture_output=True,
                          text=True, check=True, timeout=30).stdout

# The launcher's apply (wharf-runs' answerapply.py, answer-road-redo S3) takes the owner's answers alone: a feedback row
# beside one stays pending for the run, whose own apply commits it after the answer.
launcher = b.parent.parent / "wharf-runs/bin/answerapply.py"
if launcher.is_file():
    repo = fresh("launcher")
    (repo / "docs/fire.md").write_text("# Fire\n\n- **D1 — Which?**\n  - A — a\n  - B — b\n\n  Reversible: yes\n\n"
                                       "  ➤ Recommended: A\n\n  ➤ Answer:\n")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "a doc for the launcher's case")
    ask.add_pending(repo, "docs/fire.md", "D1", "Relayed from Sam (Sam, chat, 2026-11-27): B", "Sam")
    ask.add_pending(repo, rel, "feedback", "Words.", "Sam", event="ev-beside", kind="feedback")
    fired = subprocess.run([sys.executable, "-B", str(launcher), "--ask", str(b / "ask"), "--repo", str(repo), "--branch",
                            branch, "--worktree", str(repo)], env=env, capture_output=True, text=True, timeout=60)
    assert (fired.returncode, fired.stdout.splitlines()[-1:]) == (0, ["applied D1 docs/fire.md"]), fired
    assert "Relayed" not in fired.stdout, fired.stdout
    assert "(Sam, chat, 2026-11-27): B" in git(repo, "show", "HEAD:docs/fire.md")
    assert "Board-Event:" not in git(repo, "log", "--format=%B")
    apply(repo)
    assert "Board-Event: ev-beside" in git(repo, "log", "-1", "--format=%B")
    print("  ok   the launcher's apply takes an answer and leaves the feedback row beside it to the run's own apply")

# a failed commit leaves the journal; the session then commits its own work
repo = fresh("heal-moved")
ask.add_pending(repo, rel, "feedback", "Words.", "Sam", event="ev-moved", kind="feedback")
hook = repo / ".git/hooks/pre-commit"
hook.write_text("#!/bin/sh\nexit 1\n")
hook.chmod(0o755)
assert "kept for bin/ask apply" in apply(repo)
assert ask.feedback_journal(repo, "ev-moved").exists()
hook.unlink()
(repo / "other.txt").write_text("y\n")
git(repo, "commit", "-q", "-am", "the session's own work")
out = apply(repo)
assert "applied docs/d.md feedback" in out, out
assert git(repo, "log", "--format=%B").count("Board-Event: ev-moved") == 1
assert not ask.feedback_journal(repo, "ev-moved").exists() and k.landing_feedback(repo) == []
assert "Words." in (repo / rel).read_text()
print("  ok   a failed feedback commit heals once HEAD moves: applied once, journal and landing hold gone")

# the journal's proposed text reached HEAD by another commit (a checkpoint after the failed one)
repo = fresh("heal-taken")
ask.add_pending(repo, rel, "feedback", "Taken.", "Sam", event="ev-taken", kind="feedback")
hook = repo / ".git/hooks/pre-commit"
hook.write_text("#!/bin/sh\nexit 1\n")
hook.chmod(0o755)
apply(repo)
hook.unlink()
(repo / rel).write_bytes(ask.json.loads(ask.feedback_journal(repo, "ev-taken").read_text())["proposed"].encode())
git(repo, "commit", "-q", "-am", "checkpoint")
apply(repo)
assert (repo / rel).read_text().count("Taken.") == 1 and k.landing_feedback(repo) == []
assert not ask.feedback_journal(repo, "ev-taken").exists()
print("  ok   a journal whose proposed text HEAD holds already counts as applied, never appended twice")

# the doc renamed after the drain
repo = fresh("heal-renamed")
ask.add_pending(repo, rel, "feedback", "Gone.", "Sam", event="ev-gone", kind="feedback")
git(repo, "mv", rel, "docs/e.md")
git(repo, "commit", "-q", "-m", "rename")
out = apply(repo)
assert "its doc is gone at HEAD) — dropped" in out, out
assert "no pending answers" in apply(repo) and k.landing_feedback(repo) == []
print("  ok   feedback for a doc gone at HEAD is dropped with a line, not held for good")
kept = repo / ".git/claude" / ask.FEEDBACK_DROPPED
assert "its words are kept in %s" % kept in out, out
row = ask.json.loads(kept.read_text().splitlines()[-1])
assert row["line"] == "Gone." and row["event"] == "ev-gone" and "gone at HEAD" in row["why"], row
assert not kept.name.startswith(ask.BATCH_PREFIX) and k.landing_feedback(repo) == []
print("  ok   a dropped feedback's words are kept whole in feedback-dropped.jsonl, which no batch reader takes")

# a batch apply cannot read stays for the next apply, never unlinked with the read ones (the landing review, round 1)
repo = fresh("batch-unreadable")
locked = repo / ".git/claude" / (ask.BATCH_PREFIX + "zzz")
locked.parent.mkdir(parents=True, exist_ok=True)
locked.write_text(ask.json.dumps({"rel": rel, "item": "feedback", "line": "Locked.", "kind": "feedback",
                                  "event": "ev-locked"}) + "\n")
locked.chmod(0)
try:
    if ask.os.access(str(locked), ask.os.R_OK):
        print("  skip a batch apply cannot read: this login reads a mode-0 file (root)")
    else:
        out = apply(repo)
        assert "batch unreadable" in out and locked.exists(), out
        locked.chmod(0o600)
        apply(repo)
        assert not locked.exists() and (repo / rel).read_text().count("Locked.") == 1
        print("  ok   a batch apply cannot read stays for the next apply, which takes it once readable")
finally:
    if locked.exists():
        locked.chmod(0o600)

# an answer row for a doc keel cannot read, beside feedback for another doc
repo = fresh("heal-poison")
bad = repo / "docs/bad.md"
bad.write_text("# Bad\n\n- **D1 — one?**\n  - A — a\n\n  ➤ Answer:\n\n- **D1 — twice?**\n  - A — a\n\n  ➤ Answer:\n")
git(repo, "add", ".")
git(repo, "commit", "-q", "-m", "bad doc")
ask.add_pending(repo, "docs/bad.md", "D1", "Relayed from Sam (Sam, chat, 2026-11-26): A", "Sam")
ask.add_pending(repo, rel, "feedback", "Still lands.", "Sam", event="ev-after", kind="feedback")
out = apply(repo)
assert "the doc does not read" in out and "applied docs/d.md feedback" in out, out
assert git(repo, "log", "--format=%B").count("Board-Event: ev-after") == 1 and k.landing_feedback(repo) == []
print("  ok   a row for a doc keel cannot read is dropped with a line; the batch's later feedback still applies")

# an apply stopped after its journalled write, before its commit (the round-2 review's probes)
STOP_AT_COMMIT = r"""
import importlib.machinery, sys
from types import SimpleNamespace
a = importlib.machinery.SourceFileLoader("ask_child", sys.argv[1]).load_module()
real = a.git
def git(top, *args, **kw):
    if args and args[0] == "commit":
        raise KeyboardInterrupt("interrupted")
    return real(top, *args, **kw)
a.git = git
a.cmd_apply(SimpleNamespace(plan=None, gen=None, answer=None, no_commit=False))
"""

def stopped_write(repo, words, eid):
    (repo / rel).write_text("# Design\n\nIntro.\n\n## Open feedback\n")
    git(repo, "commit", "-q", "-am", "intro")
    ask.add_pending(repo, rel, "feedback", words, "Sam", event=eid, kind="feedback")
    subprocess.run([sys.executable, "-B", "-c", STOP_AT_COMMIT, str(b / "ask")], cwd=repo, env=env,
                   capture_output=True, text=True, timeout=30)
    assert (repo / rel).read_text().count(words) == 1 and ask.feedback_journal(repo, eid).exists()

# the stopped write committed beside the session's own edit of the same doc: settled, never appended twice
repo = fresh("heal-beside")
stopped_write(repo, "Unique words.", "ev-beside")
(repo / rel).write_text((repo / rel).read_text().replace("Intro.", "Intro, edited by the session."))
git(repo, "commit", "-q", "-am", "checkpoint: the session's turn")
apply(repo)
assert (repo / rel).read_text().count("Unique words.") == 1, (repo / rel).read_text()
assert not ask.feedback_journal(repo, "ev-beside").exists() and k.landing_feedback(repo) == []
print("  ok   a stopped write committed beside other edits of its doc settles: the feedback stands once")

# HEAD moved through a commit that left the doc out: the stopped write resumes and commits, once
repo = fresh("heal-left-out")
stopped_write(repo, "Resumed words.", "ev-left-out")
(repo / "other.txt").write_text("y\n")
git(repo, "commit", "-q", "-m", "the session commits another file only", "--", "other.txt")
assert "applied docs/d.md feedback" in apply(repo)
assert git(repo, "log", "--format=%B").count("Board-Event: ev-left-out") == 1
assert (repo / rel).read_text().count("Resumed words.") == 1 and k.landing_feedback(repo) == []
print("  ok   a stopped write after HEAD moved without the doc resumes on the new HEAD: committed once, hold gone")

# an answer the doc will not take (its block runs into prose): dropped with a line, the batch's later rows apply
repo = fresh("heal-stop")
(repo / "docs/s.md").write_text("# D\n\n- **D1 — x?**\n  - A — a\n  - B — b\n\n  Reversible: yes\n\n  ➤ Recommended: A\n\n"
                                "  ➤ Answer:\n\n- **D2 — y?**\n  - A — a\n  - B — b\n\n  Reversible: yes\n\n"
                                "  ➤ Recommended: A\n\n  ➤ Answer:\n\nProse below the list with no heading.\n")
git(repo, "add", ".")
git(repo, "commit", "-q", "-m", "a list ending in prose")
ask.add_pending(repo, "docs/s.md", "D2", "Relayed from Sam (Sam, chat, 2026-11-27): B", "Sam")
ask.add_pending(repo, "docs/s.md", "D1", "Relayed from Sam (Sam, chat, 2026-11-27): A", "Sam")
out = apply(repo)
assert "the doc does not take the answer" in out and "applied docs/s.md D1" in out, out
assert "no pending answers" in apply(repo)
print("  ok   an answer the doc will not take is dropped with a line; the apply ends and later rows apply")

# a `t` that is no time in seconds dates by today, never a kept row or a crash
today = __import__("datetime").date.today().isoformat()
for bad in (1.7e12, 1e20, -5, True, "x"):
    assert ask.feedback_day({"t": bad}) == today, bad
assert ask.feedback_day({"t": int(__import__("time").mktime((2026, 11, 3, 12, 0, 0, 0, 0, -1)))}) == "2026-11-03"
print("  ok   a held row's day is its Save's; a time that is not one in seconds reads as today")

# held feedback carries the Save's own date, never the day a later run applies it (the fix round's review)
repo = fresh("dated")
saved_t = int(__import__("time").mktime((2026, 11, 3, 12, 0, 0, 0, 0, -1)))
ask.add_pending(repo, rel, "feedback", "Dated words.", "Sam", t=saved_t, event="ev-dated", kind="feedback")
assert "applied docs/d.md feedback" in apply(repo)
assert ", 2026-11-03:** Dated words." in (repo / rel).read_text(), (repo / rel).read_text()
print("  ok   held feedback is dated by its Save, not by the apply")

# a doc reached through a link out of the worktree: dropped with a line, never kept to hold the landing for good
repo = fresh("linked")
outside = root / "linked-docs"
outside.mkdir()
(outside / "d.md").write_text("# Design\n\n## Open feedback\n")
git(repo, "rm", "-q", "-r", "docs")
(repo / "docs").symlink_to(outside)
git(repo, "add", "docs")
git(repo, "commit", "-q", "-m", "docs as a link")
ask.add_pending(repo, rel, "feedback", "Through a link.", "Sam", event="ev-linked", kind="feedback")
out = apply(repo)
assert "resolves outside this worktree) — dropped" in out, out
assert "no pending answers" in apply(repo) and k.landing_feedback(repo) == []
assert "Through a link." not in (outside / "d.md").read_text()
print("  ok   feedback whose doc resolves out of the worktree is dropped with a line, not held for good")

# a CRLF checkout reads clean in status and is HEAD's doc as a checkout writes it: feedback applies, never held for good
# (the finish review, 2026-11-29)
repo = fresh("crlf")
(repo / ".gitattributes").write_text("*.md text eol=crlf\n")
git(repo, "add", ".gitattributes")
git(repo, "commit", "-q", "-m", "crlf docs")
(repo / rel).unlink()
git(repo, "checkout", "--", rel)
assert b"\r\n" in (repo / rel).read_bytes() and not git(repo, "status", "--porcelain")
ask.add_pending(repo, rel, "feedback", "Over CRLF.", "Sam", event="ev-crlf", kind="feedback")
out = apply(repo)
assert "applied docs/d.md feedback" in out, out
assert "Over CRLF." in git(repo, "show", "HEAD:" + rel) and k.landing_feedback(repo) == []
assert b"\n" not in (repo / rel).read_bytes().replace(b"\r\n", b"")
ask.add_pending(repo, rel, "feedback", "Again over CRLF.", "Sam", event="ev-crlf-2", kind="feedback")
out = apply(repo)
assert "applied docs/d.md feedback" in out, out
assert "Again over CRLF." in git(repo, "show", "HEAD:" + rel) and k.landing_feedback(repo) == []
print("  ok   feedback applies on a CRLF checkout whose doc reads clean, a second Save too (its own endings kept)")

# a store row in a batch an interrupted apply left is pruned with the canonical file's, never replayed (the same review)
repo = fresh("batch-prune")
pf = ask.add_pending(repo, rel, "D1", "B", "skipper", unattended=True, k="key-dead")
pf.rename(pf.parent / (ask.BATCH_PREFIX + "dead"))
ask.add_pending(repo, rel, "D1", "A", "skipper", unattended=True, k="key-live")
(pf.parent / (ask.BATCH_PREFIX + "mixed")).write_text(pf.read_text())
pf.unlink()
ask.add_pending(repo, rel, "D1", "B", "skipper", unattended=True, k="key-dead")
with (pf.parent / (ask.BATCH_PREFIX + "mixed")).open("a") as f:
    f.write(pf.read_text())
pf.unlink()
ask.stored_prune(repo, {"key-live"})
left = sorted(x.name for x in pf.parent.glob("pending-answers*"))
assert left == [ask.BATCH_PREFIX + "mixed"], left
rows = [json.loads(x) for x in (pf.parent / (ask.BATCH_PREFIX + "mixed")).read_text().splitlines()]
assert [r["k"] for r in rows] == ["key-live"], rows
assert not list(pf.parent.glob(".prune-*"))
print("  ok   a pruned store row is dropped from an abandoned batch too; a live one stays")

# The finish review's pick A: a feedback row whose hold path (a landing's `finishing` marker) stands is never written,
# judged under the intake lock; keel's landing read of the branch's own intake waits for that lock, so an append that
# judged the marker before it stood is seen.
import fcntl
import threading
import time
hold = root / "finishing-marker"
hold.touch()
p = ask.pending_file(repo)
before = p.read_text() if p.exists() else ""
assert ask.add_pending(repo, rel, "feedback", "held by the marker", "Sam", event="held-marker", kind="feedback",
                       branch=branch, hold_if=hold) is None
assert (p.read_text() if p.exists() else "") == before
hold.unlink()
for f in [p] + list(p.parent.glob(ask.BATCH_PREFIX + "*")):
    f.unlink(missing_ok=True)
assert not k.landing_feedback(repo)
seen = {}
with ask.pending_lock(repo) as q:
    reader = threading.Thread(target=lambda: seen.setdefault("rows", k.landing_feedback(repo)))
    reader.start()
    time.sleep(0.5)
    assert reader.is_alive() and "rows" not in seen, seen
    with q.open("a") as fh:
        fh.write(json.dumps({"t": 1, "rel": rel, "item": "feedback", "line": "appended under the lock", "from": "Sam",
                             "event": "under-lock", "kind": "feedback", "branch": branch}) + "\n")
reader.join(20)
assert any(rel in x for x in seen.get("rows", [])), seen
q.unlink()
print("  ok   a feedback row is held while a landing's marker stands, and keel's landing read waits for the intake lock")
PY
