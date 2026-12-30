#!/usr/bin/env bash
# Tests for bin/orca-serve-agent --dry-run on `here`: the LaunchAgent label read from the config dir
# (the default without the key, the configured one with it, the first non-blank line), the previous
# label only when its key exists, a label that is not a launchd label refused, and nothing written or
# run. Then the Linux branch (ORCA_SERVE_UNAME=Linux): the systemd user unit orca-serve.service,
# the guest's wrapper or orca-ide serve on the Tailscale address, output to null, linger, another
# serving unit refused, --remove, a real run against stand-ins, and the unit equal to the one the
# guest's cloud-init writes. Scratch HOME and config; no Orca, no launchctl, no systemd, no network.
#   bash modules/wharf-runs/tests/orca-serve-agent.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
M="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fails=0
has()   { broke has "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  ok   $3";; *) echo "  FAIL $3: [$2] not in [${1:0:300}]"; fails=$((fails+1));; esac; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  FAIL $3: [$2] in [${1:0:300}]"; fails=$((fails+1));; *) echo "  ok   $3";; esac; }
mkdir -p "$T/home" "$T/cfg/wharf-runs"
# The Mac cases pin the platform: on an Ubuntu runner (the public twin's CI) uname says Linux.
sa() { env -u REGATTA_HOME ORCA_SERVE_UNAME=Darwin HOME="$T/home" REGATTA_CONFIG="$T/cfg" bash "$M/bin/orca-serve-agent" "$@" 2>&1; }

echo "orca-serve-agent: syntax, and ASCII only (a C-locale bash over ssh misreads a multibyte character)"
bash -n "$M/bin/orca-serve-agent"; check $? 0 "bash -n"
LC_ALL=C grep -q '[^ -~	]' "$M/bin/orca-serve-agent"; check $? 1 "no byte outside printable ASCII and tab"

echo "orca-serve-agent: the label"
out=$(sa here --dry-run); check $? 0 "--dry-run here succeeds"
check "$(printf '%s\n' "$out" | sed -n 1p)" "label: org.regatta.orca-serve" "no key: the default label"
has "$out" "<key>Label</key><string>org.regatta.orca-serve</string>" "  and the plist carries it"
has "$out" "plist: $T/home/Library/LaunchAgents/org.regatta.orca-serve.plist" "  at the user's LaunchAgents path"
hasnt "$out" "previous label" "  and no previous-label line"
check "$(printf '%s\n' "$out" | grep -c 'launchctl bootout')" 1 "  and one bootout only (its own label), none for an older one"
printf '\n  \n  com.example.serve  \r\nignored.second.line\n' > "$T/cfg/wharf-runs/serve-label"
out=$(sa here --dry-run)
check "$(printf '%s\n' "$out" | sed -n 1p)" "label: com.example.serve" "key set: its first non-blank line, trimmed"
has "$out" "<key>Label</key><string>com.example.serve</string>" "  and the plist carries it"
hasnt "$out" "previous label" "  and still no previous-label line without its key"
has "$out" "+ launchctl bootstrap gui/$(id -u) $T/home/Library/LaunchAgents/com.example.serve.plist" "  and the bootstrap command names it"

echo "orca-serve-agent: the previous label"
echo "org.example.old" > "$T/cfg/wharf-runs/serve-label-previous"
out=$(sa here --dry-run)
has "$out" "previous label: org.example.old" "key set: the line is printed"
has "$out" "+ launchctl bootout gui/$(id -u)/org.example.old" "  its agent booted out"
has "$out" "+ rm -f $T/home/Library/LaunchAgents/org.example.old.plist" "  its plist removed"
echo "com.example.serve" > "$T/cfg/wharf-runs/serve-label-previous"
out=$(sa here --dry-run)
hasnt "$out" "previous label" "equal to the label: ignored, never booted out"
echo "org.example.old" > "$T/cfg/wharf-runs/serve-label-previous"
out=$(sa here --dry-run --remove)
has "$out" "+ launchctl bootout gui/$(id -u)/com.example.serve" "--remove: the agent booted out"
has "$out" "+ rm -f $T/home/Library/LaunchAgents/com.example.serve.plist" "  its plist removed"
has "$out" "+ launchctl bootout gui/$(id -u)/org.example.old" "  and the previous one too"
hasnt "$out" "launchctl bootstrap" "  and nothing started"

echo "orca-serve-agent: refusals, and nothing changed"
echo "bad label" > "$T/cfg/wharf-runs/serve-label-previous"
out=$(sa here --dry-run); check $? 2 "a previous label with a space: exit 2"
has "$out" "serve-label-previous is not a launchd label" "  and the line says so"
echo "org.example.old" > "$T/cfg/wharf-runs/serve-label-previous"
printf '\xef\xbb\xbfcom.bom.label\r\n' > "$T/cfg/wharf-runs/serve-label"
out=$(sa here --dry-run)
check "$(printf '%s\n' "$out" | sed -n 1p)" "label: com.bom.label" "a BOM and a CR: dropped"
printf 'com.\xc3\xa9x\n' > "$T/cfg/wharf-runs/serve-label"
out=$(LC_ALL=en_US.UTF-8 sa here --dry-run); check $? 2 "a non-ASCII label under a UTF-8 locale: exit 2"
echo "not a label" > "$T/cfg/wharf-runs/serve-label"
out=$(sa here --dry-run); check $? 2 "a label with a space: exit 2"
has "$out" "serve-label is not a launchd label" "  and the line says so"
echo "com.example.serve" > "$T/cfg/wharf-runs/serve-label"
out=$(sa here --frobnicate); check $? 2 "an unknown argument: exit 2"
out=$(sa); check $? 1 "no host: usage, exit 1"
[ ! -e "$T/home/Library" ]; check $? 0 "the dry runs wrote nothing under HOME"

echo "orca-serve-agent: another agent already serving"
H2="$T/home2"; mkdir -p "$H2/Library/LaunchAgents"
printf '<plist><dict><key>Label</key><string>net.other.serve</string><key>ProgramArguments</key><array><string>/Applications/Orca.app/Contents/Resources/bin/orca</string><string>serve</string></array></dict></plist>\n' > "$H2/Library/LaunchAgents/net.other.serve.plist"
out=$(env -u REGATTA_HOME ORCA_SERVE_UNAME=Darwin HOME="$H2" REGATTA_CONFIG="$T/cfg" bash "$M/bin/orca-serve-agent" here --dry-run 2>&1); check $? 2 "an orca serve agent under an unknown label: exit 2"
has "$out" "net.other.serve.plist already runs orca serve" "  and the line names it"
echo "net.other.serve" > "$T/cfg/wharf-runs/serve-label-previous"
out=$(env -u REGATTA_HOME ORCA_SERVE_UNAME=Darwin HOME="$H2" REGATTA_CONFIG="$T/cfg" bash "$M/bin/orca-serve-agent" here --dry-run 2>&1); check $? 0 "  named as the previous label: taken back instead"
has "$out" "+ launchctl bootout gui/$(id -u)/net.other.serve" "  its agent booted out"

echo "orca-serve-agent: Linux, the systemd user unit"
L="$T/linux"; LH="$L/home"; LB="$L/bin"; mkdir -p "$LH" "$LB"
log="$L/calls"; : > "$log"
# stand-ins: each logs its argv; loginctl answers the Linger value in $L/linger
for c in systemctl pkill screen; do printf '#!/bin/sh\necho "%s $*" >> "%s"\n' "$c" "$log" > "$LB/$c"; done
printf '#!/bin/sh\nexit 1\n' > "$LB/pgrep"
printf '#!/bin/sh\necho 192.0.2.51\n' > "$LB/tailscale"
printf '#!/bin/sh\nif [ "$1" = show-user ]; then cat "%s"; else echo "loginctl $*" >> "%s"; fi\n' "$L/linger" "$log" > "$LB/loginctl"
printf '#!/bin/sh\nif [ "$1" = status ]; then echo "{\\"state\\": \\"ready\\"}"; fi\n' > "$LB/orca-ide"
chmod +x "$LB"/*
echo no > "$L/linger"
lsa() { env -u REGATTA_HOME -u XDG_CONFIG_HOME -u XDG_RUNTIME_DIR HOME="$LH" REGATTA_CONFIG="$T/cfg" PATH="$LB:$PATH" \
  ORCA_SERVE_UNAME=Linux ORCA_SERVE_WRAPPER="${WRAP:-$L/no-wrapper}" bash "$M/bin/orca-serve-agent" "$@" 2>&1; }
units="$LH/.config/systemd/user"
out=$(lsa here --dry-run); check $? 0 "--dry-run here on Linux succeeds"
check "$(printf '%s\n' "$out" | sed -n 1p)" "unit: orca-serve.service" "  the unit is orca-serve.service, the serve-label keys unread"
has "$out" "unit file: $units/orca-serve.service" "  under the user's systemd dir"
has "$out" "ExecStart=$LB/orca-ide serve --pairing-address 192.0.2.51" "  no wrapper: orca-ide serve on the Tailscale address"
has "$out" "StandardOutput=null" "  output to null (the pairing link is a credential)"
has "$out" "StandardError=null" "  and errors too"
has "$out" "WantedBy=default.target" "  a unit of the user's default target"
has "$out" "+ loginctl enable-linger $(id -un)" "  linger off: turned on"
has "$out" "+ systemctl --user restart orca-serve.service" "  the unit restarted"
hasnt "$out" "launchctl" "  and no launchctl"
hasnt "$out" "Library" "  and no LaunchAgents path"
[ ! -e "$units" ]; check $? 0 "  and nothing written"
echo yes > "$L/linger"
out=$(lsa here --dry-run)
hasnt "$out" "enable-linger" "linger already on: left alone"

echo "orca-serve-agent: Linux, the guest's own unit"
printf '#!/bin/sh\n' > "$L/orca-serve-node"; chmod +x "$L/orca-serve-node"
out=$(WRAP="$L/orca-serve-node" lsa here --dry-run)
has "$out" "ExecStart=$L/orca-serve-node" "the guest's wrapper present: the unit runs it"
hasnt "$out" "--pairing-address" "  and leaves the address to it"
# the unit as the guest's cloud-init writes it: its content block, dedented, the wrapper at its real path.
# node/ is private until the wharf-runs scrub, so the public twin skips this case.
if [ -f "$M/node/agent.user-data.yaml" ]; then
  awk '/orca-serve.service$/ {f=1; next} f && /content: \|/ {c=1; next} c && !/^      / && !/^$/ {exit} c {sub(/^      /, ""); print}' \
    "$M/node/agent.user-data.yaml" > "$L/node.unit"
  printf '%s\n' "$out" | awk '/^\[Unit\]$/ {f=1} f {print} /^WantedBy=/ {exit}' | sed "s|$L/orca-serve-node|/usr/local/bin/orca-serve-node|" > "$L/agent.unit"
  [ -s "$L/node.unit" ] && diff "$L/node.unit" "$L/agent.unit" >/dev/null; check $? 0 "  the unit is the one the guest's cloud-init writes, line for line"
else echo "  --   the guest's unit: node/ not in this checkout, skipped"; fi

echo "orca-serve-agent: Linux, another unit serving, --remove"
mkdir -p "$units"
printf '[Service]\nExecStart=/opt/other/orca-ide serve --port 6768\n' > "$units/hand-orca.service"
out=$(lsa here --dry-run); check $? 2 "another unit running orca serve: exit 2"
has "$out" "hand-orca.service already runs orca serve" "  and the line names it"
rm "$units/hand-orca.service"
out=$(lsa here --dry-run --remove)
has "$out" "+ systemctl --user disable --now orca-serve.service" "--remove: the unit stopped and disabled"
has "$out" "+ rm -f $units/orca-serve.service" "  its file removed"
has "$out" "+ systemctl --user daemon-reload" "  and systemd told"

echo "orca-serve-agent: Linux, a real run against stand-ins"
echo no > "$L/linger"
out=$(lsa here); check $? 0 "the run succeeds"
has "$out" "ready under orca-serve.service" "  and says the server is ready"
has "$(cat "$units/orca-serve.service" 2>/dev/null)" "ExecStart=$LB/orca-ide serve --pairing-address 192.0.2.51" "  the unit written"
[ ! -e "$units/orca-serve.service.new" ]; check $? 0 "  no .new left behind"
calls=$(cat "$log")
has "$calls" "loginctl enable-linger $(id -un)" "  linger turned on"
has "$calls" "systemctl --user daemon-reload" "  systemd reloaded"
has "$calls" "systemctl --user enable orca-serve.service" "  the unit enabled"
has "$calls" "systemctl --user restart orca-serve.service" "  and restarted"

echo "orca-serve-agent: macOS login handover (desktop Orca vs serve)"
HO="$T/handover"; HB="$HO/bin"; mkdir -p "$HO/tmp" "$HB"
rm -f "$T/cfg/wharf-runs/serve-label" "$T/cfg/wharf-runs/serve-label-previous"
printf '#!/bin/sh\necho 192.0.2.51\n' > "$HB/tailscale"
chmod +x "$HB/tailscale"
dry_out=$(PATH="$HB:$PATH" sa here --dry-run)
printf '%s\n' "$dry_out" | awk '/^<\?xml/{f=1} f{print} /^<\/dict><\/plist>/{exit}' > "$HO/agent.plist"
python3 - "$HO/agent.plist" "$HO/script.sh" "$HO/argv.json" <<'PY'
import json, plistlib, re, sys
with open(sys.argv[1], "rb") as f:
    pl = plistlib.load(f)
pa = pl["ProgramArguments"]
assert pa[:2] == ["/bin/sh", "-c"], pa[:2]
assert pa[3] == "org.regatta.orca-serve", pa[3]
assert pa[4:8] == ["/Applications/Orca.app/Contents/Resources/bin/orca", "serve", "--supervise", "--pairing-address"] and len(pa) == 9 and bool(pa[8]), pa[4:]
joined = " ".join(str(a) for a in pa)
assert "orca" in joined.lower() and re.search(r"(^|\s)(--)?serve(\s|$)", joined), joined
with open(sys.argv[2], "w", encoding="utf-8") as f:
    f.write(pa[2] + "\n")
with open(sys.argv[3], "w", encoding="utf-8") as f:
    json.dump(pa, f)
PY
check $? 0 "generated plist parses cleanly and preserves serve_agent detection"
sh -n "$HO/script.sh"; check $? 0 "  extracted startup script passes sh -n"
hasnt "$(cat "$HO/script.sh")" "osascript" "  startup script never invokes osascript (no TCC Automation prompt)"
rc=1; if grep -qi 'orca' "$HO/agent.plist" && grep -q '<string>serve</string>' "$HO/agent.plist"; then rc=0; fi
check "$rc" 0 "  plist still matches orca-serve-agent's own duplicate-agent check"

# Stand-ins for running the extracted startup script on any OS: ps reads $HO/ps.out (removing the
# desktop line once $HO/quit-after polls happen after a quit signal), osascript logs and fails if
# ever invoked (the LaunchAgent must never call Apple Events / trigger a TCC Automation prompt),
# stub kill logs signals (never signals real pids), sleep logs, sysctl prints boot session UUID.
# The stand-in ps lists loginwindow only with -a, as macOS does (its real uid is root's), and prints a uid
# column when asked for one; $HO/other-login is another user's loginwindow line, uid column included.
cat > "$HB/ps" <<'STUB'
#!/bin/sh
all=0 uidcol=0
for a in "$@"; do
  case "$a" in (-*a*) all=1 ;; (*uid=*) uidcol=1 ;; esac
done
show() {
  [ -f "$1" ] || return 0
  if [ -f "$HO_DIR/other-login" ] && [ "$all$uidcol" = 11 ]; then cat "$HO_DIR/other-login"; fi
  LC_ALL=C awk -v all="$all" -v uidcol="$uidcol" -v uid="$(id -u)" '
    $2 ~ /\/loginwindow$/ && !all { next }
    uidcol { sub(/^ *[0-9]+/, "& " uid) }
    { print }' "$1"
}
if [ -f "$HO_DIR/ps-fail" ]; then exit 1; fi
if [ -f "$HO_DIR/quitting" ] && [ -f "$HO_DIR/quit-after" ]; then
  n=$(cat "$HO_DIR/polls" 2>/dev/null || echo 0)
  n=$((n + 1))
  echo "$n" > "$HO_DIR/polls"
  lim=$(cat "$HO_DIR/quit-after")
  if [ "$n" -ge "$lim" ]; then
    show "$HO_DIR/ps.after"
    exit 0
  fi
fi
show "$HO_DIR/ps.out"
STUB
cat > "$HB/osascript" <<'STUB'
#!/bin/sh
printf 'osascript %s\n' "$*" >> "$HO_DIR/calls"
exec python3 -c 'import time; time.sleep(30)'
STUB
cat > "$HB/stub-kill" <<'STUB'
#!/bin/sh
printf 'kill %s\n' "$*" >> "$HO_DIR/calls"
: > "$HO_DIR/quitting"
exit 0
STUB
cat > "$HB/sleep" <<'STUB'
#!/bin/sh
printf 'sleep %s\n' "$*" >> "$HO_DIR/calls"
exit 0
STUB
cat > "$HB/sysctl" <<'STUB'
#!/bin/sh
if [ -f "$HO_DIR/sysctl-fail" ]; then exit 1; fi
if [ "$1" = "-n" ] && [ "$2" = "kern.bootsessionuuid" ]; then
  cat "$HO_DIR/bootsessionuuid" 2>/dev/null || true
  exit 0
fi
exit 1
STUB
cat > "$HB/stub-orca" <<'STUB'
#!/bin/sh
printf 'orca %s\n' "$*" >> "$HO_DIR/calls"
printf 'lc_all=%s\n' "${LC_ALL-<unset>}" >> "$HO_DIR/calls"
exit 0
STUB
chmod +x "$HB"/*

run_start() {
  env -u ORCA_SERVE_LOGIN_ID -u ORCA_SERVE_STAMP "$@" \
    HOME="${HO_HOME:-$HO/usr}" PATH="$HB:/usr/bin:/bin" TMPDIR="$HO/tmp" HO_DIR="$HO" \
    ORCA_SERVE_KILL="$HB/stub-kill" ORCA_SERVE_QUIT_WAIT="${QUIT_WAIT:-4}" ORCA_SERVE_QUIT_STEP=0 \
    python3 -c 'import json, subprocess, sys
pa = json.load(open(sys.argv[1]))
pa[4] = sys.argv[2]
pa[8] = "192.0.2.51"
sys.exit(subprocess.run(pa).returncode)' "$HO/argv.json" "$HB/stub-orca"
}
reset_ho() {
  rm -rf "$HO/usr" "$HO/tmp"
  mkdir -p "$HO/usr/Library/Caches" "$HO/tmp"
  rm -f "$HO/calls" "$HO/quitting" "$HO/polls" "$HO/quit-after" "$HO/ps-fail" "$HO/sysctl-fail" "$HO/ps.out" "$HO/ps.after" "$HO/other-login"
  : > "$HO/calls"
  echo "11111111-2222-3333-4444-555555555555" > "$HO/bootsessionuuid"
}

# 1. App holding the profile at start -> sent polite SIGTERM directly (never osascript/TCC, never -9), then service exec'd
reset_ho
printf '  120 /System/Library/CoreServices/loginwindow.app/Contents/MacOS/loginwindow console\n 4200 /Applications/Orca.app/Contents/MacOS/Orca\n' > "$HO/ps.out"
printf '  120 /System/Library/CoreServices/loginwindow.app/Contents/MacOS/loginwindow console\n' > "$HO/ps.after"
echo 2 > "$HO/quit-after"
run_start; check $? 0 "app holding profile at start: exits 0 via exec"
calls=$(cat "$HO/calls")
has "$calls" "kill -TERM 4200" "  sends polite SIGTERM to desktop Orca pid"
hasnt "$calls" "osascript" "  never invokes osascript (no TCC Automation prompt)"
hasnt "$calls" "-9" "  never SIGKILL (-9)"
hasnt "$calls" "KILL" "  never SIGKILL (KILL)"
check "$(grep -c '^sleep ' "$HO/calls")" 1 "  waits bounded and exits early once the app is gone"
has "$calls" "orca serve --supervise --pairing-address 192.0.2.51" "  execs orca serve --supervise"

# 2. App reopened by loginwindow with -psn argument -> sent polite SIGTERM, never blocked by Apple Events
reset_ho
printf '  120 /System/Library/CoreServices/loginwindow.app/Contents/MacOS/loginwindow console\n 4201 /Applications/Orca.app/Contents/MacOS/Orca -psn_0_12345\n' > "$HO/ps.out"
printf '  120 /System/Library/CoreServices/loginwindow.app/Contents/MacOS/loginwindow console\n' > "$HO/ps.after"
echo 1 > "$HO/quit-after"
run_start; check $? 0 "app holding profile with -psn arg: exits 0 via exec"
calls=$(cat "$HO/calls")
has "$calls" "kill -TERM 4201" "  sends polite SIGTERM on desktop Orca pid"
hasnt "$calls" "osascript" "  never invokes osascript"
hasnt "$calls" "-9" "  never SIGKILL (-9)"
hasnt "$calls" "KILL" "  never SIGKILL (KILL)"
has "$calls" "orca serve --supervise --pairing-address 192.0.2.51" "  execs orca serve --supervise"

# 3. Service already serving (even with a desktop Orca window attached) -> untouched
reset_ho
printf '  120 /System/Library/CoreServices/loginwindow.app/Contents/MacOS/loginwindow console\n 4200 /Applications/Orca.app/Contents/MacOS/Orca\n 4300 /Applications/Orca.app/Contents/MacOS/Orca --serve --pairing-address 192.0.2.51\n' > "$HO/ps.out"
run_start; check $? 0 "service already serving (--serve + desktop window): exits 0"
calls=$(cat "$HO/calls")
hasnt "$calls" "osascript" "  does not ask desktop Orca to quit while service serves"
hasnt "$calls" "kill " "  does not signal Orca while service serves"
hasnt "$calls" "sleep " "  does not wait"
has "$calls" "orca serve --supervise --pairing-address 192.0.2.51" "  execs orca serve --supervise"

reset_ho
printf '  120 /System/Library/CoreServices/loginwindow.app/Contents/MacOS/loginwindow console\n 4200 /Applications/Orca.app/Contents/MacOS/Orca\n 4301 /Applications/Orca.app/Contents/MacOS/Orca /Applications/Orca.app/Contents/Resources/app.asar/out/cli/index.js serve --supervise\n' > "$HO/ps.out"
run_start; check $? 0 "service already serving (supervisor running): exits 0"
calls=$(cat "$HO/calls")
hasnt "$calls" "osascript" "  does not quit desktop Orca when another serve supervisor runs"
hasnt "$calls" "kill " "  does not signal"

# 4. No Orca at all (with CLI calls, terminal-host daemon-entry.js, helper processes, shell quoting path, and non-UTF-8 bytes)
reset_ho
printf '  120 /System/Library/CoreServices/loginwindow.app/Contents/MacOS/loginwindow console\n 4401 /Applications/Orca.app/Contents/MacOS/Orca /Applications/Orca.app/Contents/Resources/app.asar/out/cli/index.js status --json\n 4402 /Applications/Orca.app/Contents/MacOS/Orca --type=renderer\n 4403 /Applications/Orca.app/Contents/Frameworks/Orca Helper.app/Contents/MacOS/Orca Helper\n 4404 zsh -c /Applications/Orca.app/Contents/MacOS/Orca\n 4405 /usr/bin/other odd\377byte\n 4406 /Applications/Orca.app/Contents/MacOS/Orca /Applications/Orca.app/Contents/Resources/app.asar/out/main/daemon-entry.js --socket /tmp/terminal-host-1.sock\n 4407 /Applications/Orca.app/Contents/MacOS/Orca /Applications/Orca.app/Contents/Resources/app.asar.unpacked/out/main/daemon-entry.js --socket /tmp/terminal-host-2.sock\n' > "$HO/ps.out"
run_start; check $? 0 "no desktop Orca at all (including daemon-entry.js): exits 0"
calls=$(cat "$HO/calls")
hasnt "$calls" "osascript" "  no AppleScript when only CLI/helpers/daemon-entry.js run"
hasnt "$calls" "kill " "  never signals daemon-entry.js worker terminal host"
hasnt "$calls" "sleep " "  no wait when no desktop Orca runs"
has "$calls" "orca serve --supervise --pairing-address 192.0.2.51" "  execs orca serve --supervise"

# 5. App refuses to quit within the bound -> bounded wait, never kill -9, still execs service
reset_ho
printf '  120 /System/Library/CoreServices/loginwindow.app/Contents/MacOS/loginwindow console\n 4500 /Applications/Orca.app/Contents/MacOS/Orca\n' > "$HO/ps.out"
QUIT_WAIT=3 run_start; check $? 0 "app refusing to quit within bound: still exits 0 via exec"
calls=$(cat "$HO/calls")
check "$(grep -c '^kill ' "$HO/calls")" 1 "  sent polite SIGTERM once"
has "$calls" "kill -TERM 4500" "  targeted desktop Orca pid with SIGTERM"
hasnt "$calls" "osascript" "  never invoked osascript"
check "$(grep -c '^sleep ' "$HO/calls")" 3 "  stopped after the bound (3 steps)"
hasnt "$calls" "-9" "  never escalated to kill -9"
hasnt "$calls" "KILL" "  never escalated to SIGKILL"
has "$calls" "orca serve --supervise --pairing-address 192.0.2.51" "  still execs orca serve --supervise to stand by"

# 6. Stamp lives in Library/Caches (created if absent, survives TMPDIR cleanup); later KeepAlive respawns and transient
#    ps/sysctl failures never overwrite it or quit desktop Orca; next reboot (new bootsessionuuid) runs again
reset_ho
rm -rf "$HO/usr/Library"
printf '  120 /System/Library/CoreServices/loginwindow.app/Contents/MacOS/loginwindow console\n' > "$HO/ps.out"
run_start; check $? 0 "first start at login (no Orca): creates Library/Caches and records login stamp"
stamp_cache="$HO/usr/Library/Caches/orca-serve-login.org.regatta.orca-serve"
stamp_tmp="$HO/tmp/orca-serve-login.org.regatta.orca-serve"
rc=1; if [ -f "$stamp_cache" ]; then rc=0; fi; check "$rc" 0 "  writes login stamp under Library/Caches"
rc=1; if [ ! -e "$stamp_tmp" ]; then rc=0; fi; check "$rc" 0 "  does not write stamp into TMPDIR when Library/Caches is available"
check "$(cat "$stamp_cache")" "11111111-2222-3333-4444-555555555555-120" "  stamp records bootsessionuuid and loginwindow pid"
# Another user's loginwindow (fast user switching) listed first is never taken for this login's
rm -f "$stamp_cache"
printf '   99 %s /System/Library/CoreServices/loginwindow.app/Contents/MacOS/loginwindow console\n' "$(($(id -u) + 1))" > "$HO/other-login"
run_start; check $? 0 "another user logged in too: exits 0"
check "$(cat "$stamp_cache")" "11111111-2222-3333-4444-555555555555-120" "  stamp records this user's loginwindow pid"
rm -f "$HO/other-login"
rm -f "$HO/tmp"/orca-serve-login.*
: > "$HO/calls"
printf '  120 /System/Library/CoreServices/loginwindow.app/Contents/MacOS/loginwindow console\n 4600 /Applications/Orca.app/Contents/MacOS/Orca\n' > "$HO/ps.out"
run_start; check $? 0 "later KeepAlive respawn in same login session (even after TMPDIR purge): exits 0"
calls=$(cat "$HO/calls")
hasnt "$calls" "osascript" "  never quits desktop Orca opened later in the session"
hasnt "$calls" "kill " "  never signals desktop Orca opened later in the session"
has "$calls" "orca serve --supervise --pairing-address 192.0.2.51" "  execs orca serve --supervise"
# Transient mid-session ps failure -> leaves stamp untouched, does not trigger handover on this or next respawn
: > "$HO/calls"
: > "$HO/ps-fail"
run_start; check $? 0 "mid-session transient ps failure: exits 0"
check "$(cat "$stamp_cache")" "11111111-2222-3333-4444-555555555555-120" "  stamp stays intact on ps failure"
hasnt "$(cat "$HO/calls")" "kill " "  no quit during ps failure"
rm -f "$HO/ps-fail"
: > "$HO/calls"
run_start; check $? 0 "healthy respawn after transient ps failure: exits 0"
hasnt "$(cat "$HO/calls")" "kill " "  still never quits desktop Orca after ps recovers"
# Transient ps output missing loginwindow -> incomplete login_id, leaves stamp untouched, no quit
: > "$HO/calls"
printf ' 4600 /Applications/Orca.app/Contents/MacOS/Orca\n' > "$HO/ps.out"
run_start; check $? 0 "mid-session ps missing loginwindow: exits 0"
check "$(cat "$stamp_cache")" "11111111-2222-3333-4444-555555555555-120" "  stamp stays intact when loginwindow is absent"
hasnt "$(cat "$HO/calls")" "kill " "  no quit when loginwindow pid is missing"
# Transient mid-session sysctl failure -> incomplete login_id, leaves stamp untouched, no quit
: > "$HO/calls"
printf '  120 /System/Library/CoreServices/loginwindow.app/Contents/MacOS/loginwindow console\n 4600 /Applications/Orca.app/Contents/MacOS/Orca\n' > "$HO/ps.out"
: > "$HO/sysctl-fail"
run_start; check $? 0 "mid-session transient sysctl failure: exits 0"
check "$(cat "$stamp_cache")" "11111111-2222-3333-4444-555555555555-120" "  stamp stays intact on sysctl failure"
hasnt "$(cat "$HO/calls")" "kill " "  no quit during sysctl failure"
rm -f "$HO/sysctl-fail"
# Reboot (new bootsessionuuid) -> runs handover again
: > "$HO/calls"
echo "AAAAAAAA-BBBB-CCCC-DDDD-EEEEEEEEEEEE" > "$HO/bootsessionuuid"
printf '  120 /System/Library/CoreServices/loginwindow.app/Contents/MacOS/loginwindow console\n' > "$HO/ps.after"
echo 1 > "$HO/quit-after"
run_start; check $? 0 "after reboot (new bootsessionuuid): runs login handover again"
has "$(cat "$HO/calls")" "kill -TERM 4600" "  quits reopened desktop Orca after reboot"
hasnt "$(cat "$HO/calls")" "osascript" "  never invokes osascript after reboot"
check "$(cat "$stamp_cache")" "AAAAAAAA-BBBB-CCCC-DDDD-EEEEEEEEEEEE-120" "  updates stamp to new boot session"

# On a real Mac whose console login is this user, the script's own lookup, with the system ps, finds loginwindow
if [ "$(uname -s)" = Darwin ] && [ "$(stat -f %u /dev/console)" = "$(id -u)" ] && [ "$(id -u)" != 0 ]; then
  lookup=$(sed -n 's/^  \(lw=.*\)$/\1/p' "$HO/script.sh")
  lw=$(PATH=/usr/bin:/bin:/usr/sbin:/sbin /bin/sh -c "$lookup"'; printf %s "$lw"')
  rc=1; case "$lw" in (""|*[!0-9]*) ;; (*) rc=0 ;; esac
  check "$rc" 0 "the system ps: the startup script finds this login's loginwindow"
fi

# 7. ps fails -> fails safe (quits nothing, still execs service)
reset_ho
: > "$HO/ps-fail"
run_start; check $? 0 "ps failure: fails safe and exits 0 via exec"
calls=$(cat "$HO/calls")
hasnt "$calls" "osascript" "  does not quit anything when ps fails"
hasnt "$calls" "kill " "  does not signal anything when ps fails"
has "$calls" "orca serve --supervise --pairing-address 192.0.2.51" "  still execs orca serve --supervise"

# 8. Locale is preserved across exec (LC_ALL=C never leaks to orca serve or its children)
reset_ho
printf '  120 /System/Library/CoreServices/loginwindow.app/Contents/MacOS/loginwindow console\n 4700 /usr/bin/other odd\377byte\n' > "$HO/ps.out"
run_start LC_ALL=en_US.UTF-8; check $? 0 "preserves LC_ALL=en_US.UTF-8 across exec"
has "$(cat "$HO/calls")" "lc_all=en_US.UTF-8" "  orca serve inherits caller's LC_ALL=en_US.UTF-8"
reset_ho
printf '  120 /System/Library/CoreServices/loginwindow.app/Contents/MacOS/loginwindow console\n' > "$HO/ps.out"
run_start -u LC_ALL; check $? 0 "preserves unset LC_ALL across exec"
has "$(cat "$HO/calls")" "lc_all=<unset>" "  orca serve inherits unset LC_ALL (not C)"

# 9. Unwritable stamp path -> fails safe (never risks repeated quits on KeepAlive respawns)
reset_ho
printf '  120 /System/Library/CoreServices/loginwindow.app/Contents/MacOS/loginwindow console\n 4800 /Applications/Orca.app/Contents/MacOS/Orca\n' > "$HO/ps.out"
run_start "ORCA_SERVE_STAMP=$HO/no-such-dir/stamp"; check $? 0 "unwritable stamp path: fails safe and exits 0 via exec"
calls=$(cat "$HO/calls")
hasnt "$calls" "osascript" "  does not quit desktop Orca when stamp cannot be persisted"
hasnt "$calls" "kill " "  does not signal desktop Orca when stamp cannot be persisted"
has "$calls" "orca serve --supervise --pairing-address 192.0.2.51" "  still execs orca serve --supervise"
exit $fails
