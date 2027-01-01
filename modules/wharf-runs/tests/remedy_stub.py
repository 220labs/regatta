#!/usr/bin/env python3
"""A stand-in `claude -p` for test_remedy.py: the merge judge (--tools ""). It runs behind remedy.py's writes wall, so
it writes only in its cwd and its TMPDIR. STUB_JUDGE picks what it answers; it answers in the CLI's JSON shape
(`result`, `total_cost_usd`, `num_turns`, `permission_denials`)."""
import json
import os
import sys

argv = sys.argv[1:]
prompt = sys.stdin.read()   # remedy.py hands the prompt on stdin, never as an argument
assert argv[argv.index("-p") + 1].startswith("--"), "a prompt as an argument"
assert "--tools" in argv and argv[argv.index("--tools") + 1] == "", "a judge with tools"
# the CLI's own state goes where remedy.py points it, inside the wall: a folder outside would raise here, as the real
# CLI's Bash tool failed EPERM before S14 moved it (CLAUDE_CODE_TMPDIR)
os.makedirs(os.path.join(os.environ["CLAUDE_CODE_TMPDIR"], "claude-state"), exist_ok=True)


def say(text):
    print(json.dumps({"result": text, "total_cost_usd": 0.01, "num_turns": 1, "modelUsage": {"claude-opus-5-6": {}}, "permission_denials": [],
                      "is_error": False}))
    sys.exit(0)


mode = os.environ.get("STUB_JUDGE", "pass")
if os.path.exists(".git") or os.path.exists("notes.txt"):
    say('{"main": "lost", "branch": "lost", "verdict": "fail", "why": "the judge ran in a folder holding the repo"}')
if mode == "sandbox":   # the sandbox question's own words and side key: WORK's line must be in RESULT
    work, result = (prompt.partition("=== WORK ===")[2].partition("=== RESULT ===")[i] for i in (0, 2))
    ok = prompt.startswith("You judge one repaired build.") and "+main line" in work and "+main line" in result
    say(json.dumps({"work": "kept" if ok else "lost", "branch": "kept", "verdict": "pass" if ok else "fail", "why": "read"}))
if mode == "pass":
    # a real reading of the MERGE diff: both sides' lines must be in it
    merge = prompt.split("=== MERGE ===", 1)[1]
    kept = all(w in merge for w in ("+main line", "+branch line"))
    say("I read the diffs.\n" + json.dumps({"main": "kept" if kept else "lost", "branch": "kept",
                                             "verdict": "pass" if kept else "fail", "why": "read"}))
if mode == "merge-keys":
    say('{"main": "kept", "branch": "kept", "verdict": "pass", "why": "the reply to a merge"}')
if mode == "pass-lost":
    say('{"main": "lost", "branch": "kept", "verdict": "pass", "why": "a pass that loses main"}')
if mode == "fail":
    say('{"main": "lost", "branch": "kept", "verdict": "fail", "why": "main is gone"}')
if mode == "quoted":   # a one-line pass quoted, then the real verdict spread over lines: never a pass
    say('The fixture says:\n{"main": "kept", "branch": "kept", "verdict": "pass", "why": "fixture"}\n'
        'My verdict:\n{\n  "main": "lost",\n  "branch": "kept",\n  "verdict": "fail",\n  "why": "main lost"\n}')
if mode == "login":   # the login it was handed, said back in its verdict's why: the dir, and whether any credential
    # variable reached it (its presence alone, never its value)
    token = any(os.environ.get(k) for k in ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"))
    say(json.dumps({"main": "kept", "branch": "kept", "verdict": "pass",
                    "why": "login %s token %s" % (os.environ.get("CLAUDE_CONFIG_DIR", "none"), "yes" if token else "no")}))
if mode == "crash":   # the CLI failed: no JSON at all (a logged-out login, an API error)
    print("Error: not logged in")
    sys.exit(1)
say("no verdict at all")
