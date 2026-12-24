#!/usr/bin/env python3
"""sheep_row.sh's cases, one group per run:  python3 sheep_row_cases.py <T> name|close|edges|settle|queue

Each group makes its own home, config and state under <T>/<group> and fires events at hooks/sheep_gate.py in front of
sheep_row_worker.js: `given.jsonl` is what the gate handed sessionpipe, `outbox.jsonl` what a sink would be sent.
"""
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOOKS = HERE.parent / "hooks"
T, group = Path(sys.argv[1]).resolve() / sys.argv[2], sys.argv[2]
home, state, stub, cfg = T / "home", T / "state", T / "stub", T / "config"
spipe = T / "sessionpipe"
projects = home / "projects"
for d in (stub, cfg / "regatta", cfg / "wharf", *(projects / p for p in ("open", "open-2", "vault", "know"))):
    d.mkdir(parents=True)
(cfg / "regatta" / "guarded").write_text("vault\n")
registry = cfg / "wharf" / "repos.json"
env = dict(os.environ, HOME=str(home), REGATTA_CONFIG=str(cfg), XDG_STATE_HOME=str(state), STUB_STATE=str(stub),
           SESSIONPIPE_STATE=str(spipe))
os.environ.update({k: env[k] for k in ("HOME", "REGATTA_CONFIG", "XDG_STATE_HOME")})
sys.path.insert(0, str(HOOKS))
import sheep_gate as g   # noqa: E402  after HOME and the config dir are this group's

failures = 0
MARK = {"codex": "codex", "antigravity": "agy"}
KEY = {"codex": "transcript_path", "antigravity": "transcriptPath"}
START = {"codex": "SessionStart", "claude-code": "SessionStart", "antigravity": "PreInvocation"}


def check(ok, label):
    global failures
    print(("  ok   " if ok else "  FAIL ") + label, flush=True)
    failures += not ok


def scopes(open_closed=False):
    r = dict(repos={"know": {}, "open": {}}, scopes={"sec": dict(file="s", repos=["know"], confidential=True)})
    if open_closed:
        r["scopes"]["late"] = dict(file="l", repos=["open"], confidential=True)
    registry.write_text(json.dumps(r))


def lines(name):
    f = stub / name
    return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []


def row(name, text, role="user"):
    """One transcript row in the harness's own shape."""
    if name == "antigravity":
        return dict(type="USER_INPUT" if role == "user" else "PLANNER_RESPONSE", content=text)
    if name == "codex":
        return dict(type="response_item",
                    payload=dict(type="message", role=role, content=[dict(type="input_text", text=text)]))
    return dict(type=role, message=dict(role=role, content=text))


def transcript(name, sid):
    f = home / "sessions" / name / (sid + ".jsonl")
    f.parent.mkdir(parents=True, exist_ok=True)
    return f


def turn(name, sid, ask, answer):
    with transcript(name, sid).open("a") as f:
        f.write(json.dumps(row(name, ask)) + "\n" + json.dumps(row(name, answer, "assistant")) + "\n")


def payload(name, sid, event, cwd="open", private=False, **extra):
    where = str(projects / cwd)
    text = "SECRET-TOOL" + (" " + str(projects / "vault" / "a.md") if private else "")
    if name == "antigravity":
        p = dict(conversationId=sid, workspacePaths=[where], transcriptPath=str(transcript(name, sid)), modelName="model-a",
                 invocationNum=0, toolCall=dict(name="view", args=dict(path=text)))
    else:
        p = dict(session_id=sid, cwd=where, transcript_path=str(transcript(name, sid)), hook_event_name=event,
                 model="model-a", turn_id="t1", prompt="SECRET-PROMPT", last_assistant_message="SECRET-LAST",
                 tool_name="Bash", tool_input=dict(command=text), tool_response="SECRET-OUT")
    p.update(extra)
    return p


def gate(name, event):
    return [sys.executable, str(HOOKS / "sheep_gate.py"), "node", str(HERE / "sheep_row_worker.js"), name, event]


def settle():
    """Every sent event long over, so a fence's end goes at once, not from a child SETTLE_S on (settle_cases)."""
    for rec in (state / "regatta" / "sheep-sent").glob("*.json"):
        os.utime(rec, (0, 0))


def launch(name, title):
    return dict(PLAN_HARNESS=MARK[name], PLAN_SESSION_NAME=title, PLAN_SESSION_LAUNCH=uuid.uuid4().hex)


def fire(name, event, p, more=None, settled=True, cwd=None):
    """The gate on one event: (its stdout, the outbox rows it added, the hook calls it made)."""
    if settled:
        settle()
    had, calls = len(lines("outbox.jsonl")), len(lines("given.jsonl"))
    r = subprocess.run(gate(name, event), input=json.dumps(p).encode(), env=dict(env, **(more or {})),
                       cwd=cwd or projects / "open", capture_output=True)
    if r.returncode or r.stderr:
        check(False, "%s %s: the gate or its stand-in failed: %s" % (name, event, r.stderr.decode()[-300:]))
    return r.stdout, lines("outbox.jsonl")[had:], lines("given.jsonl")[calls:]


def private(name, sid, more=None, **kw):
    return fire(name, "PostToolUse", payload(name, sid, "PostToolUse", private=True, **kw), more)


def name_cases():
    title = "see-review-work-sizing"
    for name in ("codex", "antigravity"):
        named = launch(name, title)
        p = payload(name, "n1", START[name])
        _, rows, given = fire(name, START[name], p, named)
        check(len(rows) == 1 and rows[0]["session"].get("title") == title
              and rows[0]["session"]["cwd"] == str(projects / "open"),
              name + ": the first sent event carries the launcher's name and the session's folder")
        sent = json.loads(given[0]["raw"])
        shadow = Path(sent.pop(KEY[name]))
        real = dict(p)
        real.pop(KEY[name])
        check(state in shadow.parents and sent == real,
              "  only its transcript differs from the event as it came: a shadow in keel's state folder")
        check(shadow.parent.stat().st_mode & 0o077 == 0, "  …which no other account reads")
        want = [row(name, title)]
        if name == "codex":
            want = [dict(type="session_meta", payload=dict(cwd=str(projects / "open"))),
                    dict(type="turn_context", payload=dict(model="model-a"))] + want
        check([json.loads(x) for x in shadow.read_text().splitlines()] == want,
              "  the shadow holds the name line, and for Codex its folder and model rows, nothing else")
        ev = "UserPromptSubmit" if name == "codex" else "PreInvocation"
        if name == "codex":   # its prompt's event finds the AGENTS.md row in the transcript, not yet the ask
            with transcript(name, "n1").open("a") as f:
                f.write(json.dumps(row(name, "# AGENTS.md instructions for open")) + "\n")
            p = payload(name, "n1-child", ev)
            check(fire(name, ev, p, named)[2][0]["raw"] == json.dumps(p), "  another session's prompt does not take the name")
            _, rows, given = fire(name, ev, payload(name, "n1", ev), named)
            check(json.loads(given[0]["raw"])[KEY[name]] == str(shadow) and rows[0]["session"].get("title") == title,
                  "  the launched session's first prompt goes with the same shadow, and keeps the name")
            transcript(name, "n1").unlink()   # the stand-in takes 0.5.0's title rule no further
        turn(name, "n1", title + "\n\nThe brief", "The answer")
        p = payload(name, "n1", ev)
        _, rows, given = fire(name, ev, p, named)
        check(given[0]["raw"] == json.dumps(p) and rows[0]["session"].get("title") == title,
              "  the next event goes byte for byte as it came, and the row keeps the name")
        _, rows, given = fire(name, "Stop", payload(name, "n1", "Stop"), named)
        check([r["type"] for r in rows] == ["turn.ended", "turn.transcript"]
              and rows[1]["data"]["text"] == title + "\n\nThe brief\nThe answer",
              "  the turn's end reads the real transcript whole: the shadow moved no cursor")
        turn(name, "n1-child", "Count the files", "Three")
        p = payload(name, "n1-child", START[name])
        _, rows, given = fire(name, START[name], p, named)
        check(given[0]["raw"] == json.dumps(p) and rows[0]["session"].get("title") == "Count the files",
              "  a second session under the same launch (a child, a CLI typed in its shell) keeps its own title")
        as_came = [("a null transcript (Codex's unsaved session, which has no row)", launch(name, title), {KEY[name]: None}),
                   ("no name, a session started by hand", {}, {}),
                   ("a harness marker alone", dict(PLAN_HARNESS=MARK[name]), {}),
                   ("a name with no harness marker", dict(launch(name, title), PLAN_HARNESS=""), {}),
                   ("a name with no launch id", dict(launch(name, title), PLAN_SESSION_LAUNCH=""), {}),
                   ("a launch id that is a path", dict(launch(name, title), PLAN_SESSION_LAUNCH="../" + "a" * 29), {}),
                   ("another harness's marker", dict(launch(name, title), PLAN_HARNESS="claude"), {}),
                   ("a name that is prose", launch(name, "see-review some notes"), {}),
                   ("a name of two lines", launch(name, "see-review\nmore"), {})]
        for i, (label, more, extra) in enumerate(as_came):
            p = payload(name, "h%d" % i, START[name], **extra)
            check(fire(name, START[name], p, more)[2][0]["raw"] == json.dumps(p),
                  "  %s: the event goes as it came" % label)
    codex = launch("codex", "build-late")
    _, rows, _ = fire("codex", "UserPromptSubmit", payload("codex", "n2", "UserPromptSubmit"), codex)
    check(rows[0]["session"].get("title") == "build-late", "codex: with no SessionStart hook the prompt's event carries the name")
    _, rows, given = fire("codex", "SessionStart", payload("codex", "n3", "SessionStart", private=True),
                         launch("codex", "build-dark"))
    check(rows == given == [] and "build-dark" not in "".join(f.read_text() for f in (state / "keel/sheep-named").iterdir()),
          "codex: a private first event sends no name either")
    dark = launch("codex", "build-first")
    fire("codex", "SessionStart", payload("codex", "n5", "SessionStart", private=True), dark)
    p = payload("codex", "n5-child", "SessionStart")
    check(fire("codex", "SessionStart", p, dark)[2][0]["raw"] == json.dumps(p),
          "codex: a launch fenced at its first event leaves its name to no child")
    p = payload("claude-code", "n4", "SessionStart")
    more = dict(launch("codex", "build-x"), PLAN_HARNESS="claude")
    check(fire("claude-code", "SessionStart", p, more)[2][0]["raw"] == json.dumps(p),
          "claude-code: names its own sessions, so its event goes as it came")


def close_cases():
    for name in ("codex", "antigravity", "claude-code"):
        hook, kind = ("Stop", "turn.ended") if name == "antigravity" else ("SessionEnd", "session.ended")
        turn(name, "c1", "open ask", "open answer")
        fire(name, START[name], payload(name, "c1", START[name]))
        _, rows, _ = fire(name, "Stop", payload(name, "c1", "Stop"))
        check(rows[-1]["type"] == "turn.transcript", name + ": an open turn sends its text and leaves a cursor")
        turn(name, "c1", "SECRET-ASK", "SECRET-ANSWER")   # past that cursor: what a transcript read would replay
        (stub / "control.sock").touch()   # sessionpipe's control daemon listens
        out, rows, given = fire(name, "PostToolUse", payload(name, "c1", "PostToolUse", private=True, cwd="open-2"),
                                dict(CLAUDE_CODE_HOST_SESSION_ID="desktop-1", PWD=str(projects / "vault")),
                                cwd=projects / "vault")
        check([r["type"] for r in rows] == [kind] and [c["event"] for c in given] == [hook] and out == b"",
              "  the event that fences it sends one %s, nothing of its own and no answer on stdout" % kind)
        check([r["type"] for r in rows if g.status_only(r)] == [kind],
              "  the outbox line is a tier-0 type with that type's keys alone (status_only)")
        text = json.dumps(rows + given)
        check("SECRET" not in text and "vault" not in text and rows[0]["session"]["cwd"] == str(projects / "open"),
              "  no turn text follows from the older cursor, no private path; the folder is the last open event's")
        want = dict(conversationId="c1", workspacePaths=[str(projects / "open")]) if name == "antigravity" else \
            dict(session_id="c1", cwd=str(projects / "open"), hook_event_name="SessionEnd")
        check(json.loads(given[0]["raw"]) == want and given[0]["host"] is None and given[0]["project"] is None,
              "  its payload is the id and that folder: no transcript, prompt, tool text, last message or desktop link")
        check(given[0]["dir"] == str(projects / "open") and given[0]["pwd"] is None and "vault" not in json.dumps(given),
              "  its hook runs in that folder too, not in the fencing event's")
        check(given[0]["git"] and not Path(given[0]["git"]).exists(), "  git finds no repository there: a branch made since is not read")
        check(not given[0]["daemon"], "  the control daemon never hears of it: it would answer a waiting message from a fork")
        events = [START[name], "PostToolUse", "Stop"] + ([] if name == "antigravity" else ["SessionEnd"])
        later = [fire(name, ev, payload(name, "c1", ev))[1:] for ev in events] + [private(name, "c1")[1:]]
        check(later == [([], [])] * len(later), "  every later event is dropped, a second private one too: no second end")
        check(private(name, "c2")[1:] == ([], []), "  a session fenced before it sent anything sends nothing")
    for name in ("codex", "claude-code"):
        fire(name, "SessionStart", payload(name, "c3", "SessionStart"))
        fire(name, "SessionEnd", payload(name, "c3", "SessionEnd"))
        check(private(name, "c3")[2] == [], name + ": a session that ended is not ended again by a fence after it")
    fire("codex", "SessionStart", payload("codex", "c4", "SessionStart", transcript_path=None))
    check(private("codex", "c4")[2] == [], "codex: an unsaved session (a null transcript) had no row, so none is ended")
    named = launch("codex", "build-named")
    fire("codex", "SessionStart", payload("codex", "c5", "SessionStart"), named)
    check([r["session"].get("title") for r in private("codex", "c5", named)[1]] == ["build-named"],
          "codex: a named row ends under its name")
    fire("codex", "PermissionRequest", payload("codex", "c6", "PermissionRequest"), named)
    check(private("codex", "c6", named)[2] == [], "codex: an event the gate held back is no sent event")


def edge_cases():
    # a status scope's Claude Code session (sheep_gate.sh, Status) that turns dark
    _, rows, given = fire("claude-code", "SessionStart", payload("claude-code", "e1", "SessionStart", cwd="know"))
    check(len(rows) == 1 and "SECRET" not in given[0]["raw"], "a status session sends its state")
    _, rows, given = private("claude-code", "e1", cwd="know")
    check([r["type"] for r in rows] == ["session.ended"] and rows[0]["session"]["cwd"] == str(projects / "know")
          and "SECRET" not in json.dumps(rows + given), "  gone dark, it is ended in its status folder")
    # Codex has no status road: its scope closed under it, the folder may not be named any more
    fire("codex", "SessionStart", payload("codex", "e2", "SessionStart"))
    scopes(open_closed=True)
    check(fire("codex", "PreToolUse", payload("codex", "e2", "PreToolUse"))[2] == [],
          "a folder closed since the last event is named by no end")
    scopes()
    # a drop with no lasting marker ends nothing: the session goes on
    fire("codex", "SessionStart", payload("codex", "e3", "SessionStart"))
    good = registry.read_text()
    registry.write_text('{"scopes":')
    check(private("codex", "e3")[2] == [], "an unread policy drops the event and ends nothing")
    registry.write_text(good)
    prefix = payload("codex", "e3", "PostToolUse", tool_response=str(projects / "vault-notes"))
    check(fire("codex", "PostToolUse", prefix)[2] == [], "a longer name that starts as a private one: dropped, nothing ended")
    check(len(fire("codex", "PostToolUse", payload("codex", "e3", "PostToolUse"))[1]) == 1, "  …and the session still sends")
    # private events at once: one of them makes the marker, and it alone sends the end
    fire("codex", "SessionStart", payload("codex", "e4", "SessionStart"))
    had = len(lines("given.jsonl"))
    settle()
    data = json.dumps(payload("codex", "e4", "PostToolUse", private=True)).encode()
    procs = [subprocess.Popen(gate("codex", "PostToolUse"), stdin=subprocess.PIPE, env=env, cwd=projects / "open")
             for _ in range(6)]
    for p in procs:
        p.stdin.write(data)
        p.stdin.close()
    for p in procs:
        p.wait()
    check([c["event"] for c in lines("given.jsonl")[had:]] == ["SessionEnd"], "six private events at once send one end")
    fire("codex", "SessionStart", payload("codex", "AbC", "SessionStart"))
    check([r["session"]["id"] for r in private("codex", "aBc")[1]] == ["AbC"],
          "a case alias's fence ends the row under the id it was sent by")
    # a marker that cannot be kept is no lasting fence, and a sent record that cannot be read or kept costs the end alone
    fire("codex", "SessionStart", payload("codex", "e5", "SessionStart"))
    store, saved = state / "regatta" / "sheep-gate", state / "regatta" / "saved"
    store.rename(saved)
    store.write_text("a file")
    check(private("codex", "e5")[2] == [], "a marker store that is a file: dropped, nothing ended")
    store.unlink()
    saved.rename(store)
    rec = g._sent_file("codex", dict(session_id="e5"))
    for torn in ("{", "[]", '{"cwd": 3}', "[" * 100000):
        rec.write_text(torn)
        check(g.sent_record("codex", dict(session_id="e5")) == {}, "a sent record holding %.12s reads as none" % torn)
    check(private("codex", "e5")[2] == [], "  …and its session's fence ends nothing")
    rec.parent.rename(saved)
    rec.parent.write_text("a file")
    p = payload("codex", "e6", "SessionStart")
    check(fire("codex", "SessionStart", p)[2][0]["raw"] == json.dumps(p), "a sent store that is a file holds no event back")


def late(calls, secs):
    """The hook calls after the first CALLS, once there are three (or SECS have passed)."""
    until = time.time() + secs
    while time.time() < until and len(lines("given.jsonl")) < calls + 3:
        time.sleep(0.2)
    time.sleep(0.5)
    return lines("given.jsonl")[calls:]


def closed_since_cases():
    """A folder guarded after the session's last open event, before its fence or while its end waits, is named by no end."""
    guarded = cfg / "regatta" / "guarded"
    slug = str(home / ".claude/projects" / g.slug(str(projects / "open-2")) / "x.jsonl")
    for sid, extra, more in (("s2", dict(transcript_path=slug), {}), ("s3", {}, dict(CLAUDE_PROJECT_DIR=str(projects / "open-2")))):
        for guard in (False, True):
            fire("claude-code", "SessionStart", payload("claude-code", sid + str(guard), "SessionStart", **extra), more)
            if guard:
                guarded.write_text("vault\nopen-2\n")
            p = payload("claude-code", sid + str(guard), "PostToolUse", private=True, **extra)
            sent = [c["event"] for c in fire("claude-code", "PostToolUse", p, more)[2]]
            check(sent == ([] if guard else ["SessionEnd"]), "a session started in a folder that is %s: %s, by its %s" % (
                "guarded since" if guard else "open", "no end" if guard else "its end goes", "transcript" if extra else "project dir"))
        guarded.write_text("vault\n")
    had = len(lines("given.jsonl"))
    for sid, cwd in (("s4", "open-2"), ("s5", "open")):
        fire("codex", "SessionStart", payload("codex", sid, "SessionStart", cwd=cwd))
        os.utime(g._sent_file("codex", dict(session_id=sid)), (0, time.time() + 4 - g.SETTLE_S))
        private_now("codex", sid)
    guarded.write_text("vault\nopen-2\n")
    until = time.time() + 30
    while time.time() < until and len(lines("given.jsonl")) < had + 3:
        time.sleep(0.2)
    time.sleep(1.5)
    check([(c["event"], c["dir"]) for c in lines("given.jsonl")[had + 2:]] == [("SessionEnd", str(projects / "open"))],
          "a folder guarded while its session's end waits is named by none; another session's end still goes")
    guarded.write_text("vault\n")


def settle_cases():
    # Within SETTLE_S of the session's last sent event a worker of it may be left, so a child of its own sends the end
    # after that. Each session is timed from its own record, set here so that 4 s are left at its fence.
    for name in START:
        fire(name, START[name], payload(name, "s1", START[name]))
    had, due = len(lines("given.jsonl")), {}
    for name in START:
        due[name] = time.time() + 4
        os.utime(g._sent_file(name, payload(name, "s1", "")), (0, due[name] - g.SETTLE_S))
        out, _, _ = private_now(name, "s1")
        check(out == b"", name + ": the fence just after another event answers nothing")
        fire(name, "PostToolUse", payload(name, "s1", "PostToolUse"), settled=False)
    sent = late(had, 60)
    check(sorted(c["event"] for c in sent) == ["SessionEnd", "SessionEnd", "Stop"],
          "  each session's end goes once, from a child; an open event meanwhile is dropped")
    check(all(c["at"] >= due[c["name"]] * 1000 - 50 for c in sent), "  …not before its session's workers must be gone")
    check("SECRET" not in json.dumps(sent) and all(c["dir"] == str(projects / "open") for c in sent),
          "  …with no text, in the last open folder")
    closed_since_cases()


def private_now(name, sid):
    return fire(name, "PostToolUse", payload(name, sid, "PostToolUse", private=True), settled=False)


def queue_cases():
    # A worker runs whatever job is in its state folder's queue, so an end sent on sessionpipe's own could be what sends
    # a queued Stop's text. The end's hook gets a private view of that folder: all of it but the queue.
    jobs = spipe / "jobs"
    jobs.mkdir(parents=True)
    (spipe / "control.sock").touch()
    (spipe / "log").write_text("a line\n")
    for name in START:
        turn(name, "q1", "open ask", "open answer")
        fire(name, START[name], payload(name, "q1", START[name]))
    def job(name, sid):
        return json.dumps(dict(harness=name, event="Stop", stdin=json.dumps(payload(name, sid, "Stop"))))
    def outbox():
        return json.dumps(lines("outbox.jsonl"))
    for name in START:
        turn(name, "q1", "SECRET-ASK", "SECRET-ANSWER")
        (jobs / (name + ".json")).write_text(job(name, "q1"))
    raw = json.dumps(payload("codex", "q1", "Stop"))
    (jobs / "two-lines.json").write_text(json.dumps(dict(harness="codex", event="Stop")) + "\n" + raw)
    (jobs / "other.json").write_text(job("codex", "someone-else"))
    (jobs / "torn.json").write_text("{")
    aside = stub / "claimed.json"   # 0.5.0: another session's worker has the fenced one's Stop, and no file shows it
    for name in START:
        aside.write_text(job(name, "q1"))
        _, rows, given = fire(name, "PostToolUse", payload(name, "q1", "PostToolUse", private=True),
                              dict(STUB_PUT_BACK="%s:%s" % (aside, jobs / "back.json")))
        check(len(given) == 1 and len(rows) == 1 and g.status_only(rows[0]) and (jobs / "back.json").exists(),
              name + ": the end goes and runs no queued job, one put back as it starts included")
        (jobs / "back.json").unlink()
    check(sorted(f.name for f in jobs.iterdir()) == ["other.json", "torn.json"] and "SECRET" not in outbox(),
          "  the fenced sessions' own queued jobs are dropped unrun, another's and a torn one left as they were")
    view = Path(given[0]["state"])
    check(state in view.parents and sorted(f.name for f in view.iterdir()) == ["cursors", "facts", "locks", "log", "outbox"]
          and all(f.resolve() == (spipe / f.name).resolve() for f in view.iterdir()),
          "  its state folder links all of sessionpipe's but the queue and the daemon's socket")
    check(view.stat().st_mode & 0o077 == 0, "  …and no other account reads it")
    # what the view is for: the same end sent past the gate on the real folder while the Stop is queued
    for f in jobs.iterdir():
        f.unlink()
    (jobs / "a.json").write_text(job("codex", "q1"))
    subprocess.run(["node", str(HERE / "sheep_row_worker.js"), "codex", "SessionEnd"], env=env, check=True,
                   input=json.dumps(dict(session_id="q1", cwd=str(projects / "open"), hook_event_name="SessionEnd")).encode())
    check("SECRET-ASK" in outbox(), "  (control: an end on the real folder does send it)")
    # a view is removed by a later end, an hour on, and nothing it links to is
    os.utime(view, (0, 0))
    fire("codex", "SessionStart", payload("codex", "q2", "SessionStart"))
    young = Path(private("codex", "q2")[2][0]["state"])
    check(not view.exists() and young.exists() and (spipe / "log").read_text() == "a line\n" and jobs.exists(),
          "a later end removes a view an hour old, and nothing it links to")
    # 0.22.0 shows a job a worker holds: the session's own holds the end back, which then goes from a child
    fire("codex", "SessionStart", payload("codex", "q3", "SessionStart"))
    held = jobs / "c.json.4242.running"
    held.write_text(job("codex", "q3"))
    had = len(lines("given.jsonl"))
    check(private("codex", "q3")[1:] == ([], []), "a job of its own that a worker holds: no end yet")
    time.sleep(1)
    check(len(lines("given.jsonl")) == had and held.exists(), "  …nor a second later, and the job is left to its worker")
    held.unlink()
    until = time.time() + 30
    while time.time() < until and len(lines("given.jsonl")) == had:
        time.sleep(0.2)
    check([c["event"] for c in lines("given.jsonl")[had:]] == ["SessionEnd"], "  once it is done the end goes")
    (jobs / "d.json").symlink_to("gone")   # listed, and gone at the open: a worker renamed it in between
    q3 = ("codex", dict(session_id="q3"), str(spipe))
    check(g._drop_queued(*q3) is True, "a job gone between the listing and its read counts as held, for one more look")
    (jobs / "d.json").unlink()
    check(g._drop_queued(*q3) is False, "  …and no longer once it is off the list")
    # a held job that never ends, and a queue that does not read, cost no row its end
    quiet = "import sys; sys.path.insert(0, %r); import sheep_gate as g; g.QUIET_S = 1; g.main(sys.argv[1:], sys.stdin.buffer.read())"
    for sid, label in (("q4", "a held job that never ends"), ("q5", "a queue that does not read")):
        fire("codex", "SessionStart", payload("codex", sid, "SessionStart"))
        if sid == "q4":
            held.write_text(job("codex", sid))
        else:
            held.unlink()
            jobs.rmdir()
            jobs.write_text("not a folder")
        settle()
        had = len(lines("given.jsonl"))
        r = subprocess.run([sys.executable, "-c", quiet % str(HOOKS), *gate("codex", "PostToolUse")[2:]], env=env, cwd=projects / "open",
                           input=json.dumps(payload("codex", sid, "PostToolUse", private=True)).encode(), capture_output=True)
        until = time.time() + 30
        while time.time() < until and len(lines("given.jsonl")) == had:
            time.sleep(0.2)
        check(r.returncode == 0 and r.stderr == b"" and [c["event"] for c in lines("given.jsonl")[had:]] == ["SessionEnd"],
              label + ": the end goes all the same")


scopes()
{"name": name_cases, "close": close_cases, "edges": edge_cases, "settle": settle_cases, "queue": queue_cases}[group]()
sys.exit(bool(failures))
