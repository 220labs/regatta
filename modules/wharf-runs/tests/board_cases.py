#!/usr/bin/env python3
"""helm-board-ux S5's cases for the board land: boardsign's verifier and autofinish-run's `--by board` road, each
refusal a case. test_autofinish_run.sh builds the scratch repo, HOME and config dir, then runs this:

    python3 board_cases.py <bin dir> <primary> <scratch dir>

The passkey is a stand-in (board_fixture.py: openssl's P-256 keys); GitHub is a stub file (AUTOFINISH_API_STUB) and
`pr` a stand-in (AUTOFINISH_PR) that records its argv. git, the ledger and the verifier are real. Prints one
`ok`/`FAIL` line per case and exits 1 on any failure."""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

B, R, T = (os.path.abspath(a) for a in sys.argv[1:4])
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "regatta" / "tests"))
import own_config   # noqa: E402 — HOME and REGATTA_CONFIG must lie under the suite's scratch
own_config.own(T, "test_autofinish_run.sh")
sys.path.insert(0, str(HERE))
import board_fixture as bf  # noqa: E402

S = Path(T) / "board"
S.mkdir(exist_ok=True)
# a config dir of these cases' own, copied from the suite's (links stay links): the overlay marker below makes the core
# ask for every overlay key, which the suite's other cases must never meet
CFG = S / "config"
shutil.copytree(os.environ["REGATTA_CONFIG"], str(CFG), symlinks=True)
os.environ["REGATTA_CONFIG"] = str(CFG)
sys.path.insert(0, os.path.join(os.path.dirname(B), "lib"))
import core_path  # noqa: E402
sys.path.insert(0, core_path.hooks())
import common  # noqa: E402
bs = common.load_source("boardsign", os.path.join(B, "boardsign.py"))

fails = 0


def check(name, got, want):
    global fails
    ok = got == want if not callable(want) else want(got)
    print("  %s %s%s" % ("ok  " if ok else "FAIL", name, "" if ok else ": got [%s]" % (got,)))
    fails += not ok


def has(name, got, part):
    check(name, got, lambda g: part in str(g or ""))


owner, other = bf.Key(S, "owner"), bf.Key(S, "other")
OV = bf.overlay(S / "overlay", [owner.word])
bf.config(CFG, OV, [owner.word])
HEAD = "1453de6aa0f3c5b7e1d2a4c6b8d0e2f4a6c8e0b2"
F = {"repo": "test/repo", "branch": "claude/laptop/2026-11-24-board", "pr": 7, "head": HEAD}
GD = S / "ledger-gd"
GD.mkdir(exist_ok=True)
now = int(time.time())

print("== boardsign: the verifier, at the start and at the re-judge")
good = bf.signed(F, "land-0001", now, owner)
check("the owner's key, user verified, this PR at this head", bs.judge(common, GD, F, good, at_start=True), None)
has("the token road alone: no assertion", bs.judge(common, GD, F, dict(good, assertion=None), at_start=True), "no passkey signature")
has("a room event never lands", bs.judge(common, GD, F, dict(good, road="room"), at_start=True), "room event never lands")
has("another key's signature under the pinned id", bs.judge(common, GD, F, bf.signed(F, "land-0001", now, other, cred=owner.cred), at_start=True), "bad signature")
has("another key's signature under its own id", bs.judge(common, GD, F, bf.signed(F, "land-0001", now, other), at_start=True), "not pinned")
has("a same-named repo's", bs.judge(common, GD, dict(F, repo="other/repo"), good, at_start=True), "signed for another land")
has("a moved head", bs.judge(common, GD, dict(F, head="f3fe37df00112233445566778899aabbccddeeff"), good, at_start=True), "signed for another land")
has("another PR", bs.judge(common, GD, dict(F, pr=8), good, at_start=True), "signed for another land")
old = bf.signed(F, "land-0002", now - 600, owner)
has("older than five minutes at the start", bs.judge(common, GD, F, old, at_start=True), "stale")
has("user present, not verified", bs.judge(common, GD, F, bf.signed(F, "land-0001", now, owner, flags=bf.UP), at_start=True), "UV unset")
has("signed on another origin", bs.judge(common, GD, F, bf.signed(F, "land-0001", now, owner, origin="https://evil.example"), at_start=True), "another origin")
has("signed inside a cross-origin frame", bs.judge(common, GD, F, bf.signed(F, "land-0001", now, owner, cross=True), at_start=True), "another origin")
check("an IP origin is no localhost", bool(bs.ORIGIN_RE.match("http://127.0.0.1:8377")), False)
has("the re-judge: no start judged this land", bs.judge(common, GD, F, good, at_start=False), "no board start judged")
bs.note(GD, "land-0001", "started", pr=7, head=HEAD)
has("an id judged here before is refused at the start", bs.judge(common, GD, F, good, at_start=True), "judged here before")
check("the re-judge passes the started id", bs.judge(common, GD, F, good, at_start=False), None)
bs.note(GD, "land-0002", "started", pr=7, head=HEAD)
check("older than five minutes passes the re-judge inside its window", bs.judge(common, GD, F, old, at_start=False), None)
days = bf.signed(F, "land-0004", now - 3 * 86400, owner)
bs.note(GD, "land-0004", "started", pr=7, head=HEAD)
has("days old: refused at the re-judge too (no standing yes)", bs.judge(common, GD, F, days, at_start=False), "stale")
fresh = bf.signed(F, "land-0005", now, owner)
bs.note(GD, "land-0005", "started", pr=7, head=HEAD)
bs.note(GD, "land-0005", "refused", pr=7, head=HEAD, why="the required check is still running")
has("a land refused once is never replayed from its file", bs.judge(common, GD, F, fresh, at_start=False), "refused once")
stale_start = bf.signed(F, "land-0006", now, owner)
with open(GD / "claude" / bs.LEDGER, "a") as f:
    f.write(json.dumps({"id": "land-0006", "state": "started", "pr": 7, "head": HEAD, "t": now - 2 * bs.REJUDGE_AGE}) + "\n")
has("a start older than the re-judge's window", bs.judge(common, GD, F, stale_start, at_start=False), "no board start judged")
check("claim: the first start of an id writes its row", bs.claim(GD, "land-0007", pr=7, head=HEAD), True)
check("claim: a second start of that id writes nothing", bs.claim(GD, "land-0007", pr=7, head=HEAD), False)
has("the re-judge of a moved head", bs.judge(common, GD, dict(F, head="f3fe37df00112233445566778899aabbccddeeff"), good, at_start=False), "signed for another land")
bs.note(GD, "land-0001", "landed", pr=7, head=HEAD)
has("an id landed before is refused at the re-judge", bs.judge(common, GD, F, good, at_start=False), "landed already")

print("== the pinned key: the overlay's committed line, never the config dir's alone")
bf.overlay(OV, [])
has("a key in the config dir alone", bs.pinned(common)[1], "config dir alone")
has("  so no land verifies", bs.judge(common, GD, F, bf.signed(F, "land-0003", now, owner), at_start=True), "config dir alone")
bf.overlay(OV, [owner.word, other.word])
has("a config dir copy that differs from the overlay's", bs.pinned(common)[1], "differs")
(OV / "bootstrap.sh").write_text("#!/bin/bash\nconfig_values() {\n  cat <<'EOF'\nregatta/board-keys %s\nEOF\n}\n" % owner.word)
has("the overlay's working tree is never read: main's commit is", bs.pinned(common)[1], "differs")
W8 = "A" * 10 + "." + "B" * 43
check("the overlay's config_table heredoc is read (today's shape)",
      bs.committed_words("x() {\n  :\n}\nconfig_table() {\n  cat <<'EOF'\nregatta/owner Sam\nregatta/board-keys %s\nEOF\n}\n"
                         "config_values() {\n  config_table | awk '{ print }'\n}\nEOF\n" % W8), [W8])
check("  and config_values' own heredoc (the older shape)",
      bs.committed_words("config_values() {\n  cat <<'EOF'\nregatta/board-keys %s\nEOF\n}\n" % W8), [W8])
check("  a filter-only config_values reads nothing past its own body",
      bs.committed_words("config_values() {\n  config_table | awk '{ print }'\n}\nlater() {\n  cat <<'EOF'\nregatta/board-keys %s\nEOF\n}\n" % W8), [])
check("  a key after the table's EOF is not the table's",
      bs.committed_words("config_table() {\n  cat <<'EOF'\nregatta/owner Sam\nEOF\n}\nregatta/board-keys %s\nEOF\n" % W8), [])
check("  plain board-keys text is read directly (D3-B)",
      bs.committed_words("# passkeys\nregatta/board-keys %s\n" % W8), [W8])
check("  comments in board-keys are ignored",
      bs.committed_words("# regatta/board-keys %s\n" % W8), [])
check("  a vertical-tab inside a comment never smuggles a board-keys row",
      bs.committed_words("# comment\x0bregatta/board-keys %s\n" % W8, source="board-keys"), [])
check("  a shell function without config_table is not read as plain board-keys",
      bs.committed_words("later() {\n  cat <<'EOF'\nregatta/board-keys %s\nEOF\n}\n" % W8), [])
# D3-B (coding-scope S2): `board-keys` file wins over `bootstrap.sh`, and `values` pins nothing
OV_BK = S / "overlay-bk"
subprocess.run(bf.GIT + ["init", "-q", "-b", "main", str(OV_BK)], check=True)
(OV_BK / "bootstrap.sh").write_text("#!/bin/bash\nexec regatta overlay \"$@\"\n")
(OV_BK / "values").write_text("regatta/owner Sam\nregatta/board-keys %s\n" % owner.word)
subprocess.run(bf.GIT + ["-C", str(OV_BK), "add", "bootstrap.sh", "values"], check=True)
subprocess.run(bf.GIT + ["-C", str(OV_BK), "commit", "-q", "-m", "values only"], check=True)
bf.config(CFG, OV_BK, [owner.word])
has("a regatta/board-keys row in values alone pins nothing (coding-scope S2)", bs.pinned(common)[1], "config dir alone")
(OV_BK / "board-keys").write_text("# empty board-keys\n")
subprocess.run(bf.GIT + ["-C", str(OV_BK), "add", "board-keys"], check=True)
subprocess.run(bf.GIT + ["-C", str(OV_BK), "commit", "-q", "-m", "empty board-keys"], check=True)
has("  with empty board-keys and row in values, still pins nothing", bs.pinned(common)[1], "config dir alone")
(OV_BK / "board-keys").write_text("# owner passkey\nregatta/board-keys %s\n" % owner.word)
subprocess.run(bf.GIT + ["-C", str(OV_BK), "commit", "-q", "-am", "pin in board-keys"], check=True)
check("  committed in board-keys with a 5-line bootstrap.sh shim: pinned",
      (sorted(bs.pinned(common)[0]), bs.pinned(common)[1]), ([owner.cred], None))
# once board-keys exists on main, an old bootstrap.sh heredoc never shadows it
(OV_BK / "bootstrap.sh").write_text("#!/bin/bash\nconfig_table() {\n  cat <<'EOF'\nregatta/board-keys %s\nEOF\n}\n" % other.word)
(OV_BK / "board-keys").write_text("# cleared\n")
subprocess.run(bf.GIT + ["-C", str(OV_BK), "commit", "-q", "-am", "clear board-keys"], check=True)
bf.config(CFG, OV_BK, [other.word])
has("  once board-keys is present on main, an old heredoc in bootstrap.sh is ignored", bs.pinned(common)[1], "config dir alone")
# a symlink at board-keys is refused rather than read as a plain file
(OV_BK / "board-keys").unlink()
os.symlink("values", str(OV_BK / "board-keys"))
subprocess.run(bf.GIT + ["-C", str(OV_BK), "commit", "-q", "-am", "link board-keys"], check=True)
has("  a symlink at board-keys is refused", bs.pinned(common)[1], "not a plain file")
bf.overlay(OV, [])
bf.config(CFG, OV, [])
has("nothing pinned anywhere", bs.pinned(common)[1], "no passkey is pinned")
bf.config(CFG, OV, ["not-a-word"])
bf.overlay(OV, ["not-a-word"])
has("a word that does not read pins nothing", bs.pinned(common)[1], "does not read")
bf.overlay(OV, [owner.word])
bf.config(CFG, OV, [owner.word])
check("the committed line and its copy agree", (sorted(bs.pinned(common)[0]), bs.pinned(common)[1]), ([owner.cred], None))

print("== autofinish-run --by board: the start, with no session")
BR = F["branch"]
W = S / "wt"
subprocess.run(["git", "-C", R, "worktree", "add", "-q", "-b", BR, str(W), "main"], check=True)
subprocess.run(["git", "-C", str(W), "commit", "-q", "--allow-empty", "-m", "the board's work"], check=True)
TIP = subprocess.run(["git", "-C", str(W), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
FW = dict(F, head=TIP)
stub = S / "api_board.py"
stub.write_text('''import json, os
def api(method, path, body=None, tok=None, timeout=15):
    pr = json.loads(open(os.environ["BOARD_PR"]).read())
    if pr and os.environ.get("BOARD_GH_SLUG"):   # GitHub's own name for the repo, as the PR's base names it
        pr = dict(pr, base={"repo": {"full_name": os.environ["BOARD_GH_SLUG"]}})
    if method == "GET" and "state=open" in path:   # the list's row: GitHub's carries no mergeable, mergeable_state
        return 200, ([{k: v for k, v in pr.items() if k not in ("mergeable", "mergeable_state")}] if pr else [])
    if method == "GET" and path == "/repos/test/repo/pulls/7":
        return 200, pr
    return 404, None
''')
pr_stub = S / "pr"
pr_stub.write_text('''#!/usr/bin/env python3
import json, os, sys
with open(os.environ["BOARD_PR_LOG"], "a") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "cwd": os.getcwd(), "signed": json.load(open(sys.argv[3]))["yes"]["id"]}) + "\\n")
if os.environ.get("BOARD_PR_REFUSE"):
    sys.exit("pr: NOT merged — " + os.environ["BOARD_PR_REFUSE"])
sys.path.insert(0, os.environ["BOARD_BIN"])
import boardsign   # as the real pr notes a landing
boardsign.note(os.popen("git rev-parse --path-format=absolute --git-common-dir").read().strip(), json.load(open(sys.argv[3]))["yes"]["id"], "landed", pr=7)
print("merged [repo#7 (t)](https://github.com/test/repo/pull/7): Pull Request successfully merged")
''')
pr_stub.chmod(0o755)
PRJ, LOG = S / "pr.json", S / "pr.log"
env = dict(os.environ, AUTOFINISH_API_STUB=str(stub), AUTOFINISH_PR=str(pr_stub), BOARD_PR=str(PRJ), BOARD_PR_LOG=str(LOG),
           GH_TOKEN="tok", BOARD_BIN=B)
# the stand-in pr is the tests' (pr_bin drops it for an unattended caller, as for every such stand-in): the suite unsets
# the markers, and these cases do too, so they read the same run by hand
for v in ("BOARD_PR_REFUSE", "CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED"):
    env.pop(v, None)


def pr_is(head=TIP, **kw):
    PRJ.write_text(json.dumps(dict({"number": 7, "state": "open", "draft": False, "mergeable": True, "mergeable_state": "clean",
                                    "head": {"sha": head}, "html_url": "https://github.com/test/repo/pull/7"}, **kw)))


def land(signed, *extra, **envkw):
    f = S / "signed.json"
    f.write_text(json.dumps(signed))
    r = subprocess.run([sys.executable, os.path.join(B, "autofinish-run"), str(W), "--by", "board", "--signed", str(f)] + list(extra),
                       capture_output=True, text=True, env=dict(env, **envkw), timeout=120)
    return r.returncode, (r.stdout + r.stderr).strip()


def calls():
    return [json.loads(l) for l in LOG.read_text().splitlines()] if LOG.exists() else []


GDW_ = subprocess.run(["git", "-C", str(W), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()
CD = subprocess.run(["git", "-C", str(W), "rev-parse", "--path-format=absolute", "--git-common-dir"], capture_output=True, text=True).stdout.strip()
REC = Path(CD) / "claude" / "autofinished"
before = REC.read_text() if REC.exists() else ""
pr_is()
rc, out = land(bf.signed(FW, "land-1001", int(time.time()), owner))
check("a land the owner signed: exit 0", rc, 0)
has("  says it landed, with the PR and head", out, "landed: #7 %s at %s" % (BR, TIP[:8]))
check("  pr merge --board ran once, in the worktree, with the signed land", [(c["argv"][:2], c["cwd"], c["signed"]) for c in calls()],
      [(["merge", "--board"], str(W), "land-1001")])
check("  and the signed file is gone once pr answered: no standing yes in the git dir",
      [p.name for p in Path(GDW_).glob("claude/board-land*")], [])
check("  the ledger holds the start for this head, then the landing", [(r["state"], r.get("head")) for r in bs.ledger_rows(CD) if r["id"] == "land-1001"],
      [("started", TIP), ("landed", None)])
has("  and `autofinished` a launched line", (REC.read_text() if REC.exists() else "")[len(before):], "launched %s #7" % BR)
rc, out = land(bf.signed(FW, "land-1001", int(time.time()), owner))
check("the same land handed on again once it landed: landed, nothing run twice", (rc, len(calls())), (0, 1))
has("  said as already landed", out, "already, by this land")
bs.note(CD, "land-1001b", "started", pr=7, head=TIP)
rc, out = land(bf.signed(FW, "land-1001b", int(time.time()), owner))
check("an id started before and not landed: refused", rc, 3)
has("  an id judged before", out, "judged here before")
rc, out = land(bf.signed(FW, "land-1001c", int(time.time()), owner), CLAUDE_UNATTENDED="1")
check("an unattended caller: refused before anything (its REGATTA_CONFIG could be a trust root of its own)", rc, 2)
has("  said so", out, "an unattended caller never starts one")
n = len(calls())
rc, out = land(bf.signed(FW, "land-1002", int(time.time()) - 600, owner))
has("older than five minutes at the start: refused", (rc, out), "stale")
rc, out = land(dict(bf.signed(FW, "land-1003", int(time.time()), owner), assertion=None))
has("the token road alone: refused", (rc, out), "no passkey signature")
rc, out = land(bf.signed(FW, "land-1004", int(time.time()), other))
has("another key's: refused", (rc, out), "not pinned")
rc, out = land(bf.signed(dict(FW, repo="other/repo"), "land-1005", int(time.time()), owner))
has("a same-named repo's: refused", (rc, out), "signed for another land")
pr_is(head="f3fe37df00112233445566778899aabbccddeeff")
rc, out = land(bf.signed(FW, "land-1006", int(time.time()), owner))
has("a head restacked after the touch: refused", (rc, out), "signed for another land")
rc, out = land(bf.signed(dict(FW, head="f3fe37df00112233445566778899aabbccddeeff"), "land-1007", int(time.time()), owner))
has("signed for the PR's head, the worktree elsewhere: refused", (rc, out), "the worktree is at")
pr_is(mergeable=False, mergeable_state="dirty")
rc, out = land(bf.signed(FW, "land-1008", int(time.time()), owner))
has("a tip that must be rebased first: refused, by /finish alone", (rc, out), "rebase it by /finish")
pr_is(draft=True)
rc, out = land(bf.signed(FW, "land-1009", int(time.time()), owner))
has("a draft: refused", (rc, out), "is a draft")
pr_is()
bf.overlay(OV, [])
rc, out = land(bf.signed(FW, "land-1010", int(time.time()), owner))
has("a key in the config dir alone: refused", (rc, out), "config dir alone")
bf.overlay(OV, [owner.word])
check("  none of those ran pr merge", len(calls()), n)
GDW = subprocess.run(["git", "-C", str(W), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()
STATE = Path(GDW) / "claude" / "autofinish.json"
STATE.parent.mkdir(parents=True, exist_ok=True)
STATE.write_text(json.dumps({"session": "s-keel", "ended": "2026-11-24T00:00:00", "hold": "the keel holds it (--hold)", "keel_hold": True}))
rc, out = land(bf.signed(FW, "land-1011", int(time.time()), owner))
has("a merge: no ship's: held, never merged", (rc, out), "keel said merge: no")
STATE.write_text(json.dumps({"session": "s-live", "started": "2026-11-24T00:00:00"}))
rc, out = land(bf.signed(FW, "land-1012", int(time.time()), owner))
has("a finish run going on the worktree: refused", (rc, out), "a finish run is going")
STATE.unlink()
pr_is(body="the report\n\n" + common.KEEL_NO_NOTE)
rc, out = land(bf.signed(FW, "land-1030", int(time.time()), owner))
has("a merge: no ship landed from a worktree with no record: the PR's mark holds it", (rc, out), "keel said merge: no")
pr_is(title="WIP: helm ui s5 passkey")
rc, out = land(bf.signed(FW, "land-1031", int(time.time()), owner))
has("a ready PR still titled WIP: (no pr ready curated it): refused", (rc, out), "not readied yet")
pr_is(body="the report\n\n" + common.HOLD_NOTE)
rc, out = land(bf.signed(FW, "land-1032", int(time.time()), owner))
has("a PR open_pr opened ready and held (its note in the body): refused", (rc, out), "not readied yet")
pr_is()
check("  still no pr merge", len(calls()), n)
rc, out = land(bf.signed(FW, "land-1013", int(time.time()), owner), BOARD_PR_REFUSE="the required check `check` ended failure on 1234")
check("pr's re-judge refuses: exit 3", rc, 3)
has("  its words on the line", out, "ended failure")
check("  and no signed file left behind", [p.name for p in Path(GDW_).glob("claude/board-land*")], [])
check("  the ledger says refused", [r["state"] for r in bs.ledger_rows(CD) if r["id"] == "land-1013"], ["started", "refused"])
rc, out = land(bf.signed(FW, "land-1018", int(time.time()), owner),
               BOARD_PR_REFUSE="this PR changes 1 path(s) main changed\nMain changed them after the branch forked (D: a.md)\nIf the PR really means it, rerun with --drops-ok.")
check("a refusal of several lines (strays): exit 3", rc, 3)
check("  its headline is the receipt, not its last line", (("NOT merged — this PR changes 1 path" in out), ("--drops-ok" in out)), (True, False))
pr_crash = S / "pr-crash"
pr_crash.write_text('''#!/usr/bin/env python3
import os, sys
print(os.environ.get("BOARD_PR_SAYS") or "Traceback (most recent call last):\\n  KeyError: 'x'", file=sys.stderr)
sys.exit(1)
''')
pr_crash.chmod(0o755)
rc, out = land(bf.signed(FW, "land-1033", int(time.time()), owner), AUTOFINISH_PR=str(pr_crash))
check("pr crashed with no refusal headline: unclear (exit 4), never a refusal", rc, 4)
has("  said unclear", out, "unclear: ")
check("  and the ledger holds no refused row (it may have merged)", [r["state"] for r in bs.ledger_rows(CD) if r["id"] == "land-1033"], ["started"])
rc, out = land(bf.signed(FW, "land-1034", int(time.time()), owner), AUTOFINISH_PR=str(pr_crash),
               BOARD_PR_SAYS="pr: merge unclear — GitHub did not answer the merge in time: read the PR before pressing land again")
check("GitHub did not answer the merge (pr's `merge unclear`): exit 4", rc, 4)
has("  its words on the line", out, "did not answer the merge")
pr_merged_then_failed = S / "pr-late"
pr_merged_then_failed.write_text('''#!/usr/bin/env python3
import json, os, sys
sys.path.insert(0, os.environ["BOARD_BIN"])
import boardsign
s = json.load(open(sys.argv[3]))
cd = os.popen("git rev-parse --path-format=absolute --git-common-dir").read().strip()
boardsign.note(cd, s["yes"]["id"], "landed", pr=7)
print("merged [repo#7 (t)](https://github.com/test/repo/pull/7): ok")
sys.exit("pr: a fetch after the merge timed out")
''')
pr_merged_then_failed.chmod(0o755)
rc, out = land(bf.signed(FW, "land-1016", int(time.time()), owner), AUTOFINISH_PR=str(pr_merged_then_failed))
check("pr merged, then a step after it failed: landed all the same", rc, 0)
has("  its merged line", out, "landed: #7")
rc, out = land(bf.signed(dict(FW, repo="Test/Repo"), "land-1017", int(time.time()), owner), BOARD_GH_SLUG="Test/Repo",
               AUTOFINISH_PR=str(pr_stub))
check("the slug GitHub names (its casing), not the remote's spelling, is the one signed", rc, 0)
rc, out = land(bf.signed(FW, "land-1014", int(time.time()), owner), "--merge")
check("--merge beside --by board: a usage error", rc, 2)
r = subprocess.run([sys.executable, os.path.join(B, "autofinish-run"), str(W), "--by", "board"], capture_output=True, text=True, env=env, timeout=60)
check("--by board with no --signed: a usage error", r.returncode, 2)
n2 = len(calls())
rc, out = land(bf.signed(FW, "land-1015", int(time.time()), owner), "--dry")
check("--dry: verified, nothing run", (rc, len(calls()), "land-1015" in json.dumps(bs.ledger_rows(CD))), (0, n2, False))
subprocess.run(["git", "-C", R, "worktree", "remove", "--force", str(W)], check=True)
print("board cases: %s" % ("all ok" if not fails else "%d FAILED" % fails))
sys.exit(1 if fails else 0)
