"""Wake regressions, run by evolve-pass.sh inside its complete-pass fixture."""
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import find_core  # noqa: E402
sys.path.insert(0, str(Path(find_core.hooks()).parent / "tests"))
import own_config  # noqa: E402
import land_baseline  # noqa: E402
own_config.own(Path(sys.argv[2]), "evolve-pass.sh")   # first: run by itself, it refuses its caller's config dir
D, T, P, L = map(Path, sys.argv[1:])
E = D / "bin/evolve"
C = Path(os.environ["REGATTA_CONFIG"])
baseline = L / "aurora/evolve/manifests/regatta.complete.json"
current = baseline.with_name("regatta.json")
registry = C / "repos.json"
verdict = L / "ops-verdicts.jsonl"
people = C / "helm/people"
profile, misfires = C / "aurora/scopes/regatta.json", L / "wake-misfires.jsonl"
saved = {p: p.read_bytes() if p.exists() else None for p in (baseline, registry, verdict, people, profile, misfires)}
repo, forge = P / "regatta-repo", T / "forge"
txdir = Path(os.environ["HOME"]) / ".claude/projects" / re.sub(r"[^A-Za-z0-9]", "-", str(repo))
txdir.mkdir(parents=True, exist_ok=True)
transcript = txdir / "wake-regression.jsonl"


def command(*args, codes=(0,)):
    r = subprocess.run(list(map(str, args)), capture_output=True, text=True, timeout=90)
    assert r.returncode in codes, (args, r.returncode, r.stdout, r.stderr)
    return r


def git(path, *args):
    return command("git", "-C", path, *args)


def opening(*args, codes):
    """A pass's opening run. Once FORGE stands, an off-yard member's origin is the bare repo there, not GitHub's."""
    if not forge.is_dir():
        return command(E, *args, codes=codes)
    stub = "sys.path.insert(0, %r); import evolve_baseline as b; b.addresses = lambda m, reg: ['%s/' + common.repo_key(m) + '.git']"
    return inside(stub % (str(D / "lib"), forge), *args, codes=codes)


def opened(label, code=3, sources=(), changed=()):
    r = opening("open", "regatta", "--day", "2026-11-07", "--quiet-exit", "--json", codes=(0, 3))
    m = dict(json.loads(current.read_text()), why=json.loads(current.with_name("regatta.why.json").read_text())["why"])
    assert (r.returncode, m["changed_sources"], m["changed"]) == (code, list(sources), list(changed)), (label, r.stdout, m)
    print("  ok  " + label)
    return m


def opened_changes():
    opening("open", "regatta", "--day", "2026-11-07", "--quiet-exit", "--json", codes=(0, 3))
    return json.loads(current.read_text())["changed"]


def settle():
    opening("coverage", "--scope", "regatta", "--open", codes=(0, 1))
    command(E, "coverage", "--scope", "regatta", "--promote")
    land_baseline.land(baseline, repo)


def judged(scope, *args):
    r = command(E, "coverage", "--scope", scope, "--json", "--no-record", *args, codes=(0, 1))
    return json.loads(r.stdout)["scopes"][0], r.stderr


def inside(setup, *args, codes=(0,)):
    """evolve's main() in its own process, SETUP run first against the core's modules."""
    code = ("import sys; sys.path.insert(0, %r); import common, transcript\n%s\n"
            "ev = common.load_source('evolve_inside', %r); rc = ev.main(sys.argv[1:])\n"
            "print('reads', globals().get('reads'), file=sys.stderr); sys.exit(rc)" % (find_core.hooks(), setup, str(E)))
    return command(sys.executable, "-c", code, *args, codes=codes)


def append(row):
    with verdict.open("a") as fh:
        fh.write(json.dumps(row) + "\n")


def quiet_desk():
    """The desk's verdicts, one of another scope alone: a file with no row is no reading (S8)."""
    verdict.write_text(json.dumps({"repo": "film-prod", "ts": time.time()}) + "\n")


try:
    quiet_desk()
    people.write_text("collaborators\n")
    settle()
    opened("a verdict file with no row of the scope permits quiet")
    append({"repo": "film-prod", "ts": 4102444800})
    opened("another scope's verdict row leaves changed_sources empty")
    prior = json.loads(current.read_text())["source_hashes"]["people"]
    os.utime(people, None)
    m = opened("touching people leaves changed_sources empty")
    assert m["source_hashes"]["people"] == prior
    people.write_text("changed collaborators\n")
    m = opened("a changed people list wakes no scope: it holds names, not waits")
    assert m["source_hashes"]["people"] != prior
    rows = [
        {"type": "user", "origin": {"kind": "human"}, "message": {"content":
            "You are an unattended session started by dispatch on buildbox"}},
        {"type": "assistant", "message": {"content": []}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "content": "finished"}]}},
    ]
    transcript.write_text("\n".join(map(json.dumps, rows)) + "\n")
    opened("launcher-only sessions and tool results permit quiet")
    for lead in ("Dispatch's start merge could not merge origin/main (0123) into claude/h/x: a.py"
                 " conflict. You are its merge run: unattended, so decide",
                 "A vendor build's launcher (codex) could not merge origin/main (0123) into claude/h/x: a.py"
                 " conflict. You are its merge run: unattended, so decide",
                 "A vendor build's builder (codex) could not commit or check its work on claude/h/x"):
        rows[0]["message"]["content"] = "merge-x\n\n" + lead
        transcript.write_text("\n".join(map(json.dumps, rows)) + "\n")
        opened("a launcher's remedy run preserves quiet (%s)" % lead[:40])
    rows[0]["message"]["content"] = (
        "<command-message>aurora</command-message><command-name>/aurora</command-name>"
        "<command-args>dream --scope regatta</command-args>")
    rows[1]["message"] = {"model": "<synthetic>", "content": [{"type": "text", "text": "API Error"}]}
    transcript.write_text("\n".join(map(json.dumps, rows)) + "\n")
    opened("a failed raw dream retry is a weekly launcher, no owner session")
    retry = rows[0]["message"]["content"]
    ide = "<ide_opened_file>Opened README.md</ide_opened_file>"
    for label, content, code in (
        ("IDE context alone preserves quiet", ide, 3),
        ("IDE context before a failed raw retry preserves quiet", ide + "\n" + retry, 3),
        ("IDE text blocks before a retry preserve quiet", [
            {"type": "text", "text": ide}, {"type": "text", "text": retry}], 3),
        ("IDE context does not suppress a real owner prompt", ide + "\nFix the broken button", 0),
        ("an unterminated IDE block fails safe", "<ide_opened_file>Opened README.md", 0),
    ):
        rows[0]["message"]["content"] = content
        transcript.write_text("\n".join(map(json.dumps, rows)) + "\n")
        opened(label, code, ("sessions",) if code == 0 else ())
    rows[0]["message"]["content"] = retry
    summary = {"type": "user", "isCompactSummary": True, "message": {"content":
        "This session is being continued from a previous conversation"}}
    rows.append(summary)
    transcript.write_text("\n".join(map(json.dumps, rows)) + "\n")
    opened("a launcher-only session's automatic compaction preserves quiet")
    owner = {"type": "user", "origin": {"kind": "human"}, "message": {"content": "Fix the broken button"}}
    rows.append(owner)
    transcript.write_text("\n".join(map(json.dumps, rows)) + "\n")
    opened("an owner prompt after compaction wakes the scope", 0, ("sessions",))
    rows[-2:] = [owner, summary]
    transcript.write_text("\n".join(map(json.dumps, rows)) + "\n")
    opened("compaction does not erase an earlier owner prompt", 0, ("sessions",))
    del rows[-2:]
    queued = {"type": "attachment", "attachment": {"type": "queued_command", "commandMode": "prompt",
              "origin": {"kind": "human"}, "prompt": "/aurora dream --scope regatta"}}
    rows.append(queued)
    transcript.write_text("\n".join(map(json.dumps, rows)) + "\n")
    opened("a queued human launcher prompt preserves quiet")
    queued["attachment"]["prompt"] = ide
    transcript.write_text("\n".join(map(json.dumps, rows)) + "\n")
    opened("queued IDE context alone preserves quiet")
    queued["attachment"]["prompt"] = ide + "\n/aurora dream --scope regatta"
    transcript.write_text("\n".join(map(json.dumps, rows)) + "\n")
    opened("a queued launcher with IDE context preserves quiet")
    queued["attachment"]["prompt"] = [{"type": "text", "text": "Fix the broken button"}]
    transcript.write_text("\n".join(map(json.dumps, rows)) + "\n")
    opened("a queued human text-block prompt wakes the scope", 0, ("sessions",))
    queued["attachment"]["prompt"].insert(0, {"type": "text", "text": ide})
    transcript.write_text("\n".join(map(json.dumps, rows)) + "\n")
    opened("queued IDE context does not suppress a real text-block prompt", 0, ("sessions",))
    queued["attachment"]["origin"]["kind"] = "peer"
    transcript.write_text("\n".join(map(json.dumps, rows)) + "\n")
    opened("a queued peer prompt preserves quiet")
    queued["attachment"]["origin"]["kind"] = "human"
    queued["attachment"]["prompt"] = "Fix the broken button"
    transcript.write_text("\n".join(map(json.dumps, rows)) + "\n")
    opened("a queued human string prompt wakes the scope", 0, ("sessions",))
    rows.pop()
    rows.append({"type": "user", "origin": {"kind": "human"}, "message": {"content": "Fix the broken button"}})
    transcript.write_text("\n".join(map(json.dumps, rows)) + "\n")
    opened("an owner follow-up to a launch wakes the scope", 0, ("sessions",))
    for kind, source in (
        ("image", {"type": "base64", "media_type": "image/png", "data": "eA=="}),
        ("document", {"type": "text", "media_type": "text/plain", "data": "report"}),
    ):
        block = {"type": kind, "source": source}
        for context, content in (("alone", [block]), ("with IDE context", [{"type": "text", "text": ide}, block])):
            rows[-1] = {"type": "user", "origin": {"kind": "human"}, "message": {"content": content}}
            transcript.write_text("\n".join(map(json.dumps, rows)) + "\n")
            opened("a human %s %s wakes the scope" % (kind, context), 0, ("sessions",))
            rows[-1] = {"type": "attachment", "attachment": {"type": "queued_command",
                        "origin": {"kind": "human"}, "prompt": content}}
            transcript.write_text("\n".join(map(json.dumps, rows)) + "\n")
            opened("a queued human %s %s wakes the scope" % (kind, context), 0, ("sessions",))
        rows[-1] = {"type": "user", "origin": {"kind": "peer"}, "message": {"content": [block]}}
        transcript.write_text("\n".join(map(json.dumps, rows)) + "\n")
        opened("a peer's %s preserves quiet" % kind)
        rows[-1] = {"type": "attachment", "attachment": {"type": "queued_command",
                    "origin": {"kind": "peer"}, "prompt": [block]}}
        transcript.write_text("\n".join(map(json.dumps, rows)) + "\n")
        opened("a queued peer's %s preserves quiet" % kind)
        rows[-1] = {"type": "user", "origin": {"kind": "human"}, "message": {"content": [
            {"type": "tool_result", "content": [block]}]}}
        transcript.write_text("\n".join(map(json.dumps, rows)) + "\n")
        opened("a tool-result %s preserves quiet" % kind)
        for flag in ("isMeta", "isSidechain", "isCompactSummary"):
            rows[-1] = {"type": "user", "origin": {"kind": "human"}, flag: True, "message": {"content": [block]}}
            transcript.write_text("\n".join(map(json.dumps, rows)) + "\n")
            opened("a %s %s record preserves quiet" % (flag, kind))
    card = {"type": "user", "message": {"content": [{"type": "tool_result", "content": "B"}]},
            "toolUseResult": {"questions": [{"question": "Which?"}], "answers": {"Which?": "B"}}}
    refusal = "The user doesn't want to proceed with this tool use. The tool use was rejected."
    said = refusal + " To tell you how to proceed, the user said:\nuse the other API"

    def refused(text, **flags):
        return {"type": "user", **flags, "message": {"content": [{"type": "tool_result", "is_error": True, "content": text}]}}
    for label, row, code in (("a call refused with the owner's words wakes the scope", refused(said), 0),
                             ("the same words in text blocks wake the scope", refused([{"type": "text", "text": said}]), 0),
                             ("a call refused without words preserves quiet", refused(refusal), 3),
                             ("a subagent's refused call preserves quiet", refused(said, isSidechain=True), 3),
                             ("an answered question card in a launched session wakes the scope", card, 0),
                             ("an unanswered question card preserves quiet", {**card, "toolUseResult": {"answers": {}}}, 3),
                             ("a subagent's card preserves quiet", {**card, "isSidechain": True}, 3)):
        rows[-1] = row
        transcript.write_text("\n".join(map(json.dumps, rows)) + "\n")
        opened(label, code, ("sessions",) if code == 0 else ())
    # a core from before a name evolve needs: one line and exit 2 where it is needed, and other verbs still run
    for gone, args, code in (("transcript.machine_start", ("coverage", "--scope", "regatta", "--no-record"), 2),
                             ("transcript.machine_start", ("schema", "finding"), 0),
                             ("common.repo_clones_on", ("coverage", "--scope", "regatta", "--no-record"), 2)):
        r = inside("mod, name = %r.split('.'); delattr(__import__(mod), name)" % gone, *args, codes=(code,))
        assert code == 0 or "predates %s: update" % gone in r.stderr, r.stderr
        print("  ok  %s beside a core without %s exits %d" % (args[0], gone, code))
    transcript.write_text('{"type":')
    opened("a torn transcript line fails safe", 0, ("sessions",))
    transcript.unlink()
    append({"repo": "regatta-repo", "ts": time.time()})
    opened("a new member verdict wakes", 0, ("ops-verdicts",))
    since_now = dt.datetime.now(dt.timezone.utc).isoformat()
    m = judged("regatta", "--since", since_now)[0]
    assert "ops-verdicts" not in (m.get("manifest") or m)["changed_sources"], m
    print("  ok  --since judges a member verdict by its own time")
    prior_since = verdict.read_text()
    append({"repo": "film-prod", "ts": time.time() + 60})
    append({"repo": "film-prod"})
    m = judged("regatta", "--since", since_now)[0]
    assert "ops-verdicts" not in (m.get("manifest") or m)["changed_sources"], m
    verdict.write_text(prior_since)
    append({"repo": "regatta-repo", "ts": time.time() + 60})
    m = judged("regatta", "--since", since_now)[0]
    assert "ops-verdicts" in (m.get("manifest") or m)["changed_sources"], m
    verdict.write_text(prior_since)
    append({"repo": "regatta-repo"})
    m = judged("regatta", "--since", since_now)[0]
    assert "ops-verdicts" in (m.get("manifest") or m)["changed_sources"], m
    verdict.write_text(prior_since)
    print("  ok  --since wakes on future-stamped and undated member verdicts, not another scope's")
    settle()
    opened("a complete pass consumes its own verdict rows")
    append({"repo": "example/logbook", "target": "film-prod", "ts": time.time()})
    opened("a logbook verdict targeting another scope preserves quiet")
    append({"repo": "example/logbook", "target": "regatta-repo", "ts": time.time()})
    opened("a logbook verdict targeting a member wakes the scope", 0, ("ops-verdicts",))
    settle()
    opened("a complete pass consumes the affected member's verdict")
    append({"repo": "regatta-repo", "target": "film-prod", "ts": time.time()})
    opened("a matching verdict repo still wakes when its target is elsewhere", 0, ("ops-verdicts",))
    settle()
    prior_verdicts = verdict.read_text()
    append({"repo": "example/logbook", "target": ["regatta-repo"], "ts": time.time()})
    opened("a malformed verdict target fails safe", 0, ("ops-verdicts",))
    verdict.write_text(prior_verdicts)
    append({"repo": str(repo), "ts": time.time()})
    opened("a member verdict named by its absolute path wakes the scope", 0, ("ops-verdicts",))
    settle()
    with verdict.open("a") as fh:
        fh.write("{torn\n")
    opened("a malformed shared JSONL line fails safe", 0, ("ops-verdicts",))
    settle()
    opened("a complete pass consumes a malformed shared line")
    quiet_desk()
    settle()

    # The fixture origin alone receives the vendor commit. The yard's local heads never move.
    origin, vendor = T / "wake-origin.git", T / "wake-vendor"
    command("git", "clone", "--bare", repo, origin)
    git(repo, "remote", "add", "origin", origin)
    git(repo, "update-ref", "refs/remotes/origin/claude/seen", "HEAD")
    opened("a new remote ref to work already seen locally preserves quiet")
    command("git", "clone", origin, vendor)
    git(vendor, "switch", "-c", "claude/x")
    (vendor / "vendor.txt").write_text("vendor work\n")
    git(vendor, "add", "vendor.txt")
    git(vendor, "commit", "-m", "vendor work")
    git(vendor, "push", "origin", "claude/x")
    heads = git(repo, "for-each-ref", "--format=%(objectname)", "refs/heads").stdout
    opened("an origin-only vendor commit blocks quiet", 0, (), ("git",))
    assert heads == git(repo, "for-each-ref", "--format=%(objectname)", "refs/heads").stdout
    settle()
    opened("a complete pass consumes the remote refs set")
    git(vendor, "switch", "--detach", "main")
    (vendor / "evolve").mkdir(exist_ok=True)
    (vendor / "evolve/remote.md").write_text("pass records\n")
    git(vendor, "add", "evolve/remote.md")
    git(vendor, "commit", "-m", "records only")
    git(vendor, "push", "origin", "HEAD:refs/heads/claude/records")
    opened("remote records-only commits preserve quiet")
    b = json.loads(baseline.read_text())
    for heads in b["refs"].values():
        heads.append("1" * 40)
    baseline.write_text(json.dumps(b))
    land_baseline.land(baseline, repo)
    opened("a baseline head since pruned preserves quiet")

    prof = json.loads(profile.read_text()) if profile.exists() else {}
    prof["sources"] = prof.get("sources", []) + [{"id": "misfires", "lens": "reliability", "kind": "path",
                                                  "at": "{log}/wake-misfires.jsonl", "wakes": True}]
    profile.parent.mkdir(parents=True, exist_ok=True)
    profile.write_text(json.dumps(prof))
    misfires.write_text("{}\n")
    settle()
    opened("a profile's own source, once consumed, preserves quiet")
    misfires.write_text("{}\n{}\n")
    opened("a profile's own source with no reader wakes the scope", 0, ("misfires",))
    profile.unlink()
    if saved[profile] is not None:
        profile.write_bytes(saved[profile])
    settle()

    reg = json.loads(registry.read_text())
    forge.mkdir()
    command("git", "clone", "--bare", origin, forge / "off-yard-app.git")
    reg["repos"]["off-yard-app"] = {"hosts": ["other-yard"]}
    reg["scopes"]["regatta"]["repos"].append("off-yard-app")
    reg["scopes"]["remote-only"] = {"repos": ["off-yard-app"]}
    registry.write_text(json.dumps(reg))
    settle()
    m = opened("an off-yard member whose host has no usage here is never quiet", 0, ("off-yard-calls",))
    assert m["why"] == ["off-yard calls unseen: no day file here from other-yard"], m["why"]
    print("  ok  the reason names the host unseen, never new records")
    calls = L / "other-yard/calls"
    calls.mkdir(parents=True)
    opened("  nor with a folder of its that holds no day file", 0, ("off-yard-calls",))
    dayfile = calls / (dt.date.today().isoformat() + ".csv")
    dayfile.write_text("project,calls\nfilm-prod,1\n")
    settle()
    r = command(E, "coverage", "--scope", "regatta", "--json", "--no-record", codes=(0, 1))
    cells = json.loads(r.stdout)["scopes"][0]["cells"]
    assert next(c for c in cells if c["source"] == "repo-git")["state"] == "observed"
    opened("a member excluded by clone policy does not block quiet")
    r = command(E, "coverage", "--scope", "remote-only", "--json", "--no-record", codes=(0, 1))
    cells = json.loads(r.stdout)["scopes"][0]["cells"]
    assert all(c["state"] == "not_applicable" for c in cells if c["source"] in ("repo-git", "agents-md", "todo"))
    print("  ok  an entirely off-yard source is not_applicable")
    old_day = dt.date.today() - dt.timedelta(days=20)
    late = dayfile.with_name(old_day.isoformat() + ".csv")
    late.write_text("project,session,calls,last\noff-yard-app,s9,1,%sT12:00:00+00:00\n" % old_day.isoformat())
    m = opened("a day file sent here 20 days late still wakes the member's scope", 0, ("off-yard-calls",))
    late.unlink()
    stalled = dayfile.with_name((dt.date.today() - dt.timedelta(days=2)).isoformat() + ".csv")   # a FIFO no one writes: a read that never returns
    os.mkfifo(stalled)
    r = inside("import os; sys.path.insert(0, %r); import evolve_wakes; evolve_wakes.CALLS_BOUND = 1" % str(Path(E).parent.parent / "lib"),
               "coverage", "--scope", "regatta", "--json", "--no-record", codes=(0, 1))
    stalled.unlink()
    assert "off-yard-calls" in json.loads(r.stdout)["scopes"][0]["manifest"]["changed_sources"], r.stdout
    assert "no answer in 1 s" in r.stderr, r.stderr
    print("  ok  a data folder that never answers is unseen in one line, and does not hold the run")
    command(sys.executable, "-c", '''
import os, signal, sys
sys.path[:0] = sys.argv[1:]
import evolve_wakes as w
signal.signal(signal.SIGCHLD, signal.SIG_IGN)
assert all(w.bounded(lambda: "d", 30) == "d" for _ in range(300)), "an answer lost"
fds = (1, 2) + os.pipe()
def held():
    out = []
    for fd in fds:
        try:
            st = os.fstat(fd)
            out.append([st.st_dev, st.st_ino])
        except OSError:
            pass
    return out
mine = held()
assert len(mine) == 4 and not [x for x in w.bounded(held, 30) if x in mine], "the child holds a descriptor"
''', find_core.hooks(), D / "lib")
    print("  ok  the bounded child: every answer kept where SIGCHLD is ignored, none of the caller's descriptors held")
    reg["scopes"]["mounted"] = {"repos": ["off-yard-app", "/qz-mount/app"]}
    registry.write_text(json.dumps(reg))
    r = inside("import os; real = os.stat\ndef stat(p, *a, **k):\n    if 'qz-mount' in str(p):\n"
               "        print('LOOKED', file=sys.stderr)\n    return real(p, *a, **k)\nos.stat = stat",
               "coverage", "--scope", "regatta", "--json", "--no-record", codes=(0, 1))
    assert "LOOKED" not in r.stderr, r.stderr
    del reg["scopes"]["mounted"]
    registry.write_text(json.dumps(reg))
    print("  ok  a scope's run looks up no other scope's member")
    dayfile.write_text("project,calls\nfilm-prod,2\n")
    opened("another scope's off-yard calls do not wake the scope")
    dayfile.write_text("project,calls\nfilm-prod,2\noff-yard-app,1\n")
    opened("the off-yard member's day CSV wakes the scope", 0, ("off-yard-calls",))
    settle()
    os.utime(dayfile, None)
    opened("touching a consumed day file preserves quiet")
    dayfile.write_text("project,calls,session,title\noff-yard-app,1,s1,\n")
    settle()
    dayfile.write_text("project,calls,session,title\nfilm-prod,4,s9,\noff-yard-app,1,s1,Named later\n")
    opened("a retitled or reordered usage row preserves quiet")
    dayfile.write_text("project,calls,session,title\noff-yard-app,1,s1,\noff-yard-app/web,2,s2,\n")
    opened("work in an off-yard member's subfolder wakes the scope", 0, ("off-yard-calls",))
    settle()
    reg["repos"]["off-yard-app/nested"] = {"hosts": ["other-yard"]}
    registry.write_text(json.dumps(reg))
    settle()
    dayfile.write_text(dayfile.read_text() + "off-yard-app/nested/web,2,s3,\n")
    opened("a nested repo's rows are its own")
    settle()
    mover = P / "mover"
    command("git", "init", mover)
    for name in ("AGENTS.md", "TODO.md"):
        (mover / name).write_text("x\n")
    git(mover, "add", "-A")
    git(mover, "commit", "-m", "start")
    reg["repos"]["mover"] = {}
    reg["scopes"]["regatta"]["repos"].append("mover")
    registry.write_text(json.dumps(reg))
    settle()
    git(mover, "commit", "--allow-empty", "-m", "unseen")
    mover.rename(T / "mover-gone")
    command("git", "clone", "--bare", T / "mover-gone", forge / "mover.git")
    reg["repos"]["mover"] = {"hosts": ["other-yard"]}
    registry.write_text(json.dumps(reg))
    opened("a member that left the yard after the baseline is a change once", 0, (), ("git",))
    settle()
    opened("a complete pass consumes the move")
    reg["scopes"]["regatta"]["repos"].remove("mover")
    reg["scopes"]["walled"] = {"repos": ["regatta-repo", str(P / "shut/inner")]}
    (P / "shut/inner").mkdir(parents=True)
    registry.write_text(json.dumps(reg))
    (P / "shut").chmod(0)
    try:
        judged("regatta")
        command(E, "where", "walled")
        print("  ok  another scope's member under an unsearchable folder stops no healthy scope")
    finally:
        (P / "shut").chmod(0o755)
    del reg["scopes"]["walled"]
    registry.write_text(json.dumps(reg))
    settle()
    kept = dayfile.read_text()
    far = "/%s/qz-other/projects/off-yard-app" % "home"   # another login's checkout
    dayfile.write_text(kept + far + "/nested,3,s4,\n")
    opened("a nested repo's rows under another login's home are its own")
    dayfile.write_text(kept + far + "/web,3,s4,\n")
    opened("a member's rows under another login's home wake the scope", 0, ("off-yard-calls",))
    dayfile.write_text("project,calls\noff-yard-app\n")
    opened("an unreadable day CSV fails safe", 0, ("off-yard-calls",))
    settle()
    opened("a complete pass consumes an unreadable day CSV")
    dayfile.write_text("project,calls\n~qz-no-such-user/x,1\n")
    opened("a project label naming no user is a change, never a failed run", 0, ("off-yard-calls",))
    dayfile.write_text("project,calls\noff-yard-app,1\n")
    reg["repos"]["off-yard-app"]["hosts"] = ["other-yard", "other-yard-agy"]
    registry.write_text(json.dumps(reg))
    settle()
    opened("a builder's row is its machine's: no folder of its own is waited for")
    usage = Path(os.environ["USAGE_CONFIG"])
    usage.write_text('{"hosts": null}')
    env_data = os.environ.pop("USAGE_DATA", None)
    opened("a malformed usage.json is a change, never a failed run", 0, ("off-yard-calls",))
    if env_data is not None:
        os.environ["USAGE_DATA"] = env_data
    usage.unlink()
    reg["repos"]["off-yard-app"]["hosts"] = []
    registry.write_text(json.dumps(reg))
    settle()
    opened("a member no host clones is never quiet", 0, ("off-yard-calls",))
    reg["repos"]["off-yard-app"]["hosts"] = ["other-yard"]
    reg["repos"]["clientx-tools"] = {"hosts": ["other-yard"]}
    reg["scopes"]["regatta"]["repos"].append("clientx-tools")
    registry.write_text(json.dumps(reg))
    cell = next(c for c in judged("regatta")[0]["cells"] if c["source"] == "repo-git")
    assert cell["state"] == "inaccessible", cell
    print("  ok  an open off-yard member a confidential word names stays inaccessible")
    # own_word reads it once more, to name the berth: no fence, so it is stood in for here
    r = inside("common.own_word = lambda top: 'berth'\nreads, real = 0, common.read_registry\ndef once(*a, **k):\n    global reads\n    reads += 1\n"
               "    return real(*a, **k) if reads == 1 else (None, True)\ncommon.read_registry = once",
               "coverage", "--scope", "regatta", "--json", "--no-record", codes=(0, 1))
    cell = next(c for c in json.loads(r.stdout)["scopes"][0]["cells"] if c["source"] == "repo-git")
    assert "reads 1\n" in r.stderr and cell["state"] == "inaccessible", (r.stderr, cell)
    print("  ok  the fence is judged on the run's one registry read")
    reg["scopes"]["regatta"]["repos"][-1] = "off-yard-group"
    reg["repos"]["off-yard-group"] = reg["repos"]["off-yard-group/qz-inner"] = {"hosts": ["other-yard"]}
    reg["scopes"]["clientx"]["repos"].append("off-yard-group/qz-inner")
    registry.write_text(json.dumps(reg))
    cell = next(c for c in judged("regatta")[0]["cells"] if c["source"] == "repo-git")
    assert cell["state"] == "inaccessible", cell
    print("  ok  an off-yard member whose folder holds a confidential checkout stays inaccessible")
    reg["scopes"]["clientx"]["repos"].remove("off-yard-group/qz-inner")
    del reg["repos"]["off-yard-group/qz-inner"]
    for entry, state in (("off-yard-group/**", "inaccessible"), ("off-yard-group/*", "inaccessible"), ("off-yard-group/q*/x", "inaccessible"),
                         ("off-yard-group-b/*", "observed"), ("qz-z*", "observed")):
        reg["scopes"]["clientx"]["repos"].append(entry)
        registry.write_text(json.dumps(reg))
        cell = next(c for c in judged("regatta")[0]["cells"] if c["source"] == "repo-git")
        assert cell["state"] == state, (entry, cell)
        reg["scopes"]["clientx"]["repos"].pop()
    reg["repos"]["off-yard-group/qz-inner"] = {"hosts": ["other-yard"]}
    print("  ok  so does one a confidential glob can reach, listed in the registry or not, and no other")
    registry.write_text(json.dumps(reg))
    cell = next(c for c in judged("regatta")[0]["cells"] if c["source"] == "repo-git")
    assert cell["state"] == "observed", cell
    print("  ok  the same member with no confidential checkout inside is watched through its usage")
    node = C / "wharf-runs/nodes/qznode"
    (node / "ssh").mkdir(parents=True)   # a key that is a folder does not read
    cell = next(c for c in judged("regatta")[0]["cells"] if c["source"] == "repo-git")
    (node / "ssh").rmdir()
    node.rmdir()
    assert cell["state"] == "inaccessible", cell
    print("  ok  a node key that does not read hides every off-yard member")
    reg["scopes"]["regatta"]["repos"][-1] = "clientx-tools"
    reg["scopes"]["regatta"]["repos"].remove("clientx-tools")
    m = judged("remote-only")[0]
    assert "its anchor is not cloned on this yard" in (m.get("manifest") or m)["why"], m
    print("  ok  a scope whose anchor is off this yard is never quiet")
    reg["repos"]["off-yard-app"].pop("hosts")
    registry.write_text(json.dumps(reg))
    r = command(E, "coverage", "--scope", "regatta", "--json", "--no-record", codes=(0, 1))
    cells = json.loads(r.stdout)["scopes"][0]["cells"]
    assert next(c for c in cells if c["source"] == "repo-git")["state"] == "inaccessible"
    print("  ok  an expected local clone still missing is inaccessible")

    # policy alone never makes a member off-yard: one cloned here is still watched
    reg["scopes"]["regatta"]["repos"].remove("off-yard-app")
    reg["repos"]["regatta-repo"] = {"hosts": ["other-yard"]}
    reg["repos"]["secret-far"] = {"hosts": ["other-yard"]}
    reg["scopes"]["clientx"]["repos"].append("secret-far")
    registry.write_text(json.dumps(reg))
    settle()
    opened("a member cloned here against the policy permits quiet")
    git(repo, "commit", "--allow-empty", "-m", "empty")
    (repo / "wake.txt").write_text("work\n")
    git(repo, "add", "wake.txt")
    git(repo, "commit", "-m", "work")
    opened("a commit in a member cloned here against the policy wakes the scope", 0, (), ("git",))
    git(repo, "reset", "--hard", "HEAD~2")
    plain = P / "plain-folder"
    plain.mkdir()
    reg["repos"]["plain-folder"] = {}
    reg["scopes"]["regatta"]["repos"].append("plain-folder")
    registry.write_text(json.dumps(reg))
    settle()
    assert "git" not in opened_changes(), "a plain folder"
    print("  ok  a member folder that is no repository is no git change")
    plain.rmdir()
    cell = next(c for c in judged("clientx")[0]["cells"] if c["source"] == "repo-git")
    assert cell["state"] == "inaccessible", cell
    print("  ok  a confidential scope's off-yard member stays inaccessible, never quiet")
finally:
    transcript.unlink(missing_ok=True)
    for path, content in saved.items():
        if content is None:
            path.unlink(missing_ok=True)
        else:
            path.write_bytes(content)
    if (repo / ".git/config").is_file():
        command("git", "-C", repo, "remote", "remove", "origin", codes=(0, 2))
    dayfile = L / "other-yard/calls" / (dt.date.today().isoformat() + ".csv")
    if dayfile.exists():
        dayfile.unlink()
        dayfile.parent.rmdir()
        dayfile.parent.parent.rmdir()
