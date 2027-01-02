#!/usr/bin/env bash
# Tests for bin/paste-paths — the built-in cases, then two fixture files through the real CLI.
#   bash modules/keel/tests/paste-paths.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
T=$(cd "$T" && pwd -P)  # /var is /private/var: the hand-over line's file link is compared resolved anyway
# before any case moves HOME: a scratch config dir, the owner Sam (tests/config.sh)
. "$(dirname "$0")/config.sh"; keel_config "$T/config"
# Legacy absolute-path fixtures are syntax cases, not files on this terminal.
export REGATTA_LAPTOP=paste-tests-other-terminal
unset REGATTA_LAPTOPS   # read before REGATTA_LAPTOP: a caller's list naming this Mac would make it the laptop
fails=0
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
# The hand-over line (bin/keel line_findings): what this Mac knows, pinned to the suite. A stub CLI
# makes the page owed (the hook never runs it): as course with D-items, else as local, and as space
# (2026-10-14, 2026-10-26). SPACESHEEP_CONFIG_DIR: never the Mac's own mirror.json, so a running mirror
# changes no case's line
export MEMO_STATE_DIR="$T/state" MEMO_SHEEP_STATE="$T/sheep" MEMO_SHEEP_BIN="$T/spacesheep" SPACESHEEP_KEY=ss_test SPACESHEEP_CONFIG_DIR="$T/ss-config"
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_ENTRYPOINT  # each drops a part of the line; the cases that want one set it
printf '#!/bin/sh\nexit 9\n' > "$T/spacesheep"; chmod +x "$T/spacesheep"
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_HOOK_NO_SHEEP
unset CLAUDE_CODE_SESSION_ID CLAUDE_CODE_DISABLE_BACKGROUND_TASKS
export ATTENTION_LOG_DIR="$T/attention"   # the gate logs each shown correction (plumb's attention.record): never the host's own log
for v in $(env | sed -n 's/^\(DISPATCH_[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done   # a dispatched run's, by pattern: a fixed list goes stale
unset KEEL_PASTE_PROBE_SCALE   # the self-test judges the live deadlines; the cases that want a scale set it
unset BASH_ENV   # a CI job's PATH, re-read by every bash stub (keel.sh says why)
form() {  # form <doc>: its spacesheep page — the form since 2026-10-14; unpinned, any page passes
  echo "https://spacesheep.dev/@sam/$(basename "$1" .md)"; }
SPACE=https://spacesheep.dev/@sam/orch
has() { broke has "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  ok   $3" ;; *) echo "  FAIL $3: [$2] not in [$1]"; fails=$((fails+1)) ;; esac; }

python3 "$B/paste-paths" --self-test > "$T/self" 2>&1; rc=$?
check "$rc" 0 "self-test exits 0"
check "$(grep -c '^FAIL' "$T/self")" 0 "self-test has no FAIL line"
# a failing self-test shows what it printed beyond its ok lines: a CI runner's exit 1 with no FAIL line (a traceback)
# was blind twice on rabbit-holes S8's landing, and never reproduced off the runner (2026-11-30)
[ "$rc" = 0 ] || { echo "  -- the self-test's other lines:"; grep -v '^ok' "$T/self" | sed 's/^/     /' | tail -40; }

cat > "$T/bad.md" <<'EOF'
# A digest

Run this:

```bash
sh macos/vscode-remote/install.sh
ssh nas 'sh scripts/x.sh'
```

Prose mention of `sh scripts/test.py` is fine.
EOF
cat > "$T/good.md" <<'EOF'
```bash
sh /srv/sam/projects/house/macos/vscode-remote/install.sh
python3 /srv/sam/projects/house/scripts/test.py --check
```
EOF

python3 "$B/paste-paths" "$T/bad.md" > "$T/out" 2>"$T/err"; rc=$?
check "$rc" 1 "a relative sh path is exit 1"
check "$(grep -c "^$T/bad.md:6:" "$T/out")" 1 "the hit names file and line 6"
check "$(grep -c 'scripts/x.sh' "$T/out")" 0 "the ssh remote path is not a hit"
check "$(grep -c 'path/SSH finding' "$T/err")" 1 "stderr carries the one-line reason"

python3 "$B/paste-paths" "$T/good.md" > "$T/out" 2>&1; rc=$?
check "$rc" 0 "absolute paths are exit 0"
check "$(wc -c < "$T/out" | tr -d ' ')" 0 "and print nothing"

printf '````markdown\nA block that shows a fence:\n```\nsh scripts/x.sh\n````\n' > "$T/long.md"
python3 "$B/paste-paths" "$T/long.md" > "$T/out" 2>&1; rc=$?
check "$rc" 1 "a \`\`\`\` block does not close at an inner \`\`\`: its relative path is a hit (hooks/common.py's fence rule)"

python3 "$B/paste-paths" "$T/good.md" "$T/bad.md" > "$T/out" 2>&1; rc=$?
check "$rc" 1 "several files: one bad file fails the run"

python3 "$B/paste-paths" > "$T/out" 2>&1; rc=$?
check "$rc" 2 "no arguments: usage, exit 2"

# --stop-hook (dream 2026-09-27 P9): the last reply of a transcript, blocked once
tr_() {  # tr_ <file> <assistant text>: a prompt, a tool round, then the reply
  python3 - "$1" "$2" <<'PY'
import json, sys
f, text = sys.argv[1], sys.argv[2]
rows = [{"type": "user", "message": {"content": "old prompt"}},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "```bash\nsh old/x.sh\n```"}]}},
        {"type": "user", "message": {"content": "new prompt"}},
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "1"}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "1"}]}},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}]
open(f, "w").write("\n".join(json.dumps(r) for r in rows) + "\n")
PY
}
sh_() { printf '{"transcript_path":"%s","stop_hook_active":%s}' "$1" "${2:-false}" | python3 "$B/paste-paths" --stop-hook; }
tr_ "$T/t1.jsonl" $'Run:\n```bash\npython3 scripts/ha.py errors 20\n```'
check "$(sh_ "$T/t1.jsonl" | grep -c '"decision": "block"')" 1 "stop: a relative path in the last reply blocks"
check "$(sh_ "$T/t1.jsonl" true | wc -c | tr -d ' ')" 0 "  but never twice (stop_hook_active)"
tr_ "$T/t2.jsonl" 'Launched as PR #42, and see [x](vscode://file/a).'
check "$(sh_ "$T/t2.jsonl" | grep -c 'bare PR number.*vscode')" 1 "stop: a bare PR #N and a vscode:// link are named"
# the widened PR check (the owner, 2026-11-11): a bare #NN or repo#NN, and a PR link with no summary
tr_ "$T/t2b.jsonl" 'Merged #648 and (house#683); see [house#589](https://github.com/samco/house/pull/589).'
check "$(o=$(sh_ "$T/t2b.jsonl"); for k in ': #648' ' house#683' '[house#589]'; do printf %s "$o" | grep -cF -- "$k"; done | tr -d '\n')" 111 "stop: a bare #NN, a bare repo#NN and a summary-less PR link are each named"
tr_ "$T/t2c.jsonl" 'Merged [house#683 (robots)](https://github.com/samco/house/pull/683); rank #1, step 10, &#8212;, #123456, [x.md:42](/srv/x.md#L42), https://github.com/samco/house/pull/7 too.'
check "$(sh_ "$T/t2c.jsonl" | wc -c | tr -d ' ')" 0 "  while a summarised link, a one-digit rank, an entity, a hex colour, a line anchor and a bare URL pass"
tr_ "$T/t3.jsonl" $'Launched: [house#42 (robots)](https://github.com/samco/house/pull/42).\n```bash\nsh /srv/sam/x.sh\n```'
check "$(sh_ "$T/t3.jsonl" | wc -c | tr -d ' ')" 0 "stop: a clean reply passes (and an earlier turn's block is not read)"

# paste-ssh: runtime config and filesystem evidence, with no reads of this Mac's SSH files.
# A subprocess runs the real CLI/Stop entry points; replacing HOME only in that subprocess
# confines the default SSH config lookup, and pins host_name through the core's config key.
python3 - "$B/paste-paths" "$T" "$(cfg_own wharf-runs)" > "$T/ssh-tests" 2>&1 <<'PY'
import importlib.util, json, os, pathlib, subprocess, sys
from importlib.machinery import SourceFileLoader
tool, folder, own = sys.argv[1:]  # own: the suite's own wharf-runs dir, through cfg_own
loader = SourceFileLoader("paste_ssh_tests", tool)
spec = importlib.util.spec_from_loader(loader.name, loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)
root = pathlib.Path(folder) / "paste-ssh"
root.mkdir()
(root / "probe").touch()
(root / ".ssh").mkdir()
(root / ".ssh" / "config").write_text(m.SSH_CASE_CONFIG)
wharf = pathlib.Path(own)
wharf.mkdir(exist_ok=True)
(wharf / "host").write_text("terminal-test\n")
# a loaded Mac's stat may pass the live 100 ms deadline: the cases judge the rule, not the machine's load
env = dict(os.environ, HOME=str(root), REGATTA_LAPTOP="terminal-test", KEEL_PASTE_PROBE_SCALE="20")
env.pop("REGATTA_LAPTOPS", None)
def run(args, payload=None, **extra):
    return subprocess.run([sys.executable, tool] + args, env=dict(env, **extra),
                          input=json.dumps(payload) if payload is not None else None,
                          text=True, capture_output=True)
for label, line, want in m.ssh_cases(root):
    text = "```sh\n" + line + "\n```"
    doc = root / "paste.md"
    doc.write_text(text)
    cli = run([str(doc)])
    expected_line = (8 if label.startswith("after multiple heredocs")
                     else 5 if label.startswith(("after heredoc", "a group over lines")) else 2)
    # the existence test and the wrong-login rule are the Stop hook's alone: a file read (/finish over
    # dated docs) judges only what every host judges alike
    cli_want = "" if "does not exist" in want or " logs in as " in want or "ssh -t nas-worker" in want else want
    assert cli.returncode == bool(cli_want), (label, cli.stdout, cli.stderr)
    assert not cli.stderr or "Traceback" not in cli.stderr, (label, cli.stderr)
    if cli_want:
        assert cli_want in cli.stdout and f"{doc}:{expected_line}:" in cli.stdout, (label, cli.stdout)
    # the fixture is the reply's first block: the existence test and the login advice judge only the block the
    # owner copies, the last message's first one (a prose first block may still draw the first-block rule's own
    # finding, which names no reply line)
    payload = dict(last_assistant_message=text, stop_hook_active=False)
    hook = run(["--stop-hook"], payload)
    assert hook.returncode == 0 and not hook.stderr, (label, hook.stderr)
    if want:
        block = json.loads(hook.stdout)
        assert block["decision"] == "block" and want in block["reason"], (label, block)
        if "does not exist" in want:
            assert "replace the block in a new reply, never correct it in prose under it" in block["reason"], (label, block)
        assert f"reply line {expected_line}" in block["reason"] and "and resend it:" in block["reason"], block
        payload["stop_hook_active"] = True
        assert not run(["--stop-hook"], payload).stdout, label
    else:
        assert not hook.stdout or "(reply line" not in hook.stdout, (label, hook.stdout)
    print("ok", label)

# A missing local input is evidence only on the configured laptop. Remote rules apply everywhere.
doc.write_text(f"```sh\npython3 {root}/absent.py\n```")
assert run([str(doc)], REGATTA_LAPTOP="another-terminal").returncode == 0
assert run([str(doc)]).returncode == 0  # a file read never runs the existence test, on the laptop either
assert "does not exist" in run(["--stop-hook"], dict(last_assistant_message=doc.read_text(), stop_hook_active=False)).stdout
doc.write_text("```sh\nssh nas codex login\n```")
assert run([str(doc)], REGATTA_LAPTOP="another-terminal").returncode == 1
doc.write_text("```sh\ncat > scripts/new.py\n```\n\n```sh\npython3 scripts/new.py\n```")
assert run([str(doc)]).returncode == 1  # created files never carry into an unrelated block

# Include order, multiple aliases, wildcard defaults, negation and first User win as in ssh config.
ssh = root / ".ssh"
(ssh / "overrides").write_text("Host *\n User acct-other\n")
(ssh / "login").write_text("User acct-worker\n")
(ssh / "other-host").write_text("Host other\n User acct-other\n")
os.environ["PASTE_SSH_INCLUDE"] = env["PASTE_SSH_INCLUDE"] = str(ssh / "login")
os.environ.pop("PASTE_SSH_UNSET", None)
env.pop("PASTE_SSH_UNSET", None)
# the in-process alias reads get the subprocesses' scale: a loaded runner outran the live 100 ms
os.environ["KEEL_PASTE_PROBE_SCALE"] = "20"
worker = "/" + "/".join(("Users", "acct-worker", "task.py"))
for label, source, expected in m.ssh_config_cases():
    (ssh / "config").write_text(source)
    assert m.ssh_aliases(ssh / "config")["nas"] == expected, label
    doc.write_text(f"```sh\nssh nas 'python3 {worker}'\n```")
    cli = run([str(doc)])
    should_block = expected == ("acct-admin", "storage.invalid", "22")
    assert cli.returncode == 0, (label, cli.stdout, cli.stderr)  # a doc read never reads this host's config
    hook = run(["--stop-hook"], dict(last_assistant_message=doc.read_text(), stop_hook_active=False))
    assert bool(hook.stdout) == should_block and not hook.stderr, (label, hook.stdout, hook.stderr)
    if should_block:
        assert "ssh -t nas-worker" in json.loads(hook.stdout)["reason"], label
    print("ok", label)
(ssh / "more").write_text("Host nas-worker nas-jobs\n HostName storage.invalid\n User acct-worker\n")
(ssh / "config").write_text("Include more\nHost nas\n HostName storage.invalid\n User acct-admin\n"
                            "Host * !nas\n User acct-fallback\nHost *\n User acct-default\n")
aliases = m.ssh_aliases(ssh / "config")
assert aliases["nas"] == ("acct-admin", "storage.invalid", "22"), aliases
assert aliases["nas-worker"] == aliases["nas-jobs"] == ("acct-worker", "storage.invalid", "22"), aliases
assert not m.ssh_aliases(ssh / "absent")

for label, source, command, want in m.ssh_port_cases():
    (ssh / "config").write_text(source)
    doc.write_text("```sh\n" + command + "\n```")
    cli = run([str(doc)])
    cli_want = "" if "ssh -t nas-worker" in want else want  # the login rule is the Stop hook's alone
    assert cli.returncode == bool(cli_want), (label, cli.stdout, cli.stderr)
    hook = run(["--stop-hook"], dict(last_assistant_message=doc.read_text(), stop_hook_active=False))
    assert bool(hook.stdout) == bool(want) and not hook.stderr, (label, hook.stdout, hook.stderr)
    if want:
        assert cli_want in cli.stdout and want in json.loads(hook.stdout)["reason"], label
    print("ok", label)
# the stalled-read and scale cases judge the live deadlines: no scale in this process from here
os.environ.pop("KEEL_PASTE_PROBE_SCALE", None)
for label, ok in m.filesystem_cases(root) + m.ssh_deadline_cases(root) + m.worker_stream_case(root) + m.fence_cases(root):
    assert ok, label
    print("ok", label)

# Unknown login / unrelated physical host: no recommendation pretending to know the right alias.
body = "ssh nas 'sudo -u acct-worker /opt/bin/task'"
for aliases in ({}, {"nas": ("acct-admin", "storage.invalid"),
                     "elsewhere": ("acct-worker", "other.invalid")}):
    assert not list(m.paste_findings("```sh\n" + body + "\n```", laptop=False, aliases=aliases))
print("ok host scope, block scope and SSH config")

# The doc read prints one line per finding, a quoted body over lines included (/finish counts lines).
doc.write_text("```sh\nssh -t nas '\ncodex login\n'\n```")
cli = run([str(doc)])
assert cli.returncode == 1 and len(cli.stdout.splitlines()) == 1, cli.stdout
assert cli.stdout.rstrip().endswith("ssh -t nas '"), cli.stdout
print("ok the doc read prints one line per finding")
(wharf / "host").unlink()
PY
rc=$?
check "$rc" 0 "paste-ssh: F1–F4 block once, P1–P4 pass through CLI and Stop; host and config scope hold"
if [ "$rc" != 0 ]; then cat "$T/ssh-tests"; fi

# the declared line (rename S4, M3): the new one is said from S4, the old one still ends a reply until S8
tr_ "$T/t3n.jsonl" $'Pushed; the PR is WIP.\n\n✅ SAM, THIS SESSION IS DONE — IT LAUNCHES BY ITSELF.'
check "$(sh_ "$T/t3n.jsonl" | wc -c | tr -d ' ')" 0 "stop: the declared line in its new word passes"
tr_ "$T/t3o.jsonl" $'Pushed; the PR is WIP.\n\n✅ SAM, THIS SESSION IS DONE — IT LANDS BY ITSELF.'
check "$(sh_ "$T/t3o.jsonl" | wc -c | tr -d ' ')" 0 "  and the old one (a session started before S4) is still accepted, not held"
tr_ "$T/t3x.jsonl" $'Pushed; the PR is WIP.\n\n✅ SAM, THIS SESSION IS DONE — IT SAILS BY ITSELF.'
check "$(sh_ "$T/t3x.jsonl" | grep -c 'is not one of the fixed closing lines')" 1 "  while a line in neither word is held"
check "$(grep -c 'IT LANDS BY ITSELF\.' "$0") $(grep -c 'IT LAUNCHES BY ITSELF\.' "$0")" "1 1" "rename guard: the old declared line's fixture keeps its land word (IT LANDS / IT LAUNCHES BY ITSELF)"

# owed-lists (docs/record/owed-check-2026-10-02.md): every item says how it was checked; since backlog-flow S2
# (docs/backlog-flow-2026-12-18.md) it names its `next:` too, and `ask?` blocks; `keel/owed-next` off is the old rule
tr_ "$T/t4.jsonl" $'Done.\n\n**Still owed by you:**\n- Delete the key from settings.json.\n- Paste prompt 2.'
check "$(sh_ "$T/t4.jsonl" | grep -c 'owed or carried item(s) without a next: home')" 1 "stop: an owed-list with unhomed items blocks"
tr_ "$T/t5.jsonl" $'**Still owed by you:**\n- Delete the key. checked: absent in settings.json\n- Paste prompt 2. not checked: needs the other transcript — ask?'
out=$(sh_ "$T/t5.jsonl")
check "$(printf '%s' "$out" | grep -c 'asks Sam (do it, check it, or give it a home): - Paste prompt 2')" 1 "stop: a checked item with no next: and an \`ask?\` item block, the ask named"
check "$(printf '%s' "$out" | grep -c 'next: fleet .*next: desk .*next: watch .*next: owner')" 1 "  and the finding names the four homes"
tr_ "$T/t5n.jsonl" $'**Open items carried forward:**\n- Delete the key. next: fleet — claude/host/2026-12-18-drop-key checked: pickup seeds --mine → started\n- Paste prompt 2. next: owner — hand k7mq2x not checked: only your terminal reaches it'
check "$(sh_ "$T/t5n.jsonl" | wc -c | tr -d ' ')" 0 "stop: every item with its next: and its check passes"
tr_ "$T/t5p.jsonl" $'**Still owed by you:**\n- Press the hub\'s pairing button. next: owner — TODO.md '$'[hub-pairing] not checked: physical'   # split: todo-md's lint reads this file
check "$(sh_ "$T/t5p.jsonl" | wc -c | tr -d ' ')" 0 "stop: a physical step owed to the owner is homed as next: owner — its TODO.md item (round 1's review)"
mkdir -p "$(cfg_own keel)" && printf '%s\n' '# the owner' off > "$(cfg_own keel/owed-next)"
check "$(sh_ "$T/t5.jsonl" | wc -c | tr -d ' ')" 0 "stop: keel/owed-next off restores the old rule: every item checked, an ask included, passes"
check "$(sh_ "$T/t4.jsonl" | grep -c 'owed item(s) without a check')" 1 "  and an unchecked item still blocks, in the old words"
check "$(cd "$B/.." && python3 bin/paste-paths --limit keel/owed-next)" off "  paste-paths --limit reads it as the hook does (regatta limit's trial read)"
rm -f "$(cfg_own keel/owed-next)"
check "$(cd "$B/.." && python3 bin/paste-paths --limit keel/owed-next)" on "  and unset, on: the default"
tr_ "$T/t6.jsonl" $'The owed list should name its checks.\nNothing carried forward.\n```text\nStill owed:\n- inside a fence\n```'
check "$(sh_ "$T/t6.jsonl" | wc -c | tr -d ' ')" 0 "stop: prose about owed lists, and a fenced one, pass"

# later work kept in chat (Sam, 2026-11-02: "Once I close it, what's going to happen to these notes?")
tr_ "$T/l1.jsonl" $'Landed.\n\nNotes for later, none started:\n\n- Cached login readings that go stale.\n- The node never pushes.'
check "$(sh_ "$T/l1.jsonl" | grep -c 'later work with no home (Notes for later, none started:)')" 1 "stop: a later-work list with no home blocks, naming its heading"
tr_ "$T/l2.jsonl" $'**For a follow-up session, two fixes:**\n- Stale readings.\n\n### Follow-ups\n- Retry limit stops.'
check "$(sh_ "$T/l2.jsonl" | grep -c 'For a follow-up session, two fixes: | Follow-ups)')" 1 "  a bold heading and a # heading both count"
tr_ "$T/l3.jsonl" $'Notes for later:\n- Stale readings.\n\nAll of them are in TODO.md as [ci-lanes-session].'
check "$(sh_ "$T/l3.jsonl" | wc -c | tr -d ' ')" 0 "stop: the same list passes once the reply names TODO.md"
tr_ "$T/l4.jsonl" $'Found on the way, for other sessions:\n- The node never pushes.\n\nSeeded as a `/todo handoff` branch.'
check "$(sh_ "$T/l4.jsonl" | wc -c | tr -d ' ')" 0 "  or a hand-off"
tr_ "$T/l5.jsonl" $'Follow-ups fixed at the landing:\n- The stub checks its arguments.\n\nBoth are worth a follow-up.\n```text\nNotes for later:\n- inside a fence\n```'
check "$(sh_ "$T/l5.jsonl" | wc -c | tr -d ' ')" 0 "stop: a done list, a follow-up in prose, and a fenced list pass"
tr_ "$T/l6.jsonl" $'The second follow-ups\' deep review is back with two confirmed bugs in the fence:\n- one'
check "$(sh_ "$T/l6.jsonl" | wc -c | tr -d ' ')" 0 "  and a sentence (the replay's false blocks, 2026-11-02)"
tr_ "$T/l7.jsonl" $'[house#148 (modes follow-ups)](https://github.com/samco/house/pull/148):\n- two'
check "$(sh_ "$T/l7.jsonl" | wc -c | tr -d ' ')" 0 "  a PR link"
tr_ "$T/l8.jsonl" $'Three follow-ups to do here:\n- three'
check "$(sh_ "$T/l8.jsonl" | wc -c | tr -d ' ')" 0 "  work under way"
tr_ "$T/l9.jsonl" $'Follow-ups, in the PR body:\n- four'
check "$(sh_ "$T/l9.jsonl" | wc -c | tr -d ' ')" 0 "  and a list homed in the PR body"
# a home is judged per list (the landing review, 2026-11-03: a "queued" or a docs/ citation elsewhere let 3 of 4 pass)
tr_ "$T/la.jsonl" $'CI\'s check was queued when I stopped; see docs/pace-2026-10-30.md.\n\n**Notes for later:**\n- window_max.\n\nShipped.'
check "$(sh_ "$T/la.jsonl" | grep -c 'later work with no home (Notes for later:)')" 1 "stop: a home word outside the list's own block homes nothing"
tr_ "$T/lb.jsonl" $'Notes for later:\n- a\n\nIn TODO.md as [a].\n\nFor another session:\n- b'
check "$(sh_ "$T/lb.jsonl" | grep -c 'later work with no home (For another session:)')" 1 "  one homed list leaves a second unhomed one blocked"
tr_ "$T/lc.jsonl" $'Follow-ups not yet filed:\n- a'
check "$(sh_ "$T/lc.jsonl" | grep -c 'later work with no home')" 1 "  a negated done-word still defers"

tr_ "$T/ld.jsonl" $'Follow-ups:\n- a\n- b\n\nBoth dispatched: claude/x/a, claude/x/b.'
check "$(sh_ "$T/ld.jsonl" | wc -c | tr -d ' ')" 0 "  a list dispatched in the paragraph after it passes"
tr_ "$T/le.jsonl" $'A few follow-up questions:\n- a\n\nFollow-up fixes:\n- b\n\nFor later reference:\n- c\n\nReview of `modes-followups-2`:\n- d'
check "$(sh_ "$T/le.jsonl" | wc -c | tr -d ' ')" 0 "  questions, fixes, a reference list and a branch in inline code defer nothing"
IS=issue  # construct fixture citations so online lint reads no synthetic key or malformed citation here
tr_ "$T/lf.jsonl" $'Notes for later:\n- Stale readings.\n\nSee '"$IS"$' [ci-lanes-session].'
check "$(sh_ "$T/lf.jsonl" | wc -c | tr -d ' ')" 0 "stop: issue [<id>] passes as a recorded home (issue loop S4)"
tr_ "$T/lg.jsonl" $'Notes for later:\n- Stale readings (`'"$IS"$' [ci-lanes-session]`).\n\n### Follow-ups\n- Retry limit stops — '"$IS"$'\n  [retry-limit-stops].'
check "$(sh_ "$T/lg.jsonl" | wc -c | tr -d ' ')" 0 "  backticked and line-wrapped issue [<id>] citations pass too"
tr_ "$T/lg2.jsonl" $'Notes for later:\n- '"$IS"$' [stale-cache]: the cache reads stale\n- Filed '"$IS"$' [ci-lanes]: the logbook has it'
check "$(sh_ "$T/lg2.jsonl" | wc -c | tr -d ' ')" 0 "  an issue [<id>]: followed by its description passes (only a colon then a URL is a reference definition)"
for bad in 'Issue [ci-lanes-session]' "$IS [WIP]" "$IS [12]" "$IS [<id>]" "$IS [bad_key]" \
           "$IS [abcdefghijklmnopqrstuvwxyz]" "$IS [foo-bar](https://example.com)" $'issue\n[foo-bar]: https://example.com'; do
  tr_ "$T/lh.jsonl" $'Notes for later:\n- Stale readings — '"$bad"
  check "$(sh_ "$T/lh.jsonl" | grep -c 'later work with no home')" 1 "  not an issue key ($bad): still blocks"
done
tr_ "$T/li.jsonl" $'Tracked earlier under '"$IS"$' [ci-lanes-session].\n\n**Notes for later:**\n- window_max.\n\nShipped.'
check "$(sh_ "$T/li.jsonl" | grep -c 'later work with no home (Notes for later:)')" 1 "  issue [<id>] outside the list's own block homes nothing"
tr_ "$T/lj.jsonl" $'Notes for later:\n- Stale readings (`outbox bug-0123456789abcdef0123: [stale-readings] waits`).'
check "$(sh_ "$T/lj.jsonl" | wc -c | tr -d ' ')" 0 "stop: todo-md outbox bug-<20hex> receipt passes as a recorded home"
tr_ "$T/lk.jsonl" $'Notes for later:\n- Deferred — outbox df-0123456789abcdef0123: 1 finding(s) wait.\n\n### Follow-ups\n- Overflow — `outbox cm-0123456789abcdef0123: 2 more wait`.\n\n### Future work\n- More — outbox\n  `mr-0123456789abcdef0123`.'
check "$(sh_ "$T/lk.jsonl" | wc -c | tr -d ' ')" 0 "  df-, cm- and line-wrapped mr- outbox receipts pass too"
for bad in 'Outbox bug-0123456789abcdef0123' 'outbox bug-012345' 'outbox bug-0123456789abcdef01234' \
           'outbox xy-0123456789abcdef0123' 'outbox bug-0123456789ABCDEF0123'; do
  tr_ "$T/ll.jsonl" $'Notes for later:\n- Stale readings — '"$bad"
  check "$(sh_ "$T/ll.jsonl" | grep -c 'later work with no home')" 1 "  not an outbox receipt ($bad): still blocks"
done
tr_ "$T/ln.jsonl" $'Notes for later:\n- Stale cache — outbox bug-0123456789abcdef0123: [stale-cache] dropped, never sent: its caller is told'
check "$(sh_ "$T/ln.jsonl" | grep -c 'later work with no home')" 1 "  a dropped, never sent outbox line is no receipt: still blocks"
tr_ "$T/lnw.jsonl" $'Notes for later:\n- Stale cache — outbox bug-0123456789abcdef0123: [stale-cache]\n  dropped, never sent: its caller is told'
check "$(sh_ "$T/lnw.jsonl" | grep -c 'later work with no home')" 1 "  a dropped, never sent line wrapped onto the next line still blocks"
for def in '#anchor' '../x' '/path'; do
  tr_ "$T/ld.jsonl" "$(printf 'Notes for later:\n- Stale cache, see the known issue\n[stale-cache]: %s' "$def")"
  check "$(sh_ "$T/ld.jsonl" | grep -c 'later work with no home')" 1 "  a reference definition opening its line (target $def) is no issue citation: still blocks"
done
tr_ "$T/lm.jsonl" $'Earlier: outbox bug-0123456789abcdef0123: [x] waits.\n\n**Notes for later:**\n- window_max.\n\nShipped.'
check "$(sh_ "$T/lm.jsonl" | grep -c 'later work with no home (Notes for later:)')" 1 "  outbox receipt outside the list's own block homes nothing"

# a command handed inline (the owner, 2026-11-23: "Never ask or remind me to paste anything without such code
# block"): a backticked shell command in the closing line, or a "your step" / "Do this now" line, must stand in
# a fenced block of the reply too — mechanical, no reading of what the sentence asks
INL='a command given inline only'
tr_ "$T/p1.jsonl" $'Restarted nothing yet.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — run `ssh nas sudo systemctl restart beacon` on the NAS.'
check "$(sh_ "$T/p1.jsonl" | grep -cF "$INL (\`ssh nas sudo systemctl restart beacon\`)")" 1 "inline: a command in the closing line only is refused, the finding naming it"
check "$(sh_ "$T/p1.jsonl" | grep -c 'Do this now.*repeat that block on every reminder')" 1 "  and the fix puts it in a Do this now block at the top, repeated on every reminder"
tr_ "$T/p2.jsonl" $'**Do this now**\n\n```bash\nssh nas sudo  systemctl restart beacon\n```\n\nRestarted nothing yet.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — run `ssh nas sudo systemctl restart beacon` on the NAS.'
check "$(sh_ "$T/p2.jsonl" | grep -c "$INL")" 0 "inline: the same command also in a fenced block passes (whitespace collapsed)"
tr_ "$T/p2b.jsonl" $'```bash\ncd /srv/sam/house\nmake check\n```\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — your `cd /srv/sam/house make check` run.'
check "$(sh_ "$T/p2b.jsonl" | grep -c "$INL")" 0 "  as does one the block holds as a whole, its lines joined"
tr_ "$T/p3.jsonl" $'Your step: `git push origin main` from the laptop.\nThen, Do this now: `bash /srv/sam/house/bin/check --ci`.\n\nI wait.'
check "$(sh_ "$T/p3.jsonl" | grep -cF "$INL (\`git push origin main\`, \`bash /srv/sam/house/bin/check --ci\`)")" 1 "inline: commands in a \"your step\" and a \"Do this now\" line with no fenced block are refused"
tr_ "$T/p3b.jsonl" $'Then: `/srv/sam/house/modules/helm/libexec/helm report` is yours to DO THIS NOW.'
check "$(sh_ "$T/p3b.jsonl" | grep -c "$INL")" 1 "  a path holding libexec/ is a command, the phrase matched in any case"
tr_ "$T/p4.jsonl" $'Logged out on the NAS.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — log in on the NAS (your step 2 above), then say go.'
check "$(sh_ "$T/p4.jsonl" | grep -c "$INL")" 0 "inline: a closing line naming the step without a command passes"
tr_ "$T/p5.jsonl" $'Updated.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — read `modules/keel/README.md` and set `wharf-runs/run-cap`.'
check "$(sh_ "$T/p5.jsonl" | grep -c "$INL")" 0 "inline: a file path and a config key in the closing line pass"
tr_ "$T/p6.jsonl" $'Ran `bash modules/keel/tests/check.sh`: all pass, and `git push` went through.\n\n✅ SAM, IT\'S FINE — THIS SESSION IS REALLY DONE. YOU HAVEN\'T FORGOTTEN ANYTHING.'
check "$(sh_ "$T/p6.jsonl" | grep -c "$INL")" 0 "inline: a command in an ordinary report line passes"
tr_ "$T/p6b.jsonl" $'✅ pushed with `git push`.\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — the check.'
check "$(sh_ "$T/p6b.jsonl" | grep -c "$INL")" 0 "  as does an earlier marked line: only the last is the closing line"
tr_ "$T/p7.jsonl" $'Notes:\n\n```text\nyour step: `ssh nas reboot` then Do this now `git pull`\n```\n\nNothing else.'
check "$(sh_ "$T/p7.jsonl" | grep -c "$INL")" 0 "inline: a fenced line holding \"your step\" passes (a sanity case: p7b shows a fenced line is never read)"
tr_ "$T/p7b.jsonl" $'⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — `git push` first.\n\n```text\n✅ quoted, your step\n```'
check "$(sh_ "$T/p7b.jsonl" | grep -cF "$INL (\`git push\`)")" 1 "  nor is a fenced marked line ever the closing line: the ⏳ line above it is"
tr_ "$T/p8.jsonl" $'Checked.\n\n✅ SAM, THIS SESSION IS WAITING FOR NOTHING — ran `bash tests/check.sh`, green.'
check "$(sh_ "$T/p8.jsonl" | grep -c "$INL")" 1 "inline: the accepted cost — a ✅ line reporting a command the session ran is refused too"
check "$(sh_ "$T/p8.jsonl" | grep -c 'name a command the session ran without backticks, or put it in a fenced code block with no heading over it')" 1 "  its fix offers no backticks or a fence with no heading, which a ✅ line can carry"
check "$(sh_ "$T/p8.jsonl" | grep -c 'do not resend it')" 1 "  and asks for the changed lines only: its fix names no Do this now block"
tr_ "$T/p8c.jsonl" $'Checked.\n\n🛑 SAM, THIS SESSION IS WAITING FOR NOTHING — ran `bash /srv/sam/house/tests/check.sh`, green.'
check "$(sh_ "$T/p8c.jsonl" | grep -c 'without backticks')" 1 "  a WAITING FOR NOTHING line gets that fix whatever mark it was typed with"
tr_ "$T/p8b.jsonl" $'```bash\nbash /srv/sam/house/tests/check.sh\n```\n\nChecked.\n\n✅ SAM, THIS SESSION IS WAITING FOR NOTHING — ran `bash /srv/sam/house/tests/check.sh`, green.'
check "$(sh_ "$T/p8b.jsonl" | wc -c | tr -d ' ')" 0 "  and that fence, with no heading, passes every check"
tr_ "$T/p9.jsonl" $'**Do this now**\n\n```bash\ngit push origin main\n```\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — run `$ git push origin main`.'
tr_ "$T/p9b.jsonl" $'🛑 SAM, THIS SESSION IS WAITING FOR YOU — run ``git log --format=`%H` `` here.'
check "$(sh_ "$T/p9b.jsonl" | grep -cF "$INL (\`\` git log --format=\`%H\` \`\`)")" 1 "inline: a span holding a backtick is named in a longer backtick run"
check "$(sh_ "$T/p9.jsonl" | grep -c "$INL")" 0 "inline: a \`\$ \` prompt is dropped before the span is matched"
tr_ "$T/p10.jsonl" $'Merged #648, see [house#589](https://github.com/samco/house/pull/589) and [x](vscode://file/a).\n\n**Still owed by you:**\n- Delete the key.\n\nNotes for later:\n- a\n\n⏳ SAM, THIS SESSION IS WAITING FOR YOU — run `ssh nas sudo reboot`.'
check "$(sh_ "$T/p10.jsonl" | grep -c 'the closing line opens with .*: start it with')" 1 "inline: its finding comes after the closing line's, so the six-finding cut keeps a wrong mark"

# a paste asked for by name with no block (the owner, 2026-11-27: "this happened a dozen-too-many times"):
# a reminder names no command, so the inline check above never saw it
ASK='a paste asked for with no block in the reply'
tr_ "$T/q1.jsonl" $'Both batches are building.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — re-run the same paste so the 40 runs start, then send `ran`'
check "$(sh_ "$T/q1.jsonl" | grep -cF "$ASK")" 1 "paste ask: a 🛑 line asking to re-run \"the same paste\" with no block is refused"
check "$(sh_ "$T/q1.jsonl" | grep -c 'repeats the block itself')" 1 "  and the fix repeats the block, never a pointer to an earlier one"
tr_ "$T/q2.jsonl" $'**Do this now**\n\n```\nbash /srv/sam/house/bin/start sonnet\n```\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — re-run the same paste so the 40 runs start, then send `ran`'
check "$(sh_ "$T/q2.jsonl" | grep -cF "$ASK")" 0 "paste ask: the same line with the block in the reply passes"
tr_ "$T/q3.jsonl" $'**Do this now:** the token paste from my last message is still waiting.\n\nNothing else changed.'
check "$(sh_ "$T/q3.jsonl" | grep -cF "$ASK")" 1 "paste ask: a Do this now line pointing at an earlier message's paste is refused"
tr_ "$T/q4.jsonl" $'The batch stopped at the cap.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — say go and I\'ll re-run it with a higher cap.'
check "$(sh_ "$T/q4.jsonl" | grep -cF "$ASK")" 0 "paste ask: the session's own re-run is no paste asked of the owner"
tr_ "$T/q5.jsonl" $'Your paste ran: 40 runs started.\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — the 40 runs, about 3 h.'
check "$(sh_ "$T/q5.jsonl" | grep -cF "$ASK")" 0 "paste ask: a report of a paste that ran asks nothing"
check "$(sh_ "$T/p4.jsonl" | grep -cF "$ASK")" 0 "paste ask: a step that is no paste (a login) passes"
tr_ "$T/q6.jsonl" $'Fixed the remote copy.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — run the paste above in a plain terminal'
check "$(sh_ "$T/q6.jsonl" | grep -cF "$ASK")" 1 "paste ask: \"run the paste above\" with no block anywhere is refused"
# the boundary (the landing review's probes): only a pointer at a paste that exists elsewhere, only on a reply that asks
n=7
for line in 'paste the new API token into this chat, then say go' 'review the paste-paths change, then say go' \
            'copy-paste the token into Settings' 'say go and I can re-run it with a higher cap' \
            'approve the PR; CI will re-run the tests' 'dry-run the command and send me what it prints' \
            'review the paste ask on the PR' 'answer D1 of the paste check design' \
            'open Settings and click the Paste button' 'approve, then I run the command from my side' \
            'answer the question in the line above' 'send me what the paste printed' \
            'tell me whether the paste worked'; do
  tr_ "$T/q$n.jsonl" "Built it."$'\n\n'"🛑 SAM, THIS SESSION IS WAITING FOR YOU — $line"
  check "$(sh_ "$T/q$n.jsonl" | grep -cF "$ASK")" 0 "paste ask: no pointer at an earlier paste passes ($line)"
  n=$((n + 1))
done
tr_ "$T/q20.jsonl" $'Your step 2 (the paste) ran fine.\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — the check.'
check "$(sh_ "$T/q20.jsonl" | grep -cF "$ASK")" 0 "paste ask: a ⏳ reply's report of the paste asks nothing"
tr_ "$T/q22.jsonl" $'Your step 2 (the paste) ran fine.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — log in to gh on the laptop'
check "$(sh_ "$T/q22.jsonl" | grep -cF "$ASK")" 0 "paste ask: a 🛑 reply's report of the paste that ran is no pointer"
tr_ "$T/q23.jsonl" $'Built it.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — re-run the same command so the runs start'
check "$(sh_ "$T/q23.jsonl" | grep -cF "$ASK")" 0 "paste ask: \"the same command\" is a miss accepted: the session's re-runs say it too"
n=26
for line in 'say go and I re-run the same command in a fresh session' 'CI runs the same command on Linux; approve the PR' \
            'the last command failed with 403: log in to gh on the laptop' 'my last command timed out; approve the retry' \
            'answer D1 in the summary block above' 'pick from the options block above' \
            'reply go and I apply the same block to the other two repos' 'the previous block of tests failed; approve a retry' \
            'the command above failed with 403: log in to gh on the laptop' 'the commands above all passed; approve the PR' \
            'the command in my last message failed with 403: log in to gh on the laptop' 'the copy-paste above had a typo; approve the fix' \
            'the copy/paste above had a typo; approve the fix' 'the copy & paste above had a typo; approve the fix' \
            'the copy‑paste above had a typo; approve the fix' 'say go and I paste in my earlier notes'; do
  tr_ "$T/q$n.jsonl" "Built it."$'\n\n'"🛑 SAM, THIS SESSION IS WAITING FOR YOU — $line"
  check "$(sh_ "$T/q$n.jsonl" | grep -cF "$ASK")" 0 "paste ask: a report of the session's own command or a quote block passes ($line)"
  n=$((n + 1))
done
tr_ "$T/q24.jsonl" $'Your step ran: the same paste started 40 runs.\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — the 40 runs.'
check "$(sh_ "$T/q24.jsonl" | grep -cF "$ASK")" 0 "paste ask: under ⏳ a your-step line naming the same paste is a report"
tr_ "$T/q25.jsonl" $'Built it.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — re-run the earlier pastes so the runs start'
check "$(sh_ "$T/q25.jsonl" | grep -cF "$ASK")" 1 "paste ask: a plural pointer (\"the earlier pastes\") is refused"
tr_ "$T/q21.jsonl" $'Done.\n\n✅ SAM, THIS SESSION IS WAITING FOR NOTHING — your step is done: the paste ran'
check "$(sh_ "$T/q21.jsonl" | grep -cF "$ASK")" 0 "paste ask: a ✅ reply naming the paste that ran asks nothing"

# an ask to run, paste or type with no block (stop-backref-redo): the closing line's verbs, never a pointer phrase
MV='an ask to run, paste or type with no block in the reply'
tr_ "$T/mv1.jsonl" $'Built it.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — paste the landing line from three messages up to land it'
check "$(sh_ "$T/mv1.jsonl" | grep -cF "$MV")" 1 "move ask: a paste of a named line with no block is refused, whatever it points at"
check "$(sh_ "$T/mv1.jsonl" | grep -c 'Do this now')" 1 "  and its fix puts the move in a Do this now block"
tr_ "$T/mv2.jsonl" $'The NAS is down.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — power the NAS on, then say "go"'
check "$(sh_ "$T/mv2.jsonl" | grep -cF "$MV")" 1 "move ask: a chat word to type with no block is refused"
tr_ "$T/mv3.jsonl" $'**Do this now**\n\n```\ngo\n```\n\nThe NAS is down.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — power the NAS on, then say "go"'
check "$(sh_ "$T/mv3.jsonl" | grep -cF "$MV")" 0 "  the same reply carrying the word in a block passes"
check "$(sh_ "$T/mv2.jsonl" true | wc -c | tr -d ' ')" 0 "  and a reply already blocked once is let stop"
tr_ "$T/mv4.jsonl" $'Built it.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — log in to gh on the laptop; the nightly run starts at 10:00'
check "$(sh_ "$T/mv4.jsonl" | grep -cF "$MV")" 0 "move ask: a hand step and a run as a noun ask nothing to type"
tr_ "$T/mv5.jsonl" $'Please run the migration script on host-a.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — approve the merge'
check "$(sh_ "$T/mv5.jsonl" | grep -cF "$MV")" 0 "move ask: a report in the body is never read"
tr_ "$T/mv7.jsonl" $'Built it.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — run `ssh nas sudo tailscale up` on the NAS'
check "$(o=$(sh_ "$T/mv7.jsonl"); printf %s "$o" | grep -cF "$INL"; printf %s "$o" | grep -cF "$MV")" "$(printf '1\n0')" "move ask: the inline command's finding speaks alone on the same ask"
tr_ "$T/mv6.jsonl" $'Built it.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — run the line above to land it'
check "$(o=$(sh_ "$T/mv6.jsonl"); printf %s "$o" | grep -cF 'a closing line that points elsewhere'; printf %s "$o" | grep -cF "$MV")" "$(printf '1\n1')" "move ask: the closing pointer's fix asks no block, so both speak"
tr_ "$T/q42.jsonl" $'Built it.\n\n⏳ SAM, THIS SESSION IS WAITING FOR YOU — re-run the same paste so the runs start'
check "$(sh_ "$T/q42.jsonl" | grep -cF "$ASK")" 1 "paste ask: a WAITING FOR YOU line typed with ⏳ asks all the same (judged by its kind)"
check "$(o=$(sh_ "$T/q42.jsonl"); printf %s "$o" | grep -cF 'a closing line that points elsewhere'; printf %s "$o" | grep -cF "$MV")" "$(printf '0\n0')" "move ask: the paste ask's finding speaks alone on the same ask (no closing pointer here)"
n=43
for line in 'the copy and paste above had a typo; approve the fix' 'the cut and paste above had a typo; approve the fix' \
            'the copy+paste above had a typo; approve the fix' 'the copy–paste above had a typo; approve the fix' \
            'the copy paste above had a typo; approve the fix' 'the copy — paste above had a typo; approve the fix'; do
  tr_ "$T/q$n.jsonl" "Built it."$'\n\n'"🛑 SAM, THIS SESSION IS WAITING FOR YOU — $line"
  check "$(sh_ "$T/q$n.jsonl" | grep -cF "$ASK")" 0 "paste ask: the copy-and-paste verb pair is no pointer ($line)"
  n=$((n + 1))
done
tr_ "$T/q49.jsonl" $'Built it.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — copy the same paste into the other terminal'
check "$(sh_ "$T/q49.jsonl" | grep -cF "$ASK")" 1 "paste ask: \"copy the same paste\" still points (the verb pair is read before a place only)"
tr_ "$T/q50.jsonl" $'**Do this now:** re-run the same paste from my last message.\n\nI checked:\n✅ tests\n✅ lint'
check "$(sh_ "$T/q50.jsonl" | grep -cF "$ASK")" 1 "paste ask: a body checklist's ✅ lines are no ✅ closing line"
n=51
for line in 'copy and paste from my last message into the build terminal' 'copy paste above into the terminal' \
            'cut and paste from my last message' 'copy + paste above, then say go'; do
  tr_ "$T/q$n.jsonl" "Built it."$'\n\n'"🛑 SAM, THIS SESSION IS WAITING FOR YOU — $line"
  check "$(sh_ "$T/q$n.jsonl" | grep -cF "$ASK")" 1 "paste ask: the imperative verb pair points ($line)"
  n=$((n + 1))
done
tr_ "$T/q55.jsonl" $'Built it.\n\n🛑 Waiting on you: re-run the same paste'
check "$(sh_ "$T/q55.jsonl" | grep -cF "$ASK")" 1 "paste ask: a 🛑 line that is no fixed closing line asks by its typed mark"
tr_ "$T/q56.jsonl" $'Your step ran: the same paste started 40 runs.\n\n⏳ Waiting on the 40 runs, about 3 h.'
check "$(sh_ "$T/q56.jsonl" | grep -cF "$ASK")" 0 "paste ask: a free-form ⏳ last line still reports"
tr_ "$T/q57.jsonl" $'Built it.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — approve the PR: it blocks "the paste above" pointers'
check "$(sh_ "$T/q57.jsonl" | grep -cF "$ASK")" 0 "paste ask: a quoted phrase names the pointer, never points"
tr_ "$T/q58.jsonl" $'Built it.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — review the hook that refuses `the same paste` with no block'
check "$(sh_ "$T/q58.jsonl" | grep -cF "$ASK")" 0 "  …a backticked one too"
tr_ "$T/q59.jsonl" $'Built it.\n\nSAM, THIS SESSION IS WAITING FOR YOU — re-run the same paste from my last message'
check "$(sh_ "$T/q59.jsonl" | grep -cF "$ASK")" 1 "paste ask: a fixed WAITING FOR YOU line typed with no mark is judged by its kind"
tr_ "$T/q60.jsonl" $'Built it.\n\n🛑 Waiting on you: re-run the same paste\n\n- [doc](/srv/x/a b.md)'
check "$(sh_ "$T/q60.jsonl" | grep -cF "$ASK")" 1 "paste ask: a bulleted link, its path holding a space, is a link line after the 🛑 line"
tr_ "$T/q61.jsonl" $'Built it.\n\n🛑 Waiting on you: the log is long; don\'t paste above 100 lines into the chat'
check "$(sh_ "$T/q61.jsonl" | grep -cF "$ASK")" 0 "paste ask: \"paste above 100 lines\" is a quantity, no place"
q62="$(python3 -c 'print("Built it.\n\n" + ",".join(["https://x"] * 24) + " x")')"
tr_ "$T/q62.jsonl" "$q62"
check "$(sh_ "$T/q62.jsonl" | grep -cF "$ASK")" 0 "paste ask: comma-joined URLs on the last line end at once (no backtracking)"
tr_ "$T/q63.jsonl" $'Fixed the token.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — re-run the same paste.\n\n⏳ CI still running'
check "$(sh_ "$T/q63.jsonl" | grep -cF "$ASK")" 1 "paste ask: a ⏳ note after the fixed 🛑 line is no ⏳ report"
tr_ "$T/q64.jsonl" $'**Do this now:** re-run the same paste from my last message.\n\nI checked:\n✅ tests\n⏳ CI'
check "$(sh_ "$T/q64.jsonl" | grep -cF "$ASK")" 1 "paste ask: a body checklist's ⏳ line is no ⏳ closing line"
tr_ "$T/q65.jsonl" $'**Do this now:** re-run the same paste.\n\n⏳ CI is still running on the PR.\n\nAnything else: just ask.'
check "$(sh_ "$T/q65.jsonl" | grep -cF "$ASK")" 1 "  …nor one with prose after it"
tr_ "$T/q66.jsonl" $'Your step ran: the same paste started 40 runs.\n\n⏳ Waiting on the 40 runs, about 3 h.\n\n[regatta#1 (x)](https://github.com/o/r/pull/1)'
check "$(sh_ "$T/q66.jsonl" | grep -cF "$ASK")" 0 "paste ask: a free-form ⏳ last line still reports with a link after it"

# closing pointer (12-07 sitting D2-A / embark 2026-12-07; me/core.md: "carries its own lines or a link, never 'the line above'")
CP='a closing line that points elsewhere'
tr_ "$T/cp1.jsonl" $'**Do this now**\n\n```sh\ngit status\n```\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — run the line above'
check "$(sh_ "$T/cp1.jsonl" | grep -cF "$CP")" 1 "closing pointer: a 🛑 line pointing to the line above refuses even with a fenced block"
check "$(sh_ "$T/cp1.jsonl" | grep -c "carries its own lines or a link, never 'the line above'")" 1 "  quotes core.md's words"
check "$(sh_ "$T/cp1.jsonl" | grep -c 'do not resend it')" 1 "  asks for the changed lines only (not a resend)"
check "$(sh_ "$T/cp1.jsonl" true | wc -c | tr -d ' ')" 0 "  refuses once (stop_hook_active)"
for line in 'the line above' 'the command above' 'the block above' 'the link above' 'the line in Do this now' \
            'the command above starts it' 'the command above failed' 'paste below' 'copy from my last message'; do
  tr_ "$T/cp2.jsonl" $'**Do this now**\n\n```sh\ngit status\n```\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — '"$line"
  check "$(sh_ "$T/cp2.jsonl" | grep -cF "$CP")" 1 "closing pointer: refuses '$line' with block"
  check "$(sh_ "$T/cp2.jsonl" | grep -c 'do not resend it')" 1 "  and '$line' asks for lines only"
done
tr_ "$T/cp3.jsonl" $'Built it.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — the command above starts it'
check "$(sh_ "$T/cp3.jsonl" | grep -cF "$CP")" 1 "closing pointer: refuses without a fenced block too"
tr_ "$T/cp4.jsonl" $'Built it.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — run the paste above'
check "$(o=$(sh_ "$T/cp4.jsonl"); printf %s "$o" | grep -cF "$CP"; printf %s "$o" | grep -cF "$ASK")" "$(printf '1\n1')" \
  "closing pointer: 'the paste above' without a block fires both findings in one stop"
tr_ "$T/cp5.jsonl" $'**Do this now**\n\n```sh\ngit status\n```\n\nThe line above runs `git status`.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — run `git status`'
check "$(sh_ "$T/cp5.jsonl" | wc -c | tr -d ' ')" 0 "closing pointer: body words pass"
tr_ "$T/cp6.jsonl" $'Built it.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — approve the PR: it refuses "the line above" and `the line in Do this now`'
check "$(sh_ "$T/cp6.jsonl" | wc -c | tr -d ' ')" 0 "closing pointer: quoted and backticked phrases pass"
tr_ "$T/cp7.jsonl" $'Done.\n\n✅ SAM, THIS SESSION IS WAITING FOR NOTHING — the command above passed'
check "$(sh_ "$T/cp7.jsonl" | wc -c | tr -d ' ')" 0 "closing pointer: ✅ line passes"
tr_ "$T/cp8.jsonl" $'Started.\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — waiting on the command above'
check "$(sh_ "$T/cp8.jsonl" | wc -c | tr -d ' ')" 0 "closing pointer: ⏳ line passes"
tr_ "$T/cp9.jsonl" $'Built it.\n\n⏳ SAM, THIS SESSION IS WAITING FOR YOU — run the line above'
check "$(o=$(sh_ "$T/cp9.jsonl"); printf %s "$o" | grep -cF "$CP"; printf %s "$o" | grep -c 'the closing line opens with')" "$(printf '1\n1')" \
  "closing pointer: WAITING FOR YOU typed with ⏳ still gets judged by its kind's 🛑 mark"
tr_ "$T/cp10.jsonl" $'Settled.\n\n🛑 SAM, THIS SESSION IS WAITING FOR NOTHING — the line above answers it'
check "$(o=$(sh_ "$T/cp10.jsonl"); printf %s "$o" | grep -cF "$CP"; printf %s "$o" | grep -c 'the closing line opens with')" "$(printf '0\n1')" \
  "closing pointer: WAITING FOR NOTHING typed with 🛑 stays a ✅ kind (mark finding only)"
tr_ "$T/cp11.jsonl" $'Moved.\n\n🛑 SAM, THIS SESSION MOVED TO box — CLOSE THIS TAB. THE WORK CONTINUES THERE ONCE YOU START IT: run the command above'
check "$(sh_ "$T/cp11.jsonl" | grep -cF "$CP")" 1 "closing pointer: a moved line with an owner step is 🛑 and refused"
tr_ "$T/cp12.jsonl" $'Built it.\n\n🛑 Waiting on you: run the line above'
check "$(sh_ "$T/cp12.jsonl" | grep -cF "$CP")" 1 "closing pointer: a free-form 🛑 closing line is refused"
tr_ "$T/cp13.jsonl" $'**Do this now**\n\n```sh\ngit status\n```\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — run the line in `Do this now`'
check "$(sh_ "$T/cp13.jsonl" | grep -cF "$CP")" 1 "closing pointer: refuses 'in \`Do this now\`' backticked heading"
tr_ "$T/cp14.jsonl" $'**Do this now**\n\n```sh\ngit status\n```\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — run the command in "Do this now"'
check "$(sh_ "$T/cp14.jsonl" | grep -cF "$CP")" 1 "closing pointer: refuses 'in \"Do this now\"' quoted heading"
tr_ "$T/cp15.jsonl" $'**Do this now**\n\n```sh\ngit status\n```\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — run `git status` in `Do this now`'
check "$(sh_ "$T/cp15.jsonl" | wc -c | tr -d ' ')" 0 "closing pointer: inline command before \`Do this now\` passes pointer check when fenced"
tr_ "$T/cp16.jsonl" $'Built it.\n\n__🛑 SAM, THIS SESSION IS WAITING FOR YOU — run the line above__'
check "$(sh_ "$T/cp16.jsonl" | grep -cF "$CP")" 1 "closing pointer: underscore-wrapped 🛑 closing line still refuses"
tr2_() {  # tr2_ <file> <first message> <last message>: one turn, a tool round between its two messages
  python3 - "$@" <<'PY2'
import json, sys
f, first, last = sys.argv[1:4]
rows = [{"type": "user", "message": {"content": "a prompt"}},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": first}]}},
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "1"}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "1"}]}},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": last}]}}]
open(f, "w").write("\n".join(json.dumps(r) for r in rows) + "\n")
PY2
}
tr2_ "$T/p11.jsonl" $'**Do this now**\n\n```bash\nssh nas sudo systemctl restart beacon\n```' $'Still down.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — run `ssh nas sudo systemctl restart beacon` on the NAS.'
check "$(sh_ "$T/p11.jsonl" | grep -c "$INL")" 1 "inline: only the last message is read — a block in an earlier message of the turn carries nothing"
tr2_ "$T/p11b.jsonl" $'Restarting.' $'**Do this now**\n\n```bash\nssh nas sudo systemctl restart beacon\n```\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — run `ssh nas sudo systemctl restart beacon` on the NAS.'
check "$(sh_ "$T/p11b.jsonl" | grep -c "$INL")" 0 "  and the block repeated in it passes"
# a Do-this-now block's VAR= prefix path (2026-10-31: a block set CLAUDE_REPOS_JSON to a file that never
# existed, corrected only in prose under it) — judged under paste_findings' laptop gate and deadlines
mkdir -p "$T/dtn/bin" "$(cfg_own wharf-runs)"; : > "$T/dtn/bin/tool"
printf 'terminal-test\n' > "$(cfg_own wharf-runs/host)"
DT1=$'**Do this now**\n```\nREPOS_JSON='"$T"$'/dtn/repos.json '"$T"$'/dtn/bin/tool write\n```'
DT2=$'Run:\n```\n'"$T"$'/dtn/bin/tool\n```\n\n**Do this now**\n```\nREPOS_JSON='"$T"$'/dtn/repos.json '"$T"$'/dtn/bin/tool write\n```'
dh_() { python3 -c 'import json, sys; print(json.dumps({"last_assistant_message": sys.argv[1], "stop_hook_active": sys.argv[2] == "true"}))' "$1" "${2:-false}" | python3 "$B/paste-paths" --stop-hook; }
dl_() { REGATTA_LAPTOP=terminal-test KEEL_PASTE_PROBE_SCALE=20 dh_ "$@"; }
check "$(dh_ "$DT1" | wc -c | tr -d ' ')" 0 "do this now: a missing VAR= value passes off the laptop"
check "$(dl_ "$DT1" | grep -c "repos.json does not exist on this laptop")" 1 "do this now: a missing VAR= value blocks on the laptop (the tool itself exists)"
check "$(dl_ "$DT1" | grep -c 'replace the block in a new reply, never correct it in prose under it')" 1 "  and says to replace the block, never correct it in prose"
check "$(dl_ "$DT1" | grep -c 'and resend it: ')" 1 "  the whole reply is resent"
check "$(dl_ "$DT1" true | wc -c | tr -d ' ')" 0 "  but never twice (stop_hook_active)"
check "$(dl_ "$DT2" | grep -c 'does not exist on this laptop')" 0 "do this now: a non-first block is not probed"
rm -f "$(cfg_own wharf-runs/host)"

# a reply asking D-items carries its doc's hand-over line, as `keel line` prints it (Sam, 2026-10-07)
R="$T/repo"; mkdir -p "$R/docs"
git -C "$R" init -q -b main && git -C "$R" -c user.name=t -c user.email=t@t commit -q --allow-empty -m init
git -C "$R" remote add origin https://github.com/o/r.git
git -C "$R" checkout -q -b claude/x/2026-10-02-orch
cat > "$R/docs/orch-2026-10-02.md" <<'EOF'
# Orchestration

- **D1 — Where the dispatcher runs.** On buildbox.
  ➤ Answer: buildbox, under launchd.
- **D2 — Which model plans.** Fable.
  ➤ Answer: Fable high for the planner.
EOF
git -C "$R" add docs && git -C "$R" -c user.name=t -c user.email=t@t commit -q -m doc
sc_() { printf '{"transcript_path":"%s","stop_hook_active":%s,"cwd":"%s"}' "$1" "${2:-false}" "$R" | python3 "$B/paste-paths" --stop-hook; }
DL=$'Two questions:\n\n- **D1 — Where the dispatcher runs.**\n  ➤ Answer: buildbox, under launchd.\n- **D2 — Which model plans.**\n  ➤ Answer: Fable high for the planner.'
DOC="$R/docs/orch-2026-10-02.md"
F1=$(form "$DOC")
GH=https://github.com/o/r/blob/claude/x/2026-10-02-orch/docs/orch-2026-10-02.md
FL="[orch-2026-10-02.md]($DOC#L1)"
LINE="[course]($F1) | [github]($GH) | [space]($SPACE) — $FL"
tr_ "$T/a.jsonl" "$DL"
check "$(sc_ "$T/a.jsonl" | grep -c "keel line .*/docs/orch-2026-10-02.md")" 1 "line: a branch doc's D-list without its line blocks, naming keel line"
check "$(sc_ "$T/a.jsonl" | grep -c "sheep wait <doc>")" 1 "  and sheep wait when the lookout is disarmed"
mkdir -p "$T/lk-armed" && printf 'armed\n' > "$T/lk-armed/lookout-armed"
check "$(MEMO_STATE_DIR="$T/lk-armed" sc_ "$T/a.jsonl" | grep -c "sheep wait <doc>")" 1 "  and sheep wait when armed but its first read of the doc's page is not made yet"
# the doc's comment baseline in the lookout's state, under the key keel's own line_plan reads back
export ASK_CACHE_DIR="$T/lk-askc"; mkdir -p "$ASK_CACHE_DIR"
MEMO_STATE_DIR="$T/lk-armed" python3 -c 'import json, sys; from importlib.machinery import SourceFileLoader as L; m = L("m", sys.argv[1]).load_module()
p = m.line_plan(sys.argv[2]); (m.state_dir() / m.LOOKOUT_STATE).write_text(json.dumps({"comments": {"%s@%s:%s" % (p["repo"], p["branch"], p["rel"]): {}}}))
(m.ask_cache() / "asks.json").write_text(json.dumps({"asks": [{"repo": p["repo"], "branch": p["branch"], "rel": p["rel"], "item": "D1"}]}))' "$B/keel" "$DOC"
check "$(MEMO_STATE_DIR="$T/lk-armed" sc_ "$T/a.jsonl" | grep -c "the lookout's pass (every 15 min from helm's ask poll) hails this session on a Save, a GitHub answer or new comments, so no wait is needed")" 1 \
  "  and when the lookout is armed, says the lookout's pass hails the session so no wait is needed"
check "$(MEMO_STATE_DIR="$T/lk-armed" sc_ "$T/a.jsonl" | grep -c "sheep wait")" 0 "  with no sheep wait when armed"
printf '\xff' > "$T/lk-armed/lookout-armed"
check "$(MEMO_STATE_DIR="$T/lk-armed" sc_ "$T/a.jsonl" | grep -c "sheep wait <doc>")" 1 "  and falls back to sheep wait when the lookout state does not read"
rm -rf "$T/lk-armed" "$T/lk-askc"; unset ASK_CACHE_DIR
check "$(sc_ "$T/a.jsonl" true | wc -c | tr -d ' ')" 0 "  but never twice (stop_hook_active)"
check "$(sc_ "$T/a.jsonl" | grep -c 'hands no doc')" 0 "  and only the branch-doc finding, not the no-doc one too"
tr_ "$T/b.jsonl" "$DL"$'\n\n'"$LINE"
check "$(sc_ "$T/b.jsonl" | wc -c | tr -d ' ')" 0 "line: the full line — course | github | space — file — passes"
tr_ "$T/b1.jsonl" "$DL"$'\n\n'"[course]($F1) | [github]($GH) — $FL"
check "$(sc_ "$T/b1.jsonl" | wc -c | tr -d ' ')" 0 "line: with D-items the page goes as form, so no space link is owed (2026-10-14)"
tr_ "$T/b2.jsonl" "$DL"$'\n\n'"[github]($GH) | [space]($SPACE) — $FL"
check "$(sc_ "$T/b2.jsonl" | grep -c 'the course link is missing')" 1 "line: no course on a doc with D-items blocks"
tr_ "$T/b4.jsonl" "$DL"$'\n\n'"[course]($F1) | [space]($SPACE) — $FL"
check "$(sc_ "$T/b4.jsonl" | grep -c 'the github link is missing')" 1 "line: no github blocks"
tr_ "$T/b5.jsonl" "$DL"$'\n\n'"[course]($F1) | [github]($GH) | [space]($SPACE) — [orch-2026-10-02.md]($DOC)"
check "$(sc_ "$T/b5.jsonl" | grep -c 'the file link ends #L1')" 1 "line: a file link without #L1 blocks"
tr_ "$T/b6.jsonl" "$DL"$'\n\n'"[course](http://127.0.0.1:9/gone/) | [github]($GH) | [space]($SPACE) — $FL"
check "$(sc_ "$T/b6.jsonl" | grep -cE 'not a running memo serve|has a spacesheep page')" 1 "line: a form link to no running serve blocks (where the doc has a page, as a memo serve form at all: review 2026-10-16)"
tr_ "$T/b7.jsonl" "$DL"$'\n\n'"[docs/orch-2026-10-02.md]($DOC)"$'\nanswer: https://github.com/o/r/edit/claude/x/2026-10-02-orch/docs/orch-2026-10-02.md'
check "$(sc_ "$T/b7.jsonl" | grep -c 'hand-over line is not right')" 1 "line: the retired shape (local link, edit URL) blocks"
# a nested set (shape D4-A): `keel line <entry>` prints one line per file, the entry first; a reply
# that asks a component's items and carries those lines passes (entry S8, 2026-10-15)
cat > "$R/docs/set-2026-10-15.md" <<EOF
# Set — entry (entry doc, 2026-10-15)

Status: proposed — 0 of 1 decision answered · action plan: 0 of 1 step done · handed over 2026-10-15

The [alpha component]($R/docs/set-alpha-2026-10-15.md).

- **D1 — Whether the set ships.** Body.
  ➤ Answer: ship it this week.
EOF
cat > "$R/docs/set-alpha-2026-10-15.md" <<'EOF'
# Set — alpha (component doc, 2026-10-15)

Status: proposed — 0 of 1 decision answered · built by entry S1 (0 of 1 done) · handed over 2026-10-15

- **D1 — Which queue alpha drains.** Body.
  ➤ Answer: the nightly queue only.
EOF
git -C "$R" add docs && git -C "$R" -c user.name=t -c user.email=t@t commit -q -m set
SE="$R/docs/set-2026-10-15.md"; SA="$R/docs/set-alpha-2026-10-15.md"
FE=$(form "$SE"); FA=$(form "$SA")
GHS=https://github.com/o/r/blob/claude/x/2026-10-02-orch/docs
LE="[course]($FE) | [github]($GHS/set-2026-10-15.md) | [space]($SPACE) — [set-2026-10-15.md]($SE#L1)"
LA="[course]($FA) | [github]($GHS/set-alpha-2026-10-15.md) | [space]($SPACE) — [set-alpha-2026-10-15.md]($SA#L1)"
DA=$'One question on alpha:\n\n- **D1 — Which queue alpha drains.**\n  ➤ Answer: the nightly queue only.'
tr_ "$T/s1.jsonl" "$DA"$'\n\n'"$LE"$'\n'"$LA"
check "$(sc_ "$T/s1.jsonl" | wc -c | tr -d ' ')" 0 "line: a set's lines, one per file as keel line <entry> prints them, pass"
tr_ "$T/s2.jsonl" "$DA"$'\n\n'"$LE"
check "$(sc_ "$T/s2.jsonl" | grep -c 'set-alpha-2026-10-15.md, but its hand-over line is not right')" 1 "line: a component's items with only the entry's line block, naming the component"
# The turn's text is the transcript's messages UNION the payload's last one (2026-10-07). The file
# can lag the final message (the gate blocked 137 replies between 2026-10-04 and 2026-10-07, 15 of
# them for a D-list with no doc, and at least four D-lists in chat still passed), and the payload
# holds only that final message, so each source alone has a blind spot. Each case below fails
# against one of the two single-source versions.
lag_() { python3 - "$1" "$2" "$R" <<'PY' | python3 "$B/paste-paths" --stop-hook
import json, sys
print(json.dumps({"transcript_path": sys.argv[1], "last_assistant_message": sys.argv[2], "cwd": sys.argv[3]}))
PY
}
tr_ "$T/lag.jsonl" 'An older reply, already flushed.'
DLC=$'Quick ones, here only:\n\n- **D1 — Rename the session now?**\n  ➤ Answer: yes.'
check "$(lag_ "$T/lag.jsonl" "$DLC" | grep -c 'hands no doc')" 1 "payload: a D-list the transcript does not hold yet still blocks"
: > "$T/empty.jsonl"
check "$(lag_ "$T/empty.jsonl" "$DLC" | grep -c 'hands no doc')" 1 "payload: and blocks with no transcript at all"
check "$(lag_ "$T/lag.jsonl" 'Nothing to answer here.' | wc -c | tr -d ' ')" 0 "payload: both sources clean passes"
# the mirror: text written before the turn's last message is still read (the payload holds only
# the last one), so a payload-only gate would miss this paste block
tr_ "$T/early.jsonl" $'First, the command:\n```bash\npython3 scripts/ha.py errors 20\n```'
check "$(lag_ "$T/early.jsonl" 'Done — that printed nothing.' | grep -c 'relative path')" 1 "payload: a paste block in an earlier message of the turn still blocks"
# the closing-line check judges the payload's final message, not the transcript's stale copy
tr_ "$T/closing.jsonl" $'Here is the plan.\n\nSAM, THIS SESSION IS FINISHED.'
check "$(lag_ "$T/closing.jsonl" 'Done.' | grep -c 'closing line')" 0 "payload: a stale closing line in the transcript does not false-block"
# an earlier message that left a fence open would swallow the appended tail
tr_ "$T/fence.jsonl" $'Checking:\n```bash\nls /srv/sam'
DLF=$'- **D1 — Launch it?**\n  ➤ Answer: yes.'
check "$(lag_ "$T/fence.jsonl" "$DLF" | grep -c 'hands no doc')" 1 "payload: a transcript ending inside a fence does not swallow the tail"
# the turn's own closing line, quoted earlier in the turn, must not suppress the append
tr_ "$T/quoted.jsonl" 'The line will be: `🛑 SAM, THIS SESSION IS WAITING FOR YOU — answer D1.`'
check "$(lag_ "$T/quoted.jsonl" '🛑 SAM, THIS SESSION IS WAITING FOR YOU — answer D1.' | grep -c 'hands no doc')" 1 "payload: a tail quoted earlier in the turn is still appended"

tr_ "$T/c.jsonl" $'Quick ones, here only:\n\n- **D1 — Rename the session now?**\n  ➤ Answer: yes.\n- **D2 — Keep the old branch?**\n  ➤ Answer: no, archive it.'
check "$(sc_ "$T/c.jsonl" | grep -c 'hands no doc')" 1 "line: a chat-only D-list blocks — it needs a doc (Sam, 2026-10-04)"
check "$(sc_ "$T/c.jsonl" | grep -c 'keel line <doc>')" 1 "  naming keel line"
tr_ "$T/b3.jsonl" "$DL"$'\n\n- '"$LINE"$'\n'
check "$(sc_ "$T/b3.jsonl" | wc -c | tr -d ' ')" 0 "line: as a bullet passes"
tr_ "$T/f.jsonl" $'```text\n'"$DL"$'\n```'
check "$(sc_ "$T/f.jsonl" | wc -c | tr -d ' ')" 0 "line: a D-list inside a fence is not read"
tr_ "$T/f2.jsonl" "$DL"$'\n\n```\n'"$LINE"$'\n```'
check "$(sc_ "$T/f2.jsonl" | grep -c 'no line ends with the file link')" 1 "line: the line inside a fence does not count"
tr_ "$T/c2.jsonl" $'Still open:\n- **D2:** seed the planner fix as its own session.\n  ➤ Answer: yes'
check "$(sc_ "$T/c2.jsonl" | grep -c 'come from')" 0 "line: one shared word (planner) is not the doc's item"
check "$(sc_ "$T/c2.jsonl" | grep -c 'hands no doc')" 1 "  so it is a chat-only D-list, which owes a doc"
printf -- '- **D5 — Keep the reaper hourly.**\n  ➤ Answer: hourly, twelve hours idle.\n' > "$R/docs/new.md"
tr_ "$T/n.jsonl" $'- **D5 — Keep the reaper hourly.**\n  ➤ Answer: hourly, twelve hours idle.'
check "$(sc_ "$T/n.jsonl" | grep -c 'docs/new.md')" 1 "line: an untracked doc (written this turn) counts too"
rm "$R/docs/new.md"
tr_ "$T/d.jsonl" "$DL"$'\n\n(restated)\n'"$DL"
check "$(sc_ "$T/d.jsonl" | grep -c '"decision": "block"')" 1 "line: the list restated twice in one reply (an id seen twice) still blocks"
tr_ "$T/m.jsonl" $'- **D1 — Where the dispatcher runs.**\n  ➤ Answer: buildbox, under launchd.\n- **D7 — Rename the tab?**\n  ➤ Answer: yes\n- **D8 — Archive it?**\n  ➤ Answer: no'
check "$(sc_ "$T/m.jsonl" | grep -c '"decision": "block"')" 1 "line: one doc item among chat-only ones still owes the line"
mkdir -p "$T/elsewhere/docs"; cp "$DOC" "$T/elsewhere/docs/"
tr_ "$T/w.jsonl" "$DL"$'\n\n'"[course]($F1) | [github](https://github.com/o/r/blob/main/docs/orch-2026-10-02.md) | [space]($SPACE) — [orch-2026-10-02.md]($T/elsewhere/docs/orch-2026-10-02.md#L1)"
check "$(sc_ "$T/w.jsonl" | grep -c 'no line ends with the file link')" 1 "line: another checkout's copy does not count for the branch doc"
tr_ "$T/w2.jsonl" "$DL"$'\n\n'"[course]($F1) | [github](https://github.com/o/r/blob/main/docs/orch-2026-10-02.md) | [space]($SPACE) — $FL"
check "$(sc_ "$T/w2.jsonl" | grep -c "not this branch's read (blob) view")" 1 "line: main's blob URL is not this branch's"
WAITD="🛑 SAM, THIS SESSION IS WAITING FOR YOU — answer D1 and D2 in the doc."
tr_ "$T/wl.jsonl" $'Both are in the doc.\n\n'"$WAITD"$'\n'"$LINE"
check "$(sc_ "$T/wl.jsonl" | wc -c | tr -d ' ')" 0 "line: after a WAITING line naming D-items, the line passes (only links follow it)"
mkdir -p "$T/vault/docs"; git -C "$T/vault" init -q -b claude/p
cp "$DOC" "$T/vault/docs/p.md"; git -C "$T/vault" add -A; git -C "$T/vault" -c user.name=t -c user.email=t@t commit -q -m p
FP=$(form "$T/vault/docs/p.md")
tr_ "$T/np.jsonl" "$DL"$'\n\n'"[course]($FP) — [p.md]($T/vault/docs/p.md#L1)"
check "$(printf '{"transcript_path":"%s","stop_hook_active":false,"cwd":"%s"}' "$T/np.jsonl" "$T/vault" | python3 "$B/paste-paths" --stop-hook | wc -c | tr -d ' ')" 0 "line: a never-mirrored repo (vault, no GitHub origin) passes without space or github"
printf '# Plain digest\n\nThe open items live in the design doc.\n' > "$R/docs/plain.md"
git -C "$R" add docs && git -C "$R" -c user.name=t -c user.email=t@t commit -q -m plain
tr_ "$T/pl.jsonl" $'Digest written.\n\n'"$WAITD"$'\n'"[github](https://github.com/o/r/blob/claude/x/2026-10-02-orch/docs/plain.md) | [space]($SPACE) — [plain.md]($R/docs/plain.md#L1)"
check "$(sc_ "$T/pl.jsonl" | wc -c | tr -d ' ')" 0 "line: a doc without D-items passes without form (the line starts at github)"
tr_ "$T/pl2.jsonl" $'Digest written.\n\n'"$WAITD"$'\n'"[github](https://github.com/o/r/blob/claude/x/2026-10-02-orch/docs/plain.md) — [plain.md]($R/docs/plain.md#L1)"
check "$(sc_ "$T/pl2.jsonl" | grep -c 'the space link is missing')" 1 "  …but still owes its space"
tr_ "$T/ns.jsonl" "$DL"$'\n\n'"[course]($F1) | [github]($GH) — $FL"
check "$(printf '{"transcript_path":"%s","stop_hook_active":false,"cwd":"%s"}' "$T/ns.jsonl" "$R" | MEMO_SHEEP_BIN="" python3 "$B/paste-paths" --stop-hook | wc -c | tr -d ' ')" 0 "line: no spacesheep CLI on this Mac — no space owed"
# the line owes only what `keel line` can print (review 2026-10-09): bin/keel copied alone, so no
# bin/sheep beside it to find a key; it finds the core through the config dir's home file (lib/find_core.py)
ISO="$T/iso/bin"; mkdir -p "$ISO" "$T/iso/hooks" "$T/iso/lib"; cp "$B/keel" "$ISO/"; cp "$B/../lib/find_core.py" "$B/../lib/scope_publish.py" "$T/iso/lib/"; cp "$B/../hooks/sheep_gate.py" "$T/iso/hooks/"  # never_mirrored reads the private list, the lost-Save check the pins
owed_() { python3 - "$ISO/keel" "$1" "$2" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
print(SourceFileLoader("m", sys.argv[1]).load_module().line_plan(sys.argv[2])["owed"][sys.argv[3]])
PY
}
check "$(unset SPACESHEEP_KEY; HOME="$T" XDG_CONFIG_HOME="$T/nocfg" owed_ "$DOC" course)" "None" "line: no spacesheep key — no page, so the form is memo serve's"
check "$(unset SPACESHEEP_KEY; HOME="$T" XDG_CONFIG_HOME="$T/nocfg" CLAUDE_UNATTENDED=1 owed_ "$DOC" course)" "no SPACESHEEP_KEY — nothing can deploy the page, and an unattended run opens no local form" "  …and none in an unattended run, which opens no local form"
check "$(owed_ "$DOC" course)" "None" "  and with one, the page is owed, as the form"
check "$(CLAUDE_CODE_ENTRYPOINT=sdk-cli owed_ "$DOC" course)" "None" "line: a Remote Control session owes the form too: the page opens on the phone (2026-10-14)"
tr_ "$T/rc.jsonl" "$DL"$'\n\n'"[github]($GH) | [space]($SPACE) — $FL"
check "$(printf '{"transcript_path":"%s","stop_hook_active":false,"cwd":"%s"}' "$T/rc.jsonl" "$R" | CLAUDE_CODE_ENTRYPOINT=sdk-cli python3 "$B/paste-paths" --stop-hook | grep -c 'the course link is missing')" 1 "  so its line without one blocks"
git init -q -b main "$T/plain-main"; mkdir -p "$T/plain-main/docs"; cp "$DOC" "$T/plain-main/docs/d.md"
check "$(CLAUDE_UNATTENDED=1 owed_ "$T/plain-main/docs/d.md" course | grep -c 'uncommitted changes and no checkpoint to commit them')" "1" "line: off claude/*, an uncommitted doc owes no page (sheep refuses it, nothing commits it)"
git -C "$T/plain-main" add -A; git -C "$T/plain-main" -c user.name=t -c user.email=t@t commit -q -m d
check "$(owed_ "$T/plain-main/docs/d.md" course)" "None" "  committed, it does"
mkdir -p "$T/plain-main/docs/d"; printf '<svg/>\n' > "$T/plain-main/docs/d/fig.svg"
check "$(owed_ "$T/plain-main/docs/d.md" space)" "uncommitted changes and no checkpoint to commit them — commit first" \
  "  …but an untracked figure in its folder owes no page again: sheep refuses a dirty figure folder too"
check "$(CLAUDE_UNATTENDED=1 owed_ "$T/plain-main/docs/d.md" course | grep -c 'uncommitted changes and no checkpoint to commit them')" "1" \
  "  …nor a course"
rm -rf "$T/plain-main/docs/d"
git -C "$R" remote set-url origin /tmp/not-github
tr_ "$T/l.jsonl" "$DL"$'\n\n'"[course]($F1) | [space]($SPACE) — $FL"
check "$(sc_ "$T/l.jsonl" | wc -c | tr -d ' ')" 0 "line: no GitHub origin — no github part owed"
# this tree's core, not the config dir's home (main's checkout may predate forge())
mkdir -p "$T/rc"; (cd "$B/../../.." && pwd) > "$T/rc/home"
check "$(REGATTA_CONFIG="$T/rc" owed_ "$DOC" github)" "no GitHub here (forge \`git\`): course and the file stand" "  and the reason names the repo's forge (github-optional S3)"
check "$(printf '{"transcript_path":"%s","stop_hook_active":false,"cwd":"%s"}' "$T/a.jsonl" "$T" | python3 "$B/paste-paths" --stop-hook | grep -c 'come from')" 0 "line: outside a repo, no branch doc is matched"
check "$(printf '{"transcript_path":"%s","stop_hook_active":false,"cwd":"%s"}' "$T/a.jsonl" "$T" | python3 "$B/paste-paths" --stop-hook | grep -c 'hands no doc')" 1 "  but the doc itself still is owed"

# file links resolve from the VS Code window's folder (the transcript's first cwd), not the worktree
# the session entered — 2026-10-04: `docs/x.md` from a worktree → "Could not open <primary>/docs/x.md"
WT="$R/.claude/worktrees/wt"
git -C "$R" worktree add -q -b claude/x/2026-10-04-wt "$WT"
printf -- '- **D9 — Reap seeds after a fortnight.**\n  ➤ Answer: fourteen days idle.\n' > "$WT/docs/wt-only.md"
git -C "$WT" add docs && git -C "$WT" -c user.name=t -c user.email=t@t commit -q -m wt
tl_() {  # tl_ <file> <assistant text>: tr_ with the start folder $R as the first entry's cwd
  tr_ "$1" "$2"; python3 - "$1" "$R" <<'PY'
import json, sys
rows = [json.loads(l) for l in open(sys.argv[1])]
rows[0]["cwd"] = sys.argv[2]
open(sys.argv[1], "w").write("\n".join(json.dumps(r) for r in rows) + "\n")
PY
}
sw_() { printf '{"transcript_path":"%s","stop_hook_active":false,"cwd":"%s"}' "$1" "$WT" | python3 "$B/paste-paths" --stop-hook; }
tl_ "$T/v1.jsonl" $'See [the doc](docs/wt-only.md).'
check "$(sw_ "$T/v1.jsonl" | grep -c "(docs/wt-only.md) -> (/[^)]*/wt/docs/wt-only.md)")" 1 "links: a worktree-relative link blocks, naming the absolute path"
tl_ "$T/v1b.jsonl" $'See [the doc](.claude/worktrees/wt/docs/wt-only.md).'
check "$(sw_ "$T/v1b.jsonl" | grep -c "(.claude/worktrees/wt/docs/wt-only.md) -> (/[^)]*/wt/docs/wt-only.md)")" 1 "links: relative to the window's folder blocks too (Remote Control reads it from the worktree)"
tl_ "$T/v1c.jsonl" $'[a](docs/wt-only.md#L2), [b](docs/wt-only.md:2), [c](file:///etc/hosts), [d](computer:///etc/hosts)'
check "$(sw_ "$T/v1c.jsonl" | grep -c '4 file link(s).*wt-only.md#L2).*wt-only.md:2).*(file:///etc/hosts) -> (/etc/hosts)')" 1 "links: one finding for all; the line number kept; file:// and computer:// are inert"
tl_ "$T/v1pg.jsonl" $'[page](/Users/x/Downloads/eval/index.html), [p2](computer:///tmp/a.htm#top), [p3](/Users/x/r.html#L1), [ok](https://spacesheep.dev/@x/y), [mirror](http://localhost:4280/@x/y/index.html), [proto](//cdn.example.com/a.html), [doc](/etc/hosts)'
check "$(sw_ "$T/v1pg.jsonl" | grep -c '3 link(s) to a local web page.*SendUserFile.*(/Users/x/Downloads/eval/index.html); (computer:///tmp/a.htm#top); (/Users/x/r.html#L1)')" 1 "links: a local .html page blocks with the SendUserFile fix, #L1 included; a URL, //host and a plain file pass"
check "$(sw_ "$T/v1pg.jsonl" | grep -c 'file link(s) that will not open')" 0 "links: a page link is not also counted as a bad file link"
tl_ "$T/v1pt.jsonl" $'[typo](docs/nope.html)'
check "$(sw_ "$T/v1pt.jsonl" | grep -c '(docs/nope.html) -> no such file')" 1 "links: a relative .html that does not exist is a bad file link, not a page"
tl_ "$T/v1d.jsonl" $'[call](tel:+15550100), [mail](message:%3Cid%3E), [js](javascript:void(0)), [h](~/no-such-file-xyz)'
check "$(sw_ "$T/v1d.jsonl" | grep -c '1 file link(s).*(~/no-such-file-xyz) -> no such file')" 1 "links: other URI schemes pass; ~ is expanded"
tl_ "$T/v1e.jsonl" "$(printf '[x%s](docs/n%s.md) ' 1 1 2 2 3 3 4 4 5 5 6 6 7 7)"$'\n\n- **D9 — Reap seeds after a fortnight.**\n  ➤ Answer: fourteen days idle.'
check "$(sw_ "$T/v1e.jsonl" | grep -c 'hand-over line is not right.*7 file link(s)')" 1 "links: seven bad links stay one finding, after the D-list's own"
check "$(sw_ "$T/v1.jsonl" | grep -c "do not resend it: send only the lines these fixes change or add, corrected, then end with the reply.s ending")" 1 "reason: a fix asks for the changed lines and the reply's ending, not a resend"
check "$(sw_ "$T/v1e.jsonl" | grep -c 'do not resend it: ')" 1 "  any finding, not only a link (Sam, 2026-10-11: updated lines only)"
tl_ "$T/v1p.jsonl" $'Do this now:\n```bash\npython3 scripts/ha.py errors 20\n```'
check "$(sw_ "$T/v1p.jsonl" | grep -c 'and resend it: relative path in a paste block')" 1 "  a paste-block fix is resent whole: Sam copies the block at the top"
tl_ "$T/v1f.jsonl" $'Merged.\n\nrollback: git revert x\n\nSee [the doc](docs/wt-only.md).'
check "$(sw_ "$T/v1f.jsonl" | grep -c 'do not resend it: ')" 1 "  an attended report with a rollback line: the changed lines only"
check "$(CLAUDE_UNATTENDED=dispatch sw_ "$T/v1f.jsonl" | grep -c 'and resend it: ')" 1 "  in a run nobody watches, a report autofinish-run parses (rollback, Shipped:, ⚠) is resent whole: it reads only the last message"
for m in '⚠ step 4 — two open items' $'🚢 ⛵ **Shipped:** x' 'Nothing to land: the branch is empty' 'Nothing to launch: the branch is empty'; do
  tl_ "$T/v1g.jsonl" "$m"$'\n\nSee [the doc](docs/wt-only.md).'
  check "$(CLAUDE_UNATTENDED=dispatch sw_ "$T/v1g.jsonl" | grep -c 'and resend it: ')" 1 "  so is one with '${m:0:16}…'"
done
tl_ "$T/v2.jsonl" "See [the doc]($WT/docs/wt-only.md:2), [a dir]($WT/docs/), [gh](https://github.com/o/r), "$'`[x](nope.md)`.'
check "$(sw_ "$T/v2.jsonl" | wc -c | tr -d ' ')" 0 "links: absolute (with :line, a folder), a URL and a code span pass"
DW=$'- **D9 — Reap seeds after a fortnight.**\n  ➤ Answer: fourteen days idle.'
tl_ "$T/v3.jsonl" "$DW"$'\n\n[wt-only](docs/wt-only.md)'
check "$(sw_ "$T/v3.jsonl" | grep -c 'no line ends with the file link')" 1 "links: a D-list's doc linked relative is not its file link"
FW=$(form "$WT/docs/wt-only.md")
tl_ "$T/v4.jsonl" "$DW"$'\n\n'"[course]($FW) | [space]($SPACE) — [wt-only.md]($WT/docs/wt-only.md#L1)"
check "$(sw_ "$T/v4.jsonl" | wc -c | tr -d ' ')" 0 "links: the same doc's line, linked absolute, satisfies the check"
check "$(printf '{"transcript_path":"%s","stop_hook_active":false,"cwd":"%s"}' "$T/b.jsonl" "$R" | python3 "$B/paste-paths" --stop-hook | wc -c | tr -d ' ')" 0 "links: no cwd recorded in the transcript — the old rule"

# closing lines (orchestration proposal step 10, A1/A2): fixed, last, and owed by a /finish that launched
tf_() {  # tf_ <file> <prompt> <bash command> <reply> [mid]: a human prompt, a skill body, one Bash call,
         # [a background task's notification], an earlier message with an unclosed fence, the reply
  python3 - "$@" <<'PY'
import json, sys
f, prompt, cmd, text = sys.argv[1:5]
rows = [{"type": "user", "message": {"content": "<command-message>finish</command-message>\n<command-name>/finish</command-name>"}},
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "0", "name": "Bash", "input": {"command": "touch .git/claude/finishing"}}]}},
        {"type": "user", "message": {"content": "an earlier turn"}, "origin": {"kind": "human"}},
        {"type": "user", "message": {"content": prompt}, "origin": {"kind": "human"}},
        {"type": "user", "isMeta": True, "message": {"content": [{"type": "text", "text": "Base directory for this skill: …"}]}},
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "1", "name": "Bash", "input": {"command": cmd}}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "1"}]}}]
flags = sys.argv[5:]
for said in (a[7:] for a in flags if a.startswith("result=")):  # the Bash call's own output (never-block S2)
    rows[-1]["message"]["content"][0]["content"] = [{"type": "text", "text": said}]
if "error" in flags:   # the call exited non-zero
    rows[-1]["message"]["content"][0]["is_error"] = True
if "bg" in flags:
    rows.append({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "2", "name": "Bash",
                 "input": {"command": "bash check.sh", "run_in_background": True}}]}})
if "skill" in flags:
    rows.append({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "3", "name": "Skill",
                 "input": {"skill": "finish"}}]}})
if "mid" in flags:
    rows.append({"type": "user", "message": {"content": "<task-notification>done</task-notification>"},
                 "origin": {"kind": "task-notification"}})
rows += [{"type": "assistant", "message": {"content": [{"type": "text", "text": "Checking:\n```bash\nls"}]}},
         {"type": "user", "isMeta": True, "message": {"content": "Stop hook feedback: …"}}]
for early in (a[6:] for a in flags if a.startswith("early=")):  # an earlier message of the turn: last_reply stops at the row above
    rows.append({"type": "assistant", "message": {"content": [{"type": "text", "text": early}]}})
rows.append({"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}})
open(f, "w").write("\n".join(json.dumps(r) for r in rows) + "\n")
PY
}
FIN='<command-message>finish</command-message>
<command-name>/finish</command-name>'
EVAC=$'<command-message>evacuate</command-message>\n<command-name>/evacuate</command-name>'
DONE="✅ SAM, IT'S FINE — THIS SESSION IS REALLY DONE. YOU HAVEN'T FORGOTTEN ANYTHING."
WAIT="🛑 SAM, THIS SESSION IS WAITING FOR YOU — say whether to deploy the plan above."
blocks() { sh_ "$1" | grep -c "$2"; }
quiet() { sh_ "$1" | wc -c | tr -d ' '; }
tf_ "$T/k1.jsonl" "$FIN" 'touch "$(git rev-parse --git-dir)/claude/finishing"' $'Merged.\n\n🚢 ⛵ 🛶 **Shipped:** x'
check "$(blocks "$T/k1.jsonl" 'ends with one of its closing lines')" 1 "closing: a /finish that launched and ended on ship emoji blocks"
check "$(sh_ "$T/k1.jsonl" true | wc -c | tr -d ' ')" 0 "  but never twice (stop_hook_active)"
check "$(blocks "$T/k1.jsonl" 'WAITING FOR YOU')" 1 "  and the reason offers the WAITING line too"
tf_ "$T/k1m.jsonl" "$FIN" 'git status' $'Merged.\n\n🚢 ⛵ **Shipped:** x' mid
check "$(blocks "$T/k1m.jsonl" 'ends with one of its closing lines')" 1 "closing: a background task's notification mid-turn does not hide the /finish"
tf_ "$T/k1p.jsonl" "Looks right — /finish" 'git status' $'Merged.\n\n🚢 ⛵ **Shipped:** x'
check "$(blocks "$T/k1p.jsonl" 'ends with one of its closing lines')" 1 "closing: a /finish asked inside a plain prompt counts"
tf_ "$T/k1g.jsonl" "go" 'touch "$(git rev-parse --git-dir)/claude/finishing"' $'Merged. Nothing else.'
check "$(blocks "$T/k1g.jsonl" 'ends with one of its closing lines')" 1 "closing: a continued 'go' turn that touched the marker owes the line"
tf_ "$T/k1n.jsonl" "do step 10" 'grep -rn x/claude/finishing hooks' $'The suite is still running.'
check "$(quiet "$T/k1n.jsonl")" 0 "closing: a command that only mentions the marker owes nothing"
tf_ "$T/k1d.jsonl" "do not /finish yet, what does Shipped: mean" 'ls' $'Shipped: is the label.'
check "$(quiet "$T/k1d.jsonl")" 0 "closing: /finish mentioned mid-prompt is not a /finish"
tf_ "$T/k1s.jsonl" "wrap it up" 'ls' $'Merged.\n\n🚢 ⛵ **Shipped:** x' skill
check "$(blocks "$T/k1s.jsonl" 'ends with one of its closing lines')" 1 "closing: a /finish run through the Skill tool counts"
tf_ "$T/k1b.jsonl" "$FIN" 'touch "$(git rev-parse --git-dir)/claude/finishing"' $'Step 10.\n\nWaiting for the reviewer in the background.' bg
check "$(quiet "$T/k1b.jsonl")" 0 "closing: a stop waiting on its own background task owes nothing yet"
tf_ "$T/k2t.jsonl" "$FIN" 'git status' $'**Shipped:** x\n\n`✅ SAM, IT’S FINE — THIS SESSION IS REALLY DONE. YOU HAVEN’T FORGOTTEN ANYTHING.`'
check "$(quiet "$T/k2t.jsonl")" 0 "closing: the line in backticks, typographic apostrophes, passes"
tf_ "$T/k2.jsonl" "$FIN" 'git status' $'⛵ 🚢 **Shipped:** x\n\n'"**$DONE**"
check "$(quiet "$T/k2.jsonl")" 0 "closing: the fixed line last, in bold, passes (an unclosed fence earlier in the turn is not read)"
tf_ "$T/k3.jsonl" "$FIN" 'git status' $'⚠ open items: TODO.md has 2. Stopping before Phase 2.'
check "$(quiet "$T/k3.jsonl")" 0 "closing: a Phase 1 stop (no marker, nothing shipped) owes no line"
tf_ "$T/k4.jsonl" "$FIN" 'git status' "$DONE"$'\nHOUSEHOLD: SCHEDULE — FINISHED. Shipped: the schedule.'
check "$(blocks "$T/k4.jsonl" 'only links may follow it')" 1 "closing: a line improvised after the fixed one blocks"
tf_ "$T/k4f.jsonl" "plain" 'ls' "$DONE"$'\n```bash\nrm -rf /x\n```'
check "$(blocks "$T/k4f.jsonl" 'only links may follow it')" 1 "closing: a code block after the fixed line blocks"
tf_ "$T/k4l.jsonl" "plain" 'ls' $'D1 above.\n\n'"$WAIT"$'\n[docs/m.md](/x/docs/m.md) · answer: https://github.com/o/r/edit/b/docs/m.md'
check "$(quiet "$T/k4l.jsonl")" 0 "closing: the memo's links after the WAITING line pass"
tf_ "$T/k5.jsonl" "plain prompt" 'ls' $'Here is the plan.\n\nSAM, THIS SESSION IS FINISHED.'
check "$(blocks "$T/k5.jsonl" 'not one of the fixed closing lines')" 1 "closing: an attempt not in the table blocks, any turn"
tf_ "$T/k5c.jsonl" "plain prompt" 'ls' $'The preview reads:\n\nSAM, THE CAT IS STILL OUTSIDE.'
check "$(quiet "$T/k5c.jsonl")" 0 "closing: other upper-case SAM copy is not an attempt"
tf_ "$T/k5q.jsonl" "plain prompt" 'ls' $'The two lines:\n- `'"$DONE"$'`\n- the other\nWant the WAITING one too?'
check "$(quiet "$T/k5q.jsonl")" 0 "closing: a line quoted in a bullet is not said"
tf_ "$T/k6.jsonl" "plain prompt" 'ls' $'Two options above.\n\n'"$WAIT"
check "$(quiet "$T/k6.jsonl")" 0 "closing: the WAITING line with its ask passes"
tf_ "$T/k6c.jsonl" "plain prompt" 'ls' $'Two options above.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — pick option A or B.'
check "$(blocks "$T/k6c.jsonl" 'a choice asked in chat')" 1 "closing: a WAITING line asking A or B in chat blocks — a choice is a card (Sam, 2026-11-23)"
cat > "$T/choice-words.py" <<'PY'
from importlib.machinery import SourceFileLoader
from types import SimpleNamespace
from pathlib import Path
import shlex
import sys
p = SourceFileLoader("choice_words", sys.argv[1]).load_module()
c = p._common()
proxy = SimpleNamespace(**{n: getattr(c, n) for n in ("ending", "closing_kind", "bare", "asks_answers", "fenced")})
proxy.OWNER_NAME = "O'Name Example"
proxy.tool = lambda name: Path("/fixture") / name
p._common = lambda: proxy
text = sys.argv[2]
finding = p.choice_findings(text)[0]
assert "python3 /fixture/keel choice <slug>" in finding, finding
assert "python3 /fixture/ask answer <doc> D1" in finding, finding
assert "--from " + shlex.quote(proxy.OWNER_NAME) in finding, finding
assert "--source " + shlex.quote(proxy.OWNER_NAME + ", chat") in finding, finding
assert "ask relay" in finding, finding
proxy.tool = lambda name: None if name == "ask" else Path("/fixture") / name
finding = p.choice_findings(text)[0]
assert "keel choice <slug>" in finding, finding
assert "ask answer" not in finding and "ask relay" not in finding, finding
assert finding.endswith("The owner answers there"), finding
PY
python3 "$T/choice-words.py" "$B/paste-paths" $'Two ways.\n\nSAM, THIS SESSION IS WAITING FOR YOU — A or B for the misplaced-paste errors'
check "$?" 0 "choice finding names the scaffold and guarded chat verb, with quoted owner, or only the scaffold without helm"
tf_ "$T/k6d.jsonl" "plain prompt" 'ls' $'Two ways:\n\n- **A — a check:** x\n- **B — a hint:** y\n\n'"$WAIT"
check "$(blocks "$T/k6d.jsonl" 'a choice asked in chat')" 1 "  and so do A/B option bullets over a WAITING FOR YOU choice"
tr_ "$T/k6e.jsonl" $'```\nkindly run secrets check --fix for the four repos\n```\n\nRun the block above.'
check "$(sh_ "$T/k6e.jsonl" | grep -c 'which no shell runs')" 1 "stop: a sentence in the first paste block blocks (Sam, 2026-11-23)"
tr2_() {  # tr2_ <file> <earlier message> <last message>: one turn, two assistant messages
  python3 - "$1" "$2" "$3" <<'PY2'
import json, sys
f, first, last = sys.argv[1:4]
rows = [{"type": "user", "message": {"content": "new prompt"}},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": first}]}},
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "1"}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "1"}]}},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": last}]}}]
open(f, "w").write("\n".join(json.dumps(r) for r in rows) + "\n")
PY2
}
tr2_ "$T/k6m.jsonl" $'It said:\n```\nPlease make sure you have the correct access rights\n```' $'```\ngo\n```\n\nFixed.'
check "$(sh_ "$T/k6m.jsonl" | grep -c 'which no shell runs')" 0 "stop: an earlier message's block in the turn is no paste — the owner copies from the last message"
tr2_ "$T/k6n.jsonl" $'```\nls\n```' $'```\nplease run the fix for the repos on the laptop\n```'
check "$(sh_ "$T/k6n.jsonl" | grep -c 'which no shell runs')" 1 "  and the last message's first block is the one judged"
tr_ "$T/k6f.jsonl" $'```console\n$ git status\nOn branch main\nnothing to commit, working tree clean\n```'
check "$(quiet "$T/k6f.jsonl")" 0 "stop: a short command keeps its output out of the prose check"
tr_ "$T/k6g.jsonl" $'```\nReview the diff:\nfocus on the parser and report each finding\n```'
check "$(blocks "$T/k6g.jsonl" 'starts with `Review`')" 1 "stop: a prose finding names the first skipped header"
tf_ "$T/k6h.jsonl" "plain prompt" 'ls' $'- **A — a hook:** x\n- **B — a hint:** y\n\nI built A.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — log in to gh on the laptop (optional: restart VS Code after).'
check "$(quiet "$T/k6h.jsonl")" 0 "closing: optional is no choice asked in chat"
tf_ "$T/k6i.jsonl" "plain prompt" 'ls' $'**Do this now**\n\n```\ngh auth status\n```\n\n- **A — a hook:** x\n- **B — a hint:** y\n\nI built A.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — run `gh auth status`, which checks the login.'
check "$(quiet "$T/k6i.jsonl")" 0 "closing: a relative which in an instruction is no choice request"
tf_ "$T/k6ip.jsonl" "plain prompt" 'ls' $'**Do this now**\n\n```\ngh auth status\n```\n\n- **A — a hook:** x\n- **B — a hint:** y\n\nI built A.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — run the line above, which checks the login.'
check "$(o=$(sh_ "$T/k6ip.jsonl"); printf %s "$o" | grep -cF "$CP"; printf %s "$o" | grep -c 'a choice asked in chat')" "$(printf '1\n0')" \
  "  while pointing to 'the line above' draws the pointer finding alone, not choice"
tf_ "$T/k6j.jsonl" "plain prompt" 'ls' $'- **A — a hook:** x\n- **B — a hint:** y\n\nI built A.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — approve the merge, then I can call the deployment hook.'
check "$(quiet "$T/k6j.jsonl")" 0 "closing: a deployment hook call after approval is no choice request"
WD="🛑 SAM, THIS SESSION IS WAITING FOR YOU — answer D1–D4."
tf_ "$T/kq1.jsonl" "plain prompt" 'ls' $'All four are above.\n\n'"$WD"
check "$(blocks "$T/kq1.jsonl" 'hands no doc')" 1 "D-list doc: a WAITING line naming D-items with no doc blocks (2026-10-04)"
mkdir -p "$T/loose"; printf -- '- **D1 — Loose?** Body.\n  ➤ Answer:\n' > "$T/loose/x-2026-10-04.md"
FX=$(form "$T/loose/x-2026-10-04.md")
tf_ "$T/kq2.jsonl" "plain prompt" 'ls' $'Still open.\n\n'"$WD"$'\n'"[course]($FX) — [x-2026-10-04.md]($T/loose/x-2026-10-04.md#L1)"
check "$(quiet "$T/kq2.jsonl")" 0 "  with the doc's line after it (outside git: form and file only): passes"
tf_ "$T/kq2b.jsonl" "plain prompt" 'ls' $'Still open.\n\n'"$WD"$'\n[docs/x-2026-10-04.md]('"$T/loose/x-2026-10-04.md)"
check "$(blocks "$T/kq2b.jsonl" 'hand-over line is not right')" 1 "  the doc linked bare, without its line: blocks"
tf_ "$T/kq3.jsonl" "plain prompt" 'ls' $'Open: http://127.0.0.1:8765/k3x9/\n\n'"$WD"
check "$(blocks "$T/kq3.jsonl" 'hands no doc')" 1 "  the form's URL alone hands no doc (since 2026-10-07)"
tf_ "$T/kq4.jsonl" "plain prompt" 'ls' $'D3 is done: the flag launched.\n\n'"$WAIT"
check "$(quiet "$T/kq4.jsonl")" 0 "  a D-item named in prose, WAITING line without one: passes"
tf_ "$T/kq5.jsonl" "plain prompt" 'ls' $'All four above.\n\n'"$WD"$'\n\nThey are in the list above.'
check "$(blocks "$T/kq5.jsonl" 'hands no doc')" 1 "  a WAITING line naming D-items that is not last still owes the doc"
check "$(blocks "$T/kq5.jsonl" 'only links may follow it')" 1 "  in the same block as the closing-line finding"
tf_ "$T/kq6.jsonl" "plain prompt" 'ls' $'Built.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — say go once the week resets (per D23).'
check "$(o=$(sh_ "$T/kq6.jsonl"); printf %s "$o" | grep -c 'hands no doc'; printf %s "$o" | grep -cF "$MV")" "$(printf '0\n1')" \
  "  a D-number cited in parentheses is not an ask (its bare go is the move ask's: core.md puts the chat word in a block)"
mkdir -p "$T/My Docs"; printf '# Spaced\n' > "$T/My Docs/a.md"
tf_ "$T/kq7.jsonl" "plain prompt" 'ls' $'Open.\n\n'"$WD"$'\n'"[a.md](<$T/My Docs/a.md#L1>)"
check "$(quiet "$T/kq7.jsonl")" 0 "  an angle-bracket file link (a path with a space): the line of a doc without D-items outside git"
tf_ "$T/kq8.jsonl" "plain prompt" 'ls' $'See http://localhost:8123/config\n\n'"$WD"
check "$(blocks "$T/kq8.jsonl" 'hands no doc')" 1 "  a dev-server URL is not the memo form"
tf_ "$T/kg1.jsonl" "plain prompt" 'ls' $'Stopped: regatta is not on main.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — SAY `go` ONCE REGATTA (#100) HAS MERGED, AND THE CHARTS BUILD STARTS.'
check "$(blocks "$T/kg1.jsonl" 'wait on it yourself')" 1 "say-go: a WAITING line asking for go once a PR merges blocks (2026-10-04)"
tf_ "$T/kg2.jsonl" "plain prompt" 'ls' $'Built.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — type continue when the deploy finishes.'
check "$(blocks "$T/kg2.jsonl" 'wait on it yourself')" 1 "  type continue when a deploy finishes blocks too"
tf_ "$T/kg3.jsonl" "plain prompt" 'ls' $'Built.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — say go to merge it.'
check "$(o=$(sh_ "$T/kg3.jsonl"); printf %s "$o" | grep -c 'wait on it yourself'; printf %s "$o" | grep -cF "$MV")" "$(printf '0\n1')" \
  "  a go that is Sam's approval, with no event to wait on, is no wait (the move ask asks its block)"
tf_ "$T/kg4.jsonl" "plain prompt" 'ls' $'Built.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — the check passed; say go to merge.'
check "$(o=$(sh_ "$T/kg4.jsonl"); printf %s "$o" | grep -c 'wait on it yourself'; printf %s "$o" | grep -cF "$MV")" "$(printf '0\n1')" \
  "  an approval go beside a finished fact is no wait"
tf_ "$T/kg5.jsonl" "plain prompt" 'ls' $'Built.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — merge [regatta#100 (robots)](https://github.com/samco/regatta/pull/100); no need to say go once it has merged, this session polls it.'
check "$(quiet "$T/kg5.jsonl")" 0 "  a negated go-ask passes"
tf_ "$T/kg6.jsonl" "plain prompt" 'ls' $'Built.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — say go once the week passes.'
check "$(o=$(sh_ "$T/kg6.jsonl"); printf %s "$o" | grep -c 'wait on it yourself'; printf %s "$o" | grep -cF "$MV")" "$(printf '0\n1')" \
  "  a wait on time is none to watch"
check "$(sh_ "$T/kg1.jsonl" | grep -cF "$MV")" 0 "move ask: the go-once finding speaks alone on the same ask"
tf_ "$T/mvs.jsonl" "plain prompt" 'ls' $'Built.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — run `/finish` to launch it.'
check "$(o=$(sh_ "$T/mvs.jsonl"); printf %s "$o" | grep -c 'asks the owner to run\|asks Sam to run'; printf %s "$o" | grep -cF "$MV")" "$(printf '1\n0')" "  and so does the slash command's"
tf_ "$T/mvn.jsonl" "plain prompt" 'ls' $'Built.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — nothing is owed; reply ok to close it'
check "$(o=$(sh_ "$T/mvn.jsonl"); printf %s "$o" | grep -c 'says nothing is owed'; printf %s "$o" | grep -cF "$MV")" "$(printf '1\n0')" "  and so does the two waits' (nothing owed)"
tf_ "$T/mvd.jsonl" "plain prompt" 'ls' $'Ready.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — answer D1 on the page, or reply "A"'
check "$(o=$(sh_ "$T/mvd.jsonl"); printf %s "$o" | grep -c 'hands no doc'; printf %s "$o" | grep -cF "$MV")" "$(printf '1\n0')" \
  "  and the D-items' missing doc: its hand-over line is the page answer that clears the chat word"
tf_ "$T/mvr.jsonl" "plain prompt" 'ls' $'Ready.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — run the landing line, then answer D1'
check "$(o=$(sh_ "$T/mvr.jsonl"); printf %s "$o" | grep -c 'hands no doc'; printf %s "$o" | grep -cF "$MV")" "$(printf '1\n1')" \
  "  but a run in the same line is no chat word: the missing doc never clears it"
tf_ "$T/mvc.jsonl" "plain prompt" 'ls' $'Two ways:\n\n- A — land now\n- B — wait for CI\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — pick A or B, then run the landing line'
check "$(o=$(sh_ "$T/mvc.jsonl"); printf %s "$o" | grep -c 'a choice asked in chat'; printf %s "$o" | grep -cF "$MV")" "$(printf '1\n1')" \
  "  and a choice asked in chat leaves a run beside it: the doc's fix puts no command in a block"
tf_ "$T/kg7.jsonl" "plain prompt" 'ls' $'Built.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — say **`go`** once CI is green.'
check "$(blocks "$T/kg7.jsonl" 'wait on it yourself')" 1 "  bold-and-backticked go once CI is green blocks"
tf_ "$T/kg8.jsonl" "plain prompt" 'ls' $'Built.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — run `/finish` to launch it, then say go once #100 has merged.'
check "$(blocks "$T/kg8.jsonl" 'wait on it yourself')" 1 "  with a command in it: the go finding…"
check "$(blocks "$T/kg8.jsonl" 'Do this now')" 1 "  …and the Do-this-now one, in one block"
tf_ "$T/kg9.jsonl" "plain prompt" 'ls' $'Built.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — say go once #100 merges.\n\nThe charts build follows.'
check "$(blocks "$T/kg9.jsonl" 'wait on it yourself')" 1 "  a WAITING line that is not last is still read for the go"
# rename S4: /finish's text says launch, so the event takes it beside land (the review, 2026-10-19)
tf_ "$T/kg10.jsonl" "plain prompt" 'ls' $'Built.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — say go once it lands.'   # the old word, not launch: a guard
check "$(blocks "$T/kg10.jsonl" 'wait on it yourself')" 1 "  go once it lands blocks (the old word; launch is the new one)"
tf_ "$T/kg11.jsonl" "plain prompt" 'ls' $'Built.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — say go once it launches.'
check "$(blocks "$T/kg11.jsonl" 'wait on it yourself')" 1 "  go once it launches blocks (the new word)"
tf_ "$T/k7.jsonl" "plain prompt" 'ls' $'Two options above.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — '
check "$(blocks "$T/k7.jsonl" 'not one of the fixed closing lines')" 1 "closing: the WAITING line without its ask blocks"
echo "the two waits (2026-10-20): WAITING FOR YOU asks, WAITING FOR SOMETHING says there is nothing to do"
tf_ "$T/kw1.jsonl" "plain prompt" 'ls' $'Reviewers started.\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — the two reviewers; it continues by itself.'
check "$(quiet "$T/kw1.jsonl")" 0 "  WAITING FOR SOMETHING on its own work passes"
tf_ "$T/kw2.jsonl" "plain prompt" 'ls' $'Built.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — nothing to do yet; the reviewers are running.'
check "$(blocks "$T/kw2.jsonl" 'end on `[^`]*SAM, THIS SESSION IS WAITING FOR SOMETHING')" 1 "  WAITING FOR YOU saying nothing to do blocks, naming the other line"
tf_ "$T/kw3.jsonl" "plain prompt" 'ls' $'Built.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — nothing to do but approve the merge.'
check "$(quiet "$T/kw3.jsonl")" 0 "  …unless it still asks (a D-item, a step)"
for l in "the reviewers, then pick A or B in D2" "the check; then log in to gh" "say go once you have looked" "the reviewers, then your pick in D2's doc"; do
  tf_ "$T/kw4.jsonl" "plain prompt" 'ls' $'Built.\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — '"$l"
  check "$(blocks "$T/kw4.jsonl" 'end on `[^`]*SAM, THIS SESSION IS WAITING FOR YOU')" 1 "  WAITING FOR SOMETHING that asks ('$l') blocks"
done
tf_ "$T/kw4h.jsonl" "plain prompt" 'ls' $'Built.\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — autofinish-run, once you approve D3'
check "$(blocks "$T/kw4h.jsonl" 'end on `[^`]*SAM, THIS SESSION IS WAITING FOR YOU')" 1 "  a hand-over line that asks (D3) blocks as a pending one does"
# "nothing for you to do" is no ask (the owner, 2026-12-02: such a ⏳ line was blocked into a 🛑 one)
for l in "the S1 re-run branch landing from the queue; nothing for you to do" "the landing; nothing needed from you" \
         "the check, nothing is for you" "the reviewers; nothing to do for you"; do
  tf_ "$T/kw4n.jsonl" "plain prompt" 'ls' $'Built.\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — '"$l"
  check "$(quiet "$T/kw4n.jsonl")" 0 "  WAITING FOR SOMETHING saying '$l' passes"
done
for l in "the landing; nothing for you to do but pick A" "the check; nothing for you to do until you approve D2" \
         "the landing; nothing for you to do, then your review" "the reviewers; nothing for you, besides your login" \
         "the landing; nothing for you to do except D2" "the landing; nothing for you to do but the merge" \
         "the check; nothing for you to do until it lands, then merge it" "the landing; nothing is for you to do but wait" \
         "the landing; nothing needed from you other than D2" "the landing; nothing needed from you — except D2" \
         "the landing; nothing for you to do; merge #12 once it is green" \
         "the deploy; nothing for you to do now; the next step is yours" \
         "review the PR; nothing for you to do" "the deploy; the next step is yours; nothing for you to do"; do
  tf_ "$T/kw4q.jsonl" "plain prompt" 'ls' $'Built.\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — '"$l"
  check "$(blocks "$T/kw4q.jsonl" 'end on `[^`]*SAM, THIS SESSION IS WAITING FOR YOU')" 1 "  …but a qualified one ('$l') still asks"
done
# …and on a 🛑 line: a plain "nothing for you to do" is told to take another line, as NOTHING_ASKED means; a
# qualified one is an ask and passes (the landing review, 2026-12-02)
tf_ "$T/kw4y.jsonl" "plain prompt" 'ls' $'Built.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — the landing; nothing for you to do'
check "$(blocks "$T/kw4y.jsonl" 'says there is nothing to do')" 1 "  WAITING FOR YOU saying only 'nothing for you to do' is told it asks nothing"
for l in "nothing for you to do but the merge" "nothing for you to do but review the PR"; do
  tf_ "$T/kw4z.jsonl" "plain prompt" 'ls' $'Built.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — '"$l"
  check "$(quiet "$T/kw4z.jsonl")" 0 "  WAITING FOR YOU saying '$l' is an ask and passes"
done
tf_ "$T/kw5.jsonl" "plain prompt" 'ls' $'Built.\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — the PR to merge, polled here (per D6).'
check "$(quiet "$T/kw5.jsonl")" 0 "  a D-number cited in parentheses is no ask here either"
for l in "keel's suite (paste-paths.sh) to pass" "the review of D3's build" "the login probe on the other Mac" "the reviewers' approval verdicts" "CI's approval of PR 41" "the gh login check" "the review of the D2 doc"; do
  tf_ "$T/kw6.jsonl" "plain prompt" 'ls' $'Built.\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — '"$l"
  check "$(quiet "$T/kw6.jsonl")" 0 "  a name ('$l') is no ask (code review, 2026-10-20)"
done
# a PR's link label is its summary, a name: "ask answer … no pick" asks nothing (2026-11-25); a doc's link may ask
tf_ "$T/kw7.jsonl" "plain prompt" 'ls' $'Built.\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — the landing of [regatta#968 (ask answer refuses a take keel reads as no pick)](https://github.com/acme/regatta/pull/968)'
check "$(quiet "$T/kw7.jsonl")" 0 "  a PR link whose summary holds 'answer' and 'pick' is no ask"
tf_ "$T/kw7b.jsonl" "plain prompt" 'ls' $'Built.\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — [regatta#968 (the fix)](https://github.com/acme/regatta/pull/968), then your pick in D2'
check "$(blocks "$T/kw7b.jsonl" 'end on `[^`]*SAM, THIS SESSION IS WAITING FOR YOU')" 1 "  …an ask beside the PR link still blocks"
tf_ "$T/kw7c.jsonl" "plain prompt" 'ls' $'Built.\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — [answer D2](https://github.com/acme/regatta/blob/main/docs/d.md#d2)'
check "$(blocks "$T/kw7c.jsonl" 'end on `[^`]*SAM, THIS SESSION IS WAITING FOR YOU')" 1 "  …and a doc's link that asks still blocks"
tf_ "$T/kw7d0.jsonl" "plain prompt" 'ls' $'Built.\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — [your answer on logbook#12 (D2)](https://github.com/acme/logbook/issues/12)'
check "$(blocks "$T/kw7d0.jsonl" 'end on `[^`]*SAM, THIS SESSION IS WAITING FOR YOU')" 1 "  …an ask in an issue link's label before repo#N still blocks"
tf_ "$T/kw7d1.jsonl" "plain prompt" 'ls' $'Built.\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — [approve regatta#10 (fix)](https://github.com/acme/regatta/pull/10)'
check "$(blocks "$T/kw7d1.jsonl" 'end on `[^`]*SAM, THIS SESSION IS WAITING FOR YOU')" 1 "  …an ask in a PR link's label before repo#N still blocks"
tf_ "$T/kw7d2.jsonl" "plain prompt" 'ls' $'Built.\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — the reviewers [then your pick, after [regatta#10 (fix)](https://github.com/acme/regatta/pull/10)'
check "$(blocks "$T/kw7d2.jsonl" 'end on `[^`]*SAM, THIS SESSION IS WAITING FOR YOU')" 1 "  …an ask after a stray [ before a PR link still blocks"
tf_ "$T/kw7d3.jsonl" "plain prompt" 'ls' $'Built.\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — [regatta#12 (answer D2)](https://github.com/acme/regatta/pull/12/files#diff-abc)'
check "$(blocks "$T/kw7d3.jsonl" 'end on `[^`]*SAM, THIS SESSION IS WAITING FOR YOU')" 1 "  …a link into a PR's files view still blocks"
tf_ "$T/kw7f.jsonl" "plain prompt" 'ls' $'Built.\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — [regatta#10 (fix), then your pick (A or B)](https://github.com/acme/regatta/pull/10)'
check "$(blocks "$T/kw7f.jsonl" 'end on `[^`]*SAM, THIS SESSION IS WAITING FOR YOU')" 1 "  …an ask in the label after the summary still blocks"
tf_ "$T/kw7g.jsonl" "plain prompt" 'ls' $'Built.\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — the answer[regatta#1 (x)](https://github.com/acme/regatta/pull/1).md'
check "$(blocks "$T/kw7g.jsonl" 'end on `[^`]*SAM, THIS SESSION IS WAITING FOR YOU')" 1 "  …text either side of a PR link never joins into a name"
tf_ "$T/kw7h.jsonl" "plain prompt" 'ls' $'Built.\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — the landing of [regatta#11 (fix (again) answer)](https://github.com/acme/regatta/pull/11)'
check "$(quiet "$T/kw7h.jsonl")" 0 "  …a title with one nested parenthesis is still a name"
tf_ "$T/kw7e.jsonl" "plain prompt" 'ls' $'Built.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — [your review of regatta#12 (fix)](https://github.com/acme/regatta/pull/12); nothing to do in code'
check "$(quiet "$T/kw7e.jsonl")" 0 "  …and a WAITING FOR YOU line asking inside a link's label is no nothing-to-do line"
# dispatch-queue S3: the queue's closing line, as dispatch prints it — the pending kind, no ask (its cap
# words are ASK_EXEMPT_RE's), and the branch name and its priority read as names, never a pick
tf_ "$T/kwq.jsonl" "plain prompt" 'ls' $'Queued (dispatch: queued as fleet:regatta--queue-s4 (normal), rank 2).\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — queued claude/laptop/2026-10-27-queue-s4 (normal); the next step waits for a run to end; the skipper finishes it'
check "$(quiet "$T/kwq.jsonl")" 0 "  the queue's closing line passes the Stop lint (dispatch-queue S3)"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.ending(sys.argv[2])[0])' "$B/../../regatta/hooks" \
  "⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — queued claude/laptop/2026-10-27-queue-s4 (high); the next step waits for a run to end; the skipper finishes it")" \
  "pending" "  …read as the pending kind (dispatch-rc's said_its_end: no end; the run ends by its hand-off)"
tf_ "$T/kw7.jsonl" "plain prompt" 'ls' $'Two options above.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — nothing to do but approve the deploy above.'
check "$(quiet "$T/kw7.jsonl")" 0 "  'nothing to do but <an ask>' stays WAITING FOR YOU"
echo "the third wait (2026-10-29): WAITING FOR NOTHING closes a plain answer; WAITING FOR YOU with nothing owed blocks"
tf_ "$T/kn1.jsonl" "plain prompt" 'ls' $'It reads the config dir first.\n\n✅ SAM, THIS SESSION IS WAITING FOR NOTHING — the answer is above.'
check "$(quiet "$T/kn1.jsonl")" 0 "  WAITING FOR NOTHING on a plain answer passes ('the answer' is a noun, no ask)"
for l in "nothing owed; the answer is above" "nothing is owed" "nothing left to do" "no action needed" "nothing is asked"; do
  tf_ "$T/kn2.jsonl" "plain prompt" 'ls' $'It reads the config dir first.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — '"$l"
  check "$(blocks "$T/kn2.jsonl" 'ends on `[^`]*SAM, THIS SESSION IS WAITING FOR NOTHING')" 1 "  WAITING FOR YOU saying '$l' blocks, naming WAITING FOR NOTHING"
done
for l in "nothing owed but D2" "nothing owed, then approve the merge" "nothing left until you pick A or B"; do
  tf_ "$T/kn3.jsonl" "plain prompt" 'ls' $'Built.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — '"$l"
  check "$(blocks "$T/kn3.jsonl" 'WAITING FOR NOTHING')" 0 "  …unless a qualifier keeps the ask ('$l')"
done
tf_ "$T/kn4.jsonl" "plain prompt" 'ls' $'Built.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — nothing to do yet; the reviewers are running.'
check "$(blocks "$T/kn4.jsonl" 'or on `[^`]*SAM, THIS SESSION IS WAITING FOR NOTHING')" 1 "  the nothing-to-do block names WAITING FOR NOTHING beside WAITING FOR SOMETHING"
for l in "answered; pick A or B next" "say go once you have read it" "log in to gh, then nothing" "D2 and D3 are open in the doc" \
         "log into gh, then nothing" "\`/finish\` when you like" "merge the PR when you are happy" "copy the token to the vault"; do
  tf_ "$T/kn5.jsonl" "plain prompt" 'ls' $'Built.\n\n✅ SAM, THIS SESSION IS WAITING FOR NOTHING — '"$l"
  check "$(blocks "$T/kn5.jsonl" 'end on `[^`]*SAM, THIS SESSION IS WAITING FOR YOU')" 1 "  WAITING FOR NOTHING that asks ('$l') blocks"
done
tf_ "$T/kn7.jsonl" "plain prompt" 'ls' $'## Do this now\n\n```\nopen https://x\n```\n\nBuilt.\n\n✅ SAM, THIS SESSION IS WAITING FOR NOTHING — the answer is above.'
check "$(blocks "$T/kn7.jsonl" 'Do this now block or a')" 1 "  WAITING FOR NOTHING under a Do this now block blocks (finish review, 2026-10-30)"
for l in "nothing pending; merge the PR when you are happy" "nothing required; the PR waits for your merge" "nothing needed beyond the pick between A and B"; do
  tf_ "$T/kn8.jsonl" "plain prompt" 'ls' $'Built.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — '"$l"
  check "$(blocks "$T/kn8.jsonl" 'WAITING FOR NOTHING')" 0 "  WAITING FOR YOU '$l' stays an ask: the ask after the nothing phrase wins (finish review, 2026-10-30)"
done
tf_ "$T/kn6.jsonl" "plain prompt" 'ls' $'Built.\n\n✅ SAM, THIS SESSION IS WAITING FOR NOTHING — '
check "$(blocks "$T/kn6.jsonl" 'not one of the fixed closing lines')" 1 "  WAITING FOR NOTHING without its what blocks"
echo "a handed doc (the owner, 2026-11-01): a hand-over line closes WAITING FOR YOU, D-items or none"
HL='[local](http://mirror.localhost:7777/@sam/d) | [github](https://github.com/o/r/blob/b/docs/d-2026-11-01.md) | [space](https://spacesheep.dev/@sam/d) — [d-2026-11-01.md](/x/docs/d-2026-11-01.md#L1)'
IDLE='✅ SAM, THIS SESSION IS WAITING FOR NOTHING — the design is written.'
tf_ "$T/kh1.jsonl" "plain prompt" 'ls' $'The design is up.\n\n'"$HL"$'\n\n'"$IDLE"
check "$(blocks "$T/kh1.jsonl" 'a doc (its hand-over line).*end on `[^`]*SAM, THIS SESSION IS WAITING FOR YOU')" 1 "  a hand-over line under WAITING FOR NOTHING blocks, naming WAITING FOR YOU"
check "$(blocks "$T/kh1.jsonl" 'do not resend it')" 1 "  …a fix to the ending, so the short form"
tf_ "$T/kh2.jsonl" "plain prompt" 'ls' $'The design is up.\n\n'"$HL"$'\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — the design doc, for your reading.'
check "$(quiet "$T/kh2.jsonl")" 0 "  the same reply ending WAITING FOR YOU passes"
tf_ "$T/kh2n.jsonl" "plain prompt" 'ls' $'The design is up.\n\n'"$HL"$'\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — nothing outstanding; the doc is up.'
check "$(quiet "$T/kh2n.jsonl")" 0 "  …and is not sent back to WAITING FOR NOTHING for saying nothing is outstanding"
tf_ "$T/kh2s.jsonl" "plain prompt" 'ls' $'The design is up.\n\n'"$HL"$'\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — nothing to do yet; the reviewers are running.'
check "$(quiet "$T/kh2s.jsonl")" 0 "  …nor to WAITING FOR SOMETHING: a doc handed while a review runs still owes the owner"
tf_ "$T/kh2a.jsonl" "plain prompt" 'ls' $'The design is up.\n\n'"$HL"$'\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — nothing outstanding; the doc is up.\n\nOne more thing.'
check "$(blocks "$T/kh2a.jsonl" 'the very last thing said')" 1 "  …nor when that line is not last"
check "$(blocks "$T/kh2a.jsonl" 'ends on `[^`]*SAM, THIS SESSION IS WAITING FOR NOTHING')" 0 "  …which is told only to move"
tf_ "$T/kh3.jsonl" "plain prompt" 'ls' $'Landed; the digest:\n\n'"$HL"$'\n\n'"$DONE"
check "$(quiet "$T/kh3.jsonl")" 0 "  a skill's done line with a hand-over line passes (a landed digest)"
tf_ "$T/kh4.jsonl" "plain prompt" 'ls' $'It is in [github](https://github.com/o/r/blob/b/docs/d-2026-11-01.md) now.\n\n'"$IDLE"
check "$(quiet "$T/kh4.jsonl")" 0 "  a plain github link and no hand-over line passes"
tf_ "$T/kh5.jsonl" "plain prompt" 'ls' $'The design is up.\n\n'"$IDLE"$'\n'"$HL"
check "$(blocks "$T/kh5.jsonl" 'a doc (its hand-over line)')" 1 "  a hand-over line after the closing line blocks too (links may follow one)"
tf_ "$T/kh6.jsonl" "plain prompt" 'ls' $'The design is up.\n\n[github](https://github.com/o/r/blob/b/docs/d-2026-11-01.md) — [d-2026-11-01.md](</x/My Docs/d-2026-11-01.md#L1>)\n\n'"$IDLE"
check "$(blocks "$T/kh6.jsonl" 'a doc (its hand-over line)')" 1 "  one part before the file link, a path in <…>: still the line"
tf_ "$T/kh7.jsonl" "plain prompt" 'ls' "$IDLE" "early=The design is up."$'\n\n'"$HL"
check "$(blocks "$T/kh7.jsonl" 'a doc (its hand-over line)')" 1 "  a hand-over line in an earlier message of the turn blocks too"
tf_ "$T/kh7f.jsonl" "plain prompt" 'ls' $'The design is up.\n\n'"$HL"$'\n\n'"$IDLE" "early=Checking:"$'\n```bash\nls'
check "$(blocks "$T/kh7f.jsonl" 'a doc (its hand-over line)')" 1 "  …and one past an earlier message's unclosed fence, read on the last message alone"
for r in "The line reads \`$HL\`, as keel prints it." \
  $'The line:\n```text\n'"$HL"$'\n```' \
  "The line reads \`\` $HL \`\`, as keel prints it." \
  "Written: [d-2026-11-01.md](/x/docs/d-2026-11-01.md#L1)" \
  "- [d-2026-11-01.md](/x/docs/d-2026-11-01.md#L1)" \
  "See [github](https://github.com/o/r) and [space](https://spacesheep.dev/@sam/d) — [notes](/x/docs/d-2026-11-01.md#L1)" \
  "See [github](https://github.com/o/r) — [d-2026-11-01.md](/x/docs/d-2026-11-01.md)" \
  "[AGENTS.md](/x/AGENTS.md#L1)" \
  "[github](https://github.com/o/r/pull/3) — [d-2026-11-01.md](/x/docs/d-2026-11-01.md#L1) needs a rebase." \
  "[github](https://github.com/o/r) — [d-2026-11-01.md](/x/docs/d-2026-11-01.md) and [x.py](/x/bin/x.py#L1)" \
  "[github](https://github.com/o/r) — [d-2026-11-01.md](docs/d-2026-11-01.md#L1)" \
  "[d-2026-11-01.md](/x/docs/d-2026-11-01.md#L1) \`item 12\`" \
  "\`item 12\` [d-2026-11-01.md](/x/docs/d-2026-11-01.md#L1)" \
  "See [github](https://github.com/o/r) — [x.py](/x/bin/x.py#L1)" \
  "See [read](https://github.com/o/r) — [d-2026-11-01.md](/x/docs/d-2026-11-01.md#L1)"; do
  tf_ "$T/kh8.jsonl" "plain prompt" 'ls' "$r"$'\n\n'"$IDLE"
  check "$(quiet "$T/kh8.jsonl")" 0 "  no hand-over line, WAITING FOR NOTHING passes: ${r:0:44}"
done
tf_ "$T/kh8l.jsonl" "plain prompt" 'ls' $'The design is up.\n\n[d-2026-11-01.md](/x/docs/d-2026-11-01.md#L1)\n\n'"$IDLE"
check "$(blocks "$T/kh8l.jsonl" 'a doc (its hand-over line)')" 1 "  the file link alone on its line blocks: all keel line prints for a new doc on an unpushed branch"
tf_ "$T/kh8b.jsonl" "plain prompt" 'ls' $'[github](https://github.com/o/r) — [`d.md`](/x/docs/d.md#L1) `x`\n\n'"$IDLE"
check "$(blocks "$T/kh8b.jsonl" 'a doc (its hand-over line)')" 1 "  a label in backticks with a code span after it stays the line"
tf_ "$T/kh8a.jsonl" "plain prompt" 'ls' $'The design is up.\n\n'"$HL"$'\n\n'"$IDLE"$'\n\nOne more thing.'
check "$(blocks "$T/kh8a.jsonl" 'a closing line is the very last thing said')" 1 "  an idle line that is not last gets its own finding"
check "$(blocks "$T/kh8a.jsonl" 'a doc (its hand-over line)')" 1 "  …and this one beside it: the block fires once"
# the PR check's landing review (2026-11-12): one finding per kind, so seven bare PRs never push the
# closing-line finding past block_reason's found[:6] cut; a link is judged by its URL, not its text
tf_ "$T/kp1.jsonl" "plain prompt" 'ls' $'Merged #601 #602 #603 #604 #605 #606 #607 #608 #609.\n\n'"$IDLE"$'\n\nOne more thing.'
check "$(blocks "$T/kp1.jsonl" 'a closing line is the very last thing said')" 1 "  nine bare PRs keep the closing-line finding in the block"
check "$(blocks "$T/kp1.jsonl" '#608 and 1 more')" 1 "  …and name eight of them, the rest counted"
tf_ "$T/kp2.jsonl" "plain prompt" 'ls' $'See [job #75](https://circleci.com/x/75), [step #10](/srv/doc.md#L3), [foo &#8212; bar](https://x.y/z), color:#333 and style=#000, a [github](https://github.com/o/r/pull/3) line.\n\n'"$IDLE"
check "$(quiet "$T/kp2.jsonl")" 0 "  a non-PR link with #NN, an entity in link text, a CSS colour and a hand-over label pass"
tf_ "$T/kp3.jsonl" "plain prompt" 'ls' $'Merged [the robots PR](https://github.com/samco/house/pull/683) and [see PR #4](https://github.com/samco/house/pull/4 "t").\n\n'"$IDLE"
check "$(blocks "$T/kp3.jsonl" 'PR link without a summary.*the robots PR.*see PR #4')" 1 "  a /pull/ link whose text is no repo#N (summary) is named, a titled one too"
tf_ "$T/kh8f.jsonl" "$FIN" 'touch "$(git rev-parse --git-dir)/claude/finishing"' $'Merged.\n\n**Shipped:** x\n\n'"$HL"$'\n\n'"$IDLE"
check "$(blocks "$T/kh8f.jsonl" 'ends with one of its closing lines')" 1 "  a /finish that launched owes its own line (a landed digest asks nothing)"
check "$(blocks "$T/kh8f.jsonl" 'a doc (its hand-over line)')" 0 "  …and is never told WAITING FOR YOU"
tf_ "$T/kh8e.jsonl" "$EVAC" 'ls' $'Verdict: CLOSE.\n\n'"$HL"$'\n\n'"$IDLE"
check "$(blocks "$T/kh8e.jsonl" 'ends with one of its closing lines')" 1 "  so does an /evacuate"
tf_ "$T/kh9.jsonl" "plain prompt" 'ls' $'## Do this now\n\n```\nopen https://x\n```\n\n'"$HL"$'\n\n'"$IDLE"
check "$(blocks "$T/kh9.jsonl" 'a doc (its hand-over line)')" 0 "  a Do this now block keeps its own finding, one finding for one ending"
check "$(blocks "$T/kh9.jsonl" 'Do this now block or a')" 1 "  …and its whole resend"
tf_ "$T/kh10.jsonl" "plain prompt" 'ls' $'The design is up.\n\n'"$HL"$'\n\n✅ SAM, THIS SESSION IS WAITING FOR NOTHING — pick A or B.'
check "$(blocks "$T/kh10.jsonl" 'WAITING FOR YOU')" 1 "  an idle line that asks takes its own finding, once"
check "$(blocks "$T/kh10.jsonl" 'a doc (its hand-over line)')" 0 "  …not this one on top"
echo "the marks (2026-10-29): ✅ closeable, ⏳ work goes on, 🛑 the owner owes the next move"
tf_ "$T/km1.jsonl" "plain prompt" 'ls' $'Built.\n\nSAM, THIS SESSION IS WAITING FOR YOU — pick A or B.'
check "$(blocks "$T/km1.jsonl" 'the closing line has no mark')" 1 "  a closing line with no mark blocks"
check "$(sh_ "$T/km1.jsonl" | python3 -c 'import json,sys; print("start it with \U0001F6D1" in json.load(sys.stdin)["reason"])')" "True" "  …naming its kind's mark (🛑 for WAITING FOR YOU)"
tf_ "$T/km2.jsonl" "plain prompt" 'ls' $'Reviewers started.\n\n✅ SAM, THIS SESSION IS WAITING FOR SOMETHING — the two reviewers.'
check "$(blocks "$T/km2.jsonl" 'the closing line opens with')" 1 "  a wrong mark (✅ on WAITING FOR SOMETHING) blocks"
tf_ "$T/km3.jsonl" "plain prompt" 'ls' $'It reads the config dir.\n\n🟢 SAM, THIS SESSION IS WAITING FOR NOTHING — the answer is above.'
check "$(blocks "$T/km3.jsonl" 'the closing line opens with')" 1 "  a mark outside the table (🟢) blocks"
tf_ "$T/km4.jsonl" "plain prompt" 'ls' $'Reviewers started.\n\n**⏳️ SAM, THIS SESSION IS WAITING FOR SOMETHING — the two reviewers.**'
check "$(quiet "$T/km4.jsonl")" 0 "  the right mark passes, inside bold and with U+FE0F after it"
tf_ "$T/km5.jsonl" "plain prompt" 'ls' $'Done.\n\n⏳ RELAYED TO coding-7 — D1, the cadence'
check "$(quiet "$T/km5.jsonl")" 0 "  the RELAYED line takes ⏳"
tf_ "$T/km6.jsonl" "plain prompt" 'ls' $'Built.\n\n🛑SAM, THIS SESSION IS WAITING FOR YOU — pick A or B.'
check "$(blocks "$T/km6.jsonl" 'has no space after its mark')" 1 "  a mark with no space after it blocks, named (it read as no closing line before)"
tf_ "$T/km7.jsonl" "plain prompt" 'ls' $'Moved.\n\n✅ SAM, THIS SESSION MOVED TO buildbox — CLOSE THIS TAB. THE WORK CONTINUES THERE ONCE YOU START IT: claude --resume x'
check "$(blocks "$T/km7.jsonl" 'the closing line opens with')" 1 "  a move that leaves the owner a step wants 🛑, not ✅"
echo "the landing review (2026-10-29): what stays where"
for l in "nothing needed from you" "your question is answered above" "the cadence is settled (D2)"; do
  tf_ "$T/kr1.jsonl" "plain prompt" 'ls' $'It reads the config dir.\n\n✅ SAM, THIS SESSION IS WAITING FOR NOTHING — '"$l"
  check "$(quiet "$T/kr1.jsonl")" 0 "  WAITING FOR NOTHING '$l' passes: 'you' is no ask there, a cited D-item none"
done
for l in "the pick between A and B; nothing else needed" "merge the PR; nothing else needed"; do
  tf_ "$T/kr2.jsonl" "plain prompt" 'ls' $'Built.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — '"$l"
  check "$(quiet "$T/kr2.jsonl")" 0 "  WAITING FOR YOU '$l' stays an ask, as on main (the nothing phrase must open the what)"
done
tf_ "$T/kr3.jsonl" "plain prompt" 'ls' $'Built.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — nothing needed from you'
check "$(blocks "$T/kr3.jsonl" 'ends on `[^`]*SAM, THIS SESSION IS WAITING FOR NOTHING')" 1 "  WAITING FOR YOU 'nothing needed from you' takes WAITING FOR NOTHING"
tf_ "$T/kr4.jsonl" "plain prompt" 'ls' $'Built.\n\n**🛑** SAM, THIS SESSION IS WAITING FOR YOU — say whether to deploy it.'
check "$(quiet "$T/kr4.jsonl")" 0 "  a mark in its own bold, then a space, passes"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.ending("x\n\n\U0001F6D1 " + common.WAITING_PREFIX + "pick A")[1] == common.WAITING_PREFIX + "pick A")' "$B/../../regatta/hooks")" "True" \
  "  ending() hands back the line without its mark, so every reader compares as before"
WF="🛑 SAM, THIS SESSION IS WAITING FOR YOU — \`/finish\` to launch it, then look at the list."
tf_ "$T/kd1.jsonl" "go" 'ls' $'Built and checked.\n\n'"$WF"
check "$(blocks "$T/kd1.jsonl" 'put it in a \*\*Do this now\*\* block')" 1 "do this now: a WAITING line naming /finish without the block blocks (2026-10-04)"
tf_ "$T/kd2.jsonl" "go" 'ls' $'**Do this now**\n```\n/finish\n```\n\nBuilt and checked.\n\n'"$WF"
check "$(quiet "$T/kd2.jsonl")" 0 "  with the block at the top: passes"
tf_ "$T/kd3.jsonl" "go" 'ls' $'**Do this now**\n```\n/rename layer: x\n```\n\nBuilt.\n\n'"$WF"
check "$(blocks "$T/kd3.jsonl" '`/finish`')" 1 "  a block holding another command does not count"
tf_ "$T/ke1.jsonl" "$FIN" 'git status' $'⚠ step 4 — one open item.\n\n'"$WAIT"
check "$(blocks "$T/ke1.jsonl" 'finishes it from outside')" 1 "external finish: a /finish stopped on a ⚠ gate without the launcher's line blocks (2026-10-11)"
LANDER="⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — the lander's road: fix round 1 of 3"
tf_ "$T/kel1.jsonl" "$FIN" 'touch .git/claude/finishing' $'⚠ step 1 — review findings remain.\n\n'"$LANDER"
check "$(quiet "$T/kel1.jsonl")" 0 "lander: a machine stop owes its line, no external-finish command (stuck-ships S7)"
tf_ "$T/kel2.jsonl" "$FIN" 'touch .git/claude/finishing' $'⚠ step 4 — an open item.\n\n⏳ RELAYED TO skipper-1 — the open item'
check "$(quiet "$T/kel2.jsonl")" 0 "skipper: a relayed stop owes no external-finish command"
tf_ "$T/kel3.jsonl" "$FIN" 'git status' $'⚠ step 1 — review findings remain.\n\n'"$LANDER, once you approve the merge"
check "$(blocks "$T/kel3.jsonl" 'end on `[^`]*SAM, THIS SESSION IS WAITING FOR YOU')" 1 "lander: a machine line cannot hide an owner ask"
tf_ "$T/kel4.jsonl" "$FIN" 'git status' $'⚠ step 1 — review findings remain.\n\n'"${LANDER/⏳/🛑}"
check "$(blocks "$T/kel4.jsonl" 'the closing line opens with')" 1 "lander: the mark is an hourglass"
tf_ "$T/kel5.jsonl" "$FIN" 'git status' "$LANDER"$'\nMore prose.'
check "$(blocks "$T/kel5.jsonl" 'only links may follow it')" 1 "lander: still the last line"
# never-block S2: an armed host's recorded item wait names one move, no lander line; every other stop owes it
REC_PP=$(grep -E '^LANDER_RECORDED = ' "$B/paste-paths" | sed -E 's/^[^"]*"([^"]*)".*/\1/')
REC_AFR=$(grep -E '^WAIT_RECORDED = ' "$B/../../wharf-runs/bin/autofinish-run" | sed -E 's/^[^"]*"([^"]*)".*/\1/')
check "$REC_PP" "$REC_AFR" "never-block: paste-paths' LANDER_RECORDED is autofinish-run's WAIT_RECORDED, word for word"
AW='/r/modules/wharf-runs/bin/autofinish-run lander wait --worktree /r/.claude/worktrees/t --on item --what docs/a.md#D2'
REC='lander wait: recorded item:docs/a.md#D2 for claude/x at 1a2b3c4: the lander restarts this landing once (--road unblocked) when it reads settled'
ONE="🛑 SAM, THIS SESSION IS WAITING FOR YOU — answer D2 of docs/a.md; the lander restarts the landing then"
tf_ "$T/knb1.jsonl" "$FIN" "$AW" $'⚠ step 4 — D2 of docs/a.md is open.\n\n'"$ONE" "result=$REC"
check "$(blocks "$T/knb1.jsonl" 'finishes it from outside')" 0 "never-block: an item wait the lander recorded owes no external-finish line"
tf_ "$T/knb2.jsonl" "$FIN" "${AW/--on item --what docs\/a.md#D2/--on main --what check}" $'⚠ step 1 — the check is red from main.\n\n'"$WAIT" "result=${REC/item:docs\/a.md#D2/main:check}"
check "$(blocks "$T/knb2.jsonl" 'finishes it from outside')" 1 "  a main red is no wait (main-red's card is its road): it still owes the line"
tf_ "$T/knb3.jsonl" "$FIN" "$AW" $'⚠ step 4 — D2 of docs/a.md is open.\n\n'"$ONE" "result=autofinish-run lander wait: not armed: the relaunch gate is off" error
check "$(blocks "$T/knb3.jsonl" 'finishes it from outside')" 1 "  a wait the verb refused (not armed, held, a spent cap) still owes the line"
tf_ "$T/knb4.jsonl" "$FIN" "$AW; echo done" $'⚠ step 4 — D2 of docs/a.md is open.\n\n'"$ONE" "result=autofinish-run lander wait: the unblocked road is spent: stuck"$'\ndone'
check "$(blocks "$T/knb4.jsonl" 'finishes it from outside')" 1 "  a call that exited 0 without the recorded line still owes it"
tf_ "$T/knb5.jsonl" "$FIN" "echo '$REC'" $'⚠ step 4 — D2 of docs/a.md is open.\n\n'"$ONE" "result=$REC"
check "$(blocks "$T/knb5.jsonl" 'finishes it from outside')" 1 "  the recorded line from any other command does not count"
tf_ "$T/knb7.jsonl" "$FIN" $'AUTOFINISH_RUN=/r/modules/wharf-runs/bin/autofinish-run; FINISH_WORKTREE=/r/w\n"$AUTOFINISH_RUN" lander wait --worktree "$FINISH_WORKTREE" \\\n  --on item --what docs/a.md#D2' $'⚠ step 4 — D2 of docs/a.md is open.\n\n'"$ONE" "result=$REC"
check "$(blocks "$T/knb7.jsonl" 'finishes it from outside')" 0 "  the skill's own shape, \"\$AUTOFINISH_RUN\" lander wait over a continued line, counts"
tf_ "$T/knb6.jsonl" "$FIN" "$AW" $'⚠ step 4 — D2 of docs/a.md is open.\n\n'"$ONE"
check "$(blocks "$T/knb6.jsonl" 'finishes it from outside')" 1 "  nor a call whose result is not in the transcript yet"
tf_ "$T/ke2.jsonl" "$FIN" 'git status' $'**Do this now**\n```\n/Users/x/projects/layer/bin/autofinish-run /Users/x/projects/r/.claude/worktrees/t\n```\n\n⚠ step 4 — one open item.\n\n'"$WAIT"
check "$(quiet "$T/ke2.jsonl")" 0 "  with the line in the block at the top: passes"
tf_ "$T/ke3.jsonl" "go" 'ls' $'⚠ step 4 — the deploy needs a hand.\n\n'"$WAIT"
check "$(blocks "$T/ke3.jsonl" 'finishes it from outside')" 0 "  a turn that is no /finish is not asked for it"
tf_ "$T/ke3n.jsonl" "go" 'ls' $'⚠ step 4 — one open item before it is launched.\n\n'"$WAIT"
check "$(blocks "$T/ke3n.jsonl" 'finishes it from outside')" 1 "  one whose text says launched (skills/finish's word since rename S4) is"
tf_ "$T/ke3o.jsonl" "go" 'ls' $'⚠ step 4 — one open item before it is landed.\n\n'"$WAIT"   # the old word, not launched: a guard
check "$(blocks "$T/ke3o.jsonl" 'finishes it from outside')" 1 "  and so is one that says landed, the word before launched"
tf_ "$T/ke4.jsonl" "$FIN" 'ls' $'> ⚠ 2 open items before this branch can be finished:\n> 1. x\n\n'"$WAIT"
check "$(blocks "$T/ke4.jsonl" 'finishes it from outside')" 1 "  the attended wording (⚠ N open items) counts too"
tf_ "$T/ke5.jsonl" "drop item 2, go" 'ls' $'⚠ Step 4 — one more open item before this branch can be finished.\n\n'"$WAIT"
check "$(blocks "$T/ke5.jsonl" 'finishes it from outside')" 1 "  a continued /finish turn (no /finish prompt) counts"
tf_ "$T/ke6.jsonl" "$FIN" 'ls' $'⚠ step 4 — one open item.\n\n'"$WAIT"$'\n\nI will wait.'
check "$(blocks "$T/ke6.jsonl" 'finishes it from outside')" 1 "  said at once when the WAITING line is not last (the hook blocks once)"
tf_ "$T/ke7.jsonl" "$FIN" 'ls' $'**Do this now**\n```\n/Users/x/projects/layer/bin/autofinish-run \'/Users/x/My Drive/r/.claude/worktrees/t\'\n```\n\n⚠ step 4 — one open item.\n\n'"$WAIT"
check "$(quiet "$T/ke7.jsonl")" 0 "  a quoted worktree path passes"
tf_ "$T/kd4.jsonl" "go" 'ls' $'Done.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — on laptop: `/move --to-home`.'
check "$(blocks "$T/kd4.jsonl" '`/move`')" 1 "  an unblock command (/move) counts the same"
tf_ "$T/kd5.jsonl" "go" 'ls' $'Doc above.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — read ~/projects/x/docs/a.md and answer D1 and/or D2 at https://github.com/o/r.'$'\n[docs/a.md](/Users/x/docs/a.md)'
check "$(blocks "$T/kd5.jsonl" 'Do this now')" 0 "  paths, and/or and URLs are not commands"
tf_ "$T/kd6.jsonl" "go" 'ls' $'**Do this now**\n```\n/finish\n```\n\nBuilt.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — run /finish: it launches it; logs are in /tmp.'
check "$(quiet "$T/kd6.jsonl")" 0 "  a colon after the command, and a root path like /tmp: still the block's /finish, no false block"
tf_ "$T/k8.jsonl" "$EVAC" 'ls' $'Verdict: CLOSE.\n\n'"$WAIT"
check "$(quiet "$T/k8.jsonl")" 0 "closing: /evacuate may end on the WAITING line"
tf_ "$T/k9.jsonl" "$EVAC" 'ls' $'Verdict: CLOSE. Nothing owed.'
check "$(blocks "$T/k9.jsonl" '/evacuate ends with one of its closing lines')" 1 "closing: /evacuate without a closing line blocks"
tf_ "$T/k9o.jsonl" "$EVAC" 'ls' $'Verdict: **LEAVE OPEN** — the probe context.'
check "$(quiet "$T/k9o.jsonl")" 0 "closing: /evacuate's LEAVE OPEN owes none"
tf_ "$T/k10.jsonl" "plain prompt" 'ls' $'The lines are:\n```text\nSAM, THIS SESSION IS FINISHED.\n```'
check "$(quiet "$T/k10.jsonl")" 0 "closing: a line inside a fence is not read"

# a finished step starts the next one itself (Sam, 2026-10-04): no session handed over to paste
# where dispatch would take the branch — a workflow repo
mkdir -p "$R/.claude"; echo '{"checkpoint": true}' > "$R/.claude/workflow.json"; printf -- '# Test repository\n' > "$R/AGENTS.md"
P2="$T/plain"; git -C "$T" init -q -b main plain
sx_() { printf '{"transcript_path":"%s","stop_hook_active":%s,"cwd":"%s"}' "$1" "${3:-false}" "$2" | python3 "$B/paste-paths" --stop-hook; }
WP="🛑 SAM, THIS SESSION IS WAITING FOR YOU — start step 3: \`/pickup 'claude/x/2026-10-04-s3' --fresh\`."
tf_ "$T/h1.jsonl" "go" 'ls' $'Step 2 built.\n\n'"$WP"
check "$(sx_ "$T/h1.jsonl" "$R" | grep -c "hands Sam a session to start.*dispatch '<branch>' --next")" 1 "handoff: a /pickup --fresh for Sam to run blocks, naming dispatch"
check "$(sx_ "$T/h1.jsonl" "$R" | grep -c 'Do this now')" 0 "  instead of asking for a Do-this-now block"
check "$(sx_ "$T/h1.jsonl" "$R" true | wc -c | tr -d ' ')" 0 "  but never twice (stop_hook_active)"
tf_ "$T/h1p.jsonl" "go" 'ls' $'Step 2 built.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — start step 3 with the same paste: `/pickup \'claude/x/2026-10-04-s3\' --fresh`.'
check "$(o=$(sx_ "$T/h1p.jsonl" "$R"); printf %s "$o" | grep -c 'hands Sam a session to start'; printf %s "$o" | grep -cF 'a paste asked for with no block in the reply')" "$(printf '1\n0')" "handoff: where dispatch is named, its finding replaces the paste ask's"
tf_ "$T/h2.jsonl" "go" 'ls' $'Step 2 built. Paste this into a fresh session:\n```text\nBuild step 3 of the model gate.\n```'
check "$(sx_ "$T/h2.jsonl" "$R" | grep -c 'hands Sam a session to start')" 1 "handoff: a prompt to paste into a fresh session blocks"
tf_ "$T/h2b.jsonl" "go" 'ls' $'Step 2 built; the next step\'s exact prompt is in the doc.'
check "$(sx_ "$T/h2b.jsonl" "$R" | grep -c 'hands Sam a session to start')" 1 "handoff: \"the next step's exact prompt\" blocks"
tf_ "$T/h3.jsonl" "go" 'bash ~/projects/layer/bin/dispatch claude/x/2026-10-04-s3 --next' $'Step 3 started (log above). If it stalls: `/pickup \'claude/x/2026-10-04-s3\' --fresh`.'
check "$(sx_ "$T/h3.jsonl" "$R" | wc -c | tr -d ' ')" 0 "handoff: a turn that ran dispatch passes"
tf_ "$T/h3o.jsonl" "go" 'bash ~/projects/layer/bin/run-seed claude/x/2026-10-04-s3 --next' $'Step 3 started (log above). If it stalls: `/pickup \'claude/x/2026-10-04-s3\' --fresh`.'
check "$(sx_ "$T/h3o.jsonl" "$R" | wc -c | tr -d ' ')" 0 "  so does one that ran it by its old name (the shim)"
tf_ "$T/h3g.jsonl" "go" 'grep -rn dispatch bin' $'Done. If it stalls: `/pickup \'claude/x/2026-10-04-s3\' --fresh`.'
check "$(sx_ "$T/h3g.jsonl" "$R" | grep -c 'hands Sam a session to start')" 1 "  a turn whose Bash only grepped for the word does not (dispatch is an ordinary word)"
tf_ "$T/h4.jsonl" "go" 'ls' $'**Do this now**\n```\n/pickup \'claude/x/2026-10-04-s3\' --fresh\n```\n\nNot dispatched: step 3 needs your answer to D2 first.\n\n'"$WP"
check "$(sx_ "$T/h4.jsonl" "$R" | wc -c | tr -d ' ')" 0 "handoff: a reply that says why not dispatch (waits on D2) passes"
check "$(sx_ "$T/h1.jsonl" "$P2" | grep -c 'hands Sam a session to start')" 0 "handoff: a repo that acts on the real world is never dispatched, so no block"
check "$(sx_ "$T/h1.jsonl" "$T" | grep -c 'hands Sam a session to start')" 0 "handoff: outside a repo, nothing"
tf_ "$T/h5.jsonl" $'<command-message>pickup</command-message>\n<command-name>/pickup</command-name>' 'ls' $'It is large: `/pickup \'claude/x/2026-10-04-s3\' --fresh` or --reopen?'
check "$(sx_ "$T/h5.jsonl" "$R" | grep -c 'hands Sam a session to start')" 0 "handoff: /pickup's own choice, asked by Sam, passes"
tf_ "$T/h6.jsonl" "go" 'ls' $'The hook starts a new session only when asked.'
check "$(sx_ "$T/h6.jsonl" "$R" | wc -c | tr -d ' ')" 0 "handoff: prose about sessions is no handoff"
# D1 (2026-10-05, C): `pickup next` decides the split itself — seeded (dispatch --next) where dispatch
# takes the repo, a tab only where it refuses — so each of its three verdicts' replies passes
PN=$'python3 ~/projects/layer/bin/pickup next - <<\'EOF\'\nBuild step 3.\nEOF'
tf_ "$T/h7.jsonl" "go" "$PN" $'Step 2 built. A new VS Code tab has the next step pre-filled.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — press Enter in the new tab.'
check "$(sx_ "$T/h7.jsonl" "$P2" | wc -c | tr -d ' ')" 0 "handoff: pickup next's tab, in a repo dispatch refuses (\"press Enter in the new tab\"), passes"
tf_ "$T/h7b.jsonl" "go" "$PN" $'Step 2 built. Started claude/x/2026-10-04-s3 unattended (dispatch); its window is titled run · s3.'
check "$(sx_ "$T/h7b.jsonl" "$R" | wc -c | tr -d ' ')" 0 "  pickup next's seeded, in a repo dispatch takes, passes"
tf_ "$T/h7c.jsonl" "go" "$PN" $'Under 120k: building step 3 here, then the check and /finish.'
check "$(sx_ "$T/h7c.jsonl" "$R" | wc -c | tr -d ' ')" 0 "  pickup next's continue passes"
check "$(sx_ "$T/h2.jsonl" "$R" | grep -c -- "--next --repo $(cd "$R" && pwd -P)")" 1 "handoff: the hint names dispatch's --repo (its default is layer)"
# ordinary prose that says "new tab" or "new window" is no handoff (review of 2026-10-05)
n=0
for line in "Open the PR in a new tab to see the diff." "Reload VS Code, then open a new window on layer." \
            "Enter the code in the new window that appears." "The lock frees when you open a new session in that worktree." \
            "Paste the URL into a new tab to see the page." "Type your password in the new window that opens." \
            "Paste the token into the new window \`claude setup-token\` opens." "It reproduces only when you start a fresh session." \
            "I updated the next step's prompt in the doc."; do
  n=$((n+1)); tf_ "$T/hp$n.jsonl" "go" 'ls' "Built. $line"
  check "$(sx_ "$T/hp$n.jsonl" "$R" | grep -c 'hands Sam a session to start')" 0 "handoff: prose passes — $line"
done
for line in "Paste this into a fresh Claude Code session." "Start step 3 in a new Claude Code tab." \
            "Then paste the prompt below into a fresh VS Code tab."; do
  n=$((n+1)); tf_ "$T/hp$n.jsonl" "go" 'ls' "Built. $line"
  check "$(sx_ "$T/hp$n.jsonl" "$R" | grep -c 'hands Sam a session to start')" 1 "handoff: still blocks — $line"
done
# the handoff's own repo decides, not the session's: a repo outside the worktree workflow is not dispatched to (pickup, the Stop lint)
H="$T/home"; mkdir -p "$H/projects"; ln -s "$P2" "$H/projects/plain"; ln -s "$R" "$H/projects/repo"
TODO_LINE="Follow-up handed off: s3 — claude/x/2026-10-04-s3 (plain) waits on Sam's answer to D2; start it with /pickup 'claude/x/2026-10-04-s3' --fresh in a plain window"
tf_ "$T/h8.jsonl" "go" 'ls' "Brief seeded. $TODO_LINE"
check "$(HOME="$H" sx_ "$T/h8.jsonl" "$R" | grep -c 'hands Sam a session to start')" 0 "handoff: /todo's exception line for a repo without the workflow passes, from a seedable session"
TODO_SEED="Follow-up handed off: s3 — claude/x/2026-10-04-s3 (repo) waits on Sam's answer to D2; start it with /pickup 'claude/x/2026-10-04-s3' --fresh in a repo window"
tf_ "$T/h9.jsonl" "go" 'ls' "Brief seeded. $TODO_SEED"
check "$(HOME="$H" sx_ "$T/h9.jsonl" "$P2" | grep -c 'hands Sam a session to start')" 1 "  and one for a seedable repo blocks, from a session without the workflow"
git -C "$P2" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init; git -C "$P2" branch -q claude/x/2026-10-04-p3
tf_ "$T/h10.jsonl" "go" 'ls' $'Step 2 built.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — start step 3: `/pickup \'claude/x/2026-10-04-p3\' --fresh`.'
check "$(HOME="$H" sx_ "$T/h10.jsonl" "$R" | grep -c 'hands Sam a session to start')" 0 "  a branch found only in a repo without the workflow under ~/projects: that repo judges"
tf_ "$T/h11.jsonl" "go" 'ls' "Seeded. Not dispatched, waits on D2: start it with /pickup 'claude/x/2026-10-04-s3' --fresh in a repo window"
check "$(HOME="$H" sx_ "$T/h11.jsonl" "$R" | grep -c 'hands Sam a session to start')" 0 "  /todo's waits-on line names dispatch, so it passes in a seedable repo too"

# handback-host-queue: a 🛑 line handing Sam a step on another fleet host goes on that host's queue instead
# (dispatch --pin HOST --why: queued while it sleeps, claimed once awake). The fleet's names are the config's
mkdir -p "$(cfg_own wharf-runs)"
printf 'buildbox:buildbox-ssh\n' > "$(cfg_own wharf-runs/ssh)"; printf 'studio2:gpu\n' > "$(cfg_own wharf-runs/features)"
printf 'terminal-test\n' > "$(cfg_own wharf-runs/host)"
HB() { tf_ "$T/hb.jsonl" "go" "$1" $'Built.\n\n'"$2"; sx_ "$T/hb.jsonl" "$R" "${3:-false}" | grep -c 'hands Sam a step on'; }
W="🛑 SAM, THIS SESSION IS WAITING FOR YOU — "
DP='bash ~/projects/regatta/modules/wharf-runs/bin/dispatch claude/x/2026-12-15-t --repo ~/projects/regatta'
check "$(HB ls "${W}the t-runner shutdown needs a buildbox session; start it there.")" 1 "host hand-back: a 🛑 line naming another fleet host blocks"
check "$(tf_ "$T/hb.jsonl" go ls $'Built.\n\n'"${W}the t-runner shutdown needs a buildbox session; start it there."; sx_ "$T/hb.jsonl" "$R" | grep -c -- "--pin buildbox --why")" 1 "  naming dispatch's --pin of that host"
check "$(sx_ "$T/hb.jsonl" "$R" | grep -c -- "--why '<ID>: <what only it has>' --repo $(cd "$R" && pwd -P)")" 1 "  with a declared reason id (an undeclared --why is demoted to --on) and the session's own --repo (dispatch's default is the overlay's)"
check "$(HB ls "${W}the t-runner shutdown needs a buildbox session; start it there." true)" 0 "  but never twice (stop_hook_active)"
check "$(HB ls "${W}the corpus run waits on studio2, which holds raw/.")" 1 "  a host the config names by its feature line alone (no ssh alias) too"
check "$(HB ls "${W}the t-runner shutdown needs a laptop session.")" 1 "  \"a laptop session\" too"
check "$(HB ls "${W}the corpus run needs the only Mac with raw/.")" 1 "  \"the only Mac with …\" too"
check "$(HB "$DP --pin buildbox --why 'usb: the t-runner'" "${W}the t-runner shutdown needs a buildbox session; queued there.")" 0 "  a turn that ran dispatch --pin of that host passes"
check "$(HB "$DP --pin buildbox --why 'x'" "${W}the corpus run needs the only Mac with raw/.")" 0 "  a phrase naming no host passes on any --pin the turn ran"
check "$(HB "$DP --pin studio2 --why 'raw'" "${W}the t-runner shutdown needs a buildbox session.")" 1 "  a --pin of another host than the line names does not"
check "$(HB 'grep -rn -- --pin bin/dispatch' "${W}the t-runner shutdown needs a buildbox session.")" 1 "  nor a Bash that only grepped for --pin"
check "$(HB ls "${W}plug the hardware key into buildbox by hand.")" 0 "  a physical step passes"
check "$(HB ls "${W}approve the login on buildbox with your passkey.")" 0 "  the owner's identity passes"
check "$(HB ls "${W}dispatch was refused by the classifier for --pin buildbox, so start it there.")" 0 "  a dispatch refused, said in the line, passes (an unattended run's denied try: no loop)"
check "$(HB ls "${W}this host, terminal-test, needs a reboot first.")" 0 "  this host's own name passes"
check "$(HB ls "${W}read the \`buildbox\` row of dispatch host.")" 0 "  a backticked name passes"
check "$(HB ls "${W}read the \"buildbox drain\" note, then start it.")" 0 "  a quoted name passes"
check "$(HB ls "${W}read the log on claude/buildbox/2026-12-15-x, then start it.")" 0 "  a name inside a branch's path passes"
check "$(HB ls "🛑 SAM, THIS SESSION WAITS TO MOVE TO BUILDBOX — TYPE /MOVE --TO-HOME HERE ONCE IT ANSWERS, OR /MOVE --CANCEL.")" 0 "  /move's own waiting line passes"
check "$(HB "$DP --next" "${W}the next step waits for a run to end: claude/x/y is running on buildbox.")" 0 "  dispatch's own waiting words pass"
check "$(HB ls "${W}answer D1 at the page; the corpus run then goes to buildbox.")" 0 "  a D-item to answer passes"
check "$(HB ls "${W}approve PR #12 — it was built on buildbox.")" 0 "  an approval passes"
check "$(HB ls "${W}the run can't start; it needs buildbox's disk.")" 1 "  apostrophes are no quotes: a name between two still blocks"
check "$(HB ls "${W}the runner's shutdown: dispatch can't queue it, so buildbox's owner must start it.")" 0 "  …and a refusal between two still passes"
check "$(HB ls "${W}the runner was set up by hand on buildbox; start the shutdown there.")" 1 "  \"by hand\" not the owner's blocks"
check "$(HB ls "${W}you set it up by hand on buildbox; finish it there.")" 0 "  …while the owner's own hands pass"
check "$(HB ls "${W}open buildbox's lid so it claims the step.")" 0 "  a lid to open passes (a physical step)"
check "$(HB "$DP --pin buildbox --why x --dry-run" "${W}the t-runner shutdown needs a buildbox session.")" 1 "  a dry run's --pin put nothing: blocks"
check "$(HB "$DP --next --pin buildbox --why x" "${W}the t-runner shutdown needs a buildbox session.")" 1 "  nor does --next's (its road is no queue pin)"
check "$(HB ls "⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — buildbox claims it from the queue once awake.")" 0 "  a ⏳ line passes"
check "$(HB ls "✅ SAM, THIS SESSION IS WAITING FOR NOTHING — done.")" 0 "  a ✅ line passes"
check "$(HB ls "buildbox needs a session."$'\n\n'"${W}answer D2.")" 0 "  a name in prose before a 🛑 line that names none passes"
rm -f "$(cfg_own wharf-runs/ssh)" "$(cfg_own wharf-runs/features)" "$(cfg_own wharf-runs/host)"
check "$(HB ls "${W}the t-runner shutdown needs a buildbox session.")" 0 "  a config naming no fleet passes a host name"

# an opt-in kept in repos.json lives untracked in the primary only (hooks/sync.py overlay_workflow)
OVP="$T/ovp"; git init -q -b main "$OVP" && printf -- '# Test repository\n' > "$OVP/AGENTS.md"
git -C "$OVP" add AGENTS.md && git -C "$OVP" -c user.email=t@t -c user.name=t commit -qm one && git -C "$OVP" worktree add -q "$T/ovp-wt" -b claude/t
mkdir -p "$OVP/.claude" && printf '{"_from": "repos.json", "checkpoint": true}\n' > "$OVP/.claude/workflow.json"
sd_() { python3 - "$B/paste-paths" "$1" <<'EOF'
import sys
from importlib.machinery import SourceFileLoader
print(SourceFileLoader("pp", sys.argv[1]).load_module().seedable(sys.argv[2]))
EOF
}
check "$(sd_ "$T/ovp-wt")" "True" "seedable from a worktree reads the primary's untracked opt-in"
rm "$OVP/.claude/workflow.json"
check "$(sd_ "$T/ovp-wt")" "False" "  and without one, not seedable"

# session-asks R2/B4: a skippered run relays what it would hand Sam; a skipper keeps a listener
af_() {  # af_ <reply> <cwd> [ENV=VAL …]: ask_findings' count; SID=… is this session's id
  python3 - "$B/paste-paths" "$@" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("pp", sys.argv[1]).load_module()
env = dict(a.split("=", 1) for a in sys.argv[4:])
sid = env.pop("SID", "s-1")
bash = env.pop("BASH", "")
print(len(m.ask_findings(sys.argv[2].replace("\\n", "\n"), None, sys.argv[3], env, session=sid, bash=(bash,) if bash else ())))
PY
}
AG="$T/askrepo"; git init -q "$AG"
W='done.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — D1, the cadence'
check "$(af_ "$W" "$AG" CLAUDE_UNATTENDED=dispatch DISPATCH_MANAGER=m1)" 1 "ask: a skippered run's WAITING line naming a D-item is refused once"
check "$(af_ "$W" "$AG" CLAUDE_UNATTENDED=dispatch DISPATCH_SKIPPER=m1)" 1 "  the same under the skipper's new name alone (rename S5: both names read)"
check "$(af_ 'Do this now\n\n```\nssh buildbox-ssh login\n```\n\nthen I go on.' "$AG" CLAUDE_UNATTENDED=dispatch DISPATCH_MANAGER=m1)" 1 "  so is a Do-this-now step (Sam: a login counts too)"
AH="The design is up.\n\n$HL\n\n$IDLE"
check "$(af_ "$AH" "$AG" CLAUDE_UNATTENDED=dispatch DISPATCH_SKIPPER=m1)" 1 "  so is a doc handed under WAITING FOR NOTHING: the relay is said in the one block"
check "$(af_ "$AH" "$AG" CLAUDE_UNATTENDED=dispatch)" 0 "  …not with no skipper to take it"
check "$(af_ "$AH" "$AG" DISPATCH_SKIPPER=m1)" 0 "  …nor in a run someone watches"
check "$(af_ "$AH" "$AG" CLAUDE_UNATTENDED=dispatch DISPATCH_SKIPPER=m1 'BASH=touch .git/claude/finishing')" 0 "  …nor a landing that owes its own line"
check "$(af_ 'It is in [github](https://github.com/o/r) now.\n\n'"$IDLE" "$AG" CLAUDE_UNATTENDED=dispatch DISPATCH_SKIPPER=m1)" 0 "  …nor a plain github link"
sk_() { printf '{"transcript_path":"%s","stop_hook_active":false,"cwd":"%s"}' "$1" "$AG" | env CLAUDE_UNATTENDED=dispatch DISPATCH_SKIPPER=m1 python3 "$B/paste-paths" --stop-hook; }
check "$(sk_ "$T/kh1.jsonl" | grep -c 'goes to the skipper instead')" 1 "  the hook: a skippered hand-over is told to relay"
check "$(sk_ "$T/q1.jsonl" | grep -cF 'a paste asked for with no block in the reply')" 0 "  and a skippered run is never told to repeat a paste block: its ask leaves as a relay"
tr_ "$T/kh1c.jsonl" $'Done.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — run `ssh nas sudo tailscale up` on the NAS.'
check "$(o=$(sk_ "$T/kh1c.jsonl"); printf %s "$o" | grep -c 'goes to the skipper instead'; printf %s "$o" | grep -c "$INL")" "$(printf '1\n0')" "  and an inline command in its WAITING line is not also sent to a Do this now block: the relay carries it"
tr_ "$T/kh1p.jsonl" $'Done.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — run the six commands above, then /finish'
check "$(o=$(sk_ "$T/kh1p.jsonl"); printf %s "$o" | grep -c 'goes to the skipper instead'; printf %s "$o" | grep -cF "$CP")" "$(printf '1\n0')" \
  "  and a pointer on a skippered run's WAITING line relays instead of drawing the pointer finding"
check "$(sk_ "$T/mv2.jsonl" | grep -cF "$MV")" 0 "  and a skippered run is never told to type a chat word in a block: its ask leaves as a relay"
tr_ "$T/kh1d.jsonl" $'Your step: `ssh nas sudo tailscale up` on the NAS.\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — the check.'
check "$(sk_ "$T/kh1d.jsonl" | grep -c "$INL")" 0 "  nor one in a \"your step\" line that draws no ask finding: a skipper's run is never told to hand Sam a Do this now block"
check "$(sh_ "$T/kh1d.jsonl" | grep -c "$INL")" 1 "  while an attended session is"
check "$(sk_ "$T/kh1.jsonl" | grep -c 'a doc (its hand-over line)')" 0 "  …and told one ending, the relay's, not WAITING FOR YOU too"
tf_ "$T/kh11.jsonl" "plain prompt" 'ls' $'The design is up.\n\n'"$HL"$'\n\n'"${IDLE#✅ }"
check "$(sk_ "$T/kh11.jsonl" | grep -c 'goes to the skipper instead')" 1 "  an unmarked idle line relays"
check "$(sk_ "$T/kh11.jsonl" | grep -c 'start it with')" 0 "  …with no word on a mark for a line it replaces"
tf_ "$T/kh12.jsonl" "plain prompt" 'ls' $'⚠ step 4 — the gate.\n\n'"$HL"$'\n\n'"$IDLE"
check "$(sk_ "$T/kh12.jsonl" | grep -c 'stop or closing line asks')" 1 "  a ⚠ stop goes with the doc: the relay names it"
check "$(sk_ "$T/kh10.jsonl" | grep -c 'stop or closing line asks')" 1 "  …and an idle line that asks"
check "$(sk_ "$T/kh1.jsonl" | grep -c 'stop or closing line asks')" 0 "  …a doc alone says the doc"
check "$(sk_ "$T/kh2n.jsonl" | grep -c 'goes to the skipper instead')" 1 "  a WAITING FOR YOU line saying nothing is owed relays when it hands a doc"
check "$(sk_ "$T/kh2s.jsonl" | grep -c 'goes to the skipper instead')" 1 "  …and one saying nothing to do"
check "$(sk_ "$T/kn7.jsonl" | grep -c 'Do this now block or a')" 1 "  no hand-over line: a relay leaves the idle line's own finding as main has it"
tf_ "$T/kh14.jsonl" "plain prompt" 'ls' $'## Do this now\n\n```\nopen https://x\n```\n\n'"${DONE#✅ }"
check "$(sk_ "$T/kh14.jsonl" | grep -c 'start it with')" 1 "  …and a done line's mark finding"
tf_ "$T/kh13.jsonl" "plain prompt" 'ls' $'## Do this now\n\n```\nopen https://x\n```\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — the WAITING FOR NOTHING row\n\nOne more thing.'
check "$(sk_ "$T/kh13.jsonl" | grep -c 'the very last thing said')" 1 "  a relay keeps a not-last WAITING line's finding, whatever the line quotes"
for f in kh10 kh8a kh9; do
  check "$(sk_ "$T/$f.jsonl" | grep -c 'goes to the skipper instead')" 1 "  $f: an idle line with another fault still relays"
  check "$(sk_ "$T/$f.jsonl" | grep -c 'WAITING FOR YOU\|the very last thing said\|Do this now block or a')" 0 "  …and names no other ending"
done
check "$(sk_ "$T/kh8f.jsonl" | grep -c 'goes to the skipper instead')" 0 "  …a landing's turn is not (stop_hook hands ask_findings the turn's Bash)"
check "$(sk_ "$T/kh8e.jsonl" | grep -c 'goes to the skipper instead')" 0 "  …nor an /evacuate's (and its command)"
check "$(af_ 'done.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — log in to gh on buildbox, then dispatch --next' "$AG" CLAUDE_UNATTENDED=dispatch DISPATCH_MANAGER=m1)" 1 "  so is a WAITING line naming a manual step"
check "$(af_ "$W" "$AG" CLAUDE_UNATTENDED=dispatch)" 0 "  a run with no skipper may end on it (R6)"
check "$(af_ "$W" "$AG" DISPATCH_MANAGER=m1)" 0 "  an attended session is untouched"
check "$(af_ 'RELAYED TO coding-7 — D1, the cadence' "$AG" CLAUDE_UNATTENDED=dispatch DISPATCH_MANAGER=m1)" 0 "  the RELAYED line passes"
echo "  finding 7: dispatch's own refusals end a run on the WAITING line, and are not asks"
check "$(af_ 'done.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — the next step waits for a run to end (dispatch --next once one has)' "$AG" CLAUDE_UNATTENDED=dispatch DISPATCH_MANAGER=m1)" 0 "  the run cap's line passes"
check "$(af_ 'done.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — the next step waits for Sam to start it (dispatch --next by hand starts a new chain)' "$AG" CLAUDE_UNATTENDED=dispatch DISPATCH_MANAGER=m1)" 0 "  the chain depth's line passes"
check "$(af_ 'done.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — the primary has no room until its weekly reset, Sun 04:00' "$AG" CLAUDE_UNATTENDED=dispatch DISPATCH_MANAGER=m1)" 0 "  an account with no room passes"
echo "  second review, finding 1: every other WAITING line counts — the default flipped"
for l in "the worktree switch needs your approval" "run the six commands above, then /finish" "pick option A or B" "say go to start the four fixes"; do
  check "$(af_ "done.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — $l" "$AG" CLAUDE_UNATTENDED=dispatch DISPATCH_MANAGER=m1)" 1 "  '$l' is an ask"
done
check "$(af_ 'done.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — nothing to do yet; the reviewers are running' "$AG" CLAUDE_UNATTENDED=dispatch DISPATCH_MANAGER=m1)" 0 "  'nothing to do' is not"
check "$(af_ 'done.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — nothing to do but approve D1' "$AG" CLAUDE_UNATTENDED=dispatch DISPATCH_MANAGER=m1)" 1 "  …unless it names a D-item or a step (the signals beat the exemption)"
check "$(af_ 'done.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — nothing is owed' "$AG" CLAUDE_UNATTENDED=dispatch DISPATCH_MANAGER=m1)" 0 "  'nothing is owed' is not either: the lint sends it to WAITING FOR NOTHING, never to a relay too (landing review, 2026-10-29)"
check "$(af_ 'done.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — the landing; nothing for you to do' "$AG" CLAUDE_UNATTENDED=dispatch DISPATCH_SKIPPER=m1)" 0 "  'nothing for you to do' is not either: one finding, never a relay beside the lint's (landing review, 2026-12-02)"
# …while one the core reads as an ask (a D-item, even in parentheses) relays, and is not also told it asks nothing
# (the finish review, 2026-12-03)
tr_ "$T/kh4d.jsonl" $'done.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — the landing (D2); nothing for you to do'
check "$(o=$(sk_ "$T/kh4d.jsonl"); printf %s "$o" | grep -c 'goes to the skipper instead'; printf %s "$o" | grep -c 'says there is nothing to do')" "$(printf '1\n0')" "  '(D2); nothing for you to do' relays, with no NOTHING_ASKED lint beside it"
check "$(af_ 'done.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — merge the PR; nothing else needed' "$AG" CLAUDE_UNATTENDED=dispatch DISPATCH_MANAGER=m1)" 1 "  …while an ask with a nothing tail still relays"
for l in "nothing pending; merge the PR when you are happy" "nothing required; the PR waits for your merge" "nothing needed; just merge #12"; do
  check "$(af_ "done.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — $l" "$AG" CLAUDE_UNATTENDED=dispatch DISPATCH_MANAGER=m1)" 1 "  '$l' still relays, as on main (finish review, 2026-10-30)"
done
check "$(af_ 'No Do this now block is owed here.\n\n```\nls\n```\n\nRELAYED TO coding-7 — D1, x' "$AG" CLAUDE_UNATTENDED=dispatch DISPATCH_MANAGER=m1)" 0 "  a mention of Do this now in prose is not the heading"
check "$(af_ '## Do this now\n\n```\nopen https://x\n```\n\nRELAYED TO coding-7 — D1, x' "$AG" CLAUDE_UNATTENDED=dispatch DISPATCH_MANAGER=m1)" 1 "  the heading form with a block under it is"
echo "  finding 9: ask.json counts only for this session"
mkdir -p "$AG/.git/claude"; echo '{"verdict": "unreachable", "session": "s-1"}' > "$AG/.git/claude/ask.json"
check "$(af_ "$W" "$AG" CLAUDE_UNATTENDED=dispatch DISPATCH_MANAGER=m1)" 0 "  bin/ask found no road for this session: the WAITING line is the way"
check "$(af_ "$W" "$AG" CLAUDE_UNATTENDED=dispatch DISPATCH_MANAGER=m1 SID=s-2)" 1 "  an earlier run's verdict is stale: refused"
echo '{"verdict": "unreachable"}' > "$AG/.git/claude/ask.json"
check "$(af_ "$W" "$AG" CLAUDE_UNATTENDED=dispatch DISPATCH_MANAGER=m1)" 1 "  a verdict with no session proves nothing"
echo "  stray-manager B1 ii: no DISPATCH_MANAGER, and this Mac runs a standing skipper"
SMD="$T/manager"; SSD="$T/smsess"; mkdir -p "$SMD" "$SSD"
printf '{"session": "sm-1", "name": "skipper · testmac", "pid": %d, "space": "sp-m"}' $$ > "$SMD/testmac.json"
printf '{"pid": %d, "sessionId": "sm-1", "name": "skipper", "updatedAt": 2}' $$ > "$SSD/sm-1.json"
smenv() { ASK_MANAGER_DIR="$SMD" ASK_SESSIONS_DIR="$SSD" PLAN_HOST=testmac "$@"; }
rm "$AG/.git/claude/ask.json"
check "$(ASK_MANAGER_DIR="$T/no-manager" af_ "$W" "$AG" CLAUDE_UNATTENDED=dispatch)" 0 "  no record: the WAITING line passes, as before the seam"
check "$(smenv af_ "$W" "$AG" CLAUDE_UNATTENDED=dispatch)" 1 "  a live record: the run is skippered, its WAITING line refused"
check "$(smenv python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; m=L("pp", sys.argv[1]).load_module(); print("standing one, skipper · testmac)" in m.ask_findings(sys.argv[2], None, sys.argv[3], {"CLAUDE_UNATTENDED": "x"}, session="s-1")[0])' "$B/paste-paths" "$(printf "$W")" "$AG")" \
  "True" "  the finding names the Mac's skipper"
echo '{"verdict": "none", "session": "s-1"}' > "$AG/.git/claude/ask.json"
check "$(smenv af_ "$W" "$AG" CLAUDE_UNATTENDED=dispatch)" 1 "  a 'none' recorded before the skipper ran is void: relay again"
echo '{"verdict": "unreachable", "session": "s-1"}' > "$AG/.git/claude/ask.json"
check "$(smenv af_ "$W" "$AG" CLAUDE_UNATTENDED=dispatch)" 0 "  'unreachable' (every road refused) still lets the WAITING line through"
rm "$AG/.git/claude/ask.json"
echo "  review gate 2026-10-16: the hook resolves as the relay does (asklib.resolve), and autofinish's start is no skipper's"
afw_() {  # afw_ <ENV=VAL …>: the finding's text for the WAITING line, or "none"
  python3 - "$B/paste-paths" "$(printf "$W")" "$AG" "$@" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("pp", sys.argv[1]).load_module()
env = dict(a.split("=", 1) for a in sys.argv[4:])
f = m.ask_findings(sys.argv[2], None, sys.argv[3], env, session=env.pop("SID", "s-1"))
print(f[0] if f else "none")
PY
}
has "$(smenv afw_ CLAUDE_UNATTENDED=dispatch DISPATCH_MANAGER=gone-1)" "a skipper (this Mac's standing one, skipper · testmac)" \
  "  its own skipper ended (no record): relay sends it to the standing one, and the finding names skipper · testmac"
printf '{"pid": %d, "sessionId": "own-1", "name": "coding-1", "updatedAt": 2}' $$ > "$SSD/own-1.json"
has "$(smenv afw_ CLAUDE_UNATTENDED=dispatch DISPATCH_MANAGER=own-1)" "a skipper (DISPATCH_MANAGER)" "  its own skipper live: that one, not the standing one"
rm "$SSD/own-1.json"
echo '{"session": "s-1", "by": "sweep", "started": 1}' > "$AG/.git/claude/autofinish.json"
check "$(smenv af_ "$W" "$AG" CLAUDE_UNATTENDED=dispatch)" 0 "  autofinish's /finish --unattended start (its run record names this session): no skipper's, the WAITING line passes (M1 c, M3)"
check "$(smenv af_ "$W" "$AG" CLAUDE_UNATTENDED=dispatch SID=s-2)" 1 "  another session in that worktree is still the standing skipper's"
rm "$AG/.git/claude/autofinish.json"
check "$(python3 - "$B/paste-paths" "$AG" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("pp", sys.argv[1]).load_module()
called = []
m.standing = lambda env=None: called.append(1)
print(len(m.ask_findings("all done, nothing asked", None, sys.argv[2], {"CLAUDE_UNATTENDED": "x"}, session="s-1")), len(called))
PY
)" "0 0" "  a turn that asks nothing: standing() is never called (no asklib load, no scutil on every Stop)"
sleep 0 & SMDEAD=$!; wait $SMDEAD
printf '{"pid": %d, "sessionId": "sm-1", "name": "skipper", "updatedAt": 2}' $SMDEAD > "$SSD/sm-1.json"
check "$(smenv af_ "$W" "$AG" CLAUDE_UNATTENDED=dispatch)" 0 "  a record whose session has ended: no skipper, as before"
mf_() {  # mf_ <session> <listening> <alive> <listen row> [cwd]: skipper_findings' count over a scratch runs dir
  python3 - "$B/paste-paths" "$1" "$2" "$T/runs" "$3" "$4" "${5:-}" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("pp", sys.argv[1]).load_module()
alive = None if sys.argv[5] == "real" else (lambda st: sys.argv[5] == "yes")
print(len(m.skipper_findings(sys.argv[2], env={"ASK_QUEUE_DIR": sys.argv[4] + "-q"}, runs=sys.argv[4], listening=sys.argv[3] == "yes",
                             cwd=sys.argv[7], alive=alive, listen_row=sys.argv[6])))
PY
}
mkdir -p "$T/runs"
echo '{"manager": "mgr-1", "topic": "demo", "plan_space": "sp-1"}' > "$T/runs/a.json"
echo '{"manager": "mgr-1", "topic": "old", "plan_space": "sp-1", "ended": 1}' > "$T/runs/b.json"
echo '{"manager": "mgr-3", "topic": "nopage"}' > "$T/runs/c.json"
check "$(python3 - "$B/paste-paths" "$T/runs" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("pp", sys.argv[1]).load_module()
f = m.skipper_findings("hook-2", env={"ASK_QUEUE_DIR": sys.argv[2] + "-q2", "CLAUDE_CODE_SESSION_ID": "mgr-1"}, runs=sys.argv[2],
                       listening=False, alive=lambda st: True, listen_row="talk")
print(len(f), "--session mgr-1\x60" in f[0] if f else "-", "hook-2" in f[0] if f else "-", "--replays" not in f[0] if f else "-")
PY
)" "1 True False True" "skipper, review gate 2026-10-16: the hook's id differs (after /clear): the run is found by CLAUDE_CODE_SESSION_ID, and listen is told that id, the one it accepts; no --replays, so it takes ask's default (replays never end it: listen-replay-wake)"
check "$(mf_ mgr-1 no yes talk)" 1 "skipper: a live run with a plan page and no listener — start one"
check "$(mf_ mgr-1 yes yes talk)" 0 "  a listener runs: nothing"
check "$(mf_ mgr-2 no yes talk)" 0 "  a session that manages nothing: nothing"
check "$(python3 - "$B/paste-paths" "$T/runs-empty" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("pp", sys.argv[1]).load_module()
far = [{"manager": "mgr-9", "topic": "build", "host": "buildbox"}, {"manager": "other", "topic": "x", "host": "buildbox"}]
f = m.skipper_findings("mgr-9", env={"ASK_QUEUE_DIR": sys.argv[2] + "-q"}, runs=sys.argv[2], listening=False,
                       alive=lambda st: True, listen_row="talk", peer_runs=far)
g = m.skipper_findings("mgr-8", env={"ASK_QUEUE_DIR": sys.argv[2] + "-q"}, runs=sys.argv[2], listening=False,
                       alive=lambda st: True, listen_row="talk", peer_runs=far)
print(len(f), "(build)" in f[0] if f else "-", len(g))
PY
)" "1 True 0" "  peer-manager-relay: a live run on a peer (asklib.peer_runs) is told to listen too; another skipper's is not"
echo "  finding 8: only runs that can use a listener, once a session"
check "$(mf_ mgr-3 no yes talk)" 0 "  a run with no plan_space (no Talk address): nothing"
check "$(mf_ mgr-1 no yes none)" 0 "  ask.listen is not talk: nothing"
check "$(mf_ mgr-1 no no talk)" 0 "  the run's claude is gone: nothing"
SKR="$T/skrepo"; git init -q "$SKR"
check "$(mf_ mgr-1 no yes talk "$SKR")" 1 "  the first turn is told"
check "$(mf_ mgr-1 no yes talk "$SKR")" 0 "  the second is not (a marker in the git dir)"
check "$(mf_ mgr-1 yes yes talk "$SKR")" 0 "  second review, finding 4: a listener runs — the marker clears"
check "$(mf_ mgr-1 no yes talk "$SKR")" 1 "  it exited on a wake and none restarted: told once more"
check "$(mf_ mgr-1 no yes talk "$SKR")" 0 "  and only once"
check "$(mf_ mgr-1 no yes talk)" 1 "  no git dir (the listener above cleared its marker): told once"
check "$(ls "$T/runs-q" 2>/dev/null | grep -c '^listen-nagged.mgr-1$')" 1 "  …the marker under the queue dir"
check "$(mf_ mgr-1 no yes talk)" 0 "  …so a cwd-less turn is not told every time"
sleep 30 & LP=$!
printf '{"manager": "mgr-4", "topic": "real", "plan_space": "sp-1", "pid": %d, "proc_start": "%s"}' "$LP" "$(TZ=UTC LC_ALL=C ps -o lstart= -p "$LP" | xargs)" > "$T/runs/d.json"
check "$(mf_ mgr-4 no real talk)" 1 "  dispatch-rc's same(): a running pid with its start time is alive"
printf '{"manager": "mgr-5", "topic": "reused", "plan_space": "sp-1", "pid": %d, "proc_start": "Thu Jan  1 00:00:00 2026"}' "$LP" > "$T/runs/e.json"
check "$(mf_ mgr-5 no real talk)" 0 "  the same pid with another start time is not"
kill "$LP" 2>/dev/null; wait "$LP" 2>/dev/null

# regatta-modules G9, G24: helm (asklib, surfaces, bin/ask) and wharf-runs (dispatch-rc) absent —
# run from a scratch tree of the core and keel alone, since
# wharf-runs lives in this repo since B7 (the AGENTS.md trap: a peer that moves in is found by
# tool()'s modules/*/ search). The hand-over finding still blocks, the skipper reminder and the
# standing-skipper test are skipped, never a traceback.
NP="KEEL_NO_PEERS=1"   # no variable the code reads: the scratch tree hides the peers
G24="$T/g24tree"; mkdir -p "$G24/.claude-plugin" "$G24/modules"; : > "$G24/.claude-plugin/marketplace.json"
cp -R "$B/../../regatta" "$G24/modules/regatta"; cp -R "$B/.." "$G24/modules/keel"
check "$(printf '{"transcript_path":"%s","stop_hook_active":false,"cwd":"%s"}' "$T/b7.jsonl" "$R" | env "$NP" python3 "$G24/modules/keel/bin/paste-paths" --stop-hook | grep -c 'hand-over line is not right')" 1 "G9: peers absent — the hand-over finding still blocks"
G24K="$T/g24keel"; mkdir -p "$G24K/.claude-plugin" "$G24K/modules"; : > "$G24K/.claude-plugin/marketplace.json"
cp -R "$B/../../regatta" "$G24K/modules/regatta"; cp -R "$B/.." "$G24K/modules/keel"; rm "$G24K/modules/keel/bin/keel"
check "$(printf '{"transcript_path":"%s","stop_hook_active":false,"cwd":"%s"}' "$T/kh1.jsonl" "$R" | python3 "$G24K/modules/keel/bin/paste-paths" --stop-hook 2>/dev/null | wc -c | tr -d ' ')" 0 "a bin/keel that will not load blocks no WAITING FOR NOTHING line on a doubt"
check "$(printf '{"transcript_path":"%s","stop_hook_active":false,"cwd":"%s"}' "$T/kh1.jsonl" "$R" | python3 "$G24K/modules/keel/bin/paste-paths" --stop-hook 2>&1 >/dev/null | grep -c 'hand-over line: bin/keel')" 1 "  …and says so on stderr"
check "$(env "$NP" python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; m = L("pp", sys.argv[1]).load_module(); print(m._asklib(), m._rc(), m.standing({"DISPATCH_MANAGER": "m"}), m.skipper_findings("s", env={}, runs=sys.argv[2]))' "$G24/modules/keel/bin/paste-paths" "$T/runs" 2>&1)" "None None None []" "G24: no asklib, no dispatch-rc, no surfaces — None, and no skipper reminder"
check "$(python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; m = L("pp", sys.argv[1]).load_module(); print(m._asklib() is not None, m._rc() is not None, m._ask_cmd().endswith("/bin/ask"))' "$B/paste-paths")" "True True True" "  with them: each found through the core's tool()"

echo "stop-gate: skipper wording and shown-correction logging (stop-gate-redo S1)"
tg_() {  # tg_ <file> <assistant text> [<tool uses as JSON>]: a prompt, optional tool calls, then the reply
  python3 - "$1" "$2" "${3:-[]}" <<'PY2'
import json, sys
f, text, uses = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
rows = [{"type": "user", "message": {"content": "do the thing"}}]
for i, (name, inp) in enumerate(uses):
    rows += [{"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "u%d" % i, "name": name, "input": inp}]}},
             {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "u%d" % i}]}}]
rows.append({"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}})
open(f, "w").write("\n".join(json.dumps(r) for r in rows) + "\n")
PY2
}
GW="$T/gwf"; mkdir -p "$GW/.claude"; git -C "$GW" init -q; echo '{"checkpoint": true}' > "$GW/.claude/workflow.json"
sg_() { printf '{"transcript_path":"%s","stop_hook_active":%s,"cwd":"%s","session_id":"gate-sess-1"}' "$1" "${2:-false}" "${GCWD:-$GW}" | python3 "$B/paste-paths" --stop-hook; }
gm() { tg_ "$T/g.jsonl" "$1"$'\n\n✅ SAM, THIS SESSION IS WAITING FOR NOTHING — answered above'; sg_ "$T/g.jsonl" | grep -c 'say skipper'; }
check "$(gm 'The manager session relays the ask.')" 1 "manager: the old word in prose is refused"
check "$(gm 'It asks the manager first.')" 1 "  the manager"
check "$(gm 'The field is `manager_host`, and `the manager` in a code span passes.')" 0 "  a code span passes"
check "$(gm $'```\nthe manager session\n```\nA fence passes too.')" 0 "  a fence passes"
check "$(gm 'Homebrew is the package manager here.')" 0 "  the package manager is not the role"
check "$(GCWD="$T" gm 'The approval goes to the manager before HR sees it.')" 0 "  outside a workflow repo the word is plain English"
check "$(gm 'The password manager session timed out.')" 0 "  a password manager session is not the role"
check "$(gm 'The manager sessions relay each ask.')" 1 "  the manager sessions is refused"
check "$(gm 'Ask manager session first.')" 0 "  bare manager session without the article passes"
cat > "$T/br1.py" <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("pp", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(m)
print([k for k, _w, _f in m.gate_findings("how the manager session relays asks\n\nDone.", "Done.", cwd=sys.argv[2])],
      [k for k, _w, _f in m.gate_findings("how the manager session relays asks", None, cwd=sys.argv[2])])
PY
check "$(python3 "$T/br1.py" "$B/paste-paths" "$GW")" "[] ['manager']" "  manager reads the last message only (br1 pair)"
tg_ "$T/grel.jsonl" $'The manager session holds the ask.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — D1, the cadence'
GR=$(printf '{"transcript_path":"%s","stop_hook_active":false,"cwd":"%s","session_id":"gate-rel"}' "$T/grel.jsonl" "$GW" | env CLAUDE_UNATTENDED=dispatch DISPATCH_SKIPPER=m1 python3 "$B/paste-paths" --stop-hook)
check "$(printf '%s' "$GR" | python3 -c 'import json,sys; r=json.loads(sys.stdin.read())["reason"]; print(r.index("goes to the skipper instead") < r.index("say skipper"), any(x in r for x in ("hands Sam a", "land this work", "--force", "helm mode", "dispatch host")))')" \
  "True False" "  skipper relay beside the word: relay stays first, say skipper appended, no new execution advice"
tg_ "$T/gcmd.jsonl" $'**Do this now**\n\n```bash\n/srv/sam/projects/regatta/modules/wharf-runs/bin/dispatch claude/x/2026-12-22-a --next --force\n```\n\nAsk the manager first; see PR #2.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — run the dispatch line above to force-start it.'
GC=$(sg_ "$T/gcmd.jsonl")
check "$(printf '%s' "$GC" | python3 -c 'import json,sys; r=json.loads(sys.stdin.read())["reason"]; print("PR #2" in r and "say skipper" in r and r.index("PR #2") < r.index("say skipper"), any(x in r for x in ("hands Sam a", "land this work", "autofinish-run", "helm mode", "dispatch host", "WAITING FOR SOMETHING")))')" \
  "True False" "  person-only command beside the word: old findings kept first, say skipper appended, no execution advice"
rm -f "$T/attention"/*.jsonl
tg_ "$T/glog.jsonl" $'The manager session waits for the manager.\n\n✅ SAM, THIS SESSION IS WAITING FOR NOTHING — answered above'
KEEL_PASTE_PROBE_SCALE=20 sg_ "$T/glog.jsonl" > /dev/null
check "$(cat "$T/attention"/*.jsonl 2>/dev/null | python3 -c 'import json,sys; print([(r["event"], r["type"], r["tool"], r["detail"], r["session"], r["cwd"]) for r in map(json.loads, sys.stdin)])')" \
  "[('StopGate', 'manager', '', '', 'gate-ses', '$GW')]" "R6: live shown finding logged once per kind with empty detail"
rm -f "$T/attention"/*.jsonl
tg_ "$T/gpass.jsonl" $'The skipper waits.\n\n✅ SAM, THIS SESSION IS WAITING FOR NOTHING — answered above'
KEEL_PASTE_PROBE_SCALE=20 sg_ "$T/gpass.jsonl" > /dev/null
KEEL_PASTE_PROBE_SCALE=20 sg_ "$T/glog.jsonl" true > /dev/null
printf '%s\n' 'The manager session waits.' '' '✅ SAM, THIS SESSION IS WAITING FOR NOTHING — answered above' > "$T/gdraft.md"
KEEL_PASTE_PROBE_SCALE=20 python3 "$B/paste-paths" --check-reply "$T/gdraft.md" --transcript-path "$T/gpass.jsonl" --cwd "$GW" --session-id gate-sess-1 > "$T/gdraft.out"; drc=$?
check "$drc $(grep -c 'say skipper' "$T/gdraft.out") $(cat "$T/attention"/*.jsonl 2>/dev/null | wc -l | tr -d ' ')" \
  "3 1 0" "  preflight exits 3 with say skipper; pass, correction and draft log nothing"
tg_ "$T/ghid.jsonl" $'```bash\nsh scripts/x.sh\n```\n\nFollow-ups:\n- later item\n\nSee PR #2 and [#3](https://github.com/o/r/pull/3) and [f](vscode://file/tmp/a). Ask the manager first.\n\nSAM, THIS SESSION IS WAITING FOR NOTHING — answered above\n\nOne more line.'
GH=$(KEEL_PASTE_PROBE_SCALE=20 sg_ "$T/ghid.jsonl")
check "$(printf '%s' "$GH" | grep -c 'say skipper') $(cat "$T/attention"/*.jsonl 2>/dev/null | wc -l | tr -d ' ')" \
  "0 0" "  a finding past found[:6] is hidden and not logged"
rm -f "$T/attention"/*.jsonl
GM_OUT=$(printf '{"transcript_path":"%s","stop_hook_active":false,"cwd":"%s","session_id":"gate-miss"}' "$T/glog.jsonl" "$GW" | env "$NP" CLAUDE_CONFIG_DIR="$T/no-plugins" KEEL_PASTE_PROBE_SCALE=20 python3 "$G24/modules/keel/bin/paste-paths" --stop-hook)
check "$(printf '%s' "$GM_OUT" | grep -c 'say skipper') $(cat "$T/attention"/*.jsonl 2>/dev/null | wc -l | tr -d ' ')" \
  "1 0" "  missing plumb peer: live verdict still blocks, nothing logged"
mkdir -p "$G24/modules/plumb/hooks"
printf 'raise RuntimeError("broken peer")\n' > "$G24/modules/plumb/hooks/attention.py"
GB_OUT=$(printf '{"transcript_path":"%s","stop_hook_active":false,"cwd":"%s","session_id":"gate-brk"}' "$T/glog.jsonl" "$GW" | env "$NP" CLAUDE_CONFIG_DIR="$T/no-plugins" KEEL_PASTE_PROBE_SCALE=20 python3 "$G24/modules/keel/bin/paste-paths" --stop-hook)
check "$(printf '%s' "$GB_OUT" | grep -c 'say skipper') $(cat "$T/attention"/*.jsonl 2>/dev/null | wc -l | tr -d ' ')" \
  "1 0" "  broken plumb peer: live verdict still blocks, nothing logged"
printf 'import time\ndef record(*a, **k):\n    time.sleep(8)\n' > "$G24/modules/plumb/hooks/attention.py"
GS_OUT=$(env -u KEEL_PASTE_PROBE_SCALE CLAUDE_CONFIG_DIR="$T/no-plugins" python3 - "$G24/modules/keel/bin/paste-paths" "$T/glog.jsonl" "$GW" <<'PY3'
import json, subprocess, sys, time
t0 = time.monotonic()
payload = json.dumps({"transcript_path": sys.argv[2], "stop_hook_active": False, "cwd": sys.argv[3], "session_id": "gate-stl"})
r = subprocess.run([sys.executable, sys.argv[1], "--stop-hook"], input=payload, capture_output=True, text=True, timeout=10)
print(r.returncode, "say skipper" in r.stdout, time.monotonic() - t0 < 5.0)
PY3
)
check "$GS_OUT $(cat "$T/attention"/*.jsonl 2>/dev/null | wc -l | tr -d ' ')" \
  "0 True True 0" "  stalled plumb peer (no probe scale): live verdict still blocks within the deadline"
rm -rf "$G24/modules/plumb"

echo "stop-gate: carry deliverables into the final reply (stop-gate-redo S2)"
mkdir -p "$T/gr/docs/handoff"; git -C "$T/gr" init -q
echo '# x' > "$T/gr/docs/plan-2026-11-10.md"; echo '# b' > "$T/gr/docs/handoff/2026-11-10-b.md"
WD="[[\"Write\", {\"file_path\": \"$T/gr/docs/plan-2026-11-10.md\", \"content\": \"# x\"}]]"
END=$'\n\n✅ SAM, THIS SESSION IS WAITING FOR NOTHING — the plan is written'
tg_ "$T/g.jsonl" "Wrote the plan.$END" "$WD"
check "$(sg_ "$T/g.jsonl" | grep -c 'does not link what this turn handed over (doc .*plan-2026-11-10.md)')" 1 "deliverable: written doc unlinked at the end is refused, named"
check "$(GCWD="$T" sg_ "$T/g.jsonl" | grep -c 'handed over (doc .*plan-2026-11-10.md)')" 1 "  works across repos outside a workflow checkout"
tg_ "$T/g.jsonl" "Wrote [plan-2026-11-10.md]($T/gr/docs/plan-2026-11-10.md#L1).$END" "$WD"
check "$(sg_ "$T/g.jsonl" | grep -c 'handed over')" 0 "  linked with #L1: passes"
check "$(sg_ "$T/g.jsonl")" "" "  the form the finding advises draws no finding at all beside WAITING FOR NOTHING"
tg_ "$T/g.jsonl" "Wrote [plan-2026-11-10.md]($T/gr/docs/plan-2026-11-10.md:1).$END" "$WD"
check "$(sg_ "$T/g.jsonl" | grep -c 'handed over')" 0 "  linked with :1 suffix: passes"
tg_ "$T/g.jsonl" "Wrote \`[plan-2026-11-10.md]($T/gr/docs/plan-2026-11-10.md#L1)\`.$END" "$WD"
check "$(sg_ "$T/g.jsonl" | grep -c 'handed over')" 1 "  link inside a code span is refused"
tg_ "$T/g.jsonl" $'```\n[plan-2026-11-10.md]('"$T/gr/docs/plan-2026-11-10.md#L1"$')\n```'"$END" "$WD"
check "$(sg_ "$T/g.jsonl" | grep -c 'handed over')" 1 "  link inside a fenced block is refused"
tg_ "$T/g.jsonl" "Wrote [x]($T/gr/docs/myplan-2026-11-10.md#L1).$END" "$WD"
check "$(sg_ "$T/g.jsonl" | grep -c 'handed over')" 1 "  suffix-only filename match is refused"
tg_ "$T/g.jsonl" "Probed.$END" '[["Bash", {"command": "python3 /srv/sam/projects/regatta/modules/keel/bin/keel line \"$T/x.md\""}], ["Bash", {"command": "'"python3 /srv/sam/projects/regatta/modules/keel/bin/keel line $T/gr/docs/gone-2026-11-10.md"'"}]]'
check "$(sg_ "$T/g.jsonl" | grep -c 'handed over')" 0 "  keel line on a \$VAR or deleted .md owes no link"
tg_ "$T/g.jsonl" "Searched.$END" '[["Bash", {"command": "grep -n '"'"'keel line docs/a.md'"'"' notes.txt"}]]'
check "$(sg_ "$T/g.jsonl" | grep -c 'handed over')" 0 "  keel line mentioned in grep prints nothing"
tg_ "$T/g.jsonl" "Seeded.$END" "[[\"Write\", {\"file_path\": \"$T/gr/docs/handoff/2026-11-10-b.md\"}], [\"Write\", {\"file_path\": \"$T/gr/notes.md\"}]]"
check "$(sg_ "$T/g.jsonl" | grep -c 'handed over')" 0 "  handoff brief and .md outside docs/ are no deliverable"
tg_ "$T/g.jsonl" "Sent the chart.$END" '[["SendUserFile", {"files": ["/srv/sam/out/chart.png"], "display": "render", "status": "normal"}]]'
check "$(sg_ "$T/g.jsonl" | grep -c 'handed over (sent /srv/sam/out/chart.png)')" 1 "  sent file unnamed at the end is refused"
tg_ "$T/g.jsonl" "Sent chart.png to the panel.$END" '[["SendUserFile", {"files": ["/srv/sam/out/chart.png"], "display": "render", "status": "normal"}]]'
check "$(sg_ "$T/g.jsonl" | grep -c 'handed over')" 0 "  sent file named: passes"
tg_ "$T/g.jsonl" "Sent a.png.$END" '[["SendUserFile", {"files": ["/srv/sam/out/a.png", "/srv/sam/out/b.png"]}]]'
check "$(sg_ "$T/g.jsonl" | grep -c 'handed over (sent /srv/sam/out/b.png)')" 1 "  two sent files: naming one still refuses the other"
tg_ "$T/g.jsonl" "The doc is ready.$END" "[[\"Bash\", {\"command\": \"python3 /srv/sam/projects/regatta/modules/keel/bin/keel line $T/gr/docs/plan-2026-11-10.md\"}]]"
check "$(sg_ "$T/g.jsonl" | grep -c 'handed over (keel line ')" 1 "  keel line printed and unlinked is refused"
python3 - "$T/gb.jsonl" "$T/gr/docs/plan-2026-11-10.md" <<'PY3'
import json, sys
f, doc = sys.argv[1], sys.argv[2]
rows = [{"type": "user", "message": {"content": "go"}},
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "1", "name": "Write", "input": {"file_path": doc}}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "1"}]}},
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "2", "name": "Agent", "input": {"run_in_background": True}}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "2"}]}},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "The reviewer runs in the background; waiting for it."}]}}]
open(f, "w").write("\n".join(json.dumps(r) for r in rows) + "\n")
rows += [{"type": "user", "origin": {"kind": "task-notification"}, "message": {"content": "<task-notification>done</task-notification>"}},
         {"type": "assistant", "message": {"content": [{"type": "text", "text": "Review clean.\n\n\u2705 SAM, THIS SESSION IS WAITING FOR NOTHING \u2014 the plan is written"}]}}]
open(f + ".2", "w").write("\n".join(json.dumps(r) for r in rows) + "\n")
ended = rows[:3] + [
    {"type": "assistant", "message": {"content": [{"type": "text", "text": "Wrote [plan-2026-11-10.md](" + doc + "#L1).\n\n\u2705 SAM, THIS SESSION IS WAITING FOR NOTHING \u2014 done"}]}},
    {"type": "user", "origin": {"kind": "task-notification"}, "message": {"content": "<task-notification>later</task-notification>"}},
    {"type": "assistant", "message": {"content": [{"type": "text", "text": "Follow-up clean.\n\n\u2705 SAM, THIS SESSION IS WAITING FOR NOTHING \u2014 done"}]}}]
open(f + ".ended", "w").write("\n".join(json.dumps(r) for r in ended) + "\n")
PY3
check "$(sg_ "$T/gb.jsonl" | grep -c 'handed over') $(sg_ "$T/gb.jsonl.2" | grep -c 'handed over') $(sg_ "$T/gb.jsonl.ended" | grep -c 'handed over')" \
  "0 1 0" "  background wait defers link; wake after wait owes it; wake after completed stop forgets it"
cat > "$T/deliv.py" <<'PY'
import importlib.machinery, importlib.util, os, sys
ld = importlib.machinery.SourceFileLoader("pp", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(m)
gw, gr, t = sys.argv[2], sys.argv[3], sys.argv[4]
doc = os.path.join(gr, "docs", "plan-2026-11-10.md")
print(m.keel_line_docs("cd /srv/c\nkeel line docs/a.md"),
      m.keel_line_docs("(cd /tmp && ls); keel line docs/a.md"),
      m.keel_line_docs("cd /srv/c; cd -; keel line docs/a.md"),
      m.keel_line_docs("keel line \\\n docs/a.md"),
      m.keel_line_docs("cd /srv/c && keel line docs/a-2026-11-20.md"),
      m.keel_line_docs("cat > /srv/n.md <<EOF\nline 3: the keel of the boat\nEOF"),
      m.keel_line_docs("git commit -q -F - <<\\EOF\nkeel line docs/plan.md now prints the anchor\nEOF"),
      m.keel_line_docs("cd /r && git commit -q -m \"$(cat <<'EOF'\nkeel line docs/plan.md now prints the anchor\nEOF\n)\""),
      m.keel_line_docs("git commit -F - <<-EOF2\n\tkeel line docs/plan.md\n\tEOF2\nkeel line docs/b.md"))
for d in (os.path.join(t, "scr", "docs"), os.path.join(gw, "docs"), os.path.join(gw, "sub", "docs")):
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "a.md"), "w").write("x\n")
esc = os.path.join(gw, "docs", "esc.md")
if not os.path.lexists(esc):
    os.symlink(os.path.join(t, "scr", "docs", "a.md"), esc)
gone = os.path.join(gw, "docs", "gone.md")
open(gone, "w").write("x\n"); os.remove(gone)
print([bool(m.deliverable_findings("Done.", [("Write", {"file_path": p})], cwd=gw, root=gw))
       for p in (os.path.join(t, "scr", "docs", "a.md"), os.path.join(gw, "docs", "a.md"),
                 os.path.join(gw, "sub", "docs", "a.md"), esc, gone)])
os.remove(os.path.join(gw, "docs", "a.md")); os.remove(esc)
dup = m.deliverable_findings("Done.", [("Write", {"file_path": doc}), ("Write", {"file_path": doc}),
                                       ("SendUserFile", {"file_path": "/srv/sam/out/c.png"}),
                                       ("SendUserFile", {"files": ["/srv/sam/out/c.png"]})], cwd=gw, root=gw)
fail_rows = [
    {"type": "user", "message": {"content": "go"}},
    {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "u1", "name": "Write", "input": {"file_path": doc}},
                                                  {"type": "tool_use", "id": "u2", "name": "SendUserFile", "input": {"path": "/srv/sam/out/ok.png"}}]}},
    {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "u1", "is_error": True},
                                             {"type": "tool_result", "tool_use_id": "u2", "is_error": False}]}},
    {"type": "user", "isMeta": True, "message": {"content": "hook note"}},
]
print(dup[0][1], dup[0][2].count("plan-2026-11-10.md"), dup[0][2].count("c.png"),
      [n for n, _ in m.turn_tool_uses(fail_rows)],
      m.gate_findings("Done.", None, cwd=gw, root=gw, entries=fail_rows))
five = m.deliverable_findings("Done.", [("SendUserFile", {"files": [f"/srv/sam/out/f{i}.png" for i in range(5)]})], cwd=gw, root=gw)
dec = m.deliverable_findings("See [p](/srv/sam/out/my%20chart.png?raw=1#top) and [q](/srv/sam/out/a.png:12:4).",
                             [("SendUserFile", {"files": ["/srv/sam/out/my chart.png", "/srv/sam/out/a.png"]})], cwd=gw, root=gw)
print(five[0][1], "f3.png" in five[0][2], "f4.png" in five[0][2], dec)
print(m.keel_line_docs("msg=$(cat <<\\EOF\nkeel line docs/plan.md\nEOF\n)"),
      m.keel_line_docs("msg=$(cat <<-\\EOF\n\tkeel line docs/plan.md\n\tEOF\n)"),
      m.keel_line_docs("git commit -m \"$(cat <<\\EOF\nFix \" quote\nkeel line docs/plan.md\nEOF\n)\""),
      m.keel_line_docs("msg=$(cat <<-\\EOF\n\tkeel line docs/plan.md\n\tEOF\n)\nkeel line docs/b.md"))
idle = "\u2705 SAM, THIS SESSION IS WAITING FOR NOTHING \u2014 done"
w_call = [{"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "w1", "name": "Write", "input": {"file_path": doc}}]}},
          {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "w1"}]}}]
wake = {"type": "user", "origin": {"kind": "task-notification"}, "message": {"content": "<task-notification>ok</task-notification>"}}
t1_mid = [{"type": "user", "message": {"content": "go"}}] + w_call + [wake]
t2_mid = [{"type": "user", "message": {"content": "t1"}},
          {"type": "assistant", "message": {"content": [{"type": "text", "text": idle}]}},
          {"type": "user", "message": {"content": "t2"}}] + w_call + [wake]
w2_mid = [{"type": "user", "message": {"content": "t1"}},
          {"type": "assistant", "message": {"content": [{"type": "text", "text": idle}]}},
          wake] + w_call + [wake]
after_stop = ([{"type": "user", "message": {"content": "go"}}] + w_call
              + [{"type": "assistant", "message": {"content": [{"type": "text", "text": idle + "\n\nStill waiting for the background check."}]}},
                 wake])
mid_prose = [{"type": "user", "message": {"content": "go"}},
             {"type": "assistant", "message": {"content": [
                 {"type": "text", "text": "Will close with:\n" + idle + "\nFirst writing the doc."},
                 {"type": "tool_use", "id": "w1", "name": "Write", "input": {"file_path": doc}}]}},
             {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "w1"}]}},
             wake]
mid_sep = ([{"type": "user", "message": {"content": "go"}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "Will close with:\n" + idle + "\nFirst writing the doc."}]}}]
           + w_call + [wake])
mid_nres = [{"type": "user", "message": {"content": "go"}},
            {"type": "assistant", "message": {"content": [
                {"type": "text", "text": idle},
                {"type": "tool_use", "id": "w1", "name": "Write", "input": {"file_path": doc}}]}},
            wake]
stop_fb = {"type": "user", "isMeta": True, "message": {"content": "Stop hook feedback: hands no doc"}}
stop_blk = ([{"type": "user", "message": {"content": "go"}},
             {"type": "assistant", "message": {"content": [{"type": "text", "text": "Done.\n\n" + idle}]}},
             stop_fb] + w_call + [wake])
stop_blk_only = ([{"type": "user", "message": {"content": "go"}}] + w_call
                 + [{"type": "assistant", "message": {"content": [{"type": "text", "text": "Done.\n\n" + idle}]}},
                    stop_fb, wake])
two_wakes = ([{"type": "user", "message": {"content": "go"}}] + w_call
             + [{"type": "assistant", "message": {"content": [{"type": "text", "text": idle}]}},
                wake, wake])
print([bool(m.gate_findings("Done.\n\n" + idle, "Done.\n\n" + idle, cwd=gw, root=gw, entries=r))
       for r in (t1_mid, t2_mid, w2_mid, after_stop, mid_prose, mid_sep, mid_nres, stop_blk, stop_blk_only, two_wakes)])
say = lambda t: [{"type": "assistant", "message": {"content": [{"type": "text", "text": t}]}}]
go = [{"type": "user", "message": {"content": "go"}}]
bg = [{"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "b1", "name": "Bash", "input": {"command": "x", "run_in_background": True}}]}},
      {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "b1"}]}}]
summ = [{"type": "user", "isCompactSummary": True, "message": {"content": "This session is being continued."}}]
def ends(rows, last):
    return bool(m.gate_findings(last, last, cwd=gw, root=gw, entries=rows + say(last), background=m.turn_facts(rows + say(last))[3]))
waits = "The checks are still running in the background."
print(ends(go + bg + w_call + say("Wrote it. It covers both cases.") + [wake], "The server exited."),
      ends(go + bg + w_call + say(waits) + [wake], "The server exited."),
      ends(go + w_call + summ, "Done.\n\n" + idle), ends(go + bg + w_call + summ, waits))
old_cwd = os.getcwd()
try:
    rel = [("Write", {"file_path": "docs/plan-2026-11-10.md"})]
    os.chdir(t)
    r_cwd = m.turn_deliverables(rel, cwd=gr, root=gr)
    r_root = m.turn_deliverables(rel, cwd="", root=gr)
    r_sub = m.turn_deliverables(rel, cwd=os.path.join(gr, "docs"), root=gr)
    os.chdir(gr)
    r_other = m.turn_deliverables(rel, cwd=t, root=t)
finally:
    os.chdir(old_cwd)
print(r_cwd, r_root, r_sub, r_other)
PY
check "$(python3 "$T/deliv.py" "$B/paste-paths" "$GW" "$T/gr" "$T")" "['docs/a.md'] ['docs/a.md'] ['docs/a.md'] ['docs/a.md'] ['docs/a-2026-11-20.md'] [] [] [] ['docs/b.md']
[False, True, False, False, False]
doc 1 1 ['SendUserFile'] []
sent True False []
[] [] [] ['docs/b.md']
[True, True, True, False, True, True, True, True, True, False]
False True True False
[('doc', 'docs/plan-2026-11-10.md')] [('doc', 'docs/plan-2026-11-10.md')] [] []" \
  "  shell/heredoc rows, escaped sub-heredoc, mid-turn/after wakes, rel Write cwd/root, br9, dedup, cap, URL decode, failed call, no fallback, plain stop + wake, compaction"
python3 - "$T/gm1.jsonl" "$T/gm2.jsonl" "$T/gm2.md" "$T/gr/docs/plan-2026-11-10.md" <<'PY3'
import json, sys
f1, f2, draft, doc = sys.argv[1:5]
idle = "\u2705 SAM, THIS SESSION IS WAITING FOR NOTHING \u2014 done"
wake = {"type": "user", "origin": {"kind": "task-notification"}, "message": {"content": "<task-notification>ok</task-notification>"}}
r1 = [{"type": "user", "message": {"content": "go"}},
      {"type": "assistant", "message": {"content": [
          {"type": "text", "text": "Will close with:\n" + idle + "\nFirst writing the doc."},
          {"type": "tool_use", "id": "w1", "name": "Write", "input": {"file_path": doc}}]}},
      {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "w1"}]}},
      wake,
      {"type": "assistant", "message": {"content": [{"type": "text", "text": "All done.\n\n" + idle}]}}]
r2 = [{"type": "user", "message": {"content": "go"}},
      {"type": "assistant", "message": {"content": [{"type": "text", "text": "Done.\n\n" + idle}]}},
      {"type": "user", "isMeta": True, "message": {"content": "Stop hook feedback: hands no doc"}},
      {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "w1", "name": "Write", "input": {"file_path": doc}}]}},
      {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "w1"}]}},
      wake]
open(f1, "w").write("\n".join(json.dumps(r) for r in r1) + "\n")
open(f2, "w").write("\n".join(json.dumps(r) for r in r2) + "\n")
open(draft, "w").write("All done.\n\n" + idle + "\n")
PY3
GM1=$(sg_ "$T/gm1.jsonl")
gm2_rc=0
python3 "$B/paste-paths" --check-reply "$T/gm2.md" --transcript-path "$T/gm2.jsonl" --cwd "$GW" --session-id gate-m2 > "$T/gm2.out" || gm2_rc=$?
check "$(printf '%s' "$GM1" | grep -c 'handed over') $gm2_rc $(grep -c 'handed over' "$T/gm2.out")" \
  "1 3 1" "  mid-turn closing prose + Write + wake (--stop-hook) and Stop-hook feedback + Write + wake (--check-reply) retain deliverables"
tg_ "$T/gstale.jsonl" "Wrote [plan-2026-11-10.md]($T/gr/docs/plan-2026-11-10.md#L1).$END" "$WD"
ST1=$(printf '{"transcript_path":"%s","last_assistant_message":"All done.\\n\\n✅ SAM, THIS SESSION IS WAITING FOR NOTHING — done","stop_hook_active":false,"cwd":"%s","session_id":"gate-st1"}' "$T/gstale.jsonl" "$GW" | python3 "$B/paste-paths" --stop-hook)
tg_ "$T/gstale2.jsonl" "Wrote the plan.$END" "$WD"
ST2=$(printf '{"transcript_path":"%s","last_assistant_message":"Linked [plan-2026-11-10.md](%s#L1).\\n\\n✅ SAM, THIS SESSION IS WAITING FOR NOTHING — done","stop_hook_active":false,"cwd":"%s","session_id":"gate-st2"}' "$T/gstale2.jsonl" "$T/gr/docs/plan-2026-11-10.md" "$GW" | python3 "$B/paste-paths" --stop-hook)
check "$(printf '%s' "$ST1" | grep -c 'handed over') $(printf '%s' "$ST2" | grep -c 'handed over')" \
  "1 0" "  stale tail: hook last_assistant_message wins over transcript in both directions"
DSTL=$(env -u KEEL_PASTE_PROBE_SCALE python3 - "$B/paste-paths" "$GW" "$T/gr/docs/plan-2026-11-10.md" <<'PY3'
import importlib.machinery, importlib.util, sys, time
ld = importlib.machinery.SourceFileLoader("pp", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(m)
m._git = lambda *a, **k: (time.sleep(8), "")[1]
t0 = time.monotonic()
out = m.deliverable_findings("Done.", [("Write", {"file_path": sys.argv[3]})], cwd=sys.argv[2], root=sys.argv[2])
print(out, time.monotonic() - t0 < 5.0)
PY3
)
check "$DSTL" "[] True" "  probe past its 2s deadline returns no finding within the bound"
rm -f "$T/attention"/*.jsonl
tg_ "$T/gboth.jsonl" $'The manager session holds the ask.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — D1, the cadence' "$WD"
GBOTH=$(printf '{"transcript_path":"%s","stop_hook_active":false,"cwd":"%s","session_id":"gate-both"}' "$T/gboth.jsonl" "$GW" | env CLAUDE_UNATTENDED=dispatch DISPATCH_SKIPPER=m1 KEEL_PASTE_PROBE_SCALE=20 python3 "$B/paste-paths" --stop-hook)
check "$(printf '%s' "$GBOTH" | python3 -c 'import json,sys; r=json.loads(sys.stdin.read())["reason"]; print(r.index("goes to the skipper instead") < r.index("say skipper") < r.index("handed over"), any(x in r for x in ("hands Sam a", "land this work", "--force", "helm mode", "dispatch host")))')" \
  "True False" "  both kinds beside a skipper relay: relay first, wording and deliverable appended, no execution advice"
check "$(cat "$T/attention"/*.jsonl 2>/dev/null | python3 -c 'import json,sys; print(sorted((r["event"], r["type"], r["tool"], r["detail"], r["session"]) for r in map(json.loads, sys.stdin)))')" \
  "[('StopGate', 'deliverable', 'doc', '', 'gate-bot'), ('StopGate', 'manager', '', '', 'gate-bot')]" \
  "  R6: live block logs both shown kinds once each with empty detail"


echo "memory-date-lint: real Stop entry point, pinned today, current-turn writes only"
python3 - "$B/paste-paths" "$T" > "$T/memory-tests" 2>&1 <<'PY'
import json, pathlib, subprocess, sys
tool, folder = sys.argv[1:]
root = pathlib.Path(folder) / "memory-stop"
memory = root / "memory" / "restore.md"
memory.parent.mkdir(parents=True)
source = "---\nname: restore\ndescription: Restore on 2027-01-02\n---\n"
memory.write_text(source, encoding="utf-8")
wrapper = root / "pinned-stop.py"
wrapper.write_text('''import datetime, runpy, sys
pinned_day = sys.argv[2]
class Today(datetime.date):
    @classmethod
    def today(cls):
        return cls.fromisoformat(pinned_day)
datetime.date = Today
tool = sys.argv[1]
sys.argv = [tool] + (sys.argv[3:] or ["--stop-hook"])
runpy.run_path(tool, run_name="__main__")
''', encoding="utf-8")
transcript = root / "turn.jsonl"
prompt = {"type": "user", "message": {"content": "Remember the setting"}}
reply = {"type": "assistant", "message": {"content": [
    {"type": "text", "text": "Done.\n\n\u2705 SAM, THIS SESSION IS WAITING FOR NOTHING \u2014 done"}]}}

def call(name, args, ident="memory", failed=False):
    return [{"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": ident, "name": name, "input": args}]}},
            {"type": "user", "message": {"content": [
                {"type": "tool_result", "tool_use_id": ident, "is_error": failed, "content": "done"}]}}]

def stop(rows, active=False, today="2026-12-28"):
    transcript.write_text("".join(json.dumps(r) + "\n" for r in rows + [reply]), encoding="utf-8")
    payload = dict(transcript_path=str(transcript), cwd=str(root), stop_hook_active=active)
    result = subprocess.run([sys.executable, str(wrapper), tool, today], input=json.dumps(payload),
                            text=True, capture_output=True, timeout=30)
    assert result.returncode == 0 and not result.stderr, (result.returncode, result.stdout, result.stderr)
    return json.loads(result.stdout) if result.stdout.strip() else None

for name in ("Write", "Edit"):
    rows = [prompt] + call(name, {"file_path": str(memory), "content": "The disk wins"})
    got = stop(rows)
    assert got and got["decision"] == "block", (name, got)
    for words in (str(memory), "2027-01-02", "clock schedule", "dispatch --at", "/todo handoff", "second Stop", "stop_hook_active"):
        assert words in got["reason"], (name, words, got)
    assert stop(rows, active=True) is None, name
    assert stop([prompt] + call(name, {"file_path": str(memory)}, failed=True)) is None, name
    print("ok", name, "reads disk, blocks once, names both homes; failed call passes")

rows += call("Bash", {"command": "clock schedule restore --run true --trigger weekly --day 5 --time 09:00 --launchd"}, ident="job")
assert stop(rows) and stop(rows, active=True) is None
assert stop(rows + [prompt]) is None
assert stop([prompt]) is None  # the old file still exists, but this turn never wrote it
print("ok scheduled job beside memory can end on second Stop; earlier turn and untouched memory pass")

for description, today, want in [
    ('"Keep\n  until\\ \n  Tuesday"', "2026-12-28", "2026-12-29"),
    ('\n  "Keep\n  until\\ \n  Tuesday"', "2026-12-28", "2026-12-29"),
    ("Restore Tue 02-29", "2026-12-28", "2028-02-29"),
    ("Restored Thu 02-29", "2026-12-28", ""),
    ("Restore Fri 02-29", "2099-12-28", "2104-02-29"),
    ("Restored Wed 02-29", "2099-12-28", ""),
    ("Restore on Tuesday; 2026-12-27 was the previous change", "2026-12-28", "2026-12-29"),
    ("Keep until Tuesday. 2026-12-22 was the previous change date", "2026-12-28", "2026-12-29"),
    ("Keep until Tuesday; 12-22 was the previous change date", "2026-12-28", "2026-12-29"),
    ("Restored on Fri. 2026-12-25", "2026-12-28", ""),
    ("Restored on Tue. 12-22", "2026-12-28", ""),
    ("Changed since Friday. 2027-01-01 is the revert deadline", "2026-12-28", "2027-01-01"),
    ("Changed since Fri. 2027-01-01", "2026-12-28", ""),
    ("Changed since **2027-01-02**", "2026-12-28", ""),
    ("Changed since **2027-01-02**; restore on Friday", "2026-12-28", "2027-01-01"),
    ("'Restore on\nFriday'", "2026-12-28", "2027-01-01"),
    ('"Restore on\nFriday"', "2026-12-28", "2027-01-01"),
    ('# scheduling note\n  "Keep until\\nTuesday"', "2026-12-28", "2026-12-29"),
    ('# scheduling note\n  "An ordinary\n# until Tuesday"', "2026-12-28", "2026-12-29"),
    ("Restore at 2027-01-02T09:00Z", "2026-12-28", "2027-01-02"),
    ("Restored on Fri 2026-12-25t09:00", "2026-12-28", ""),
    ("Restore on Sat 2027-01-02t09:00", "2026-12-28", "2027-01-02"),
    ("Boost on until Friday (2026-12-27 D3-A)", "2026-12-28", "2027-01-01"),
    ("Changed since Friday — 2027-01-01", "2026-12-28", ""),
    ("Changed since Fri — 2027-01-01", "2026-12-28", ""),
    ("Changed since Fri – 2027-01-01", "2026-12-28", ""),
    ("Changed since Fri - 2027-01-01", "2026-12-28", ""),
    ("Changed since Fri: 2027-01-01", "2026-12-28", ""),
    ("Changed since Fri [2027-01-01]", "2026-12-28", ""),
    ("Changed since Friday; 2027-01-01", "2026-12-28", "2027-01-01"),
    ("Changed since Friday! 2027-01-01", "2026-12-28", "2027-01-01"),
    ("Changed since Friday — 2027-01-01; restore on Tuesday", "2026-12-28", "2026-12-29"),
    ("Changed since (2027-01-02)", "2026-12-28", ""),
    ("Changed since `2027-01-02`", "2026-12-28", ""),
    ("Changed since (2027-01-02); restore on Friday", "2026-12-28", "2027-01-01"),
    ("Changed since `2027-01-02`; until Tuesday", "2026-12-28", "2026-12-29"),
    ('"Keep until\\nTuesday"', "2026-12-28", "2026-12-29"),
    ('"Restore on Friday; path C:' + '\\' * 2 + '\n  cache"', "2026-12-28", "2027-01-01"),
    ('"Restore on 2027-01-02' + '\\' * 2 + '\n  phase two"', "2026-12-28", "2027-01-02"),
    ('"Restore on Friday; path C:' + '\\' * 3 + '\n  cache"', "2026-12-28", "2027-01-01"),
    ('"Restore on 2027-01-02' + '\\' * 4 + '\n  phase two"', "2026-12-28", "2027-01-02"),
    ('\n  "Restore #1 on Friday"', "2026-12-28", "2027-01-01"),
    ("\n  'Restore #1 on Friday'", "2026-12-28", "2027-01-01"),
    ("Restored on Friday, 2026-12-25", "2026-12-28", ""),
    ("Restored on Tuesday, 2026-12-22", "2026-12-28", ""),
    ("'Restore on 2027-01-02\n  after the holiday'", "2026-12-28", "2027-01-02"),
    ('\"Restore on 2027-01-02\n  after the holiday\"', "2026-12-28", "2027-01-02"),
    ("An ordinary\n  memory # until Tuesday", "2026-12-28", ""),
    ("Restore Fri 12-25", "2026-01-01", "2026-12-25"),
    ("Restore Fri 12-31", "2027-01-01", "2027-12-31"),
    ("Restored Thu 12-25", "2026-01-01", ""),
]:
    memory.write_text(f"---\nname: restore\ndescription: {description}\n---\n", encoding="utf-8")
    for name in ("Write", "Edit"):
        got = stop([prompt] + call(name, {"file_path": str(memory)}), today=today)
        assert bool(got) == bool(want), (name, description, got)
        if want:
            assert want in got["reason"], (name, description, got)
    print("ok reviewed memory parser regression", today, description.splitlines()[0])

for label, frontmatter, want in [
    ("indented weekday mapping", "---\n# memory note\n  name: restore\n  description: Restore on Friday\n---\n", "2027-01-01"),
    ("indented ISO mapping", "---\n  name: restore\n  description: Restore on 2027-01-02\n---\n", "2027-01-02"),
    ("nested description is not top-level", "---\n  name: restore\n  description: Stable\n  metadata:\n    description: Restore on Friday\n---\n", ""),
    ("nested name is not top-level", "---\n  metadata:\n    name: restore\n  description: Restore on Friday\n---\n", ""),
    ("indented scalar keeps key-like content", '---\n  name: restore\n  description: |\n    Keep until Tuesday\n    name: ""\n---\n', "2026-12-29"),
]:
    memory.write_text(frontmatter, encoding="utf-8")
    for name in ("Write", "Edit"):
        got = stop([prompt] + call(name, {"file_path": str(memory)}))
        assert bool(got) == bool(want), (name, label, got)
        if want:
            assert want in got["reason"], (name, label, got)
    print("ok reviewed memory frontmatter regression", label)

memory.write_text(source, encoding="utf-8")
draft = root / "draft.md"
draft.write_text(reply["message"]["content"][0]["text"], encoding="utf-8")

def preflight(rows):
    transcript.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return subprocess.run([sys.executable, str(wrapper), tool, "2026-12-28", "--check-reply", str(draft),
                           "--transcript-path", str(transcript), "--cwd", str(root), "--session-id", "memory-draft"],
                          text=True, capture_output=True, timeout=30)

written = [prompt] + call("Write", {"file_path": str(memory)})
dated = preflight(written)
assert dated.returncode == 3 and str(memory) in dated.stdout, dated
assert "take it out of the description, or, with the job scheduled, send the draft" in dated.stdout, dated
memory.write_text(source.replace("2027-01-02", "2026-12-27"), encoding="utf-8")
undated = preflight(written)
assert undated.returncode == 0 and not undated.stdout, undated
memory.write_text(source, encoding="utf-8")
print("ok --check-reply says how a memory finding clears, and passes once its date is gone")

waiting = {"type": "assistant", "message": {"content": [
    {"type": "text", "text": "The build is still running in the background."}]}}
wake = {"type": "user", "origin": {"kind": "task-notification"}, "message": {"content": "<task-notification>done</task-notification>"}}
started = written + call("Bash", {"command": "make", "run_in_background": True}, ident="bg")

def stop_waiting(rows, active=False):
    transcript.write_text("".join(json.dumps(r) + "\n" for r in rows + [waiting]), encoding="utf-8")
    payload = dict(transcript_path=str(transcript), cwd=str(root), stop_hook_active=active)
    result = subprocess.run([sys.executable, str(wrapper), tool, "2026-12-28"], input=json.dumps(payload),
                            text=True, capture_output=True, timeout=30)
    assert result.returncode == 0 and not result.stderr, result
    return result.stdout

def feedback(block):
    return {"type": "user", "isMeta": True, "message": {"content": "Stop hook feedback:\n" + json.loads(block)["reason"]}}

ask = {"type": "user", "message": {"content": "what is 2+2?"}}
answer = {"type": "assistant", "message": {"content": [{"type": "text", "text": "4."}]}}
earlier = [prompt] + call("Bash", {"command": "make", "run_in_background": True}, ident="bg") + [waiting]
for label, base in [("background Bash in the same turn", started),
                    ("background work from an earlier turn", earlier + written),
                    ("a Monitor call", written + call("Monitor", {"command": "tail -f log"}, ident="mon"))]:
    block = stop_waiting(base)
    assert str(memory) in block, (label, block)  # the first Stop, a wait or not: the owner may type next
    assert not stop_waiting(base, active=True), label
    rows = base + [waiting, feedback(block), waiting]
    for wakes in (1, 2):
        assert str(memory) not in stop_waiting(rows + [wake, waiting] * (wakes - 1) + [wake]), (label, wakes)
    assert stop(rows + [wake]) is None, label
    assert stop(rows + [ask]) is None, label
    assert stop(rows + [ask, answer, wake]) is None, label
    again = rows + [wake] + call("Edit", {"file_path": str(memory)}, ident="again")
    assert str(memory) in stop_waiting(again), label  # a new write is judged anew
    assert str(memory) not in stop_waiting(rows + [wake] + call("Edit", {"file_path": str(memory)}, ident="no", failed=True)), label
    other = dict(feedback(block), message={"content": f"Stop hook feedback:\nanother finding naming {memory}: broken"})
    assert str(memory) in stop_waiting(base + [waiting, other, waiting, wake]), label  # only its own finding counts
    print("ok one block per write across wakes and the owner's prompt:", label)

second = root / "memory" / "second.md"
second.write_text(source.replace("2027-01-02", "2027-01-03"), encoding="utf-8")
both = started + call("Write", {"file_path": str(second)}, ident="second")
both_block = stop_waiting(both)
assert str(memory) in both_block and str(second) in both_block, both_block
both_told = both + [waiting, feedback(both_block), waiting]
assert str(memory) not in stop_waiting(both_told + [wake]) and str(second) not in stop_waiting(both_told + [wake])
re_second = stop_waiting(both_told + [wake] + call("Edit", {"file_path": str(second)}, ident="re2"))
assert str(second) in re_second and str(memory) not in re_second, re_second
print("ok two memories in one turn: feedback silences both, a later edit re-blocks only the edited file")

for path in (root / "memory" / "MEMORY.md", root / "ordinary.md"):
    path.write_text(source, encoding="utf-8")
    assert stop([prompt] + call("Write", {"file_path": str(path)})) is None, path
memory.write_text("---\nname: restore\ndescription: An ordinary memory\n---\n", encoding="utf-8")
assert stop([prompt] + call("Edit", {"file_path": str(memory), "old_string": source})) is None
print("ok MEMORY.md, outside memory and a corrected description pass")
PY
memory_rc=$?
cat "$T/memory-tests"
check "$memory_rc" 0 "memory dates: real Stop-hook regressions pass"

[ "$fails" = 0 ] && echo "all pass" || { echo "$fails failed"; exit 1; }
