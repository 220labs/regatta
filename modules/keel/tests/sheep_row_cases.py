#!/usr/bin/env python3
"""sheep_row.sh's cases, one group per run:  python3 sheep_row_cases.py <T> name|close|edges|settle|queue|own|cut|again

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
from unittest import mock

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
    if private and name == "claude-code" and cwd != "know":
        cwd = "vault"   # only a private folder darkens a Claude Code session (own_cases, cut_cases: what its text does)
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


GATE = [HOOKS / "sheep_gate.py"]   # again_cases puts its own in front


def gate(name, event):
    return [sys.executable, str(GATE[0]), "node", str(HERE / "sheep_row_worker.js"), name, event]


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
    check(g.status_only(dict(type="turn.started", data=dict(turn_id="p1", submitted_by="user")))
          and not g.status_only(dict(type="turn.started", data=dict(turn_id="p1", prompt="x"))),
          "a prompt's submitted_by (0.22.1) is status, its text is not")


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


# What the text of a Claude Code session's events costs it, every folder open (sheep_gate's docstring, "Own" and "Cut").
STATUS = {"session_id", "cwd", "model", "prompt_id", "hook_event_name", "source", "reason", "notification_type"}
MEMORY = "/projects/%s/memory/"


def claude(event, sid, text="", cwd=None, more=None, **extra):
    """fire() for a Claude Code session started in CWD (projects/open), its transcript filed as Claude Code does."""
    cwd = cwd or projects / "open"
    tx = home / ".claude/projects" / g.slug(cwd) / (sid + ".jsonl")
    tx.parent.mkdir(parents=True, exist_ok=True)
    p = dict(session_id=sid, cwd=str(cwd), transcript_path=str(tx), hook_event_name=event, model="model-a", prompt_id="p1")
    if event in ("PreToolUse", "PostToolUse"):
        p.update(tool_name="Bash", tool_input=dict(command="SECRET-TOOL " + text))
    if event == "PostToolUse":
        p.update(tool_response="SECRET-OUT")
    if event == "UserPromptSubmit":
        p.update(prompt="SECRET-PROMPT " + text)
    if event in ("Stop", "StopFailure"):
        p.update(last_assistant_message="SECRET-LAST " + text, error="SECRET-ERROR")
    p.update(extra)
    out, rows, given = fire("claude-code", event, p, more, cwd=cwd if cwd.is_dir() else None)
    return out, rows, given, p


def add(sid, *rows, cwd=None):
    f = home / ".claude/projects" / g.slug(cwd or projects / "open") / (sid + ".jsonl")
    f.parent.mkdir(parents=True, exist_ok=True)
    with f.open("a") as fh:
        fh.write("".join(json.dumps(r) + "\n" for r in rows))


def marks(sid):
    key = g._session_key("claude-code", sid)
    return [s for s in ("sheep-gate", "sheep-status", "sheep-cut") if (state / "regatta" / s / key).exists()]


def whole(sid, cwd=None):
    """Whether the session's next event goes byte for byte."""
    _, _, given, p = claude("PreToolUse", sid, "ls", cwd)
    return [c["raw"] for c in given] == [json.dumps(p)]


def held_back(label, sid, event, text="", **kw):
    given = claude(event, sid, text, **kw)[2]
    check(given == [] and marks(sid) == [] and whole(sid, kw.get("cwd")), label + ": held back alone, the next event goes whole")


def cut_by(label, sid, event, text="", **kw):
    given = claude(event, sid, text, **kw)[2]
    check(given == [] and marks(sid) == ["sheep-status", "sheep-cut"] and not whole(sid, kw.get("cwd")), label + ": cut to status")


def no_git(given):
    """Whether the one hook call made finds no repository: the worker then keeps the repo and branch it knows."""
    return len(given) == 1 and bool(given[0]["git"]) and not Path(given[0]["git"]).exists()


def git_worktree(repo, where):
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-C", str(repo)]
    quiet = dict(env, GIT_CONFIG_GLOBAL=os.devnull)
    for args in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "x"], ["worktree", "add", "-q", "--detach", str(where)]):
        subprocess.run([*git, *args], check=True, env=quiet)


def own_cases():
    login = str(home / ".claude")
    repo, vault = projects / "open", projects / "vault"
    mine = login + MEMORY % g.slug(repo)
    for i, (label, event, text, extra) in enumerate((
            ("a Bash call naming its own memory", "PreToolUse", "ls %s; cat %sMEMORY.md" % (mine, mine), {}),
            ("  that call's result", "PostToolUse", "cat %sa.md" % mine, {}),
            ("  the ~ form", "PreToolUse", "cat ~/.claude%sa.md" % (MEMORY % g.slug(repo)), {}),
            ("  the same project's under another login dir", "PreToolUse", "cat ~/.claude-b%sa.md" % (MEMORY % g.slug(repo)), {}),
            ("  a cd there, the folder named with no slash after it", "PreToolUse", "cd %s && cat *.md" % mine.rstrip("/"), {}),
            ("  the same in quotes", "PostToolUse", 'grep -rh x "%s"' % mine.rstrip("/"), {}),
            ("  a failing call there, its error text", "PostToolUseFailure", "", dict(
                tool_name="Bash", tool_input=dict(command="cd %s && cat *.md x" % mine.rstrip("/")), error="SECRET-NOTE\ncat: x")),
            ("  a prompt that ends on its name", "UserPromptSubmit", "Look in %s." % mine.rstrip("/"), {}),
            ("  a git range beside it is no way up", "PreToolUse", "git log a..b; cat %sa.md" % mine, {}),
            ("  a listing of it and one more folder: the `..` row climbs nowhere", "PostToolUse", "ls -la %s docs/" % mine,
             dict(tool_response=dict(stdout="%s:\n.\n..\na.md\n\ndocs/:\n.\n..\n" % mine))),
            ("  a search of it, a relative link in the matched line", "PostToolUse", "grep -rn see %s" % mine,
             dict(tool_response=dict(stdout="%sa.md:3:../docs/x\n%sa.md:4:see ../docs/y\n" % (mine, mine)))),
            ("  a write to it", "PreToolUse", "", dict(tool_name="Write", tool_input=dict(file_path=mine + "a.md", content="x"))),
            ("  a prompt that names it", "UserPromptSubmit", mine + "a.md", {}))):
        held_back(label, "o%d" % i, event, text, **extra)
    for i, (label, text) in enumerate((
            ("another project's memory", login + MEMORY % g.slug(projects / "open-2") + "a.md"),
            ("  the same by a cd", "cd %s && ls" % (login + MEMORY % g.slug(projects / "open-2")).rstrip("/")),
            ("  a project whose slug starts with this one's", login + MEMORY % (g.slug(repo) + "-b") + "a.md"),
            ("  every project's", login + MEMORY % "*" + "a.md"),
            ("its own memory and a guarded path", "%sa.md %s" % (mine, vault / "a.md")),
            ("  and another project's memory", mine + "a.md " + login + MEMORY % "-x-y" + "a.md"),
            ("  and a longer name that starts as a guarded one", "%sa.md %s-notes" % (mine, vault)),
            ("  and a way up out of it", "%s../../-x-y/memory/a.md" % mine),
            ("  the same on another line", "cd %s\ncat ../../a.md" % mine),
            ("  and after a file of it, quoted", "cat '%sx y'/../../../-x-y/a.md" % mine),
            ("  a guarded folder's slug hidden in the login dir's name", "/.claude%s%sa.md" % (g.slug(projects / "know"), MEMORY % g.slug(repo))))):
        cut_by(label, "m%d" % i, "PreToolUse", text)
    given = claude("Stop", "q0", "Noted in %sa.md, see [doc](../docs/x.md)" % mine)[2]
    check(len(given) == 1 and "docs" not in given[0]["raw"] and marks("q0") == [] and whole("q0"),
          "an answer that names its own memory beside a relative link: held back alone")
    check(whole("q3") and claude("PreToolUse", "q3", "cat %s-old/a.md %s.md" % ((mine.rstrip("/"),) * 2))[2] and marks("q3") == [],
          "  a longer name than the memory folder's is no private path")
    out = "%s../../-x-y/memory/a.md" % mine
    cut_by("  a way up out of it in a tool's output", "q1", "PostToolUse", "ls", tool_response=dict(stdout=out))
    given = claude("Stop", "q2", "I read " + out)[2]
    check(len(given) == 1 and "x-y" not in given[0]["raw"] and marks("q2") == ["sheep-status", "sheep-cut"], "  and in an answer: cut to status")
    for i, part in enumerate(("my notes", "a,b", "a(1)", "it's", "a:b")):
        given = claude("Stop", "qa%d" % i, "I read %s%s/../../../-x-y/memory/a.md" % (mine, part))[2]
        check(len(given) == 1 and "x-y" not in given[0]["raw"] and marks("qa%d" % i) == ["sheep-status", "sheep-cut"],
              "    through a folder named %r too" % part)
    # the folder in one field of a call, the way up in another
    up = "cat ../../-x-y/memory/a.md"
    cut_by("  its folder as a call's cwd, a way up in the command", "s0", "PreToolUse", tool_name="mcp__x__sh", tool_input=dict(cwd=mine, command=up))
    cut_by("    as a search's path, the way up in its pattern", "s1", "PreToolUse", tool_name="Glob", tool_input=dict(path=mine, pattern="../../-x-y/*"))
    given = claude("PreToolUse", "s2", up, cwd=Path(mine.rstrip("/")), transcript_path=str(home / ".claude/projects" / g.slug(repo) / "s2.jsonl"))[2]
    check(given == [] and "sheep-cut" in marks("s2"), "    as the event's own cwd")
    held_back("  an edit of its file, whose text holds a relative link", "s3", "PreToolUse", tool_name="Edit",
              tool_input=dict(file_path=mine + "a.md", old_string="x", new_string="see ../../docs/y"))
    # a Remote Control session's transcript lies deeper than its project's folder
    deep = lambda sid, folder: str(home / ".claude/projects" / g.slug(folder) / sid / "remote-control" / (sid + ".jsonl"))
    given = claude("PreToolUse", "rc1", mine + "a.md", transcript_path=deep("rc1", repo))[2]
    check(given == [] and marks("rc1") == [] and len(claude("Stop", "rc1", transcript_path=deep("rc1", repo))[2]) == 1,
          "a Remote Control session's own memory: held back alone")
    claude("PreToolUse", "rc2", login + MEMORY % "-x-y" + "a.md", transcript_path=deep("rc2", repo))
    check(marks("rc2") == ["sheep-status", "sheep-cut"], "  another project's cuts it")
    check(claude("Stop", "rc3", transcript_path=deep("rc3", projects / "vault-wt"))[2] == [] and marks("rc3") == ["sheep-gate"],
          "  one filed under a guarded repo's worktree is dark")
    # a worktree's memory is its main checkout's
    git_worktree(repo, repo / ".claude/worktrees/w")
    git_worktree(vault, projects / "stray")
    tree = repo / ".claude/worktrees/w"
    held_back("a worktree session: its main checkout's memory", "w1", "PreToolUse", mine + "a.md", cwd=tree)
    held_back("  and its own slug's", "w2", "PreToolUse", login + MEMORY % g.slug(tree) + "a.md", cwd=tree)
    (tree / "docs").mkdir()
    held_back("  started in a folder below its top", "w3", "PreToolUse", mine + "a.md", cwd=tree / "docs")
    held_back("  after the worktree's folder is gone", "w8", "PreToolUse", mine + "a.md", cwd=repo / ".claude/worktrees/gone")
    (repo / "docs").mkdir()
    held_back("a session started below the main checkout's top: that checkout's memory", "w9", "PreToolUse", mine + "a.md", cwd=repo / "docs")
    tx = str(home / ".claude/projects" / g.slug(tree) / "w4.jsonl")
    given = claude("PreToolUse", "w4", mine + "a.md", transcript_path=tx, more=dict(CLAUDE_PROJECT_DIR=str(tree)))[2]
    check(given == [] and marks("w4") == [], "  gone to another folder: the project dir still says where it started")
    cut_by("  another project's is not", "w5", "PreToolUse", login + MEMORY % g.slug(projects / "open-2") + "a.md", cwd=tree)
    cut_by("a guarded repo's worktree standing outside it: that repo's memory", "w6", "PreToolUse",
           login + MEMORY % g.slug(vault) + "a.md", cwd=projects / "stray")
    forged = projects / "forged"
    forged.mkdir()
    (forged / ".git").write_text((tree / ".git").read_text())
    cut_by("a .git file its named repo does not know: that repo's memory", "w7", "PreToolUse", mine + "a.md", cwd=forged)
    for torn in ("", "gitdir: /nowhere", "gitdir: \0", "x" * 9):
        (forged / ".git").write_text(torn)
        check(g._main_checkout(forged) is None, "  a .git file holding %.17r names no main checkout" % torn)
    back = repo / ".git/worktrees/w/gitdir"
    kept = back.read_text()
    back.write_text("\0" * 4)
    check(whole("w11", tree) and claude("Stop", "w11", cwd=tree)[2], "  a worktree whose link back is all NUL bytes: its events still go")
    back.write_text(kept)
    if os.getuid():   # root enters any folder
        shut = projects / "shut"
        (shut / "in").mkdir(parents=True)
        (projects / "linked").mkdir()
        (projects / "linked/.git").symlink_to(shut / "in")
        shut.chmod(0)
        check(whole("w10", projects / "linked") and claude("Stop", "w10", cwd=projects / "linked")[2],
              "a .git that links into a folder this account may not enter: the session's events still go")
        shut.chmod(0o700)
    # the list a run hands its subagents
    brief = dict(tool_input=dict(prompt="Never read %s" % vault))
    for tool in ("Agent", "Task"):
        held_back("a subagent's brief that names a private folder (%s)" % tool, "a" + tool, "PreToolUse", tool_name=tool, **brief)
    cut_by("  its result, which repeats the brief", "a1", "PostToolUse", tool_name="Agent", **brief)
    cut_by("  the brief of another tool", "a2", "PreToolUse", tool_name="mcp__x__Agent", **brief)
    cut_by("  a private path outside the brief", "a3", "PreToolUse", tool_name="Agent", tool_use_id=str(vault), **brief)
    cut_by("  the subagent's own call", "a4", "PreToolUse", "cat %s/a.md" % vault, agent_id="sub-1")
    ending_cases(mine, vault)


def ending_cases(mine, vault):
    """A turn's end held back sends its bare form, and the next open one no more than the turn's own words."""
    for i, (label, text) in enumerate((("its own memory", mine + "a.md"), ("a longer name that starts as a guarded one", "%s-notes" % vault))):
        sid = "e%d" % i
        add(sid, dict(type="user", message=dict(content="open ask")), dict(type="ai-title", aiTitle="Known title"),
            dict(type="assistant", message=dict(content="open answer")))
        claude("Stop", sid)
        for event in ("PreToolUse", "PostToolUse"):
            check(claude(event, sid, text)[2] == [], "a tool event naming %s: nothing goes" % label)
        add(sid, dict(type="user", message=dict(content="second ask")), dict(type="assistant", message=dict(content="second answer")))
        (stub / "control.sock").touch()
        seen = set()
        for event, kind in (("Stop", "turn.ended"), ("StopFailure", "turn.ended"), ("SessionEnd", "session.ended")):
            extra = dict(reason=text) if event == "SessionEnd" else {}
            out, rows, given, _ = claude(event, sid, text, more=dict(CLAUDE_CODE_HOST_SESSION_ID="desktop-1"), **extra)
            sent = json.loads(given[0]["raw"]) if given else {}
            check([r["type"] for r in rows] == [kind] and set(sent) <= STATUS - {"reason"} and "SECRET" not in json.dumps(rows + given) and out == b"",
                  "  %s naming %s: its bare form, no text and no transcript" % (event, label))
            check(rows[0]["session"].get("title") == "Known title" and not given[0]["daemon"] and given[0]["host"] is None,
                  "    the row keeps its title; no daemon and no desktop link")
            check(marks(sid) == [] and (event == "SessionEnd") == (g.sent_record("claude-code", dict(session_id=sid)) == {}), "    no marker")
            check(Path(given[0]["state"]).parent == state / "regatta/sheep-end" and not (Path(given[0]["state"]) / "jobs").exists(),
                  "    on a state folder with a queue of its own: put back, it lies where no other worker reads it")
            seen.add(given[0]["state"])
        check(len(seen) == 3 and all(p.stat().st_mode & 0o077 == 0 for p in (state / "regatta/sheep-end", *map(Path, seen))),
              "  a state folder per event, so no sweep takes one in use; no other account enters them or their store")
        _, rows, given, p = claude("Stop", sid, last_assistant_message="done")
        check(given[0]["raw"] == json.dumps(p) and [r["type"] for r in rows] == ["turn.ended", "turn.transcript"]
              and rows[1]["data"]["text"].split() == "second ask second answer".split(),
              "  the next open Stop goes whole: the turn's words once, no tool input or output of what was held back")
    folder_cases(mine, vault)


def folder_cases(mine, vault):
    """The folder a turn's end names where the event's own is not the row's."""
    near, start, tx = projects / "vault-topic", str(projects / "open"), lambda sid: str(home / ".claude/projects" / g.slug(projects / "open") / (sid + ".jsonl"))
    near.mkdir()
    check(claude("Stop", "e8", cwd=near, transcript_path=tx("e8"))[2] == [],
          "a turn's end in a folder named like a guarded one, of a session that sent nothing: no folder to name, so nothing goes")
    for sid, secret in (("e9", ""), ("c9", "cat %s/a.md" % vault)):
        add(sid, dict(type="ai-title", aiTitle="Known title"))
        claude("UserPromptSubmit", sid)
        claude("PreToolUse", sid, secret)
        for event, kind in (("Stop", "turn.ended"), ("SessionEnd", "session.ended")):
            _, rows, given, _ = claude(event, sid, cwd=near, transcript_path=tx(sid))
            check([r["type"] for r in rows] == [kind] and rows[0]["session"]["cwd"] == start and given[0]["dir"] == start and "vault" not in json.dumps(rows + given),
                  "  the %s there of one that %s: names the last folder it sent" % (event, "was cut" if secret else "was open"))
    add("e7", dict(type="user", message=dict(content="ask"), cwd=start))
    claude("Stop", "e7")
    _, rows, given, _ = claude("Stop", "e7", mine, cwd=projects / "open-2", transcript_path=tx("e7"))
    check(rows[0]["session"]["cwd"] == given[0]["dir"] == start and no_git(given) and given[0]["pwd"] is None,
          "a Stop held back with the shell in another folder: the row keeps the start folder, its repo and its branch")
    given = claude("Stop", "e6", mine)[2]
    check(given[0]["git"] is None, "  of a session that had sent nothing: git is asked, or the row would name no repo")
    # an open repo whose name starts as a status scope's repo's
    (projects / "knowledge").mkdir()
    for i, (event, kind) in enumerate((("SessionStart", "session.started"), ("UserPromptSubmit", "turn.started"), ("Stop", "turn.ended"))):
        add("n1", dict(type="ai-title", aiTitle="Title %d" % i), cwd=projects / "knowledge")
        rows = claude(event, "n1", cwd=projects / "knowledge")[1]
        check([r["type"] for r in rows] == [kind] and rows[0]["session"]["title"] == "Title %d" % i and marks("n1") == ["sheep-status"],
              "%s in a repo whose name starts as a closed scope's: its status goes, its title live" % event)


def late_job_case(secret):
    """A 0.5.0 worker puts an open Stop back after the cut's look at the queue: the detached child drops it."""
    jobs = spipe / "jobs"
    jobs.mkdir(parents=True, exist_ok=True)
    stop = json.dumps(dict(harness="claude-code", event="Stop", stdin=json.dumps(dict(session_id="q1", transcript_path=str(home / "real.jsonl")))))
    gone = lambda: time.sleep(0.2) or not (jobs / "back.json").exists()
    claude("Stop", "q1")
    os.utime(g._sent_file("claude-code", dict(session_id="q1")), (0, time.time() + 10 - g.SETTLE_S))
    tx = str(home / ".claude/projects" / g.slug(projects / "open") / "q1.jsonl")
    p = dict(session_id="q1", cwd=str(projects / "open"), transcript_path=tx, tool_name="Bash", tool_input=dict(command=secret))
    fire("claude-code", "PostToolUse", p, settled=False)
    (jobs / "back.json").write_text(stop)
    until = time.time() + 30
    while time.time() < until and not gone():
        pass
    check(marks("q1") == ["sheep-status", "sheep-cut"] and gone(), "an open Stop put back after the cut: dropped once no worker of it is left")
    (jobs / "back.json").write_text(stop)
    claude("PreToolUse", "q1", "ls")
    check(gone(), "  one put back later still: dropped at the session's next event, a tool's too")


def dropped_end_case(secret):
    """The job a cut drops may be the end of the session's last turn: the row must not stand at working for it."""
    jobs = spipe / "jobs"
    jobs.mkdir(parents=True, exist_ok=True)

    def queue(p):
        (jobs / (p["session_id"] + ".json")).write_text(json.dumps(dict(harness="claude-code", event=p["hook_event_name"], stdin=json.dumps(p))))

    def sent(given, event):
        return [json.loads(c["raw"])["hook_event_name"] for c in given] == [event] and "SECRET" not in given[0]["raw"] \
            and str(jobs.parent) != given[0]["state"] and not any(jobs.iterdir())
    for sid, event in (("e1", "Stop"), ("e2", "SessionEnd")):
        claude("UserPromptSubmit", sid)
        p = claude(event, sid)[3]
        queue(p)
        check(sent(claude("PostToolUse", sid, secret, agent_id="s1")[2], event) and marks(sid) == ["sheep-status", "sheep-cut"],
              "a queued %s dropped as a subagent's event cuts the session: it goes in the bare form" % event)
    p = claude("Stop", "e1")[3]
    queue(p)
    check(sent(claude("PreToolUse", "e1", "ls", agent_id="s1")[2], "Stop"), "  and one found at a later event")
    for sid, since, cutter in (("e3", "UserPromptSubmit", dict(agent_id="s1")), ("e4", None, {})):
        claude("UserPromptSubmit", sid)
        p = claude("Stop", sid)[3]
        if since:
            claude(since, sid)
        queue(p)
        check(claude("PostToolUse", sid, secret, **cutter)[2] == [] and not any(jobs.iterdir()),
              "  not where %s" % ("a later prompt went" if since else "the main thread's own event cuts: its turn goes on"))
    # two turns' Stops: the last one's goes, whatever order the queue lists them in
    for n in range(4):
        sid = "f%d" % n
        old = claude("Stop", sid, prompt_id="p1")[3]
        new = claude("Stop", sid, prompt_id="p2")[3]
        for i, p in enumerate((old, new) if n % 2 else (new, old)):
            queue(p)
            (jobs / (sid + ".json")).rename(jobs / ("%d%s.json" % (i, sid)))
        given = claude("PostToolUse", sid, secret, agent_id="s1")[2]
        check(sent(given, "Stop") and json.loads(given[0]["raw"])["prompt_id"] == "p2", "  of two turns' queued Stops, the last turn's alone")
    queue(old)
    check(claude("Notification", sid)[2][0]["event"] == "Notification" and not any(jobs.iterdir()), "    nor the older one after it")
    # what may happen while the policy is read again: the end's own hook drops the record, or the next prompt goes
    for by, meanwhile, goes in (("SessionEnd", "forget", True), ("SessionEnd", "forget, SubagentStop", True), ("SessionEnd", "forget, UserPromptSubmit", False), ("SessionEnd", "UserPromptSubmit", False),
                                ("Stop", "forget", False), ("Stop", "UserPromptSubmit", False), ("Stop", None, True)):
        one = lambda event, **kw: dict(session_id="g1", cwd=str(projects / "open"), hook_event_name=event, prompt_id="p1", **kw)
        g.note_sent("claude-code", one(by))
        went = []

        def reread():
            for step in (meanwhile or "").split(", "):
                if step == "forget":
                    g.forget_sent("claude-code", one(by))
                elif step:
                    g.note_sent("claude-code", dict(one(step), prompt_id="p2"))
            return g
        with mock.patch.object(g, "_reread", reread), mock.patch.object(g, "status_road", lambda argv, name, end: went.append(argv[-1])):
            g._end_dropped(["hook", "claude-code", "PostToolUse"], "claude-code", one("PostToolUse", agent_id="s1"), [one(by)])
        check(went == [by] * goes, "  a dropped %s, %s meanwhile: %s" % (by, meanwhile or "nothing", "it goes" if goes else "it does not"))
    # put back only after the cut: the detached child finds it, judges it by the policy of then, and is there though the
    # hook's own send of a job it found cannot work
    later = {}
    (projects / "soon").mkdir()
    for sid, more in (("e5", {}), ("e6", dict(CLAUDE_PROJECT_DIR=str(projects / "soon"))), ("e7", {})):
        later[sid] = p = claude("Stop", sid)[3]
        os.utime(g._sent_file("claude-code", dict(session_id=sid)), (0, time.time() + 12 - g.SETTLE_S))
        store = state / "regatta/sheep-end"
        if sid == "e7":
            queue(p)
            store.rename(store.with_name("aside"))
            store.touch()
        fire("claude-code", "PostToolUse", dict(p, hook_event_name="PostToolUse", agent_id="s1", tool_name="Bash", tool_input=dict(command=secret)),
             more, settled=False)
        if sid == "e7":
            store.unlink()
            store.with_name("aside").rename(store)
    for sid, p in later.items():   # all at once: a later session's open event would have run the earlier ones' jobs
        queue(dict(p, prompt_id="p0") if sid == "e7" else p)
    guarded = (cfg / "regatta/guarded").read_text()
    (cfg / "regatta/guarded").write_text(guarded + "soon\n")
    mine = lambda sid: [c for c in lines("given.jsonl") if json.loads(c["raw"])["session_id"] == sid][1:]
    until = time.time() + 40
    while time.time() < until and (any(jobs.iterdir()) or not mine("e5")):
        time.sleep(0.2)
    time.sleep(1)
    (cfg / "regatta/guarded").write_text(guarded)
    check(sent(mine("e5"), "Stop"), "  and one put back after the cut, from the detached child")
    check(mine("e6") == [], "    not where the project's folder was closed meanwhile")
    check(mine("e7") == [] and not any(jobs.iterdir()), "  a send that cannot work leaves no later job on the queue")


def again_cases():
    """A bare event whose worker met the session's lock and put it back: a detached child sees it through."""
    lock, vault = stub / "lock", projects / "vault"
    held = dict(STUB_LOCK=str(lock))
    # Each child's first look waits for a file made once the case is set up, however slow the host, not for SETTLE_S.
    look, GATE[0] = stub / "look", stub / "again_gate.py"
    GATE[0].write_text("""import os, sys, time
sys.path.insert(0, %r)
import sheep_gate as g


class Clock:
    def __getattr__(self, name):
        return getattr(time, name)

    def sleep(self, seconds):
        until = time.monotonic() + 300
        while seconds == g.AGAIN[0] and not os.path.exists(%r) and time.monotonic() < until:
            time.sleep(0.1)
        if seconds != g.AGAIN[0]:
            time.sleep(seconds)


g.time = Clock()
g.main(sys.argv[1:], sys.stdin.buffer.read())
""" % (str(HOOKS), str(look)))
    tx = lambda sid: str(home / ".claude/projects" / g.slug(projects / "open") / (sid + ".jsonl"))
    mine = str(home / ".claude") + MEMORY % g.slug(projects / "open") + "a.md"

    def go(event, sid, text="", more=held, cwd="open", **kw):
        p = dict(dict(session_id=sid, cwd=str(projects / cwd), transcript_path=tx(sid), hook_event_name=event, prompt_id="p1"), **kw)
        p.update(dict(last_assistant_message=text) if event == "Stop" else dict(prompt=text) if event == "UserPromptSubmit" else
                 dict(tool_name="Bash", tool_input=dict(command=text)) if "Tool" in event else {})
        return fire("claude-code", event, p, more, settled=False)[1]

    for name in ("brief", "later"):
        (projects / name).mkdir()
    where = {"a7": "brief", "a8": "later"}
    moved = str(home / ".claude/projects" / g.slug(projects / "later") / "b2.jsonl")   # filed under the folder closed below
    for sid in ("a1", "a2", "a3", "a4", "a5", "a6", "a7", "a8", "a9", "b2", "b3"):
        go("UserPromptSubmit", sid, "ask", cwd=where.get(sid, "open"))
    for sid in ("a2", "a6"):
        go("PreToolUse", sid, "cat %s/a.md" % vault)
    go("Stop", "a6")
    lock.touch()
    for sid, event in (("a1", "Stop"), ("a2", "SessionEnd"), ("a3", "Stop"), ("a4", "Stop"), ("a5", "Stop"), ("a6", "UserPromptSubmit"), ("a7", "Stop"), ("a8", "Stop")):
        check(go(event, sid, mine, cwd=where.get(sid, "open")) == [], "%s: its worker puts the bare %s back" % (sid, event))
    check(go("Stop", "b2", mine, transcript_path=moved) == [] == go("Stop", "a9", mine) and go("Stop", "b3", mine) == []
          and go("UserPromptSubmit", "b1", "cat %s/a.md" % vault) == [], "a9, b1, b2, b3: so do four more")
    lock.unlink()
    (projects / "brief").rmdir()
    (cfg / "regatta" / "guarded").write_text("vault\nlater\n")
    first = g._sent_file("claude-code", dict(session_id="a1")).stat().st_mtime_ns
    go("Notification", "a9", notification_type="idle_prompt")
    go("SessionStart", "a5", source="compact")
    go("PostToolUse", "b3", "ls", agent_id="sub1")
    go("UserPromptSubmit", "a3", "the next ask")
    fire("claude-code", "PostToolUse", dict(session_id="a4", cwd=str(vault), transcript_path=tx("a4"), tool_name="Bash", tool_input={}), settled=False)
    look.touch()
    due = time.time() + g.SETTLE_S   # a4's end waits that long
    kinds = lambda sid: [r["type"] for r in lines("outbox.jsonl") if r["session"]["id"] == sid]
    want = {"a1": 2, "a2": 2, "a4": 2, "a5": 3, "a6": 3, "a7": 2, "a9": 3, "b1": 1, "b3": 3}
    while time.time() < due + 15 and any(len(kinds(sid)) < n for sid, n in want.items()):
        time.sleep(0.3)
    time.sleep(1)
    check(kinds("a1") == ["turn.started", "turn.ended"], "  the lock free again: a turn's end is handed over again, once")
    check(g._sent_file("claude-code", dict(session_id="a1")).stat().st_mtime_ns > first, "    as a sent event: the next one waits for its worker too")
    check(kinds("a2") == ["turn.started", "session.ended"], "  so is a cut session's end")
    check(kinds("a3") == ["turn.started", "turn.started"], "  not where a later prompt went: it would end the new turn")
    check(kinds("a4") == ["turn.started", "session.ended"], "  nor for a session fenced since: its one end goes alone")
    check(kinds("a6") == ["turn.started", "turn.ended", "turn.started"], "  a cut session's prompt too: its row reads working again")
    check(kinds("a7") == ["turn.started", "turn.ended"], "  and one whose folder is gone since")
    check(kinds("a8") == ["turn.started"], "  not one whose folder was closed since")
    check(kinds("b2") == ["turn.started"], "  nor one whose transcript's folder was: the worker knows the row by it")
    check(kinds("a9") == ["turn.started", "attention.needed", "turn.ended"], "  a Notification since does not make it stale")
    check(kinds("a5") == ["turn.started", "session.started", "turn.ended"], "    nor does a compaction")
    check(kinds("b3") == ["turn.started", "tool.ended", "turn.ended"], "    nor a tool event of a subagent")
    # another hook's prompt lands while an event beside the turn is recorded: its newer record stands
    one = lambda event, **kw: dict(session_id="r1", cwd=str(projects / "open"), hook_event_name=event, **kw)
    was, record = g.note_sent("claude-code", one("Stop")), g.sent_record
    newer = []

    def between(name, event):
        found = record(name, event)
        with mock.patch.object(g, "sent_record", record):
            newer.append(g.note_sent(name, one("UserPromptSubmit")))
        return found
    with mock.patch.object(g, "sent_record", between):
        g.note_sent("claude-code", one("Notification"))
    check(was < newer[0] == g._sent_at("claude-code", one("Stop")), "  a Notification never writes an older turn's stamp back")
    for label, event in (("a subagent's end", one("SubagentStop")), ("a compaction", one("PreCompact")), ("a subagent's call", one("PreToolUse", agent_id="s"))):
        check(g.note_sent("claude-code", event) == newer[0], "    nor does %s move it" % label)
    check(g.note_sent("claude-code", one("PreToolUse")) > newer[0], "    a tool event of the main thread does")
    # 0.22.0's worker renames the job it holds: neither delivered nor put back yet
    gone = subprocess.Popen([sys.executable, "-c", ""])
    gone.wait()
    for held_at, handed, pid in (((0,), 1, os.getpid()), ((0, 1), 1, os.getpid()), ((0, 1, 2), 0, os.getpid()), ((), 0, 0), ((0, 1, 2, 3), 1, gone.pid)):
        p = one("Stop", transcript_path=tx("r1"), prompt_id="p1")
        sent, view, slept, popen = g.note_sent("claude-code", p), stub / ("view%d%d" % (len(held_at), handed)), [], mock.MagicMock()
        (view / "jobs").mkdir(parents=True)

        def look_at(seconds):
            job = view / "jobs/1.json"
            for f in view.glob("jobs/*"):
                f.unlink()
            if len(slept) in held_at:
                job.with_name("1.json.%d.running" % pid).write_text("{}")
            elif held_at and not popen.called:
                job.write_text("{}")
            if popen.called:
                [f.unlink() for f in view.glob("jobs/*")]
            slept.append(seconds)
        with mock.patch.object(g, "_detach", lambda: True), mock.patch.object(g.os, "_exit"), mock.patch.object(g.time, "sleep", look_at), \
                mock.patch.object(g.subprocess, "Popen", popen):
            g._send_again(["hook"], "claude-code", p, g.status_event("Stop", p, bare=True), dict(env=dict(SESSIONPIPE_STATE=str(view)), cwd=p["cwd"]), sent)
        check(popen.call_count == handed, "  a job its worker holds at %d of the 3 looks: handed over %s" % (
            min(len(held_at), 3), "at none" if not handed else "at once, that worker being gone" if pid == gone.pid else "once it is put back"))
    # claimed between a look's listing and its unlink: the next look finds it put back
    unlink, tries = Path.unlink, []

    def claimed(path, *args, **kw):
        tries.append(path)
        if len(tries) == 1:
            raise FileNotFoundError(path)
        return unlink(path, *args, **kw)
    p, view, popen = one("Stop", transcript_path=tx("r1"), prompt_id="p1"), stub / "claimed", mock.MagicMock()
    sent = g.note_sent("claude-code", p)
    (view / "jobs").mkdir(parents=True)
    (view / "jobs/1.json").write_text("{}")
    with mock.patch.object(g, "_detach", lambda: True), mock.patch.object(g.os, "_exit"), mock.patch.object(g.time, "sleep"), \
            mock.patch.object(g.subprocess, "Popen", popen), mock.patch.object(g.Path, "unlink", claimed):
        g._send_again(["hook"], "claude-code", p, g.status_event("Stop", p, bare=True), dict(env=dict(SESSIONPIPE_STATE=str(view)), cwd=p["cwd"]), sent)
    check(popen.call_count == 1 and len(tries) == 2, "  one claimed as a look takes it: handed over at the next")
    goes = [c for c in lines("given.jsonl") if json.loads(c["raw"])["session_id"] == "b1"]
    check(kinds("b1") == ["turn.started"] and len(goes) == 2 and goes[0]["git"] is None and no_git(goes[1:]),
          "  a first event's second go finds no repository: a branch made since is not read")
    check("SECRET" not in json.dumps(lines("outbox.jsonl")) and mine not in json.dumps(lines("given.jsonl")), "  and no text goes with any")


def cut_cases():
    vault = projects / "vault"
    secret = "cat %s/a.md" % vault
    title = lambda text: dict(type="ai-title", aiTitle=text)
    ask = dict(type="user", message=dict(content="open ask"), cwd=str(projects / "open"), gitBranch="feat-x", version="2")
    add("c1", ask, title("Known title"), dict(type="assistant", message=dict(content="open answer")))
    claude("Stop", "c1")
    add("c1", title("SECRET-TITLE"), dict(type="user", message=dict(content="SECRET-ASK")))
    jobs = spipe / "jobs"
    jobs.mkdir(parents=True)
    job = lambda sid, **p: json.dumps(dict(harness="claude-code", event="Stop", stdin=json.dumps(dict(session_id=sid, **p))))
    (jobs / "open.json").write_text(job("c1", transcript_path=str(home / "real.jsonl")))
    (jobs / "other.json").write_text(job("x", transcript_path=str(home / "real.jsonl")))
    check(claude("PostToolUse", "c1", secret)[1:3] == ([], []) and marks("c1") == ["sheep-status", "sheep-cut"],
          "a private path in an event's text: the event sends nothing, the session is cut to status, never dark")
    check(sorted(f.name for f in jobs.iterdir()) == ["other.json"],
          "  its queued jobs are dropped, another session's stays")
    for f in jobs.iterdir():
        f.unlink()
    (stub / "control.sock").touch()
    for event in ("Stop", "UserPromptSubmit", "StopFailure", "SessionStart"):
        add("c1", title("SECRET-LATER"), dict(type="custom-title", customTitle="SECRET-RENAME"))
        out, rows, given, _ = claude(event, "c1", secret if event == "Stop" else "")
        sent = json.loads(given[0]["raw"])
        check(len(rows) == 1 and set(sent) <= STATUS and out == b"" and "SECRET" not in json.dumps(rows + given),
              "  its later %s: state alone, no text of any turn" % event)
        check(rows[0]["session"]["title"] == "Known title" and given[0]["dir"] == rows[0]["session"]["cwd"] == str(projects / "open") and no_git(given),
              "    the title is the last one before the cut, whatever was written since; its folder shows, and no branch made since")
        check(not given[0]["daemon"] and given[0]["host"] is None, "    no daemon and no desktop link")
    for event in ("PreToolUse", "PostToolUse", "PermissionRequest", "SubagentStop"):
        check(claude(event, "c1")[2] == [], "  no %s" % event)
    tx = str(home / ".claude/projects" / g.slug(projects / "open") / "c1.jsonl")
    _, rows, given, _ = claude("Stop", "c1", cwd=projects / "know", transcript_path=tx)
    check(len(rows) == 1 and rows[0]["session"]["title"] == "Known title" and "SECRET" not in json.dumps(rows + given),
          "  gone to a status scope's folder: still status, the title still held")
    check([r["type"] for r in claude("SessionEnd", "c1")[1]] == ["session.ended"], "  its end closes the row")
    check(no_git(claude("SessionStart", "c1", source="resume")[2]), "  resumed after its end: still no branch made since")
    rows = claude("PreToolUse", "c1", cwd=vault, transcript_path=tx)[1]
    check([r["type"] for r in rows] == ["session.ended"] and marks("c1") == ["sheep-gate", "sheep-status", "sheep-cut"]
          and claude("Stop", "c1")[2] == [], "  gone to a guarded folder: ended, and dark for good")
    # the event that cuts is itself a turn's end or a prompt: it goes as status
    for i, event in enumerate(("Stop", "UserPromptSubmit", "SessionEnd")):
        sid = "d%d" % i
        add(sid, ask, title("Known title"))
        claude("SessionStart", sid)
        add(sid, title("SECRET-TITLE"))
        rows, given = claude(event, sid, secret, matcher=secret)[1:3]
        check(len(rows) == 1 and rows[0]["session"]["title"] == "Known title" and "SECRET" not in json.dumps(rows + given)
              and str(vault) not in json.dumps(rows + given) and no_git(given), "%s with a private path: goes as status, the older title kept" % event)
    # words no event before the cut was judged by: a PreToolUse reads no turn, and one scan was too slow
    for sid, event in (("t1", "PreToolUse"), ("t2", "Stop")):
        add(sid, ask, title("Known title"))
        claude("SessionStart", sid)
        add(sid, dict(type="assistant", message=dict(content=[dict(type="text", text="I read %s/a.md" % vault)])), title("SECRET-TITLE"))
        p = claude("PreToolUse", sid, "ls")[3]
        if event == "Stop":
            settle()   # no worker of the SessionStart left
            with mock.patch.object(g, "turn_reasons", side_effect=g.TurnSlow), mock.patch.object(g.subprocess, "Popen") as popen:
                g.main(["hook", "claude-code", "Stop"], json.dumps(p).encode())
            check(popen.call_count == 1 and "SECRET" not in str(popen.mock_calls), "a turn not judged in time: the Stop's bare form")
        else:
            check(whole(sid), "a private path in the turn's words alone: the next PreToolUse still goes whole")
        check(claude("PostToolUse", sid)[2] == [] and marks(sid) == ["sheep-status", "sheep-cut"]
              and claude("Stop", sid)[1][0]["session"]["title"] == "Known title", "  the next event cuts, the title is the one from before")
    # the transcript filed under another folder: the title stays
    moved = home / ".claude/projects/-elsewhere/t1.jsonl"
    moved.parent.mkdir()
    moved.write_text(json.dumps(title("SECRET-MOVED")) + "\n")
    check(claude("Stop", "t1", transcript_path=str(moved))[1][0]["session"]["title"] == "Known title", "  …its transcript moved to another folder too")
    (cfg / "regatta" / "guarded").write_text("vault\ncaf\u00e9\n")
    p = claude("Stop", "t1")[3]
    p.update(reason=str(projects / "caf\u00e9" / "a.md"))
    given = fire("claude-code", "SessionEnd", dict(p, hook_event_name="SessionEnd"))[2]
    check(len(given) == 1 and "caf" not in given[0]["raw"], "a status key that names a guarded folder with an accent is left out")
    (cfg / "regatta" / "guarded").write_text("vault\n")
    add("f2", title("SECRET-TITLE"))
    rows, given = claude("Stop", "f2", secret)[1:3]
    check(len(rows) == 1 and "SECRET" not in json.dumps(rows + given) and given[0]["git"] is None,
          "a session cut at its first event: no title, since none is known from before; git names its repo that once")
    check(no_git(claude("Stop", "f2")[2]), "  and never again")
    claude("PreToolUse", "f3", secret)
    check(no_git(claude("Stop", "f3")[2]), "  cut by a tool event before it sent anything: git is not asked at all")
    # a cut store that does not read: this event is status, and nothing lasting comes of it
    store, aside = state / "regatta/sheep-cut", state / "regatta/aside"
    add("u1", ask, title("Known title"))
    spare = spipe / "jobs/late.json"
    claude("Stop", "u1")
    store.rename(aside)
    for label, make in (("a plain file", lambda: store.write_text("")), ("a link", lambda: store.symlink_to(aside))):
        make()
        spare.write_text(job("u1", transcript_path=str(home / "real.jsonl")))
        check(claude("PostToolUse", "u1")[2] == [] and marks("u1") == [], "the cut store is %s: an open tool event stays back, no marker" % label)
        _, rows, given, _ = claude("Stop", "u1")
        check([r["type"] for r in rows] == ["turn.ended"] and rows[0]["session"]["title"] == "Known title" and set(json.loads(given[0]["raw"])) <= STATUS
              and not given[0]["daemon"] and spare.exists(), "  its Stop goes in the bare form, the title kept, and its queued job stays")
        spare.unlink()
        sid = "x-" + label[-4:]
        claude("UserPromptSubmit", sid, cwd=projects / "know")
        kinds = [r["type"] for event in ("Stop", "SessionEnd") for r in claude(event, sid, cwd=projects / "know")[1]]
        check(kinds == ["turn.ended", "session.ended"], "  a closed scope's session still sends its ends")
        claude("SessionStart", sid + "h")
        kinds = [r["type"] for r in claude("PostToolUse", sid + "h", secret)[1]]
        check(kinds == ["session.ended"] and marks(sid + "h") == ["sheep-gate"] and claude("Stop", sid + "h")[2] == [],
              "  a private path then: ended and dark, since no cut can be kept")
        store.unlink()
    aside.rename(store)
    check(whole("u1"), "  read again, its next event goes whole")
    late_job_case(secret)
    dropped_end_case(secret)
    check(claude("Stop", "at", secret, more=dict(CLAUDE_CODE_SESSION_ATTENDED="0"))[2][0]["attended"] is None
          and claude("PreToolUse", "at2", "ls", more=dict(CLAUDE_CODE_SESSION_ATTENDED="0"))[2][0]["attended"] == "0",
          "a bare event does not say whether anyone attends, an open one does")
    # another hook cuts the session while this one is about to send
    seen = []

    class Sender:
        def __init__(self, argv, **kw):
            pass

        def communicate(self, data):
            seen.append(json.loads(data))
    popen, note = g.subprocess.Popen, g.note_sent
    p = dict(session_id="r1", cwd=str(projects / "open"), hook_event_name="Stop", last_assistant_message="SECRET-LAST",
             transcript_path=str(home / ".claude/projects" / g.slug(projects / "open") / "r1.jsonl"))
    g.subprocess.Popen = Sender
    g.note_sent = lambda name, event: (note(name, event), g._session_marker(name, event, True, g.CUT))
    try:
        g.main(["hook", "claude-code", "Stop"], json.dumps(p).encode())
    finally:
        g.subprocess.Popen, g.note_sent = popen, note
    check(len(seen) == 1 and set(seen[0]) <= STATUS,
          "a session another hook cuts as this one is about to send: this one goes as status too")
    # a memory folder named with no slash after it darkens no session it left alone before
    folder = "cd %s && ls" % (str(home / ".claude") + (MEMORY % "-x-y").rstrip("/"))
    fire("codex", "PostToolUse", dict(payload("codex", "cm", "PostToolUse"), tool_input=dict(command=folder)))
    check(not (state / "regatta/sheep-gate" / g._session_key("codex", "cm")).exists(), "codex: a cd to a memory folder is no hit, as before")
    claude("PreToolUse", "cs", folder, cwd=projects / "know")
    given = claude("Stop", "cs", "Notes are in %s." % folder.split()[1], cwd=projects / "know")[2]
    check(marks("cs") == ["sheep-status"] and len(given) == 1, "  nor in a status scope's session: its status form goes")
    claude("PreToolUse", "cs", folder.split()[1] + "/a.md", cwd=projects / "know")
    check(marks("cs") == ["sheep-gate", "sheep-status"], "  a file in it is, as before")
    # the text darkens where it did: no status road, or a folder that is private already
    for name in ("codex", "antigravity"):
        fire(name, "PostToolUse", payload(name, "k1", "PostToolUse", private=True))
        check((state / "regatta/sheep-gate" / g._session_key(name, "k1")).exists(), name + ": a private path in the text is dark, as before")
    for i, (label, kw) in enumerate((("folder", dict(cwd=vault)), ("project dir", dict(more=dict(CLAUDE_PROJECT_DIR=str(vault)))),
                                     ("transcript folder", dict(transcript_path=str(home / ".claude/projects" / g.slug(vault) / "k.jsonl"))),
                                     ("council arm", dict(more=dict(REGATTA_COUNCIL_ARM="1"))),
                                     ("status scope", dict(cwd=projects / "know")))):
        given = claude("Stop", "v%d" % i, secret, **kw)[2]
        check(given == [] and marks("v%d" % i) == ["sheep-gate"], "a private %s and a private path: dark for good, as before" % label)


scopes()
{"name": name_cases, "close": close_cases, "edges": edge_cases, "settle": settle_cases, "queue": queue_cases,
 "own": own_cases, "cut": cut_cases, "again": again_cases}[group]()
sys.exit(bool(failures))
