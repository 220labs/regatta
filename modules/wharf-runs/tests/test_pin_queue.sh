#!/usr/bin/env bash
# A --pin of another host on the queue (handback-host-queue, D1-A of docs/handback-host-queue-2026-12-08.md): `dispatch
# BRANCH --pin HOST --why TEXT` with no --at, no --fallback here and a queue home here puts the entry pinned to HOST,
# with no ssh road, so a host asleep (or one this host has no ssh alias for) keeps it queued and claims it once awake;
# the put refuses a host that could never claim it (not named for the repo, writes-only) and a branch whose copy here
# holds what the run needs. Real dispatch and dispatch-queue against a scratch queue home, an ssh stand-in that fails
# as an asleep host does and records each call. Run by test_queue.sh. Every name is synthetic.
#   bash modules/wharf-runs/tests/test_pin_queue.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
unset WEEKLY_RUN REGATTA_UNATTENDED CLAUDE_UNATTENDED AUTOFINISH_CALLER_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CLAUDE_CODE_SESSION_ID CLAUDE_CONFIG_DIR XPC_SERVICE_NAME
unset $(compgen -v | grep '^DISPATCH_')
export BUILDERCOIN_PUBLISH=off
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d) || exit 2; [ -n "$T" ] && [ -d "$T" ] || exit 2
trap 'rm -rf "$T"' EXIT
. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; fixture_config "$T/config"
fails=0
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: unexpected [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); else echo "  ok   $3"; fi; }
H="$T/home"; export HOME="$H"; mkdir -p "$H/Library/LaunchAgents"
export ACCOUNTS_FILE="$T/no-accounts.json"
git init -q --bare "$T/origin.git"; git init -q -b main "$T/repo"
(cd "$T/repo" && echo x > f && git add f && git commit -qm init && git remote add origin "$T/origin.git" && git push -q origin main)
cat > "$T/launchctl" <<EOF
#!/bin/sh
echo "\$*" >> "$T/calls"
exit 0
EOF
chmod +x "$T/launchctl"
# an asleep host: ssh never answers (255), every call recorded
printf '#!/bin/sh\necho "ssh $*" >> "%s/ssh.calls"\nexit 255\n' "$T" > "$T/ssh"; chmod +x "$T/ssh"
printf '%s\n' '#!/bin/sh' '[ "$1 $2" = "--user is-system-running" ] && [ "$#" = 2 ] || exit 1' 'echo running' > "$T/systemctl"
chmod +x "$T/systemctl"; export SYSTEMD_LAUNCHCTL_SYSTEMCTL="$T/systemctl"
export DISPATCH_LAUNCHCTL="$T/launchctl" DISPATCH_DEFAULT_ON= DISPATCH_HOST=laptop DISPATCH_SSH="$T/ssh" DISPATCH_QUEUE_START_PAUSE=0
printf '#!/bin/sh\necho "$*" >> "%s/sudo.calls"\nexit 3\n' "$T" > "$T/sudo"; chmod +x "$T/sudo"; export DISPATCH_SUDO="$T/sudo"
git init -q --bare "$T/queue.git"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
# studio2 claims from the ref with no ssh alias here: its feature line names it to the fleet
echo "studio2:gpu" > "$(cfg_own wharf-runs/features)"
# each pin's --why starts with an id its host declares (main's pin-reasons: an undeclared one demotes the pin to --on)
printf 'buildbox:usb attached USB key\nbuildbox:test a test pin\nstudio2:raw the raw/ corpus\nstudio2:test a test pin\nnowhere:test a test pin\n' > "$(cfg_own wharf-runs/pin-reasons)"
QB="$B/dispatch-queue"
QGIT=(git --git-dir="$T/queue.git")
cat > "$T/qget.py" <<'PY'
import json, sys
d = json.load(sys.stdin)
print(" ".join(str(d.get(k)) for k in sys.argv[1:]))
PY
qget() { local k=$1; shift; "${QGIT[@]}" show "refs/regatta/queue:queue/$k.json" 2>/dev/null | python3 "$T/qget.py" "$@" 2>/dev/null; }
qnone() { "${QGIT[@]}" show "refs/regatta/queue:queue/$1.json" > /dev/null 2>&1 && echo there || echo none; }
# a branch on origin, with its brief (dispatch reads the newest)
mkbranch() {   # TOPIC
  local br="claude/laptop/2026-12-15-$1"
  git -C "$T/repo" checkout -q -b "$br" main
  mkdir -p "$T/repo/docs/handoff"
  printf '# %s\nTask: a test step.\nTier: worker\n' "$1" > "$T/repo/docs/handoff/2026-12-15-$1.md"
  git -C "$T/repo" add docs && git -C "$T/repo" commit -qm "brief $1" && git -C "$T/repo" push -q origin "$br"
  git -C "$T/repo" checkout -q main
  echo "$br"
}

echo "a --pin of another host, run now with a queue home here: put on the queue pinned there, no ssh"
BR=$(mkbranch p1); : > "$T/ssh.calls"
"$B/dispatch" "$BR" --repo "$T/repo" --pin buildbox --why "usb: the usb key" > "$T/out" 2>&1; rc=$?
check "$rc" "0" "the put is taken while buildbox sleeps (exit 0)"
check "$(qget repo--p1 state host pin_kind pin_why)" "queued buildbox typed usb: the usb key" "  queued, pinned to buildbox: a typed pin with its why"
check "$(wc -l < "$T/ssh.calls" | tr -d ' ')" "0" "  no ssh call: nothing reaches for the asleep host"
has "$T/out" "queued as fleet:" "  said as queued"
has "$T/out" "pinned to buildbox: only buildbox claims it" "  …by buildbox alone"
hasnt "$T/out" "no room on this Mac" "  never as a wait for room here"
has "$T/out" "the next step waits for a run to end" "  ending on the queue's closing line (the cap's waiting words)"
check "$(ls "$H"/.local/state/wharf-runs/jobs/*.step.*.plist 2>/dev/null | wc -l | tr -d ' ')" "0" "  no one-shot here"

echo "the pinned host claims it once awake; no other host may"
DISPATCH_HOST=laptop "$B/dispatch" --queue --all > "$T/out" 2>&1
has "$T/out" "pinned to buildbox" "this host reads it as not its own"
DISPATCH_HOST=buildbox "$B/dispatch" --queue --all > "$T/out" 2>&1
hasnt "$T/out" "not here: pinned" "buildbox reads it as its own"
has "$T/out" "pinned buildbox (usb: the usb key)" "  listing it, pinned there with its reason"
echo "buildbox:force" > "$(cfg_own wharf-runs/claim-floor)"
DISPATCH_HOST=buildbox "$B/dispatch" --queue --all > "$T/out" 2>&1
hasnt "$T/out" "claim-floor is force here" "  a claim floor of force there passes it, as any pin to that host (the laptop's case)"
rm -f "$(cfg_own wharf-runs/claim-floor)"

echo "a host with no ssh alias here: reached through the queue alone"
BR=$(mkbranch p2); : > "$T/ssh.calls"
"$B/dispatch" "$BR" --repo "$T/repo" --pin studio2 --why "raw: only studio2 holds raw/" > "$T/out" 2>&1; rc=$?
check "$rc:$(qget repo--p2 host pin_why)" "0:studio2 raw: only studio2 holds raw/" "queued pinned to studio2, which wharf-runs/ssh does not name"
hasnt "$T/out" "unknown host" "  never refused for its missing ssh line"

echo "a dry run: the pin judged, nothing written"
BR=$(mkbranch p3); : > "$T/ssh.calls"
"$B/dispatch" "$BR" --repo "$T/repo" --pin buildbox --why "usb: the usb key" --dry-run > "$T/out" 2>&1; rc=$?
check "$rc:$(qnone repo--p3):$(wc -l < "$T/ssh.calls" | tr -d ' ')" "0:none:0" "exit 0, no entry, no ssh"
has "$T/out" "would put $BR on the fleet queue pinned to buildbox" "  saying what the put would be"

echo "refused at the put, never queued: a host no config names, a writes-only host, work held here"
BR=$(mkbranch p4)
"$B/dispatch" "$BR" --repo "$T/repo" --pin nowhere --why "test: a test" > "$T/out" 2>&1; rc=$?
check "$rc:$(qnone repo--p4)" "2:none" "a host the config does not name: exit 2, nothing queued"
has "$T/out" "nowhere is no host this copy's config names for it" "  saying why"
has "$T/out" "the next step waits for a run to end" "  in the cap's waiting words"
"$B/dispatch" "$BR" --repo "$T/repo" --pin nowhere --why "test: a test" --dry-run > "$T/out" 2>&1; rc=$?
check "$rc:$(qnone repo--p4)" "2:none" "  its dry run says the same (exit 2), writing nothing"
has "$T/out" "nowhere is no host this copy's config names for it" "  …for the same reason"
has "$T/out" "a --pin of nowhere would be refused" "  …in its own words"
echo "buildbox:writes" > "$(cfg_own wharf-runs/queue-mode)"
"$B/dispatch" "$BR" --repo "$T/repo" --pin buildbox --why "test: a test" > "$T/out" 2>&1; rc=$?
check "$rc:$(qnone repo--p4)" "2:none" "a host this config marks writes-only: refused, nothing queued"
has "$T/out" "buildbox's queue-mode is writes: it claims nothing" "  saying why"
rm -f "$(cfg_own wharf-runs/queue-mode)"
git -C "$T/repo" worktree add -q "$T/wt-p4" "$BR"
(cd "$T/wt-p4" && echo y > g && git add g && git commit -qm "unpushed")
"$B/dispatch" "$BR" --repo "$T/repo" --pin buildbox --why "test: a test" > "$T/out" 2>&1; rc=$?
check "$rc:$(qnone repo--p4)" "2:none" "a copy here holding commits origin lacks: refused, nothing queued"
has "$T/out" "holds what its run needs" "  saying the run there would start without them"
git -C "$T/repo" worktree remove --force "$T/wt-p4"

echo "the one-shot road stays where the caller asked for it"
BR=$(mkbranch p5); : > "$T/ssh.calls"
EP=$(( $(date +%s) + 7200 ))
"$B/dispatch" "$BR" --repo "$T/repo" --pin studio2 --why "test: a test" --at "@$EP" > "$T/out" 2>&1; rc=$?
check "$rc:$(qnone repo--p5)" "2:none" "--at with a host no ssh line names: refused as before (a one-shot there needs the road)"
has "$T/out" "unknown host studio2" "  the ssh key's words"
# through the projects folder's link to the repo: a peer's road needs a repo under it
mkdir -p "$H/projects"; ln -s "$T/repo" "$H/projects/repo"
"$B/dispatch" "$BR" --repo "$H/projects/repo" --pin buildbox --why "test: a test" --fallback here --dry-run > "$T/out" 2>&1
check "$(qnone repo--p5)" "none" "--fallback here: the peer's road, probed over ssh, never the queue"
has "$T/ssh.calls" "buildbox-ssh" "  ssh tried"
git -C "$T/repo" branch -q feature/p8 main && git -C "$T/repo" push -q origin feature/p8
: > "$T/ssh.calls"
"$B/dispatch" feature/p8 --repo "$H/projects/repo" --pin buildbox --why "test: a test" --dry-run > "$T/out" 2>&1
hasnt "$T/out" "would put" "a branch the queue never takes (no claude/* one): the peer's road, never the queue's dry run"
has "$T/ssh.calls" "buildbox-ssh" "  ssh tried, as before the queue road"

echo "--wait rides a queue pin as a run here (a put through this Mac's queue)"
BR=$(mkbranch p7)
"$B/dispatch" "$BR" --repo "$T/repo" --pin buildbox --why "test: a test" --wait "the reviewers" > "$T/out" 2>&1; rc=$?
check "$rc:$(qget repo--p7 host waiter)" "0:buildbox the reviewers" "queued pinned to buildbox, its waiter kept"

echo "an undeclared reason: demoted to --on, never put pinned on the queue"
BR=$(mkbranch p9); : > "$T/ssh.calls"
"$B/dispatch" "$BR" --repo "$T/repo" --pin buildbox --why "no declared id" > "$T/out" 2>&1
has "$T/out" "demoted to --on buildbox" "said as demoted"
check "$(qget repo--p9 pin_kind)" "" "  no typed pin on the queue"

echo "with no queue home here: the one-shot road there, as before"
mv "$(cfg_own wharf-runs/queue-repo)" "$T/queue-repo.off"
BR=$(mkbranch p6); : > "$T/ssh.calls"
"$B/dispatch" "$BR" --repo "$T/repo" --pin studio2 --why "test: a test" > "$T/out" 2>&1; rc=$?
check "$rc" "2" "a host with no ssh line and no queue home: refused"
has "$T/out" "unknown host studio2" "  by the ssh key, as before"
mv "$T/queue-repo.off" "$(cfg_own wharf-runs/queue-repo)"

[ "$fails" = 0 ] && echo "all passed" || { echo "$fails failed"; exit 1; }
