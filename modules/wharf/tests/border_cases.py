"""Cases for `scopes border` (cr-s2-redo S8), run by test_scopes.sh with the tool's path: each of its three counts at 0
and at 1, an open scope's rows never counted, no name or path printed, and a registry or a log that does not read said
in one line with exit 1. Every tree is synthetic, in a scratch folder of its own."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

TOOL, MODULES = sys.argv[1], Path(__file__).resolve().parents[2]
fails = 0


def check(got, want, label):
    global fails
    print("  ok   " + label if got == want else f"  FAIL {label}: expected {want!r}, got {got!r}")
    fails += got != want


def stamp(ago):
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(time.time() - ago))


with tempfile.TemporaryDirectory(prefix="border-") as tmp:
    T = Path(tmp).resolve()
    P, CFG, LOGS, BOX = T / "projects", T / "cfg", T / "logs", T / "sp" / "outbox"
    for d in ("node-know", "node-know-base", "node-know-base-priv", "layer", "node-all", "zz-new", "node-unlisted"):
        (P / d).mkdir(parents=True)
    for d in (P / "group" / "zz-deep" / ".git", CFG / "regatta"):
        d.mkdir(parents=True)
    (CFG / "regatta" / "projects").write_text(f"{P}\n")
    (CFG / "regatta" / "log-dir").write_text(f"{LOGS}\n")
    REG = T / "repos.json"
    REG.write_text(json.dumps({
        "repos": {"node-know": {}, "node-know-base": {}, "node-know-base-priv": {}, "layer": {}, "node-all": {}},
        "scopes": {"sec": {"file": "s.code-workspace", "confidential": True,
                           "repos": ["node-know", "node-know-base-priv", "node-unlisted", "*zz-*"]},
                   "pub": {"file": "p.code-workspace", "confidential": True, "repos": ["node-all"],
                           "sheep": {"publish": "all", "team": "crew"}},
                   "open": {"file": "o.code-workspace", "repos": ["layer", "node-know-base"]}}}))
    ENV = {k: v for k, v in os.environ.items()
           if not k.startswith(("CLAUDE", "REGATTA", "ATTENTION", "GIT_", "XDG_", "SESSIONPIPE", "SHEEP"))}
    ENV.update(HOME=str(T), REGATTA_CONFIG=str(CFG), REGATTA_HOME=str(MODULES.parent),
               CLAUDE_REPOS_JSON=str(REG), SESSIONPIPE_STATE=str(T / "sp"))

    def run(*args, at=None, **env):
        r = subprocess.run([sys.executable, TOOL, "border", *args], capture_output=True, text=True, timeout=120,
                           env={**ENV, **env}, cwd=at or T)
        return r.returncode, r.stdout, r.stderr

    said = []

    def counts(**env):
        """(exit code, the number each line opens with); every output is kept for the no-name case."""
        code, out, err = run(**env)
        said.append(out + err)
        return code, [ln.split()[1] for ln in out.splitlines()]

    def put(path, *rows):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join((r if isinstance(r, str) else json.dumps(r)) + "\n" for r in rows))

    KNOW = str(P / "node-know")
    SLUG = "".join(c if c.isalnum() else "-" for c in KNOW)
    check(counts(), (0, ["0", "0", "0"]), "scopes border: no log, no outbox: three counts of 0, exit 0")

    # attention: every month file; blanked, wordless and open rows are never counted
    quiet = [{"detail": "(confidential)", "cwd": KNOW}, {"detail": "", "cwd": KNOW}, {"cwd": KNOW},
             {"detail": "ls", "cwd": str(P / "layer")}, {"detail": "ls", "cwd": str(P / "node-know-base")}, "{torn", "[1]"]
    put(LOGS / "attention" / "2026-02.jsonl", *quiet)
    put(LOGS / "attention" / "2026-12.jsonl", *quiet)
    check(counts(), (0, ["0", "0", "0"]), "  attention: blanked, empty, open and torn rows: 0")
    put(LOGS / "attention" / "2026-02.jsonl", *quiet, {"detail": "cat plan.md", "cwd": KNOW + "/docs"})
    check(counts(), (0, ["1", "0", "0"]), "  attention: one row with its words, in an old month file: 1")

    # the fence's log: `out` and `out?`, 7 days
    def row(ago, scope, kind):
        return "\t".join([stamp(ago), scope, "hail", "-", "s-1"] + ([kind] if kind else []))
    old, new = 8 * 86400, 3600
    put(LOGS / "fence.log", row(new, "sec", None), row(new, "sec", "in"), row(old, "sec", "out"), row(old, "sec", "out?"),
        row(new, "open", "out"), "not a row", "x\tsec\thail\t-\ts-1\tout")
    check(counts()[1][1], "0", "  fence.log: rows of five fields, `in`, older than 7 days or an open scope's: 0")
    with (LOGS / "fence.log").open("a") as fh:
        fh.write(row(new, "sec", "out") + "\n")
    out = run()[1].splitlines()[1]
    check(out.startswith("border: 1 (1 refused, 0 passed unread) "), True, "  fence.log: one `out` this week: 1")
    with (LOGS / "fence.log").open("a") as fh:
        fh.write(row(new, "sec", "out?") + "\n")
    out = run()[1].splitlines()[1]
    check(out.startswith("border: 2 (1 refused, 1 passed unread) "), True, "  and one `out?` beside it, told apart")

    # the outbox: a file naming the node in more than status, 7 days
    status = {"type": "session.started", "data": {"source": "startup"}, "session": {"cwd": KNOW}}
    cc = BOX / "claude-code"
    put(cc / "status.jsonl", status)
    put(cc / "sibling.jsonl", {"type": "turn", "data": {"text": f"see {KNOW}-base/a, {KNOW}ledge, {KNOW}_old, {SLUG}x/y,"
                                                              f" {SLUG}-base/x.jsonl and {SLUG}-base."}})
    put(cc / "all.jsonl", {"type": "turn", "data": {"text": f"see {P}/node-all/a.md"}})
    put(cc / "old.jsonl", {"type": "turn", "data": {"text": KNOW}})
    os.utime(cc / "old.jsonl", (time.time() - old,) * 2)
    put(cc / "s.seq", KNOW)
    check(counts()[1][2], "0", "  outbox: status alone, a sibling's name, a scope that publishes all, a file past 7 days: 0")
    for label, text in (("its folder", f"see {KNOW}/plan.md"), ("in another case", f"see {KNOW.upper()}/plan.md"),
                        ("its transcripts' slug", f"in {SLUG}/x.jsonl"),
                        ("a removed worktree's slug", f"in {SLUG}--claude-worktrees-x/x.jsonl"),
                        ("its folder from the home folder", "see ~" + KNOW[len(str(T)):] + "/plan.md"),
                        ("its folder before a full stop", f"the plan is in {KNOW}."),
                        ("its folder in Markdown's underscores", f"_{KNOW}_"), ("its slug before a full stop", f"in {SLUG}."),
                        ("a repo's slug past an open sibling's", f"in {SLUG}-base-priv/x.jsonl"),
                        ("a checkout its glob takes, not in the registry", f"see {P}/zz-new/plan.md"),
                        ("one a level down that its glob takes", f"see {P}/group/zz-deep/plan.md"),
                        ("an entry with no registry row", f"see {P}/node-unlisted/plan.md")):
        put(cc / "turn.jsonl", status, {"type": "turn", "data": {"text": text}}, {"type": "turn", "data": {"text": text}})
        check(counts()[1][2], "1", f"  outbox: a turn that names {label}: 1 file, whatever its lines")
    put(cc / "turn.jsonl", '{"torn": "' + KNOW)
    check(counts()[1][2], "1", "  outbox: a torn line that names it is no status event")
    (cc / "turn.jsonl").unlink()
    put(BOX / "codex" / "c.jsonl", status)
    check(counts()[1][2], "1", "  outbox: another harness has no status road: its status-shaped line counts")
    (T / "xdg").mkdir()
    (T / "sp").rename(T / "xdg" / "sessionpipe")
    check(counts(SESSIONPIPE_STATE="", XDG_STATE_HOME=str(T / "xdg"))[1][2], "1",
          "  with no SESSIONPIPE_STATE the outbox is the XDG state folder's")

    # a folder now gone, outside the projects folder: whose it was cannot be told, so it is said beside the count
    TREE = T / "orca" / "w1"
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
    for args in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "i"], ["worktree", "add", "-q", str(TREE), "-b", "w1"]):
        subprocess.run([*git, "-C", KNOW, *args], check=True, env=ENV, capture_output=True)
    put(LOGS / "attention" / "2026-02.jsonl", *quiet, {"detail": "cat plan.md", "cwd": str(TREE)})
    XBOX = T / "xdg" / "sessionpipe" / "outbox"
    (XBOX / "codex" / "c.jsonl").unlink()
    away = {"type": "session.started", "data": {"source": "startup"}, "session": {"cwd": str(TREE)}}
    put(XBOX / "claude-code" / "tree.jsonl", away, {"type": "turn", "data": {"text": "hi"}, "session": {"cwd": str(TREE)}})
    put(XBOX / "claude-code" / "tree-status.jsonl", away)
    X = {"SESSIONPIPE_STATE": "", "XDG_STATE_HOME": str(T / "xdg")}
    check(counts(**X), (0, ["1", "2", "1"]), "  a worktree outside the projects folder, while it is there: a row and a file")
    TREE.rename(T / "moved")
    subprocess.run([*git, "-C", KNOW, "worktree", "prune"], check=True, env=ENV, capture_output=True)
    code, out, err = run(**X)
    said.append(out + err)
    lines = out.splitlines()
    check((code, lines[0].startswith("border: 0 (and 1 from a folder now gone, not placed) "),
           lines[2].startswith("border: 0 (and 1 of a session in a folder now gone, not placed) ")), (0, True, True),
          "  and once it is gone: neither placed nor passed over in silence, a status session's file left out")

    # sessionpipe writes the home folder as `~`, and a session may move: judged alike wherever the command runs
    def turn(cwd):
        return {"type": "turn", "data": {"text": "hi"}, "session": {"cwd": cwd}}
    (XBOX / "claude-code" / "tree.jsonl").unlink()
    for label, rows, want in (("a folder that is there, written with ~", [turn("~" + str(P / "layer")[len(str(T)):])], "border: 0 sess"),
                              ("one that is gone, written with ~", [turn("~" + str(TREE)[len(str(T)):])], "border: 0 (and 1 of"),
                              ("a session that moved into one now gone", [turn(str(P / "layer")), turn(str(TREE))],
                               "border: 0 (and 1 of")):
        put(XBOX / "claude-code" / "moved.jsonl", *rows)
        got = [run(at=at, **X)[1].splitlines()[2] for at in ("/", P / "layer")]
        check([g.startswith(want) for g in got], [True, True], f"  {label}: the same from / and from a repo")
    put(XBOX / "claude-code" / "moved.jsonl", {**turn(str(P / "layer")), "data": {"input": {"cwd": str(TREE)}}})
    check(run(**X)[1].splitlines()[2].startswith("border: 0 sess"), True, "  a tool's own `cwd` input is no session folder")

    # the file is judged whole: named on a status line, with more than status from there on
    def began(cwd):
        return {**status, "session": {"cwd": cwd}}
    for label, rows, want in (("named by its start alone, then a turn from an open repo", [began(KNOW), turn(str(P / "layer"))], "1"),
                              ("a turn from an open repo, then status alone from the scope", [turn(str(P / "layer")), began(KNOW)], "0")):
        put(XBOX / "claude-code" / "moved.jsonl", *rows)
        check(counts(**X)[1][2], want, f"  outbox: {label}: {want}")
    put(XBOX / "claude-code" / "moved.jsonl", '{"type": "x", "session": {"cwd": "/a\\x"}}')
    put(XBOX / "claude-code" / "turn.jsonl", turn(KNOW))
    check(counts(**X), (0, ["0", "2", "1"]), "  outbox: a damaged folder in one file leaves the others counted")
    (XBOX / "claude-code" / "moved.jsonl").unlink()

    # a checkout a glob takes, not in the registry: its linked worktree outside the projects folder is the scope's too
    LOOSE, FAR = P / "zz-new", T / "orca" / "w2"
    for args in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "i"], ["worktree", "add", "-q", str(FAR), "-b", "w2"]):
        subprocess.run([*git, "-C", LOOSE, *args], check=True, env=ENV, capture_output=True)
    put(XBOX / "claude-code" / "turn.jsonl", turn(str(FAR)))
    check(counts(**X)[1][2], "1", "  outbox: a session in the linked worktree of a checkout only a glob takes")
    for args in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "i"], ["worktree", "add", "-q", str(P / "zz-lay"), "-b", "w3"]):
        subprocess.run([*git, "-C", P / "layer", *args], check=True, env=ENV, capture_output=True)
    put(XBOX / "claude-code" / "turn.jsonl", turn(str(P / "layer")))
    check(counts(**X)[1][2], "0", "  outbox: an open repo whose linked worktree the glob takes stays open")
    if os.geteuid():   # root reads every folder
        (P / "group").chmod(0o300)
        code, out, err = run(**X)
        (P / "group").chmod(0o755)
        said.append(out + err)
        check((code, out.splitlines()[2].startswith("border: not counted (PermissionError) ")), (1, True),
              "  outbox: a group folder that cannot be listed, under a scope with a glob: not counted")

    # an absolute glob takes a repo the registry lists, and a projects folder that cannot be listed is no empty one
    glob = json.loads(REG.read_text())
    glob["scopes"]["sec"]["repos"] = [f"{P}/node-kno[w]"]
    glob["scopes"]["open"]["repos"] = ["layer"]
    (T / "glob.json").write_text(json.dumps(glob))
    put(XBOX / "claude-code" / "turn.jsonl", {"type": "turn", "data": {"text": f"see {KNOW}/plan.md"}})
    check(counts(CLAUDE_REPOS_JSON=str(T / "glob.json"), **X)[1][2], "1", "  outbox: a listed repo an absolute glob takes")
    if os.geteuid():   # root reads every folder
        P.chmod(0o300)
        code, out, err = run(**X)
        P.chmod(0o755)
        said.append(out + err)
        check((code, out.splitlines()[2].startswith("border: not counted (PermissionError) ")), (1, True),
              "  outbox: a projects folder that cannot be listed: not counted")

    # faults: said, never read as 0, and nothing named
    (LOGS / "fence.log").unlink()
    (LOGS / "fence.log").mkdir()
    code, out, err = run()
    said.append(out + err)
    check((code, out.splitlines()[1].startswith("border: not counted (IsADirectoryError) ")), (1, True),
          "  a log that does not read: said as not counted, exit 1, the others still counted")
    (LOGS / "attention").rename(T / "kept")
    (LOGS / "attention").symlink_to(T / "nowhere")
    (T / "sp").mkdir()
    (T / "sp" / "outbox").symlink_to(T / "nowhere")
    code, out, err = run()
    said.append(out + err)
    check((code, [ln.split(" (")[0] for ln in out.splitlines()]), (1, ["border: not counted"] * 3),
          "  a log or an outbox linked to a place that is away: not counted, never 0")
    if os.geteuid():   # root reads every folder
        (LOGS / "attention").unlink()
        (T / "kept").rename(LOGS / "attention")
        LOGS.chmod(0)
        code, out, err = run()
        LOGS.chmod(0o755)
        said.append(out + err)
        check((code, out.startswith("border: not counted (PermissionError) ")), (1, True),
              "  a log folder this login may not open: not counted, on Python 3.14 too")
    names = ("node-", "zz-", "layer", "sec ", "open ", str(T), "plan.md")
    check([w for s in said for w in names if w in s], [], "  no output names a scope, a repo or a path")
    torn = T / "torn.json"
    torn.write_text('{"repos": {')
    check(run(CLAUDE_REPOS_JSON=str(torn)), (1, "border: the registry does not read, so nothing was counted\n", ""),
          "  a torn registry: one line, exit 1")
    check(run(CLAUDE_REPOS_JSON=str(T / "none.json")), (1, "border: no registry here, so nothing was counted\n", ""),
          "  no registry: one line, exit 1, never three zeros")
    check(run("now")[0], 2, "  an argument it does not take: the usage, exit 2")
sys.exit(1 if fails else 0)
