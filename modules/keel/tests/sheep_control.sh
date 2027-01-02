#!/usr/bin/env bash
# bin/sheep's read of the control daemon as it runs (docs/sheep-listen-2026-10-24.md, section 4):
# `sheep check` fails on a dead daemon and names the fix, `sheep control` says the same, and a plan
# without Talk makes it expected, not a failure; and control_heal, session start's own fix of a new repo
# (control-autoadd, 2026-11-14), through bin/sheep and through wharf's sync.py. A stub sessionpipe (its Nth `control status` prints
# $T/status.N where seq_status wrote one, else $T/status, counted in $T/sp-n; with $T/sp-vanish it removes itself
# after its first ask) and a stub launchctl (`print` prints $T/lc-print and exits with $T/lc-rc); HOME and every config dir scratch,
# so no real settings file, control.json or daemon is read. The rest of bin/sheep's cases are
# the overlay's own suite.
#                                                          bash modules/keel/tests/sheep_control.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d)
T=$(cd "$T" && pwd -P)
trap 'rm -rf "$T"' EXIT
. "$(dirname "$0")/config.sh"; keel_config "$T/config"   # before HOME moves: the core through its `home` file
fails=0
lacks() { broke lacks "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: found [$2]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }

H="$T/home"   # the scratch home
export HOME="$H" XDG_CONFIG_HOME="$H/.config" XDG_STATE_HOME="$H/.local/state"
export SHEEP_SESSIONPIPE="$T/bin/sessionpipe" SHEEP_LAUNCHCTL="$T/bin/launchctl" SHEEP_SPACESHEEP="$T/bin/spacesheep"
export SHEEP_LAUNCH_AGENTS="$T/LaunchAgents" SHEEP_PROJECTS="$H/projects" SHEEP_ENV_FILE="$T/none.env"
export REGATTA_SHEEP_DIR="$T/sheep-dir"
export SHEEP_STATUS_PAUSE_SCALE=0   # the probe's backing-off pauses (1, 2, 4, 8 s) never sleep in a case
export SHEEP_PLATFORM=darwin   # the launchd cases, also on a Linux runner; systemd cases below
unset SESSIONPIPE_CONFIG SPACESHEEP_KEY REGATTA_SHEEP_PLAN SHEEP_DAEMON_DEAD_WARNS
unset BASH_ENV   # a CI job's PATH, re-read by every bash stub (keel.sh says why)
mkdir -p "$T/bin" "$H/.config/sessionpipe" "$H/projects" "$SHEEP_LAUNCH_AGENTS"
cat > "$T/bin/sessionpipe" <<EOF
#!/bin/sh
echo "\$*" >> "$T/sp.log"
if [ "\$1 \$2" = "control status" ]; then   # the Nth ask prints \$T/status.N where seq_status wrote one
  n=\$((\$(cat "$T/sp-n" 2>/dev/null || echo 0) + 1)); echo "\$n" > "$T/sp-n"
  if [ -f "$T/status.\$n" ]; then cat "$T/status.\$n"; else cat "$T/status"; fi
  [ -f "$T/sp-vanish" ] && rm -f "\$0"   # the binary gone between asks: the next ask raises
fi
exit 0
EOF
cat > "$T/bin/launchctl" <<EOF
#!/bin/sh
echo "\$*" >> "$T/lc.log"
[ "\$1" = print ] && { cat "$T/lc-print" 2>/dev/null; exit "\$(cat "$T/lc-rc" 2>/dev/null || echo 0)"; }
exit 0
EOF
printf '#!/bin/sh\nexit 1\n' > "$T/bin/spacesheep"   # a CLI that reads no plan, never the Mac's real one
chmod +x "$T/bin/"*
echo '{"machine": "TestMac", "sinks": [], "update_check": false}' > "$H/.config/sessionpipe/config.json"
cat > "$H/.config/sessionpipe/control.json" <<'EOF'
{"name": "TestMac", "mode": "auto", "folders": [],
 "receivers": [{"url": "https://spacesheep.dev", "machine": "m_x", "token": "tok", "keys": []}]}
EOF
status_text() {  # status_text up|401|down — what `sessionpipe control status` prints
  case "$1" in
    up)   printf '{\n  "version": "0.5.0",\n  "receivers": [{"url": "https://spacesheep.dev", "machine": "m_x", "polling": true, "last_error": null}]\n}\n' ;;
    401)  printf '{\n  "version": "0.5.0",\n  "receivers": [{"url": "https://spacesheep.dev", "machine": "m_x", "polling": false, "last_error": "the receiver no longer knows this machine (401)"}]\n}\n' ;;
    down) printf '  the control daemon isn'"'"'t running\n' ;;
    *)    printf '%s\n' "$1" ;;
  esac
}
status() { rm -f "$T"/status.[0-9] "$T/sp-n"; status_text "$1" > "$T/status"; }   # every ask the same
seq_status() {  # seq_status <kind>... — the Nth ask answers the Nth kind, any later one the last; sp.log emptied
  status "${!#}"; : > "$T/sp.log"; n=0
  for k in "$@"; do n=$((n+1)); status_text "$k" > "$T/status.$n"; done
}
asks() { grep -c 'control status' "$T/sp.log"; }
sc() { python3 "$B/sheep" check > "$T/out" 2>&1; echo $?; }

echo "sheep check — the control daemon as it runs"
status up
check "$(sc)" "0" "a daemon polling its receiver: check passes"
has "$T/out" "control daemon: up, polling spacesheep.dev" "…and says so"
status 401
check "$(sc)" "1" "the receiver's 401, polling false: check fails (23 to 25 Oct, read as paired)"
has "$T/out" "control: 1 problem" "…counted in the summary line"
has "$T/out" "control daemon DEAD: spacesheep.dev: the receiver no longer knows this machine (401)" "…naming the receiver's error"
has "$T/out" "re-pair in the owner's terminal (a passkey tap): sessionpipe control pair spacesheep.dev --mode auto --name TestMac" "…and the fix: the owner's re-pair"
lacks "$T/out" "control daemon: up" "…never up"
status '{"receivers": [{"url": "https://spacesheep.dev", "polling": true, "last_error": "fetch failed: the session is not running"}]}'
check "$(sc)" "0" "polling, with a last_error left by a blip: up, never a re-pair (sessionpipe clears it on the next good poll)"
has "$T/out" "control daemon: up, polling spacesheep.dev; last error from spacesheep.dev: fetch failed" "…the error named beside it"
lacks "$T/out" "re-pair" "…and no passkey tap asked for"
status '{"receivers": [{"url": "https://spacesheep.dev", "polling": true, "last_error": "HTTP 403"}]}'
check "$(sc)" "1" "polling, but every answer a 403: stuck for good, check fails"
status down; echo 113 > "$T/lc-rc"
check "$(sc)" "1" "not running, no plist and no job (pair --no-service): check fails"
has "$T/out" "start it by hand: sessionpipe control run" "…the fix: run it by hand, never a kickstart or a bootstrap of a file that is not there"
echo '<plist/>' > "$SHEEP_LAUNCH_AGENTS/org.sessionpipe.control.plist"
echo 0 > "$T/lc-rc"
check "$(sc)" "1" "not running, its launchd job loaded: check fails"
has "$T/out" "control daemon DEAD: the control daemon isn't running — " "…saying so"
has "$T/out" 'launchctl kickstart -k gui/$(id -u)/org.sessionpipe.control' "…the fix: kickstart the job"
echo 113 > "$T/lc-rc"
check "$(sc)" "1" "not running, its launchd job unloaded (after the owner's re-pair): check fails"
has "$T/out" "its launchd job org.sessionpipe.control is not loaded" "…saying the job is not loaded"
has "$T/out" "launchctl bootstrap gui/\$(id -u) $SHEEP_LAUNCH_AGENTS/org.sessionpipe.control.plist" "…the fix: bootstrap the plist"
has "$T/lc.log" "print gui/$(id -u)/org.sessionpipe.control" "…read from launchctl print"

echo "sheep check — a slow socket: a job launchd runs is asked again (sheep-slow-daemon, 2026-11-27)"
printf '<?xml version="1.0"?><plist version="1.0"><dict><key>ProgramArguments</key><array><string>%s</string><string>%s</string></array></dict></plist>\n' \
  /bin/sh "$T/bin/sessionpipe" > "$SHEEP_LAUNCH_AGENTS/org.sessionpipe.control.plist"   # a plist that is not stale
echo 0 > "$T/lc-rc"
printf 'gui/501/org.sessionpipe.control = {\n\tactive count = 1\n\tstate = running\n\n\tprogram = /usr/local/bin/node\n\tpid = 4242\n\tlast exit code = (never exited)\n}\n' > "$T/lc-print"
seq_status down up
check "$(sc)" "0" "one miss (sessionpipe's 2 s socket timeout), then the JSON, launchd running: up"
has "$T/out" "control daemon: up, polling spacesheep.dev" "…read from the second answer"
check "$(asks)" "2" "…asked twice"
seq_status down down down down down
check "$(sc)" "1" "five misses while launchd says running: still down (a hung daemon fails)"
has "$T/out" "control daemon DEAD: the control daemon isn't running — yet launchd runs org.sessionpipe.control as pid 4242, and 5 asks of its socket missed — " \
  "…naming the pid and the misses"
has "$T/out" 'launchctl kickstart -k gui/$(id -u)/org.sessionpipe.control' "…the fix: kickstart the job"
check "$(asks)" "5" "…asked five times, never more"
# knowledge-commit's checks set SHEEP_DAEMON_DEAD_WARNS=1 (2026-12-19, the owner): a flapping daemon warns, never refuses a landing
check "$(SHEEP_DAEMON_DEAD_WARNS=1 sc)" "0" "…with SHEEP_DAEMON_DEAD_WARNS=1 (a landing's checks): a host warning, check passes"
has "$T/out" "  note: control daemon DOWN (a host warning while landing, SHEEP_DAEMON_DEAD_WARNS): the control daemon isn't running — " \
  "…a note line (what bootstrap.sh --check shows on a pass) that says DOWN and why"
head -1 "$T/out" | grep -q "note(s)"; check $? 0 "…counted in the head line's notes"
has "$T/out" 'launchctl kickstart -k gui/$(id -u)/org.sessionpipe.control' "…and still names the fix"
lacks "$T/out" "control daemon DEAD" "…never DEAD"
lacks "$T/out" "control: 1 problem" "…no problem counted"
check "$(SHEEP_DAEMON_DEAD_WARNS=0 sc)" "1" "…the flag only counts as 1: any other value still fails"
has "$T/out" "control daemon DEAD: the control daemon isn't running — " "…as DEAD"
cp "$T/bin/sessionpipe" "$T/sp-keep"; touch "$T/sp-vanish"; seq_status down
check "$(sc)" "1" "a miss while launchd says running, then asks that raise (the binary gone): still down, never not read"
has "$T/out" "control daemon DEAD: the control daemon isn't running — yet launchd runs org.sessionpipe.control as pid 4242" \
  "…the first miss kept, the pid named"
lacks "$T/out" "not read" "…never read as not read"
rm -f "$T/sp-vanish"; mv "$T/sp-keep" "$T/bin/sessionpipe"
seq_status down "  ✓ spacesheep.dev: asked to delete"
check "$(sc)" "1" "a miss while launchd says running, then answers this tool cannot read: still down, never not read"
has "$T/out" "control daemon DEAD: the control daemon isn't running — yet launchd runs org.sessionpipe.control as pid 4242" \
  "…the first miss kept, the pid named"
lacks "$T/out" "control daemon: not read" "…never read as not read"
check "$(asks)" "5" "…asked five times"
seq_status down "  ✓ spacesheep.dev: asked to delete" up
check "$(sc)" "0" "a miss, an unreadable answer, then the JSON: up"
has "$T/out" "control daemon: up, polling spacesheep.dev" "…read from the third answer"
printf 'gui/501/org.sessionpipe.control = {\n\tstate = not running\n\tlast exit code = 1\n}\n' > "$T/lc-print"
seq_status down up
check "$(sc)" "1" "a miss, launchd loaded but not running: down at once, as before"
check "$(asks)" "1" "…asked once"
lacks "$T/out" "asks of its socket" "…no misses named"
echo 113 > "$T/lc-rc"
seq_status down up
check "$(sc)" "1" "a miss, its job not loaded: unloaded at once, as before"
has "$T/out" "its launchd job org.sessionpipe.control is not loaded" "…saying so"
check "$(asks)" "1" "…asked once"
rm -f "$T/lc-print" "$SHEEP_LAUNCH_AGENTS/org.sessionpipe.control.plist"
status "  ✓ spacesheep.dev: asked to delete"
check "$(sc)" "0" "a status this tool cannot read: said, never a failure (the overlay suite's stub prints nothing of the kind)"
has "$T/out" "control daemon: not read (sessionpipe control status said '✓ spacesheep.dev: asked to delete')" "…as not read"
: > "$T/status"
check "$(sc)" "0" "an empty status: the same"

echo "sheep check — a plan without Talk: a dead daemon is expected"
status 401
check "$(REGATTA_SHEEP_PLAN=free sc)" "0" "Free: the dead daemon passes"
has "$T/out" "control daemon: spacesheep.dev: the receiver no longer knows this machine (401) — expected: Talk needs spacesheep Pro" "…and the line names the plan"
check "$(REGATTA_SHEEP_PLAN=pro-off sc)" "0" "Pro with Talk off: the same"
has "$T/out" "expected: Talk is off for this account" "…named so"
check "$(REGATTA_SHEEP_PLAN=pro sc)" "1" "Pro: a failure"
check "$(sc)" "1" "no plan read (spacesheep answers nothing): counted as having Talk, a failure (spacesheep-tiers' rule)"

echo "sheep control — reports the daemon, not only control.json"
status 401
python3 "$B/sheep" control --dry-run > "$T/out" 2>&1
has "$T/out" "control: paired with spacesheep.dev (machine m_x), mode auto" "control still says what control.json holds"
has "$T/out" "  daemon DEAD: spacesheep.dev: the receiver no longer knows this machine (401)" "…and then what runs"
status up
python3 "$B/sheep" control --dry-run > "$T/out" 2>&1
has "$T/out" "  daemon: up, polling spacesheep.dev" "…up when it is"
rm "$H/.config/sessionpipe/control.json"; : > "$T/sp.log"
sc > /dev/null
lacks "$T/sp.log" "control status" "unpaired: the daemon is never asked"

echo "control_heal — session start adds a new repo by itself (control-autoadd, 2026-11-14)"
status up
C="$H/.config/sessionpipe/control.json"
paired_as() {  # paired_as <name> <folder>... — control.json paired, with these folders
  python3 - "$C" "$@" <<'PY2'
import json, sys
f, name, folders = sys.argv[1], sys.argv[2], sys.argv[3:]
json.dump({"name": name, "mode": "auto", "folders": folders, "extra": 7,
           "receivers": [{"url": "https://spacesheep.dev", "machine": "m_x", "token": "tok", "keys": []}]},
          open(f, "w"), indent=2)
PY2
}
folders() { python3 -c 'import json, sys; print(" ".join(json.load(open(sys.argv[1])).get("folders") or []))' "$C"; }
heal() { python3 -c 'import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("sheep", sys.argv[1]).load_module()
print("\n".join(m.control_heal()))' "$B/sheep" > "$T/out" 2>&1; echo $?; }
P="$H/projects"
mkdir -p "$P/older/.git" "$P/fresh/.git" "$P/archive/.git" "$P/transcripts/.git" "$P/group/one/.git" "$P/notes"
paired_as TestMac "$P/older" "$P/gone"
check "$(heal)" "0" "a paired Mac with new repos only: control_heal runs"
check "$(cat "$T/out")" "sessionpipe control: added fresh, group to its folders — the daemon reloads them within 5 s" "…and says one line, naming each repo it added"
check "$(folders)" "$P/older $P/gone $P/fresh $P/group" "…appended to the folders, every old one kept (a missing one too: dropping is sheep control's)"
check "$(python3 -c 'import json, sys; c = json.load(open(sys.argv[1])); print(c["name"], c["mode"], c["extra"], c["receivers"][0]["token"])' "$C")" \
      "TestMac auto 7 tok" "…every other key as it was"
lacks "$C" "$P/archive" "a guarded repo is never added"
lacks "$C" "$P/transcripts" "…nor the transcript archive"
lacks "$C" "$P/notes" "…nor a folder that holds no repo"
check "$(stat -c %a "$C" 2>/dev/null || stat -f %Lp "$C")" "600" "…and the file stays 0600"
check "$(heal)$(cat "$T/out")" "0" "the next start: nothing to add, nothing said"
mkdir -p "$P/vault/.git"
check "$(heal)$(cat "$T/out")" "0" "a guarded repo made later: still never added, and no note offers it"
lacks "$C" "$P/vault" "…control.json does not hold it"
hpy() {  # hpy '<python>' — bin/sheep loaded as m, the snippet run; its output to $T/out
  python3 -c 'import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("sheep", sys.argv[1]).load_module()
exec(sys.argv[2])' "$B/sheep" "$1" > "$T/out" 2>&1; echo $? > "$T/rc"
}
same() { cmp -s "$C" "$T/before" && echo same; }
mkdir -p "$P/spare/.git"
hpy 'r = str(m.projects_root()); m.repo_folders = lambda: [r + "/vault", r + "/spare"]; print("\n".join(m.control_heal()))'
lacks "$C" "$P/vault" "a guarded repo offered to the write (a list that offers it anyway) is refused there"
lacks "$T/out" "run " "…never offered to sheep control"
has "$C" "$P/spare" "…while the open repo beside it is added"
has "$T/out" "vault judged private at the write, not added" "…and the refusal is said as such, never \"run sheep control\""
rm -rf "$P/spare"
mkdir -p "$P/hush/.git"
printf '{"repos": {"hush": {}, "older": {}}, "scopes": {"h": {"file": "h", "repos": ["hush"], "confidential": true}}}\n' > "$T/hush.json"
check "$(CLAUDE_REPOS_JSON="$T/hush.json" heal)$(cat "$T/out")" "0" "a repo in a confidential scope: never added, never offered"
lacks "$C" "$P/hush" "…control.json does not hold it"
CLAUDE_REPOS_JSON="$T/hush.json" hpy 'r = str(m.projects_root()); m.repo_folders = lambda: [r + "/hush"]; print(m.control_heal())'
lacks "$C" "$P/hush" "…nor when offered to the write"
python3 - "$T/hush.json" "$T/all.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1])); r["scopes"]["h"]["sheep"] = dict(publish="all", team="crew")
json.dump(r, open(sys.argv[2], "w"))
PY
check "$(CLAUDE_REPOS_JSON="$T/all.json" heal)" "0" "all: heal runs"
has "$C" "$P/hush" "all: the confidential repo's sessions folder is added"
paired_as TestMac "$P/older" "$P/gone" "$P/fresh" "$P/group" "$P/spare"
head -c 40 "$T/hush.json" > "$T/torn.json"
cp "$C" "$T/before"
check "$(CLAUDE_REPOS_JSON="$T/torn.json" heal)" "0" "a registry torn mid-write (confidential_roots None): control_heal runs"
check "$(same)" "same" "…and writes nothing"
lacks "$T/out" "added hush" "…the confidential repo it would read as open is never added"
lacks "$T/out" "hush" "…nor offered to sheep control by name"
has "$T/out" "⚠ sessionpipe control: the private policy does not read" "…the start says why nothing was added"
check "$(CLAUDE_REPOS_JSON="$T/torn.json" python3 "$B/sheep" control > "$T/out2" 2>&1; echo $?)" "1" "sheep control by hand refuses then too"
has "$T/out2" "refused: the private policy does not read" "…saying why"
check "$(same)" "same" "…control.json untouched"
mkdir -p "$T/config3"; cp -R "$T/config/." "$T/config3/"; rm -f "$T/config3/regatta/guarded"; : > "$T/config3/regatta/overlay"
# no registry file: confidential_roots() reads () and only PRIVATE_UNREAD can stop the write
check "$(REGATTA_CONFIG="$T/config3" CLAUDE_REPOS_JSON="$T/none.json" heal)" "0" "the overlay's guarded list unread (PRIVATE_UNREAD), no registry: control_heal runs"
check "$(same)" "same" "…and writes nothing"
lacks "$T/out" "control: added" "…the guarded repos it would read as open are never added"
lacks "$T/out" "vault" "…nor offered by name"
has "$T/out" "⚠ sessionpipe control: the private policy does not read" "…the start says why"
rm -rf "$P/hush"
paired_as TestMac "$P/older"
hpy 'import json
orig = m.control_state
def cs():
    s = orig(); f = m.control_file(); c = json.loads(f.read_text())
    c["folders"] = c["folders"] + [p for p in s["unlisted_paths"] if p not in c["folders"]]
    f.write_text(json.dumps(c)); return s
m.control_state = cs
print("\n".join(m.control_heal()))'
check "$(cat "$T/out")" "" "a parallel start added them first: nothing said, never a stale \"not in its folders\""
check "$(folders)" "$P/older $P/fresh $P/group" "…each listed once"
paired_as TestMac "$P/older"
hpy 'import json
n = [0]; orig = m.paired
def pd(c):
    n[0] += 1
    if n[0] == 2:   # the re-read: another writer (a re-pair) moves the file before the replace
        f = m.control_file(); d = json.loads(f.read_text()); d["receivers"][0]["token"] = "new"; f.write_text(json.dumps(d))
    return orig(c)
m.paired = pd
print("\n".join(m.control_heal()))'
check "$(python3 -c 'import json, sys; c = json.load(open(sys.argv[1])); print(c["receivers"][0]["token"], len(c["folders"]))' "$C")" \
      "new 1" "a concurrent writer moved control.json: its change stands, nothing is written over it"
has "$T/out" "fresh, group not in its folders" "…and the next start's note still names the new repos"
check "$(ls "$H/.config/sessionpipe/" | grep -c tmp)" "0" "…no temp file left"
paired_as TestMac "$P/older"
hpy 'import os
def refuse(a, b): raise OSError("replace refused")
m.os.replace = refuse
print("\n".join(m.control_heal()))'
has "$T/out" "⚠ sessionpipe control: could not add to" "a write that fails: said"
check "$(ls "$H/.config/sessionpipe/" | grep -c tmp)" "0" "…and its temp file removed"
check "$(folders)" "$P/older" "…control.json as it was"
hpy 'import json
orig, done = m.control_state, []
def cs():
    s = orig()
    if not done:   # the file takes a shape this writer will not rewrite after the state was read
        f = m.control_file(); c = json.loads(f.read_text()); c["folders"] = {"a": 1}; f.write_text(json.dumps(c)); done.append(1)
    return s
m.control_state = cs
print("\n".join(m.control_heal()))'
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["folders"])' "$C")" "{'a': 1}" "folders of a shape this writer will not rewrite: nothing is written"
check "$(cat "$T/rc")" "0" "…control_heal ran to its end"
lacks "$T/out" "added" "…never said added"
mkdir -p "$P/newer/.git"
paired_as TestMac "$P/older" "$P/archive"
cp "$C" "$T/before"
heal > /dev/null
check "$(cmp -s "$C" "$T/before" && echo same)" "same" "a private folder already listed: nothing is written"
has "$T/out" "⚠ sessionpipe control: private folder $P/archive — run" "…the private note stands"
has "$T/out" "newer" "…and the new repo is only named"
lacks "$T/out" "added" "…never added"
paired_as OtherMac "$P/older"
cp "$C" "$T/before"
heal > /dev/null
has "$C" "$P/newer" "misnamed: new repos still added"
has "$C" '"name": "OtherMac"' "…the name stays for the owner's repair"
has "$T/out" "sessionpipe control is named 'OtherMac', this Mac's sessions 'TestMac'" "…its note stands"
has "$T/out" "added fresh, group, newer" "…beside the addition's note"
paired_as TestMac "$P/older"
printf '<?xml version="1.0"?><plist version="1.0"><dict><key>ProgramArguments</key><array><string>%s</string><string>%s</string></array></dict></plist>\n' \
  "$T/no-node" "$T/bin/sessionpipe" > "$SHEEP_LAUNCH_AGENTS/org.sessionpipe.control.plist"
cp "$C" "$T/before"
heal > /dev/null
has "$C" "$P/newer" "a stale plist: new repos still added"
has "$T/out" "control daemon is stale" "…its note stands"
rm -f "$SHEEP_LAUNCH_AGENTS/org.sessionpipe.control.plist"
status down
mkdir -p "$XDG_CONFIG_HOME/systemd/user"
printf '[Service]\nExecStart=%s control run\n' "$SHEEP_SESSIONPIPE" > "$XDG_CONFIG_HOME/systemd/user/sessionpipe-control.service"
printf '#!/bin/sh\nprintf "%%s\\n" "$*" >> "%s/sc.log"\n[ "$2" = is-enabled ] && echo disabled\nexit 1\n' "$T" > "$T/bin/systemctl"
chmod +x "$T/bin/systemctl"
check "$(SHEEP_PLATFORM=linux SHEEP_SYSTEMCTL="$T/bin/systemctl" sc)" "1" "Linux: a disabled systemd unit fails check"
has "$T/out" "systemd user unit sessionpipe-control.service is not enabled" "…the unit is read instead of launchd"
has "$T/out" "systemctl --user enable --now sessionpipe-control.service" "…the systemd fix"
lacks "$T/out" "launchd" "…no spurious missing plist"
printf '#!/bin/sh\n[ "$2" = is-enabled ] && echo masked\nexit 1\n' > "$T/bin/systemctl-masked"
chmod +x "$T/bin/systemctl-masked"
check "$(SHEEP_PLATFORM=linux SHEEP_SYSTEMCTL="$T/bin/systemctl-masked" sc)" "1" "Linux: a masked systemd unit fails check"
has "$T/out" "systemctl --user unmask sessionpipe-control.service && systemctl --user enable --now" \
  "…its fix unmasks before enable, which systemd refuses on a masked unit (the fix round's build review)"
printf '#!/bin/sh\necho "Failed to connect to bus: No medium found" >&2\nexit 1\n' > "$T/bin/systemctl-nobus"
chmod +x "$T/bin/systemctl-nobus"
check "$(SHEEP_PLATFORM=linux SHEEP_SYSTEMCTL="$T/bin/systemctl-nobus" sc)" "1" "Linux: no user bus still fails check"
lacks "$T/out" "is not enabled" "…but never reads as a unit not enabled (the landing review, 2026-11-17)"
status up
check "$(SHEEP_PLATFORM=linux SHEEP_SYSTEMCTL="$T/bin/systemctl" sc)" "0" "Linux: a running daemon and valid systemd unit pass"
printf '#!/bin/sh\ncase "$2" in is-active) echo active ;; is-enabled) echo enabled ;; esac\nexit 0\n' > "$T/bin/systemctl-active"
chmod +x "$T/bin/systemctl-active"
seq_status down up
check "$(SHEEP_PLATFORM=linux SHEEP_SYSTEMCTL="$T/bin/systemctl-active" sc)" "0" "Linux: one miss while the unit is active, then the JSON: up"
check "$(asks)" "2" "…asked twice"
seq_status down down down down down
check "$(SHEEP_PLATFORM=linux SHEEP_SYSTEMCTL="$T/bin/systemctl-active" sc)" "1" "Linux: five misses while the unit is active: down"
has "$T/out" "the control daemon isn't running — yet systemd's sessionpipe-control.service is active, and 5 asks of its socket missed" \
  "…naming the unit and the misses"
seq_status down up
check "$(SHEEP_PLATFORM=linux SHEEP_SYSTEMCTL="$T/bin/systemctl" sc)" "1" "Linux: a miss, the unit not active and not enabled: unloaded at once, as before"
check "$(asks)" "1" "…asked once"
status up
printf '[Service]\nExecStart="%s" "%s" control run\n' "$(command -v node)" "$SHEEP_SESSIONPIPE" > "$XDG_CONFIG_HOME/systemd/user/sessionpipe-control.service"
check "$(SHEEP_PLATFORM=linux sc)" "0" "Linux: sessionpipe's installed node and CLI unit shape passes"
printf '[Service]\nExecStart="%s" "%s" control run\n' "$T/missing-node" "$SHEEP_SESSIONPIPE" > "$XDG_CONFIG_HOME/systemd/user/sessionpipe-control.service"
check "$(SHEEP_PLATFORM=linux sc)" "1" "Linux: a unit whose node is gone fails"
has "$T/out" "control daemon STALE" "…the missing executable is reported as stale"
rm "$C"
check "$(heal)$(cat "$T/out")" "0" "unpaired: quiet"
check "$(ls "$H/.config/sessionpipe/")" "config.json" "…and no control.json made (pairing is the owner's passkey)"

echo "sync.py's start — heals through sheep, and CLAUDE_HOOK_NO_SHEEP still silences it"
W="$(cd "$B/../../wharf/hooks" && pwd)"
mkdir -p "$T/config2" "$T/claude"; cp -R "$T/config/." "$T/config2/"
(cd "$B/../../.." && pwd) > "$T/config2/home"   # this tree's sheep, never the caller's main checkout's
echo '{"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "sessionpipe hook claude-code Stop"}]}]}}' > "$T/claude/settings.json"
paired_as TestMac "$P/older"
sn() { env REGATTA_CONFIG="$T/config2" CLAUDE_CONFIG_DIR="$T/claude" python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import sync
print("\n".join(l for l in sync.sheep_notes() if "control" in l))' "$W" 2>&1; }
check "$(CLAUDE_HOOK_NO_SHEEP=1 sn)" "" "CLAUDE_HOOK_NO_SHEEP: no note"
check "$(folders)" "$P/older" "…and nothing written"
out=$(env -u CLAUDE_HOOK_NO_SHEEP bash -c "$(declare -f sn); T='$T' W='$W' sn")
check "$out" "sessionpipe control: added fresh, group, newer to its folders — the daemon reloads them within 5 s" "without it: session start adds the new repos and says so"
check "$(folders)" "$P/older $P/fresh $P/group $P/newer" "…written to control.json"

echo
[ "$fails" = 0 ] && echo "sheep_control: all passed" || echo "sheep_control: $fails FAILED"
[ "$fails" = 0 ]
