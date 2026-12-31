#!/usr/bin/env bash
# Tests for bin/check — scratch checkouts whose check lines run tiny scripts.   bash modules/wharf-runs/tests/test_check.sh
# --ci (by hand; wharf-runs' check.sh passes no flag) runs only the CI scope and workflow cases, without the
# local line's and process tests.
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"   # the module's bin/ (B7: the suites moved to tests/)
T=$(cd "$(mktemp -d)" && pwd -P); trap 'kill $(jobs -p) 2>/dev/null; rm -rf "$T"' EXIT
fails=0
# this suite runs inside unattended /finish runs too; its cases set CLAUDE_UNATTENDED themselves
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS TURN_RELEASE CLAUDE_PID CLAUDE_CODE_SESSION_ID
# A hand run of check.sh may set this flag; nested fixtures select their own share.
unset WHARF_RUNS_SKIP_LINUX_OK
# PyYAML, installed per user on the Macs (the workflow cases read check.yml with it): keep its site when HOME moves
export PYTHONUSERBASE="${PYTHONUSERBASE:-$(python3 -m site --user-base)}"
export HOME="$T/home" REGATTA_CONFIG="$T/config" CLAUDE_CONFIG_DIR="$T/claude"
mkdir -p "$HOME"
export CHECK_LOGS="$T/logs" CHECK_PASS_TTL=0   # the memory off; its own cases turn it on
# wait up to 10 s for a condition
until_() { local i; for i in $(seq 1 50); do eval "$1" && return 0; sleep 0.2; done; return 1; }

# a checkout: AGENTS.md's check line, then the scripts it runs
mk() {
  local d="$T/$1"; shift; mkdir -p "$d"
  printf '# x\n\n- check: `%s` — a description after the code\n' "$1" > "$d/AGENTS.md"
  cat > "$d/ok.sh" <<'EOF'
echo "ok ran in $PWD"
EOF
  cat > "$d/fail.sh" <<'EOF'
echo "about to fail" >&2; exit 3
EOF
  cat > "$d/third.sh" <<'EOF'
#!/usr/bin/env bash
echo "third $*"
EOF
  chmod +x "$d/third.sh"
  # turn.sh: records who ran when, then holds until released or for $HOLD seconds
  cat > "$d/turn.sh" <<'EOF'
echo "${WHO:-?} start" >> "$ORDER"; echo $$ > "$ORDER.$WHO.pid"
if [ -n "${TURN_RELEASE:-}" ]; then
  while [ ! -f "$TURN_RELEASE" ]; do sleep 0.1; done
else
  sleep "${HOLD:-1}"
fi
echo "${WHO:-?} end" >> "$ORDER"
EOF
  echo "$d"
}

case "${1:-}" in --ci|"") ;; *) echo "usage: $0 [--ci]" >&2; exit 2 ;; esac
if [ "${1:-}" != --ci ]; then
echo "summary form and exit codes"
A=$(mk a 'bash ok.sh && bash fail.sh && ./third.sh --flag')
o=$("$B/check" --local "$A" --out "$T/r1"); rc=$?
check "$rc" "1" "a failed script: exit 1"
check "$(echo "$o" | head -1)" "logs: $T/r1" "the log folder is the first line printed"
check "$(sed -n 1p "$T/r1/summary" | sed -E 's/^[0-2][0-9]:[0-5][0-9] rc=0 [0-9]+s bash ok\.sh$/FORM/')" "FORM" "a line: time, rc, seconds, command"
check "$(sed -n 2p "$T/r1/summary" | sed -E 's/^.* (rc=[0-9]+) [0-9]+s (.*)$/\1 \2/')" "rc=3 bash fail.sh" "the script's own exit code"
check "$(sed -n 3p "$T/r1/summary" | sed -E 's/^.* (rc=[0-9]+) [0-9]+s (.*)$/\1 \2/')" "rc=0 ./third.sh --flag" "a command with arguments, whole"
check "$(tail -1 "$T/r1/summary")" "DONE 2/3" "then DONE passed/total"
check "$(wc -l < "$T/r1/summary" | tr -d ' ')" "4" "one line per script, one DONE"
check "$(ls "$T/r1" | tr '\n' ' ')" "01-ok.sh.log 02-fail.sh.log 03-third.sh.log summary " "one log per script, in order"
check "$(cat "$T/r1/02-fail.sh.log")" "about to fail" "a log holds the script's stderr"
check "$(cat "$T/r1/01-ok.sh.log")" "ok ran in $(cd "$A" && pwd -P)" "scripts run in the checkout"
G=$(mk g 'bash ok.sh && ./third.sh')
"$B/check" --local "$G" > "$T/g.out"; check "$?" "0" "every script passed: exit 0"
check "$(tail -1 "$T/g.out")" "DONE 2/2" "DONE on stdout too"
case "$(head -1 "$T/g.out")" in "logs: $T/logs/g-"*) r=default ;; *) r="$(head -1 "$T/g.out")" ;; esac
check "$r" "default" "default log folder: \$CHECK_LOGS/<checkout>-<stamp>-<pid>"

echo "where the repo declares CI, no whole line runs here unless a person says why (checks-ci-only, 2026-12-22)"
LCI=$(mk ci-local 'bash ok.sh && ./third.sh')
mkdir -p "$LCI/.github/ci"
printf '%s\n' 'bash ok.sh' './third.sh' > "$LCI/.github/ci/line"
mkdir -p "$LCI/.github/workflows"; printf 'on: [pull_request]\n' > "$LCI/.github/workflows/check.yml"
echo '{"required_status_checks": {"contexts": ["check"]}}' > "$LCI/.github/main-protection.json"
( cd "$LCI" && git init -q -b main && git add -A && git -c user.name=t -c user.email=t@t commit -qm base \
  && git remote add origin https://github.com/example/checks.git && git update-ref refs/remotes/origin/main HEAD )
check "$("$B/check" "$LCI" --road)" "ci" "--road: its PR's CI is the road"
for local_arg in --local --full --fresh; do
  "$B/check" "$LCI" "$local_arg" --out "$T/ci-local-${local_arg#--}" > "$T/ci-local.out" 2>&1
  check "$?" "2" "attended $local_arg without --only or a reason: refused"
  check "$(grep -c 'modules/wharf-runs/bin/check' "$T/ci-local.out")" "1" "…names the CI check command"
  check "$(grep -c -- '--local-why' "$T/ci-local.out")" "1" "…names the reason flag"
  check "$(grep -c '^REFUSED ' "$T/ci-local-${local_arg#--}/summary")" "1" "…the summary ends the refused run"
done
for marker in CLAUDE_UNATTENDED REGATTA_UNATTENDED; do
  env "$marker=dispatch" "$B/check" "$LCI" --local --fresh --out "$T/ci-local-un" > "$T/ci-local.out" 2>&1
  check "$?:$(grep -c "this repo's checks run on CI" "$T/ci-local.out")" "2:1" "unattended ($marker): the same refusal"
  env "$marker=dispatch" "$B/check" "$LCI" --local-why 'nobody is here' --out "$T/ci-local-un2" > "$T/ci-local.out" 2>&1
  check "$?:$(grep -c "a person's word, never an unattended run's" "$T/ci-local.out")" "2:1" "…and --local-why is no unattended run's"
done
"$B/check" "$LCI" --local --only ok.sh --out "$T/ci-local-only" > "$T/ci-local.out" 2>&1
check "$?:$(grep -c "$(sed -n 's/^ON_CI = "\([^"]*\)".*/\1/p' "$B/main_red.py" | grep .)" "$T/ci-local.out")" "2:1" "--only of a command CI runs is a whole suite: refused, in the words main_red.py reads"
mkdir -p "$LCI/tests"; echo 'echo "ok one"' > "$LCI/tests/test_one.sh"
"$B/check" "$LCI" --only tests/test_one.sh --out "$T/ci-local-one" > /dev/null
check "$?:$(tail -1 "$T/ci-local-one/summary")" "0:DONE 1/1" "--only of one test file runs it here"
check "$(cut -d' ' -f4- "$T/ci-local-one/summary" | head -1)" "bash tests/test_one.sh" "…and nothing else"
# a stand-in a dispatched run wears stays off the file it runs; a caller's own names, whole or one alone, stay
echo 'echo "${GIT_AUTHOR_NAME:-none} ${GIT_COMMITTER_EMAIL:-none}"' > "$LCI/tests/test_who.sh"
who() { env GIT_AUTHOR_NAME="$1" GIT_COMMITTER_NAME="$1" GIT_AUTHOR_EMAIL="$2" GIT_COMMITTER_EMAIL="$2" "$B/check" "$LCI" --only tests/test_who.sh --out "$T/who-$1" > /dev/null; cat "$T/who-$1/"*.log; }
check "$(who node node@node):$(who ann ann@b)" "none none:ann ann@b" "--only: a worn stand-in identity is not the test file's, a caller's own is"
rm -f "$LCI/tests/test_who.sh"
# check --only launcher sentinel (suite-job-guard): a targeted file that calls launchctl bootstrap without a stub
# fails naming the call and never reaches the launcher standing behind the sentinel; a read verb still passes through.
mkdir -p "$T/only-behind"
printf '#!/bin/sh\nprintf "%%s\\n" "$*" >> "%s/only-behind.calls"\necho "standin $*"\n' "$T" > "$T/only-behind/launchctl"
chmod +x "$T/only-behind/launchctl"
printf '%s\n' 'launchctl bootstrap gui/501 /tmp/only-leak.plist || true' > "$LCI/tests/test_launch_leak.sh"
printf '%s\n' 'launchctl print gui/501/only-probe' > "$LCI/tests/test_launch_read.sh"
only_path=""; _oifs="$IFS"; IFS=:
for _d in $PATH; do [ -n "${_LAUNCHER_SENTINEL:-}" ] && [ "$_d" = "$_LAUNCHER_SENTINEL/bin" ] && continue; only_path="${only_path:+$only_path:}$_d"; done
IFS="$_oifs"
rm -f "$T/only-behind.calls"
env -u _LAUNCHER_SENTINEL PATH="$T/only-behind:$only_path" "$B/check" "$LCI" --only tests/test_launch_leak.sh --out "$T/only-leak" > "$T/only-leak.out" 2>&1; rc=$?
check "$rc:$(tail -1 "$T/only-leak/summary"):$([ -f "$T/only-behind.calls" ] && echo reached || echo clean)" "1:DONE 0/1:clean" \
  "--only: unstubbed launchctl bootstrap fails and never reaches the launcher behind the sentinel"
check "$(grep -c 'launchctl bootstrap gui/501 /tmp/only-leak.plist' "$T/only-leak/summary"):$(grep -c 'launchctl bootstrap gui/501 /tmp/only-leak.plist' "$T/only-leak/"*.log)" "1:1" \
  "…summary and log name the refused launchctl bootstrap call"
rm -f "$T/only-behind.calls"
printf 'export PATH="%s:$PATH"\n' "$T/only-behind" > "$T/only-bashenv"
env -u _LAUNCHER_SENTINEL BASH_ENV="$T/only-bashenv" PATH="$T/only-behind:$only_path" "$B/check" "$LCI" --only tests/test_launch_leak.sh --out "$T/only-benv" > "$T/only-benv.out" 2>&1; rc=$?
check "$rc:$([ -f "$T/only-behind.calls" ] && echo reached || echo clean)" "1:clean" "--only: a BASH_ENV file that prepends to PATH does not put the real launcher ahead of the sentinel"
rm -f "$T/only-behind.calls"
mkdir -p "$T/only-relcwd/reltmp"
(cd "$T/only-relcwd" && env -u _LAUNCHER_SENTINEL TMPDIR=reltmp PATH="$T/only-behind:$only_path" "$B/check" "$LCI" --only tests/test_launch_leak.sh --out "$T/only-rel-leak") > "$T/only-rel-leak.out" 2>&1; rc=$?
check "$rc:$(tail -1 "$T/only-rel-leak/summary"):$([ -f "$T/only-behind.calls" ] && echo reached || echo clean):$(grep -c 'launchctl bootstrap gui/501 /tmp/only-leak.plist' "$T/only-rel-leak/summary")" "1:DONE 0/1:clean:1" \
  "--only: relative TMPDIR from a sibling cwd still refuses launchctl bootstrap without reaching the launcher behind the sentinel"
rm -f "$T/only-behind.calls"
env -u _LAUNCHER_SENTINEL PATH="$T/only-behind:$only_path" "$B/check" "$LCI" --only tests/test_launch_read.sh --out "$T/only-read" > "$T/only-read.out" 2>&1; rc=$?
check "$rc:$(tail -1 "$T/only-read/summary"):$(grep -c '^print gui/501/only-probe$' "$T/only-behind.calls" 2>/dev/null || echo 0)" "0:DONE 1/1:1" \
  "--only: read verb (launchctl print) passes through to the launcher behind the sentinel"
# Surviving background grandchildren must be drained before reading/truncating sentinel calls or removing the sentinel dir.
gc_pid_gone() {
  python3 -c '
import os, subprocess, sys
pid = sys.argv[1].strip()
if not pid: print(0); sys.exit(0)
try:
    os.kill(int(pid), 0)
except ProcessLookupError:
    print(1); sys.exit(0)
except OSError:
    pass
r = subprocess.run(["ps", "-o", "stat=", "-p", pid], capture_output=True, text=True, errors="replace")
st = r.stdout.strip() if r.returncode == 0 else "LIVE"
print(int(not st or st.startswith(("Z", "X"))))
' "$1"
}
cat > "$LCI/tests/test_gc_bg.sh" <<SH
(sleep 15; launchctl bootstrap gui/501 /tmp/bg-leak.plist) </dev/null >/dev/null 2>&1 &
echo "\$!" > "$T/gc-bg.pid"
SH
rm -f "$T/only-behind.calls" "$T/gc-bg.pid"
env -u _LAUNCHER_SENTINEL PATH="$T/only-behind:$only_path" "$B/check" "$LCI" --only tests/test_gc_bg.sh --out "$T/only-gc-bg" > "$T/only-gc-bg.out" 2>&1; rc=$?
check "$rc:$(tail -1 "$T/only-gc-bg/summary"):$([ -f "$T/only-behind.calls" ] && echo reached || echo clean):$(gc_pid_gone "$(cat "$T/gc-bg.pid" 2>/dev/null)")" "0:DONE 1/1:clean:1" \
  "--only: surviving background grandchild is drained before sentinel removal so it never reaches the real launcher"
cat > "$LCI/tests/test_gc_stubborn.sh" <<SH
(trap '' TERM; sleep 0.25; launchctl bootstrap gui/501 /tmp/stubborn-bg-leak.plist || true; sleep 15) </dev/null >/dev/null 2>&1 &
echo "\$!" > "$T/gc-stub.pid"
SH
rm -f "$T/only-behind.calls" "$T/gc-stub.pid"
env -u _LAUNCHER_SENTINEL PATH="$T/only-behind:$only_path" "$B/check" "$LCI" --only tests/test_gc_stubborn.sh --out "$T/only-gc-stub" > "$T/only-gc-stub.out" 2>&1; rc=$?
check "$rc:$(tail -1 "$T/only-gc-stub/summary"):$([ -f "$T/only-behind.calls" ] && echo reached || echo clean):$(gc_pid_gone "$(cat "$T/gc-stub.pid" 2>/dev/null)"):$(grep -c 'launchctl bootstrap gui/501 /tmp/stubborn-bg-leak.plist' "$T/only-gc-stub/summary")" "1:DONE 0/1:clean:1:1" \
  "--only: TERM-ignoring grandchild hitting the sentinel during drain fails this command and is killed before sentinel removal"
_SL_ABS="$(CDPATH= cd -- "$(dirname -- "$_SL")" && pwd -P)/$(basename -- "$_SL")"
cat > "$LCI/tests/test_gc_wrapped.sh" <<EOF
#!/usr/bin/env bash
set -u
. "$_SL_ABS" || exit 2
type launcher_sentinel_wrap >/dev/null 2>&1 && launcher_sentinel_wrap "wrapped's check" "\$0" \${1+"\$@"} || exit 2
(sleep 15; launchctl bootstrap gui/501 /tmp/mod-bg-leak.plist) </dev/null >/dev/null 2>&1 &
echo "\$!" > "$T/gc-wrap.pid"
EOF
rm -f "$T/only-behind.calls" "$T/gc-wrap.pid"
env -u _LAUNCHER_SENTINEL PATH="$T/only-behind:$only_path" "$B/check" "$LCI" --only tests/test_gc_wrapped.sh --out "$T/only-gc-wrap" > "$T/only-gc-wrap.out" 2>&1; rc=$?
check "$rc:$(tail -1 "$T/only-gc-wrap/summary"):$([ -f "$T/only-behind.calls" ] && echo reached || echo clean):$(gc_pid_gone "$(cat "$T/gc-wrap.pid" 2>/dev/null)")" "0:DONE 1/1:clean:1" \
  "--only: a launcher_sentinel_wrap script with a surviving grandchild is still drained by bin/check"
GC2=$(mk gc2 'bash gc1.sh && bash gc2.sh')
cat > "$GC2/gc1.sh" <<'EOF'
(trap 'kill "$_s" 2>/dev/null || true; launchctl bootstrap gui/501 /tmp/gc1-blame.plist || true; exit 0' TERM; sleep 15 & _s=$!; wait "$_s") </dev/null >/dev/null 2>&1 &
EOF
echo 'echo innocent-ok' > "$GC2/gc2.sh"
rm -f "$T/only-behind.calls"
env -u _LAUNCHER_SENTINEL PATH="$T/only-behind:$only_path" "$B/check" --local "$GC2" --out "$T/gc-two" > "$T/gc-two.out" 2>&1; rc=$?
check "$rc:$(tail -1 "$T/gc-two/summary"):$([ -f "$T/only-behind.calls" ] && echo reached || echo clean):$(grep -c 'rc=1 .*bash gc1.sh.*gc1-blame.plist' "$T/gc-two/summary"):$(grep -c 'rc=0 .*bash gc2.sh$' "$T/gc-two/summary")" "1:DONE 1/2:clean:1:1" \
  "--local: a surviving grandchild from command 1 is drained and blamed on command 1, never innocent command 2"
# …while a server the first command leaves for the second still answers it, and is ended with the last command
SVC=$(mk svc 'bash up.sh && bash use.sh')
cat > "$SVC/up.sh" <<SH
sleep 60 </dev/null >/dev/null 2>&1 &
echo "\$!" > "$T/svc.pid"
SH
printf 'kill -0 "$(cat "%s/svc.pid")"\n' "$T" > "$SVC/use.sh"
env -u _LAUNCHER_SENTINEL PATH="$T/only-behind:$only_path" "$B/check" --local "$SVC" --out "$T/svc-out" > "$T/svc.out" 2>&1; rc=$?
check "$rc:$(tail -1 "$T/svc-out/summary"):$(gc_pid_gone "$(cat "$T/svc.pid" 2>/dev/null)")" "0:DONE 2/2:1" \
  "--local: what one command leaves running serves the next, and ends after the last"
check "$(cut -f1,3 "$T/gc-two/.check-commands.tsv" | tr '\t\n' ' ;')" "1 bash gc1.sh;0 bash gc2.sh;" \
  "…and a late launcher call turns its own command's recorded result to a failure"
check "$(grep -c ' rc=' "$T/gc-two/summary")" "2" "…on that command's own summary line, never one more"
# a late call too long to hand to a program as one argument (Linux: 128 KB) still leaves its refusal in the summary
GC3=$(mk gc3 'bash gc1.sh && bash gc2.sh')
sed 's/launchctl bootstrap gui.501 .tmp.gc1-blame.plist/a=$(printf "%070000d" 0); launchctl bootstrap "$a" "$a" "$a"/' "$GC2/gc1.sh" > "$GC3/gc1.sh"
cp "$GC2/gc2.sh" "$GC3/gc2.sh"
env -u _LAUNCHER_SENTINEL PATH="$T/only-behind:$only_path" "$B/check" --local "$GC3" --out "$T/gc-long" > "$T/gc-long.out" 2>&1
for d in gc-two only-leak gc-long; do python3 -B - "$B" "$T/$d" <<'PY'
import pathlib, sys
sys.path.insert(0, sys.argv[1])
import check_compare
r = check_compare.Run.read(pathlib.Path(sys.argv[2]))
print(r.red(), [(c, w.split(":")[0]) for c, w in r.no_verdict if c != "CI"])
PY
done > "$T/sentinel-read" 2>&1
check "$(grep -c 'a launcher call was refused' "$T/sentinel-read"):$(grep -c 'not recorded' "$T/sentinel-read")" "3:0" \
  "--main-red's reader names a refused launcher call, late, over-long or not, and never calls its log unrecorded"
cat > "$LCI/tests/test_gc_term.sh" <<SH
(sleep 0.35; launchctl bootstrap gui/501 /tmp/stop-all-leak.plist) </dev/null >/dev/null 2>&1 &
: > "$T/gc-term.ready"
sleep 10
SH
rm -f "$T/only-behind.calls" "$T/gc-term.ready"
stop_res=$(python3 -c '
import os, signal, subprocess, sys, time
chk, lci, out_d, ready_f, behind_f, path = sys.argv[1:7]
env = dict(os.environ, PATH=path)
env.pop("_LAUNCHER_SENTINEL", None)
p = subprocess.Popen([chk, lci, "--only", "tests/test_gc_term.sh", "--out", out_d], env=env,
                     stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
ready = False
try:
    end = time.monotonic() + 10.0
    while time.monotonic() < end:
        if os.path.exists(ready_f):
            ready = True
            break
        time.sleep(0.02)
    if ready:
        os.kill(p.pid, signal.SIGTERM)
        p.communicate(timeout=20)
finally:
    if p.poll() is None:
        try: os.killpg(p.pid, signal.SIGKILL)
        except OSError: pass
        try: p.communicate(timeout=2)
        except Exception: pass
time.sleep(0.6)
summ = open(out_d + "/summary").read() if os.path.exists(out_d + "/summary") else ""
intr = "INTERRUPTED" in summ
print(f"{int(ready)}:{p.returncode}:{int(intr)}:{int(os.path.exists(behind_f))}")
' "$B/check" "$LCI" "$T/gc-term-out" "$T/gc-term.ready" "$T/only-behind.calls" "$T/only-behind:$only_path" 2>&1)
check "$stop_res" "1:143:1:0" \
  "--only: SIGTERM to bin/check drains surviving descendants before removing the sentinel"
rm -f "$LCI/tests/test_launch_leak.sh" "$LCI/tests/test_launch_read.sh" "$LCI/tests/test_gc_bg.sh" "$LCI/tests/test_gc_stubborn.sh" "$LCI/tests/test_gc_wrapped.sh" "$LCI/tests/test_gc_term.sh"
"$B/check" "$LCI" --local-why 'reproduce a runner-only failure' --full --fresh --out "$T/ci-local-why" > "$T/ci-local-why.out"
check "$?:$(tail -1 "$T/ci-local-why/summary")" "0:DONE 2/2" "--local-why selects the local road, including --full --fresh"
check "$(grep -c '^check: local — reproduce a runner-only failure$' "$T/ci-local-why/summary")" "1" "the reason is logged in the summary"
check "$(grep -c '^check: local — reproduce a runner-only failure$' "$T/ci-local-why.out")" "1" "…and on stdout"
"$B/check" "$LCI" --local-why > /dev/null 2>&1
check "$?" "2" "--local-why without text is refused"
"$B/check" "$LCI" --local-why --out "$T/ci-local-bad" > /dev/null 2>&1
check "$?" "2" "another option is no reason"
"$B/check" "$LCI" --local-why '   ' > /dev/null 2>&1
check "$?" "2" "a whitespace-only reason is refused"
"$B/check" "$LCI" --local-why $'first\nDONE 9/9' > /dev/null 2>&1
check "$?" "2" "a multiline reason cannot forge summary lines"
"$B/check" "$LCI" --local-why debug --verify > /dev/null 2>&1
check "$?" "2" "--verify cannot select a local run"
cp "$LCI/AGENTS.md" "$T/before-quality.md"
printf -- '- check: `python3 modules/wharf/bin/quality . --base auto`\n' > "$LCI/AGENTS.md"
echo 'python3 modules/wharf/bin/quality . --base auto' >> "$LCI/.github/ci/line"
"$B/check" "$LCI" --only quality --out "$T/only-quality" > "$T/only-quality.out" 2>&1
check "$?:$(grep -c 'CI runs .*modules/wharf/bin/quality' "$T/only-quality.out")" "2:1" "quality before CI does not open --only"
mv "$T/before-quality.md" "$LCI/AGENTS.md"
rm -f "$LCI/.github/ci/line"
"$B/check" "$LCI" --local --out "$T/ci-local-guest" > /dev/null
check "$?:$(tail -1 "$T/ci-local-guest/summary")" "0:DONE 2/2" "a guest clone with no CI declaration still accepts --local"

N=$(mk n 'x'); printf '# no line\n' > "$N/AGENTS.md"
"$B/check" --local "$N" > /dev/null 2>&1; check "$?" "2" "no check line: exit 2"
"$B/check" --local "$T/nowhere" > /dev/null 2>&1; check "$?" "2" "no such checkout: exit 2"
"$B/check" --local "$G" --bogus > /dev/null 2>&1; check "$?" "2" "an unknown option: exit 2"
"$B/check" --local "$G" --only > /dev/null 2>&1; check "$?" "2" "--only with no script: exit 2"
"$B/check" --local "$G" --only --out "$T/r0" > /dev/null 2>&1; check "$?" "2" "--only with no script, then --out: exit 2, nothing run"
check "$(cat "$T/r0/summary")" "REFUSED --only needs a script" "…and the summary says why, for a caller polling it"
P=$(mk p 'x'); printf '# x\n\n- check: run the suite by hand, then compare\n' > "$P/AGENTS.md"
"$B/check" --local "$P" > /dev/null 2>&1; check "$?" "2" "a prose check line: exit 2, never run"

echo "--only"
"$B/check" --local "$A" --only fail --out "$T/r2" > /dev/null; rc=$?
check "$rc" "1" "--only the failing one: exit 1"
check "$(cut -d' ' -f2,4- "$T/r2/summary" | tr '\n' '|')" "rc=3 bash fail.sh|0/1|" "only that script ran"
"$B/check" --local "$A" --only third.sh ok.sh --out "$T/r3" > /dev/null; rc=$?
check "$rc" "0" "--only two that pass: exit 0"
check "$(cut -d' ' -f4- "$T/r3/summary" | tr '\n' '|')" "bash ok.sh|./third.sh --flag||" "in the check line's order, not the arguments'"
check "$(tail -1 "$T/r3/summary")" "DONE 2/2" "DONE counts the subset"
"$B/check" --local "$A" --only ok nope > "$T/r4.out" 2>&1; rc=$?
check "$rc" "2" "--only a name not in the line: exit 2"
check "$(grep -c 'nope: not in the check line' "$T/r4.out")" "1" "…naming it"
check "$(grep -c '^logs:' "$T/r4.out")" "0" "…before anything runs"

echo "no slot, no queue: two checks here run side by side"
Q=$(mk q 'bash turn.sh')
export ORDER="$T/order"; : > "$ORDER"
# what an older check left behind: its key in the config dir and its live layer, its environment, a slot a live process holds
sleep 60 & lp=$!
SL="$(cd && pwd)/Library/Caches/check-slots"; mkdir -p "$T/cfg/wharf-runs" "$T/cfg/live/wharf-runs" "$SL/slot-1"
echo '*:1' > "$T/cfg/wharf-runs/check-slots"; echo '*:many' > "$T/cfg/live/wharf-runs/check-slots"
echo $lp > "$SL/slot-1/pid"
for w in A B C; do
  TURN_RELEASE="$T/release1" REGATTA_CONFIG="$T/cfg" CHECK_SLOTS=1 WHO=$w "$B/check" --local "$Q" > "$T/$w.out" 2>&1 & eval "p$w=\$!"
done
until_ "[ -s '$ORDER.A.pid' ] && [ -s '$ORDER.B.pid' ] && [ -s '$ORDER.C.pid' ]"
check "$?" "0" "three checks run at once, whatever an older check-slots value, CHECK_SLOTS or slot folder says"
touch "$T/release1"; wait $pA; rA=$?; wait $pB; rB=$?; wait $pC; rC=$?
check "$rA:$rB:$rC:$(cat "$T/A.out" "$T/B.out" "$T/C.out" | grep -ci 'slot\|waiting')" "0:0:0:0" "…each to its end, no slot named"
check "$(ls "$SL/slot-1")" "pid" "…and the old folder is left as it was"
kill $lp 2>/dev/null; wait $lp 2>/dev/null; rm -rf "$T/cfg"
"$B/check" --slots > "$T/slots.out" 2>&1; check "$?:$(grep -c 'unknown option --slots' "$T/slots.out")" "2:1" "--slots is gone"

echo "killed"
: > "$ORDER"
WHO=K HOLD=30 "$B/check" --local "$Q" --out "$T/rk" > "$T/K.out" 2>&1 & pk=$!
until_ "[ -s '$ORDER.K.pid' ]"; sp=$(cat "$ORDER.K.pid")
kill -TERM $pk; wait $pk; rc=$?
check "$rc" "143" "SIGTERM: exit 143"
check "$(tail -1 "$T/rk/summary")" "INTERRUPTED 0/1 by SIGTERM" "the summary says it was interrupted, not failed"
until_ "! kill -0 $sp 2>/dev/null"; check "$?" "0" "the running script is stopped with it"

echo "a check ends with whoever started it (check_owner.py; checks-ci-only, 2026-12-22)"
# own <who> [<word>…]: a python process (no shell, no wrapper: the owner) starts check past every group its own end could
# reach, says both pids and sleeps. The words go before check (nohup). The pids: $T/<who>.owner and $T/<who>.check
cat > "$T/own.py" <<'PY'
import os, signal, subprocess, sys, time
signal.signal(signal.SIGHUP, signal.SIG_DFL)   # a suite started under nohup hands every child the ignore the watch reads
who, t = sys.argv[1], sys.argv[2]
p = subprocess.Popen(sys.argv[3:], env=dict(os.environ, WHO=who), start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=open("%s/%s.out" % (t, who), "w"), stderr=subprocess.STDOUT)
open("%s/%s.check" % (t, who), "w").write("%d\n" % p.pid)
time.sleep(120)
PY
export CHECK_OWNER_POLL=0.2 HOLD=60
own() {   # <who> <words before check…>
  local w="$1"; shift
  python3 "$T/own.py" "$w" "$T" "$@" "$B/check" --local "$Q" --out "$T/o$w" & eval "o$w=\$!"
  until_ "[ -s '$ORDER.$w.pid' ]"; sleep 1   # the watch reads its owner before the first poll
}
gone() { until_ "! kill -0 $1 2>/dev/null"; }
own O1; sp=$(cat "$ORDER.O1.pid"); cp1=$(cat "$T/O1.check")
kill -0 $sp 2>/dev/null; check "$?" "0" "the owner lives: its check runs on"
kill -KILL $oO1; wait $oO1 2>/dev/null
gone $sp; check "$?" "0" "the owner dies: the script it was running stops"
gone $cp1; check "$?" "0" "…and so does check"
check "$(tail -1 "$T/oO1/summary")" "INTERRUPTED 0/1 by its owner's end (pid $oO1)" "…the summary says why: cut short, never red"
# a session reloaded under its id is followed to its new process, and ended only once that one is gone too
sleep 120 & np=$!
mkdir -p "$CLAUDE_CONFIG_DIR/sessions"; printf '{"sessionId":"s-reload","pid":%s}\n' "$np" > "$CLAUDE_CONFIG_DIR/sessions/$np.json"
export CLAUDE_CODE_SESSION_ID=s-reload CHECK_OWNER_GRACE=2
own O2; sp=$(cat "$ORDER.O2.pid")
kill -KILL $oO2; wait $oO2 2>/dev/null; sleep 4
kill -0 $sp 2>/dev/null; check "$?" "0" "the session came back under its id: the check goes on past the grace"
kill $np; wait $np 2>/dev/null; gone $sp; check "$?" "0" "…and ends once that process is gone too"
gone "$(cat "$T/O2.check")"   # check writes its last line after it stopped the script
check "$(tail -1 "$T/oO2/summary")" "INTERRUPTED 0/1 by its owner's end (pid $np)" "…naming it"
unset CLAUDE_CODE_SESSION_ID CHECK_OWNER_GRACE
# nohup outside any session asked to outlive its terminal; the same word in an unattended run or a session did not
own O3 nohup; sp=$(cat "$ORDER.O3.pid")
kill -KILL $oO3; wait $oO3 2>/dev/null; sleep 2
kill -0 $sp 2>/dev/null; check "$?" "0" "a person's nohup check outlives what started it"
kill -TERM "$(cat "$T/O3.check")"; gone $sp; check "$?" "0" "…and still stops by hand"
export REGATTA_UNATTENDED=dispatch
own O4 nohup; sp=$(cat "$ORDER.O4.pid")
kill -KILL $oO4; wait $oO4 2>/dev/null
gone $sp; check "$?" "0" "an unattended run's nohup check ends with the run"
unset REGATTA_UNATTENDED
# started detached, with no parent left to read: the session's own pid, as the CLI names it to its Bash calls
sleep 120 & np=$!
# (after a second, so the shell that started it has ended before the watch reads its ancestors)
( ( sleep 1; exec env CLAUDE_PID=$np WHO=O5 nohup "$B/check" --local "$Q" --out "$T/oO5" ) > /dev/null 2>&1 & )
until_ "[ -s '$ORDER.O5.pid' ]"; sleep 1; sp=$(cat "$ORDER.O5.pid")
kill -0 $sp 2>/dev/null; check "$?" "0" "the session named by CLAUDE_PID lives: its check runs on"
kill $np; wait $np 2>/dev/null; gone $sp; check "$?" "0" "…and ends with it"
# Linux: the login's own systemd, not pid 1, adopts an orphan; it is no owner, so CLAUDE_PID is asked
python3 - "$B/check_owner.py" "$$" <<'PY'
import importlib.util, os, sys
spec = importlib.util.spec_from_file_location("co", sys.argv[1])
co = importlib.util.module_from_spec(spec)
spec.loader.exec_module(co)
# 30's shell says no name at all, 40's says its own at the second ask, 50's parent has already returned
tree = {10: (900, "bash"), 900: (1, "systemd"), 20: (901, "bash"), 901: (1, "claude"), 30: (902, "bash"), 902: (901, ""),
        40: (903, "bash"), 903: (901, "bash"), 50: (904, "bash")}
real, late, session = co.ps, [""], int(sys.argv[2])
def ps(field, pid):
    if (field, pid) == ("comm", 903) and late:
        return late.pop()
    return str(tree[pid][field == "comm"]) if pid in tree and field in ("ppid", "comm") else "" if pid == 904 else real(field, pid)
co.ps, co.lives = ps, lambda pid: pid != 904
os.environ["CLAUDE_PID"] = sys.argv[2]
got, want = [co.owner(p) for p in (10, 20, 30, 40, 50)], [session, 901, 901, 901, session]
sys.exit(got != want and "%s, not %s" % (got, want))
PY
check "$?" "0" "the owner past an orphan the login's systemd adopted, a ps that says nothing (once or for good), a shell that returned"
# check itself killed past its traps: the watch stops what it left
WHO=K9 "$B/check" --local "$Q" --out "$T/rk9" > /dev/null 2>&1 & pk=$!
until_ "[ -s '$ORDER.K9.pid' ]"; sp=$(cat "$ORDER.K9.pid"); sleep 1
kill -KILL $pk; wait $pk 2>/dev/null
gone $sp; check "$?" "0" "SIGKILL: the script it ran is stopped by the watch"
unset HOLD

echo "a merge run's one test file has a time bound (check_bound.py; merge-run-slow-files, 2026-12-22)"
LGD="$(git -C "$LCI" rev-parse --absolute-git-dir)"; mkdir -p "$LGD/claude"
printf '%s\n' 'bash ok.sh' './third.sh' > "$LCI/.github/ci/line"   # CI is the road, as wherever run-vendor leaves a mark
check "$("$B/check" "$LCI" --road)" "ci" "the checkout of these cases has a CI road"
# mark <pid> <seconds it stands> [<bound>] [<space>]: run-vendor's mark on LCI, left by <pid>
mark() {
  python3 - "$B" "$LGD/claude/merge-run-file-bound" "$@" <<'PY'
import json, sys, time
sys.path.insert(0, sys.argv[1])
import check_bound as cb
pid, stands, bound = int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]) if len(sys.argv) > 5 else 2
json.dump({"seconds": bound, "until": time.time() + stands, "pid": pid, "ask": bool(__import__("os").environ.get("ASK")), "start": cb.began(pid),
           "space": sys.argv[6] if len(sys.argv) > 6 else cb.space()}, open(sys.argv[2], "w"))
PY
}
one() { "$B/check" "$LCI" --only tests/test_slow.sh --out "$T/$1" > "$T/$1.out" 2>&1; rc=$?; }
# a file that prints a pass, then waits on a child of its own group, one in a group of its own, and one deaf to TERM
cat > "$LCI/tests/test_slow.sh" <<'EOF'
echo "ok   the first case: FAIL is only a word here"
sleep 300 & echo $! > "$KIDS.a"
python3 -c 'import os, time; os.setpgid(0, 0); time.sleep(300)' & echo $! > "$KIDS.b"
bash -c 'trap "" TERM; echo $$ > "$KIDS.c"; while :; do sleep 1; done' &
trap 'python3 -c "import os, time; os.setsid(); time.sleep(300)" & echo $! > "$KIDS.d"' TERM   # one more, as it is stopped
(python3 -c 'import os, time; os.setsid(); open(os.environ["KIDS"] + ".e", "w").write(str(os.getpid())); time.sleep(300)' &)
while :; do sleep 1; done
EOF
export KIDS="$T/kids"
mark "$$" 600 5; one b1
check "$rc:$(wc -l < "$T/b1/summary" | tr -d ' ')" "75:1" "a slow file is stopped at the bound: exit 75, one line"
r="$(cat "$T/b1/summary")"
case "$r" in "PENDING CI — bash tests/test_slow.sh stopped after 5 s"*"left to the PR's CI: neither a pass nor a failure"*) r=said ;; esac
check "$r" "said" "…which says the file is left to the PR's CI"
kids="a b c d"; [ "$(uname)" = Darwin ] || kids="$kids e"   # e: its parent gone, found by the word in its environment (Linux)
for kid in $kids; do
  [ -s "$KIDS.$kid" ] && gone "$(cat "$KIDS.$kid")"; check "$?" "0" "…its child $kid is stopped with it"
done
[ "$(uname)" != Darwin ] || kill "$(cat "$KIDS.e")" 2>/dev/null
mark "$$" 600
check "$(ls -a "$T/b1" | grep -c 'check-bounded\|check-running')" "0" "…and no scratch file is left"
echo 'echo "[2] FAIL a real one: expected [1], got [2]"; sleep 300' > "$LCI/tests/test_slow.sh"; one b2
check "$rc:$(tail -1 "$T/b2/summary"):$(grep -c 'rc=1 .*a failing case printed before it: a real one' "$T/b2/summary")" "1:DONE 0/1:1" \
  "a failing case printed before the stop: a red, the case named"
# what a stopped file had printed: a verdict alone on its line behind a slice's prefix, unittest's marks, a python print
said() { sed -n 's/.*a failing case printed before it: //p' "$T/$1/summary"; }
cat > "$LCI/tests/test_slow.sh" <<'EOF'
printf '[1] test_a (m.T.test_a) ... == a line of its own\n[2] test_b (m.T.test_b) ... ok\n[1] FAIL\n'; sleep 300
EOF
one b11; check "$rc:$(said b11)" "1:test_a (m.T.test_a);" "…a verdict alone on its line, the case named from its own slice"
printf 'printf "..s.F."; sleep 300\n' > "$LCI/tests/test_slow.sh"
one b12; check "$rc:$(said b12)" "1:a case with no name;" "…an F among unittest's marks"
printf 'import time\nprint("FAIL in python")\ntime.sleep(300)\n' > "$LCI/tests/test_slow.py"
"$B/check" "$LCI" --only tests/test_slow.py --out "$T/b13" > /dev/null 2>&1; rc=$?
check "$rc:$(said b13)" "1:in python;" "…a python file's print, no longer in its buffer"
printf 'echo "  FAIL (a) a label in brackets: expected [1] got [2]"; sleep 300\n' > "$LCI/tests/test_slow.sh"
one b19; check "$rc:$(said b19)" "1:(a) a label in brackets: expected [1] got [2];" "…a label that starts with a bracket"
printf 'echo "ok   x ... FAIL"; echo "PASS y ... FAIL"; echo "not ok 3 - x # todo later"; echo "FAILED (failures=2)"; sleep 300\n' > "$LCI/tests/test_slow.sh"
one b20; check "$rc" "75" "…a passing case whose label ends in FAIL, a TAP todo and unittest's total are none"
printf 'echo "not ok 5 - counts # skipped rows"; sleep 300\n' > "$LCI/tests/test_slow.sh"
one b22; check "$rc:$(said b22)" "1:5 - counts # skipped rows;" "…a TAP failure whose label only starts like a directive"
printf 'echo "PASS: 12"; echo "FAIL: 0"; echo "FAIL 0 of 12 cases"; echo "ERROR: connect (retrying in 1 s)"; sleep 300\n' > "$LCI/tests/test_slow.sh"
one b23; check "$rc" "75" "…a total of none and a log's own error line are none"
printf 'echo "tests/x.py::test_a FAILED [ 10%%]"; sleep 300\n' > "$LCI/tests/test_slow.sh"
one b24; check "$rc:$(said b24)" "1:tests/x.py::test_a;" "…a case pytest calls FAILED"
# a command that failed beside it is never hidden
cp "$LCI/AGENTS.md" "$T/lci.md"; printf -- '- check: `bash ok.sh && ./third.sh && bash fail.sh`\n' > "$LCI/AGENTS.md"
echo 'sleep 300' > "$LCI/tests/test_slow.sh"
"$B/check" "$LCI" --only fail.sh tests/test_slow.sh --out "$T/b14" > /dev/null 2>&1; rc=$?
check "$rc:$(grep -c '^PENDING CI ' "$T/b14/summary"):$(tail -1 "$T/b14/summary")" "1:1:DONE 0/2" "a command that failed beside a slow file: still a red"
cp "$T/lci.md" "$LCI/AGENTS.md"
# a mark left where no CI was the road before the merge: check asks its own, which main may have brought in
ASK=1 mark "$$" 600; one b25; check "$rc" "75" "a mark left on a no, CI the road by now: the bound"
mv "$LCI/.github/ci/line" "$T/lci.line"; echo 'sleep 3; echo "ok   whole"' > "$LCI/tests/test_slow.sh"
one b26; check "$rc:$(tail -1 "$T/b26/summary")" "0:DONE 1/1" "…and none while the repo still has no CI"
# two files in one call, which only such a tree takes: one left to CI, the other passing after it
mark "$$" 600 5; echo 'sleep 300' > "$LCI/tests/test_slow.sh"; echo 'echo "ok   it"' > "$LCI/tests/test_after.sh"
"$B/check" "$LCI" --only tests/test_slow.sh tests/test_after.sh --out "$T/b27" > /dev/null 2>&1; rc=$?
check "$rc:$(grep -c 'rc=0 .*test_after' "$T/b27/summary"):$(tail -1 "$T/b27/summary" | cut -c1-10)" "75:1:PENDING CI" "a file that passes after a slow one: nothing failed, exit 75"
printf 'exit 1\n' > "$LCI/.github/ci/share.sh"; ASK=1 mark "$$" 600; echo 'echo "ok   it"' > "$LCI/tests/test_slow.sh"
one b28; check "$rc:$(tail -1 "$T/b28/summary")" "0:DONE 1/1" "a mark left on a no, a CI line that does not read: no refusal, the file runs"
rm -f "$LCI/.github/ci/share.sh"; mv "$T/lci.line" "$LCI/.github/ci/line"; rm -f "$LCI/tests/test_after.sh"
mark "$$" 600 60   # the files below end by themselves, however slow the host
echo 'echo "FAIL early"; exit 4' > "$LCI/tests/test_slow.sh"; one b3
check "$rc:$(cut -d' ' -f2 "$T/b3/summary" | head -1):$(tail -1 "$T/b3/summary")" "1:rc=4:DONE 0/1" "a file that fails before the bound: its own red"
echo 'echo "ok   part"' > "$LCI/tests/test_slow.sh"
export CHECK_PASS_TTL=600; one b4; check "$rc:$(tail -1 "$T/b4/summary")" "0:DONE 1/1" "a file that ends in time passes"
one b5; check "$(grep -c '^PASSED' "$T/b5/summary")" "0" "…and is not remembered: it may have run one part"
export CHECK_PASS_TTL=0
echo 'sleep 3; echo "ok   whole"' > "$LCI/tests/test_slow.sh"
rm -f "$LGD/claude/merge-run-file-bound"; one b6
check "$rc:$(tail -1 "$T/b6/summary")" "0:DONE 1/1" "no mark, no merge run: no bound"
sleep 0 & dead=$!; wait "$dead"
mark "$$" -5 60; one b7; check "$rc" "75" "past the mark's own end the smallest bound, while its launcher runs"
mark "$dead" -5 1; one b18; check "$rc" "0" "…and none once it is gone"
mark "$dead" 600 1; one b8; check "$rc" "0" "a mark whose launcher is gone, no merge open: no bound"
git -C "$LCI" rev-parse HEAD > "$LGD/MERGE_HEAD"; one b9
check "$rc" "0" "…nor with the merge open: whoever finishes it by hand has no bound"
mark "$dead" 600 1 'pid:[1]'; one b17
check "$rc" "75" "…but from a sandbox that cannot see the launcher it stands while the merge is open"
"$B/check" "$LCI" --only tests/test_slow.sh --local-why 'finishing the merge by hand' --out "$T/b15" > /dev/null 2>&1
check "$?" "0" "…but never for a person's --local-why"
echo 'sleep 300' > "$LCI/tests/test_slow.sh"; mark "$$" 60 300; one b16
check "$rc:$(grep -c 'stopped after 1 s' "$T/b16/summary")" "75:1" "near the merge run's end the bound is what is left before its verdict"
# a command that runs first takes its time off the bound (90 s are the verdict's: 97 left are 7, then 3 at most)
cp "$LCI/AGENTS.md" "$T/lci.md"; printf -- '- check: `bash ok.sh && ./third.sh && bash first.sh`\n' > "$LCI/AGENTS.md"
echo 'sleep 4' > "$LCI/first.sh"; mark "$$" 97 300
"$B/check" "$LCI" --only first.sh tests/test_slow.sh --out "$T/b21" > /dev/null 2>&1; rc=$?
check "$rc:$(grep -c 'stopped after [123] s' "$T/b21/summary")" "75:1" "the bound is read as the file starts, not before the command ahead of it"
cp "$T/lci.md" "$LCI/AGENTS.md"
echo 'sleep 3; echo "ok   whole"' > "$LCI/tests/test_slow.sh"
rm -f "$LGD/MERGE_HEAD"; echo '{"seconds": "x"' > "$LGD/claude/merge-run-file-bound"; one b10
check "$rc" "0" "a mark that does not read: no bound"
# A descendant hitting the launcher sentinel during check_bound's SIGTERM->SIGKILL teardown grace must fail (rc=1,
# DONE 0/1, launcher_sentinel_report logged), never turn into PENDING CI (rc=75).
cat > "$LCI/tests/test_bound_leak.sh" <<'EOF'
(trap '' TERM; sleep 1.4; launchctl bootstrap gui/501 /tmp/during-bound.plist || true) &
sleep 30
EOF
rm -f "$T/only-behind.calls"
mark "$$" 600 1
env -u _LAUNCHER_SENTINEL PATH="$T/only-behind:$only_path" "$B/check" "$LCI" --only tests/test_bound_leak.sh --out "$T/b-sent" > "$T/b-sent.out" 2>&1; rc=$?
check "$rc:$(tail -1 "$T/b-sent/summary"):$([ -f "$T/only-behind.calls" ] && echo reached || echo clean):$(grep -c 'PENDING CI' "$T/b-sent/summary")" "1:DONE 0/1:clean:0" \
  "bounded --only: a descendant hitting the launcher sentinel during teardown grace fails instead of PENDING CI"
check "$(grep -c 'launcher sentinel refused: launchctl bootstrap gui/501 /tmp/during-bound.plist' "$T/b-sent/summary"):$(grep -c 'launchctl bootstrap gui/501 /tmp/during-bound.plist' "$T/b-sent/"*.log)" "1:1" \
  "…summary and log name the teardown sentinel hit"
rm -f "$LCI/tests/test_bound_leak.sh"
rm -f "$LGD/claude/merge-run-file-bound"; unset KIDS
# who left the mark: a `ps` that says nothing for a live launcher, as the mark is left or as it is read, is no gone one
mkdir -p "$T/mute" "$T/mark.git/claude"; printf '#!/bin/sh\nexit 0\n' > "$T/mute/ps"; chmod +x "$T/mute/ps"
python3 - "$B" "$T/mark.git/claude/bound" "$T/mute" <<'PY'
import json, os, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import check_bound as cb
mark, path, got = Path(sys.argv[2]), os.environ["PATH"], {}
mute = sys.argv[3] + os.pathsep + path
def left(pid=None, **row):
    cb.leave(mark, 7, 600)
    mark.write_text(json.dumps({**json.loads(mark.read_text()), **({"pid": pid} if pid else {}), **row}))
proc, cb.ticks = cb.ticks, lambda pid: ""   # a Mac's road first: ps alone gives a start
os.environ["PATH"] = mute; left(); os.environ["PATH"] = path
got["blank as left"] = json.loads(mark.read_text())["start"], cb.seconds(mark)
left(); os.environ["PATH"] = mute
got["blank as read"] = cb.seconds(mark)
os.environ["PATH"] = path
got["read"] = cb.seconds(mark)
left(until=time.time() - 5)
got["past its end"] = cb.seconds(mark)
left(until=time.time() - 5, start="")
got["past its end, never read"] = cb.seconds(mark)
left(until=time.time() - cb.LATE_S - 1, start="")
got["long past it, never read"] = cb.seconds(mark)
left(until=time.time() - cb.LATE_S - 1)
got["long past it, seen"] = cb.seconds(mark)
(mark.parent.parent / "MERGE_HEAD").touch()   # a launcher that cannot be seen: its turn's own clock started after the mark's
left(space="pid:[1]", until=time.time() - 60)
got["past its end, unseen"] = cb.seconds(mark)
left(space="pid:[1]", until=time.time() - cb.LATE_S - 1)
got["long past it, unseen"] = cb.seconds(mark)
import calendar
at = calendar.timegm(time.strptime(cb.read("lstart", os.getpid()), "%a %b %d %H:%M:%S %Y"))
for off in (-1, 1, 5):   # Linux works a start out from the boot time
    left(start=time.strftime("%a %b %e %H:%M:%S %Y", time.gmtime(at + off)))
    got["%+d s" % off] = cb.seconds(mark)
left(start="Thu Jan  1 00:00:00 1970")
got["another process on its pid"] = cb.seconds(mark)
cb.ticks = proc
mine = cb.began(os.getpid())
if mine.startswith("ticks"):   # Linux: /proc's start, which a clock step leaves as it is
    left(); cb.read = lambda field, pid: "Thu Jan  1 00:00:00 1970"
    got["the clock stepped"] = cb.seconds(mark), mine == json.loads(mark.read_text())["start"]
    left(start="ticks 1")
    got["another start in /proc"] = cb.seconds(mark)
else:
    got["the clock stepped"], got["another start in /proc"] = (7, True), 0
gone = subprocess.Popen(["true"])   # not waited on: a zombie, its pid still there
end = time.monotonic() + 30
while not cb.subprocess.run(["ps", "-o", "stat=", "-p", str(gone.pid)], capture_output=True, text=True).stdout.startswith("Z"):
    if time.monotonic() > end:
        sys.exit("no zombie in 30 s")
    time.sleep(0.05)
left(gone.pid, start="")
got["a zombie"] = cb.seconds(mark)
want = {"blank as left": ("", 7), "blank as read": 7, "read": 7, "past its end": 1, "past its end, never read": 1, "long past it, never read": 0, "long past it, seen": 1,
        "past its end, unseen": 1, "long past it, unseen": 0,
        "the clock stepped": (7, True), "another start in /proc": 0, "-1 s": 7, "+1 s": 7, "+5 s": 0, "another process on its pid": 0, "a zombie": 0}
sys.exit(got != want and "%s, not %s" % (got, want))
PY
check "$?" "0" "a live launcher whose start does not read keeps the bound; an ended one, or another process on its pid, has none"
# the watch alone: the file is stopped even where what it had printed cannot be written down
set -m; sleep 300 & sp=$!; set +m
python3 "$B/check_bound.py" watch "$sp" 1 "$T/none.log" "$T/none/said" w > /dev/null 2>&1; check "$?" "3" "the note cannot be written: stopped all the same"
# what the stop must not lose, on a system with no /proc (macOS: strays finds nothing): each case a file and a short bound
python3 - "$B" "$T" <<'PY'
import os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import check_bound as cb
T, path, got = Path(sys.argv[2]), os.environ["PATH"], {}
real = subprocess.check_output(["bash", "-c", "command -v ps"], text=True).strip()
def stub(name, first):   # a ps whose first whole list runs FIRST, and which answers as ever after it
    (T / name).mkdir()
    (T / name / "ps").write_text("#!/bin/bash\ncase \"$*\" in -axo*) [ -e '%s/asked' ] || { : > '%s/asked'; %s; } ;; esac\n"
                                 "exec %s \"$@\"\n" % (T / name, T / name, first, real))
    (T / name / "ps").chmod(0o755)
    return str(T / name) + os.pathsep + path
def run(name, body, bound=2, ps=path, said=None):
    log = T / (name + ".log")
    with log.open("w") as out:
        p = subprocess.Popen(["bash", "-c", body], stdin=subprocess.DEVNULL, stdout=out, stderr=out, start_new_session=True)
    # a caller that reaps the file as it ends, as check's `wait` does
    w = subprocess.Popen([sys.executable, "-c", "import sys; sys.path.insert(0, %r); import check_bound as cb; from pathlib "
                          "import Path; cb.strays = lambda w: set(); sys.exit(cb.watch(%d, %d, Path(%r), Path(%r), 'w'))"
                          % (sys.argv[1], p.pid, bound, str(log), str(said or T / (name + ".said")))], stderr=subprocess.DEVNULL,
                         env=dict(os.environ, PATH=ps))
    own = p.wait()
    return w.wait(), own
kid = T / "blank.kid"
with ThreadPoolExecutor(5) as pool:   # side by side: each waits, none works
    blank = pool.submit(run, "blank", "set -m; sleep 300 & echo $! > '%s'; wait" % kid, ps=stub("ps-blank", "exit 0"))
    ended = pool.submit(run, "ended", "sleep 4; exit 7", ps=stub("ps-slow", "sleep 5"))
    full = pool.submit(run, "full", "echo FAIL x; sleep 300", said=T / "none" / "said")
    wrong = pool.submit(run, "broke", "echo '  FAIL (check: got 2 arguments, wants 3): a b'; sleep 300")
    term = pool.submit(run, "term", "trap 'echo FAIL stopped; exit 1' TERM; sleep 300 & wait")
pid, end = int(kid.read_text()), time.monotonic() + 10
while cb.lives(pid) and time.monotonic() < end:
    time.sleep(0.1)
got["a ps blank once: the child in its own group"] = blank.result()[0], cb.lives(pid)
got["it ended while ps was asked"] = ended.result()
got["a failing case, no room for the note"] = full.result()[0]
got["the helper's word on a wrong call"] = wrong.result()[0]
got["a case only its own stop prints"] = term.result()[0]
want = {"a ps blank once: the child in its own group": (3, False), "it ended while ps was asked": (0, 7),
        "a failing case, no room for the note": 4, "the helper's word on a wrong call": 4, "a case only its own stop prints": 3}
# TERM once to each: a second one would cut a clean-up short
sent, killpg, kill, pgid = [], cb.os.killpg, cb.os.kill, cb.os.getpgid
cb.os.killpg, cb.os.kill, cb.os.getpgid = lambda g, s: sent.append(-g), lambda p, s: sent.append(p), {70: 70, 71: 70, 72: 72}.get
cb.signalled(70, {70, 71, 72}, 15); cb.signalled(0, {71}, 15)
cb.os.killpg, cb.os.kill, cb.os.getpgid = killpg, kill, pgid
got["one TERM each"], want["one TERM each"] = sent, [-70, 72, 71]
def read_of(text):
    (T / "said.log").write_text(text)
    return cb.failing(T / "said.log", len(text.encode()))
for text, cases in {"ERROR: test_a (m.T.test_a)": 1, "ERROR: setUpClass (__main__.T)": 1, "ERROR: setUpModule (__main__)": 1,
                    "FAIL: test_a (m.T.test_a) (n=1)": 1, "ERROR: test_a (m.T.test_a) [two]": 1, "FAILED t/x.py::test_a - assert 0": 1,
                    "ERROR t/x.py": 1, "t/x.py .F. [ 50%]": 1, "t/x.py ... [ 50%]": 0, "\u00d7 a case": 1, "FAIL 0 cases lost: expected [0] got [1]": 1,
                    "\u2717 0 failed": 0, "FAIL: 3": 1, "FAIL: 0/12": 0, "ERROR: Permission to x (denied)": 0,
                    "FAIL: 0, PASS: 12": 0, "FAIL 0 errors": 0, "FAIL: none": 0, "FAIL: 0 (all passed)": 0, "FAIL 0644 is its mode": 1,
                    "ERROR: connect (api.example.com)": 0, "ERROR: timeout (socket.timeout)": 0, "Connecting ... FAIL": 0,
                    "ERROR: mod (unittest.loader._FailedTest.mod)": 1, "test_a (m.T.test_a) ... ERROR": 1,
                    "test_a (m.T.test_a)\nWhat it proves ... FAIL": 1, "test_a (m.T.test_a)\na line\nConnecting ... FAIL": 0,
                    "[gw0] [ 50%] FAILED t/x.py::test_a": 1, "." * 9000 + "F": 1}.items():
    got[text], want[text] = len(read_of(text + "\n")), cases
at = time.monotonic()   # a line of any length is read in time
got["long lines"] = [read_of(t) for t in ("F" * 200000 + "!", "a.py::b" * 40000)] == [[], []] and time.monotonic() - at < 20
want["long lines"] = True
long, cb.SCAN = T / "long.log", 1000
text = "FAIL first\n" + "x" * 989 + "\n" + "FAIL middle\n" * 500 + "FAIL last\n" * 110
long.write_text(text + "FAIL after the stop\n")
got["a long log's two ends"] = cb.failing(long, len(text))
want["a long log's two ends"] = ["first", "last"]
sys.exit(got != want and "%s, not %s" % (got, want))
PY
check "$?" "0" "a stop keeps its children, an ended file's own exit code, and a failing case its note or a long log would lose"
wait "$sp" 2>/dev/null; gone "$sp"; check "$?" "0" "…the file is gone"

echo "unattended: the check line is main's, never the branch's"
P="$T/primary"; mkdir -p "$P"; cp "$G"/*.sh "$P/"
printf -- '- check: `bash ok.sh`\n' > "$P/AGENTS.md"
( cd "$P" && git init -q && git checkout -q -b main && git add -A \
  && git -c user.name=t -c user.email=t@t commit -qm init && git worktree add -q -b claude/x "$T/wtx" main ) > /dev/null 2>&1
printf -- '- check: `bash ok.sh && bash fail.sh`\n' > "$T/wtx/AGENTS.md"
"$B/check" --local "$T/wtx" --out "$T/u1" > "$T/u1.out" 2>&1; rc=$?
check "$rc:$(tail -1 "$T/u1/summary")" "1:DONE 1/2" "attended: the branch's own line, its new script with it"
check "$(head -1 "$T/u1.out" | cut -c1-6)" "logs: " "…and the log folder first, as before"
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$T/wtx" --out "$T/u2" > "$T/u2.out" 2>&1; rc=$?
check "$rc:$(tail -1 "$T/u2/summary")" "3:DONE 1/1" "unattended: main's line, the branch's addition not run — exit 3"
check "$(grep '^UNRUN' "$T/u2/summary")" "UNRUN bash fail.sh" "…named UNRUN, before DONE"
check "$(head -1 "$T/u2.out")" "check: unattended — the check line from main, not this branch's" "…said on the first line"
check "$(sed -n 1p "$T/u2/summary" | cut -d' ' -f4-)" "bash ok.sh" "…run in the branch's worktree"
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$T/wtx" --only fail > /dev/null 2>&1
check "$?" "2" "unattended --only a script main's line lacks: refused"
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$G" --out "$T/u3" > "$T/u3.out" 2>&1; rc=$?
check "$rc:$(grep -c 'not a git checkout' "$T/u3.out")" "2:1" "unattended outside git: refused, nothing run"
check "$(cut -c1-8 "$T/u3/summary")" "REFUSED " "…written to the summary too"
# main gains a script after the branch forked: absent here, said, not a failure
printf 'echo new\n' > "$P/new.sh"; printf -- '- check: `bash ok.sh && bash new.sh`\n' > "$P/AGENTS.md"
( cd "$P" && git add -A && git -c user.name=t -c user.email=t@t commit -qm more ) > /dev/null 2>&1
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$T/wtx" --out "$T/u5" > /dev/null 2>&1; rc=$?
check "$rc:$(tail -1 "$T/u5/summary")" "3:DONE 1/1" "a script main added since the fork: not run, not counted"
check "$(grep -c '^ABSENT bash new.sh' "$T/u5/summary")" "1" "…named ABSENT"
# a `~/` path in main's line is outside the branch: expanded, run when it exists, ABSENT when not
# TL is spelled in two halves so the publish gate's home-path pattern reads no real home here
H="$T/home"; TL="~"/tools/out.sh; mkdir -p "$H/tools"; printf 'echo outside >> "%s"\n' "$T/outside.ran" > "$H/tools/out.sh"
printf -- '- check: `bash ok.sh && bash %s`\n' "$TL" > "$P/AGENTS.md"
( cd "$P" && git add -A && git -c user.name=t -c user.email=t@t commit -qm home ) > /dev/null 2>&1
cp "$P/AGENTS.md" "$T/wtx/AGENTS.md"
HOME="$H" CLAUDE_UNATTENDED=dispatch "$B/check" --local "$T/wtx" --out "$T/u6" > /dev/null 2>&1; rc=$?
check "$rc:$(tail -1 "$T/u6/summary")" "0:DONE 2/2" "a ~/ path main's line names: run and counted, not ABSENT"
check "$(cat "$T/outside.ran" 2>/dev/null)" "outside" "…the script under \$HOME ran"
rm "$H/tools/out.sh"
HOME="$H" CLAUDE_UNATTENDED=dispatch "$B/check" --local "$T/wtx" --out "$T/u7" > /dev/null 2>&1; rc=$?
check "$rc:$(tail -1 "$T/u7/summary")" "1:DONE 1/2" "the ~/ script missing on this Mac: counted and failed, as an attended run fails"
want="rc=127 0s bash $TL — this Mac has no $H/tools/out.sh"
check "$(grep -cF "$want" "$T/u7/summary")" "1" "…rc=127, the expanded path in the line"
check "$(grep -c '^ABSENT' "$T/u7/summary")" "0" "…never ABSENT"
# the \$HOME spelling and a leading assignment resolve the same way
printf 'echo outside >> "%s"\n' "$T/outside2.ran" > "$H/tools/out.sh"
printf -- '- check: `bash ok.sh && V=a/b bash %s`\n' '$''HOME'/tools/out.sh > "$P/AGENTS.md"
( cd "$P" && git add -A && git -c user.name=t -c user.email=t@t commit -qm home2 ) > /dev/null 2>&1
cp "$P/AGENTS.md" "$T/wtx/AGENTS.md"
HOME="$H" CLAUDE_UNATTENDED=dispatch "$B/check" --local "$T/wtx" --out "$T/u8" > /dev/null 2>&1; rc=$?
check "$rc:$(tail -1 "$T/u8/summary")" "0:DONE 2/2" "a HOME-variable path behind an assignment: run and counted"
check "$(cat "$T/outside2.ran" 2>/dev/null)" "outside" "…the script under \$HOME ran"
# main's AGENTS.md a symlink (-> CLAUDE.md): the line comes from the file it names
printf -- '- check: `bash ok.sh`\n' > "$P/CLAUDE.md"; rm "$P/AGENTS.md"; ln -s CLAUDE.md "$P/AGENTS.md"
( cd "$P" && git add -A && git -c user.name=t -c user.email=t@t commit -qm link ) > /dev/null 2>&1
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$T/wtx" --out "$T/u9" > "$T/u9.out" 2>&1; rc=$?
check "$(grep -c 'no `- check:`' "$T/u9.out")" "0" "unattended, main's AGENTS.md a symlink: its target's line read, not refused"
check "$(sed -n 1p "$T/u9/summary" | cut -d' ' -f4-)" "bash ok.sh" "…and run"
rm "$P/AGENTS.md"; ln -s ../CLAUDE.md "$P/AGENTS.md"
( cd "$P" && git add -A && git -c user.name=t -c user.email=t@t commit -qm uplink ) > /dev/null 2>&1
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$T/wtx" --out "$T/u10" > "$T/u10.out" 2>&1; rc=$?
check "$rc:$(grep -c 'links outside its tree' "$T/u10.out")" "2:1" "…a link out of the tree: refused"

echo "the scope: a module's suite runs when its module, or one it uses, changed since main"
R="$T/scoped"
for m in a b c d; do mkdir -p "$R/modules/$m/tests" "$R/modules/$m/.claude-plugin"; printf 'echo %s\n' "$m" > "$R/modules/$m/tests/check.sh"; done
echo '{"name":"a"}' > "$R/modules/a/.claude-plugin/plugin.json"
echo '{"name":"b","dependencies":["a"]}' > "$R/modules/b/.claude-plugin/plugin.json"   # b uses a, declared
echo '{"name":"c"}' > "$R/modules/c/.claude-plugin/plugin.json"
echo '{"name":"d"}' > "$R/modules/d/.claude-plugin/plugin.json"
mkdir -p "$R/modules/d/bin" "$R/docs"; printf 'x=modules/c/bin/tool\n' > "$R/modules/d/bin/tool"   # d uses c, by path
printf 'modules/a is a fixture\n' > "$R/modules/c/tests/NOTES.md"   # a mention in prose is not use
printf 'echo always\n' > "$R/always.sh"; printf 'a doc\n' > "$R/docs/one.md"; printf 'lib\n' > "$R/modules/a/lib.txt"
printf -- '- check: `bash always.sh && bash modules/a/tests/check.sh && bash modules/b/tests/check.sh && bash modules/c/tests/check.sh && bash modules/d/tests/check.sh`\n' > "$R/AGENTS.md"
( cd "$R" && git init -q && git checkout -q -b main && git add -A && git -c user.name=t -c user.email=t@t commit -qm init \
  && git worktree add -q -b claude/s "$T/wts" main ) > /dev/null 2>&1
S="$T/wts"
ran() { cut -d' ' -f4- "$1/summary" | grep -v '^$' | sed -n '/^bash/p' | tr '\n' '|'; }   # the commands run, in order
"$B/check" --local "$S" --out "$T/s0" > "$T/s0.out"; rc=$?
check "$rc:$(tail -1 "$T/s0/summary")" "0:DONE 5/5" "nothing changed since main: the whole line"
check "$(grep '^check: scope' "$T/s0.out")" "check: scope — the whole line: nothing changed since main" "…said after the logs line"
echo x > "$S/modules/a/new"   # uncommitted counts
"$B/check" --local "$S" --out "$T/s1" > "$T/s1.out"; rc=$?
check "$rc:$(tail -1 "$T/s1/summary")" "0:DONE 3/3" "a changed: its suite, b's (uses a) and the plain command; DONE counts what ran"
check "$(ran "$T/s1")" "bash always.sh|bash modules/a/tests/check.sh|bash modules/b/tests/check.sh|" "…in the line's order"
check "$(grep '^SKIP' "$T/s1/summary" | tr '\n' '|')" "SKIP bash modules/c/tests/check.sh — no change under modules/c or what it uses since main|SKIP bash modules/d/tests/check.sh — no change under modules/d or what it uses since main|" "the suites left out: SKIP lines first, with why"
check "$(grep '^check: scope' "$T/s1.out")" "check: scope — 3 of 5 script(s): modules/a changed since main" "the scope line names what changed"
check "$(grep -c '^SKIP' "$T/s1.out")" "2" "SKIP lines on stdout too"
check "$(ls "$T/s1" | grep -c '\.log$')" "3" "one log per script that ran"
( cd "$S" && git add -A && git -c user.name=t -c user.email=t@t commit -qm a ) > /dev/null 2>&1
echo y > "$S/modules/c/new"
"$B/check" --local "$S" --out "$T/s2" > /dev/null
check "$(tail -1 "$T/s2/summary")" "DONE 5/5" "a's change committed, c's not: the branch's whole diff since main counts, not the last change's"
back() { ( cd "$S" && git reset -q --hard main && git clean -fdq ) > /dev/null 2>&1; }   # the fixture branch as main again
back; echo y > "$S/modules/c/new"
"$B/check" --local "$S" --out "$T/s2b" > /dev/null
check "$(ran "$T/s2b")" "bash always.sh|bash modules/c/tests/check.sh|bash modules/d/tests/check.sh|" "c changed: c's suite and d's (names modules/c in its code), not a's or b's"
check "$(grep -c '^SKIP' "$T/s2b/summary")" "2" "…the other two skipped"
back; printf 'more\n' >> "$S/docs/one.md"
"$B/check" --local "$S" --out "$T/s3" > /dev/null
check "$(ran "$T/s3")" "bash always.sh|" "a docs/ change: only the plain command"
check "$(tail -1 "$T/s3/summary")" "DONE 1/1" "…DONE 1/1"
back; mkdir -p "$S/.claude/rules"; printf -- '- a trap\n' > "$S/.claude/rules/traps-x.md"
"$B/check" --local "$S" --out "$T/s3r" > /dev/null
check "$(ran "$T/s3r")" "bash always.sh|" "a .claude/rules/ trap file: only the plain command, as docs/"
back; printf 'a line\n' >> "$S/AGENTS.md"
"$B/check" --local "$S" --out "$T/s4" > "$T/s4.out"
check "$(ran "$T/s4")" "bash always.sh|bash modules/a/tests/check.sh|bash modules/c/tests/check.sh|bash modules/d/tests/check.sh|" "a root Markdown file: the suites of the modules that depend on nothing (the core's), not b's"
check "$(grep '^check: scope' "$T/s4.out")" "check: scope — 4 of 5 script(s): a root Markdown file changed since main" "…said so"
back; printf 'x\n' > "$S/stray.txt"
"$B/check" --local "$S" --out "$T/s5" > "$T/s5.out"
check "$(tail -1 "$T/s5/summary")" "DONE 5/5" "a file outside modules/ that is not Markdown, docs/ or .github/: the whole line"
check "$(grep '^check: scope' "$T/s5.out")" "check: scope — the whole line: stray.txt changed, outside modules/" "…naming it"
back; mkdir -p "$S/.github"; printf 'x\n' > "$S/.github/w.yml"
"$B/check" --local "$S" --out "$T/s5b" > /dev/null
check "$(tail -1 "$T/s5b/summary")" "DONE 1/1" "a .github/ change: only the plain command"
back; mkdir -p "$S/.c"; printf 'x\n' > "$S/.c/list"
"$B/check" --local "$S" --out "$T/s5c" > /dev/null
check "$(ran "$T/s5c")" "bash always.sh|bash modules/c/tests/check.sh|" "a .<module>/ folder is that module's: its own suite, not its users'"
back; echo z > "$S/modules/a/new"
"$B/check" --local "$S" --full --out "$T/s6" > "$T/s6.out"
check "$(tail -1 "$T/s6/summary"):$(grep '^check: scope' "$T/s6.out")" "DONE 5/5:check: scope — the whole line (--full)" "--full: the whole line, whatever changed"
"$B/check" --local "$S" --only modules/c/tests/check.sh --out "$T/s7" > "$T/s7.out"
check "$(ran "$T/s7"):$(grep -c '^check: scope' "$T/s7.out")" "bash modules/c/tests/check.sh|:0" "--only: what is named runs, no scope"
"$B/check" --local "$G" --out "$T/s8" > "$T/s8.out"
check "$(tail -1 "$T/s8/summary"):$(grep -c '^check: scope' "$T/s8.out")" "DONE 2/2:0" "no modules/ or no git: the whole line, as before"
back; ( cd "$S" && git mv -q modules/a/lib.txt modules/c/moved.txt ) > /dev/null 2>&1
"$B/check" --local "$S" --out "$T/s9" > /dev/null
check "$(tail -1 "$T/s9/summary")" "DONE 5/5" "a file moved out of a module (uncommitted): the module it left changed too, and what uses it"
( cd "$S" && git -c user.name=t -c user.email=t@t commit -qm mv ) > /dev/null 2>&1
"$B/check" --local "$S" --out "$T/s9b" > /dev/null
check "$(tail -1 "$T/s9b/summary")" "DONE 5/5" "…committed as a rename: the same"
back; printf 'x\n' > "$S/modules/a/tests/helper.txt"
"$B/check" --local "$S" --out "$T/s10" > /dev/null
check "$(ran "$T/s10")" "bash always.sh|bash modules/a/tests/check.sh|" "a change under a module's tests/: its own suite, not its users'"
back; printf 'x\n' >> "$S/modules/a/README.md"
"$B/check" --local "$S" --out "$T/s10b" > /dev/null
check "$(ran "$T/s10b")" "bash always.sh|bash modules/a/tests/check.sh|" "a module's Markdown: the same"
back; mkdir -p "$S/modules/a/skills/x"; printf 'a skill\n' > "$S/modules/a/skills/x/SKILL.md"
"$B/check" --local "$S" --out "$T/s10c" > /dev/null
check "$(ran "$T/s10c")" "bash always.sh|bash modules/a/tests/check.sh|bash modules/b/tests/check.sh|" "…but a skill or an agent file is behaviour: its users' suites run"
back; rm -rf "$S/modules/c"
"$B/check" --local "$S" --out "$T/s11" > /dev/null
check "$(grep -c '^SKIP' "$T/s11/summary"):$(grep -c 'modules/d/tests/check.sh' "$T/s11/summary")" "2:1" "a module removed: its users' suites run (d names modules/c), the rest skip"
back
U="$T/core"
for m in core p q; do mkdir -p "$U/modules/$m/tests" "$U/modules/$m/.claude-plugin"; printf 'echo %s\n' "$m" > "$U/modules/$m/tests/check.sh"; done
echo '{"name":"core"}' > "$U/modules/core/.claude-plugin/plugin.json"
echo '{"name":"p","dependencies":["core"]}' > "$U/modules/p/.claude-plugin/plugin.json"
echo '{"name":"q","dependencies":["core"]}' > "$U/modules/q/.claude-plugin/plugin.json"
printf 'echo gate %s\n' '"$@"' > "$U/gate.sh"
printf -- '- check: `bash modules/core/tests/check.sh && bash modules/p/tests/check.sh && bash modules/q/tests/check.sh && bash gate.sh --ref HEAD`\n' > "$U/AGENTS.md"
( cd "$U" && git init -q && git checkout -q -b main && git add -A && git -c user.name=t -c user.email=t@t commit -qm init \
  && git worktree add -q -b claude/u "$T/wtu" main ) > /dev/null 2>&1
echo x > "$T/wtu/modules/p/new"
"$B/check" --local "$T/wtu" --out "$T/s12" > "$T/s12.out"
check "$(ran "$T/s12")" "bash modules/core/tests/check.sh|bash modules/p/tests/check.sh|bash gate.sh --ref HEAD|" "a module every other module declares (the core) runs on any change under modules/: its suite checks them all"
check "$(grep -c 'modules/core checks every module' "$T/s12.out")" "0" "…said in the summary's reason, not the scope line"

echo "the scope map: .claude/check-scope.json, for a line that is not one suite per module (check-scope-repos, 2026-11-24; regatta#159's cases)"
V="$T/mapped"; mkdir -p "$V/hooks" "$V/bin" "$V/lib" "$V/docs" "$V/.claude"
printf 'echo lint\n' > "$V/lint.sh"; printf 'echo hooks\n' > "$V/hooks/test_hooks.sh"; printf 'echo tool\n' > "$V/bin/test_tool.sh"
printf 'h\n' > "$V/hooks/h.py"; printf 't\n' > "$V/bin/tool"; printf 'l\n' > "$V/lib/a.py"; printf 'd\n' > "$V/docs/d.md"
printf -- '- check: `bash lint.sh && bash hooks/test_hooks.sh && bash bin/test_tool.sh`\n' > "$V/AGENTS.md"
cat > "$V/.claude/check-scope.json" <<'J'
{"commands": {"hooks/test_hooks.sh": ["hooks/"], "test_tool": ["bin/tool*", "lib/*.py"]},
 "untested": ["docs/", "*.md"]}
J
( cd "$V" && git init -q && git checkout -q -b main && git add -A && git -c user.name=t -c user.email=t@t commit -qm init \
  && git worktree add -q -b claude/v "$T/wtv" main ) > /dev/null 2>&1
W="$T/wtv"
vback() { ( cd "$W" && git reset -q --hard main && git clean -fdq ) > /dev/null 2>&1; }
"$B/check" --local "$W" --out "$T/v0" > "$T/v0.out"
check "$(tail -1 "$T/v0/summary"):$(grep '^check: scope' "$T/v0.out")" "DONE 3/3:check: scope — the whole line: nothing changed since main" "a map, nothing changed: the whole line"
echo x >> "$W/hooks/h.py"
"$B/check" --local "$W" --out "$T/v1" > "$T/v1.out"
check "$(ran "$T/v1")" "bash lint.sh|bash hooks/test_hooks.sh|" "a path a command's glob claims (a trailing /: the folder): that command, and every command the map does not name"
check "$(grep '^SKIP' "$T/v1/summary")" "SKIP bash bin/test_tool.sh — no change in what .claude/check-scope.json gives it since main" "…the other named one skipped, with why"
check "$(grep '^check: scope' "$T/v1.out")" "check: scope — 2 of 3 script(s): hooks/h.py changed since main" "…the scope line names the path"
vback; echo x >> "$W/lib/a.py"; echo y >> "$W/bin/tool"
"$B/check" --local "$W" --out "$T/v2" > "$T/v2.out"
check "$(ran "$T/v2")" "bash lint.sh|bash bin/test_tool.sh|" "a key by basename without .sh; a * glob"
check "$(grep '^check: scope' "$T/v2.out")" "check: scope — 2 of 3 script(s): bin/tool and 1 more changed since main" "…more than one path: the first and a count"
vback; echo x >> "$W/docs/d.md"; echo x >> "$W/AGENTS.md"
"$B/check" --local "$W" --out "$T/v3" > /dev/null
check "$(ran "$T/v3"):$(tail -1 "$T/v3/summary")" "bash lint.sh|:DONE 1/1" "paths the untested globs match: only the commands the map does not name"
vback; echo x > "$W/stray.txt"; echo x >> "$W/hooks/h.py"
"$B/check" --local "$W" --out "$T/v4" > "$T/v4.out"
check "$(tail -1 "$T/v4/summary")" "DONE 3/3" "a path no glob claims: the whole line (a wrong map fails safe)"
check "$(grep '^check: scope' "$T/v4.out")" "check: scope — the whole line: stray.txt changed, which no command in .claude/check-scope.json claims" "…naming it"
vback; printf '{"commands": {"gone.sh": ["x/"], "test_tool": ["bin/"]}}\n' > "$W/.claude/check-scope.json"
"$B/check" --local "$W" --out "$T/v5" > "$T/v5.out"
check "$(tail -1 "$T/v5/summary")" "DONE 3/3" "the map itself changed, unclaimed: the whole line"
check "$(grep '^check: note' "$T/v5.out")" "check: note — .claude/check-scope.json names gone.sh, which the check line has not" "a key that names no command of the line: said"
vback; printf '{"commands": [' > "$W/.claude/check-scope.json"
"$B/check" --local "$W" --out "$T/v6" > "$T/v6.out"; rc=$?
check "$rc:$(tail -1 "$T/v6/summary")" "0:DONE 3/3" "a map that cannot be read: the whole line, and the check still runs"
check "$(grep -c '^check: scope — the whole line: .claude/check-scope.json could not be read' "$T/v6.out")" "1" "…said"
vback; printf '{"commands": {"test_tool": "bin/"}}\n' > "$W/.claude/check-scope.json"
"$B/check" --local "$W" --out "$T/v6b" > "$T/v6b.out"
check "$(grep -c 'could not be read (not {' "$T/v6b.out")" "1" "a map of the wrong shape (a glob not in a list): the same"
vback; rm "$W/.claude/check-scope.json"; echo x >> "$W/hooks/h.py"
"$B/check" --local "$W" --out "$T/v7" > "$T/v7.out"
check "$(tail -1 "$T/v7/summary"):$(grep -c '^check: scope' "$T/v7.out")" "DONE 3/3:0" "no map and no modules/: the whole line, no scope said"
vback; printf '{"commands": {"test_tool": ["bin/"]}, "untested": [".claude/", "stray.txt"]}\n' > "$W/.claude/check-scope.json"; echo x > "$W/stray.txt"
"$B/check" --local "$W" --out "$T/v8" > /dev/null
check "$(ran "$T/v8")" "bash lint.sh|bash hooks/test_hooks.sh|" "attended: the branch's own map (it places its own change and stray.txt)"
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$W" --out "$T/v9" > "$T/v9.out"
check "$(tail -1 "$T/v9/summary")" "DONE 3/3" "unattended: main's map, never the branch's: a branch cannot widen its own skips"
check "$(grep '^check: scope' "$T/v9.out")" "check: scope — the whole line: .claude/check-scope.json changed, which no command in main:.claude/check-scope.json claims" "…said with the ref"
vback; mkdir -p "$W/modules/x/.claude-plugin"; echo '{"name":"x"}' > "$W/modules/x/.claude-plugin/plugin.json"; echo x >> "$W/hooks/h.py"
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$W" --out "$T/v9b" > "$T/v9b.out"
check "$(tail -1 "$T/v9b/summary")" "DONE 3/3" "unattended: a modules/ folder the branch made (plugin.json and all) is no module: main's map must place it, so the whole line"
check "$(grep '^check: scope' "$T/v9b.out")" "check: scope — the whole line: modules/x/.claude-plugin/plugin.json changed, which no command in main:.claude/check-scope.json claims" "…said"
vback; printf '{"commands": {"hooks/test_hooks.sh": ["hooks/"], "gone\\nmore": ["y/"]}, "untested": [".claude/"]}\n' > "$W/.claude/check-scope.json"; echo x >> "$W/hooks/h.py"
"$B/check" --local "$W" --out "$T/v9c" > "$T/v9c.out" 2>&1; rc=$?
check "$rc:$(ran "$T/v9c")" "0:bash lint.sh|bash hooks/test_hooks.sh|bash bin/test_tool.sh|" "a map key holding a line break: no crash, its verdicts read as before"
check "$(grep '^check: note' "$T/v9c.out")" "check: note — .claude/check-scope.json names gone more, which the check line has not" "…its note on one line"
# a map that is a link: unattended, read through it, one level, as attended `cat` reads it
vback; ( cd "$V" && git mv .claude/check-scope.json scope.json && ln -s ../scope.json .claude/check-scope.json && git add -A \
  && git -c user.name=t -c user.email=t@t commit -qm link ) > /dev/null 2>&1; vback; echo x >> "$W/hooks/h.py"
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$W" --out "$T/v9d" > /dev/null
check "$(ran "$T/v9d")" "bash lint.sh|bash hooks/test_hooks.sh|" "unattended, main's map a link: the file it names is read"
( cd "$V" && rm .claude/check-scope.json && ln -s ../../elsewhere.json .claude/check-scope.json && git add -A \
  && git -c user.name=t -c user.email=t@t commit -qm uplink ) > /dev/null 2>&1; vback; echo x >> "$W/hooks/h.py"
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$W" --out "$T/v9e" > "$T/v9e.out"
check "$(tail -1 "$T/v9e/summary"):$(grep -c 'main:.claude/check-scope.json (a link out of its tree) could not be read' "$T/v9e.out")" "DONE 3/3:1" "…a link out of the tree: the whole line, said"
( cd "$V" && git reset -q --hard HEAD~2 ) > /dev/null 2>&1
vback; ln -sf nowhere.json "$W/.claude/check-scope.json"; echo x >> "$W/hooks/h.py"
"$B/check" --local "$W" --out "$T/v9f" > "$T/v9f.out"
check "$(tail -1 "$T/v9f/summary"):$(grep -c '^check: scope — the whole line: .claude/check-scope.json could not be read' "$T/v9f.out")" "DONE 3/3:1" "attended, a map that is a dangling link: a map that cannot be read, the whole line, said"
# .claude itself a link on the ref: unattended, followed one level to its folder in the tree
( cd "$V" && git mv .claude conf && ln -s conf .claude && git add -A && git -c user.name=t -c user.email=t@t commit -qm dirlink ) > /dev/null 2>&1
vback; echo x >> "$W/hooks/h.py"
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$W" --out "$T/v9g" > /dev/null
check "$(ran "$T/v9g")" "bash lint.sh|bash hooks/test_hooks.sh|" "unattended, main's .claude a link: the map in the folder it names is read"
( cd "$V" && git reset -q --hard HEAD~1 ) > /dev/null 2>&1
vback
# with modules/: the module rule and the map add up
mkdir -p "$R/tools" && printf 't\n' > "$R/tools/t.sh"
printf '{"commands": {"modules/c/tests/check.sh": ["tools/"]}}\n' > "$R/.claude-scope.tmp"; mkdir -p "$R/.claude"; mv "$R/.claude-scope.tmp" "$R/.claude/check-scope.json"
( cd "$R" && git add -A && git -c user.name=t -c user.email=t@t commit -qm map ) > /dev/null 2>&1
back; echo x >> "$S/tools/t.sh"
"$B/check" --local "$S" --out "$T/v10" > "$T/v10.out"
check "$(ran "$T/v10")" "bash always.sh|bash modules/c/tests/check.sh|" "modules/ and a map: a path outside modules/ the map gives a module's suite runs that suite alone"
back; echo x >> "$S/tools/t.sh"; echo x > "$S/modules/a/new"
"$B/check" --local "$S" --out "$T/v11" > /dev/null
check "$(ran "$T/v11")" "bash always.sh|bash modules/a/tests/check.sh|bash modules/b/tests/check.sh|bash modules/c/tests/check.sh|" "…beside the module rule's own: either runs a suite"
back; printf 'more\n' >> "$S/docs/one.md"
"$B/check" --local "$S" --out "$T/v12" > "$T/v12.out"
check "$(tail -1 "$T/v12/summary"):$(grep '^check: scope' "$T/v12.out")" "DONE 5/5:check: scope — the whole line: docs/one.md changed, which no command in .claude/check-scope.json claims" "…with a map, the module rule's docs/ leniency is the map's to give: unplaced, the whole line"
back; printf 'more\n' >> "$S/docs/one.md"; printf '{"commands": {"modules/c/tests/check.sh": ["tools/"]}, "untested": ["docs/", ".claude/"]}\n' > "$S/.claude/check-scope.json"
"$B/check" --local "$S" --out "$T/v12b" > /dev/null
check "$(ran "$T/v12b")" "bash always.sh|" "…placed by its untested, as the module rule alone placed it"
back; printf 'x\n' > "$S/stray.txt"
"$B/check" --local "$S" --out "$T/v13" > "$T/v13.out"
check "$(tail -1 "$T/v13/summary"):$(grep '^check: scope' "$T/v13.out")" "DONE 5/5:check: scope — the whole line: stray.txt changed, which no command in .claude/check-scope.json claims" "…and a path neither places runs the whole line"
# check_scope.py itself: no CHECK_MAP_SRC, no map, whatever the checkout holds (share.sh's road: regatta's PR CI
# judges by the module rule alone, unchanged)
sc() { CHECK_CMDS="$(printf '%s\n' "bash always.sh" "bash modules/c/tests/check.sh")" python3 "$B/check_scope.py" "$R" main "$@"; }
check "$(sc tools/t.sh | head -1)" "SCOPE	the whole line: tools/t.sh changed, outside modules/" "check_scope.py with no CHECK_MAP_SRC: the module rule alone, the checkout's map unread"
check "$(CHECK_MAP_SRC=m CHECK_MAP="$(cat "$R/.claude/check-scope.json")" sc tools/t.sh | tr '\n' '|')" \
  "SCOPE	2 of 2 script(s): tools/t.sh changed since main|RUN	not a module's suite: runs every time|RUN	tools/t.sh changed, which m gives it|" "…given the map, its verdicts"
# bro's sidecar (the builder pilot's CI, 2026-12-07): bro/ and .bro/ reach no module's suite, as docs/ does, and run
# the line's sidecar command, guarded as the line writes it; any other change leaves that command a SKIP
bcmds="$(printf '%s\n' "bash always.sh" "bash modules/c/tests/check.sh" "{ [ ! -f .github/ci/bro.sh ] || bash .github/ci/bro.sh; }")"
bc() { CHECK_CMDS="$bcmds" python3 "$B/check_scope.py" "$R" main "$(printf '%s\n' "$@")" | cut -f1 | tr '\n' ' '; }   # the paths: one argument, a line each
check "$(bc bro/src/bros/x.py .bro/config.toml)" "SCOPE RUN SKIP RUN " "check_scope.py: a bro/ and .bro/ change runs the sidecar's command and no module's suite"
check "$(CHECK_CMDS="$bcmds" python3 "$B/check_scope.py" "$R" main "$(printf '.bro/config.toml\nbro/setup.sh\n')" | sed -n '1p;4p' | tr '\n' '|')" \
  "SCOPE	2 of 3 script(s): .bro/config.toml changed since main|RUN	.bro/config.toml changed, which bro's sidecar check reads|" "…said, the first sidecar path named"
check "$(bc docs/d.md)" "SCOPE RUN SKIP SKIP " "…a docs/ change leaves the sidecar's command a SKIP"
check "$(bc modules/c/x.py)" "SCOPE RUN RUN SKIP " "…and a module's change too"
check "$(bc bro/README.md tools/t.sh)" "SCOPE RUN RUN RUN " "…a path outside modules/ beside it still runs the whole line"
check "$(bc broker/x.py | cut -d' ' -f1-4)" "SCOPE RUN RUN RUN" "…a folder that only starts with bro is no sidecar path"
check "$(CHECK_MAP_SRC=m CHECK_MAP="$(cat "$R/.claude/check-scope.json")" bc bro/x.py)" "SCOPE RUN RUN RUN " \
  "…with a map the sidecar's paths are the map's to place: unplaced, the whole line"
check "$(sc bro/x.py | head -1)" "SCOPE	the whole line: bro/x.py changed, outside modules/" \
  "…and a line with no sidecar command leaves bro/ a plain path: the whole line"
BS="$T/sidecar"; mkdir -p "$BS/modules/c/tests" "$BS/.github/ci"; : > "$BS/modules/c/tests/check.sh"; : > "$BS/.github/ci/bro.sh"
( cd "$BS" && git init -q && git add -A && git -c user.name=t -c user.email=t@t commit -qm one ) > /dev/null 2>&1
check "$(CHECK_CMDS="bash modules/c/tests/check.sh" python3 "$B/check_scope.py" "$BS" HEAD bro/x.py | cut -f1 | tr '\n' ' ')" "SCOPE SKIP " \
  "…but a checkout holding the sidecar's script places bro/ even for a subset of the line (share.sh's Linux list)"
# an in_place entry the base's own .gitignore ignores is local state (pr route's judge): a records PR's paths under it
# reach no suite, as docs/ does; the same entry tracked and not ignored is the vault's, and runs the whole line
L="$T/lstate"; mkdir -p "$L/modules/c/tests" "$L/.claude"; : > "$L/modules/c/tests/check.sh"
printf '{"in_place": ["dreams/"]}\n' > "$L/.claude/workflow.json"; printf '/dreams/\n' > "$L/.gitignore"
( cd "$L" && git init -q && git add -A && git -c user.name=t -c user.email=t@t commit -qm one ) > /dev/null 2>&1
lc() { CHECK_CMDS="bash modules/c/tests/check.sh" python3 "$B/check_scope.py" "$L" "$@"; }
check "$(lc HEAD dreams/2026-12-04.md | tr '\n' '|')" "SCOPE	0 of 1 script(s):  changed since HEAD|SKIP	no change under modules/c or what it uses since HEAD|" \
  "check_scope.py: a path under an in_place entry the base ignores reaches no suite"
check "$(CHECK_SCOPE_BASE=HEAD lc "the pull request's base" dreams/2026-12-04.md | sed -n 2p | cut -f1)" "SKIP" "…the base named by CHECK_SCOPE_BASE (share.sh's road)"
check "$(lc "the pull request's base" dreams/2026-12-04.md | head -1)" "SCOPE	the whole line: dreams/2026-12-04.md changed, outside modules/" "…a base that names no commit: the whole line"
printf '' > "$L/.gitignore"; ( cd "$L" && git add -A && git -c user.name=t -c user.email=t@t commit -qm two ) > /dev/null 2>&1
check "$(lc HEAD dreams/2026-12-04.md | head -1)" "SCOPE	the whole line: dreams/2026-12-04.md changed, outside modules/" "…an in_place entry the base does not ignore: the whole line"
# a root file only some modules' suites read from the tree runs those suites alone (ci-churn, 2026-12-13): the core
# reads .claude/workflow.json; .helloworld/ is helloworld's dot folder; any other root file still runs the line
RR="$T/rootreaders"; mkdir -p "$RR/modules/regatta/tests" "$RR/modules/helloworld/tests" "$RR/modules/c/tests" "$RR/modules/helm/tests"
: > "$RR/modules/regatta/tests/check.sh"; : > "$RR/modules/regatta/tests/classes.sh"; : > "$RR/modules/helloworld/tests/check.sh"; : > "$RR/modules/c/tests/check.sh"; : > "$RR/modules/helm/tests/check.sh"
( cd "$RR" && git init -q && git add -A && git -c user.name=t -c user.email=t@t commit -qm one ) > /dev/null 2>&1
rrcmds="$(printf '%s\n' "bash modules/regatta/tests/check.sh" "bash modules/regatta/tests/classes.sh" "bash modules/helloworld/tests/check.sh" "bash modules/c/tests/check.sh" "bash modules/helm/tests/check.sh")"
rr() { CHECK_CMDS="$rrcmds" python3 "$B/check_scope.py" "$RR" HEAD "$(printf '%s\n' "$@")" | cut -f1 | tr '\n' ' '; }
check "$(rr .claude/workflow.json)" "SCOPE RUN RUN SKIP SKIP RUN " "check_scope.py: .claude/workflow.json runs the core's suites and helm's (its readers) alone"
check "$(rr .helloworld/allowlist.txt)" "SCOPE SKIP SKIP RUN SKIP SKIP " "…as .helloworld/ runs helloworld's alone"
check "$(rr .claude/workflow.json modules/c/x.py)" "SCOPE RUN RUN SKIP RUN RUN " "…beside a module's change, that module's suite too"
check "$(rr .gitignore)" "SCOPE RUN RUN RUN RUN RUN " "…any other root file still runs the whole line"
check "$(CHECK_MAP_SRC=m CHECK_MAP='{"commands": {}}' rr .claude/workflow.json)" "SCOPE RUN RUN RUN RUN RUN " "…and with a map, placing it is the map's: unplaced, the whole line"
# keys: a command led by an assignment names its script; the whole command names it too
N="$T/nomods"; mkdir -p "$N/docs"
nc() { CHECK_CMDS="$(printf '%s\n' "V=1 bash x/one.sh --fast" "python3 two.py check ." "bash three.sh")" CHECK_MAP_SRC=m CHECK_MAP="$1" \
  python3 "$B/check_scope.py" "$N" main "$2" | sed 1d | cut -f1 | tr '\n' ' '; }
check "$(nc '{"commands": {"one": ["a/"], "python3 two.py check .": ["b/"], "three.sh": ["c/"]}}' a/f)" "RUN SKIP SKIP " "a key by basename past a NAME=value word; one by the whole command"
check "$(nc '{"commands": {"one": ["a/"], "python3 two.py check .": ["b/"], "three.sh": ["c/"]}}' b/f)" "SKIP RUN SKIP " "…the whole command's globs"
check "$(nc '{"commands": {"one": ["a/"]}}' docs/d.md)" "RUN RUN RUN " "no modules/: docs/ is no exception, a path the map leaves unplaced runs the whole line"
check "$(nc '{"commands": {"one": ["a/"]}, "untested": ["docs/"]}' docs/d.md)" "SKIP RUN RUN " "…placed by untested: only the commands the map does not name run"
check "$(nc '[]' a/f)" "RUN RUN RUN " "a map that is no JSON object: the whole line"
mkdir -p "$N/modules/vpc"; printf 'x\n' > "$N/modules/vpc/main.tf"
check "$(nc '{"commands": {"one": ["a/"]}}' modules/vpc/main.tf)" "RUN RUN RUN " "a plain modules/ folder (no plugin.json): no module rule, the map must place its paths"
check "$(CHECK_MAP_REF=no-such-ref nc '{"commands": {"one": ["a/"]}}' a/f)" "RUN RUN RUN " "the modules of an unreadable ref: the whole line"
# a plugin module whose suite the line lacks (a line that is one runner): the map must place its paths
mkdir -p "$N/modules/p/.claude-plugin" "$N/modules/p/bin"; echo '{"name":"p"}' > "$N/modules/p/.claude-plugin/plugin.json"
all3='"python3 two.py check .": ["b/"], "three.sh": ["c/"]'
# the JSON is made outside "$(…)": macOS bash 3.2 brace-expands a {a, b} there (AGENTS.md's Traps)
j1="{\"commands\": {\"one\": [\"a/\"], $all3}}"; j2="{\"commands\": {\"one\": [\"a/\", \"modules/p/\"], $all3}}"
check "$(nc "$j1" modules/p/bin/tool)" "RUN RUN RUN " "a plugin module with no suite on the line: the module rule leaves its path unplaced, so the whole line"
check "$(nc "$j2" modules/p/bin/tool)" "RUN SKIP SKIP " "…placed by the map: the command its glob names"
check "$(CHECK_CMDS="bash x/one.sh" CHECK_MAP_SRC=m CHECK_MAP='{"commands": []}' python3 "$B/check_scope.py" "$N" main a/f | head -1)" \
  'SCOPE	the whole line: m could not be read (not {"commands": {name: [glob, …]}, "untested": [glob, …]})' "a falsy value of the wrong shape: a map that cannot be read, not an empty one"
rm -rf "$N/modules/p"
# a key in the ~ spelling of a command led by HOME, as --only takes it; a ~ command matches its expanded path
tl="~"
hk() { HOME="$T/hm" CHECK_CMDS="$1" CHECK_MAP_SRC=m CHECK_MAP="{\"commands\": {\"$2\": [\"a/\"]}, \"untested\": [\"b/\"]}" \
  python3 "$B/check_scope.py" "$N" main b/f | sed 1d | cut -f1 | tr '\n' ' '; }
check "$(hk "bash $T/hm/x/lint.sh" "$tl/x/lint.sh")" "SKIP " "a key in the ~ spelling names a command led by HOME's path"
check "$(hk "bash $tl/x/lint.sh" "$T/hm/x/lint.sh")" "SKIP " "…and a key of the expanded path names a ~ command"
( cd "$R" && git rm -rq .claude tools && git -c user.name=t -c user.email=t@t commit -qm unmap ) > /dev/null 2>&1; back

echo "the pass memory: a script that passed on this exact tree is not run again"
export CHECK_PASS_TTL=3600
git -C "$U" update-ref refs/remotes/origin/main main   # a tracking ref: the base the HEAD key reads first
"$B/check" --local "$T/wtu" --out "$T/u1" > /dev/null; ( cd "$T/wtu" && git add -A && git -c user.name=t -c user.email=t@t commit -qm p ) > /dev/null 2>&1
"$B/check" --local "$T/wtu" --out "$T/u2" > /dev/null
check "$(grep -c '^PASSED' "$T/u2/summary"):$(grep -c 'rc=0 [0-9]*s bash gate.sh --ref HEAD' "$T/u2/summary")" "2:1" "a command naming HEAD is remembered with the commit: after a commit of the same tree it runs again, the others are PASSED"
"$B/check" --local "$T/wtu" --out "$T/u3" > /dev/null
check "$(grep -c '^PASSED' "$T/u3/summary")" "3" "…and is remembered for that commit"
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$T/wtu" --out "$T/u4" > /dev/null
check "$(grep -c '^PASSED' "$T/u4/summary")" "0" "an attended pass does not answer an unattended run: the mode is in the record"
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$T/wtu" --out "$T/u5" > /dev/null
check "$(grep -c '^PASSED' "$T/u5/summary")" "3" "…an unattended one does"
"$B/check" --local "$T/wtu" --out "$T/u6" > "$T/u6.out"; rc=$?
check "$rc:$(tail -1 "$T/u6/summary"):$(grep -c 'rc=' "$T/u6.out")" "0:DONE 3/3:0" "a run remembered whole runs nothing: DONE at once"
X=$(git -C "$U" -c user.name=t -c user.email=t@t commit-tree "main^{tree}" -p main -m elsewhere); git -C "$U" update-ref refs/remotes/origin/main "$X"
"$B/check" --local "$T/wtu" --out "$T/u6a" > /dev/null
check "$(grep -c '^PASSED.* bash gate.sh --ref HEAD$' "$T/u6a/summary")" "1" "a main that moves elsewhere keeps a command naming HEAD's pass (its merge base is the same)"
( cd "$U" && git merge -q --ff-only claude/u ) > /dev/null 2>&1
check "$(git -C "$U" rev-parse main)" "$(git -C "$T/wtu" rev-parse HEAD)" "…(the fixture's local main took HEAD)"
"$B/check" --local "$T/wtu" --out "$T/u6b" > /dev/null
check "$(grep -c '^PASSED.* bash gate.sh --ref HEAD$' "$T/u6b/summary")" "1" "…and so does a local main taking HEAD in while origin/main has not: origin/main is the base"
git -C "$U" update-ref refs/remotes/origin/main claude/u
"$B/check" --local "$T/wtu" --out "$T/u7" > /dev/null
check "$(grep -c '^PASSED.* bash gate.sh --ref HEAD$' "$T/u7/summary"):$(grep -c 'rc=0 [0-9]*s bash gate.sh --ref HEAD' "$T/u7/summary")" "0:1" "a command naming HEAD is remembered with its merge base too: once main fast-forwards onto that commit (the gate's whole-tree case) it runs again"
check "$(grep -c '^PASSED' "$T/u7/summary")" "2" "…while the suites not naming HEAD that passed before keep their passes"
H=$(git -C "$T/wtu" rev-parse HEAD); ut=$(ls -t "$T/logs/passed" | head -1)
check "$(awk -F'\t' '$4 == "bash gate.sh --ref HEAD" { print $3 }' "$T/logs/passed/$ut" | sort -u | grep -c "^$H@$H\$"):$(awk -F'\t' '$4 != "bash gate.sh --ref HEAD" && index($3, "@") { n++ } END { print n + 0 }' "$T/logs/passed/$ut")" "1:0" "…recorded as <HEAD>@<merge base>, the gate's row only"
"$B/check" --local "$T/wtu" --out "$T/u8" > /dev/null
check "$(grep -c '^PASSED.* bash gate.sh --ref HEAD$' "$T/u8/summary")" "1" "…then is remembered for that merge base"
git -C "$U" update-ref refs/remotes/origin/main "$X"
printf 'git update-ref refs/remotes/origin/main HEAD; echo gate "$@"\n' > "$T/wtu/gate.sh"
"$B/check" --local "$T/wtu" --out "$T/u8r" > /dev/null
# u8r's tree is new (gate.sh changed), so the newest record is its own: a pass kept under the fork read after
# the run (no compare) or before it would leave a gate row there; the reset and u8s below catch only the latter
check "$(awk -F'\t' '$4 == "bash gate.sh --ref HEAD"' "$T/logs/passed/$(ls -t "$T/logs/passed" | head -1)" | wc -l | tr -d ' ')" "0" "…nor kept under either fork: u8r's tree holds no gate row"
git -C "$U" update-ref refs/remotes/origin/main "$X"   # the fork as u8r's gate started: a pass kept under it would answer
"$B/check" --local "$T/wtu" --out "$T/u8s" > /dev/null
check "$(grep -c 'rc=0 [0-9]*s bash gate.sh --ref HEAD' "$T/u8r/summary"):$(grep -c 'rc=0 [0-9]*s bash gate.sh --ref HEAD' "$T/u8s/summary")" "1:1" "a pass whose fork moved onto HEAD while it ran is not remembered: it runs again"
git -C "$T/wtu" checkout -q -- gate.sh
git -C "$U" update-ref -d refs/remotes/origin/main
"$B/check" --local "$T/wtu" --out "$T/u8f" > /dev/null
check "$(grep -c '^PASSED.* bash gate.sh --ref HEAD$' "$T/u8f/summary")" "1" "…without origin/main the key reads the local main (HEAD in it: the whole-tree pass)"
I=$(git -C "$U" rev-parse "$X^"); git -C "$U" update-ref refs/remotes/origin/trunk "$X"
mkdir -p "$U/.claude"; printf '{"main": "trunk"}\n' > "$U/.claude/workflow.json"   # untracked, in the main checkout
printf 'echo gate2 "$@"\n' > "$T/wtu/gate.sh"; "$B/check" --local "$T/wtu" --out "$T/u8w" > /dev/null
check "$(awk -F'\t' '$4 == "bash gate.sh --ref HEAD" { print $3 }' "$T/logs/passed/$(ls -t "$T/logs/passed" | head -1)")" "$H@$I" "the key's base is the primary branch the main checkout's workflow.json names (origin/trunk, not main)"
# check-inline-isolated: check's own snippets import nothing from the folder it is started in. The plant marks itself and
# hands over the real module, so a bare snippet still answers and the marker alone tells
cat > "$T/wtu/json.py" <<'PLANT'
import os, sys
with open(os.environ["PLANT_MARK"], "a") as f:
    f.write("json from %r\n" % (sys.argv[:2],))
_here = os.path.dirname(os.path.abspath(__file__))
sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != _here]
sys.dont_write_bytecode = True
del sys.modules[__name__]
__import__(__name__)
PLANT
export PLANT_MARK="$T/plant.ran"; rm -f "$PLANT_MARK"
check "$(cd "$T/wtu" && PYTHONDONTWRITEBYTECODE=1 python3 -c 'import json; print(json.dumps(1))') $(grep -c '^json from' "$PLANT_MARK")" "1 1" "a json.py planted in the worktree: a bare snippet started there loads it"
rm -f "$PLANT_MARK"
( cd "$T/wtu" && "$B/check" --local "$T/wtu" --out "$T/u8p" ) > /dev/null
check "$(cat "$PLANT_MARK" 2>/dev/null)" "" "…check started there never does"
check "$(awk -F'\t' '$4 == "bash gate.sh --ref HEAD" { print $3 }' "$T/logs/passed/$(ls -t "$T/logs/passed" | head -1)")" "$H@$I" "…and still reads the primary branch from workflow.json"
unset PLANT_MARK; rm -rf "$T/wtu/json.py" "$T/wtu/__pycache__"
# …and the text, for the snippets whose imports (os, sys) are loaded before any plant could answer: each python3 given a
# flag, `-` or a heredoc is `python3 -I -B -c`, bar the words of the --only refusal
# (each isolated start is cut out first, so it hides no bare one on its line)
bare() { grep -n '' "$1" | grep -vE '^[0-9]+:[[:space:]]*#' | sed 's/python3 -I -B -c //g; s/(python3 -m unittest, or pytest)//' | grep -E 'python[0-9.]*"?[[:space:]]*(-|<|\||$)' | cut -d: -f1 | tr '\n' ' '; }
printf '%s\n' "python3 -I -B -c 'x'" 'python3 "$here/x.py" -c' '# python3 -c' "python3 -c 'x'" 'python3 - a' "python3 <<'PY'" "python3 -I -c 'x'" "python3 -I -B -c 'x' | python3 -c 'y'" 'x | python3' 'x | python3 | y' > "$T/bare.txt"
check "$(bare "$T/bare.txt")" "4 5 6 7 8 9 10 " "the text scan passes the isolated form and a script by its path, and names each other start"
check "$(bare "$B/check")" "" "check's text: every inline python3 is python3 -I -B -c (the lines that are not, none)"
rm -rf "$U/.claude"; git -C "$U" symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/trunk
printf 'echo gate3 "$@"\n' > "$T/wtu/gate.sh"; "$B/check" --local "$T/wtu" --out "$T/u8h" > /dev/null
check "$(awk -F'\t' '$4 == "bash gate.sh --ref HEAD" { print $3 }' "$T/logs/passed/$(ls -t "$T/logs/passed" | head -1)")" "$H@$I" "…else origin's HEAD"
git -C "$U" symbolic-ref -d refs/remotes/origin/HEAD; git -C "$U" update-ref -d refs/remotes/origin/trunk; git -C "$T/wtu" checkout -q -- gate.sh
"$B/check" "$T/wtu" --verify > "$T/u9.out"; rc=$?
check "$rc:$(grep -c '^PASSED.* bash gate.sh --ref HEAD$' "$T/u9.out")" "0:1" "--verify takes a HEAD command's <HEAD>@<base> pass on that commit"
python3 -c 'import sys; p, h = sys.argv[1:]; r = [l for l in open(p) if "\t" + h + "@" + h + "\t" not in l]; open(p, "w").writelines(r)' "$T/logs/passed/$ut" "$H"
"$B/check" "$T/wtu" --verify > "$T/u10.out"; rc=$?
check "$rc:$(grep -c '^PASSED.* bash gate.sh --ref HEAD$' "$T/u10.out")" "0:1" "…whatever fork it was judged from (a delta pass before main moved)"
python3 -c 'import sys; p, h = sys.argv[1:]; t = open(p).read(); open(p, "w").write(t.replace("\t" + h + "@", "\t" + "0" * 40 + "@"))' "$T/logs/passed/$ut" "$H"
"$B/check" "$T/wtu" --verify > "$T/u11.out"; rc=$?
check "$rc:$(grep -c '^MISSING.* bash gate.sh --ref HEAD$' "$T/u11.out")" "1:1" "…but never another commit's"
rm -rf "$T/logs/passed"
echo m > "$S/modules/a/new"
"$B/check" --local "$S" --out "$T/m1" > /dev/null; rc=$?
check "$rc:$(tail -1 "$T/m1/summary")" "0:DONE 3/3" "a first run: runs and passes"
check "$(ls "$T/logs/passed" | wc -l | tr -d ' ')" "1" "…remembered under \$CHECK_LOGS/passed/<tree>"
"$B/check" --local "$S" --out "$T/m2" > "$T/m2.out"; rc=$?
check "$rc:$(tail -1 "$T/m2/summary")" "0:DONE 3/3" "the same tree again: passed, nothing run"
check "$(ls "$T/m2" | grep -c '\.log$')" "0" "…no script log"
check "$(sed -n 3p "$T/m2/summary" | sed -E 's/^PASSED [0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2} bash always\.sh$/FORM/')" "FORM" "…a line: PASSED, when, the command"
check "$(grep -c '^PASSED' "$T/m2.out")" "3" "…on stdout too"
"$B/check" --local "$S" --fresh --out "$T/m3" > /dev/null
check "$(ls "$T/m3" | grep -c '\.log$')" "3" "--fresh: run again"
echo n > "$S/modules/a/new"
"$B/check" --local "$S" --out "$T/m4" > /dev/null
check "$(ls "$T/m4" | grep -c '\.log$')" "3" "a changed tree (uncommitted): run again"
"$B/check" --local "$S" --only modules/a/tests/check.sh --out "$T/m5" > /dev/null
check "$(grep -c '^PASSED' "$T/m5/summary")" "1" "--only: the memory still answers"
printf 'exit 4\n' > "$S/modules/a/tests/check.sh"
"$B/check" --local "$S" --out "$T/m6" > /dev/null; "$B/check" --local "$S" --out "$T/m7" > /dev/null; rc=$?
check "$rc:$(grep -c '^PASSED' "$T/m7/summary"):$(grep -c 'rc=4' "$T/m7/summary")" "1:2:1" "a failed script is not remembered: it runs again, the passed ones are not"
( cd "$S" && git checkout -q -- . ) > /dev/null 2>&1
CHECK_PASS_TTL=1 "$B/check" --local "$S" --out "$T/m8" > /dev/null; sleep 2
CHECK_PASS_TTL=1 "$B/check" --local "$S" --out "$T/m9" > /dev/null
check "$(grep -c '^PASSED' "$T/m9/summary")" "0" "a record older than CHECK_PASS_TTL is not used"
CHECK_PASS_TTL=0 "$B/check" --local "$S" --out "$T/m10" > /dev/null
check "$(grep -c '^PASSED' "$T/m10/summary")" "0" "CHECK_PASS_TTL=0: the memory is off"
CHECK_PASS_TTL=x "$B/check" --local "$S" > /dev/null 2>&1; check "$?" "2" "CHECK_PASS_TTL that is not a number: exit 2"
export CHECK_PASS_TTL=0

echo "--main-red: a red the way main is red lands, anything else stops (the finish-stops study's D2-B)"
# main is red: suite.sh fails the cases fails.txt names, host.sh fails the way a host's live config does. A branch
# lands past that red only when its failing cases are main's, its change touches no failing command's files, and every
# command ran to a verdict. Each case below is one way to stop; the first is the way to land.
MR="$T/mr"; mkdir -p "$MR"
cat > "$MR/suite.sh" <<'EOF'
echo "  ok   first"
f=0; while IFS= read -r c; do [ -n "$c" ] && { echo "  FAIL $c: expected [a] got [b]"; f=1; }; done < fails.txt
[ -f early ] && exit 1
echo "  ok   second"
exit $f
EOF
printf 'echo "  ok      the login loader"\necho "⚠ the host config is off" >&2\nexit 1\n' > "$MR/host.sh"
printf 'c1\nc2\n' > "$MR/fails.txt"; printf 'notes\n' > "$MR/notes.txt"
printf -- '- check: `bash suite.sh && bash host.sh`\n' > "$MR/AGENTS.md"
# main's scope map names what each red command reads (a folder by its trailing `/`) and the files no command tests: a
# root script no map names reads the whole tree, and a path the map places nowhere reaches every command (check's
# own scope), so any such change would stop
mkdir -p "$MR/.claude" "$MR/lib"; printf 'x\n' > "$MR/lib/a.txt"
printf '{"commands": {"suite.sh": ["suite.sh", "lib/"], "host.sh": ["host.sh"]}, "untested": ["notes.txt", "fails.txt", "early"]}\n' > "$MR/.claude/check-scope.json"
( cd "$MR" && git init -q && git checkout -q -b main && git add -A && git -c user.name=t -c user.email=t@t commit -qm red ) > /dev/null 2>&1
CC="$B/check_compare.py"
# unscoped <worktree> <out>: the whole line run, as a CI road's local inputs or an UNRUN command are (a scoped run's red
# is one check's scope reached, which never lands), its meta then saying CI's line was read and covers none of it
unscoped() {
  "$B/check" --local --full "$1" --out "$2" > /dev/null 2>&1
  python3 -c 'import json, sys; p = sys.argv[1]; d = json.load(open(p)); d["ci_known"] = True; json.dump(d, open(p, "w"))' "$2/.check-run.json"
}
# mrb <name> <edit…>: a branch worktree of main, the edit committed, its check run into $T/<name>; prints the worktree
mrb() {
  local n="$1" w="$T/wt-$1"; shift
  ( cd "$MR" && git worktree add -q -b "claude/$n" "$w" main ) > /dev/null 2>&1
  ( cd "$w" && eval "$*" && git add -A && git -c user.name=t -c user.email=t@t commit -qm "$n" ) > /dev/null 2>&1
  unscoped "$w" "$T/$n"
  echo "$w"
}
verdict() { python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d["verdict"], "|".join(d["reasons"]))' "$1/main-red.json"; }
W=$(mrb land 'echo more >> notes.txt')
check "$(tail -1 "$T/land/summary")" "DONE 0/2" "the branch's run: red in both commands, as main is"
check "$(ls -A "$T/land" | grep -c '^\.check-')" "2" "…its run meta and rows beside the summary, as dotfiles"
"$B/check" "$W" --main-red "$T/land" > "$T/land.mr" 2>&1; rc=$?
check "$rc" "0" "every failing case is main's, the change touches neither command: land (exit 0)"
check "$(grep -c '^MAIN-RED LAND' "$T/land.mr")" "1" "…said on one line"
check "$(verdict "$T/land")" "land " "…the record says land, no reason to stop"
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d["both"], d["branch_only"], [c["main_rc"] for c in d["commands"]])' "$T/land/main-red.json")" \
  "3 [] [1, 1]" "…three cases fail on both (two in the suite, the host's warning), none only on the branch"
check "$(grep -c "Landed past main's red" "$T/land/main-red.md")" "1" "the report the landing quotes"
check "$(grep -c '`c1`, `c2`' "$T/land/main-red.md")" "1" "…naming the cases main shares"
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["verdict"])' "$(git -C "$W" rev-parse --absolute-git-dir)/claude/main-red.json")" \
  "land" "a copy in the worktree's state, for autofinish-run's row"
check "$(git -C "$MR" worktree list | grep -c check-main)" "0" "main's checkout is gone after the compare"
check "$(cut -d' ' -f4- "$T/land/main-red/main/summary" | grep -v '^$' | tr '\n' '|')" "bash suite.sh|bash host.sh|" "main's run: the red commands alone, on main's tree"

W=$(mrb records 'echo task > TODO.md; echo release > CHANGELOG.md; mkdir -p docs/nested; for ext in md markdown txt rst; do echo prose > docs/nested/note.$ext; done')
"$B/check" "$W" --main-red "$T/records" > /dev/null 2>&1
check "$?:$(verdict "$T/records")" "0:land " "prose records reach neither red command, even where main has no map entry for them"
W=$(mrb todo-only 'echo task > TODO.md')
"$B/check" "$W" --main-red "$T/todo-only" > /dev/null 2>&1
check "$?:$(verdict "$T/todo-only")" "0:land " "a TODO.md-only branch passes the compare against red main"
W=$(mrb docs-code 'mkdir -p docs; echo code > docs/test.py')
"$B/check" "$W" --main-red "$T/docs-code" > /dev/null 2>&1
check "$?:$(verdict "$T/docs-code" | grep -c '^stop ')" "1:1" "code under docs still owns a red it reaches"
W=$(mrb records-code 'echo task > TODO.md; echo more >> suite.sh')
"$B/check" "$W" --main-red "$T/records-code" > /dev/null 2>&1
check "$?:$(verdict "$T/records-code" | grep -c 'the branch touches suite.sh')" "1:1" "prose beside a suite edit never excuses that edit"

W=$(mrb new 'echo c3 >> fails.txt')
"$B/check" "$W" --main-red "$T/new" > /dev/null 2>&1; rc=$?
check "$rc:$(verdict "$T/new")" "1:stop bash suite.sh fails 1 case(s) main's run does not: c3" "a fourth failure beside main's three: stop, naming it"
W=$(mrb twice 'echo c1 >> fails.txt')
"$B/check" "$W" --main-red "$T/twice" > /dev/null 2>&1
check "$?:$(verdict "$T/twice")" "1:stop bash suite.sh fails 1 case(s) main's run does not: c1 #2" "a case failing twice where main fails it once: stop, naming the second"
W=$(mrb touch 'echo "# a comment" >> suite.sh')
"$B/check" "$W" --main-red "$T/touch" > /dev/null 2>&1
check "$?:$(verdict "$T/touch")" "1:stop the branch touches suite.sh, a file of the failing bash suite.sh" "a branch that touches a failing suite: stop, though its cases are main's"
W=$(mrb early 'touch early')
"$B/check" "$W" --main-red "$T/early" > /dev/null 2>&1
check "$?:$(verdict "$T/early" | grep -c "^stop the branch's run of bash suite.sh lacks 1 case(s) main's run passed or failed (a run that stopped early?): second$")" "1:1" \
  "a branch run that stopped early (fewer cases, all of them main's): stop"
W=$(mrb libdir 'echo y >> lib/a.txt')
"$B/check" "$W" --main-red "$T/libdir" > /dev/null 2>&1
check "$?:$(verdict "$T/libdir" | grep -c '^stop the branch touches lib/a.txt, a file of the failing bash suite.sh')" "1:1" \
  "a change under a folder the scope map names as \`lib/\`: stop (the trailing \`/\` is the folder's every file)"
W=$(mrb reach 'echo y > other.txt')
"$B/check" "$W" --main-red "$T/reach" > /dev/null 2>&1
check "$?:$(verdict "$T/reach" | grep -c "^stop the branch's change reaches bash suite.sh by check's own scope: other.txt changed")" "1:1" \
  "a change main's map places nowhere: check's own scope runs every command, so it reaches the red ones: stop"
W=$(mrb quiet 'printf "echo boom; exit 1\n" > host.sh')
"$B/check" "$W" --main-red "$T/quiet" > /dev/null 2>&1
check "$?:$(verdict "$T/quiet" | grep -c '^stop the branch touches host.sh, a file of the failing bash host.sh')" "1:1" "a red command whose script the branch rewrote: stop"
cp -R "$T/land" "$T/noparse"; printf 'boom\n' > "$(ls "$T/noparse"/02-*.log)"
python3 "$CC" judge "$T/wt-land" --branch "$T/noparse" --main "$T/land/main-red/main" > /dev/null 2>&1
check "$?" "1" "a failing log with no case in a form the compare reads: stop"
python3 "$CC" judge "$T/wt-land" --branch "$T/noparse" --main "$T/land/main-red/main" --write "$T/noparse" > /dev/null 2>&1
check "$(verdict "$T/noparse" | grep -c "holds no failing case")" "1" "…saying the log holds no case it reads"
# an abort that prints no ok line after it: main's failure the branch neither fails nor passes is a case lost
cp -R "$T/land" "$T/lost"; printf '  ok   first\n  FAIL c1: expected [a] got [b]\n  ok   second\n' > "$(ls "$T/lost"/01-*.log)"
python3 "$CC" judge "$T/wt-land" --branch "$T/lost" --main "$T/land/main-red/main" --write "$T/lost" > /dev/null 2>&1
check "$?:$(verdict "$T/lost" | grep -c 'lacks 1 case(s) main.s run passed or failed (a run that stopped early?): c2')" "1:1" \
  "a failure main has that the branch's run lost (no ok line said it passed): stop"
# a label a log repeats: the second one's failure is not main's failure at the first
cp -R "$T/land" "$T/b-rep"; cp -R "$T/land/main-red/main" "$T/m-rep"
printf '  ok   first\n  FAIL c1: expected [a] got [b]\n  FAIL c2: expected [a] got [b]\n  ok   said\n  FAIL said: expected [a] got [b]\n  ok   second\n' > "$(ls "$T/b-rep"/01-*.log)"
printf '  ok   first\n  FAIL c1: expected [a] got [b]\n  FAIL c2: expected [a] got [b]\n  FAIL said: expected [a] got [b]\n  ok   said\n  ok   second\n' > "$(ls "$T/m-rep"/01-*.log)"
python3 "$CC" judge "$T/wt-land" --branch "$T/b-rep" --main "$T/m-rep" --write "$T/b-rep" > /dev/null 2>&1
check "$?:$(verdict "$T/b-rep" | grep -c "fails 1 case(s) main's run does not: said #2")" "1:1" \
  "a repeated label failing at its second occurrence where main fails the first: stop, naming the occurrence"
# what a command reads of the tree, by its words and main's scope map
cat > "$T/files.py" <<'PY2'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("cc", sys.argv[1]); cc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cc)
wt = sys.argv[2]; base = cc.git(wt, "rev-parse", "HEAD"); m = {"commands": {"suite.sh": ["lib/"]}}
for c, sm in (("make check", {}), ('X="$(git rev-parse --show-toplevel)" bash suite.sh', m), ("bash suite.sh", {}),
              ("bash suite.sh", m), ("bash $DIR/suite.sh", m), ("python3 ~acct-a/x/regatta check", {}),
              ("bash suite.sh *.txt", m), ("bash suite.sh modules/{x,y}/lib", m), ("bash suite.sh --conf=notes.txt", m),
              ("bash suite.sh lib/{a..b}.txt", m), ("bash suite.sh -Ilib", m), ("bash suite.sh <lib/a.txt", m),
              ("bash suite.sh @lib", m), ("PYTHONPATH=lib:x bash suite.sh", m)):
    p, g = cc.files_of(c, wt, base, sm)
    print("%s=%s" % (",".join(x or "ALL" for x in p) or "-", ",".join(g) or "-"))
PY2
check "$(python3 "$T/files.py" "$CC" "$MR" | tr '\n' ' ')" "ALL=- ALL=lib/* ALL=- suite.sh=lib/* ALL=lib/* ALL=- ALL=lib/* ALL=lib/* notes.txt,suite.sh=lib/* ALL=lib/* ALL=lib/* ALL=lib/* ALL=lib/* ALL=lib/* " \
  "a command reads the whole tree unless its words show modules or main's map names it; a computed word, a glob or brace, a redirect, an attached short value, a response file or a joined list reads it all, a --flag=path value is a path"

echo "--main-red: what fails closed"
# J <run> [<main run>]: exit and the whole verdict, never cut to a width: a long TMPDIR (a sandboxed session's) pushes a
# reason's words past any fixed column, and `cut -c` counts bytes on Linux (AGENTS.md)
J() { python3 "$CC" judge "$T/wt-land" --branch "$1" --main "${2:-$T/land/main-red/main}" --write "$1" > /dev/null 2>&1; echo "$?:$(verdict "$1")"; }
cp -R "$T/land" "$T/nolog"; rm "$(ls "$T/nolog"/01-*.log)"
check "$(J "$T/nolog" "" 300 | grep -c "^1:stop $T/nolog/01-suite.sh.log: No such file")" "1" "an unreadable log: stop"
cp -R "$T/land" "$T/nometa"; rm "$T/nometa/.check-run.json"
check "$(J "$T/nometa" "" 200 | grep -c 'a run made by a check older than this compare')" "1" "a run with no meta (a check older than this one): stop"
cp -R "$T/land" "$T/killed"; sed -i.bak 's/ rc=1 \([0-9]*s bash suite.sh\)/ rc=137 \1/' "$T/killed/summary" && rm -f "$T/killed/summary.bak"
check "$(J "$T/killed" "" 200 | grep -c 'killed by signal 9')" "1" "a killed command (rc 137): no verdict, stop"
cp -R "$T/land" "$T/cut"; sed -i.bak '/^DONE/d' "$T/cut/summary" && rm -f "$T/cut/summary.bak"
check "$(J "$T/cut" "" 200 | grep -c 'no DONE or FAILED line')" "1" "a summary with no end line (still running, or cut): stop"
cp -R "$T/land" "$T/rc2"; sed -i.bak 's/ rc=1 \([0-9]*s bash suite.sh\)/ rc=2 \1/' "$T/rc2/summary" && rm -f "$T/rc2/summary.bak"
python3 -c 'import sys; p = sys.argv[1]; t = open(p).read().splitlines(True)
open(p, "w").writelines("2" + l[1:] if l.rstrip("\n").endswith("\tbash suite.sh") else l for l in t)' "$T/rc2/.check-commands.tsv"
check "$(J "$T/rc2" "" 200 | grep -c 'bash suite.sh exits 2 on the branch.s run and 1 on main.s')" "1" "an exit code main's run does not share, its cases alike: stop"
cp -R "$T/land" "$T/dup"; python3 - "$T/dup" <<'PY2'
import os, sys
d = sys.argv[1]
s = open(os.path.join(d, "summary")).read().splitlines(True)
row = [l for l in s if l.rstrip().endswith(" bash suite.sh")][0]
s.insert(s.index(row) + 1, row.replace(" rc=1 ", " rc=0 "))
open(os.path.join(d, "summary"), "w").writelines(s)
t = open(os.path.join(d, ".check-commands.tsv")).read().splitlines(True)
r = [l for l in t if l.rstrip().endswith("\tbash suite.sh")][0]
t.append("0" + r[1:])
open(os.path.join(d, ".check-commands.tsv"), "w").writelines(t)
PY2
check "$(J "$T/dup" "" 200 | grep -c 'bash suite.sh: it ran twice in one run, rc 1 then rc 0')" "1" "a command the run lists twice, red then green: no verdict, stop"
cp -R "$T/land" "$T/refused"; echo "REFUSED some reason" >> "$T/refused/summary"
check "$(J "$T/refused" "" 200 | grep -c 'no verdict — the run: REFUSED')" "1" "a refused run: stop"
cp -R "$T/land" "$T/cired"; sed -i.bak '1i\
10:00 rc=1 0s CI check — boom
' "$T/cired/summary" && rm -f "$T/cired/summary.bak"
check "$(J "$T/cired" "" 200 | grep -c "CI's required check check is red: protection refuses the merge")" "1" "a required CI check red: stop, whatever main does (protection)"
cp -R "$T/land" "$T/covered"
python3 -c 'import json, sys; p = sys.argv[1]; d = json.load(open(p)); d["ci_covered"] = ["bash suite.sh"]; json.dump(d, open(p, "w"))' "$T/covered/.check-run.json"
check "$(J "$T/covered" "" 200 | grep -c 'bash suite.sh is red and the PR.s CI runs it')" "1" "a red command CI's line covers: stop (its required check is red too)"
cp -R "$T/land" "$T/unknown"
python3 -c 'import json, sys; p = sys.argv[1]; d = json.load(open(p)); d["ci_known"] = False; json.dump(d, open(p, "w"))' "$T/unknown/.check-run.json"
check "$(J "$T/unknown" "" 200 | grep -c 'which commands the PR.s CI covers was not read')" "1" "a run that never read CI's line (--only, --full, --fresh): stop"
cp -R "$T/land/main-red/main" "$T/mhost"
python3 -c 'import json, sys; p = sys.argv[1]; d = json.load(open(p)); d["host"] = "elsewhere"; json.dump(d, open(p, "w"))' "$T/mhost/.check-run.json"
cp -R "$T/land" "$T/b-mhost"
check "$(J "$T/b-mhost" "$T/mhost" 200 | grep -c "main's run ran on host elsewhere")" "1" "a main run from another host: stop"
cp -R "$T/land/main-red/main" "$T/mlogin"
python3 -c 'import json, sys; p = sys.argv[1]; d = json.load(open(p)); d["login"]["config"] = "/elsewhere"; json.dump(d, open(p, "w"))' "$T/mlogin/.check-run.json"
cp -R "$T/land" "$T/b-mlogin"
check "$(J "$T/b-mlogin" "$T/mlogin" 200 | grep -c "main's run ran under another login")" "1" "a main run under another login: stop"
( cd "$MR" && git -c user.name=t -c user.email=t@t commit -q --allow-empty -m later ) > /dev/null 2>&1
git -C "$T/wt-land" -c user.name=t -c user.email=t@t rebase -q main > /dev/null 2>&1   # the branch's base moves past the main run's commit
unscoped "$T/wt-land" "$T/moved"
check "$(J "$T/moved" "" 200 | grep -c "main's run is at [0-9a-f]*, older than the branch's base")" "1" "a main run older than the branch's base: stop"
check "$(J "$T/land" "$T/land/main-red/main" 200 | grep -c 'judged [0-9a-f]*, and the worktree is at')" "1" "a branch run at another HEAD than the worktree's: stop"
CHECK_HOST=elsewhere unscoped "$T/wt-land" "$T/bhost"
check "$(J "$T/bhost" "$T/land/main-red/main" 200 | grep -c "the branch's run $T/bhost ran on host elsewhere")" "1" "a branch run from another host: stop"

# the branch's run must speak for the whole line: one that ran part of it, or says nothing of a command, is no verdict
cp -R "$T/moved" "$T/partial"
python3 -c 'import json, sys; p = sys.argv[1]; d = json.load(open(p)); d["partial"] = "--only suite.sh"; json.dump(d, open(p, "w"))' "$T/partial/.check-run.json"
check "$(J "$T/partial" | grep -c 'ran part of the line (--only suite.sh)')" "1" "a branch run of part of the line (--only, --builder): stop"
cp -R "$T/moved" "$T/noline"
python3 -c 'import json, sys; p = sys.argv[1]; d = json.load(open(p)); del d["commands"]; json.dump(d, open(p, "w"))' "$T/noline/.check-run.json"
check "$(J "$T/noline" | grep -c 'does not say its check line')" "1" "a branch run whose meta names no line: stop"
cp -R "$T/moved" "$T/unsaid"
# a CI road's FAILED run ends before its UNRUN lines: a command of its line with no summary line at all
python3 -c 'import os, sys
d = sys.argv[1]
for f in ("summary", ".check-commands.tsv"):
    p = os.path.join(d, f)
    s = [l for l in open(p) if not l.rstrip().endswith("bash host.sh")]
    open(p, "w").writelines(s)' "$T/unsaid"
check "$(J "$T/unsaid" | grep -c 'says nothing of `bash host.sh`')" "1" "a command of the run's line its summary never names: no verdict, stop"
"$B/check" "$T/wt-land" --local --only host.sh --out "$T/only1" > /dev/null 2>&1
check "$(J "$T/only1" | grep -c 'ran part of the line (--only host.sh)')" "1" "…a real --only run never reads as the whole line"

# a map names a command with no path word by its first word, as check_scope.py's script_of does (`make` for `make check`)
check "$(python3 -c 'import importlib.util as u, sys
s = u.spec_from_file_location("cc", sys.argv[1]); m = u.module_from_spec(s); s.loader.exec_module(m)
print(m.map_globs("make check", {"commands": {"make": ["src/"]}}))' "$CC")" "['src/*']" "a map key naming a command by its first word"
# a map that is a link on main's tree is read through it, one level, as check's unattended road reads it
mkdir -p "$T/maplink" && ( cd "$T/maplink" && git init -q && mkdir .claude conf && printf '{"commands": {}}\n' > conf/scope.json \
  && ln -s ../conf/scope.json .claude/check-scope.json && git add -A && git -c user.name=t -c user.email=t@t commit -qm m ) > /dev/null 2>&1
check "$(python3 -c 'import importlib.util as u, sys
s = u.spec_from_file_location("cc", sys.argv[1]); m = u.module_from_spec(s); s.loader.exec_module(m)
print(m.read_scope_map(sys.argv[2], "HEAD"))' "$CC" "$T/maplink")" "{'commands': {}}" "a scope map that is a link in main's tree: read through it"

echo "--main-red: owed and unrun commands"
# a CI road's UNRUN command (one CI's line does not cover): the compare runs it on the branch, and on main where red
cp -R "$T/moved" "$T/owed"
python3 - "$T/owed" <<'PY'
import os, sys
d = sys.argv[1]
s = [l for l in open(os.path.join(d, "summary")) if not l.rstrip().endswith("bash host.sh")]
s.insert(-1, "UNRUN bash host.sh\n")
open(os.path.join(d, "summary"), "w").writelines(s)
rows = [l for l in open(os.path.join(d, ".check-commands.tsv")) if not l.rstrip().endswith("bash host.sh")]
open(os.path.join(d, ".check-commands.tsv"), "w").writelines(rows)
PY
cp -R "$T/owed" "$T/owed-unsaid"
"$B/check" "$T/wt-land" --main-red "$T/owed-unsaid" > /dev/null 2>&1
check "$?:$(verdict "$T/owed-unsaid" | grep -c 'named none whose hand run failed')" "1:1" \
  "a run with UNRUN lines and no word on its hand runs: stop"
"$B/check" "$T/wt-land" --main-red "$T/owed" --hand-failed "bash host.sh" > "$T/owed.mr" 2>&1; rc=$?
check "$rc:$(verdict "$T/owed")" "0:land " "an UNRUN command red the way main's is: run here, compared, land"
check "$(grep -c 'running 1 UNRUN command' "$T/owed.mr")" "1" "…said"
check "$(cut -d' ' -f4- "$T/owed/main-red/branch/summary" | grep -v '^$' | tr '\n' '|')" "bash host.sh|" "…run on the branch under check's own rules"
W=$(mrb extra 'printf "echo extra\n" > extra.sh; printf -- "- check: \`bash suite.sh && bash host.sh && bash extra.sh\`\n" > AGENTS.md')
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$W" --out "$T/extra" > /dev/null 2>&1
check "$(grep -c '^UNRUN bash extra.sh' "$T/extra/summary")" "1" "unattended, a command only the branch's line has: UNRUN"
CLAUDE_UNATTENDED=dispatch "$B/check" "$W" --main-red "$T/extra" > /dev/null 2>&1
check "$?:$(verdict "$T/extra" | grep -c 'REFUSED --only bash extra.sh: not in the check line')" "1:1" "…never run by the compare (main's line lacks it): no verdict, stop"
W=$(mrb green 'printf "" > fails.txt; printf "exit 0\n" > host.sh')
"$B/check" "$W" --main-red "$T/green" > /dev/null 2>&1
check "$?:$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["note"])' "$T/green/main-red.json")" "0:nothing red: every command passed" "a green run: nothing to compare, land"
check "$(ls "$T/green/main-red" 2>/dev/null | grep -c main)" "0" "…and no main run made for it"
# a failed hand run of an UNRUN command sent the caller here: a pass on the compare's rerun is no red main shares
cp -R "$T/green" "$T/green-unrun"; rm -rf "$T/green-unrun/main-red" "$T/green-unrun/main-red.json" "$T/green-unrun/main-red.md"
python3 - "$T/green-unrun" <<'PY'
import os, sys
d = sys.argv[1]
s = [l for l in open(os.path.join(d, "summary")) if not l.rstrip().endswith("bash host.sh")]
s.insert(-1, "UNRUN bash host.sh\n")
open(os.path.join(d, "summary"), "w").writelines(s)
rows = [l for l in open(os.path.join(d, ".check-commands.tsv")) if not l.rstrip().endswith("bash host.sh")]
open(os.path.join(d, ".check-commands.tsv"), "w").writelines(rows)
PY
"$B/check" "$W" --main-red "$T/green-unrun" --hand-failed "bash host.sh" > /dev/null 2>&1
check "$?:$(verdict "$T/green-unrun" | grep -c 'the red that sent you here did not recur here')" "1:1" \
  "an UNRUN command whose rerun here passes: stop, the caller's failed hand run stands"
"$B/check" "$W" --main-red "$T/green-unrun" --hand-all-passed > /dev/null 2>&1
check "$?:$(verdict "$T/green-unrun")" "0:land " "…every hand run passed and the rerun too: land"
"$B/check" "$W" --main-red "$T/green-unrun" --hand-failed "bash nope.sh" > /dev/null 2>&1
check "$?:$(verdict "$T/green-unrun" | grep -c 'is no UNRUN command of the run')" "1:1" "--hand-failed naming no UNRUN command: stop"
"$B/check" "$W" --hand-all-passed > /dev/null 2>&1; check "$?" "2" "a hand flag without --main-red: refused"
# the same while another command is red the way main's is: the hand run's failure still stands
W2=$(mrb mixed 'printf "exit 0\n" > host.sh')
python3 - "$T/mixed" <<'PY'
import os, sys
d = sys.argv[1]
s = [l for l in open(os.path.join(d, "summary")) if not l.rstrip().endswith("bash host.sh")]
s.insert(-1, "UNRUN bash host.sh\n")
open(os.path.join(d, "summary"), "w").writelines(s)
rows = [l for l in open(os.path.join(d, ".check-commands.tsv")) if not l.rstrip().endswith("bash host.sh")]
open(os.path.join(d, ".check-commands.tsv"), "w").writelines(rows)
PY
"$B/check" "$W2" --main-red "$T/mixed" --hand-failed "bash host.sh" > /dev/null 2>&1
check "$?:$(verdict "$T/mixed" | grep -c 'the red that sent you here did not recur here')" "1:1" \
  "a hand-failed UNRUN command that passes here beside a red main shares: stop"
"$B/check" "$W" --main-red "$T/green" --only suite > /dev/null 2>&1
check "$?:$(verdict "$T/green" | cut -c1-29)" "2:stop refused: --main-red runs" "--main-red with another run option: refused, and a stop record for a caller polling for one"
"$B/check" "$W" --main-red "$T/green" > /dev/null 2>&1
check "$?:$(verdict "$T/green")" "0:land " "…the next compare in that folder writes its own, never reads the last"
"$B/check" "$W" --main-red "$T/nowhere" > /dev/null 2>&1; check "$?:$(ls -d "$T/nowhere" 2>/dev/null | grep -c .)" "2:0" \
  "--main-red without a run folder: refused, and no folder made for its record"
"$B/check" "$W" --main-red "$T/green" --ci-wait 5 --local > /dev/null 2>&1
check "$?:$(verdict "$T/green" | cut -c1-30)" "2:stop refused: CI options canno" "a refusal before --main-red's own block still writes a stop record"
( cd "$MR" && "$B/check" --bogus "$W" --main-red "$T/green" > /dev/null 2>&1 ); rc=$?
check "$rc:$(verdict "$T/green" | grep -c '^stop refused: ')" "2:1" "…an unknown option before --main-red too"
check "$(ls "$(git -C "$MR" rev-parse --absolute-git-dir)/claude/main-red.json" 2>/dev/null | grep -c .)" "0" \
  "…and no copy in the caller's shell's repo: no worktree was named yet"

echo "--main-red: the landing review's round (finish-red-main, 2026-12-02)"
# a red that cannot land costs no main run: the rules that need none are judged first
check "$(ls "$T/touch/main-red" 2>/dev/null | grep -c '^main$'):$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("note"))' "$T/touch/main-red.json")" \
  "0:no main run made: the branch's own run already stops" "a stop that needs no main run (the branch touches the suite): no main checkout made"
# a local input killed from outside (check_ci keeps a negative code): no verdict, said as a kill
cp -R "$T/land" "$T/neg"; sed -i.bak 's/ rc=1 \([0-9]*s bash suite.sh\)/ rc=-9 \1/' "$T/neg/summary" && rm -f "$T/neg/summary.bak"
python3 -c 'import sys; p = sys.argv[1]; t = open(p).read().splitlines(True)
open(p, "w").writelines("-9" + l[1:] if l.rstrip("\n").endswith("\tbash suite.sh") else l for l in t)' "$T/neg/.check-commands.tsv"
check "$(J "$T/neg" | grep -c 'bash suite.sh: killed by signal 9 from outside (rc -9)')" "1" "a negative rc in the row and the line: read, a kill, no verdict"
# a command said only inside another command's line is not said
cp -R "$T/unsaid" "$T/unsaid2"
python3 -c 'import sys; p = sys.argv[1]; s = open(p).read().splitlines(True)
s.insert(-1, "SKIP bash host.sh --all — out of scope\n"); open(p, "w").writelines(s)' "$T/unsaid2/summary"
check "$(J "$T/unsaid2" | grep -c 'says nothing of `bash host.sh`')" "1" "a command whose text sits inside another line's command: still unsaid, stop"
# a --builder run without --only writes its meta, partial and all (argparse once read `--partial --builder` as no value)
rm -rf "$T/bld"; "$B/check" "$T/wt-land" --local --builder --out "$T/bld" > /dev/null 2>&1
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["partial"])' "$T/bld/.check-run.json" 2>&1)" "--builder" "a --builder run's meta says it ran part of the line"
# an earlier run's meta in a reused folder is gone before this run's is written
cp "$T/land/.check-run.json" "$T/bld/.check-run.json"; printf '9\tx.log\tstale\n' > "$T/bld/.check-commands.tsv"
"$B/check" "$T/wt-land" --local --builder --out "$T/bld" > /dev/null 2>&1
check "$(grep -c stale "$T/bld/.check-commands.tsv"):$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["partial"])' "$T/bld/.check-run.json")" \
  "0:--builder" "…a reused folder's old meta and rows never stand for this run"
# untracked files are no part of HEAD: the meta's dirty reads tracked changes only, as the judge does
touch "$T/wt-land/left-by-a-suite"; python3 "$CC" meta --worktree "$T/wt-land" --out "$T/bld" --road local
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["dirty"])' "$T/bld/.check-run.json")" "False" "an untracked file in the worktree: the meta reads clean"
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["untracked"])' "$T/bld/.check-run.json")" "True" "  and records the untracked file apart, for build-review's checked"
rm -f "$T/wt-land/left-by-a-suite"
# unattended, the meta's line names the branch-only (UNRUN) commands too
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["commands"])' "$T/extra/.check-run.json")" \
  "['bash suite.sh', 'bash host.sh', 'bash extra.sh']" "unattended, the meta's whole line holds the UNRUN command"
# after check_ci's merge of origin/main the meta names the merged HEAD
python3 "$CC" meta --worktree "$T/wt-land" --out "$T/bld" --road ci
( cd "$T/wt-land" && git -c user.name=t -c user.email=t@t commit -q --allow-empty -m merged ) > /dev/null 2>&1
python3 "$CC" rehead --worktree "$T/wt-land" --out "$T/bld"
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["head"])' "$T/bld/.check-run.json")" "$(git -C "$T/wt-land" rev-parse HEAD)" \
  "rehead: the meta's head is the merged HEAD"
# a compare killed outright left main's checkout: the next compare sweeps it, by the pid it wrote, once that pid ended
gone=$(sh -c 'echo $$'); tmpd="$(python3 -c 'import tempfile; print(tempfile.gettempdir())')"
leak="$(mktemp -d "$tmpd/check-main-XXXXXX")"; echo "$gone" > "$leak/pid"
git -C "$MR" worktree add -q --detach "$leak/main" main > /dev/null 2>&1
live="$(mktemp -d "$tmpd/check-main-XXXXXX")"; echo "$$" > "$live/pid"
"$B/check" "$W" --main-red "$T/green" > /dev/null 2>&1
check "$(ls -d "$leak" 2>/dev/null | grep -c .):$(git -C "$MR" worktree list | grep -c "$leak"):$(ls -d "$live" 2>/dev/null | grep -c .)" "0:0:1" \
  "a dead compare's checkout swept (folder and registration), a live one's left"
rm -rf "$live"
# a refusal with no worktree named writes no copy into the shell's repo, even past the worktree's default
rm -f "$(git -C "$W" rev-parse --absolute-git-dir)/claude/main-red.json"
( cd "$W" && "$B/check" --main-red "$T/green" --ci-wait abc > /dev/null 2>&1 ); rc=$?
check "$rc:$(ls "$(git -C "$W" rev-parse --absolute-git-dir)/claude/main-red.json" 2>/dev/null | grep -c .)" "2:0" \
  "a refusal after the worktree defaulted to the shell's: no copy in that repo"

# a refusal for a conflicting option, no worktree named: no copy in the shell's repo either
( cd "$W" && "$B/check" --main-red "$T/green" --only suite > /dev/null 2>&1 ); rc=$?
check "$rc:$(ls "$(git -C "$W" rev-parse --absolute-git-dir)/claude/main-red.json" 2>/dev/null | grep -c .)" "2:0" \
  "a conflicting option's refusal with the worktree defaulted: no copy in that repo"
"$B/check" "$W" --main-red "$T/green" --commit HEAD > /dev/null 2>&1
check "$?:$(verdict "$T/green" | grep -c -- '--commit, --base')" "2:1" "--main-red with --commit: refused, never judged on HEAD as if not given"
# an error line the two logs word differently is a case of its own: a stray line both share never stands for it
printf '⚠ deprecated flag --x\nerror: case Y broke\nok case A\n' > "$T/err-b.log"
printf '⚠ deprecated flag --x\nerror: case X broke\nok case A\n' > "$T/err-m.log"
check "$(python3 "$CC" cases "$T/err-b.log" | grep -c '^FAIL error line: error: case Y broke$'):$(python3 "$CC" cases "$T/err-m.log" | grep -c 'case Y')" "1:0" \
  "a lower-case \`error:\` line is a failing case, keyed by its text"
echo "--main-red: a filename newline cannot split one unclaimed path into two untested paths"
MR="$T/newline-mr"; mkdir -p "$MR/.claude"
printf -- '- check: `bash suite.sh`\n' > "$MR/AGENTS.md"
printf 'echo "FAIL shared"\nexit 1\n' > "$MR/suite.sh"
printf '{"commands":{"suite.sh":["suite.sh"]},"untested":["safe1","safe2"]}\n' > "$MR/.claude/check-scope.json"
( cd "$MR" && git init -q && git checkout -q -b main && git add -A && git -c user.name=t -c user.email=t@t commit -qm red ) > /dev/null 2>&1
W=$(mrb newline-path 'p=$(printf "safe1\nsafe2"); echo code > "$p"')
"$B/check" "$W" --main-red "$T/newline-path" > /dev/null 2>&1
check "$?:$(verdict "$T/newline-path" | grep -c 'cannot preserve a filename containing a newline')" "1:1" "a non-manifest filename newline cannot hide an unclaimed change from scope"
W=$(mrb separate-paths 'echo code > safe1; echo code > safe2')
"$B/check" "$W" --main-red "$T/separate-paths" > /dev/null 2>&1
check "$?:$(verdict "$T/separate-paths")" "0:land " "two separate untested paths still share the ordinary red"

echo "--main-red: missing manifest keys are host state unless the branch introduced the key"
MR="$T/manifest-mr"; mkdir -p "$MR"
printf -- '- check: `bash bootstrap.sh --check`\n' > "$MR/AGENTS.md"
# bootstrap.sh --check's real relay: warn's header on stderr, then secrets' own lines, indented
cat > "$MR/bootstrap.sh" <<'EOF'
echo '⚠ secrets check:' >&2
echo '          !! demo.env: KEY_A missing — in .env.example, not in the file (--fix adds the line)'
echo '          !! demo.env: KEY_B missing — in .env.example, not in the file (--fix adds the line)'
exit 1
EOF
printf 'KEY_A=\n' > "$MR/.env.example"
( cd "$MR" && git init -q && git checkout -q -b main && git add -A && git -c user.name=t -c user.email=t@t commit -qm red ) > /dev/null 2>&1
W=$(mrb manifest-host 'echo "# changed check" >> bootstrap.sh')
"$B/check" "$W" --main-red "$T/manifest-host" > /dev/null 2>&1
check "$?:$(verdict "$T/manifest-host")" "0:land " "a bootstrap edit shares the missing-key host red, despite touching the failing command"
waiver=$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d["waived"], d["commands"][0]["touched"], d["commands"][0]["host_state"])' "$T/manifest-host/main-red.json")
check "$waiver" "['bash bootstrap.sh --check: KEY_A, KEY_B'] ['bootstrap.sh'] ['KEY_A', 'KEY_B']" "…the record keeps the edit it waived and the keys it waived it for"
check "$(grep -c 'bar `bash bootstrap.sh --check`, whose every failure is a missing .env.example key (KEY_A, KEY_B' "$T/manifest-host/main-red.md")" "1" "…and the report names the waiver"
W=$(mrb manifest-add 'echo KEY_B= >> .env.example')
"$B/check" "$W" --main-red "$T/manifest-add" > /dev/null 2>&1
check "$?:$(verdict "$T/manifest-add" | grep -c 'the branch touches .env.example')" "1:1" "a branch introducing the missing key still owns its red, even when main shares its diagnostic"
W=$(mrb manifest-value 'printf "export KEY_A=demo\n# KEY_B= is a comment\n" > .env.example')
"$B/check" "$W" --main-red "$T/manifest-value" > /dev/null 2>&1
check "$?:$(verdict "$T/manifest-value")" "0:land " "changing an existing key value or adding a comment never introduces the missing key"
W=$(mrb manifest-nested 'mkdir -p sample; echo KEY_B= > sample/.env.example')
"$B/check" "$W" --main-red "$T/manifest-nested" > /dev/null 2>&1
check "$?:$(verdict "$T/manifest-nested" | grep -c 'the branch touches sample/.env.example')" "1:1" "a missing key added in a new nested manifest is still owned"
# A second failure kind beside the host line restores ordinary ownership, even when main shares it.
cp -R "$T/manifest-host" "$T/manifest-mixed-log"
cp -R "$T/manifest-host/main-red/main" "$T/manifest-mixed-main"
printf 'FAIL another failure\n' >> "$T/manifest-mixed-log/01-bootstrap.sh.log"
printf 'FAIL another failure\n' >> "$T/manifest-mixed-main/01-bootstrap.sh.log"
python3 "$CC" judge "$T/wt-manifest-host" --branch "$T/manifest-mixed-log" --main "$T/manifest-mixed-main" --write "$T/manifest-mixed-log" > /dev/null 2>&1
check "$?:$(verdict "$T/manifest-mixed-log" | grep -c 'the branch touches bootstrap.sh')" "1:1" "a mixed missing-key and other failure never waives suite ownership"
# Another kind of secrets line under the header keeps the stop; so does a header with no secrets line under it.
cp -R "$T/manifest-host" "$T/manifest-bang-log"
cp -R "$T/manifest-host/main-red/main" "$T/manifest-bang-main"
printf '          !! demo: link → /x is missing — link it\n' >> "$T/manifest-bang-log/01-bootstrap.sh.log"
printf '          !! demo: link → /x is missing — link it\n' >> "$T/manifest-bang-main/01-bootstrap.sh.log"
python3 "$CC" judge "$T/wt-manifest-host" --branch "$T/manifest-bang-log" --main "$T/manifest-bang-main" --write "$T/manifest-bang-log" > /dev/null 2>&1
check "$?:$(verdict "$T/manifest-bang-log" | grep -c 'the branch touches bootstrap.sh')" "1:1" "a secrets line of another kind under the header never waives suite ownership"
cp -R "$T/manifest-host" "$T/manifest-bare-log"
cp -R "$T/manifest-host/main-red/main" "$T/manifest-bare-main"
for f in "$T/manifest-bare-log/01-bootstrap.sh.log" "$T/manifest-bare-main/01-bootstrap.sh.log"; do
  grep -v '!!' "$f" > "$f.new"; mv "$f.new" "$f"
done
python3 "$CC" judge "$T/wt-manifest-host" --branch "$T/manifest-bare-log" --main "$T/manifest-bare-main" --write "$T/manifest-bare-log" > /dev/null 2>&1
check "$?:$(verdict "$T/manifest-bare-log" | grep -c 'the branch touches bootstrap.sh')" "1:1" "a secrets header with no missing-key line under it never waives suite ownership"
W=$(mrb manifest-new-red 'sed "s/KEY_B/KEY_C/" bootstrap.sh > revised; mv revised bootstrap.sh')
"$B/check" "$W" --main-red "$T/manifest-new-red" > /dev/null 2>&1
check "$?:$(verdict "$T/manifest-new-red" | grep -c 'fails 1 case(s) main')" "1:1" "a new missing-key diagnostic absent from main still stops"
W=$(mrb manifest-lost 'grep -v KEY_B bootstrap.sh > revised; mv revised bootstrap.sh')
"$B/check" "$W" --main-red "$T/manifest-lost" > /dev/null 2>&1
check "$?:$(verdict "$T/manifest-lost" | grep -c 'lacks 1 secrets line(s) main.s run reported: demo.env: KEY_B missing')" "1:1" \
  "a check edit that drops a missing-key line main reports still stops"
W=$(mrb manifest-link 'mkdir -p sample; ln -s ../.env.example sample/.env.example')
"$B/check" "$W" --main-red "$T/manifest-link" > /dev/null 2>&1
check "$?:$(verdict "$T/manifest-link" | grep -c 'is no plain manifest')" "1:1" "a changed linked manifest cannot prove the branch added no key"
W=$(mrb manifest-tab 'd=$(printf ":sample\t"); mkdir -p "$d"; echo KEY_B= > "$d/.env.example"')
"$B/check" "$W" --main-red "$T/manifest-tab" > /dev/null 2>&1
check "$?:$(verdict "$T/manifest-tab" | grep -c '^stop the branch touches ')" "1:1" "a quoted Git path or pathspec prefix cannot hide an introduced key"
W=$(mrb manifest-space 'mkdir -p " sample"; echo KEY_B= > " sample/.env.example"')
"$B/check" "$W" --main-red "$T/manifest-space" > /dev/null 2>&1
check "$?:$(verdict "$T/manifest-space" | grep -c '^stop the branch touches ')" "1:1" "a leading space in a manifest path cannot hide an introduced key"
W=$(mrb manifest-crlf 'd=$(printf " sample\r\nend"); mkdir -p "$d"; echo KEY_B= > "$d/.env.example"')
"$B/check" "$W" --main-red "$T/manifest-crlf" > /dev/null 2>&1
check "$?:$(verdict "$T/manifest-crlf" | grep -c '^stop the branch touches ')" "1:1" "Git path newlines are preserved without CRLF translation"
# A file at base where the branch puts a folder holding a manifest: no manifest stood there, as for a missing folder.
printf 'plain\n' > "$MR/plain"
( cd "$MR" && git add -A && git -c user.name=t -c user.email=t@t commit -qm plain ) > /dev/null 2>&1
W=$(mrb manifest-file-parent 'rm plain; mkdir plain; echo OTHER= > plain/.env.example; echo "# changed check" >> bootstrap.sh')
"$B/check" "$W" --main-red "$T/manifest-file-parent" > /dev/null 2>&1
check "$?:$(verdict "$T/manifest-file-parent")" "0:land " "a manifest where base had a file shares the host red when it adds no missing key"
# A changed path that is not UTF-8 (a Linux node's) reaches the record as a surrogate: the record still writes, naming it.
python3 -c 'import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("cc", sys.argv[1]); cc = importlib.util.module_from_spec(spec); spec.loader.exec_module(cc)
cc.write_json(sys.argv[2], {"touched": ["bad\udcffname.txt"]})
print(json.load(open(sys.argv[2]))["touched"][0].encode("utf-8", "backslashreplace").decode())' "$CC" "$T/surrogate.json" > "$T/surrogate.out" 2>&1
check "$(cat "$T/surrogate.out")" 'bad\udcffname.txt' "a non-UTF-8 path is written to the record as its escape, never a crash"

# Main already carries this manifest link. Only its target changes on the branch.
mkdir -p "$MR/config" "$MR/sample"
printf 'KEY_A=\n' > "$MR/config/env-template"
ln -s ../config/env-template "$MR/sample/.env.example"
( cd "$MR" && git add -A && git -c user.name=t -c user.email=t@t commit -qm linked ) > /dev/null 2>&1
W=$(mrb manifest-target-add 'echo KEY_B= >> config/env-template')
"$B/check" "$W" --main-red "$T/manifest-target-add" > /dev/null 2>&1
check "$?:$(verdict "$T/manifest-target-add" | grep -c 'the branch touches config/env-template')" "1:1" "an unchanged manifest link still owns keys introduced by a target edit"
W=$(mrb manifest-target-value 'echo KEY_A=demo > config/env-template')
"$B/check" "$W" --main-red "$T/manifest-target-value" > /dev/null 2>&1
check "$?:$(verdict "$T/manifest-target-value")" "0:land " "an unchanged manifest link shares host state when its target only changes an existing value"
W=$(mrb manifest-target-missing 'rm config/env-template')
"$B/check" "$W" --main-red "$T/manifest-target-missing" > /dev/null 2>&1
check "$?:$(verdict "$T/manifest-target-missing" | grep -c 'has no committed target')" "1:1" "an unresolved committed manifest link cannot establish key additions"

for target in /missing-example-template ../missing-example-template; do
  case "$target" in /*) name=external ;; *) name=unresolved ;; esac
  rm "$MR/sample/.env.example"
  ln -s "$target" "$MR/sample/.env.example"
  ( cd "$MR" && git add -A && git -c user.name=t -c user.email=t@t commit -qm "$name" ) > /dev/null 2>&1
  W=$(mrb "manifest-$name-prose" 'echo task > TODO.md')
  "$B/check" "$W" --main-red "$T/manifest-$name-prose" > /dev/null 2>&1
  check "$?:$(verdict "$T/manifest-$name-prose")" "0:land " "a prose-only change shares the missing-key red despite an unchanged $name manifest link"
  W="$T/wt-manifest-$name-empty"
  git -C "$MR" worktree add -q -b "claude/manifest-$name-empty" "$W" main
  git -C "$W" -c user.name=t -c user.email=t@t commit -q --allow-empty -m empty
  unscoped "$W" "$T/manifest-$name-empty"
  "$B/check" "$W" --main-red "$T/manifest-$name-empty" > /dev/null 2>&1
  check "$?:$(verdict "$T/manifest-$name-empty")" "0:land " "an empty diff shares the missing-key red despite an unchanged $name manifest link"
done

echo "--main-red: an unreadable manifest never stops a change ownership lets through"
MR="$T/manifest-scope-mr"; mkdir -p "$MR/.claude" "$MR/other"
printf -- '- check: `bash bootstrap.sh --check`\n' > "$MR/AGENTS.md"
cp "$T/manifest-mr/bootstrap.sh" "$MR/bootstrap.sh"
printf '{"commands":{"bootstrap.sh":["bootstrap.sh"]},"untested":["notes.txt"]}\n' > "$MR/.claude/check-scope.json"
ln -s /missing-example-template "$MR/other/.env.example"
( cd "$MR" && git init -q && git checkout -q -b main && git add -A && git -c user.name=t -c user.email=t@t commit -qm red ) > /dev/null 2>&1
W=$(mrb scope-external 'echo note > notes.txt')
"$B/check" "$W" --main-red "$T/scope-external" > /dev/null 2>&1
check "$?:$(verdict "$T/scope-external")" "0:land " "an untested change shares the red beside an external manifest link"
W=$(mrb scope-external-own 'echo "# changed check" >> bootstrap.sh')
"$B/check" "$W" --main-red "$T/scope-external-own" > /dev/null 2>&1
check "$?:$(verdict "$T/scope-external-own" | grep -c 'the branch touches bootstrap.sh, a file of the failing bash bootstrap.sh --check (no host-state waiver: other/.env.example')" "1:1" \
  "an edit of the failing command keeps its ownership stop where the waiver cannot read a manifest, naming why"

echo "--main-red: how a log reads"
# node:test's spec marks (✖ a failure, ✔ a pass) are cases: a new one never hides behind a shared trailing FAILED
printf '✔ a\n✖ old case\n✖ new case broke\nFAILED\n' > "$T/mark-b.log"
check "$(python3 "$CC" cases "$T/mark-b.log" | tr '\n' '|')" "FAIL error line: FAILED|FAIL new case broke|FAIL old case|ok a|" \
  "a heavy cross mark is a failing case, a heavy check mark a passing one"
cat > "$T/cases.log" <<'EOF'
  ok   a case
  FAIL b case: expected [x] got [y]
not ok 3 - tap case
ok 4 - tap fine
FAIL: test_u (m.C.test_u)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "x.py", line 1, in test_u
AssertionError: 1 != 2
FAILED (failures=1)
Traceback (most recent call last):
  File "y.py", line 2, in <module>
KeyError: 'k'
EOF
python3 "$CC" cases "$T/cases.log" > "$T/cases.out"; rc=$?
check "$rc:$(grep -c '' "$T/cases.out")" "0:6" "a mixed log: four failing cases, two passing"
check "$(grep '^FAIL' "$T/cases.out" | tr '\n' '|')" "FAIL Traceback: KeyError: 'k'|FAIL b case|FAIL tap case|FAIL test_u (m.C.test_u)|" \
  "…the house label, TAP's, unittest's header (its traceback folded in) and a bare traceback's exception"
check "$(grep -c "FAILED (failures" "$T/cases.out")" "0" "…never unittest's total"
printf 'ok a\nFAIL: setup did not load\nTraceback (most recent call last):\n  File "x.py", line 1\nKeyError: '"'"'x'"'"'\n' > "$T/fold.log"
check "$(python3 "$CC" cases "$T/fold.log" | grep -c "^FAIL Traceback: KeyError")" "1" "a traceback after a house FAIL: line is a case of its own (only unittest's block folds it)"
printf 'all quiet\n' > "$T/quiet.log"; python3 "$CC" cases "$T/quiet.log" > /dev/null; check "$?" "1" "a log with no failure line: exit 1"

fi

echo "the Linux PR trigger asks the same scope: .github/ci/share.sh scope (check_scope.py)"
# The repo's own share.sh over a clone of this checkout, the base its tip, so only the case's commit
# counts. Public since free CI's S2 (.github/ci/); a copy without it says skip.
ROOT="$(cd "$B/../../.." && pwd)"
if [ -f "$ROOT/.github/ci/share.sh" ] && git -C "$ROOT" rev-parse -q --verify HEAD > /dev/null 2>&1; then
  # --shared: alternates to ROOT's objects, no hard links (--local fails across devices or where a sandbox
  # refuses links, and its output is discarded) and no copy of the object store.
  git clone -q --shared "$ROOT" "$T/sc" > /dev/null 2>&1
  mkdir -p "$T/sc/.github/ci"; cp "$ROOT/.github/ci/share.sh" "$ROOT/.github/ci/linux-ids" "$T/sc/.github/ci/"; cp "$B/check_scope.py" "$T/sc/modules/wharf-runs/bin/check_scope.py"
  # Before commit the clone still has HEAD's shard names. Take the definitions and
  # the private matrix from the same tree as linux-ids.
  cp "$ROOT/modules/wharf-runs/tests/check.sh" "$T/sc/modules/wharf-runs/tests/"
  if [ -f "$ROOT/.circleci/parts/check-linux.yml" ]; then
    cp "$ROOT/.circleci/parts/check-linux.yml" "$T/sc/.circleci/parts/"
  fi
  ( cd "$T/sc" && git add -A && git -c user.name=t -c user.email=t@t commit -qm here --allow-empty ) > /dev/null 2>&1
  at=$(git -C "$T/sc" rev-parse HEAD)
  commit() { ( cd "$T/sc" && mkdir -p "$(dirname "$1")" && echo x >> "$1" && git add -A && git -c user.name=t -c user.email=t@t commit -qm "$1" ) > /dev/null 2>&1; }
  commit docs/scope-case.md
  check "$(bash "$T/sc/.github/ci/share.sh" scope "$at")" "NONE no Linux suite is reached by what changed since $at" "a docs-only change: NONE, no credits"
  commit modules/helm/bin/scope-case
  check "$(bash "$T/sc/.github/ci/share.sh" scope "$at" | cut -c1-4)" "RUN " "a change under a module on the Linux list: RUN"
  ( cd "$T/sc" && git reset -q --hard HEAD~1 ) > /dev/null 2>&1
  commit .github/workflows/check.yml
  check "$(bash "$T/sc/.github/ci/share.sh" scope "$at")" "RUN .github/workflows/check.yml changed: the CI that runs the line" "a change to the CI that holds the line: RUN"
  ( cd "$T/sc" && git reset -q --hard HEAD~1 ) > /dev/null 2>&1
  commit .github/ci/linux-tools.sh
  check "$(bash "$T/sc/.github/ci/share.sh" scope "$at")" "RUN .github/ci/linux-tools.sh changed: the CI that runs the line" "a change to the shares' list or scripts: RUN"
  # the Macs' scope too: .github/ci/ is the shares' code, which wharf's and wharf-runs' suites test
  check "$(CHECK_CMDS="$(bash "$T/sc/.github/ci/share.sh" line "$T/sc")" python3 "$B/check_scope.py" "$T/sc" "$at" .github/ci/share.sh | head -1)" \
    "$(printf 'SCOPE\tthe whole line: .github/ci/share.sh changed, outside modules/')" "…and the session's check: the whole line, as under .circleci/"
  check "$(CHECK_CMDS="$(bash "$T/sc/.github/ci/share.sh" line "$T/sc")" python3 "$B/check_scope.py" "$T/sc" "$at" .github/ISSUE_TEMPLATE/bug.yml | grep -c '^RUN')" \
    "4" "…another .github/ file reaches plugin, shakedown fence, todo-md and quality, with no module suite"
  check "$(CHECK_CMDS="$(bash "$T/sc/.github/ci/share.sh" line "$T/sc")" python3 "$B/check_scope.py" "$T/sc" "$at" .github/workflows/check.yml | grep -c '^RUN.*modules/wharf changed')" \
    "1" "…check.yml reaches wharf's suite, which reads it (its roads and trigger cases)"
  check "$(CHECK_CMDS="$(bash "$T/sc/.github/ci/share.sh" line "$T/sc")" python3 "$B/check_scope.py" "$T/sc" "$at" .github/workflows/types.yml | grep -c '^RUN.*modules/wharf changed')" \
    "1" "…and so does types.yml, whose scripts test_quality runs (code-quality S14)"
  check "$(CHECK_CMDS="$(bash "$T/sc/.github/ci/share.sh" line "$T/sc")" python3 "$B/check_scope.py" "$T/sc" "$at" .github/workflows/automerge.yml | grep -c '^RUN.*modules/wharf changed')" \
    "1" "…and automerge.yml, which test_repos puts through the lander-hold repair"
  # code-quality S6: modules/regatta/tests/lib/ (shared suite helpers) is deep, so a change there runs every dependent module's suite;
  # another file under modules/regatta/tests/ stays regatta's own (dependent modules skipped).
  sl_out=$(CHECK_CMDS="$(printf '%s\n' "bash modules/regatta/tests/check.sh" "bash modules/atlas/tests/check.sh" "bash modules/wharf/tests/check.sh")" \
    python3 "$B/check_scope.py" "$T/sc" "$at" modules/regatta/tests/lib/suite.sh)
  check "$(printf '%s\n' "$sl_out" | grep -c '^RUN')" "3" "modules/regatta/tests/lib/ is deep: every dependent module's suite runs"
  check "$(printf '%s\n' "$sl_out" | grep -c '^RUN.*uses modules/regatta, changed')" "2" "  each dependent runs for uses modules/regatta, changed"
  st_out=$(CHECK_CMDS="$(printf '%s\n' "bash modules/regatta/tests/check.sh" "bash modules/atlas/tests/check.sh" "bash modules/wharf/tests/check.sh")" \
    python3 "$B/check_scope.py" "$T/sc" "$at" modules/regatta/tests/check.sh)
  check "$(printf '%s\n' "$st_out" | grep -c '^RUN'):$(printf '%s\n' "$st_out" | grep -c '^SKIP')" "1:2" "  another file under modules/regatta/tests/ stays own-only: dependents skipped"
  ( cd "$T/sc" && git reset -q --hard HEAD~1 ) > /dev/null 2>&1
  commit "docs/café-scope-case.md"
  check "$(bash "$T/sc/.github/ci/share.sh" scope "$at" | cut -c1-4)" "NONE" "a docs file with a non-ASCII name: NONE (paths unquoted)"
  ( cd "$T/sc" && git reset -q --hard HEAD~1 ) > /dev/null 2>&1
  commit stray-scope-case.txt
  check "$(bash "$T/sc/.github/ci/share.sh" scope "$at")" "RUN the whole line: stray-scope-case.txt changed, outside modules/" "a change outside modules/: the whole line, RUN"
  check "$(bash "$T/sc/.github/ci/share.sh" scope no-such-base > /dev/null 2>&1; echo $?)" "2" "a base it cannot read: exit 2 (the trigger runs)"
  # the list check-linux.yml's carry judges by (`pr carry --scope`, ci-linux-scope S2): the Linux list's module suites
  bash "$T/sc/.github/ci/share.sh" linux-cmds > "$T/lxc.out" 2>&1; check "$?" "0" "share.sh linux-cmds: exit 0"
  check "$(grep -c 'plugin validate' "$T/lxc.out")" "0" "…no \`plugin\` (no module's suite, left out as \`scope\` leaves it)"
  check "$(grep -cx 'bash modules/regatta/tests/check.sh' "$T/lxc.out")" "1" "…the core's suite, one command a line"
  # every module whose script lists shards (wharf-runs, wharf, and keel's and helm's guarded commands):
  # counted from the Linux list itself, apart from what share.sh derives, so a lost selector fails here
  check "$(grep -c -- '--shard' "$T/lxc.out")" "$(grep -cE '^(wharf-runs|wharf|keel|helm)-' "$T/sc/.github/ci/linux-ids")" "…a shard id is its own command"
  # a round's reach (ci-churn S1): ROUND_PATHS stands for the fork's diff, and none reached is none, never the whole list
  check "$(ROUND_PATHS="" bash "$T/sc/.github/ci/share.sh" linux-ids "$at")" "[]" "share.sh linux-ids, ROUND_PATHS empty: no suite"
  check "$(ROUND_PATHS="docs/x.md" bash "$T/sc/.github/ci/share.sh" linux-ids "$at" | grep -c '"regatta"')" "0" \
    "…a doc alone: no module's suite"
  check "$(ROUND_PATHS="modules/regatta/lib/x.py" bash "$T/sc/.github/ci/share.sh" linux-ids "$at" | grep -c '"regatta"')" "1" \
    "…a core file: the core's suite"
  check "$(ROUND_PATHS=".github/workflows/x.yml" bash "$T/sc/.github/ci/share.sh" linux-ids "$at")" \
    "$(bash "$T/sc/.github/ci/share.sh" linux-ids)" "…a .github/ path: the whole Linux list"
  echo "the Macs' PR job is scoped: share.sh macos --scoped (free-ci S3)"
  # A fixture repo: three module suites that each leave a `ran-<name>` file, a on the Linux list, c declaring
  # nothing, so the macOS share holds b and c. A pull request's checkout is a merge commit: HEAD^1 the base.
  mk() {   # a fresh fixture in $T/mac, base committed
    rm -rf "$T/mac"; mkdir -p "$T/mac/.circleci/parts" "$T/mac/.github/workflows" "$T/mac/.github/ci" "$T/mac/modules/wharf-runs/bin"
    cp "$ROOT/.github/ci/share.sh" "$T/mac/.github/ci/"; printf 'a\n' > "$T/mac/.github/ci/linux-ids"
    [ ! -f "$ROOT/.circleci/twin-linux.sh" ] || cp "$ROOT/.circleci/twin-linux.sh" "$T/mac/.circleci/"
    cp "$B/check_scope.py" "$T/mac/modules/wharf-runs/bin/check_scope.py"
    printf '          id: [a]\n' > "$T/mac/.circleci/parts/check-linux.yml"
    printf 'jobs:\n  check:\n    steps:\n      - name: check, the macOS share\n        run: bash .github/ci/share.sh macos --scoped\n      - name: check\n        run: |\n          bash modules/a/tests/check.sh && bash modules/b/tests/check.sh && bash modules/c/tests/check.sh\n' \
      > "$T/mac/.github/workflows/check.yml"
    for m in a b c; do
      mkdir -p "$T/mac/modules/$m/tests" "$T/mac/modules/$m/.claude-plugin" "$T/mac/modules/$m/bin"
      echo '{}' > "$T/mac/modules/$m/.claude-plugin/plugin.json"; echo x > "$T/mac/modules/$m/bin/tool"
      printf 'touch "$(dirname "$0")/../../../ran-%s"\n' "$m" > "$T/mac/modules/$m/tests/check.sh"
    done
    ( cd "$T/mac" && git init -q -b main . && git add -A && git -c user.name=t -c user.email=t@t commit -qm base ) > /dev/null 2>&1
  }
  pr() {   # <path…>: a head branch changing each path, merged --no-ff into the base, as GitHub's merge ref
    ( cd "$T/mac" && git checkout -q -b topic && for f in "$@"; do mkdir -p "$(dirname "$f")"; echo "# y" >> "$f"; done \
      && git add -A && git -c user.name=t -c user.email=t@t commit -qm head \
      && git checkout -q main && git -c user.name=t -c user.email=t@t merge -q --no-ff -m pr topic ) > /dev/null 2>&1
    # a name no root ref can match (`head` is .git/HEAD on a case-insensitive disk); no merge commit would run every case whole
    [ "$(git -C "$T/mac" rev-list --parents -n 1 HEAD | wc -w | tr -d ' ')" = 3 ] || { echo "  FAIL the fixture's pull request made no merge commit"; fails=$((fails + 1)); }
    true
  }
  ranof() { ( cd "$T/mac" && ls ran-* 2>/dev/null | sed 's/ran-//' | tr '\n' ' ' | sed 's/ $//' ); }
  mac() { ( cd "$T/mac" && bash .github/ci/share.sh macos "$@" 2>&1 ); }
  mk; pr docs/note.md
  check "$(mac --scoped | grep -c '^SKIP [bc]:')" "2" "a docs-only head: both macOS suites say SKIP"
  check "$(ranof)" "" "a docs-only head: no suite ran"
  check "$(mac --scoped | grep -E '^(SKIP|PASS|FAIL|===)' | sed -E 's/ [0-9]+s//' | grep 'SKIP b')" "SKIP b: no change under modules/b or what it uses since the pull request's base" "…the line names the suite and why"
  check "$(cd "$T/mac" && bash .github/ci/share.sh macos-scope 2>/dev/null | grep -v '^SCOPE' | cut -f1,2 | tr '\t' ' ' | tr '\n' ',')" "a SKIP,b SKIP,c SKIP," "macos-scope says it, runs nothing (a, on Linux, is judged too)"
  check "$(ranof)" "" "…and ran nothing"
  # a command outside any module's suite is a `line-<n>` id, as wharf's quality and todo-md are: it runs on every
  # change, a docs-only one included (code-quality S2; the design's risk that the Mac share's line id had no fixture)
  mk
  printf 'jobs:\n  check:\n    steps:\n      - name: check\n        run: |\n          bash modules/a/tests/check.sh && bash modules/b/tests/check.sh && bash modules/c/tests/check.sh && python3 gate.py . --base auto\n' \
    > "$T/mac/.github/workflows/check.yml"
  printf 'import sys\nassert sys.argv[1:] == [".", "--base", "auto"]\nopen("ran-line", "w").close()\n' > "$T/mac/gate.py"
  ( cd "$T/mac" && git add -A && git -c user.name=t -c user.email=t@t commit -qm gate ) > /dev/null 2>&1
  pr docs/note.md
  mac --scoped > "$T/mac.out"
  check "$(ranof)" "line" "a docs-only head: the line's own command (line-4) runs, every suite says SKIP"
  check "$(cd "$T/mac" && bash .github/ci/share.sh macos-scope 2>/dev/null | grep '^line-4' | cut -f2,3 | tr '\t' ' ')" \
    "RUN not a module's suite: runs every time" "…macos-scope gives it its line id and says why it runs"
  mk; pr modules/c/bin/tool
  mac --scoped > "$T/mac.out"
  check "$(ranof)" "c" "a one-module head: that module's suite runs, the other is left out"
  check "$(grep -c '^SKIP b' "$T/mac.out"):$(grep -c 'PASS.* c$' "$T/mac.out"):$(grep -c 'LINUX  a' "$T/mac.out")" "1:1:1" "…SKIP b, PASS c, a left to Linux"
  mk; pr modules/c/bin/tool
  printf 'import sys\nsys.exit(1)\n' > "$T/mac/modules/wharf-runs/bin/check_scope.py"
  mac --scoped > "$T/mac.out"
  check "$(ranof)" "b c" "a scope that cannot be read (check_scope.py fails): the whole share runs"
  check "$(grep -c 'the whole line: check_scope.py could not judge the change' "$T/mac.out")" "1" "…and says why"
  mk; pr modules/c/bin/tool; ( cd "$T/mac" && git reset -q --hard HEAD^1 ) > /dev/null 2>&1
  mac --scoped > "$T/mac.out"
  check "$(ranof)" "b c" "a head that is no merge: the whole share runs"
  check "$(grep -c 'the whole line: HEAD is not the merge of a pull request' "$T/mac.out")" "1" "…and says why"
  mk; pr .github/workflows/check.yml
  mac --scoped > "$T/mac.out"
  check "$(ranof):$(grep -c 'the whole line: .github/workflows/check.yml changed' "$T/mac.out")" "b c:1" "a changed workflow: the whole share runs, and says why"
  mk; pr .github/ci/share.sh
  mac --scoped > "$T/mac.out"
  check "$(ranof):$(grep -c 'the whole line: .github/ci/share.sh changed: the CI or the scope' "$T/mac.out")" "b c:1" "a change to the shares' own scripts: the whole share runs (share.sh does not judge its own change)"
  mk; pr stray.txt
  mac --scoped > "$T/mac.out"
  check "$(ranof):$(grep -c 'the whole line: stray.txt changed, outside modules/' "$T/mac.out")" "b c:1" "a change outside modules/: the whole share runs, and says why"
  mk; pr docs/note.md
  mac > /dev/null
  check "$(ranof)" "b c" "no --scoped (a push, the nightly run, a hand start run the whole line): every suite runs"
  check "$(mac bogus > /dev/null; echo $?)" "2" "an unknown flag: exit 2"
  mk; pr modules/b/tests/check.sh
  mac --scoped > "$T/mac.out"
  check "$(ranof)" "b" "a suite's own change: that suite alone"
  check "$(grep -c '^SKIP c:' "$T/mac.out"):$(grep -c 'PASS.* b$' "$T/mac.out")" "1:1" "…SKIP c, PASS b"
  mk; pr modules/wharf-runs/bin/check_scope.py
  mac --scoped > "$T/mac.out"
  check "$(ranof)" "b c" "a change to check_scope.py itself: the whole share runs (a scope does not judge its own change)"
  check "$(grep -c 'the whole line: modules/wharf-runs/bin/check_scope.py changed' "$T/mac.out")" "1" "…and says why"
  mk; pr modules/c/bin/tool
  printf 'print("SCOPE\\tx")\nprint("RUN\\tz")\n' > "$T/mac/modules/wharf-runs/bin/check_scope.py"
  mac --scoped > "$T/mac.out"
  check "$(ranof):$(grep -c 'the whole line: check_scope.py gave a verdict list that does not match' "$T/mac.out")" "b c:1" "a verdict list shorter than the line: the whole share runs, and says why"
  mk; printf '          id: [a, b]\n' > "$T/mac/.circleci/parts/check-linux.yml"; printf 'a\nb\n' > "$T/mac/.github/ci/linux-ids"
  ( cd "$T/mac" && git -c user.name=t -c user.email=t@t commit -qam two ) > /dev/null 2>&1
  pr modules/wharf-runs/bin/check_scope.py modules/a/bin/tool
  check "$(cd "$T/mac" && bash .github/ci/share.sh linux-ids HEAD^1)" '["a", "b"]' "linux-ids: an edited check_scope.py does not cut the Linux matrix"
  echo "the whole-line PR check while the Linux share is off"
  # Read the real workflow's four check-step conditions, with stubbed GitHub contexts. Only
  # their suite commands run, in the fixture above; no setup, credentials, network or live HOME.
  cat > "$T/event.py" <<'PYEVENT'
import json, re, subprocess, sys
workflow, fixture, payload = sys.argv[1:]
context = json.load(open(payload))
carry = context["needs"]["carry"]["outputs"]["carry"]
def value(match):
    v = context
    for key in match[0].split("."): v = v[key]
    return repr(v)
selected = []
for block in re.split(r"(?m)^      - name: ", open(workflow).read())[1:]:
    name = block.splitlines()[0]
    if name not in ("check", "check, the rest", "check, the macOS share", "check, the scoped whole line"): continue
    cond = re.search(r"(?m)^        if: (.*)$", block)[1].replace("${{", "").replace("}}", "")
    cond = re.sub(r"\b(?:github|vars|needs)\.[\w.]+", value, cond)
    cond = re.sub(r"!(?!=)", " not ", cond).replace("&&", " and ").replace("||", " or ")
    if not eval(cond, {"__builtins__": {}}): continue
    cmd = re.search(r"(?m)^        run: (.*)$", block)[1]
    if cmd == "|":
        # The canonical whole line is fixture suites, read by the real parser.
        cmd = subprocess.check_output(["bash", ".github/ci/share.sh", "line", fixture], cwd=fixture, text=True)
        cmd = " && ".join(cmd.splitlines())
    selected.append((name, cmd))
# main's nightly run and a hand start (schedule or workflow_dispatch, a runner variable; a hand start is a night since
# night-dispatch, 2026-11-23) run their `nightly <id>` steps instead of these four
nightly = context["github"]["event_name"] in ("schedule", "workflow_dispatch") and (context["vars"]["CI_RUNS_ON"] or context["vars"]["CI_RUNS_ON_FULL"])
assert len(selected) == (0 if carry == "true" or nightly else 1), selected
for name, cmd in selected:
    print("selected: " + name, flush=True)
    subprocess.run(["bash", "-e", "-c", cmd], cwd=fixture, check=True)
PYEVENT
  event() {
    printf '{"github":{"event_name":"%s","event":{"pull_request":{"draft":false}}},"vars":{"CI_LINUX_ELSEWHERE":"%s","CI_RUNS_ON":"%s","CI_RUNS_ON_FULL":""},"needs":{"carry":{"outputs":{"carry":"%s"}}}}\n' \
      "$1" "${2-false}" "${4-mac}" "${3-}" > "$T/event.json"
    python3 "$T/event.py" "$ROOT/.github/workflows/check.yml" "$T/mac" "$T/event.json" > "$T/mac.out" 2>&1
  }
  mk; pr docs/note.md
  event pull_request; check "$?" "0" "share off, docs-only PR: the workflow step succeeds"
  check "$(ranof):$(grep -c '^SKIP [abc]:' "$T/mac.out")" ":3" "…every module suite, including the Linux list, says SKIP"
  mk; pr modules/a/bin/tool
  event pull_request
  check "$(ranof):$(grep -c '^SKIP [bc]:' "$T/mac.out")" "a:2" "share off, one Linux module: it runs on the Mac, the other suites skip"
  mk; pr modules/c/bin/tool
  printf 'raise RuntimeError("unreadable")\n' > "$T/mac/modules/wharf-runs/bin/check_scope.py"
  event pull_request
  check "$(ranof):$(grep -c 'the whole line: check_scope.py could not judge' "$T/mac.out")" "a b c:1" "share off, unreadable scope: every suite runs, Linux included"
  for path in .github/ISSUE_TEMPLATE/bug.yml .github/ci/share.sh modules/wharf-runs/bin/check_scope.py; do
    mk; pr "$path"
    event pull_request
    check "$(ranof)" "a b c" "share off, $path changed: the whole line runs"
  done
  for event_name in schedule workflow_dispatch; do
    mk; pr docs/note.md
    event "$event_name"
    check "$?:$(ranof):$(grep -c '^selected:' "$T/mac.out")" "0::0" "$event_name with a runner variable: none of the four, the nightly steps stand in"
  done
  for event_name in push; do
    mk; pr docs/note.md
    event "$event_name"
    check "$(ranof):$(grep -c '^SKIP ' "$T/mac.out")" "a b c:0" "$event_name keeps the whole line even for docs only"
  done
  mk; pr modules/a/bin/tool
  event pull_request ''
  check "$(ranof)" "a" "an unset share variable also scopes the whole-line PR"
  mk; pr modules/c/bin/tool
  event pull_request true
  check "$(ranof)" "c" "share on: the workflow keeps the scoped macOS share"
  mk; pr docs/note.md
  event pull_request false true
  check "$(ranof):$(grep -c '^selected:' "$T/mac.out")" ":0" "a carried green skips every check step"
  event pull_request false '' ''
  check "$(ranof):$(grep -c '^selected: check, the rest$' "$T/mac.out")" "b c:1" "without runner variables, the twin keeps its rest job"
  mk; pr docs/note.md
  event pull_request false true ''
  check "$(ranof):$(grep -c '^selected:' "$T/mac.out")" ":0" "the twin's rest job yields to a carried green too"
  # whole must run a Linux-list id here too, all its scripts, without the share-only flag.
  mk
  mkdir -p "$T/mac/modules/wharf-runs/tests" "$T/mac/modules/wharf-runs/.claude-plugin"
  echo '{}' > "$T/mac/modules/wharf-runs/.claude-plugin/plugin.json"
  printf 'printf "%%s\\n" "${WHARF_RUNS_SKIP_LINUX_OK-unset}" > ran-wharf-runs\n' > "$T/mac/modules/wharf-runs/tests/check.sh"
  printf 'a\nwharf-runs\n' > "$T/mac/.github/ci/linux-ids"
  printf '          id: [a, wharf-runs]\n' > "$T/mac/.circleci/parts/check-linux.yml"
  python3 - "$T/mac/.github/workflows/check.yml" <<'PYLINE'
from pathlib import Path
import sys
p = Path(sys.argv[1])
p.write_text(p.read_text().replace("bash modules/c/tests/check.sh", "bash modules/c/tests/check.sh && bash modules/wharf-runs/tests/check.sh"))
PYLINE
  ( cd "$T/mac" && git add -A && git -c user.name=t -c user.email=t@t commit -qm spanning ) > /dev/null 2>&1
  pr modules/wharf-runs/tests/check.sh
  event pull_request false
  check "$(cat "$T/mac/ran-wharf-runs")" "unset" "whole runs wharf-runs without WHARF_RUNS_SKIP_LINUX_OK"
  # since wharf-runs-linux each wharf-runs shard is an id of its own, so the macOS share no longer runs a Linux-list
  # id with a split flag: it leaves the id to its Linux job, as any other
  rm -f "$T/mac/ran-wharf-runs"
  event pull_request true
  check "$(cat "$T/mac/ran-wharf-runs" 2>/dev/null || echo none)" "none" "the scoped macOS share leaves a Linux-list id to its Linux job"
  mk; pr docs/note.md
  ( cd "$T/mac" && bash .github/ci/share.sh macos-scope ) > "$T/local.scope" 2>&1
  check "$(grep -c 'scope input: HEAD\^1 (.*)\.\.HEAD (.*); a local merge reads its first-parent delta' "$T/local.scope")" "1" "macos-scope names its input on a local merge HEAD"
  # The real tree: a suite that runs a peer by name is reached by that peer's change (the landing review:
  # check_scope.py reads paths, and a SKIP here is run by nothing on the pull request).
  verdict_of() {   # <path> <id>: RUN or SKIP for the real line
    local pairs n
    pairs="$(bash "$ROOT/.github/ci/share.sh" ids)"
    n="$(printf '%s\n' "$pairs" | cut -f1 | grep -n -x "$2" | cut -d: -f1)"
    [ -n "$n" ] || { echo "MISSING $2"; return; }   # an empty n would print every verdict
    CHECK_CMDS="$(printf '%s\n' "$pairs" | cut -f2-)" python3 "$B/check_scope.py" "$ROOT" base "$1" | grep -v '^SCOPE' | sed -n "${n}p" | cut -f1
  }
  for m in keel wharf-runs wharf plumb; do check "$(verdict_of "modules/$m/bin/zz" sextant)" "RUN" "sextant's suite is reached by modules/$m, which it runs by name"; done
  # per-shard scope (ci-linux-scope S3): files outside tests/ reach every shard; a shard's own scripts reach it alone
  for m in lighthouse atlas helloworld; do
    for id in wharf-runs-core wharf-runs-macos; do
      check "$(verdict_of "modules/$m/bin/zz" "$id")" "RUN" "wharf-runs' shared code reaches $id on modules/$m"
    done
  done
  for id in wharf-runs-tools wharf-runs-dispatch-1; do
    check "$(verdict_of "modules/plumb/bin/zz" "$id")" "RUN" "wharf-runs' $id names modules/plumb in its own scripts"
  done
  for id in wharf-runs-core wharf-runs-macos; do
    check "$(verdict_of "modules/plumb/bin/zz" "$id")" "RUN" "wharf-runs' shared node code reaches $id on Plumb through a pathlib join"
  done
  check "$(verdict_of "modules/sextant/bin/zz" wharf-runs-queue-2)" "RUN" "wharf-runs-queue-2 names modules/sextant"
  check "$(verdict_of "modules/sextant/bin/zz" wharf-runs-core)" "SKIP" "wharf-runs-core does not name modules/sextant"
  check "$(verdict_of "modules/helm/bin/zz" wharf-runs-core)" "RUN" "wharf-runs-core names modules/helm"
  check "$(verdict_of "modules/helm/bin/zz" wharf-runs-pickup)" "RUN" "wharf-runs-pickup reaches Helm through shared code using pathlib"
  check "$(verdict_of modules/aurora/bin/scope-pass wharf-runs-pickup)" "RUN" "pickup reaches Aurora's scope-pass through the shared runner's explicit peer reference"
  check "$(verdict_of modules/helm/libexec/helm wharf-runs-queue-1)" "RUN" "queue-1 reaches Helm through delegated test_resume_queue.sh"
  check "$(verdict_of modules/helm/libexec/helm wharf-runs-queue-3)" "RUN" "  and so does queue-3, the same script's other part"
  for id in wharf-runs-vendor-1 wharf-runs-vendor-2 wharf-runs-vendor-3; do
    check "$(verdict_of modules/helm/bin/helm_render.py "$id")" "RUN" "$id reaches Helm through a pathlib join"
    check "$(verdict_of modules/plumb/lib/trimlib.py "$id")" "RUN" "$id reaches Plumb through a pathlib join"
  done
  for m in lighthouse plumb aurora atlas helloworld; do
    check "$(CHECK_CMDS="bash modules/wharf-runs/tests/check.sh" python3 "$B/check_scope.py" "$ROOT" base "modules/$m/bin/zz" | grep -v '^SCOPE' | cut -f1)" \
      "RUN" "unsharded check.sh keeps module-wide scope on modules/$m"
  done
  # check-scope: judges every shard's scripts (these cases read the real tree's shards, so any tests/ change runs them)
  echo "per-shard scope: shard scripts, helpers, delegated Mac parts, replay and share.sh whole --scoped (ci-linux-scope S3)"
  wr_run_ids() {
    local pairs wr_cmds
    pairs="$(bash "$ROOT/.github/ci/share.sh" ids | grep '^wharf-runs-')"
    wr_cmds="$(printf '%s\n' "$pairs" | cut -f2-)"
    CHECK_CMDS="$wr_cmds" python3 "$B/check_scope.py" "$ROOT" base "$1" \
      | P="$pairs" awk -F'\t' 'BEGIN{split(ENVIRON["P"], a, "\n"); for (k in a) { split(a[k], x, "\t"); ids[k]=x[1] }} !/^SCOPE/ { n++; if ($1=="RUN") print ids[n] }' | tr '\n' ' '
  }
  check "$(wr_run_ids modules/wharf-runs/tests/test_autofinish_run.sh)" "wharf-runs-core wharf-runs-landing wharf-runs-tools " "a shard's own script reaches that shard and the two judging ones"
  check "$(wr_run_ids modules/wharf-runs/tests/test_dispatch.sh)" "wharf-runs-core wharf-runs-dispatch-1 wharf-runs-dispatch-2 wharf-runs-dispatch-3 wharf-runs-dispatch-4 wharf-runs-tools " "test_dispatch.sh reaches its four part shards and the two judging ones alone"
  check "$(wr_run_ids modules/wharf-runs/tests/test_queue.sh)" "wharf-runs-core wharf-runs-queue-1 wharf-runs-queue-3 wharf-runs-tools " "test_queue.sh reaches its two part shards and the two judging ones alone"
  check "$(wr_run_ids modules/wharf-runs/tests/test_ship.sh)" "wharf-runs-core wharf-runs-queue-2 wharf-runs-queue-5 wharf-runs-tools " "test_ship.sh reaches both its jobs and the two judging ones"
  check "$(wr_run_ids modules/wharf-runs/tests/test_build_review.sh)" "wharf-runs-core wharf-runs-tools wharf-runs-review-1 wharf-runs-review-2 " "test_build_review.sh reaches its two part shards and the two judging ones alone"
  # ci-solid S13: the module's CHANGELOG.md beside a test edit keeps that edit's shards; alone it runs every shard
  check "$(wr_run_ids "$(printf 'modules/wharf-runs/tests/test_queue.sh\nmodules/wharf-runs/CHANGELOG.md')")" "$(wr_run_ids modules/wharf-runs/tests/test_queue.sh)" "test_queue.sh beside the CHANGELOG.md runs test_queue.sh's shards alone"
  check "$(wr_run_ids modules/wharf-runs/CHANGELOG.md | wc -w | tr -d ' ')" "23" "the CHANGELOG.md alone still reaches all 23 shards"
  check "$(wr_run_ids "$(printf 'modules/wharf-runs/tests/test_queue.sh\nmodules/wharf-runs/CHANGELOG.md\nmodules/wharf-runs/bin/dispatch')" | wc -w | tr -d ' ')" "23" "a code edit beside them reaches all 23 shards"
  check "$(wr_run_ids modules/wharf-runs/tests/test_vendor.py)" "wharf-runs-core wharf-runs-tools wharf-runs-vendor-1 wharf-runs-vendor-2 wharf-runs-vendor-3 wharf-runs-macos " "test_vendor.py reaches its three part shards, its delegated macos shard and the two judging ones"
  check "$(wr_run_ids modules/wharf-runs/tests/test_harness.sh)" "wharf-runs-core wharf-runs-tools wharf-runs-macos " "test_harness.sh reaches tools, its delegated macos shard and core, which judges"
  check "$(wr_run_ids modules/wharf-runs/tests/config_fixture.sh | wc -w | tr -d ' ')" "23" "a shared tests/ helper reaches all 23 shards"
  check "$(wr_run_ids modules/wharf-runs/bin/dispatch | wc -w | tr -d ' ')" "23" "a wharf-runs file outside tests/ reaches all 23 shards"
  python3 - "$B/check_scope.py" "$T/delegates" > "$T/delegates.out" 2>&1 <<'PYDELEGATES'
import os, subprocess, sys
from pathlib import Path
scope_bin, root = sys.argv[1], Path(sys.argv[2])
tests = root / "modules/a/tests"
tests.mkdir(parents=True)
for peer in ("b", "c", "d", "e", "f"):
    (root / "modules" / peer).mkdir()
(tests / "check.sh").write_text('# modules/e/bin/tool\ncase "${1:-}" in --list-shards) printf "alpha\\tentry\\nbeta\\tidle\\n";; esac\n')
(tests / "entry.sh").write_text('bash "$(dirname "$0")/middle.sh"\n')
(tests / "middle.sh").write_text('bash "$(dirname "$0")/leaf.sh"\necho B.parents[1] / "c-extra/lib"\necho B.parents[1] / "d/lib"\n')
(tests / "leaf.sh").write_text('echo modules/b/bin/tool\nbash "$(dirname "$0")/entry.sh"\n')
(tests / "idle.sh").write_text("echo B.parents[1] / 'c/lib'\necho common.CONFIG / 'f' / 'key'\n")
env = dict(os.environ, CHECK_CMDS="\n".join("bash modules/a/tests/check.sh --shard " + s for s in ("alpha", "beta")))
for peer, want in (("b", ["RUN", "SKIP"]), ("c", ["SKIP", "RUN"]), ("d", ["RUN", "SKIP"]), ("e", ["RUN", "RUN"]), ("f", ["SKIP", "SKIP"])):
    r = subprocess.run([sys.executable, scope_bin, str(root), "base", "modules/" + peer + "/bin/tool"],
                       env=env, text=True, capture_output=True, check=True, timeout=60)
    got = [line.split("\t", 1)[0] for line in r.stdout.splitlines()[1:]]
    assert got == want, (peer, got, r.stdout)
def verdicts(change):
    r = subprocess.run([sys.executable, scope_bin, str(root), "base", change], env=env, text=True, capture_output=True, check=True, timeout=60)
    return [line.split("\t", 1)[0] for line in r.stdout.splitlines()[1:]]
assert verdicts("modules/a/tests/entry.sh") == ["RUN", "SKIP"], verdicts("modules/a/tests/entry.sh")
(tests / "idle.sh").write_text("# check-scope: judges every shard's scripts\n")
assert verdicts("modules/a/tests/entry.sh") == ["RUN", "RUN"], verdicts("modules/a/tests/entry.sh")
print("recursive delegates keep peer reach local, terminate cycles and preserve module-name boundaries; runner peers reach every shard; config-root joins are no use; a judging script runs on any tests/ change")
PYDELEGATES
  check "$?" "0" "recursive delegate and cycle fixture ($(tail -1 "$T/delegates.out"))"
  # Replay against tools/scope_replay.py's rule, including delegated and pathlib integration paths,
  # over the cached 50-PR sample (beside this suite, so a refresh reaches every shard; private, skipped on the twin).
  PR_CACHE="$ROOT/modules/wharf-runs/tests/scope-replay-prs.json"
  if [ -f "$PR_CACHE" ]; then
    python3 - "$ROOT" "$B/check_scope.py" "$PR_CACHE" > "$T/replay.out" 2>&1 <<'PYREPLAY'
import json, os, re, subprocess, sys
wt, scope_bin, cache = sys.argv[1:]
rows = json.load(open(cache))
pairs = [l.split("\t", 1) for l in subprocess.check_output(["bash", ".github/ci/share.sh", "ids"], cwd=wt, text=True).splitlines() if l]
lx = [l.split("#")[0].strip() for l in open(os.path.join(wt, ".github/ci/linux-ids")) if l.split("#")[0].strip()]
lp = [(i, c) for i, c in pairs if i in lx]
shards = {}
for l in subprocess.check_output(["bash", "modules/wharf-runs/tests/check.sh", "--list-shards"], cwd=wt, text=True).splitlines():
    n, ss = l.split("\t", 1)
    shards[n] = [s.split(":", 1)[0] for s in ss.split()]
PEER = re.compile(r"(?:modules|\.\.)/(%s)(?![\w-])" % "|".join(re.escape(x) for x in os.listdir(os.path.join(wt, "modules")) if x != "wharf-runs"))
PATH_PEER = re.compile(r'''/\s*["']([^/"']+)(?:/|["'])''')
modules = set(os.listdir(os.path.join(wt, "modules"))) - {"wharf-runs"}
def mentions_in(paths):
    out = set()
    for p in paths:
        try:
            text = open(p, "rb").read().decode("utf-8", "replace")
            out |= set(PEER.findall(text))
            for mt in PATH_PEER.finditer(text):   # a join off a modules folder only, never a config or log root
                left = text[text.rfind("\n", 0, mt.start()) + 1:mt.start()].rstrip()
                while left.endswith(")") and "(" in left: left = left[:-1].rstrip()
                if mt.group(1) in modules and re.search(r"""(?:\bmodules['"]?|\bparents\[\d+\]|\bparent)$""", left):
                    out.add(mt.group(1))
        except OSError: pass
    return out
wr = os.path.join(wt, "modules/wharf-runs")
shared = [os.path.join(r, f) for r, ds, fs in os.walk(wr)
          for rel in (os.path.relpath(r, wr),) if rel != "tests" and not rel.startswith(("tests/", ".")) and "/." not in rel
          for f in fs if not f.endswith(".md")]
shared.append(os.path.join(wr, "tests/check.sh"))
shared_m = mentions_in(shared) | {"regatta"}
test_files = [os.path.join(wr, "tests", f) for f in os.listdir(os.path.join(wr, "tests")) if f.endswith((".sh", ".py"))]
def shard_inputs(scripts):
    pending = [os.path.join(wr, "tests", s + ext) for s in scripts for ext in (".sh", ".py", "")
               if os.path.isfile(os.path.join(wr, "tests", s + ext))]
    seen = set()
    while pending:
        p = pending.pop()
        if p in seen: continue
        seen.add(p)
        text = open(p, "rb").read().decode("utf-8", "replace")
        if "dirname" in text:
            pending.extend(f for f in test_files if "/" + os.path.basename(f) in text)
    return seen
inputs = {n: shard_inputs(ss) for n, ss in shards.items()}
shard_m = {n: mentions_in(fs) for n, fs in inputs.items()}
judges = {n for n, fs in inputs.items() if any(b"check-scope: judges every shard's scripts" in open(f, "rb").read() for f in fs)}
all_s = {s for ss in shards.values() for s in ss}
def shard_reached(ch, sh):
    for p in ch:
        if p.startswith("modules/wharf-runs/"):
            rest = p[len("modules/wharf-runs/"):]
            if not rest.startswith("tests/"): return True
            if sh in judges: return True
            stem = re.sub(r"\.(sh|py)$", "", os.path.basename(rest))
            if stem in shards[sh] or stem not in all_s: return True
    peers = {m.group(1) for m in (re.match(r"modules/([^/]+)/(.*)", p) for p in ch) if m and m.group(1) != "wharf-runs"
             and not (m.group(2).startswith("tests/") or (m.group(2).endswith(".md") and not m.group(2).startswith(("skills/", "agents/"))))}
    return bool(peers & (shared_m | shard_m[sh]))
env = dict(os.environ, CHECK_CMDS="\n".join(c for _, c in lp))
bad = 0
for r in rows:
    ch = r["files"]
    if any(p.startswith(".github/") or p == "modules/wharf-runs/bin/check_scope.py" for p in ch): continue
    out = subprocess.check_output(["python3", scope_bin, wt, "origin/main", "\n".join(ch)], cwd=wt, env=env, text=True).splitlines()
    if out[0].startswith("SCOPE\tthe whole line:"): continue
    vs = dict(zip([i for i, _ in lp], [l.split("\t", 1)[0] for l in out[1:]]))
    want = {i: ("RUN" if shard_reached(ch, i[len("wharf-runs-"):]) else "SKIP") for i in lx if i.startswith("wharf-runs-")}
    got = {i: vs[i] for i in want}
    if got != want:
        print("MISMATCH", r["number"], {k: (got[k], want[k]) for k in want if got[k] != want[k]})
        bad += 1
assert bad == 0, f"{bad} replay mismatches"
print(f"replayed {len(rows)} PRs: 0 mismatches")
PYREPLAY
    check "$?" "0" "scope_replay rule matches check_scope.py across the 50-PR sample ($(tail -1 "$T/replay.out"))"
  else
    echo "  --   skipped: no modules/wharf-runs/tests/scope-replay-prs.json"
  fi
  # share.sh whole --scoped runs only the RUN shards via --shard instead of bare check.sh
  mk
  mkdir -p "$T/mac/modules/wharf-runs/tests" "$T/mac/modules/wharf-runs/.claude-plugin" "$T/mac/modules/wharf-runs/bin"
  echo '{}' > "$T/mac/modules/wharf-runs/.claude-plugin/plugin.json"
  echo x > "$T/mac/modules/wharf-runs/bin/tool"
  cat > "$T/mac/modules/wharf-runs/tests/check.sh" <<'SHCHECK'
#!/bin/sh
case "${1:-}" in
  --list-shards) printf 'alpha\ta\nbeta\tb\ngamma\tc\n'; exit 0 ;;
  --shard) touch "$(dirname "$0")/../../../ran-$2"; exit 0 ;;
  *) touch "$(dirname "$0")/../../../ran-all"; exit 0 ;;
esac
SHCHECK
  printf 'echo alpha\n' > "$T/mac/modules/wharf-runs/tests/a.sh"
  printf 'echo modules/b/bin/tool\n' > "$T/mac/modules/wharf-runs/tests/b.sh"
  printf 'echo gamma\n' > "$T/mac/modules/wharf-runs/tests/c.sh"
  printf 'a\nwharf-runs-alpha\nwharf-runs-beta\n' > "$T/mac/.github/ci/linux-ids"
  printf '          id: [a, wharf-runs-alpha, wharf-runs-beta]\n' > "$T/mac/.circleci/parts/check-linux.yml"
  python3 - "$T/mac/.github/workflows/check.yml" <<'PYLINE'
from pathlib import Path
import sys
p = Path(sys.argv[1])
p.write_text(p.read_text().replace("bash modules/c/tests/check.sh", "bash modules/c/tests/check.sh && bash modules/wharf-runs/tests/check.sh"))
PYLINE
  ( cd "$T/mac" && git add -A && git -c user.name=t -c user.email=t@t commit -qm sharded ) > /dev/null 2>&1
  pr modules/wharf-runs/tests/a.sh
  ( cd "$T/mac" && bash .github/ci/share.sh whole --scoped ) > "$T/mac.out" 2>&1
  check "$?:$(ranof)" "0:alpha" "whole --scoped on one shard's script runs only --shard alpha, not bare check.sh"
  check "$(grep -c '^SKIP wharf-runs-beta:' "$T/mac.out"):$(grep -c '^SKIP wharf-runs-gamma:' "$T/mac.out")" "1:1" "…and SKIPs the other shards"
  ( cd "$T/mac" && git reset -q --hard HEAD^1 && git branch -q -D topic && rm -f ran-* ) > /dev/null 2>&1
  pr modules/b/bin/tool
  ( cd "$T/mac" && bash .github/ci/share.sh whole --scoped ) > "$T/mac.out" 2>&1
  check "$?:$(ranof)" "0:b beta" "whole --scoped on a peer only beta names runs --shard beta and b, not alpha or gamma"
  ( cd "$T/mac" && git reset -q --hard HEAD^1 && git branch -q -D topic && rm -f ran-* ) > /dev/null 2>&1
  pr modules/wharf-runs/bin/tool
  ( cd "$T/mac" && bash .github/ci/share.sh whole --scoped ) > "$T/mac.out" 2>&1
  check "$?:$(ranof)" "0:all" "whole --scoped when all shards run still collapses to bare check.sh once"
  # Keep the file guard in both base-command readers: losing its `; }` would run the bare suite even
  # though beta and gamma say SKIP. Keel and helm use this guarded spelling in the real line.
  ( cd "$T/mac" && git reset -q --hard HEAD^1 && git branch -q -D topic && rm -f ran-* ) > /dev/null 2>&1
  python3 - "$T/mac/.github/workflows/check.yml" <<'PYLINE'
from pathlib import Path
import sys
p = Path(sys.argv[1])
p.write_text(p.read_text().replace("bash modules/wharf-runs/tests/check.sh",
    "{ [ ! -f modules/wharf-runs/bin/tool ] || bash modules/wharf-runs/tests/check.sh; }"))
PYLINE
  ( cd "$T/mac" && git add -A && git -c user.name=t -c user.email=t@t commit -qm guarded ) > /dev/null 2>&1
  pr modules/wharf-runs/tests/a.sh
  ( cd "$T/mac" && bash .github/ci/share.sh whole --scoped ) > "$T/mac.out" 2>&1
  check "$?:$(ranof)" "0:alpha" "guarded whole --scoped runs only --shard alpha when other shards skip"
  check "$(grep -c '^SKIP wharf-runs-beta:' "$T/mac.out"):$(grep -c '^SKIP wharf-runs-gamma:' "$T/mac.out")" "1:1" "guarded whole --scoped names both skipped shards"
  ( cd "$T/mac" && git reset -q --hard HEAD^1 && git branch -q -D topic && rm -f ran-* ) > /dev/null 2>&1
  pr modules/wharf-runs/bin/tool
  ( cd "$T/mac" && bash .github/ci/share.sh whole --scoped ) > "$T/mac.out" 2>&1
  check "$?:$(ranof)" "0:all" "guarded whole --scoped still collapses a fully reached suite once"
  mac_if="$(python3 -c 'import sys, yaml; print(*[s["if"] for s in yaml.safe_load(open(sys.argv[1]))["jobs"]["check"]["steps"] if s.get("run") == "exec bash .github/ci/share.sh macos --scoped"])' "$ROOT/.github/workflows/check.yml")"
  check "$(grep -c "needs.carry.outputs.carry != 'true'" <<< "$mac_if")" "1" "check.yml's macOS step yields to a carried green"
  check "$(grep -c -F 'run: exec bash .github/ci/share.sh macos --scoped' "$ROOT/.github/workflows/check.yml")" "1" "check.yml's macOS step asks for the scope"
  check "$(grep -c "github.event_name == 'pull_request'" <<< "$mac_if")" "1" "…on a pull_request event only"
  check "$(grep -c "fetch-depth: \${{ github.event_name == 'pull_request' && 2 || 1 }}" "$ROOT/.github/workflows/check.yml")" "1" "…its checkout holds both parents of the merge commit"
  echo "the carry is a job of its own on the automerge lane (carry-quick-lane)"
  # The real workflow's jobs, judged as GitHub does: a job whose needed job did not succeed is skipped
  # unless its `if` holds a status function; a skipped job is not evaluated and reports its name's text;
  # `&&` and `||` return an operand (Python's and/or do too). Every event, road and carry verdict: exactly
  # one live job reports `check` (none on a draft), a carried head's on the automerge lane, any other's
  # where check.yml ran it before the carry moved.
  cat > "$T/jobs.py" <<'PYJOBS'
import itertools, json, os, re, subprocess, sys, tempfile
import yaml
jobs = yaml.safe_load(open(sys.argv[1]))["jobs"]
def ev(expr, ctx):
    e = " ".join(str(expr).split())
    if "${{" not in e and not e.startswith(("(", "!", "github", "vars", "needs", "matrix", "inputs")): return e   # a literal name or label
    if "${{" in e and not (e.startswith("${{") and e.endswith("}}") and e.count("${{") == 1):
        # text with expressions inside it (`nightly-linux (${{ matrix.id }})`): each one's value as a string
        return re.sub(r"\$\{\{(.*?)\}\}", lambda m: str(ev("${{" + m[1] + "}}", ctx)), e)
    if e.startswith("${{"): e = e[3:-2]
    def value(m):
        v = ctx
        for k in m[0].split("."): v = v.get(k, "") if isinstance(v, dict) else ""
        return repr(v)
    e = re.sub(r"\b(?:github|vars|needs|matrix|inputs)\.[\w.-]+", value, e)   # a job id may hold a hyphen (nightly-plan)
    e = e.replace("!cancelled()", "True").replace("fromJSON", "json.loads").replace("format(", "fmt(")
    e = re.sub(r"!(?!=)", " not ", e).replace("&&", " and ").replace("||", " or ")
    return eval(e, {"__builtins__": {}, "json": json, "True": True, "fmt": lambda f, *a: f.format(*a)})
def matrix_rows(job, ctx):
    """A job's matrix as GitHub expands it: its keys' lists crossed, then each `include` entry merged into the rows
    whose matrix values it matches, or added as a row of its own where it matches none (heavy-suites-fast: the
    nightly's `include` adds a fast lane's `runs_on` to a heavy id's row). A matrix, a key or an `include` may be an
    expression; [] where one reads from a job's outputs this model leaves empty"""
    m = (job.get("strategy") or {}).get("matrix")
    try:
        m = ev(m, ctx) if isinstance(m, str) else m
        if not isinstance(m, dict): return []
        m = {k: ev(v, ctx) if isinstance(v, str) else v for k, v in m.items()}
    except Exception:
        return []
    base = {k: v for k, v in m.items() if k not in ("include", "exclude")}
    rows = [dict(zip(base, c)) for c in itertools.product(*base.values())] if base else []
    for extra in m.get("include") or []:
        hit = [r for r in rows if all(r[k] == extra[k] for k in base if k in extra)] if base else []
        for r in hit: r.update({k: v for k, v in extra.items() if k not in base})
        if not hit: rows.append(dict(extra))
    return rows
def matrix_of(job, ctx):
    """The first entry of a job's matrix (check.yml's nightly parts: `matrix.part` in the name), or {}"""
    return (matrix_rows(job, ctx) or [{}])[0]
def needs_of(job):
    n = job.get("needs", [])
    return [n] if isinstance(n, str) else n
ordered, left = [], dict(jobs)   # GitHub runs a job after its needs, whatever the file's order
while left:
    ready = [j for j in left if all(n not in left for n in needs_of(left[j]))]
    assert ready, "a needs cycle"
    ordered += [(j, left.pop(j)) for j in ready]
STATUS = re.compile(r"\b(?:cancelled|always|success|failure)\(\)")
bad = judged = 0
roads = {"runner": {"CI_RUNS_ON": '["mac"]', "CI_RUNS_ON_FULL": "", "CI_RUNS_ON_AUTOMERGE": '["quick"]'},
         "runner, no automerge lane": {"CI_RUNS_ON": '["mac"]', "CI_RUNS_ON_FULL": "", "CI_RUNS_ON_AUTOMERGE": ""},
         "twin": {"CI_RUNS_ON": "", "CI_RUNS_ON_FULL": "", "CI_RUNS_ON_AUTOMERGE": ""}}
events = [("pull_request", "synchronize", False), ("pull_request", "synchronize", True), ("pull_request", "opened", False),
          ("pull_request", "ready_for_review", False), ("pull_request", "closed", False), ("push", "", False), ("schedule", "", False)]
# a carry that judged CARRY, one that judged anything else, and one whose job failed (its runner gone): the
# last two must run the check as before
for (road, vs), (name, action, draft), verdict in itertools.product(roads.items(), events, ("carried", "not carried", "carry failed")):
    carried = verdict == "carried"
    vs = dict(vs, CI_SKIP_MAIN_PUSH="", CI_LINUX_ELSEWHERE="")
    ctx = {"github": {"event_name": name, "event": {"action": action, "before": "b",
           "pull_request": {"draft": draft}, "repository": {"private": road != "twin"}}}, "vars": vs, "needs": {}}
    results, live, skipped_check = {}, [], []
    for jid, job in ordered:
        needs = job.get("needs", [])
        needs = [needs] if isinstance(needs, str) else needs
        ctx["needs"] = {n: {"result": results[n], "outputs": {"carry": "true" if n == "carry" and carried and results[n] == "success" else ""}} for n in needs}
        ctx["matrix"] = matrix_of(job, ctx)
        cond = str(job.get("if", "true"))
        gate = STATUS.search(cond) or all(results[n] == "success" for n in needs)
        runs = bool(gate and ev(cond, ctx))
        results[jid] = ("failure" if jid == "carry" and verdict == "carry failed" else "success") if runs else "skipped"
        # a skipped job was seen to report its name's text; were it evaluated, it must still not be `check`
        if not runs and ev(job.get("name", jid), ctx) == "check": skipped_check.append(jid)
        if runs: live.append((ev(job.get("name", jid), ctx), jid, ev(job["runs-on"], ctx)))
    if results.get("carry") not in ("success", "failure") and verdict != "not carried": continue   # no carry judged: the not-carried row covers it
    if carried and road != "twin": judged += 1
    said = "%s, %s %s%s, %s" % (road, name, action, " draft" if draft else "", verdict)
    named = [l for l in live if l[0] == "check"]
    # a scheduled run on the runners is the nightly's three parts (nightly-split, 2026-11-08), each `check (nightly
    # N/3)`: the check job runs, and no job reports `check`, which only a pull request's head needs
    nightly = name == "schedule" and road != "twin"
    if nightly and not any(l[1] == "check" and str(l[0]).startswith("check (nightly ") for l in live):
        print("  FAIL %s: the nightly ran no part: %s" % (said, live)); bad += 1
    want = 0 if draft or action == "closed" or nightly else 1
    # on a head that wants its check (main's draft and closed shapes rest on the seen raw text, as before)
    if want and skipped_check:
        print("  FAIL %s: a skipped job would read as check, were its name evaluated: %s" % (said, skipped_check)); bad += 1
    if len(named) != want:
        print("  FAIL %s: %d live jobs named check %s" % (said, len(named), named)); bad += 1; continue
    if not named: continue
    _, jid, on = named[0]
    if road == "twin": expect = ("gather", "ubuntu-latest")
    elif carried and name == "pull_request" and action == "synchronize": expect = ("carried", ["quick"] if vs["CI_RUNS_ON_AUTOMERGE"] else ["mac"])
    else: expect = ("check", ["mac"])
    if (jid, on) != expect:
        print("  FAIL %s: check from %s on %s, not %s on %s" % ((said, jid, on) + expect)); bad += 1
    if carried and results["carry"] == "success" and road != "twin" and results["check"] != "skipped":
        print("  FAIL %s: the Mac job ran on a carried head" % said); bad += 1
    if not carried and results["check"] == "skipped" and want:
        print("  FAIL %s: the check job did not run" % said); bad += 1
if judged != 2:   # each runner road's synchronize, carried
    print("  FAIL %d carried heads judged on the runner roads, not 2: no carry job of its own?" % judged); bad += 1
# mac-light (2026-11-22): with the Linux share on, a weekday night is the Mac's macOS share plus the Linux list on Linux
# runners; Sunday's cron, a night without the share, and one whose share is on CircleCI (the nightly's Linux jobs run on
# Actions only) keep the whole line's parts on the Mac and no Linux job
# A hand start is a night too (night-dispatch, 2026-11-23): the weekday split by default, `whole` the Macs' whole line
# heavy-suites-fast (2026-12-02): the nightly's Linux jobs take linux-routing.py's rows, so a heavy id runs on the
# lane's labels plus linux-fast.json's, any other id on the lane's plus its rest_labels (and every id on the lane's once it is off)
ci = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[1]))), "ci")
fast = json.load(open(os.path.join(ci, "linux-fast.json")))
lane = ["self-hosted", "lx"]
known = [l.split("#", 1)[0].strip() for l in open(os.path.join(ci, "linux-ids"))]
night_ids = [fast["suites"][0], next(i for i in known if i and i not in fast["suites"])]
routing = subprocess.run([sys.executable, os.path.join(ci, "linux-routing.py"), json.dumps(night_ids)], capture_output=True,
                         text=True, check=True, env=dict(os.environ, CI_LINUX_RUNS_ON=json.dumps(lane), CI_LINUX_ROUTING="")).stdout.strip()
plan_out = {"ids": json.dumps(night_ids), "routing": routing}
# x64-light (2026-12-03): any other id takes the lane's labels plus linux-fast.json's rest_labels, where it has any
def night_lane(i):
    if not fast["enabled"]:
        return lane
    extra = fast["labels"] if i in fast["suites"] else fast.get("rest_labels", [])
    return lane + [l for l in extra if l not in lane]
for event, cron, whole, elsewhere, target, want_mac, want_linux in (
        ("schedule", "17 9 * * 1-6", None, "true", "actions", "check (nightly the macOS share)", True),
        ("schedule", "17 9 * * 0", None, "true", "actions", "check (nightly 1/3)", False),
        ("schedule", "17 9 * * 1-6", None, "", "actions", "check (nightly 1/3)", False),
        ("schedule", "17 9 * * 1-6", None, "true", "acct/proj", "check (nightly 1/3)", False),
        ("workflow_dispatch", "", False, "true", "actions", "check (nightly the macOS share)", True),
        ("workflow_dispatch", "", True, "true", "actions", "check (nightly 1/3)", False),
        ("workflow_dispatch", "", False, "", "actions", "check (nightly 1/3)", False)):
    vs = {"CI_RUNS_ON": '["mac"]', "CI_RUNS_ON_FULL": '["full"]', "CI_RUNS_ON_AUTOMERGE": '["quick"]', "CI_SKIP_MAIN_PUSH": "",
          "CI_LINUX_ELSEWHERE": elsewhere, "CI_LINUX_TARGET": target, "CI_LINUX_RUNS_ON": json.dumps(lane)}
    ctx = {"github": {"event_name": event, "event": {"schedule": cron, "repository": {"private": True}}}, "vars": vs, "needs": {},
           "inputs": {} if whole is None else {"whole": whole}}
    results, live = {}, []
    for jid, job in ordered:
        ctx["needs"] = {n: {"result": results[n], "outputs": plan_out if n == "nightly-plan" else {}} for n in needs_of(job)}
        ctx["matrix"] = matrix_of(job, ctx)
        cond = str(job.get("if", "true"))
        runs = bool((STATUS.search(cond) or all(results[n] == "success" for n in needs_of(job))) and ev(cond, ctx))
        results[jid] = "success" if runs else "skipped"
        for row in (matrix_rows(job, ctx) or [{}]) if runs else []:   # every row of a matrix job: one job each
            ctx["matrix"] = row
            live.append((ev(job.get("name", jid), ctx), jid, ev(job["runs-on"], ctx)))
    said = "a night, %s cron %s whole %s, share %s, target %s" % (event, cron, whole, elsewhere or "off", target)
    mac = [l for l in live if l[1] == "check"]
    if mac[:1] != [(want_mac, "check", ["full"])] or any(l[2] != ["full"] for l in mac):
        print("  FAIL %s: the Mac job %s, not %s on full" % (said, mac, want_mac)); bad += 1
    lx = [l for l in live if l[1] in ("nightly-plan", "nightly-linux")]
    if lx != ([("nightly-plan", "nightly-plan", ["quick"])] + [("nightly-linux (%s)" % i, "nightly-linux", night_lane(i))
                                                              for i in night_ids] if want_linux else []):
        print("  FAIL %s: the Linux jobs %s" % (said, lx)); bad += 1
# S3: every id gets an include row when routing is off, disabled or light-only (include is never empty): the bare
# lane, bar a light-only run, whose rows take the lane plus the committed rest_labels (night_lane),
# and an empty include fallback still expands every id onto the bare lane (S2's contract).
pr_wf = os.path.join(os.path.dirname(os.path.abspath(sys.argv[1])), "check-linux.yml")
pr_jobs = yaml.safe_load(open(pr_wf))["jobs"] if os.path.isfile(pr_wf) else {}
for bare_case in ("disabled", "light-only", "routing-off", "empty-fallback"):
    bare_ids = [night_ids[1]] if bare_case == "light-only" else night_ids
    want_lane = night_lane if bare_case == "light-only" else (lambda i: lane)
    bare_env = dict(os.environ, CI_LINUX_RUNS_ON=json.dumps(lane),
                    CI_LINUX_ROUTING="off" if bare_case == "routing-off" else "")
    if bare_case == "empty-fallback":
        bare_rows = "[]"
    elif bare_case in ("light-only", "routing-off"):
        bare_rows = subprocess.run([sys.executable, os.path.join(ci, "linux-routing.py"), json.dumps(bare_ids)],
                                   capture_output=True, text=True, check=True, env=bare_env).stdout.strip()
    else:
        with tempfile.TemporaryDirectory() as tmp_ci:
            for fname in ("linux-routing.py", "linux-ids", "linux-capabilities"):
                src_p = os.path.join(ci, fname)
                if os.path.exists(src_p):
                    with open(src_p) as src, open(os.path.join(tmp_ci, fname), "w") as dst:
                        dst.write(src.read())
            with open(os.path.join(tmp_ci, "linux-fast.json"), "w") as dst:
                json.dump(dict(fast, enabled=False), dst)
            bare_rows = subprocess.run([sys.executable, os.path.join(tmp_ci, "linux-routing.py"), json.dumps(bare_ids)],
                                       capture_output=True, text=True, check=True, env=bare_env).stdout.strip()
    if bare_case != "empty-fallback":
        want_rows = [{"id": i, "runs_on": json.dumps(want_lane(i))} for i in bare_ids]
        if json.loads(bare_rows) != want_rows:
            print("  FAIL bare routing (%s): stdout %r, want %r" % (bare_case, bare_rows, want_rows)); bad += 1
            continue
    bare_ctx = {"github": {"event_name": "schedule", "event": {"schedule": "17 9 * * 1-6", "repository": {"private": True}}},
                "vars": {"CI_RUNS_ON": '["mac"]', "CI_RUNS_ON_FULL": '["full"]', "CI_RUNS_ON_AUTOMERGE": '["quick"]',
                         "CI_SKIP_MAIN_PUSH": "", "CI_LINUX_ELSEWHERE": "true", "CI_LINUX_TARGET": "actions",
                         "CI_LINUX_RUNS_ON": json.dumps(lane)},
                "needs": {"nightly-plan": {"result": "success", "outputs": {"ids": json.dumps(bare_ids), "routing": bare_rows}}},
                "inputs": {}}
    bare_ctx["matrix"] = matrix_of(jobs["nightly-linux"], bare_ctx)
    got_bare = [(ev(jobs["nightly-linux"]["name"], dict(bare_ctx, matrix=r)), ev(jobs["nightly-linux"]["runs-on"], dict(bare_ctx, matrix=r)))
                for r in matrix_rows(jobs["nightly-linux"], bare_ctx)]
    want_bare = [("nightly-linux (%s)" % i, want_lane(i)) for i in bare_ids]
    if got_bare != want_bare:
        print("  FAIL bare routing nightly (%s): got %s, want %s" % (bare_case, got_bare, want_bare)); bad += 1
    if "suite" in pr_jobs:
        pr_ctx = {"github": {"event_name": "pull_request", "event": {"repository": {"private": True}}},
                  "vars": dict(bare_ctx["vars"]),
                  "needs": {"trigger": {"result": "success", "outputs": {"ids": json.dumps(bare_ids), "routing": bare_rows}}},
                  "inputs": {}}
        pr_ctx["matrix"] = matrix_of(pr_jobs["suite"], pr_ctx)
        got_pr = [(ev(pr_jobs["suite"]["name"], dict(pr_ctx, matrix=r)), ev(pr_jobs["suite"]["runs-on"], dict(pr_ctx, matrix=r)))
                  for r in matrix_rows(pr_jobs["suite"], pr_ctx)]
        want_pr = [("suite (%s)" % i, want_lane(i)) for i in bare_ids]
        if got_pr != want_pr:
            print("  FAIL bare routing pr (%s): got %s, want %s" % (bare_case, got_pr, want_pr)); bad += 1
print("bad=%d" % bad)
PYJOBS
  python3 "$T/jobs.py" "$ROOT/.github/workflows/check.yml" > "$T/jobs.out" 2>&1
  grep '  FAIL' "$T/jobs.out"
  check "$(tail -1 "$T/jobs.out")" "bad=0" "every event, road and carry verdict: one live check, the carried one on the automerge lane"
  check "$(python3 -c 'import sys, yaml; j = yaml.safe_load(open(sys.argv[1]))["jobs"]; print(j["carry"]["runs-on"] == j["carried"]["runs-on"], j["check"]["needs"], any(s.get("id") == "carry" for s in j["carry"]["steps"]))' "$ROOT/.github/workflows/check.yml")" \
    "True ['carry', 'round'] True" "the carry job and its carried check share one lane, and check waits for the carry and for what a round leaves out"
  check "$(python3 -c 'import sys, yaml; j = yaml.safe_load(open(sys.argv[1]))["jobs"]; print([s.get("id") for s in j["check"]["steps"] if s.get("id") == "carry"])' "$ROOT/.github/workflows/check.yml")" \
    "[]" "the carry is no step of the Mac job any more"
else
  echo "  --   skipped: no .github/ci/share.sh or not a git checkout"
fi

echo
[ "$fails" -eq 0 ] && echo "all passed" || { echo "$fails failed"; exit 1; }
