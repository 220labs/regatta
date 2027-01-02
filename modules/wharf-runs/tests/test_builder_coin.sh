#!/usr/bin/env bash
# Tests for the builder rotation (bin/buildercoin.py; dispatch's header; S6 of docs/self-tuning-2026-10-26.md):
# a specced or plain-Opus brief's run draws its builder once where it is enqueued or scheduled, every road carries the draw
# (the one-shot's plist, the peer's ssh line, the queue's entry), and the fire path runs it, records it and
# writes its row. Scratch HOME, a scratch origin and queue home, stand-ins for launchctl, claude and ssh; no
# launchd job, session or network is touched. Every name is synthetic. Portable: it runs on Linux too.
#   bash modules/wharf-runs/tests/test_builder_coin.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
unset WEEKLY_RUN REGATTA_UNATTENDED CLAUDE_UNATTENDED AUTOFINISH_CALLER_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CLAUDE_CODE_SESSION_ID CLAUDE_CONFIG_DIR
unset $(compgen -v | grep '^DISPATCH_')   # every DISPATCH_* a run carries (AGENTS.md: a fixed list goes stale)
# a row's own put onto the hosts ref (buildercoin's publish) is detached: never one left running past a case; the
# hosts ref's cases put by hand
export BUILDERCOIN_PUBLISH=off
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d /tmp/wr-coin.XXXXXX 2>/dev/null || mktemp -d) && [ -n "$T" ] || { echo "FAIL: no scratch dir"; exit 1; }
trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; fixture_config "$T/config"
printf 'laptop:local host-local fixture key\n' > "$(cfg_own wharf-runs/pin-reasons)"
fails=0
has()   { broke has "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); fi; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; if [ ! -f "$1" ]; then echo "  FAIL $3: no file $1 to read"; fails=$((fails+1)); elif grep -qF -- "$2" "$1"; then echo "  FAIL $3: unexpected [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); else echo "  ok   $3"; fi; }
export PYTHONUSERBASE="${PYTHONUSERBASE:-$(python3 -m site --user-base)}"
export HOME="$T/home"; H="$HOME"; HL="$H/Library"; LA="$HL/LaunchAgents"; JD="$HOME"/.local/state/wharf-runs/jobs; mkdir -p "$LA"   # H: one spelling of the scratch home
# a recursive delete under HOME goes through rm_own: only under this suite's own $T (the core's check, home_rm)
export ACCOUNTS_FILE="$T/no-accounts.json"
# a moved HOME drops the global git identity (AGENTS.md: a suite that moves HOME and commits)
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$T/gitconfig"; export GIT_CONFIG_GLOBAL="$T/gitconfig"
ROWS="$HL/Logs/claude-weekly/builder-rotation.jsonl"; RUNS="$HL/Logs/claude-weekly/run-seed-runs"
KEY="$(cfg_own wharf-runs/builder-rotation)"
# the old roads (the coin's Opus fallback, the 30-minute re-draw, the pre-flight fallback) run under the owner's override;
# the cases that drop it below prove the default, where the draw stands (buildercoin's OVERRIDE_KEY)
OVR="$(cfg_own wharf-runs/draw-override)"; mkdir -p "${OVR%/*}"; echo claude > "$OVR"
UNTIL=$(python3 -c 'import datetime; print(datetime.date.today() + datetime.timedelta(days=20))')
PAST=$(python3 -c 'import datetime; print(datetime.date.today() - datetime.timedelta(days=1))')
# fixture row timestamps are yesterday's, not a fixed day: buildercoin.shippable() drops rows older than SHIP_DAYS (30), so a fixed date ages out
# a fire time a few days out, in launchd's "YYYY-MM-DD HH:MM" (portable: no BSD date -v)
FUT=$(python3 -c 'import datetime; print(datetime.date.today() + datetime.timedelta(days=3))')
# the registry: the repo in an open scope (the fence's one passing case), a confidential one, and a torn file
export CLAUDE_REPOS_JSON="$T/repos.json"
echo '{"repos": {}, "scopes": {"open": {"repos": ["*"]}}}' > "$T/open.json"
# the opted-out shape: a confidential scope that opts out of the coins (scope-rotation, 2026-11-04)
echo '{"repos": {}, "scopes": {"open": {"repos": ["*"]}, "vault": {"repos": ["*"], "confidential": true, "rotation": false}}}' > "$T/conf.json"
# the drawing shape: a confidential scope with no rotation key, which draws and writes its row
echo '{"repos": {}, "scopes": {"open": {"repos": ["*"]}, "ap": {"repos": ["repo", "*/repo"], "confidential": true}}}' > "$T/ap.json"
# a rotation that does not read: fenced, as a narrowing key that does not read narrows to nothing
echo '{"repos": {}, "scopes": {"ap": {"repos": ["repo", "*/repo"], "confidential": true, "rotation": "no"}}}' > "$T/odd.json"
echo '{"repos": {}, "scopes": {"open": ' > "$T/torn.json"
cp "$T/open.json" "$T/repos.json"

# the repo under the projects folder (the peer road names it there), seeded branches on a bare origin
R="$H/projects/repo"; mkdir -p "$H/projects"
git init -q --bare "$T/origin.git"
git init -q -b main "$R"; git -C "$R" remote add origin "$T/origin.git"
(cd "$R" && echo x > f && git add f && git commit -qm init)
seed() {   # TOPIC TIER-LINE: a seeded branch whose brief has that Tier: line, on origin and here
  local br="claude/laptop/2026-11-02-$1" blob tree
  blob=$(printf '# %s\nTask: build it\n%s\n' "$1" "$2" | git -C "$R" hash-object -w --stdin)
  GIT_INDEX_FILE="$T/seed.idx" git -C "$R" read-tree main
  GIT_INDEX_FILE="$T/seed.idx" git -C "$R" update-index --add --cacheinfo "100644,$blob,docs/handoff/2026-11-02-$1.md"
  tree=$(GIT_INDEX_FILE="$T/seed.idx" git -C "$R" write-tree); rm -f "$T/seed.idx"
  git -C "$R" update-ref "refs/heads/$br" "$(git -C "$R" commit-tree "$tree" -p main -m "seed: $1")"
  git --git-dir="$R/.git" send-pack "$T/origin.git" "$br:refs/heads/$br" >/dev/null 2>&1
}
seed worker "Tier: worker"
seed sonnet "Tier: Sonnet 5.5 high"
seed block "tier: worker"
seed sr "Tier: Opus 5.5 high (sr-worker; not Sonnet)"
seed prin "Tier: principal-worker"
seed prin-arch "Tier: principal-architect"
seed bullet-sr "- Tier: sr-worker"
seed bullet-worker "- Tier: worker"
seed bullet-prin "- Tier: principal-worker"
seed bullet-prin-arch "- Tier: principal-architect"
seed plain "Tier: Opus 5.5 high, per the rules' tier table"
seed xhigh "Tier: Opus 5.5 xhigh"
printf -- '# Test repository\n' > "$R/AGENTS.md"   # an ordinary contract, untracked on main

cat > "$T/launchctl" <<EOF
#!/bin/sh
echo "\$*" >> "$T/calls"
exit 0
EOF
cat > "$T/claude" <<EOF
#!/bin/sh
env >> "$T/env.calls"; echo "claude \$*" >> "$T/claude.calls"; echo ok
EOF
cat > "$T/ssh" <<EOF
#!/bin/sh
echo "ssh \$*" >> "$T/ssh.calls"
exit 0
EOF
chmod +x "$T/launchctl" "$T/claude" "$T/ssh"
export DISPATCH_LAUNCHCTL="$T/launchctl" DISPATCH_CLAUDE="$T/claude" DISPATCH_SSH="$T/ssh" DISPATCH_DEFAULT_ON= DISPATCH_HOST=laptop
pl() { ls "$JD"/org.example.claude.dispatch.repo."$1".[0-9]*.plist 2>/dev/null | head -1; }
armof() { sed -n 's/.*<key>DISPATCH_ARM<\/key><string>\([^<]*\)<\/string>.*/\1/p' "$1" 2>/dev/null; }
clean() { rm_own "$LA"/*.plist "$JD"/*.plist "$T"/*.calls "$ROWS" "$RUNS" 2>/dev/null; return 0; }
sched() {   # TOPIC [env…] [-- flags…]: a one-shot of the topic's branch; prints the plist's DISPATCH_ARM
  local t=$1; shift; local e=() f=()
  while [ $# -gt 0 ] && [ "$1" != -- ]; do e+=("$1"); shift; done
  [ "${1:-}" = -- ] && shift; f=("$@")
  rm_own "$JD"/org.example.claude.dispatch.repo."$t".*.plist 2>/dev/null
  env ${e[@]+"${e[@]}"} "$B/dispatch" "claude/laptop/2026-11-02-$t" --repo "$R" --at "$FUT 04:10" ${f[@]+"${f[@]}"} > "$T/out" 2>&1
  armof "$(pl "$t")"
}
# a fire as launchd would start the one-shot: its label, its plist's DISPATCH_ARM, the branch from origin
fire() {   # TOPIC WORD [flags…]
  local t=$1 w=$2; shift 2
  : > "$T/claude.calls"
  env DISPATCH_LOG="$H/fire-$t.log" DISPATCH_LABEL="org.example.claude.dispatch.repo.$t.000000000000" ${w:+DISPATCH_ARM=$w} \
    "$B/dispatch" "claude/laptop/2026-11-02-$t" --repo "$R" --headless "$@" > "$T/fire.out" 2>&1
}
recof() { python3 -c 'import glob, json, sys
for p in sorted(glob.glob(sys.argv[1] + "/*." + sys.argv[2] + ".*.json")):
    d = json.load(open(p))
print(json.dumps(d.get("arm"), sort_keys=True), d.get("arm_source"), d.get("model"), d.get("effort"))' "$RUNS" "$1" 2>/dev/null; }
rowsof() { python3 -c 'import json, sys
rows = [json.loads(l) for l in open(sys.argv[1])]
print(len(rows), *[(r["topic"], r["arm"], r["coin"], r["forced"], r["model"], r["effort"], bool(r["session"])) + ((r["brief_class"],) if r.get("brief_class") != "specced" else ()) for r in rows])' "$ROWS" 2>/dev/null || echo 0; }

echo "the key: absent, past or garbled is today's dispatch, said nothing when absent"
clean; rm -f "$KEY"
check "$(sched worker)" "" "no key: the one-shot carries no arm"
check "$(grep -c 'builder rotation' "$T/out")" "0" "  and says nothing"
echo "until $PAST" > "$KEY"
check "$(sched worker)" "" "a passed day: no arm"
has "$T/out" "builder rotation off: it ended $PAST" "  said, the key being there"
echo "until next week" > "$KEY"
check "$(sched worker)" "" "a line that does not parse: no arm"
has "$T/out" "not \`until YYYY-MM-DD\`" "  said"
printf 'until\n%s\n' "$UNTIL" > "$KEY"   # bootstrap.sh's one word per line reads as the line
check "$(sched worker DISPATCH_COIN=1)" "sonnet-high:1:$UNTIL:1" "the key on (split one word per line): a specced brief draws"

echo "what reads as specced (blueprintlib.brief_specced)"
r=""; for line in "Tier: worker" "Tier: Sonnet 5.5 high" "Tier: claude-sonnet-5-5 high" "tier: worker" "Tier: sr-worker (Sonnet)" "Tier: principal-worker" "Tier: architect" "Tier: Opus 5.5 high" "Task: no tier" "Tier: Opus 5.5 high (not Sonnet)" "Tier: Haiku, Sonnet if it fails" "Tier: Opus 5.5 high (worker)"; do
  printf '%s\n' "$line" | python3 "$B/buildercoin.py" specced; r="$r$?"
done
check "$r" "000011111111" "worker, Sonnet and its full id are specced; sr-worker, a principal tier, another tier, Opus, none, Sonnet beside another model, or worker beside Opus are not"
echo "what the coin draws for (blueprintlib.brief_rotates)"
r=""; for line in "Tier: worker" "Tier: Sonnet 5.5 high" "Tier: Opus 5.5 high" "Tier: Opus 5.5 \`high\`, per the rules' tier table" "Tier: claude-opus-5-5" "Tier: Opus 5.5 xhigh" "Tier: Opus 5.5 medium" "Tier: Opus 5.5 high (not Sonnet)" "Tier: sr-worker (Opus high)" "Tier: Opus 5.5 high, principal" "Tier: Opus 5.5 high (worker)" "Task: no tier" \
    "**Tier:** Opus 5.5 high, per rule engineering" "Tier: Opus 5.5 high, per the rules’ tier table" "tier: opus high" "Tier: Opus 5.5 x-high" \
    "Tier: Opus 5.5 high (hooks are gates; judgement is the work)" "Tier: Opus 5.5 high, per the rules' tier table (sr-worker: Ring 0)" \
    "Tier: Opus 5.5 high (extra notes)" "Tier: Gemini or Opus" "Tier: principal-worker" "Tier: principal-architect"; do
  r="$r$(printf '%s\n' "$line" | python3 "$B/buildercoin.py" rotates || echo -)."
done
check "$r" "gpt-mid.gpt-mid.gpt-big.gpt-big.gpt-big.gpt-big.gpt-big.gpt-big.gpt-big.-.gpt-mid.-.gpt-big.gpt-big.gpt-big.gpt-big.gpt-big.gpt-big.gpt-big.gpt-big.principal-worker.-." \
  "the size class (the odds read, 2026-11-14; principal-worker, 2026-12-05): worker/Sonnet is mid, sr-worker/Opus big, principal-worker its own class; principal-architect, an unclear principal line, another tier word or no Tier line draws nothing"
check "$(python3 "$B/buildercoin.py" odds --size gpt-big)" "opus-high=3,sonnet-high=0,argon-high=0,gpt-big=1,gpt-mid=1,carbon-high=1,neon-high=2,hydrogen-high=0,hydrogen-xhigh=0,opus-xhigh=1,neon-xhigh=1" "empty config: gpt-big prints the 2026-12-05 defaults"
check "$(python3 "$B/buildercoin.py" odds --size gpt-mid)" "opus-high=1,sonnet-high=2,argon-high=0,gpt-big=1,gpt-mid=2,carbon-high=0,neon-high=1,hydrogen-high=1,hydrogen-xhigh=1,opus-xhigh=0,neon-xhigh=0" "empty config: gpt-mid prints the 2026-12-05 defaults"
check "$(python3 "$B/buildercoin.py" odds --size principal-worker)" "opus-high=0,sonnet-high=0,argon-high=0,gpt-big=0,gpt-mid=0,carbon-high=0,neon-high=0,hydrogen-high=0,hydrogen-xhigh=0,opus-xhigh=1,neon-xhigh=1" "empty config: principal-worker prints 1:1 opus-xhigh and neon-xhigh"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import buildercoin as c
w = c.read_odds()[0]; print(w, [sum(c.coin_of(r, w) == k for r in range(sum(w))) for k in range(11)])' "$B")" "(1, 1, 0, 1, 1, 1, 1, 1, 1, 1, 1) [1, 1, 0, 1, 1, 1, 1, 1, 1, 1, 1]" \
  "the coin: no builder-odds reads the default (the owner, 2026-11-20: one odds on every host; Hydrogen in Argon's place, google-models D1-B, 2026-11-22; Neon 1 and Hydrogen xhigh appended at 1, 2026-11-23; Opus xhigh appended at 1, 2026-11-24), and of 10 rolls each arm but Argon draws once (Neon xhigh appended at 1, 2026-12-05)"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import buildercoin as c
w = c.sized_weights(c.read_odds()[0], "gpt-mid"); print(w, sorted({c.coin_of(r, w) for r in range(sum(w))}))' "$B")" "(1, 2, 0, 1, 2, 0, 1, 1, 1, 0, 0) [0, 1, 3, 4, 6, 7, 8]" \
  "  and no live value: a worker (gpt-mid) brief's draw lands on neon-high (coin 6) and hydrogen-high (coin 7), and hydrogen-xhigh (coin 8), never argon-high, opus-xhigh or neon-xhigh"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import buildercoin as c
w = c.sized_weights(c.read_odds()[0], "gpt-big"); print(w, sorted({c.coin_of(r, w) for r in range(sum(w))}))' "$B")" "(3, 0, 0, 1, 1, 1, 2, 0, 0, 1, 1) [0, 3, 4, 5, 6, 9, 10]" \
  "  an sr-worker (gpt-big) draws Neon High 2 and Neon xhigh 1, never Hydrogen (the owner, 2026-12-05)"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import buildercoin as c
print(c.road_weights((1, 2, 0, 1, 1, 2), True), c.road_weights((1, 2, 0, 1, 1, 2)))' "$B")|$(DISPATCH_COIN_ROADS=antigravity python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import buildercoin as c
print(c.road_weights((1, 2, 2, 1, 1, 2), True), c.road_weights((1, 2, 2, 1, 1, 2)))' "$B")" "(1, 2, 0, 1, 1, 2) (1, 2, 0, 1, 1, 2)|(1, 2, 2, 1, 1, 2) (1, 2, 2, 1, 1, 2)" \
  "  rolled: both vendor roads carry their weights at draw and fire"
# a claude-code block's tier: worker key over a Tier: line that is not specced: dispatch reads the line, so wharf check warns
cat > "$T/bp.md" <<'MD'
---
ship: "bpx"
repo: "repo"
created: 2026-11-02
blocks:
  - id: "bpx"
    depends_on: []
    provider: claude-code
    tier: worker
---
## bpx
Task: build it
Tier: TIERLINE
Why: a case
Start here: here
Done means: done
Not this: that
MD
cat > "$T/bp.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1]); import blueprintlib as b
src = open(sys.argv[2]).read()
for line in ("Opus 5.5 high", "worker (Sonnet 5.5 high)"):
    try:
        print(len([w for w in b.load(sys.argv[2], text=src.replace("TIERLINE", line))["warnings"] if "tier: worker" in w]))
    except b.BlueprintError as e:
        print("ERR", e.problems)
PY
check "$(python3 "$T/bp.py" "$B" "$T/bp.md" 2>&1 | tr '\n' ' ')" "1 0 " "a claude-code block's tier: worker over an Opus Tier: line warns; over a worker line it does not"
# a tier: sr-worker key over a mid line would put a pinned tier on Sonnet: a problem; over a big line, nothing
sed 's/tier: worker/tier: sr-worker/; s/TIERLINE/Opus 5.5 high (worker)/' "$T/bp.md" > "$T/bp2.md"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import blueprintlib as b
try: b.load(sys.argv[2]); print("loaded")
except b.BlueprintError as e: print(len([p for p in e.problems if "tier: sr-worker" in p and "Sonnet" in p]))' "$B" "$T/bp2.md" 2>&1)" "1" "a claude-code block's tier: sr-worker over a Tier: line that reads mid is refused (the coin would draw Sonnet for a pinned tier)"
cat > "$T/bp2.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1]); import blueprintlib as b
src = open(sys.argv[2]).read().replace("tier: worker", "tier: sr-worker").replace("TIERLINE", "Opus 5.5 high")
print([w for w in b.load(sys.argv[2], text=src)["warnings"] if "tier:" in w])
PY
check "$(python3 "$T/bp2.py" "$B" "$T/bp.md" 2>&1)" "[]" "a tier: sr-worker key over a plain-Opus Tier: line loads clean: both read big (sized-odds)"
sed 's/tier: worker/tier: architect/; s/TIERLINE/Opus 5.5 high (design)/' "$T/bp.md" > "$T/bp3.md"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import blueprintlib as b
try: b.load(sys.argv[2]); print("loaded")
except b.BlueprintError as e: print(len([p for p in e.problems if "tier: architect" in p]))' "$B" "$T/bp3.md" 2>&1)" "1" "a tier: architect key over an Opus line the coin reads big is refused"

# google-models D1-B moved Argon's default draw to Hydrogen, in builder-odds and in a worker brief's size weights. The cases
# below that test an Argon road write the earlier default's Argon weights as live values (the suite's own config dir), so
# they keep drawing Argon; a case of the default itself removes the live value it reads first and asserts the new one.
argon_size() { echo "opus-high=1,sonnet-high=2,argon-high=1,gpt-big=1,gpt-mid=2,carbon-high=0,neon-high=0,hydrogen-high=0" > "$(cfg_own wharf-runs/builder-odds-worker)"; }
argon_odds() { echo "opus-high=1,sonnet-high=1,argon-high=1,gpt-big=1,gpt-mid=1,carbon-high=1,neon-high=0,hydrogen-high=0" > "$(cfg_own wharf-runs/builder-odds)"; argon_size; }

echo "the draw, on the one-shot road"
echo "until $UNTIL" > "$KEY"
check "$(sched worker DISPATCH_COIN=1)" "sonnet-high:1:$UNTIL:1" "Tier: worker, a forced coin of 1: Sonnet, forced"
has "$T/out" "builder rotation on until $UNTIL; odds opus-high=1,sonnet-high=1,argon-high=0,gpt-big=1,gpt-mid=1,carbon-high=1,neon-high=1,hydrogen-high=1,hydrogen-xhigh=1,opus-xhigh=1,neon-xhigh=1, gpt-mid draws 1:2:0:1:2:0:1:1:1:0:0; coin 1: sonnet-high (forced)" "  the caller is told, the size's odds too"
argon_odds   # from here Argon draws, until a case says otherwise
check "$(sched plain DISPATCH_COIN=0)" "opus-high:0:$UNTIL:1" "a plain-Opus brief, a forced coin of 0: Opus"
check "$(sched worker DISPATCH_COIN=0)" "opus-high:0:$UNTIL:1" "  a worker brief draws Opus too, forced (the owner, 2026-11-16)"
check "$(sched sonnet DISPATCH_COIN=1)" "sonnet-high:1:$UNTIL:1" "Tier: Sonnet …: specced"
check "$(sched block DISPATCH_COIN=1)" "sonnet-high:1:$UNTIL:1" "a lower-case tier: worker line (a blueprint block's key carried into its brief): specced"
check "$(sched worker)" "$(armof "$(pl worker)")" "an unforced draw is carried as drawn"
case "$(armof "$(pl worker)")" in opus-high:0:$UNTIL:0|sonnet-high:1:$UNTIL:0|opus-high:[2345]:$UNTIL:0) r=ok;; *) r="$(armof "$(pl worker)")";; esac
check "$r" "ok" "  an unforced word: any weighted arm, coin and arm agreeing (vendor coins as Opus fallback with no queue home), not forced"
for flag in --model --effort; do
  value=opus; [ "$flag" = --effort ] && value=high
  "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" "$flag" "$value" --dry-run > "$T/out" 2>&1
  check "$?" 2 "$flag without --model-why is refused before a run is scheduled"
  has "$T/out" '--model-why TEXT' 'the refusal names the reason flag'
done
"$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --account acct-x --dry-run > "$T/out" 2>&1
check "$?" 2 'a named login without --account-why is refused'
# a confidential repo's own scope login is that scope's rule: clock's scheduled passes name it with no reason flag
echo '{"repos": {}, "scopes": {"open": {"repos": ["*"]}, "ap": {"repos": ["repo", "*/repo"], "confidential": true, "login": "acct-x"}}}' > "$T/aplogin.json"
sched worker CLAUDE_REPOS_JSON="$T/aplogin.json" -- --account acct-x > /dev/null
hasnt "$T/out" 'pass --account-why' "a confidential repo's own scope login needs no typed reason (clock's passes predate the flag)…"
has "$(pl worker)" '<string>--account-why</string><string>confidential scope: its pass runs on the scope' '  …and its job carries the machine reason'
CLAUDE_REPOS_JSON="$T/aplogin.json" "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --account acct-y --dry-run > "$T/out" 2>&1
check "$?" 2 '  another login on that repo still needs its reason'
has "$T/out" 'pass --account-why TEXT' '    …said'
echo '{"repos": {}, "scopes": {"open": ' > "$T/aplogin.json"
CLAUDE_REPOS_JSON="$T/aplogin.json" "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --account acct-x --dry-run > "$T/out" 2>&1
check "$?" 2 '  a torn registry proves no scope: the login is refused as any other'
rm_own "$JD"/org.example.claude.dispatch.repo.worker.*.plist 2>/dev/null
"$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --model opus --model-why '   ' --dry-run > "$T/out" 2>&1
check "$?" 2 'a blank model reason is refused'
LONGWHY=$(python3 -c 'print("—" * 700, end="")')   # 700 characters, 2100 bytes
LC_ALL=C LANG=C "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --model opus --model-why "$LONGWHY" --dry-run > "$T/out" 2>&1
check "$?" 0 'a reason is counted in characters under a C locale, as the queue counts it (700, never its 2100 bytes)'
LONGWHY=$(python3 -c 'print("—" * 2001, end="")')
LC_ALL=C LANG=C "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --model opus --model-why "$LONGWHY" --dry-run > "$T/out" 2>&1
check "$?" 2 '  …and 2001 characters are refused'
check "$(sched worker DISPATCH_COIN=1 -- --model-why "test: deliberate builder pin" --model claude-opus-5-5)" "" "a typed --model draws nothing"
has "$(pl worker)" '<string>--model-why</string><string>test: deliberate builder pin</string>' 'the scheduled job carries the model reason'
WHY='reproduce <a> & compare'
check "$(sched worker DISPATCH_COIN=1 -- --model-why "$WHY" --model claude-opus-5-5)" '' 'a model pin with XML characters still draws nothing'
check "$(python3 -c 'import plistlib,sys; a=plistlib.load(open(sys.argv[1],"rb"))["ProgramArguments"]; print(a[a.index("--model-why")+1])' "$(pl worker)")" "$WHY" 'the scheduled job decodes the exact reason'
check "$(sched worker DISPATCH_COIN=1 -- --model-why "test: deliberate builder pin" --effort medium)" "" "a typed --effort draws nothing"
check "$(sched sr DISPATCH_COIN=0)" "opus-high:0:$UNTIL:1" "sr-worker draws (Sonnet on its line or not), Opus forced"
case "$(sched sr DISPATCH_COIN=1)" in sonnet-high:*) r=sonnet;; "") r=none;; *) r=ok;; esac
check "$r" "ok" "  never Sonnet, the other size's Claude arm, even forced"
check "$(sched prin-arch DISPATCH_COIN=1)" "" "principal-architect draws nothing"
check "$(sched prin DISPATCH_COIN=9)" "opus-xhigh:9:$UNTIL:1" "principal-worker draws on its own 1:1 class (opus-xhigh forced)"
check "$(sched plain DISPATCH_COIN=3 | cut -d: -f2)" "3" "a plain-Opus brief (the rules' default written out) draws, GPT big's coin forced"
check "$(sched xhigh DISPATCH_COIN=0)" "opus-high:0:$UNTIL:1" "an Opus line at another effort draws too (the size class reads it big)"
cp "$T/conf.json" "$T/repos.json"
check "$(sched worker DISPATCH_COIN=1)" "" "a confidential scope with rotation: false draws nothing (the opted-out shape)"
has "$T/out" "builder rotation fenced: scope vault does not rotate (rotation: false)" "  said"
echo '{"repos": {}, "scopes": {"open": {"repos": ["*"]}, "vault": {"repos": ["*"], "rotation": false}}}' > "$T/repos.json"
check "$(sched worker DISPATCH_COIN=1)" "" "  a repo in two scopes, the second rotation: false: fenced, not only the first scope judged"
cp "$T/odd.json" "$T/repos.json"
check "$(sched worker DISPATCH_COIN=1)" "" "a rotation that is no bool draws nothing"
has "$T/out" "builder rotation fenced: scope ap's rotation is 'no', not true or false" "  said"
cp "$T/ap.json" "$T/repos.json"
check "$(sched worker DISPATCH_COIN=1)" "sonnet-high:1:$UNTIL:1" "a confidential scope with no rotation key draws (the drawing shape)"
# the Argon design's G3 wall: a confidential scope's build never goes to another vendor, a road or none
check "$(sched worker DISPATCH_COIN=2 DISPATCH_COIN_ROADS=antigravity)" "opus-high:2:$UNTIL:1" \
  "  a confidential scope's forced vendor coin falls back to Opus, a road there or not"
has "$T/out" "a confidential scope never runs on antigravity" "  said"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import buildercoin as c
c.ROADS = ("claude", "antigravity")
c.read_odds = lambda: ((1, 2, 2, 1, 1, 2), "odds")
sys.exit(c.main(["arm", sys.argv[2], "--repo", sys.argv[3]]))' "$B" "argon-high:2:$UNTIL:0" "$R" | cut -d' ' -f1-3)" \
  "opus high opus-high:2:$UNTIL:0" "  at fire, a vendor word in a confidential scope runs as its Opus fallback, a road here or not"
cp "$T/torn.json" "$T/repos.json"
check "$(sched worker DISPATCH_COIN=1)" "" "a torn registry draws nothing"
echo '{"repos": {}, "scopes": {"other": {"repos": ["elsewhere"]}}}' > "$T/repos.json"
check "$(sched worker DISPATCH_COIN=1)" "" "a repo in no scope draws nothing"
cp "$T/open.json" "$T/repos.json"
DISPATCH_ARM=bogus "$B/dispatch" claude/laptop/2026-11-02-prin-arch --repo "$R" --at "$FUT 04:20" > "$T/out" 2>&1
check "$(armof "$(pl prin-arch)")" "" "a carried word that does not read is no arm"

echo "the fire path: the arm runs, the record keeps it, one row"
clean
fire worker "sonnet-high:1:$UNTIL:0"
has "$T/claude.calls" "--model sonnet --effort high --permission-mode auto" "the Sonnet arm fires at its full id, high"
has "$H/fire-worker.log" "== builder coin: sonnet-high:1:$UNTIL:0 — sonnet high" "  the log names the arm"
check "$(recof worker)" "{\"agent\": \"claude\", \"coin\": 1, \"effort\": \"high\", \"forced\": false, \"model\": \"sonnet\", \"name\": \"sonnet-high\", \"until\": \"$UNTIL\"} coin sonnet high" \
  "  the record's arm, arm_source coin, its model and effort"
check "$(rowsof)" "1 ('worker', 'sonnet-high', 1, False, 'sonnet', 'high', True, 'gpt-mid')" "  one row, by session, its brief's size class"
check "$(grep -c '^DISPATCH_ARM=' "$T/env.calls")" "0" "  the session never sees DISPATCH_ARM (its own --next draws afresh)"
clean
fire plain "opus-high:0:$UNTIL:1"
has "$T/claude.calls" "--model opus --effort high --permission-mode auto" "the Opus arm fires by its alias, high"
check "$(recof plain | awk '{print $(NF-2)}')" "pinned" "  a forced coin's record says pinned"
check "$(rowsof)" "1 ('plain', 'opus-high', 0, True, 'opus', 'high', True, 'gpt-big')" "  its row says forced"
clean
fire worker "opus-high:0:$UNTIL:0"
hasnt "$H/fire-worker.log" "does not take" "an Opus word on a worker brief fires: a worker draws Opus too (the owner, 2026-11-16)"
has "$T/claude.calls" "--model opus --effort high" "  on Opus"
check "$(rowsof | cut -d' ' -f1)" "1" "  one row"
clean
fire worker "sonnet-high:1:$UNTIL:0" --model claude-opus-5-5
has "$T/claude.calls" "--model claude-opus-5-5 --effort high" "a --model given at fire time wins"
has "$H/fire-worker.log" "dropped — a --model or --effort was given" "  the arm is dropped, said"
check "$(rowsof)" "0" "  and no row"
clean
fire sr "sonnet-high:1:$UNTIL:0"
has "$T/claude.calls" "--model opus --effort high" "a brief no longer specced at fire time: today's builder"
has "$H/fire-sr.log" "dropped — the brief as it fires is gpt-big, which sonnet-high does not take" "  said: a sr-worker never builds on Sonnet"
check "$(rowsof)" "0" "  no row"
# opus-xhigh (the owner, 2026-11-24): an sr-worker word fires Claude at Opus 5.5 xhigh, as a principal tier runs, never a
# vendor road, and its record and row name opus-xhigh, never opus-high. The odds as no live value gives them (the default
# weighs it 1; argon_odds' live line, written before it, weighs it 0), and SIZE_ODDS (argon_size's live worker line,
# written before it, weighs it 0 too: the worker case below must be SIZE_ODDS' own 0)
mv "$(cfg_own wharf-runs/builder-odds)" "$T/odds.keep"; mv "$(cfg_own wharf-runs/builder-odds-worker)" "$T/worker.keep"
clean; : > "$H/fire-sr.log"; : > "$H/fire-worker.log"
fire sr "opus-xhigh:9:$UNTIL:0"
has "$T/claude.calls" "--model opus --effort xhigh --permission-mode auto" "the Opus xhigh arm fires Claude by its alias, xhigh"
hasnt "$H/fire-sr.log" "dropped" "  an sr-worker brief keeps it"
has "$H/fire-sr.log" "== builder coin: opus-xhigh:9:$UNTIL:0 — opus xhigh" "  the log names the arm"
check "$(recof sr)" "{\"agent\": \"claude\", \"coin\": 9, \"effort\": \"xhigh\", \"forced\": false, \"model\": \"opus\", \"name\": \"opus-xhigh\", \"until\": \"$UNTIL\"} coin opus xhigh" \
  "  the record's arm is opus-xhigh, Claude, coin 9, at xhigh"
check "$(rowsof)" "1 ('sr', 'opus-xhigh', 9, False, 'opus', 'xhigh', True, 'gpt-big')" "  one row, recorded as opus-xhigh (never opus-high)"
clean; : > "$H/fire-worker.log"
fire worker "opus-xhigh:9:$UNTIL:0"
has "$H/fire-worker.log" "dropped — the brief as it fires is gpt-mid, which opus-xhigh does not take" "a worker brief never builds on Opus xhigh: its word is dropped at fire, said"
hasnt "$T/claude.calls" "--effort xhigh" "  and today's builder runs, not at xhigh"
check "$(rowsof)" "0" "  no row"
mv "$T/odds.keep" "$(cfg_own wharf-runs/builder-odds)"; mv "$T/worker.keep" "$(cfg_own wharf-runs/builder-odds-worker)"
clean
cp "$T/conf.json" "$T/repos.json"
fire worker "sonnet-high:1:$UNTIL:0"
check "$(rowsof)" "0" "a repo fenced at fire time (rotation: false): no row"
has "$H/fire-worker.log" "dropped — fenced: scope vault does not rotate (rotation: false)" "  the arm is dropped, said in the log"
clean
fire worker "gpt-big:3:$UNTIL:0"
check "$?" "0" "a GPT arm fenced since the draw: today's builder runs"
has "$T/claude.calls" "--model opus --effort high" "  the cancelled arm falls back to Opus"
has "$H/fire-worker.log" "the vendor arm was disabled before fire — fallback to Opus before any vendor turn" "  skips vendor pre-flight after cancelling the arm"
check "$(rowsof)|$(recof worker | cut -d' ' -f1,2)" "0|null None" "  no arm or sample for the cancelled draw"
cp "$T/open.json" "$T/repos.json"
clean
# a worker brief here and at the draw; on origin, since, it names a principal tier: the fire's fetch reads that one
seed toprin "Tier: worker"
br=claude/laptop/2026-11-02-toprin
blob=$(printf '# toprin\nTask: build it\nTier: principal-worker\n' | git -C "$R" hash-object -w --stdin)
GIT_INDEX_FILE="$T/seed.idx" git -C "$R" read-tree "$br"
GIT_INDEX_FILE="$T/seed.idx" git -C "$R" update-index --add --cacheinfo "100644,$blob,docs/handoff/2026-11-02-toprin.md"
tree=$(GIT_INDEX_FILE="$T/seed.idx" git -C "$R" write-tree); rm -f "$T/seed.idx"
git --git-dir="$R/.git" send-pack "$T/origin.git" "$(git -C "$R" commit-tree "$tree" -p "$br" -m "toprin: principal now"):refs/heads/$br" >/dev/null 2>&1
fire toprin "gpt-big:3:$UNTIL:0"
check "$?" "0" "a GPT arm whose brief names a principal tier at fire: the Claude principal build runs, never FAILED"
has "$H/fire-toprin.log" "the vendor arm was disabled before fire" "  the cancelled-arm road is the one taken"
has "$T/claude.calls" "--model opus --effort xhigh" "  at the tier's own model and effort, never the GPT model or the fallback's high"
check "$(grep -c 'FAILED' "$H/fire-toprin.log")" "0" "  no FAILED line"
cp "$T/conf.json" "$T/repos.json"
clean
cp "$T/open.json" "$T/repos.json"
echo repo > "$(cfg_own wharf-runs/public-repos)"
fire worker "gpt-mid:4:$UNTIL:0"
check "$?" "0" "a GPT coin arm on a public repo falls back before any vendor turn"
has "$H/fire-worker.log" "vendor pre-flight fallback: a public repo: no vendor build" "  the vendor fence gives the fallback reason"
has "$T/claude.calls" "--model opus --effort high" "  Opus builds the public repo"
check "$(recof worker | awk '{print $(NF-2)}')" "fallback" "  the record identifies the coin fallback"
clean
fire plain "gpt-mid:4:$UNTIL:0"
hasnt "$H/fire-plain.log" "which opus-high does not take" "a vendor word of the other size whose Opus fallback fires (opus-high:4 on a big brief) is never size-dropped"
check "$(recof plain | awk '{print $(NF-2)}')|$(rowsof | cut -d' ' -f1)" "fallback|1" "  its record keeps the fallback and its row"
for flag in --harness --model; do
  clean
  value=codex; [ "$flag" = --model ] && value=gpt-6.1-sol
  fire worker "gpt-mid:4:$UNTIL:0" "$flag" "$value"
  check "$?" "2" "a typed $flag $value on a public repo stays refused, even with a carried coin word"
  has "$H/fire-worker.log" "refused for good: a public repo: no vendor build" "  the typed selection keeps the fence refusal"
  check "$(wc -c < "$T/claude.calls" | tr -d ' ')" "0" "  no Claude fallback for the typed selection"
done
rm -f "$(cfg_own wharf-runs/public-repos)"
clean
cp "$T/odd.json" "$T/repos.json"
fire worker "sonnet-high:1:$UNTIL:0"
check "$(rowsof)" "0" "a rotation that is no bool at fire time: no row"
clean
cp "$T/ap.json" "$T/repos.json"
fire worker "sonnet-high:1:$UNTIL:0"
has "$T/claude.calls" "--model sonnet --effort high --permission-mode auto" "a confidential scope with no rotation key: the arm fires"
check "$(rowsof)" "1 ('worker', 'sonnet-high', 1, False, 'sonnet', 'high', True, 'gpt-mid')" "  one row"
check "$(python3 -c 'import json, sys; r = json.loads(open(sys.argv[1]).readline()); print(r["scope"], r["confidential"])' "$ROWS")" "ap True" \
  "  the row carries its scope and confidential: true, so trim can tell"
cp "$T/open.json" "$T/repos.json"
clean
fire worker "sonnet-high:1:$UNTIL:0"
check "$(python3 -c 'import json, sys; r = json.loads(open(sys.argv[1]).readline()); print(r["scope"], r["confidential"])' "$ROWS")" "open False" \
  "  an open scope's row says confidential: false"
clean
cp "$T/torn.json" "$T/repos.json"
fire worker "sonnet-high:1:$UNTIL:0"
check "$(rowsof)" "0" "a torn registry at fire time: no row"
cp "$T/open.json" "$T/repos.json"
clean
fire plain "sonnet-high:1:$UNTIL:0"
has "$T/claude.calls" "--model opus --effort high" "a plain-Opus brief's Sonnet word (the old class rule's draw): today's builder"
has "$H/fire-plain.log" "dropped — the brief as it fires is gpt-big, which sonnet-high does not take" "  said"
clean; : > "$H/fire-worker.log"
echo "gpt-big=0,gpt-mid=1" > "$(cfg_own wharf-runs/builder-odds-worker)"   # the worker size weighs GPT big 0 live
fire worker "gpt-big:3:$UNTIL:0"
hasnt "$H/fire-worker.log" "which gpt-big does not take" "a vendor word its size weighs 0 (a live size key changed after the draw) is never size-dropped: a dropped vendor arm under override none would requeue for good"
has "$H/fire-worker.log" "== builder coin: gpt-big:3:$UNTIL:0 —" "  it fires as drawn"
argon_size
clean
fire xhigh ""
has "$T/claude.calls" "--model opus --effort high" "no word: today's builder, unchanged"
check "$(recof xhigh | cut -d' ' -f1,2)" "null None" "  the record has no arm"
check "$(rowsof)" "0" "  and no row"

clean
fire worker "opus-high:0:$PAST:0"
has "$T/claude.calls" "--model opus --effort high" "a word drawn under a window that ended, the switch still on: it fires, re-dated (the logbook's disabled-arm-strikes)"
has "$H/fire-worker.log" "opus-high:0:$PAST:0 drawn under a window that ended — re-dated, opus-high:0:$UNTIL:0" "  said"
check "$(rowsof | cut -d' ' -f1)" "1" "  its row, as any arm that fires"
clean
mv "$KEY" "$KEY.off"
fire worker "sonnet-high:1:$UNTIL:0"
has "$T/claude.calls" "--model opus --effort high" "the key removed after the draw (the owner's switch): today's builder"
has "$H/fire-worker.log" "dropped — builder rotation off: no wharf-runs/builder-rotation" "  said"
check "$(rowsof)" "0" "  no row"
mv "$KEY.off" "$KEY"
# `arm --repo`'s exit says how sure a drop is (dispatch's arm_redraw, the logbook's disabled-arm-strikes): 3 (ARM_DEAD)
# for the owner's switch or a fence read whole, 4 (ARM_OWED) for the owner's written 0, 1 for "could not tell" (the word
# kept), and on a builder row (a `wharf-runs/only` or `builder-source` file) the switch's end or absence and a written 0
# may be copies: 4, handed to the owner's host's sweep, never a strike (the review of 2026-12-15: every claimer of a
# vendor arm's entry is a builder row)
armrc() { python3 "$B/buildercoin.py" arm "$1" --repo "$R" > /dev/null 2>&1; echo $?; }
check "$(armrc "opus-high:0:$PAST:0")" "0" "arm --repo: a word whose window ended, the switch on: re-dated, not dead (exit 0)"
check "$(python3 "$B/buildercoin.py" arm "opus-high:0:$PAST:1" --repo "$R" 2>/dev/null | cut -d' ' -f3)" "opus-high:0:$UNTIL:1" \
  "  re-dated to the window's end, a forced word still forced"
mv "$KEY" "$KEY.off"; rc=$(armrc "opus-high:0:$UNTIL:0"); mv "$KEY.off" "$KEY"
check "$rc" "3" "  the key removed (the owner's switch): dead (exit 3)"
cp "$KEY" "$T/key.keep"; echo "until $PAST" > "$KEY"; rc=$(armrc "opus-high:0:$UNTIL:0"); cp "$T/key.keep" "$KEY"
check "$rc" "3" "  the switch ended: dead (exit 3)"
chmod 000 "$KEY"; rc=$(armrc "opus-high:0:$UNTIL:0"); chmod 644 "$KEY"
[ "$(id -u)" = 0 ] || check "$rc" "1" "  the key unreadable: could not tell (exit 1), never dead"
cp "$T/repos.json" "$T/repos.keep"
cp "$T/torn.json" "$T/repos.json"; rc=$(armrc "opus-high:0:$UNTIL:0")
check "$rc" "1" "  a torn registry: could not tell (exit 1), never dead"
echo '{"repos": {}, "scopes": {"open": {"repos": ["*"]}, "vault": {"repos": ["*"], "rotation": false}}}' > "$T/repos.json"
check "$(armrc "opus-high:0:$UNTIL:0")" "3" "  a scope's rotation: false: dead (exit 3)"
echo '{"repos": {}, "scopes": {"open": {"repos": "*"}}}' > "$T/repos.json"
check "$(armrc "opus-high:0:$UNTIL:0")" "1" "  a registry that does not walk: could not tell (exit 1)"
echo '{"repos": {}, "scopes": {"open": {"repos": ["*"], "rotation": "yes"}}}' > "$T/repos.json"
check "$(armrc "opus-high:0:$UNTIL:0")" "1" "  a rotation that is no bool: could not tell (exit 1)"
cp "$T/repos.keep" "$T/repos.json"
ODDS_F="$(cfg_own wharf-runs/builder-odds)"; [ ! -e "$ODDS_F" ] || cp "$ODDS_F" "$T/armrc-odds.keep"
echo "opus-high=0,sonnet-high=1,gpt-big=1" > "$ODDS_F"
check "$(armrc "opus-high:0:$UNTIL:0")" "4" "  the owner's written 0: owed a re-draw (exit 4)"
echo agy > "$(cfg_own wharf-runs/only)"
check "$(armrc "opus-high:0:$UNTIL:0")" "4" "  on a builder row a written 0 is owed to the owner's host (exit 4)"
cp "$KEY" "$T/key.keep"; echo "until $PAST" > "$KEY"; rc=$(armrc "sonnet-high:1:$UNTIL:0"); cp "$T/key.keep" "$KEY"
check "$rc" "4" "  on a builder row the switch's end is owed too (exit 4), never dead on a copy"
mv "$KEY" "$KEY.off"; rc=$(armrc "sonnet-high:1:$UNTIL:0"); mv "$KEY.off" "$KEY"
check "$rc" "4" "  on a builder row the key removed: owed (exit 4)"
cp "$T/repos.json" "$T/repos.keep"
echo '{"repos": {}, "scopes": {"open": {"repos": ["*"]}, "vault": {"repos": ["*"], "rotation": false}}}' > "$T/repos.json"
rc=$(armrc "sonnet-high:1:$UNTIL:0"); cp "$T/repos.keep" "$T/repos.json"
check "$rc" "4" "  on a builder row a firm fence is owed too (its registry a copy), never dead (exit 4)"
# a builder row's "could not tell" by whose input it is (builder-config-strikes): its own copy that does not read is
# ARM_UNREAD (5, dispatch's host road); a value that reads but is malformed came from the owner unchanged: owed (exit 4)
chmod 000 "$KEY"; rc=$(armrc "sonnet-high:1:$UNTIL:0"); chmod 644 "$KEY"
[ "$(id -u)" = 0 ] || check "$rc" "5" "  on a builder row its own key unreadable: its host's (exit 5)"
cp "$T/torn.json" "$T/repos.json"; rc=$(armrc "sonnet-high:1:$UNTIL:0"); cp "$T/repos.keep" "$T/repos.json"
check "$rc" "5" "  on a builder row a torn registry copy: its host's (exit 5)"
echo '{"repos": {}, "scopes": {"open": {"repos": ["*"], "rotation": "yes"}}}' > "$T/repos.json"
rc=$(armrc "sonnet-high:1:$UNTIL:0"); cp "$T/repos.keep" "$T/repos.json"
check "$rc" "4" "  on a builder row a rotation that is no bool (the owner's value): owed (exit 4)"
cp "$KEY" "$T/key.keep"; echo "until not-a-date" > "$KEY"; rc=$(armrc "sonnet-high:1:$UNTIL:0"); cp "$T/key.keep" "$KEY"
check "$rc" "4" "  on a builder row a malformed switch line (the owner's value): owed (exit 4)"
cp "$KEY" "$T/key.keep"; printf 'until %s # caf\351\n' "$UNTIL" > "$KEY"; rc=$(armrc "sonnet-high:1:$UNTIL:0"); cp "$T/key.keep" "$KEY"
check "$rc" "4" "  on a builder row a switch line that is not UTF-8 (the owner's bytes, copied raw): owed (exit 4)"
rm -f "$(cfg_own wharf-runs/only)"
echo "/tmp/x" > "$(cfg_own wharf-runs/builder-source)"
check "$(armrc "opus-high:0:$UNTIL:0")" "4" "  a builder-source with no only file is a builder row too (exit 4)"
rm -f "$(cfg_own wharf-runs/builder-source)"
if [ -e "$T/armrc-odds.keep" ]; then mv "$T/armrc-odds.keep" "$ODDS_F"; else rm -f "$ODDS_F"; fi
check "$(armrc "opus-high:0:$UNTIL:0")" "0" "  the key, registry and odds back: the word fires"
# draw_firm: which no-word draws the sweep's owed re-draw may strip on (the owner's word read whole); the rest keep the mark
cat > "$T/firm.py" <<'PY'
import sys; sys.path.insert(0, sys.argv[1]); import buildercoin as c
TB = " \u2014 today\u0027s builder, no row"
for w in ("builder rotation off: it ended 2026-11-30",
          "builder rotation fenced: regatta does not rotate (rotation: false)" + TB,
          "builder rotation fenced: x is in no scope" + TB,
          "builder rotation off: wharf-runs/builder-odds gives every arm 0",
          "builder rotation off: no wharf-runs/builder-rotation",
          "builder rotation off: wharf-runs/builder-odds unreadable",
          "builder rotation fenced: the scope registry does not read" + TB):
    print(int(c.draw_firm(w)), end="")
print(" %d%d" % (c.draw_firm("builder rotation off: no wharf-runs/builder-rotation", owner=True),
                 c.draw_firm("builder rotation off: wharf-runs/builder-odds unreadable", owner=True)), end="")
PY
firm=$(python3 "$T/firm.py" "$B")
check "$firm" "1111000 10" "draw_firm: an ended switch, a firm fence, odds of all 0; never an unreadable key or a torn registry, an absent key only on the dispatch host"
clean
cp "$T/conf.json" "$T/repos.json"
fire worker "sonnet-high:1:$UNTIL:0"
has "$T/claude.calls" "--model opus --effort high" "a repo fenced since the draw runs today's builder, so run, record and row agree"
check "$(recof worker | cut -d' ' -f1)" "null" "  no arm on its record"
cp "$T/open.json" "$T/repos.json"
clean
env DISPATCH_COIN=1 DISPATCH_LOG="$H/fire-coin.log" DISPATCH_LABEL="org.example.claude.dispatch.repo.worker.000000000000" DISPATCH_ARM="sonnet-high:1:$UNTIL:1" \
  "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --headless > "$T/fire.out" 2>&1
check "$(grep -c '^DISPATCH_COIN=' "$T/env.calls")" "0" "DISPATCH_COIN never reaches the session (its --next would draw forced)"

echo "the dry run names the arm"
out=$(DISPATCH_COIN=1 env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --headless --dry-run 2>&1)
case "$out" in *"--model sonnet --effort high (builder coin sonnet-high:1:$UNTIL:1)"*) r=ok;; *) r="$out";; esac
check "$r" "ok" "a dry run draws and shows the arm it would run"

echo "the peer road: the ssh line carries the word"
clean
DISPATCH_COIN=1 "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --on buildbox > "$T/out" 2>&1
has "$T/ssh.calls" "DISPATCH_ARM=sonnet-high:1:$UNTIL:1 DISPATCH_ARM_CLASS=gpt-mid DISPATCH_DEPTH=" "the peer's dispatch is handed the arm and its class (a peer that cannot read the brief still puts the class: the landing review)"
clean
DISPATCH_COIN=1 "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --on buildbox --model-why "test: deliberate builder pin" --model claude-opus-5-5 > "$T/out" 2>&1
has "$T/ssh.calls" "DISPATCH_ARM=- DISPATCH_DEPTH=" "  a typed --model hands none: the peer is told none was drawn"
clean
# the peer's side: a call carrying the word schedules its one-shot with it, and draws nothing of its own
DISPATCH_ARM="opus-high:0:$UNTIL:0" DISPATCH_COIN=1 "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --at "$FUT 04:30" > "$T/out" 2>&1
check "$(armof "$(pl worker)")" "opus-high:0:$UNTIL:0" "a carried word rides into the one-shot as given, no second draw"
check "$(sed -n 's/.*<key>DISPATCH_ARM_CLASS<\/key><string>\([^<]*\)<\/string>.*/\1/p' "$(pl worker)")" "gpt-mid" "  and its class beside it, so the entry its fire puts keeps the class's fallback policy (the landing review)"
DISPATCH_ARM=- DISPATCH_COIN=1 "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --at "$FUT 04:40" > "$T/out" 2>&1
check "$(armof "$(ls "$JD"/org.example.claude.dispatch.repo.worker.*0440.plist 2>/dev/null | head -1)")" "" "  a sender that drew none: the peer draws none of its own (the sender's key decides)"

echo "the queue road: the entry carries the word, the claimed job too"
clean
git init -q --bare "$T/queue.git"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
DISPATCH_COIN=1 env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" > "$T/out" 2>&1
qent=$(git --git-dir="$T/queue.git" ls-tree -r --name-only refs/regatta/queue 2>/dev/null | grep '^queue/' | head -1)
check "$(git --git-dir="$T/queue.git" show "refs/regatta/queue:$qent" 2>/dev/null | python3 -c 'import json, sys; print(json.load(sys.stdin).get("env", {}).get("DISPATCH_ARM"))' 2>/dev/null)" \
  "sonnet-high:1:$UNTIL:1" "the queue's entry carries the arm drawn at enqueue"
qp=$(ls "$JD"/org.example.claude.dispatch.repo.worker.q[0-9]*.plist 2>/dev/null | head -1)
check "$([ -n "$qp" ] && python3 -c 'import plistlib, sys; print(plistlib.load(open(sys.argv[1], "rb")).get("EnvironmentVariables", {}).get("DISPATCH_ARM"))' "$qp")" \
  "sonnet-high:1:${UNTIL}:1" "  the claimed job's environment carries it to the fire path"
clean
git --git-dir="$T/queue.git" update-ref -d refs/regatta/queue 2>/dev/null
rm_own "$HL/Caches/run-seed/queue" 2>/dev/null
DISPATCH_COIN=1 env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --model-why "test: deliberate builder pin" --model claude-opus-5-5 > "$T/out" 2>&1
qent=$(git --git-dir="$T/queue.git" ls-tree -r --name-only refs/regatta/queue 2>/dev/null | grep '^queue/' | head -1)
check "$(git --git-dir="$T/queue.git" show "refs/regatta/queue:$qent" 2>/dev/null | python3 -c 'import json, sys; print(json.load(sys.stdin).get("env", {}).get("DISPATCH_ARM"))' 2>/dev/null)" \
  "None" "  a typed --model: the entry carries none"
check "$(git --git-dir="$T/queue.git" show "refs/regatta/queue:$qent" | python3 -c 'import json, sys; print(json.load(sys.stdin).get("model_why"))')" \
  'test: deliberate builder pin' 'the queue entry carries the reason for the model pin'
"$B/dispatch" --queue > "$T/out" 2>&1
has "$T/out" 'model why: test: deliberate builder pin' 'the queue listing shows the model reason'
rm -f "$(cfg_own wharf-runs/queue-repo)"

cat > "$T/bad.py" <<'PY'
import importlib.machinery, sys
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
for w in ("sonnet-high:1:2026-11-30:0", "sonnet-high:1:garbage:0", "haiku-low:1:2026-11-30:0"):
    print(q.bad_args({"args": [], "env": {"DISPATCH_ARM": w}}))
PY
check "$(python3 "$T/bad.py" "$B/dispatch-queue" 2>&1)" "None
env DISPATCH_ARM 'sonnet-high:1:garbage:0' is no builder arm
env DISPATCH_ARM 'haiku-low:1:2026-11-30:0' is no builder arm" "the queue holds an entry's DISPATCH_ARM to the word's pattern"

echo "a requeued coin run keeps its arm, never a typed model"
cat > "$T/rq.py" <<'PY'
import importlib.machinery, sys
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
w = sys.argv[2]
st = {"repo": sys.argv[3], "branch": "claude/laptop/2026-11-02-worker", "model": "claude-sonnet-5-5", "effort": "high",
      "arm": {"name": "sonnet-high", "model": "claude-sonnet-5-5", "effort": "high", "coin": 1, "until": w, "forced": False}}
e = q.entry_of_record(st, "laptop", 0)
print(e["env"].get("DISPATCH_ARM"), "--model" in e["args"])
print(q.run_flags(["--note", "x"], st, "sonnet-high:1:%s:0" % w), q.run_flags(["--note", "x"], st, None))
st["model"] = "claude-opus-5-5"   # a run whose record ran another model than its arm: no arm to carry
print(q.entry_of_record(st, "laptop", 0)["env"].get("DISPATCH_ARM"))
print(q.run_flags(["--note", "x", "--model", "sonnet", "--effort", "high"], st))   # an entry put before the contract
st["model_why"] = "test: preserve a measured model pin"
print(q.run_flags([], st))
PY
out=$(python3 "$T/rq.py" "$B/dispatch-queue" "$UNTIL" "$R" 2>&1)
check "$out" "sonnet-high:1:$UNTIL:0 False
['--note', 'x'] ['--note', 'x']
None
['--note', 'x', '--model', 'sonnet', '--effort', 'high', '--model-why', 'legacy typed pin: queued before model-pin-why']
['--model', 'claude-opus-5-5', '--effort', 'high', '--model-why', 'test: preserve a measured model pin']" "a record's arm rides as DISPATCH_ARM; a default without a reason never becomes a typed pin; an entry queued before the contract keeps its typed pair"

echo "the vendor arms: one grammar, held in every copy (S3 of docs/argon-builder-arm-2026-11-03.md; carbon-arm)"
G=$(python3 "$B/buildercoin.py" grammar)
check "$G" "(opus-high|sonnet-high|argon-high|gpt-big|gpt-mid|carbon-high|neon-high|hydrogen-high|hydrogen-xhigh|opus-xhigh|neon-xhigh):([0-9]|10):[0-9]{4}-[0-9]{2}-[0-9]{2}:[01]" "buildercoin's grammar names the eleven arms, its coin 0 to 10 (Neon and Hydrogen appended, google-models S3; Hydrogen xhigh, hydrogen-xhigh; Opus xhigh, opus-xhigh)"
HB="$(cd "$B/../../helm/bin" && pwd)"
check "$(grep -c -F -- "[[ \"\$arm_word\" =~ ^$G\$ ]]" "$B/dispatch")" "2" "dispatch's two tests (a carried word, the draw's) are the grammar, word for word"
check "$(grep -c -F -- "ARM_WORD = re.compile(r\"$G\")" "$B/dispatch-queue")" "1" "dispatch-queue's ARM_WORD is the grammar"
check "$(grep -c -F -- "ARM_WORD = re.compile(r\"$G\")" "$HB/stalls_tick.py")" "1" "helm's stalls_tick ARM_WORD is the grammar"
check "$(grep -c -F 'opus-high|sonnet-high)' "$B/dispatch" "$B/dispatch-queue" "$HB/stalls_tick.py" | awk -F: '{n+=$2} END {print n}')" "0" \
  "  and no copy still names two arms alone"
# each copy reads an argon-high and a carbon-high word, and refuses a coin past the arms or a name off its coin
check "$(python3 "$B/buildercoin.py" arm "argon-high:2:$UNTIL:0" | cut -d' ' -f1-3)" "gemini-4-argon-high high argon-high:2:$UNTIL:0" \
  "buildercoin reads argon-high: Gemini 4 Argon at high (coin 2 preserved)"
check "$(python3 "$B/buildercoin.py" arm "carbon-high:5:$UNTIL:0" | cut -d' ' -f1-3)" "gemini-4-carbon-high high carbon-high:5:$UNTIL:0" \
  "buildercoin reads carbon-high: Gemini 4 Carbon at high (coin 5 appended)"
check "$(python3 "$B/buildercoin.py" arm "argon-high:2:$UNTIL:0" | cut -d' ' -f4- | python3 -c 'import json, sys; print(json.load(sys.stdin)["agent"])')|$(python3 "$B/buildercoin.py" arm "carbon-high:5:$UNTIL:0" | cut -d' ' -f4- | python3 -c 'import json, sys; print(json.load(sys.stdin)["agent"])')" "antigravity|antigravity" \
  "  their agent: antigravity (agy-road's provider word)"
check "$(python3 "$B/buildercoin.py" need "argon-high:2:$UNTIL:0")|$(python3 "$B/buildercoin.py" need "carbon-high:5:$UNTIL:0")|$(python3 "$B/buildercoin.py" need "opus-high:5:$UNTIL:0")|$(python3 "$B/buildercoin.py" need "sonnet-high:1:$UNTIL:0")" "agy|agy||" \
  "  both need a host with agy; Opus in their place, or Sonnet, needs none"
check "$(python3 "$B/buildercoin.py" arm "neon-high:6:$UNTIL:0" | cut -d' ' -f1-3)|$(python3 "$B/buildercoin.py" arm "hydrogen-high:7:$UNTIL:0" | cut -d' ' -f1-3)" \
  "gemini-4-neon-high high neon-high:6:$UNTIL:0|gemini-4-hydrogen-high high hydrogen-high:7:$UNTIL:0" "buildercoin reads neon-high (coin 6) and hydrogen-high (coin 7): Gemini 4 Neon and Hydrogen at high"
check "$(python3 "$B/buildercoin.py" arm "neon-high:6:$UNTIL:0" | cut -d' ' -f4- | python3 -c 'import json, sys; print(json.load(sys.stdin)["agent"])')|$(python3 "$B/buildercoin.py" need "neon-high:6:$UNTIL:0")|$(python3 "$B/buildercoin.py" need "hydrogen-high:7:$UNTIL:0")|$(python3 "$B/buildercoin.py" fallback "hydrogen-high:7:$UNTIL:0")" \
  "antigravity|agy|agy|opus-high:7:$UNTIL:0" "  their agent antigravity, each needs a host with agy, and Opus in Hydrogen's place keeps coin 7"
r=""; for w in "neon-high:7:$UNTIL:0" "hydrogen-high:6:$UNTIL:0" "neon-high:8:$UNTIL:0" "opus-high:6:$UNTIL:0" "opus-high:7:$UNTIL:0"; do
  python3 "$B/buildercoin.py" arm "$w" > /dev/null 2>&1; r="$r$?"
done
check "$r" "11100" "  Neon and Hydrogen on each other's coin, or on Hydrogen xhigh's, do not read; Opus under either's coin does (the fallback)"
check "$(python3 "$B/buildercoin.py" arm "hydrogen-xhigh:8:$UNTIL:0" | cut -d' ' -f1-3)" "gemini-4-hydrogen-xhigh xhigh hydrogen-xhigh:8:$UNTIL:0" \
  "buildercoin reads hydrogen-xhigh (coin 8): Gemini 4 Hydrogen at xhigh, its -xhigh id"
check "$(python3 "$B/buildercoin.py" arm "hydrogen-xhigh:8:$UNTIL:0" | cut -d' ' -f4- | python3 -c 'import json, sys; print(json.load(sys.stdin)["agent"])')|$(python3 "$B/buildercoin.py" need "hydrogen-xhigh:8:$UNTIL:0")|$(python3 "$B/buildercoin.py" fallback "hydrogen-xhigh:8:$UNTIL:0")" \
  "antigravity|agy|opus-high:8:$UNTIL:0" "  its agent antigravity, it needs a host with agy, and Opus in its place keeps coin 8"
r=""; for w in "hydrogen-xhigh:7:$UNTIL:0" "hydrogen-high:8:$UNTIL:0" "hydrogen-xhigh:9:$UNTIL:0" "opus-high:8:$UNTIL:0"; do
  python3 "$B/buildercoin.py" arm "$w" > /dev/null 2>&1; r="$r$?"
done
check "$r" "1110" "  Hydrogen xhigh and High on each other's coin, or on Opus xhigh's, do not read; Opus under coin 8 does (the fallback)"
# opus-xhigh (coin 9): Claude's own arm, Opus 5.5 at xhigh, never a vendor road
check "$(python3 "$B/buildercoin.py" arm "opus-xhigh:9:$UNTIL:0" | cut -d' ' -f1-3)" "opus xhigh opus-xhigh:9:$UNTIL:0" \
  "buildercoin reads opus-xhigh (coin 9): Opus 5.5 at xhigh, its full id"
check "$(python3 "$B/buildercoin.py" arm "opus-xhigh:9:$UNTIL:0" | cut -d' ' -f4- | python3 -c 'import json, sys; a = json.load(sys.stdin); print(a["agent"], a["name"], "fallback" in a)')|$(python3 "$B/buildercoin.py" need "opus-xhigh:9:$UNTIL:0")|$(python3 "$B/buildercoin.py" fallback "opus-xhigh:9:$UNTIL:0")" \
  "claude opus-xhigh False||opus-xhigh:9:$UNTIL:0" "  its agent claude, named opus-xhigh (never opus-high), it needs no host feature and has no Opus fallback: it is Claude"
r=""; for w in "opus-xhigh:0:$UNTIL:0" "opus-high:9:$UNTIL:0" "sonnet-high:9:$UNTIL:0" "opus-xhigh:8:$UNTIL:0" "opus-xhigh:11:$UNTIL:0"; do
  python3 "$B/buildercoin.py" arm "$w" > /dev/null 2>&1; r="$r$?"
done
check "$r" "11111" "  Opus xhigh on Opus High's or Hydrogen xhigh's coin, Opus High or Sonnet under its coin (a Claude arm has no fallback), or a coin past 10, do not read"
check "$(python3 "$B/buildercoin.py" arm "opus-xhigh:10:$UNTIL:0" | cut -d' ' -f1-3)|$(python3 "$B/buildercoin.py" fallback "neon-xhigh:10:$UNTIL:0" --brief-class principal-worker)" \
  "opus xhigh opus-xhigh:10:$UNTIL:0|opus-xhigh:10:$UNTIL:0" "  opus-xhigh under Neon xhigh's coin 10 reads as principal-worker's fallback (xhigh, never high)"
r=""; for w in "opus-high:2:$UNTIL:0" "opus-high:5:$UNTIL:0" "sonnet-high:2:$UNTIL:0" "argon-high:5:$UNTIL:0" "carbon-high:2:$UNTIL:0" "argon-high:6:$UNTIL:0" "argon-high:2:$UNTIL:2" "opus-high:1:$UNTIL:0"; do
  python3 "$B/buildercoin.py" arm "$w" > /dev/null 2>&1; r="$r$?"
done
check "$r" "00111111" "opus-high under Argon's or Carbon's coin reads (the fallback); Sonnet under it, Argon and Carbon on each other's coin, a coin past the arms, a forced 2 or Opus under Sonnet's do not"
cat > "$T/copies.py" <<'PY'
import importlib.machinery, sys
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
sys.path.insert(0, sys.argv[2])
import stalls_tick as k
u = sys.argv[3]
for w in ("argon-high:2:%s:0" % u, "carbon-high:5:%s:0" % u, "opus-high:5:%s:1" % u, "argon-high:11:%s:0" % u,
          "neon-high:6:%s:0" % u, "hydrogen-high:7:%s:0" % u, "hydrogen-high:11:%s:0" % u, "hydrogen-xhigh:8:%s:0" % u,
          "opus-xhigh:9:%s:0" % u, "neon-xhigh:10:%s:0" % u):
    print(q.bad_args({"args": [], "env": {"DISPATCH_ARM": w}}))
arm = {"name": "argon-high", "model": "gemini-4-argon-high", "effort": "high", "coin": 2, "until": u, "forced": False, "agent": "antigravity"}
carm = {"name": "carbon-high", "model": "gemini-4-carbon-high", "effort": "high", "coin": 5, "until": u, "forced": False, "agent": "antigravity"}
print(k.arm_word({"model": "gemini-4-argon-high", "effort": "high", "arm": arm}))
print(k.arm_word({"model": "gemini-4-carbon-high", "effort": "high", "arm": carm}))
print(k.arm_word({"model": "claude-opus-5-5", "effort": "high", "arm": dict(carm, name="opus-high", model="claude-opus-5-5", fallback=True)}))
print(q.arm_word({"model": "gemini-4-carbon-high", "effort": "high", "arm": carm}))
harm = dict(carm, name="hydrogen-high", model="gemini-4-hydrogen-high", coin=7)
print(k.arm_word({"model": "gemini-4-hydrogen-high", "effort": "high", "arm": harm}))
print(q.arm_word({"model": "gemini-4-neon-high", "effort": "high", "arm": dict(harm, name="neon-high", model="gemini-4-neon-high", coin=6)}))
xarm = dict(harm, name="hydrogen-xhigh", model="gemini-4-hydrogen-xhigh", effort="xhigh", coin=8)
print(k.arm_word({"model": "gemini-4-hydrogen-xhigh", "effort": "xhigh", "arm": xarm}))
print(q.arm_word({"model": "gemini-4-hydrogen-xhigh", "effort": "xhigh", "arm": xarm}))
oarm = dict(harm, name="opus-xhigh", model="claude-opus-5-5", effort="xhigh", coin=9, agent="claude")
print(k.arm_word({"model": "claude-opus-5-5", "effort": "xhigh", "arm": oarm}))
print(q.arm_word({"model": "claude-opus-5-5", "effort": "xhigh", "arm": oarm}))
narm = dict(xarm, name="neon-xhigh", model="gemini-4-neon-xhigh", coin=10)
print(k.arm_word({"model": "gemini-4-neon-xhigh", "effort": "xhigh", "arm": narm}))
print(q.arm_word({"model": "gemini-4-neon-xhigh", "effort": "xhigh", "arm": narm}))
PY
check "$(python3 "$T/copies.py" "$B/dispatch-queue" "$HB" "$UNTIL" 2>&1)" "None
None
None
env DISPATCH_ARM 'argon-high:11:$UNTIL:0' is no builder arm
None
None
env DISPATCH_ARM 'hydrogen-high:11:$UNTIL:0' is no builder arm
None
None
None
argon-high:2:$UNTIL:0
carbon-high:5:$UNTIL:0
None
carbon-high:5:$UNTIL:0
hydrogen-high:7:$UNTIL:0
neon-high:6:$UNTIL:0
hydrogen-xhigh:8:$UNTIL:0
hydrogen-xhigh:8:$UNTIL:0
opus-xhigh:9:$UNTIL:0
opus-xhigh:9:$UNTIL:0
neon-xhigh:10:$UNTIL:0
neon-xhigh:10:$UNTIL:0" "the queue holds argon-high, carbon-high, neon-high, hydrogen-high, hydrogen-xhigh, opus-xhigh, neon-xhigh and fallback words, refuses a coin past 10 (the grammar; buildercoin's arm refuses a name off its coin); helm's and the queue's retry rebuild each word"

echo "the odds: a fleet limit, read at the draw"
ODK="$(cfg_own wharf-runs/builder-odds)"
cat > "$T/neon-odds.py" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import buildercoin as c
key = Path(sys.argv[2])
for text in ("1:1:0:1:1:1:1:1:1:1", c.named_text(dict(zip((a[0] for a in c.ARMS), c.ODDS_DEFAULT[:10])))):
    key.write_text(text + "\n")
    weights, _ = c.read_odds()
    assert weights == c.ODDS_DEFAULT[:10] + (0,), weights
    assert c.coin_of(sum(weights) - 1, weights) == 9
key.unlink()
for width in (10, 11, 12):
    assert (c.odds_of(":".join(["1"] * width)) is not None) == (width <= 11)
for word in ("neon-xhigh:11:2099-01-01:0", "neon-xhigh:010:2099-01-01:0", "neon-xhigh:9:2099-01-01:0"):
    assert c.arm_of(word) is None, word
arm = c.arm_of("neon-xhigh:10:2099-01-01:0")
assert (arm["model"], arm["effort"], arm["agent"]) == ("gemini-4-neon-xhigh", "xhigh", "antigravity")
assert c.need_of("neon-xhigh:10:2099-01-01:0") == "agy"
assert c.fallback_word("neon-xhigh:10:2099-01-01:0") == "opus-high:10:2099-01-01:0"
print("ok")
PY
check "$(python3 "$T/neon-odds.py" "$B" "$ODK")" "ok" "ten positional or named weights preserve every old arm and give Neon xhigh 0; eleven places and coin 10 read"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import buildercoin as c
print([c.odds_of(x) for x in ("1:2:0:1:1:2", "0:0:0:1:1", "1:2:2", "3/5", "1/5", " 2 : 3 : 0 ", "3/2", "1:2", "1:2:0:1", "1:2:0:1:1:2:0:1:1:1:1:1", "x", "1:2:0:1:1:2:0:1", "1:2:0:1:1:2:1", "1:2:0:1:1:2:0:1:1", "1:2:0:1:1:2:0:1:1:1")])' "$B")" "[(1, 2, 0, 1, 1, 2), (0, 0, 0, 1, 1), (1, 2, 2), (2, 3, 0), (4, 1, 0), (2, 3, 0), None, None, None, None, None, (1, 2, 0, 1, 1, 2, 0, 1), (1, 2, 0, 1, 1, 2, 1), (1, 2, 0, 1, 1, 2, 0, 1, 1), (1, 2, 0, 1, 1, 2, 0, 1, 1, 1)]" \
  "a row's odds in every form: 10-, 9-, 8-, 7-, 6-, 5- and 3-weight positional, and #459's n/d; twelve places read as none"
echo "opus-high=0,sonnet-high=1,argon-high=0" > "$ODK"
check "$(sched worker)" "sonnet-high:1:$UNTIL:0" "builder-odds with Sonnet's weight alone: an unforced draw is Sonnet"
has "$T/out" "odds opus-high=0,sonnet-high=1,argon-high=0, gpt-mid draws 0:2:0:0:0:0:0:0:0:0:0; coin 1: sonnet-high" "  the caller is told the odds it drew by"
printf 'sonnet-high=1\n' > "$ODK"
check "$(sched worker)" "sonnet-high:1:$UNTIL:0" "  an arm left out weighs 0"
echo "argon-high=1" > "$ODK"
# a bare draw, no brief class: with both Claude weights 0 a worker brief would take gpt-mid alone (gpt_class, S8)
check "$(DISPATCH_COIN=2 python3 "$B/buildercoin.py" draw "$R" 2> "$T/out")" "opus-high:2:$UNTIL:1" "builder-odds weighing only Argon with no fresh host: its pre-flight fallback"
has "$T/out" "fallback to opus-high" "  said"
rm -f "$OVR"
check "$(DISPATCH_COIN=2 python3 "$B/buildercoin.py" draw "$R" 2> "$T/out")" "argon-high:2:$UNTIL:1" "the draw stands (no draw-override): Argon with no fresh host stays Argon, never Opus"
has "$T/out" "the draw stands, no builder host fresh now" "  said"
check "$(python3 "$B/buildercoin.py" override)" "none" "  override reads none with no key"
check "$(python3 "$B/buildercoin.py" override --brief-class principal-worker --why "agy pre-flight: no builder home")" "claude" \
  "  a principal-worker keeps its Opus xhigh fallback with no key"
check "$(python3 "$B/buildercoin.py" override --brief-class principal-worker --why "agy pre-flight: usage limit: week spent")" "none" \
  "  but a builder login past its limits waits (the vendor-limit road, the hour skip), never Opus at once (the landing review)"
echo claude > "$OVR"
check "$(python3 "$B/buildercoin.py" override)" "claude" "  and claude once the owner sets it"
check "$(python3 "$B/buildercoin.py" override --brief-class principal-worker --why "agy pre-flight: usage limit: week spent")" "claude" \
  "  the owner's claude runs a principal past a login's limits too"
printf 'opus-high=0, sonnet-high=1 # the owner, a note\nargon-high=1\n' > "$ODK"
check "$(sched worker)" "sonnet-high:1:$UNTIL:0" "a note after # (on its line and the lines after it) is no text, spaces split arms"
has "$T/out" "odds opus-high=0,sonnet-high=1, gpt-mid draws 0:2:0:0:0:0:0:0:0:0:0; coin 1" "  read without it"
echo "opus-high=0,sonnet-high=0,argon-high=0" > "$ODK"
check "$(sched worker)" "" "every weight 0: no arm"
has "$T/out" "gives every arm 0" "  said"
echo "1:2" > "$ODK"
check "$(sched worker)" "" "an invalid positional value draws no arm"
has "$T/out" "not \`opus-high=W,sonnet-high=W,argon-high=W\`" "  said"
rm -f "$ODK"

echo "the fallback: an Argon draw with no builder host, or no road for it"
echo "opus-high=1,sonnet-high=2,argon-high=2,gpt-big=1,gpt-mid=1" > "$ODK"   # older 5-arm named line: Argon 2, omitted Carbon 0
check "$(sched worker DISPATCH_COIN=2)" "opus-high:2:$UNTIL:1" "an Argon coin without a hosts ref: Opus under Argon's coin"
has "$T/out" "coin 2: argon-high (forced) — fallback to opus-high: no queue home here" "  said"
check "$(sched worker DISPATCH_COIN=2 DISPATCH_COIN_ROADS=antigravity)" "opus-high:2:$UNTIL:1" "  a road, and no queue home (no hosts ref): Opus too"
has "$T/out" "fallback to opus-high: no queue home here" "  said"
check "$(grep -cF '<string>--needs</string>' "$(pl worker)")" "0" "  the fallback's one-shot needs nothing"

# a queue home, its hosts ref, and buildbox declared a builder host (agy) by this host's features line
git init -q --bare "$T/q3.git"
echo "$T/q3.git" > "$(cfg_own wharf-runs/queue-repo)"
echo "buildbox:agy" > "$(cfg_own wharf-runs/features)"
NOW=$(date +%s)
export DISPATCH_QUEUE_NOW="$NOW"
hostrow() { printf '{"host": "buildbox", "at": %s, "load": null, "mem": null, "limits": {}, "headroom": {}, "slots": {}, "runs": []}\n' "$1" > "$T/row.json"
  DISPATCH_HOST=buildbox python3 "$B/dispatch-queue" hosts put --file "$T/row.json" --refresh > /dev/null 2>&1; }
qreset() { git --git-dir="$T/q3.git" update-ref -d refs/regatta/queue 2>/dev/null; rm_own "$HL/Caches/run-seed/queue" 2>/dev/null; clean; }
qentry() { local k; k=$(git --git-dir="$T/q3.git" ls-tree -r --name-only refs/regatta/queue 2>/dev/null | grep '^queue/' | head -1)
  git --git-dir="$T/q3.git" show "refs/regatta/queue:$k" 2>/dev/null | python3 -c 'import json, sys; e = json.load(sys.stdin)
print(e.get("env", {}).get("DISPATCH_ARM"), e.get("needs"), "--needs" in (e.get("args") or []) and e["args"][e["args"].index("--needs") + 1], e.get("state"))' 2>/dev/null; }
python3 "$B/dispatch-queue" fresh --repo "$R" --needs agy > "$T/fresh.out" 2>&1; rc=$?
check "$rc" "3" "fresh: a builder host with no row on the hosts ref is none (exit 3)"
has "$T/fresh.out" "buildbox: no row on the hosts ref" "  said"
hostrow $((NOW - 3600))
python3 "$B/dispatch-queue" fresh --repo "$R" --needs agy > "$T/fresh.out" 2>&1; rc=$?
check "$rc" "3" "fresh: its row an hour old is none"
has "$T/fresh.out" "buildbox: its row is 60 min old" "  said"
qreset
DISPATCH_COIN=2 DISPATCH_COIN_ROADS=antigravity env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" > "$T/out" 2>&1
check "$(qentry)" "opus-high:2:$UNTIL:1 [] False claimed" "an Argon draw with only a stale builder row: the entry runs Opus, needing nothing (this host claims it)"
has "$T/out" "fallback to opus-high: buildbox: its row is 60 min old" "  the caller is told why"
hostrow "$NOW"
check "$(python3 "$B/dispatch-queue" fresh --repo "$R" --needs agy 2>&1)" '{"hosts": ["buildbox"], "why": null}' "fresh: a row just sampled is a builder host"
check "$(python3 "$B/dispatch-queue" fresh --repo "$R" --needs agy,gpu > /dev/null 2>&1; echo $?)" "3" "  a need its features line lacks is none"
# --other-than: a builder row's features file names itself alone, so a sibling's features come from its row (the fix round)
check "$(python3 "$B/dispatch-queue" fresh --repo "$R" --needs agy --other-than buildbox > /dev/null 2>&1; echo $?)" "3" "  --other-than leaves the named host out"
printf '{"host": "agybox2", "at": %s, "load": null, "mem": null, "limits": {}, "headroom": {}, "slots": {}, "runs": [], "features": ["agy"]}\n' "$NOW" > "$T/row2.json"
DISPATCH_HOST=agybox2 python3 "$B/dispatch-queue" hosts put --file "$T/row2.json" --refresh > "$T/fresh.out" 2>&1
python3 "$B/dispatch-queue" fresh --repo "$R" --needs agy --other-than buildbox > "$T/fresh.out" 2>&1
has "$T/fresh.out" '"agybox2' "  and judges a sibling the features file does not name by its own row"
check "$(python3 "$B/dispatch-queue" fresh --repo "$R" --needs agy 2>&1)" '{"hosts": ["buildbox"], "why": null}' "  plain fresh still reads the features file alone"
check "$(python3 "$B/dispatch-queue" fresh --repo "$R" --needs agy --peer-rows 2>&1)" '{"hosts": ["agybox2", "buildbox"], "why": null}' "  --peer-rows reads both"
# a principal draw on a Codex builder row, whose features file names itself alone, keeps its Neon while an agy row is fresh
cp "$(cfg_own wharf-runs/features)" "$T/features.was"; echo "gptbox:codex" > "$(cfg_own wharf-runs/features)"; echo codex > "$(cfg_own wharf-runs/only)"
cat > "$T/prin_row.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import buildercoin as c
c.claude_override = lambda: False
print(*(c.builder_host(sys.argv[2], "agy", **c._principal_peers(cls))[0] for cls in ("principal-worker", "gpt-big")))
print(c.draw(sys.argv[2], brief_class="principal-worker")[0].split(":")[0])
PY
check "$(DISPATCH_HOST=gptbox DISPATCH_COIN=10 python3 "$T/prin_row.py" "$B" "$R" | tr '\n' ' ')" "agybox2 None neon-xhigh " "  a principal Neon drawn on a Codex row stands; another class's read is as before"
rm -f "$(cfg_own wharf-runs/only)" "$(cfg_own wharf-runs/features)"; cp "$T/features.was" "$(cfg_own wharf-runs/features)"
# agybox2's row goes: with no claims of its own it may claim the repo, so vendor-draw-carry's cases below never read it stranded
git --git-dir="$T/q3.git" update-ref -d refs/regatta/hosts; hostrow "$NOW"
qreset
DISPATCH_COIN=2 DISPATCH_COIN_ROADS=antigravity env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" > "$T/out" 2>&1
check "$(qentry)" "argon-high:2:$UNTIL:1 ['agy'] agy queued" "an Argon draw with a fresh builder host: the entry carries argon-high and --needs agy"
has "$T/out" "coin 2: argon-high (forced) — builder host buildbox fresh" "  the caller is told"
check "$(ls "$JD"/org.example.claude.dispatch.repo.worker.q[0-9]*.plist 2>/dev/null | wc -l | tr -d ' ')" "0" "  this host, with no agy, claims none of it"
check "$(git --git-dir="$T/q3.git" show "refs/regatta/queue:$(git --git-dir="$T/q3.git" ls-tree -r --name-only refs/regatta/queue | grep '^queue/' | head -1)" 2>/dev/null | python3 -c 'import json, sys; print(json.load(sys.stdin).get("arm_need"))')" "agy" \
  "  the entry names agy as the arm's need (the re-draw drops that one alone)"
DISPATCH_QUEUE_NOW=$((NOW + 600)) "$B/dispatch" --sweep > "$T/sweep.out" 2>&1
check "$(qentry)" "argon-high:2:$UNTIL:1 ['agy'] agy queued" "  a sweep before REDRAW_AGE leaves it to its builder host"
DISPATCH_QUEUE_NOW=$((NOW + 1900)) "$B/dispatch" --sweep > "$T/sweep.out" 2>&1
check "$(qentry | cut -d' ' -f1-3)" "opus-high:2:$UNTIL:1 [] False" "  a sweep past it: unclaimed, it is drawn again as Opus under Argon's coin, for any host"
has "$T/sweep.out" "re-drew fleet:repo--worker: argon-high:2:$UNTIL:1 unclaimed" "  said"
has "$T/sweep.out" "— opus-high:2:$UNTIL:1, for any host" "  with the word it runs now"
qreset
rm -f "$OVR"
DISPATCH_COIN=2 DISPATCH_COIN_ROADS=antigravity env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" > "$T/out" 2>&1
DISPATCH_QUEUE_NOW=$((NOW + 1900)) "$B/dispatch" --sweep > "$T/sweep.out" 2>&1
check "$(qentry)" "argon-high:2:$UNTIL:1 ['agy'] agy queued" "the draw stands (no draw-override): a sweep past REDRAW_AGE leaves the Argon entry to its builder host"

echo "vendor-draw-carry: a repo no builder host may claim (its row's claims) falls back, override or none"
# buildbox's row as a builder's sampler writes it since vendor-draw-carry: the repo words it may claim (claim_words)
hostclaims() { printf '{"host": "buildbox", "at": %s, "load": null, "mem": null, "limits": {}, "headroom": {}, "slots": {}, "runs": [], "claims": %s, "claims_pinned": %s}\n' "$1" "$2" "${3:-[]}" > "$T/row.json"
  DISPATCH_HOST=buildbox python3 "$B/dispatch-queue" hosts put --file "$T/row.json" --refresh > /dev/null 2>&1; }
frj() { python3 -c 'import json, sys; d = json.loads((open(sys.argv[1]).read().splitlines() or ["{}"])[-1]); print(d.get("hosts"), d.get("stranded"))' "$1"; }
hostclaims "$NOW" '["other", "repo-two"]'
python3 "$B/dispatch-queue" fresh --repo "$R" --needs agy > "$T/fresh.out" 2>&1; rc=$?
check "$rc $(frj "$T/fresh.out")" "3 [] True" "fresh: a fresh builder whose row claims other repos alone is none, and stranded"
has "$T/fresh.out" "buildbox: its row says it cannot claim repo (no checkout there, or its fence)" "  said"
mv "$T/q3.git" "$T/q3.away"
python3 "$B/dispatch-queue" fresh --repo "$R" --needs agy > "$T/fresh.out" 2>&1; rc=$?
check "$rc $(frj "$T/fresh.out")" "3 [] None" "  a home that does not answer: the copy fetched before is no ground for stranded (a fallback is not undone)"
mv "$T/q3.away" "$T/q3.git"
ONLY="$(cfg_own wharf-runs/only)"; echo agy > "$ONLY"
python3 "$B/dispatch-queue" fresh --repo "$R" --needs agy > "$T/fresh.out" 2>&1
check "$(frj "$T/fresh.out")" "[] None" "  on a builder login (wharf-runs/only), whose features file names itself alone: never stranded"
rm -f "$ONLY"
check "$(DISPATCH_COIN=2 DISPATCH_COIN_ROADS=antigravity python3 "$B/buildercoin.py" draw "$R" 2> "$T/out" | paste -sd , -)" "opus-high:2:$UNTIL:1,stranded" \
  "the draw for a repo no builder host may claim falls back to Opus, with no draw-override, and says so"
has "$T/out" "fallback to opus-high: no builder host may claim this repo (buildbox: its row says it cannot claim repo" "  said"
check "$(DISPATCH_COIN=10 python3 "$B/buildercoin.py" draw "$R" --brief-class principal-worker 2> "$T/out" | paste -sd , -)" "opus-xhigh:10:$UNTIL:1,stranded" \
  "  a principal-worker draw there falls back to Opus xhigh, never Opus high, and says stranded too"
qreset
DISPATCH_COIN=2 DISPATCH_COIN_ROADS=antigravity env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --needs agy > "$T/out" 2>&1
check "$(qentry | cut -d' ' -f1-3)" "opus-high:2:$UNTIL:1 [] False" "  a typed --needs agy goes with it: only the builders that cannot claim the repo meet it"
qreset
# two spans nothing later reads from (this one to the sweep's re-draw, Codex to Carbon): a lane each, beside the rest
. "$(dirname "$0")/lanes.sh"
lane_copy 1; ( lane_in 1
echo "guarded-draw: no vendor arm is drawn for a guarded repo, whose builders berth leaves out unasked"
GDK="$(cfg_own regatta/guarded)"; GD_HAD=0; mkdir -p "${GDK%/*}"; [ -e "$GDK" ] && { GD_HAD=1; cp "$GDK" "$T/guarded.keep"; }
gdrop() { rm -f "$GDK"; [ "$GD_HAD" = 0 ] || cp "$T/guarded.keep" "$GDK"; }
gdraw() { DISPATCH_COIN_ROADS=antigravity python3 "$B/buildercoin.py" draw "$R" "$@" 2> "$T/out" | paste -sd , -; }
hostclaims "$NOW" '["repo"]'
check "$(DISPATCH_COIN=2 gdraw)" "argon-high:2:$UNTIL:1" "an open repo a fresh builder claims: the vendor arm drawn, as before"
echo repo > "$GDK"
check "$(for _ in 1 2 3 4 5 6 7 8 9 10 11 12; do gdraw; done | grep -vcE "^(opus-high:0|sonnet-high:1|opus-xhigh:9):$UNTIL:0,stranded\$")" "0" \
  "a guarded repo: every unforced draw is a Claude arm on its own coin, the same builder standing by"
has "$T/out" "no builder host may claim this repo (guarded), so no vendor arm is drawn" "  said"
check "$(DISPATCH_COIN=2 gdraw)" "opus-high:2:$UNTIL:1,stranded" "  a forced vendor coin is its Opus fallback, never a draw that stands"
has "$T/out" "a guarded repo never runs on antigravity" "  said"
ODK_HAD=0; [ -e "$ODK" ] && { ODK_HAD=1; cp "$ODK" "$T/odk.keep"; }
echo "argon-high=1" > "$ODK"
check "$(gdraw)" "stranded" "  odds weighing vendor arms alone: no word, so today's Claude builder, never an arm nobody takes"
has "$T/out" "weighs only arms a guarded repo refuses — today's builder" "  said"
cat > "$T/gd-off.py" <<'PY'
import sys; sys.path.insert(0, sys.argv[1]); import buildercoin as c
gate = c.role_gate(); real = gate.role_row
gate.role_row = lambda *a, **k: dict(real(*a, **k), shapes=dict(real(*a, **k)["shapes"], claude="off"))
c.role_gate = lambda: gate
try:
    print(c.draw(sys.argv[2])[0])
except gate.GateOff:
    print("refused")
PY
check "$(python3 "$T/gd-off.py" "$B" "$R" 2>&1)" "refused" "  with Claude builds off too: refused for now, never today's builder, which is Claude"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import buildercoin as c
print(*[c.draw_firm("x; builder rotation off: k" + c.WALLED_ALL % w) for w in (c.GUARDED, "a repo whose guarded list does not read")])' "$B")" "True False" \
  "  firm for the owner's list as read, never for one that does not read"
rm -f "$ODK"; [ "$ODK_HAD" = 0 ] || cp "$T/odk.keep" "$ODK"
qreset
DISPATCH_COIN=2 DISPATCH_COIN_ROADS=antigravity env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --needs agy > "$T/out" 2>&1
check "$(qentry | cut -d' ' -f1-3)" "opus-high:2:$UNTIL:1 [] False" "  dispatched with a typed --needs agy: queued for any Claude host, the need gone with the arm"
rm -f "$GDK"; ln -s "$T/no-such-guard" "$GDK"
check "$(DISPATCH_COIN=2 gdraw)" "opus-high:2:$UNTIL:1,stranded" "  a guarded list that does not read: a Claude arm too, a typed vendor need gone with it"
has "$T/out" "no builder host may claim this repo (its guarded list does not read)" "  said"
rm -f "$GDK"
cat > "$T/gd-reg.py" <<'PY'
import sys; sys.path.insert(0, sys.argv[1]); import buildercoin as c
out = []
for g in (None, [], ["repo"], "repo", {"repo": 1}, ["repo", 1]):
    c.common.read_registry = lambda g=g: ({"guarded": g}, False)
    out.append({None: "open", c.GUARDED: "guarded"}.get(c.vendor_wall(sys.argv[2], False), "unread"))
print(*out)
PY
check "$(python3 "$T/gd-reg.py" "$B" "$R" 2>&1)" "open open guarded unread unread unread" "  the registry's own guarded value: one that is no list of names never reads as open"
gdrop
check "$(DISPATCH_COIN=2 gdraw)" "argon-high:2:$UNTIL:1" "  off the list again: the vendor arm is back"
hostclaims "$NOW" '["other", "repo-two"]'
qreset
hostclaims $((NOW - 3600)) '["other"]'
python3 "$B/dispatch-queue" fresh --repo "$R" --needs agy > "$T/fresh.out" 2>&1
check "$(frj "$T/fresh.out")" "[] True" "  a stale row's claims are its host's last word: still stranded"
hostclaims $((NOW - 3600)) '["repo"]'
python3 "$B/dispatch-queue" fresh --repo "$R" --needs agy > "$T/fresh.out" 2>&1
check "$(frj "$T/fresh.out")" "[] None" "a stale row that claims the repo: no host now, never stranded (it may come back)"
check "$(DISPATCH_COIN=2 DISPATCH_COIN_ROADS=antigravity python3 "$B/buildercoin.py" draw "$R" 2> "$T/out")" "argon-high:2:$UNTIL:1" "  the draw stands, waiting for it"
hostclaims "$NOW" '[]' '["repo"]'
python3 "$B/dispatch-queue" fresh --repo "$R" --needs agy > "$T/fresh.out" 2>&1
check "$(frj "$T/fresh.out")" "[] True" "a repo its queue-repos takes only when pinned: stranded for an unpinned draw"
python3 "$B/dispatch-queue" fresh --repo "$R" --needs agy --pin buildbox > "$T/fresh.out" 2>&1
check "$(frj "$T/fresh.out")" "['buildbox'] None" "  and the builder host of a draw pinned there"
# a hard pin to a builder row waits for it (the sweep's rule): Opus in its place would start on no host
cp "$T/repos.json" "$T/repos.vdc"
regnames() { python3 -c 'import json, sys; json.dump({"repos": {k: {"github": "example-org/" + k.replace("/", "-")} for k in sys.argv[1:]}, "scopes": {"open": {"repos": ["*"]}}}, sys.stdout)' "$@" > "$T/repos.json"; }
regnames repo   # the open-repo rule offers a builder row a registered repo
echo "buildbox-agy:agy" > "$(cfg_own wharf-runs/features)"
sed 's/"host": "buildbox"/"host": "buildbox-agy"/; s/"claims": \[[^]]*\]/"claims": ["other"]/; s/"claims_pinned": \[[^]]*\]/"claims_pinned": []/' "$T/row.json" > "$T/row-agy.json"
DISPATCH_HOST=buildbox-agy python3 "$B/dispatch-queue" hosts put --file "$T/row-agy.json" --refresh > /dev/null 2>&1
python3 "$B/dispatch-queue" fresh --repo "$R" --needs agy > "$T/fresh.out" 2>&1
check "$(frj "$T/fresh.out")" "[] True" "a builder row that cannot claim the repo: stranded for an unpinned draw"
python3 "$B/dispatch-queue" fresh --repo "$R" --needs agy --pin buildbox-agy > "$T/fresh.out" 2>&1
check "$(frj "$T/fresh.out")" "[] None" "  never for a draw pinned to it, whose Opus fallback no host could start"
echo "buildbox:agy" > "$(cfg_own wharf-runs/features)"; cp "$T/repos.vdc" "$T/repos.json"
hostclaims "$NOW" '["repo"]'
check "$(python3 "$B/dispatch-queue" fresh --repo "$R" --needs agy 2>&1)" '{"hosts": ["buildbox"], "why": null}' "a fresh row that claims the repo: a builder host, as before"
qreset
DISPATCH_COIN=2 DISPATCH_COIN_ROADS=antigravity env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" > "$T/out" 2>&1
check "$(qentry)" "argon-high:2:$UNTIL:1 ['agy'] agy queued" "  the draw queues Argon for it"
DISPATCH_QUEUE_NOW=$((NOW + 1900)) "$B/dispatch" --sweep > "$T/sweep.out" 2>&1
check "$(qentry)" "argon-high:2:$UNTIL:1 ['agy'] agy queued" "  a sweep past REDRAW_AGE with no draw-override leaves it: a builder could claim it"
hostclaims "$NOW" '["other"]'
DISPATCH_QUEUE_NOW=$((NOW + 600)) "$B/dispatch" --sweep > "$T/sweep.out" 2>&1
check "$(qentry)" "argon-high:2:$UNTIL:1 ['agy'] agy queued" "its builder's row no longer claims the repo: a sweep before REDRAW_AGE leaves it"
DISPATCH_QUEUE_NOW=$((NOW + 1900)) "$B/dispatch" --sweep > "$T/sweep.out" 2>&1
check "$(qentry)" "argon-high:2:$UNTIL:1 ['agy'] agy queued" "  past it on a host that is not the dispatch host: left, as its registry may be a stale copy"
DHK="$(cfg_own wharf-runs/dispatch-host)"; DHWAS="$(cat "$DHK")"; echo laptop > "$DHK"   # the no-carrier turn's rule (carry_judge_here)
sweepat() { DISPATCH_QUEUE_NOW=$((NOW + $1)) "$B/dispatch" --sweep > "$T/sweep.out" 2>&1; }
since() { git --git-dir="$T/q3.git" show "refs/regatta/queue:$(git --git-dir="$T/q3.git" ls-tree -r --name-only refs/regatta/queue | grep '^queue/' | head -1)" 2>/dev/null | python3 -c 'import json, sys; print(json.load(sys.stdin).get("stranded_since"))'; }
sweepat 1900
check "$(qentry | cut -d' ' -f1) $(since)" "argon-high:2:$UNTIL:1 $((NOW + 1900))" "  past it, no draw-override, the first sweep that reads it stranded: stamped, never re-drawn on one sample"
qev() { python3 -c 'import json, sys
print(*[(d["event"], d["key"], d.get("redraw", d.get("replayed", False))) for d in map(json.loads, open(sys.argv[1])) if d["event"] in ("stranded-cleared", "stranded-op-dropped")])' "$HL/Logs/claude-weekly/queue.jsonl"; }
cp "$T/repos.json" "$T/repos.whole"; echo '{' > "$T/repos.json"; sweepat 2200; cp "$T/repos.whole" "$T/repos.json"
check "$(since) $(qev)" "$((NOW + 1900)) " "  a sweep whose registry does not read leaves the stamp, no event: unread is no word that a builder may claim it"
hostclaims "$NOW" '["repo"]'; sweepat 2500
check "$(qentry | cut -d' ' -f1) $(since)" "argon-high:2:$UNTIL:1 None" "  its builder claims the repo again: the stamp goes"
check "$(qev)" "('stranded-cleared', 'fleet:repo--worker', False)" "  said by one event"
hostclaims "$NOW" '["other"]'; sweepat 3100; sweepat 4800
check "$(qentry | cut -d' ' -f1) $(since)" "argon-high:2:$UNTIL:1 $((NOW + 3100))" "  stranded again: its wait starts anew"
# a re-draw the home does not take is dropped, never left in the outbox for a replay after a builder cloned the repo
mkdir -p "$T/q3.git/hooks"; printf '#!/bin/sh\nexit 1\n' > "$T/q3.git/hooks/pre-receive"; chmod +x "$T/q3.git/hooks/pre-receive"
sweepat 5000
check "$(qev)" "('stranded-cleared', 'fleet:repo--worker', False) ('stranded-op-dropped', 'fleet:repo--worker', True)" "  a re-draw the home refused is dropped, said by one event"
mv "$T/q3.git/hooks/pre-receive" "$T/pre-receive"; hostclaims "$NOW" '["repo"]'; mv "$T/pre-receive" "$T/q3.git/hooks/pre-receive"
sweepat 5005; rm -f "$T/q3.git/hooks/pre-receive"; sweepat 5010
check "$(qentry | cut -d' ' -f1) $(since)" "argon-high:2:$UNTIL:1 None" "  a re-draw the home refused is never replayed: a builder claims the repo by then"
check "$(qev | grep -o "'stranded-cleared', 'fleet:repo--worker', True" | wc -l | tr -d ' ') $(qev | grep -o stranded-cleared | wc -l | tr -d ' ')" "1 2" "  the clear the outbox held is said once, at its replay"
hostclaims "$NOW" '["other"]'; sweepat 5600; sweepat 7500
check "$(qentry | cut -d' ' -f1-3)" "opus-high:2:$UNTIL:1 [] False" "  stranded at two sweeps REDRAW_AGE apart: re-drawn as Opus, for any host (no builder host may claim it)"
has "$T/sweep.out" "— opus-high:2:$UNTIL:1, for any host (no builder host may claim its repo)" "  said, with why"
check "$(git --git-dir="$T/q3.git" show "refs/regatta/queue:$(git --git-dir="$T/q3.git" ls-tree -r --name-only refs/regatta/queue | grep '^queue/' | head -1)" 2>/dev/null | python3 -c 'import json, sys; print(json.load(sys.stdin).get("redraw_why"))')" \
  "no builder host may claim its repo" "  the entry records why"
check "$(python3 "$B/dispatch-queue" moves --json 2>/dev/null | grep -c '"why": "no builder host may claim its repo"')" "1" "  and so does the queue's moves history, once"
# queue-root-cause S35: a real sweep stamps how long a coin's own draw has not started; a forced word never
qreset
hostclaims "$NOW" '["repo"]'
DISPATCH_COIN=2 DISPATCH_COIN_ROADS=antigravity env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" > "$T/out" 2>&1
cat > "$T/unforce.py" <<'EOF'
import importlib.machinery, sys
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
s = q.Fleet(q.home())
for k, e in s.entries().items():
    env = dict(e["env"], DISPATCH_ARM=e["env"]["DISPATCH_ARM"][:-1] + "0")
    print(s.do([{"op": "set", "key": k, "fields": {"env": env}, "cond": {"id": e["id"]}}], "a case's word")[0])
EOF
armstamps() { git --git-dir="$T/q3.git" show "refs/regatta/queue:$(git --git-dir="$T/q3.git" ls-tree -r --name-only refs/regatta/queue | grep '^queue/' | head -1)" 2>/dev/null | python3 -c 'import json, sys; d = json.load(sys.stdin); print(d.get("arm_busy_since"), d.get("arm_shut_since"))'; }
sweepat 60
check "$(qentry | cut -d' ' -f1) $(armstamps)" "argon-high:2:$UNTIL:1 None None" "a forced word is never timed"
check "$(python3 "$T/unforce.py" "$B/dispatch-queue" 2>/dev/null)" "set" "  the same entry on the coin's own word"
mkdir -p "$T/q3.git/hooks"; printf '#!/bin/sh\nexit 1\n' > "$T/q3.git/hooks/pre-receive"; chmod +x "$T/q3.git/hooks/pre-receive"
sweepat 120; rm -f "$T/q3.git/hooks/pre-receive"
check "$(grep -c '"arm-stamp-dropped"' "$HL/Logs/claude-weekly/queue.jsonl")" "1" "  a stamp the home refused is dropped, said by one event"
sweepat 700; sweepat 1300
check "$(armstamps)" "$((NOW + 700)) None" "  the first sweep that lands it stamps its own time, and the next leaves it"
DISPATCH_QUEUE_NOW=$((NOW + 3400)) python3 "$B/dispatch-queue" list > "$T/out" 2>&1
has "$T/out" "on argon-high 45 min without a start" "  and the listing says how long"
qreset
echo "$DHWAS" > "$DHK"
cat > "$T/unread.py" <<'EOF'
import importlib.machinery, sys
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
e = {"id": "1", "state": "queued", "repo": "repo", "branch": "claude/laptop/2026-11-02-worker", "needs": ["agy"], "arm_need": "agy",
     "args": [], "env": {"DISPATCH_ARM": "argon-high:2:%s:0" % sys.argv[2]}, "put_at": 1000, "nohost_since": 1000, "stranded_since": 1000}
q.home, q.carry_judge_here, q.vendor_no_row_op = (lambda: sys.argv[3]), (lambda: True), (lambda *a: None)
def down(*a):
    raise q.Unreachable("no answer")
q.switch_fetch = down
print(q.redraw_op("q:k", "k", e, 10 ** 9))   # the hosts ref does not fetch: no clear, and no re-draw however old the stamp
q._CLAIM_VIEW[:] = [({}, {}, {}, q.features())]
q.builder_verdicts = lambda *a: {"stranded": False, "why": None}
op = q.redraw_op("q:k", "k", e, 10 ** 9)
print(op["fields"], q.apply_op({"k": dict(e, stranded_since=2000)}, op))   # a view that read clears the stamp it saw alone
ents = {"k": dict(e)}
print(q.apply_op(ents, {"op": "claim", "key": "k", "host": "buildbox", "at": 2000}), ents["k"].get("nohost_since"), ents["k"].get("stranded_since"))
EOF
check "$(python3 "$T/unread.py" "$B/dispatch-queue" "$UNTIL" "$T/q3.git" 2>&1)" "None
{'stranded_since': None} (False, 'moved')
(True, 'claimed') None None" "a fetch that fails neither clears the stamp nor re-draws; a clear takes the stamp it read alone; a claim drops the stamp"
qreset
hostrow "$NOW"
# the row's side: `dispatch-queue claims` says the repos this host may claim (claim_words), as a claim reads them
mkdir -p "$H/projects/grp/sub/deep/.git" "$H/projects/.hidden/x/.git" "$H/projects/a/b/c/d/e/.git" "$T/elsewhere/.git" "$T/outer/team/proj/.git"
ln -s "$T/elsewhere" "$H/projects/linked"; ln -s "$T/outer" "$H/projects/org"; ln -s "$H/projects/repo" "$H/projects/alias"
mkdir -p "$H/projects/zgrp/sub/deep/.git"; ln -s "$H/projects/zgrp" "$H/projects/agrp"   # a group folder's link sorting first
regnames agrp/sub/deep alias grp/sub/deep linked org/team/proj repo zgrp/sub/deep
fcl() { python3 -c 'import json, sys; d = json.loads(sys.stdin.read().splitlines()[-1]); print(d.get("claims", "absent"), d.get("claims_pinned", "absent"))'; }
check "$(DISPATCH_HOST=buildbox python3 "$B/dispatch-queue" claims | fcl)" "['agrp/sub/deep', 'alias', 'grp/sub/deep', 'linked', 'org/team/proj', 'repo', 'zgrp/sub/deep'] []" \
  "claims: every checkout within four folders, through links as a claim reads, a link and its target both, a group folder's link too (a hidden folder and a deeper one not)"
regnames agrp/sub/deep alias grp/sub/deep linked org/team/proj repo
check "$(DISPATCH_HOST=buildbox python3 "$B/dispatch-queue" claims | fcl)" "None None" "  a checkout the registry does not name: its name never on a row, and no list that would read cannot"
regnames agrp/sub/deep alias grp/sub/deep linked org/team/proj repo zgrp/sub/deep
check "$(DISPATCH_HOST=buildbox CLAUDE_REPOS_JSON="$T/no-registry.json" python3 "$B/dispatch-queue" claims | fcl)" "None None" "  no registry file: unknown, never every checkout"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["repos"]["grp"] = {}; d["scopes"]["shut"] = {"confidential": True, "repos": ["grp"]}; json.dump(d, open(sys.argv[1], "w"))' "$T/repos.json"
check "$(DISPATCH_HOST=buildbox python3 "$B/dispatch-queue" claims | fcl)" "None None" "  a checkout under a confidential scope's folder that the fence admits by its own key: unknown, as a list without it would read cannot"
regnames agrp/sub/deep alias grp/sub/deep linked org/team/proj repo zgrp/sub/deep
cat > "$T/slowfence.py" <<'EOF'
import importlib.util, sys, time
from importlib.machinery import SourceFileLoader
ld = SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader("dq", ld))
ld.exec_module(q)
q.CLAIMS_SECONDS = 1
q.fleet_fence = lambda e, h=None: time.sleep(0.6)
print(*q.claim_words())
EOF
check "$(DISPATCH_HOST=buildbox python3 "$T/slowfence.py" "$B/dispatch-queue")" "None None" "  the words' fences past CLAIMS_SECONDS: unknown, the bound covers them as it does the walk"
cat > "$T/rowclaims.py" <<'EOF'
import importlib.util, sys
from importlib.machinery import SourceFileLoader
ld = SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader("dq", ld))
ld.exec_module(q)
row = {"claims": ["repo"], "claims_pinned": []}
print([q.row_claims(row, w) for w in ("repo", "other", "a/b/c/d/e", ".hidden/x", "/srv/repo", "../up", "repo/inner")], q.row_claims({"claims": ["repo"]}, "other"))
EOF
check "$(python3 "$T/rowclaims.py" "$B/dispatch-queue")" \
  "[True, False, None, None, None, None, None] None" "  a word the walk cannot reach (deeper, hidden, outside the folder, inside a listed checkout) reads unknown, never cannot; so does a row with no pinned list"
cat > "$T/verdicts.py" <<'EOF'
import importlib.util, sys
from importlib.machinery import SourceFileLoader
ld = SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader("dq", ld))
ld.exec_module(q)
real = q.eligibility
q.eligibility = lambda e, h, feats=None, *, placing=False: None
q.only_here = lambda: (None, None)
cands, bar = ["a-codex", "b-codex", "a-antigravity"], {}
q.berth_candidates = lambda repo, h: (cands, bar)
feats = q.Features({"a-codex": {"codex"}, "b-codex": {"codex"}})
t = 10**9
ra = {"host": "a-codex", "at": t, "claims": ["repo"], "claims_pinned": []}
rb = {"host": "b-codex", "at": t, "claims": ["other"], "claims_pinned": []}
e = {"repo": "repo", "needs": ["codex"], "host": ""}
def sw(off=(), bad=(), unreadable=None):
    offs = (off,) if isinstance(off, str) else off
    return {"rows": {x: {"off": ["builds"]} for x in offs}, "bad": set(bad), "unreadable": unreadable}
both = {"a-codex": ra, "b-codex": rb}
ra_other = {"host": "a-codex", "at": t, "claims": ["other"], "claims_pinned": []}
neither = {"a-codex": ra_other, "b-codex": rb}
out = []
for rows, retired, s, f in ((both, {}, sw(off="a"), feats), (both, {}, sw(bad=["a-codex"]), feats),
                            ({"a-codex": None, "b-codex": rb}, {}, sw(), feats),
                            (both, {"a-codex": 1}, sw(), feats), (both, {}, sw(), feats), ({"b-codex": rb}, {}, sw(), feats),
                            (neither, {}, sw(off=("a", "b")), feats), (neither, {}, sw(unreadable="torn"), feats),
                            ({"a-codex": ra_other}, {}, sw(off="a"), q.Features({"a-codex": {"codex"}})),
                            ({"a-codex": {"host": "a-codex", "at": t}, "b-codex": rb}, {}, sw(), q.Features({"b-codex": {"codex"}})),
                            ({"a-antigravity": {"host": "a-antigravity", "at": t}, "b-codex": rb}, {}, sw(), q.Features({"b-codex": {"codex"}}))):
    out.append(q.builder_verdicts(e, ["codex"], rows, retired, s, feats=f, t=t)["stranded"])
off = {"a-codex": {"host": "a-codex", "at": t}, "b-codex": rb}
def held_off(rows=off, retired=None):
    return q.builder_verdicts(e, ["codex"], rows, retired or {}, sw(), feats=q.Features({"b-codex": {"codex"}}), t=t)["stranded"]
out += [held_off(dict(off, **{"a-codex": None})), held_off(retired={"a-codex": 1})]
cands.remove("a-codex")
out.append(held_off())
bar["unreadable"] = "torn"
out.append(held_off())
bar.clear()
# a host whose own row declares the need though this host's features file lacks it, whatever its name
cands.append("vendorbox")
box = {"host": "vendorbox", "at": t, "features": ["codex"], "claims": ["repo"], "claims_pinned": []}
out += [held_off({"vendorbox": box, "b-codex": rb}), held_off({"vendorbox": dict(box, features=["agy"]), "b-codex": rb}),
        held_off({"vendorbox": dict(box, claims=["other"]), "b-codex": rb})]
print(out)
# another need of the entry, which the one builder that claims the repo lacks (by its row, or by this host's file while its
# feature is off), and one no reading says it lacks; then a builder berth leaves out (its row past a day) that claims it
gpu = q.Features({"a-codex": {"codex"}, "b-codex": {"codex", "gpu"}})
def two(row, f=gpu):
    return q.builder_verdicts(dict(e, needs=["codex", "gpu"]), ["codex", "gpu"], {"a-codex": row, "b-codex": rb}, {}, sw(), feats=f, t=t)["stranded"]
onlyb = q.Features({"b-codex": {"codex", "gpu"}})
cands.append("a-codex")
needs = [two(dict(ra, features=["codex"])), two(dict(ra, features=["codex"]), onlyb), two(dict(ra, features=[])), two(dict(ra, features=[]), onlyb)]
cands.remove("a-codex")
old = dict(ra, at=t - 30 * 3600)
print(needs, held_off({"a-codex": old, "b-codex": rb}), held_off({"a-codex": old, "b-codex": rb}, {"a-codex": 1}))
# berths that do not read for one host's pass alone, through the real eligibility
q.eligibility = real
q.berth_candidates = lambda repo, h: ([], {"unreadable": "torn"}) if h == "a-codex" else (["a-codex", "b-codex"], {})
v = q.builder_verdicts(e, ["codex"], both, {}, sw(), feats=feats, t=t)
print(v["held"], v["stranded"], q.UNREAD_WHY in v["why"], q.builder_verdicts(e, ["codex"], both, {"a-codex": 1}, sw(), feats=feats, t=t)["stranded"])
EOF
python3 "$T/verdicts.py" "$B/dispatch-queue" > "$T/verdicts.out" 2>&1
check "$(sed -n 2p "$T/verdicts.out" | cut -d] -f1)]" "[True, True, True, False]" "  a builder with the repo that lacks another need of the entry is no wait for it (unknown where its feature is off and no line here names it)"
check "$(sed -n 2p "$T/verdicts.out" | cut -d] -f2)" " False True" "  one that claims the repo holds it whatever its row's age (berth drops a row past a day), unless retired"
check "$(sed -n 3p "$T/verdicts.out")" "['a-codex'] False True True" "  a builder whose berths do not read in this pass is held and said, unless retired"
check "$(sed -n 1p "$T/verdicts.out")" "[False, False, False, True, False, False, True, True, True, False, True, False, True, True, False, False, True, True]" \
  "  a builder that may claim, held by its lane switch (off, unreadable), a torn row or none yet, keeps the repo from reading stranded beside one that cannot; a retired one does not; switched-off or unreadable builders that cannot claim still read stranded; a builder of the vendor whose feature is off reads unknown, another vendor's says nothing; so does a torn one, never a retired one nor one the berths leave out (berths that do not read: unknown); a host whose own row declares the need counts whatever its name, unless its claims lack the repo"
cat > "$T/strandedop.py" <<'EOF'
import importlib.util, sys
from importlib.machinery import SourceFileLoader
ld = SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader("dq", ld))
ld.exec_module(q)
q.vendor_no_row_op = lambda k, e, t: None
q.vendor_stranded = q.carry_judge_here = lambda *x: True
q.coin_mod().claude_override = lambda: False
A = q.REDRAW_AGE
e = {"id": "x", "state": "queued", "repo": "repo", "branch": "claude/laptop/2026-11-02-worker", "needs": ["agy", "mac"],
     "args": ["--needs", "agy,mac", "--note", "n"], "env": {"DISPATCH_ARM": "argon-high:2:%s:0" % sys.argv[2]},
     "put_at": 1000, "arm_need": "agy", "stranded_since": 1000}
def arm(**kw):
    f = (q.redraw_op("q:k", "k", dict(e, **kw), 1000 + A) or {}).get("fields") or {}
    return f and (f["env"]["DISPATCH_ARM"].split(":")[0], f["needs"], f["args"])
print(arm(), arm(arm_need=None))
ran = {"i": 1, "arm": "argon-high", "code": "died"}
print(arm(history=[ran]), arm(**{"continue": True}), arm(vendor_retries=1),
      arm(env=dict(e["env"], DISPATCH_ARM_STEP="kept:s1")), bool(arm(history=[dict(ran, code="vendor-preflight")])))
EOF
python3 "$T/strandedop.py" "$B/dispatch-queue" "$UNTIL" > "$T/strandedop.out" 2>&1
check "$(sed -n 1p "$T/strandedop.out")" "('opus-high', ['mac'], ['--needs', 'mac', '--note', 'n']) ('opus-high', ['mac'], ['--needs', 'mac', '--note', 'n'])" \
  "  the sweep's re-draw of a stranded entry takes a typed vendor need off too, never its other needs"
check "$(sed -n 2p "$T/strandedop.out")" "{} {} {} {} True" \
  "  a step whose arm already started (a lost run settled back, a continue, a vendor retry, a kept step) is left; one whose arm never ran is not"
QR="$(cfg_own wharf-runs/queue-repos)"
printf 'grp/sub/deep\nrepo\npinned\n' > "$QR"
check "$(DISPATCH_HOST=buildbox python3 "$B/dispatch-queue" claims | fcl)" "['grp/sub/deep'] ['repo']" "  its queue-repos narrows them, a key taken only when pinned apart"
QS="$(cfg_own wharf-runs/queue-repos-state)"; echo narrowed > "$QS"
check "$(DISPATCH_HOST=buildbox python3 "$B/dispatch-queue" claims | fcl)" "None None" "  a queue-repos builder-host marked narrowed (a placeholder, no login on): unknown, never cannot"
echo whole > "$QS"
check "$(DISPATCH_HOST=buildbox python3 "$B/dispatch-queue" claims | fcl)" "['grp/sub/deep'] ['repo']" "  one it marked whole: as listed"
rm -f "$QS"; echo agy > "$ONLY"   # a builder row made before the state file was written
check "$(DISPATCH_HOST=buildbox python3 "$B/dispatch-queue" claims | fcl)" "['grp/sub/deep'] ['repo']" "  a builder with no state and a longer list: as listed"
printf 'repo\n' > "$QR"
check "$(DISPATCH_HOST=buildbox python3 "$B/dispatch-queue" claims | fcl)" "None None" "  no state and one repo, a placeholder's shape: unknown, never cannot"
printf '\n' > "$QR"
check "$(DISPATCH_HOST=buildbox python3 "$B/dispatch-queue" claims | fcl)" "None None" "  no state and no repo: unknown too"
printf 'repo\n' > "$QR"; echo whole > "$QS"
check "$(DISPATCH_HOST=buildbox python3 "$B/dispatch-queue" claims | fcl)" "['repo'] []" "  one repo it marked whole: as listed"
rm -f "$QS" "$ONLY"
printf 'repo\n' > "$QR"; chmod 000 "$QR"
if [ ! -r "$QR" ]; then
  check "$(DISPATCH_HOST=buildbox python3 "$B/dispatch-queue" claims | fcl)" "None None" "  a queue-repos that does not read: unknown (null), never none"
fi
chmod 644 "$QR"; rm -f "$QR"
mkdir -p "$H/projects/locked/inner/.git"; chmod 000 "$H/projects/locked"
if ! ls "$H/projects/locked" > /dev/null 2>&1; then
  check "$(DISPATCH_HOST=buildbox python3 "$B/dispatch-queue" claims | fcl)" "None None" "  a folder the walk cannot list: unknown, never a list missing its checkouts"
fi
chmod 755 "$H/projects/locked"
rm_own "$H/projects/locked"
# D1 A (2026-12-14): non-hidden links above CLAIMS_DEPTH whose targets fail to stat read unknown (None None);
# dangling, non-directory, loop, file, hidden and deeper links are skipped
printf 'x\n' > "$T/plainfile"
ln -s "$T/no-such-target" "$H/projects/dangling"
ln -s "$T/plainfile/sub" "$H/projects/notdir"
ln -s selfloop "$H/projects/selfloop"
ln -s "$T/plainfile" "$H/projects/filelink"
mkdir -p "$H/projects/dangling-git"
ln -s "$T/no-such-git" "$H/projects/dangling-git/.git"
mkdir -p "$T/locked-parent/proj/.git"; chmod 000 "$T/locked-parent"
ln -s "$T/locked-parent/proj" "$H/projects/.hidden-locked"
mkdir -p "$H/projects/d1/d2/d3/d4"
ln -s "$T/locked-parent/proj" "$H/projects/d1/d2/d3/d4/too-deep"
check "$(DISPATCH_HOST=buildbox python3 "$B/dispatch-queue" claims | fcl)" "['agrp/sub/deep', 'alias', 'grp/sub/deep', 'linked', 'org/team/proj', 'repo', 'zgrp/sub/deep'] []" \
  "  dangling, non-directory, loop, file, hidden, past-depth and dangling-.git links do not hide checkouts or advertise broken .git"
ln -s "$T/locked-parent/proj" "$H/projects/badlink"
if ! ls "$T/locked-parent" > /dev/null 2>&1; then
  check "$(DISPATCH_HOST=buildbox python3 "$B/dispatch-queue" claims | fcl)" "None None" \
    "  a link whose target fails to stat (chmod 000 parent): unknown, never a list missing its checkout"
  mv "$H/projects/badlink" "$H/projects/d1/d2/d3/badlink"
  check "$(DISPATCH_HOST=buildbox python3 "$B/dispatch-queue" claims | fcl)" "None None" \
    "  and at CLAIMS_DEPTH (depth 4): still unknown"
  rm_own "$H/projects/d1/d2/d3/badlink"
  mkdir -p "$H/projects/locked-git"
  ln -s "$T/locked-parent/proj/.git" "$H/projects/locked-git/.git"
  check "$(DISPATCH_HOST=buildbox python3 "$B/dispatch-queue" claims | fcl)" "None None" \
    "  a .git link whose target fails to stat (chmod 000 parent): unknown"
fi
rm_own "$H/projects/badlink" "$H/projects/d1/d2/d3/badlink" "$H/projects/locked-git"
mkdir -p "$H/projects/noexec/inner/.git"; chmod 400 "$H/projects/noexec"
if ! ls "$H/projects/noexec/inner" > /dev/null 2>&1; then
  check "$(DISPATCH_HOST=buildbox python3 "$B/dispatch-queue" claims | fcl)" "None None" \
    "  a listable but non-searchable folder (chmod 400): unknown, never missing its checkouts"
fi
chmod 755 "$H/projects/noexec"; rm_own "$H/projects/noexec"
mkdir -p "$H/projects/noexec-git/.git"; chmod 400 "$H/projects/noexec-git"
if ! ls "$H/projects/noexec-git/.git" > /dev/null 2>&1; then
  check "$(DISPATCH_HOST=buildbox python3 "$B/dispatch-queue" claims | fcl)" "None None" \
    "  a non-searchable checkout folder (chmod 400 with .git): unknown"
fi
chmod 755 "$H/projects/noexec-git"; rm_own "$H/projects/noexec-git"
chmod 755 "$T/locked-parent"
mkdir -p "$H/projects/notes,/proj/.git"
check "$(DISPATCH_HOST=buildbox python3 "$B/dispatch-queue" claims | fcl)" "None None" "  a word the row's path scan would refuse (notes,/proj): unknown, never a refused row"
rm_own "$H/projects/grp" "$H/projects/zgrp" "$H/projects/agrp" "$H/projects/.hidden" "$H/projects/a" "$H/projects/linked" "$H/projects/org" "$H/projects/alias" "$H/projects/notes," "$H/projects/dangling" "$H/projects/notdir" "$H/projects/selfloop" "$H/projects/filelink" "$H/projects/dangling-git" "$H/projects/.hidden-locked" "$H/projects/d1" "$T/elsewhere" "$T/outer" "$T/plainfile" "$T/locked-parent"
printf '{"host": "buildbox", "at": %s, "load": null, "mem": null, "limits": {}, "headroom": {}, "slots": {}, "runs": [], "claims": ["/abs/repo"]}\n' "$NOW" > "$T/row.json"
DISPATCH_HOST=buildbox python3 "$B/dispatch-queue" hosts put --file "$T/row.json" > "$T/out" 2>&1; rc=$?
check "$rc" "2" "a row whose claims name a path outside the projects folder is refused"
has "$T/out" "claims is a list of repo words under the projects folder" "  said"
cp "$T/repos.vdc" "$T/repos.json"
echo claude > "$OVR"
qreset
echo "buildbox:agy,mac" > "$(cfg_own wharf-runs/features)"   # a host that meets both, or enqueue refuses the run
DISPATCH_ARM="argon-high:2:$UNTIL:0" env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --needs mac > "$T/out" 2>&1
check "$(qentry)" "argon-high:2:$UNTIL:0 ['agy', 'mac'] agy,mac queued" "a carried argon-high word (a peer's, a retry's): --needs agy beside the typed ones"
qreset
DISPATCH_COIN=2 DISPATCH_COIN_ROADS=antigravity env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --needs mac > "$T/out" 2>&1
check "$(qentry | cut -d' ' -f1-4)" "argon-high:2:$UNTIL:1 ['agy', 'mac'] agy,mac" "an Argon draw for a run that needs mac: a builder host with agy and mac is fresh, so Argon"
qreset
echo "buildbox:agy" > "$(cfg_own wharf-runs/features)"; echo "laptop:mac" >> "$(cfg_own wharf-runs/features)"
DISPATCH_COIN=2 DISPATCH_COIN_ROADS=antigravity env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --needs mac > "$T/out" 2>&1; rc=$?
check "$rc|$(qentry | cut -d' ' -f1-2)" "0|opus-high:2:$UNTIL:1 ['mac']" "  no builder host meets the run's own needs: Opus, never a run no host may take"
has "$T/out" "fallback to opus-high: no host's features line names agy,mac" "  said"
qreset
DISPATCH_COIN=2 DISPATCH_COIN_ROADS=antigravity env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --pin here --why "local key" > "$T/out" 2>&1
check "$(qentry | cut -d' ' -f1-2)" "opus-high:2:$UNTIL:1 []" "  a run pinned to a host with no agy: Opus"
has "$T/out" "fallback to opus-high: buildbox: pinned to laptop" "  said"
qreset
# pin-needs-reason review-1, finding 9: the lander's fix round pins through its hop word, not --pin; the draw knows it
DISPATCH_COIN=2 DISPATCH_COIN_ROADS=antigravity DISPATCH_HOP=lander DISPATCH_HOST_PIN=1 DISPATCH_HOST_PIN_WHY="the lander's fix round: its cap" \
  env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --on here > "$T/out" 2>&1
check "$(qentry | cut -d' ' -f1-2)" "opus-high:2:$UNTIL:1 []" "  a lander round pinned here by its hop, a host with no agy: Opus"
has "$T/out" "fallback to opus-high: buildbox: pinned to laptop" "  said: the draw saw the pin"
qreset
echo "buildbox:agy" > "$(cfg_own wharf-runs/features)"
DISPATCH_ARM="argon-high:2:$UNTIL:0" env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --model-why "test: deliberate builder pin" --model claude-opus-5-5 > "$T/out" 2>&1
check "$(qentry | cut -d' ' -f1-2)" "None []" "a carried argon-high word with a typed --model: dropped, never holding the run for a builder host"
has "$T/out" "builder coin argon-high:2:$UNTIL:0 dropped — a --model or --effort was given" "  said"
qreset
DISPATCH_ARM="argon-high:2:$UNTIL:0" env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-sr --repo "$R" > "$T/out" 2>&1
# a sr-worker brief is on the class coin only while Claude weighs 0, and a builder host fires with no odds: its Argon
# word is kept as a gpt-big word is (arm_keep_gpt, `keeps`); `arm --repo` still asks the word's own weight
check "$(qentry | cut -d' ' -f1-2)" "argon-high:2:$UNTIL:0 ['agy']" "  and with a sr-worker brief, its GPT size's word: kept for an agy host"
qreset
cat > "$T/qstub" <<QS
import os, sys
if sys.argv[1:2] == ["enqueue"]:
    print("stub: the queue could not take it", file=sys.stderr); sys.exit(1)
os.execvp("python3", ["python3", "$B/dispatch-queue"] + sys.argv[1:])
QS
DISPATCH_QUEUE_BIN="$T/qstub" DISPATCH_COIN=2 DISPATCH_COIN_ROADS=antigravity env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" > "$T/out" 2>&1; rc=$?
check "$rc|$(armof "$(pl worker)")" "0|opus-high:2:$UNTIL:1" "an Argon draw the queue could not take: its Opus fallback as a one-shot, never a refused step"
has "$T/out" "the queue could not meet its agy, so its fallback opus-high:2:$UNTIL:1" "  said"
has "$T/out" "scheduling it as before, a one-shot" "  and scheduled"
check "$(grep -c '<string>--needs</string>' "$(pl worker)")" "0" "  the one-shot needs nothing"
qreset
qreset
echo "buildbox:agy" > "$(cfg_own wharf-runs/features)"
DISPATCH_COIN=2 DISPATCH_COIN_ROADS=antigravity env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --account-why "test: deliberate login pin" --account acct-x > "$T/out" 2>&1; rc=$?
check "$rc|$(qentry | cut -d' ' -f1-2)" "0|opus-high:2:$UNTIL:1 []" "an Argon coin with a Claude login and no host pin: its authorized Opus fallback, never an unclaimable entry"
has "$T/out" "the queue could not meet its agy, so its fallback opus-high:2:$UNTIL:1" "  the incompatible vendor/login combination is refused before enqueue"
check "$(git --git-dir="$T/q3.git" show refs/regatta/queue:queue/repo--worker.json | python3 -c 'import json,sys; e=json.load(sys.stdin); print(e["account"], repr(e["host"]))')" "acct-x ''" "  the fallback keeps the login without adding a host pin"
qreset
# a bound login is the primary on every host, no Claude constraint: the Argon draw stays (the landing review, 2026-11-15)
DISPATCH_COIN=2 DISPATCH_COIN_ROADS=antigravity env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --account bound > "$T/out" 2>&1; rc=$?
check "$rc|$(qentry | cut -d' ' -f2)" "0|['agy']" "an Argon coin with --account bound: the vendor arm stays, never its Opus fallback"
qreset
# a typed --needs agy keeps the Argon draw's need, so no Opus fallback: refused in its own words, never the cap's
# waiting ones, which stalls read as queued (login-pin-independent's finish review, 2026-11-12)
DISPATCH_COIN=2 DISPATCH_COIN_ROADS=antigravity env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --account-why "test: deliberate login pin" --account acct-x --needs agy > "$T/out" 2>&1; rc=$?
check "$rc:$(qentry):$(grep -c 'waits for a run to end' "$T/out")" "2::0" "a typed --needs agy with a Claude login and an Argon draw: refused, no entry, no waiting words"
has "$T/out" "refused for good — a vendor build cannot carry --account acct-x" "  in its own words"
qreset
# a typed --harness codex: its codex need is the harness's (--arm-need), so a pre-flight fallback to Claude drops it and
# a codex-only builder host never takes the Claude build alone; a caller's own --needs codex stays typed (S8's finish review)
echo "buildbox:codex" > "$(cfg_own wharf-runs/features)"
env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --harness codex > "$T/out" 2>&1; rc=$?
check "$rc|$(git --git-dir="$T/q3.git" show "refs/regatta/queue:$(git --git-dir="$T/q3.git" ls-tree -r --name-only refs/regatta/queue | grep '^queue/' | head -1)" 2>/dev/null | python3 -c 'import json, sys; e = json.load(sys.stdin); print(e.get("needs"), e.get("arm_need"))')" "0|['codex'] codex" \
  "a typed --harness codex: queued needing codex, named the harness's own"
qreset
env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --harness codex --needs codex > "$T/out" 2>&1; rc=$?
check "$rc|$(git --git-dir="$T/q3.git" show "refs/regatta/queue:$(git --git-dir="$T/q3.git" ls-tree -r --name-only refs/regatta/queue | grep '^queue/' | head -1)" 2>/dev/null | python3 -c 'import json, sys; e = json.load(sys.stdin); print(e.get("needs"), e.get("arm_need"))')" "0|['codex'] None" \
  "  a typed --needs codex beside it stays the caller's"
qreset
env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --harness codex --mode dnd > "$T/out" 2>&1; rc=$?
check "$rc" "2" "  a typed --mode dnd with --harness codex is refused: a vendor build hands no landing"
qreset
echo "buildbox:agy" > "$(cfg_own wharf-runs/features)"
# a one-shot carries the word and the typed needs alone; its fire adds the arm's need again
w=$(sched worker DISPATCH_COIN=2 DISPATCH_COIN_ROADS=antigravity)
check "$w|$(grep -c '<string>--needs</string>' "$(pl worker)")" "argon-high:2:$UNTIL:1|0" "an Argon one-shot's plist: the word, and no --needs (the fire adds the arm's)"
fire worker "$w"
check "$(qentry | cut -d' ' -f1-2)" "argon-high:2:$UNTIL:1 ['agy']" "  fired: queued needing agy, its builder host's"
check "$(git --git-dir="$T/q3.git" show "refs/regatta/queue:$(git --git-dir="$T/q3.git" ls-tree -r --name-only refs/regatta/queue | grep '^queue/' | head -1)" 2>/dev/null | python3 -c 'import json, sys; print(json.load(sys.stdin).get("arm_need"))')" "agy" \
  "  and agy named the arm's"
qreset
w=$(sched worker DISPATCH_COIN=2 DISPATCH_COIN_ROADS=antigravity -- --needs agy)
check "$(grep -o '<string>--needs</string><string>[^<]*</string>' "$(pl worker)")" "<string>--needs</string><string>agy</string>" "a one-shot whose own --needs is agy keeps it in its plist"
fire worker "$w" --needs agy
check "$(git --git-dir="$T/q3.git" show "refs/regatta/queue:$(git --git-dir="$T/q3.git" ls-tree -r --name-only refs/regatta/queue | grep '^queue/' | head -1)" 2>/dev/null | python3 -c 'import json, sys; e = json.load(sys.stdin); print(e.get("needs"), e.get("arm_need"))')" "['agy'] None" \
  "  fired: agy is the run's own, never the arm's (no re-draw drops it)"
qreset
w=$(sched worker DISPATCH_COIN=2 DISPATCH_COIN_ROADS=antigravity)
echo "laptop:mac" > "$(cfg_own wharf-runs/features)"   # the builder host left the features file before the fire
fire worker "$w"
check "$(qentry | cut -d' ' -f1-2)" "opus-high:2:$UNTIL:1 []" "an Argon one-shot fired when no host has agy: queued as its Opus fallback, never FAILED"
has "$H/fire-worker.log" "the queue could not meet its agy, so its fallback opus-high:2:$UNTIL:1" "  said in its log"
qreset
echo "buildbox:agy" > "$(cfg_own wharf-runs/features)"
# a peer that has not fetched the branch: no brief read here, so the carried word stays for the fire-time read
git -C "$R" push -q origin main:refs/heads/claude/laptop/2026-11-02-later 2>/dev/null
DISPATCH_ARM="argon-high:2:$UNTIL:0" "$B/dispatch" claude/laptop/2026-11-02-later --repo "$R" --at "$FUT 05:10" > "$T/out" 2>&1
check "$(armof "$(pl later)")|$(grep -c '<string>--needs</string>' "$(pl later)")" "argon-high:2:$UNTIL:0|0" \
  "a carried argon-high word for a branch not fetched here: kept for the fire-time read, and no --needs of the arm's in the plist"
qreset
rm -f "$(cfg_own wharf-runs/queue-repo)" "$ODK"
check "$(sched worker DISPATCH_ARM="argon-high:2:$UNTIL:0")" "" "a carried argon-high word with no queue home: dropped, never a one-shot here"
has "$T/out" "its arm needs a host with agy, and with no queue home here no host claims by its features" "  said"

echo "the sweep draws a vendor entry no host claimed again, as Opus"
cat > "$T/redraw.py" <<'PY'
import importlib.machinery, json, sys
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
u = sys.argv[2]
e = {"id": "x", "state": "queued", "repo": "repo", "branch": "claude/laptop/2026-11-02-worker", "needs": ["agy", "mac"],
     "args": ["--needs", "agy,mac", "--note", "n"], "env": {"DISPATCH_ARM": "argon-high:2:%s:0" % u, "DISPATCH_DEPTH": "0"},
     "put_at": 1000, "queued_at": 900, "arm_need": "agy"}
print(q.redraw_op("q:k", "k", e, 1000 + q.REDRAW_AGE - 1))
op = q.redraw_op("q:k", "k", e, 1000 + q.REDRAW_AGE)
f = op["fields"]
print(f["env"]["DISPATCH_ARM"], f["needs"], f["args"], f["redrawn_from"])
ents = {"k": dict(e)}
print(q.apply_op(ents, op), q.bad_args(ents["k"]))
print(q.apply_op({"k": dict(e, env={"DISPATCH_ARM": "argon-high:2:%s:1" % u})}, op))   # moved meanwhile: no write
e1 = dict(e, needs=["agy"], args=["--needs", "agy"])
print(q.redraw_op("q:k", "k", e1, 1000 + q.REDRAW_AGE)["fields"]["args"])   # its only need was the vendor's: no --needs left
# agy typed, not the arm's: Opus would still wait for that host, so it waits as typed; an env that is no mapping: none
print(q.redraw_op("q:k", "k", dict(e1, arm_need=None), 1000 + q.REDRAW_AGE), q.redraw_op("q:k", "k", dict(e, env=["x"]), 10 ** 9))
A = q.REDRAW_AGE
ef = dict(e, freed_at=1000 + 10 * A)   # its branch ran elsewhere until then
print(q.redraw_op("q:k", "k", ef, 1000 + 10 * A + 60), bool(q.redraw_op("q:k", "k", ef, 1000 + 11 * A)))
print(q.redraw_op("q:k", "k", dict(e, pinned_why="x"), 10 ** 9), q.redraw_op("q:k", "k", dict(e, running_on="buildbox"), 10 ** 9),
      q.redraw_op("q:k", "k", dict(e, requeued_from="buildbox", requeued_at=2000), 10 ** 9),   # its run started: Argon's
      q.redraw_op("q:k", "k", dict(e, host="buildbox", pin_kind="typed"), 10 ** 9))   # pinned: it waits for its host
op = q.redraw_op("q:k", "k", e, 10 ** 9)
ents = {"k": dict(e, state="queued", requeued_from="buildbox", requeued_at=5000, args=["--needs", "agy,mac", "--priority", "force"])}
print(q.apply_op(ents, op), ents["k"]["env"]["DISPATCH_ARM"])   # replayed from the outbox after a requeue: no write
ea = dict(e, after=[{"branch": "claude/laptop/2026-11-02-pre"}])
q._there = lambda p: True   # its repo is cloned here
q.after_holds = lambda *x, **y: "after claude/laptop/2026-11-02-pre: open"
print(q.redraw_op("q:k", "k", ea, 1000 + 10 * A))
q.after_holds = lambda *x, **y: None
st = q.redraw_op("q:k", "k", ea, 1000 + 10 * A)
print(st["fields"], "redraw" in st)
ea["after_clear_at"] = 1000 + 10 * A
print(q.redraw_op("q:k", "k", ea, 1000 + 11 * A - 1), bool(q.redraw_op("q:k", "k", ea, 1000 + 11 * A)))
for w in ("sonnet-high:1:%s:0" % u, "opus-high:2:%s:0" % u):
    print(q.redraw_op("q:k", "k", dict(e, env={"DISPATCH_ARM": w}), 10 ** 9))
st = {"repo": sys.argv[3], "branch": "claude/laptop/2026-11-02-worker", "model": "gemini-4-argon-high", "effort": "high",
      "arm": {"name": "argon-high", "model": "gemini-4-argon-high", "effort": "high", "coin": 2, "until": u, "forced": False, "agent": "antigravity"}}
r = q.entry_of_record(st, "laptop", 0)
print(r["env"]["DISPATCH_ARM"], r["needs"], q.bad_args(r), r.get("arm_need"))
PY
check "$(python3 "$T/redraw.py" "$B/dispatch-queue" "$UNTIL" "$R" 2>&1)" "None
opus-high:2:$UNTIL:0 ['mac'] ['--needs', 'mac', '--note', 'n'] argon-high:2:$UNTIL:0
(True, 'set') None
(False, 'moved')
[]
None None
None True
None None None None
(False, 'moved') argon-high:2:$UNTIL:0
None
{'after_clear_at': $((1000 + 10 * 1800))} False
None True
None
None
argon-high:2:$UNTIL:0 ['agy'] None agy" \
  "past REDRAW_AGE: Opus under Argon's coin, the arm's agy dropped (a typed one waits for its host, an env that is no mapping is left), the old word kept; aged from its run elsewhere ending and its --after hold clearing (stamped first), never while held, pinned or once its run started (a requeue), nor by an outbox replay after one, never a moved entry, a claude arm or a fallback; a requeued Argon run needs agy again"

cat > "$T/refused.py" <<'PY'
import importlib.machinery, sys
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
u = sys.argv[2]
e = {"id": "x", "state": "running", "repo": "repo", "branch": "claude/laptop/2026-11-02-worker", "needs": ["agy"],
     "args": ["--needs", "agy"], "env": {"DISPATCH_ARM": "argon-high:2:%s:0" % u, "DISPATCH_DEPTH": "0"},
     "put_at": 1000, "queued_at": 900, "arm_need": "agy", "session": "s", "started": 1100, "claimed_by": "buildbox",
     "claimed_at": 1100, "running_on": "buildbox", "job": "j"}
ents = {"k": e}
print(q.apply_op(ents, {"op": "refuse", "key": "k", "host": "buildbox", "at": 1200, "why": "refused for now"}),
      "started" in ents["k"], bool(q.redraw_op("q:k", "k", ents["k"], 10 ** 9)))
PY
check "$(python3 "$T/refused.py" "$B/dispatch-queue" "$UNTIL" 2>&1)" "(True, 'queued') False True" \
  "a vendor entry refused for now after its start ran nothing: started dropped, so the sweep may still re-draw it"

lane_out ) > "$T/lane1.out" 2>&1 & lane_on 1
# what the cases below are written for, as this span left it: vendor arms overridden to Claude, no queue home
echo claude > "$OVR"; rm -f "$(cfg_own wharf-runs/queue-repo)"
echo "the fire path: the odds again, the fallback recorded"
echo "opus-high=1,sonnet-high=2,argon-high=2,gpt-big=1,gpt-mid=1" > "$ODK"
clean
fire worker "argon-high:2:$UNTIL:0"
has "$T/claude.calls" "--model opus --effort high --permission-mode auto" "an argon-high word fired outside a builder home: Opus, its fallback"
has "$H/fire-worker.log" "fallback to Opus before any vendor turn" "  said in the log"
check "$(recof worker)" "{\"agent\": \"claude\", \"coin\": 2, \"effort\": \"high\", \"fallback\": true, \"forced\": false, \"model\": \"opus\", \"name\": \"opus-high\", \"until\": \"$UNTIL\"} fallback opus high" \
  "  the record's arm: Opus under Argon's coin, fallback"
check "$(python3 -c 'import json, sys
r = [json.loads(l) for l in open(sys.argv[1])]
print(len(r), *[(x["arm"], x["coin"], x["drawn"], x["agent"], x["fallback"], x["odds"]) for x in r])' "$ROWS" 2>&1)" "1 ('opus-high', 2, 'argon-high', 'claude', True, '1:2:2:1:1:0:0:0:0:0:0')" \
  "  its row: drawn argon-high, run by claude, fallback, the odds as rolled (omitted carbon-high 0), the pre-flight fallback excluded from samples"
clean
rm -f "$OVR"
fire worker "argon-high:2:$UNTIL:0"
check "$(cat "$T/claude.calls" 2>/dev/null | grep -c -- '--model opus')" "0" "the draw stands (no draw-override): an argon-high word whose pre-flight fails runs no Claude"
has "$H/fire-worker.log" "the draw stands" "  said in the log"
# park-prevention S3 (R4): a branch whose own name holds a confidential scope's name falls back at pre-flight, even while
# the draw stands: no vendor turn may read it (the fixture scope's name in the topic alone, its repos elsewhere)
seed qz-sealed-sync "Tier: worker"
echo '{"repos": {}, "scopes": {"open": {"repos": ["*"]}, "qz-sealed": {"repos": ["elsewhere"], "confidential": true}}}' > "$T/repos.json"
clean
for w in "gpt-big:3:$UNTIL:0" "argon-high:2:$UNTIL:0"; do
  : > "$H/fire-qz-sealed-sync.log"
  fire qz-sealed-sync "$w"
  check "$(grep -c -- '--model opus' "$T/claude.calls" 2>/dev/null)|$(grep -c 'the draw stands' "$H/fire-qz-sealed-sync.log")" "1|0" \
    "a ${w%%:*} word on a branch naming a confidential scope runs Claude though the draw stands (R4)"
done
cp "$T/open.json" "$T/repos.json"
echo claude > "$OVR"
clean
fire worker "opus-high:2:$UNTIL:0"
has "$T/claude.calls" "--model opus --effort high" "a fallback word (the draw's, or the sweep's) fires as Opus"
check "$(python3 -c 'import json, sys; r = json.loads(open(sys.argv[1]).readline()); print(r["fallback"], r["drawn"])' "$ROWS" 2>&1)" "True argon-high" "  its row says fallback"
rm -f "$ODK"
clean
fire worker "carbon-high:5:$UNTIL:0"
has "$T/claude.calls" "--model opus --effort high --permission-mode auto" "a carbon-high word under default odds fires Opus fallback outside a builder home"
check "$(python3 -c 'import json, sys
r = [json.loads(l) for l in open(sys.argv[1])]
print(len(r), *[(x["arm"], x["coin"], x["drawn"], x["agent"], x["fallback"], x["odds"]) for x in r])' "$ROWS" 2>&1)" "1 ('opus-high', 5, 'carbon-high', 'claude', True, '1:1:0:1:1:1:1:1:1:1:1')" \
  "  its row: drawn carbon-high, coin 5, default odds 1:1:0:1:1:1:1:1:1:1:1"
clean
: > "$H/fire-worker.log"
fire worker "argon-high:2:$UNTIL:0"
check "$(grep -c 'gives argon-high 0 now' "$H/fire-worker.log")" "0" \
  "a host with no builder-odds (a builder row holds none): the default never drops a carried argon-high word"
has "$T/claude.calls" "--model opus --effort high" "  it fires as Argon's word would (here its Opus fallback, no builder home)"
clean; rm -f "$OVR"; : > "$H/fire-worker.log"
fire worker "argon-high:2:$UNTIL:0"
check "$(grep -c 'gives argon-high 0 now' "$H/fire-worker.log")|$(grep -c 'the draw stands' "$H/fire-worker.log")" "0|1" \
  "  with draw-override none too: never dropped by the default, so no refuse-and-requeue loop on a builder row"
echo claude > "$OVR"
clean
echo "opus-high=1,sonnet-high=2,argon-high=0,gpt-big=1,gpt-mid=1,carbon-high=2" > "$ODK"
fire worker "argon-high:2:$UNTIL:0"
has "$H/fire-worker.log" "dropped — wharf-runs/builder-odds opus-high=1,sonnet-high=2,argon-high=0,gpt-big=1,gpt-mid=1,carbon-high=2 gives argon-high 0 now" \
  "  a written argon-high=0 (the owner's word) still drops an argon-high word at fire"
check "$(rowsof)" "0" "  no row for the dropped Argon word"
rm -f "$ODK"
clean
echo "opus-high=1,sonnet-high=0,argon-high=2" > "$ODK"
fire worker "sonnet-high:1:$UNTIL:0"
has "$T/claude.calls" "--model opus --effort high" "the drawn arm's weight 0 when it fires (the owner's kill switch): today's builder"
has "$H/fire-worker.log" "dropped — wharf-runs/builder-odds opus-high=1,sonnet-high=0,argon-high=2 gives sonnet-high 0 now" "  said"
check "$(rowsof)|$(recof worker | cut -d' ' -f1)" "0|null" "  no row, no arm on the record"
clean
echo "opus-high=x" > "$ODK"
fire worker "sonnet-high:1:$UNTIL:0"
has "$T/claude.calls" "--model opus --effort high" "odds that do not read at fire time: today's builder"
check "$(rowsof)" "0" "  no row"
rm -f "$ODK"

lane_copy 2; ( lane_in 2
echo "Codex: both dispatch roads, both sizes, and zero means never"
echo "$T/q3.git" > "$(cfg_own wharf-runs/queue-repo)"
qreset
echo "buildbox:codex" > "$(cfg_own wharf-runs/features)"
hostrow "$(date +%s)"
DISPATCH_COIN=3 env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-sr --repo "$R" > "$T/out" 2>&1
check "$(qentry | cut -d' ' -f1-2)" "gpt-big:3:$UNTIL:1 ['codex']" "a direct queue draw: GPT big needs codex"
qreset
w=$(sched worker DISPATCH_COIN=4)
check "$w" "gpt-mid:4:$UNTIL:1" "a one-shot draws GPT mid"
fire worker "$w"
check "$(qentry | cut -d' ' -f1-2)" "gpt-mid:4:$UNTIL:1 ['codex']" "  fired: queued with its codex need"
qreset
# the sr-worker size weights of 2026-11-23 pinned live: the owner's 2026-11-24 odds weigh an sr-worker's GPT mid 1, and
# the cases below are about a size never drawing the GPT arm it weighs 0 (the next pin, below, replaces this one)
echo "opus-high=4,gpt-big=2,carbon-high=1,hydrogen-high=1,hydrogen-xhigh=1" > "$(cfg_own wharf-runs/builder-odds-sr-worker)"
for spec in worker:gpt-mid sr:gpt-big; do
  qreset
  t=${spec%%:*}; arm=${spec#*:}
  # one GPT arm weighs per size, so the draw is that arm (a worker takes GPT big too since 2026-11-16)
  if [ "$t" = worker ]; then echo "0:0:0:0:1" > "$ODK"; else echo "0:0:0:1:1" > "$ODK"; fi
  env -u DISPATCH_LABEL "$B/dispatch" "claude/laptop/2026-11-02-$t" --repo "$R" --if-room > "$T/out" 2>&1
  check "$?" "2" "a drawn $arm refuses --if-room before enqueue"
  has "$T/out" "$arm — builder host buildbox fresh" "  the coin drew GPT with a fresh Codex host"
  has "$T/out" "takes no --if-room: it judges the Claude week" "  the refusal names the unrelated Claude budget"
  check "$(qentry)" "" "  no GPT entry carrying --if-room was queued"
done
qreset
fire worker "gpt-mid:4:$UNTIL:0" --if-room
check "$?" "2" "a carried GPT word refuses --if-room before the fire path's Claude week check"
has "$T/fire.out" "takes no --if-room: it judges the Claude week" "  the fire uses the same argument refusal"
check "$(qentry)" "" "  the refused fire enqueues nothing"
qreset
# chain-login-draw (2026-12-14): --next inherits no login, so login_free, lends_out and the inherited-label vendor refusal are gone
check "$(grep -cE 'login_free|lends_out|this session'\''s login .* rides on the step' "$B/dispatch")" "0" \
  "login inheritance and its dead vendor-arm drop code are removed from dispatch"
DISPATCH_COIN=3 env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --account-why "test: deliberate login pin" --account acct-x > "$T/out" 2>&1
check "$(git --git-dir="$T/q3.git" show "refs/regatta/queue:$(git --git-dir="$T/q3.git" ls-tree -r --name-only refs/regatta/queue | grep '^queue/' | head -1)" 2>/dev/null | python3 -c 'import json, sys; e = json.load(sys.stdin); a = e.get("args") or []; print(e.get("env", {}).get("DISPATCH_ARM", "").split(":")[0], "--account" in a and a[a.index("--account") + 1])')" "opus-high acct-x" \
  "  a typed --account on a GPT coin without a host pin takes its authorized Opus fallback"
qreset
for vendor in codex agy; do
  env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --account-why "test: deliberate login pin" --account acct-x --harness "$vendor" > "$T/out" 2>&1
  check "$?:$(qentry)" "2:" "a typed $vendor build with a Claude login is refused without an implicit fallback or an entry"
done
check "$(sched sr DISPATCH_COIN=3)" "gpt-big:3:$UNTIL:1" "Claude weights zero: a sr-worker/Opus brief draws GPT big"
check "$(sched worker DISPATCH_COIN=4)" "gpt-mid:4:$UNTIL:1" "  a worker brief draws GPT mid"
check "$(sched bullet-sr DISPATCH_COIN=4)" "gpt-big:3:$UNTIL:0" "  a bulleted sr-worker draws only GPT big, even with a forced mid coin"
check "$(sched bullet-worker DISPATCH_COIN=3)" "gpt-big:3:$UNTIL:1" "  a bulleted worker takes a forced GPT big coin: workers draw GPT big too (the owner, 2026-11-16)"
check "$(sched bullet-prin-arch DISPATCH_COIN=3)" "" "  a bulleted principal-architect tier stays off the coin"
check "$(sched prin-arch DISPATCH_COIN=3)" "" "  principal-architect stays off the coin"
check "$(sched bullet-prin DISPATCH_COIN=9)" "opus-xhigh:9:$UNTIL:1" "  a bulleted principal-worker draws even under zero Claude base weights"
check "$(sched prin DISPATCH_COIN=9)" "opus-xhigh:9:$UNTIL:1" "  principal-worker reads its own weights alone (1:1 under Claude-off base odds)"
echo "0:0:0:0:1" > "$ODK"
w=$(sched sr)
check "$w" "" "all eligible big arms zero: today's Claude builder, never mid"
check "$(sched worker DISPATCH_COIN=0)" "gpt-mid:4:$UNTIL:0" "even a forced zero-weight Claude arm is never drawn"
# the size weights of 2026-11-16 pinned live: the defaults weigh sr-worker Argon and worker Carbon 0 since the owner's
# 2026-11-17 "save Gemini tokens", and these cases are about how an Argon or Carbon word is drawn and kept for a size
echo "opus-high=4,argon-high=1,gpt-big=2,carbon-high=2" > "$(cfg_own wharf-runs/builder-odds-sr-worker)"
echo "opus-high=1,sonnet-high=2,argon-high=2,gpt-big=1,gpt-mid=2,carbon-high=1" > "$(cfg_own wharf-runs/builder-odds-worker)"
echo "0:0:2:0:1" > "$ODK"
check "$(sched sr)" "opus-high:2:$UNTIL:0" "Codex's big arm zero: a sr-worker draws Argon's coin, never mid (no agy host: its Opus fallback)"
check "$(sched worker DISPATCH_COIN=4 | cut -d: -f1)" "gpt-mid" "  a worker whose GPT arm still weighs may draw it (beside Argon, by its size's weights)"
echo "0:0:2:0:0" > "$ODK"
check "$(sched worker DISPATCH_COIN=4)" "opus-high:2:$UNTIL:0" "both GPT arms zero: a worker draws Argon's coin, even with a forced mid coin"
check "$(sched sr DISPATCH_COIN=0)" "opus-high:2:$UNTIL:0" "  a forced zero-weight Claude coin is never drawn: Argon's"
echo "buildbox:agy" > "$(cfg_own wharf-runs/features)"
hostrow "$(date +%s)"
check "$(sched sr)" "argon-high:2:$UNTIL:0" "  with a fresh agy host: a sr-worker draws Argon itself"
check "$(sched xhigh)" "argon-high:2:$UNTIL:0" "  so does an Opus xhigh brief, which only the GPT class puts on the coin"
qreset
env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-sr --repo "$R" > "$T/out" 2>&1
check "$(qentry | cut -d' ' -f1-2)" "argon-high:2:$UNTIL:0 ['agy']" "  a direct queue draw: Argon needs agy"
qreset
r=""; for w in argon-high:2:$UNTIL:0 carbon-high:5:$UNTIL:0 gpt-big:3:$UNTIL:0 opus-high:2:$UNTIL:0 opus-high:5:$UNTIL:0 gpt-mid:4:$UNTIL:0 sonnet-high:1:$UNTIL:0 opus-high:0:$UNTIL:0; do
  python3 "$B/buildercoin.py" keeps "$w" gpt-big; r="$r$?"
done
check "$r" "00000110" "keeps: a big brief keeps Argon, Carbon, its own size's GPT and Opus arms and vendor fallbacks; never mid or Sonnet"
r=""; for w in argon-high:2:$UNTIL:0 carbon-high:5:$UNTIL:0 gpt-big:3:$UNTIL:0 opus-high:2:$UNTIL:0 opus-high:5:$UNTIL:0 gpt-mid:4:$UNTIL:0 sonnet-high:1:$UNTIL:0 opus-high:0:$UNTIL:0; do
  python3 "$B/buildercoin.py" keeps "$w" gpt-mid; r="$r$?"
done
check "$r" "00000000" "  a worker brief keeps every arm (the owner, 2026-11-16)"
echo "opus-high=1,sonnet-high=2,argon-high=2,gpt-big=1,gpt-mid=1,carbon-high=2" > "$ODK"   # Claude weights above 0 at fire
clean; : > "$H/fire-sr.log"
fire sr "argon-high:2:$UNTIL:0"
check "$(grep -c 'not on the coin' "$H/fire-sr.log" "$T/fire.out" 2>/dev/null | awk -F: '{s+=$NF} END {print s+0}')" "0" \
  "  an Argon word drawn for a sr-worker is kept where it fires with Claude weights above 0"
check "$(qentry | cut -d' ' -f1-2)" "argon-high:2:$UNTIL:0 ['agy']" "  and queued for an agy host"
qreset
rm -f "$ODK"   # default 1:1:0:1:1:1:1:1:1:1: Carbon drawn for sr-worker kept at fire too
clean; : > "$H/fire-sr.log"
fire sr "carbon-high:5:$UNTIL:0"
check "$(qentry | cut -d' ' -f1-2)" "carbon-high:5:$UNTIL:0 ['agy']" "  a Carbon word drawn for a sr-worker is kept under default odds and queued for an agy host"
qreset
rm -f "$(cfg_own wharf-runs/builder-odds-sr-worker)" "$(cfg_own wharf-runs/builder-odds-worker)"
r=""; for w in argon-high:2:$UNTIL:0 carbon-high:5:$UNTIL:0; do python3 "$B/buildercoin.py" keeps "$w" gpt-big; r="$r$?"; done
check "$r" "10" "  the default size weights (the owner, 2026-11-17): a big brief keeps Carbon, never Argon"
r=""; for w in argon-high:2:$UNTIL:0 carbon-high:5:$UNTIL:0; do python3 "$B/buildercoin.py" keeps "$w" gpt-mid; r="$r$?"; done
python3 "$B/buildercoin.py" keeps "hydrogen-high:7:$UNTIL:0" gpt-mid; r="$r$?"
python3 "$B/buildercoin.py" keeps "neon-high:6:$UNTIL:0" gpt-mid; r="$r$?"
python3 "$B/buildercoin.py" keeps "hydrogen-xhigh:8:$UNTIL:0" gpt-mid; r="$r$?"
check "$r" "11000" "  a worker keeps both Hydrogens and Neon High, never Argon or Carbon (2026-12-05)"
r=""; for w in hydrogen-high:7:$UNTIL:0 hydrogen-xhigh:8:$UNTIL:0 neon-high:6:$UNTIL:0; do python3 "$B/buildercoin.py" keeps "$w" gpt-big; r="$r$?"; done
check "$r" "110" "  a big brief keeps Neon High, never either Hydrogen (2026-12-05)"
r=""; for s in gpt-big gpt-mid; do python3 "$B/buildercoin.py" keeps "opus-xhigh:9:$UNTIL:0" "$s"; r="$r$?"; done
check "$r" "01" "  and Opus xhigh a big brief alone, never a worker (the owner, 2026-11-24)"
r=""; for size in gpt-big gpt-mid; do python3 "$B/buildercoin.py" keeps "neon-xhigh:10:$UNTIL:0" "$size"; r="$r$?"; done
check "$r" "01" "  Neon xhigh takes an sr-worker brief alone, never a worker"
echo "buildbox:codex" > "$(cfg_own wharf-runs/features)"
hostrow "$(date +%s)"
echo "0:0:2:0:0" > "$ODK"
echo "1:0:0:1:1" > "$ODK"
check "$(sched sr DISPATCH_COIN=3)" "gpt-big:3:$UNTIL:1" "a positive Claude weight: a sr-worker still draws, GPT big at Codex's share"
check "$(sched sr DISPATCH_COIN=0)" "opus-high:0:$UNTIL:1" "  and Opus at Claude's"
check "$(sched worker DISPATCH_COIN=0)" "opus-high:0:$UNTIL:1" "  a worker draws Opus too, at 1 in its size's weights (the owner, 2026-11-16)"
echo "1:1:1:1:1:1" > "$ODK"
python3 "$B/buildercoin.py" draw "$R" --brief-class gpt-big > /dev/null 2> "$T/out"
has "$T/out" "gpt-big draws 3:0:0:1:1:1:0:0:0:0:0" "equal odds: a big brief draws Opus 3, GPT big 1, GPT mid 1, Carbon 1 (the owner, 2026-11-24; the 6 places omit both Hydrogens and Opus xhigh, 0)"
python3 "$B/buildercoin.py" draw "$R" --brief-class gpt-mid > /dev/null 2> "$T/out"
has "$T/out" "gpt-mid draws 1:2:0:1:2:0:0:0:0:0:0" "  a worker brief Opus 1, Sonnet 2, Argon 0, GPT big 1, GPT mid 2 (the 6 places omit Neon and Hydrogen, 0)"
echo "1:1:1:1:1:1:1:1" > "$ODK"
python3 "$B/buildercoin.py" draw "$R" --brief-class gpt-big > /dev/null 2> "$T/out"
has "$T/out" "gpt-big draws 3:0:0:1:1:1:2:0:0:0:0" "  8 places: a big brief draws Neon High, never Hydrogen; newer arms weigh 0"
echo "1:1:1:1:1:1:1:1:1" > "$ODK"
python3 "$B/buildercoin.py" draw "$R" --brief-class gpt-mid > /dev/null 2> "$T/out"
has "$T/out" "gpt-mid draws 1:2:0:1:2:0:1:1:1:0:0" "  9 places: a worker draws Neon High and both Hydrogens (2026-12-05)"
python3 "$B/buildercoin.py" draw "$R" --brief-class gpt-big > /dev/null 2> "$T/out"
has "$T/out" "gpt-big draws 3:0:0:1:1:1:2:0:0:0:0" "  a big brief draws Neon High; missing Opus xhigh and Neon xhigh weigh 0"
echo "1:1:1:1:1:1:1:1:1:1" > "$ODK"
python3 "$B/buildercoin.py" draw "$R" --brief-class gpt-mid > /dev/null 2> "$T/out"
has "$T/out" "gpt-mid draws 1:2:0:1:2:0:1:1:1:0:0" "  and with every place weighed, a worker brief never draws Opus xhigh (the owner, 2026-11-24)"
python3 "$B/buildercoin.py" draw "$R" --brief-class gpt-big > /dev/null 2> "$T/out"
has "$T/out" "gpt-big draws 3:0:0:1:1:1:2:0:0:1:0" "  ten places: a big brief draws Neon High 2, Opus xhigh 1, but omitted Neon xhigh 0"
echo "1:1:1:1:1:1:1:1:1:1:1" > "$ODK"
python3 "$B/buildercoin.py" draw "$R" --brief-class gpt-big > /dev/null 2> "$T/out"
has "$T/out" "gpt-big draws 3:0:0:1:1:1:2:0:0:1:1" "eleven places: a big brief draws Neon xhigh 1 too"
echo "opus-high=1,gpt-big=3" > "$(cfg_own wharf-runs/builder-odds-sr-worker)"
python3 "$B/buildercoin.py" draw "$R" --brief-class gpt-big > /dev/null 2> "$T/out"
has "$T/out" "gpt-big draws 1:0:0:3:0:0" "  the size key replaces SIZE_ODDS live, no build (the owner, 2026-11-16)"
r=""; for w in opus-high:0:$UNTIL:0 argon-high:2:$UNTIL:0 gpt-big:3:$UNTIL:0; do python3 "$B/buildercoin.py" keeps "$w" gpt-big; r="$r$?"; done
check "$r" "010" "  and keeps reads it at fire: Argon at 0 no longer takes a sr-worker brief"
echo "opus-high=x" > "$(cfg_own wharf-runs/builder-odds-sr-worker)"
python3 "$B/buildercoin.py" draw "$R" --brief-class gpt-big > /dev/null 2> "$T/out"
has "$T/out" "gpt-big draws 3:0:0:1:1:1:2:0:0:1:1 (wharf-runs/builder-odds-sr-worker says" "  a value that does not read falls back to SIZE_ODDS, and says so"
echo "sonnet-high=1" > "$ODK"
python3 "$B/buildercoin.py" draw "$R" --brief-class gpt-big > /dev/null 2> "$T/out"
has "$T/out" "a gpt-big brief draws 0 on every arm wharf-runs/builder-odds weighs (wharf-runs/builder-odds-sr-worker says" "  odds its size zeroes name the size key's own why, the unreadable value's included"
echo "opus-high=0,sonnet-high=1" > "$(cfg_own wharf-runs/builder-odds-worker)"; echo "opus-high=1" > "$ODK"
python3 "$B/buildercoin.py" draw "$R" --brief-class gpt-mid > /dev/null 2> "$T/out"
has "$T/out" "a gpt-mid brief draws 0 on every arm wharf-runs/builder-odds weighs (wharf-runs/builder-odds-worker opus-high=0,sonnet-high=1)" "  and a live zero"
echo "1:1:1:1:1:1" > "$ODK"
rm -f "$(cfg_own wharf-runs/builder-odds-sr-worker)" "$(cfg_own wharf-runs/builder-odds-worker)"
rm -f "$ODK"

echo "Argon and Carbon: inherited landing modes are dropped, sized 6-weight odds draw Carbon, and dry-run names each arm's model"
qreset
echo "opus-high=1,sonnet-high=2,argon-high=2,gpt-big=1,gpt-mid=1,carbon-high=2" > "$ODK"
argon_size   # a worker brief's size weights hold Argon 0 by default
echo "buildbox:agy" > "$(cfg_own wharf-runs/features)"
hostrow "$NOW"
DISPATCH_MODE=dnd DISPATCH_COIN=2 env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --next > "$T/out" 2>&1
k=$(git --git-dir="$T/q3.git" ls-tree -r --name-only refs/regatta/queue | grep '^queue/' | head -1)
check "$(git --git-dir="$T/q3.git" show "refs/regatta/queue:$k" | python3 -c 'import json,sys; e=json.load(sys.stdin); print(e["env"].get("DISPATCH_ARM"), e["env"].get("DISPATCH_MODE"), e.get("mode"))')" \
  "argon-high:2:$UNTIL:1 default default" "an Argon queue entry inherits no dnd that a builder host cannot claim"
qreset
w=$(sched worker DISPATCH_MODE=dnd DISPATCH_COIN=2 DISPATCH_LABEL=org.example.claude.dispatch.repo.parent)
check "$w" "argon-high:2:$UNTIL:1" "the one-shot still draws Argon"
check "$(python3 -c 'import plistlib,sys; print(plistlib.load(open(sys.argv[1],"rb"))["EnvironmentVariables"].get("DISPATCH_MODE"))' "$(pl worker)")" \
  "default" "the one-shot plist inherits no dnd either"
rm -f "$ODK" "$(cfg_own wharf-runs/builder-odds-worker)"
qreset
DISPATCH_MODE=dnd DISPATCH_COIN=5 env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-sr --repo "$R" --next > "$T/out" 2>&1
k=$(git --git-dir="$T/q3.git" ls-tree -r --name-only refs/regatta/queue | grep '^queue/' | head -1)
check "$(git --git-dir="$T/q3.git" show "refs/regatta/queue:$k" | python3 -c 'import json,sys; e=json.load(sys.stdin); print(e["env"].get("DISPATCH_ARM"), e["env"].get("DISPATCH_MODE"), e.get("mode"), e.get("needs"))')" \
  "carbon-high:5:$UNTIL:1 default default ['agy']" "under default odds, coin 5 queues carbon-high for a sr-worker, needing agy, and drops inherited dnd"
qreset
w=$(sched sr DISPATCH_MODE=dnd DISPATCH_COIN=5 DISPATCH_LABEL=org.example.claude.dispatch.repo.parent)
check "$w|$(python3 -c 'import plistlib,sys; print(plistlib.load(open(sys.argv[1],"rb"))["EnvironmentVariables"].get("DISPATCH_MODE"))' "$(pl sr)")" \
  "carbon-high:5:$UNTIL:1|default" "  one-shot draws carbon-high under default odds and drops inherited dnd"
echo "0:0:0:0:0:2" > "$ODK"
check "$(sched sr)|$(sched worker)" "carbon-high:5:$UNTIL:0|" \
  "six positional weights (0:0:0:0:0:2): Claude and Codex off, a sr-worker draws Carbon, a worker nothing (its size weighs Carbon 0)"
rm -f "$ODK"
DISPATCH_ARM="carbon-high:5:$UNTIL:0" DISPATCH_LABEL=org.example.claude.dispatch.repo.worker.q1 "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --dry-run > "$T/dry-c" 2>&1
has "$T/dry-c" "DRY RUN: would run_vendor carbon-high:5:$UNTIL:0" "dispatch --dry-run on carbon-high names the arm"
has "$T/dry-c" "with gemini-4-carbon-high high, needs agy" "  and runs gemini-4-carbon-high with needs agy"
echo "opus-high=1,sonnet-high=2,argon-high=2,gpt-big=1,gpt-mid=1,carbon-high=2" > "$ODK"
DISPATCH_ARM="argon-high:2:$UNTIL:0" DISPATCH_LABEL=org.example.claude.dispatch.repo.worker.q1 "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --dry-run > "$T/dry-a" 2>&1
has "$T/dry-a" "with gemini-4-argon-high high, needs agy" "  while argon-high still runs gemini-4-argon-high when weighted"
rm -f "$ODK"
# google-models S3: a Neon or Hydrogen word reaches the agy road (vendor_pending, vendor_kind=agy, its own id), never a
# Claude run handed a Gemini id, which a word missed in one of dispatch's vendor case lists would be
echo "opus-high=1,sonnet-high=2,argon-high=0,gpt-big=1,gpt-mid=1,carbon-high=2,neon-high=1,hydrogen-high=1" > "$ODK"
for w in "neon-high:6:$UNTIL:0" "hydrogen-high:7:$UNTIL:0"; do
  DISPATCH_ARM="$w" DISPATCH_LABEL=org.example.claude.dispatch.repo.worker.q1 "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --dry-run > "$T/dry-n" 2>&1
  has "$T/dry-n" "DRY RUN: would run_vendor $w in " "dispatch --dry-run on ${w%%:*} names the arm: the vendor road"
  has "$T/dry-n" "with gemini-4-${w%%-high:*}-high high, needs agy" "  and runs gemini-4-${w%%-high:*}-high with needs agy"
  check "$(grep -c 'would fetch\|--model gemini' "$T/dry-n")" "0" "  never Claude's road with a Gemini id"
done
rm -f "$ODK"
# hydrogen-xhigh: its word reaches the agy road too, at its -xhigh id and effort xhigh (the arm's pair), under the default
# odds (no live value) and for the sr-worker brief the owner gave it, never a Claude run
w="hydrogen-xhigh:8:$UNTIL:0"
DISPATCH_ARM="$w" DISPATCH_LABEL=org.example.claude.dispatch.repo.sr.q1 "$B/dispatch" claude/laptop/2026-11-02-sr --repo "$R" --dry-run > "$T/dry-x" 2>&1
has "$T/dry-x" "DRY RUN: would run_vendor $w in " "dispatch --dry-run on hydrogen-xhigh names the arm: the vendor road"
has "$T/dry-x" "with gemini-4-hydrogen-xhigh xhigh, needs agy" "  and runs gemini-4-hydrogen-xhigh at xhigh with needs agy"
check "$(grep -c 'would fetch\|--model gemini\|hydrogen-high' "$T/dry-x")" "0" "  never Claude's road with a Gemini id, nor Hydrogen High's id"
w="neon-xhigh:10:$UNTIL:0"
DISPATCH_ARM="$w" DISPATCH_LABEL=org.example.claude.dispatch.repo.sr.q1 "$B/dispatch" claude/laptop/2026-11-02-sr --repo "$R" --dry-run > "$T/dry-nx" 2>&1
has "$T/dry-nx" "DRY RUN: would run_vendor $w in " "dispatch carries coin 10 onto the vendor road"
has "$T/dry-nx" "with gemini-4-neon-xhigh xhigh, needs agy" "  Neon xhigh keeps its own id, effort and agy need"
check "$(sched sr DISPATCH_COIN=10)" "neon-xhigh:10:$UNTIL:1" "a fresh sr-worker draw carries coin 10 through dispatch into its one-shot"
# opus-xhigh: Claude's road at Opus xhigh, never run_vendor or an agy need, under the default odds
w="opus-xhigh:9:$UNTIL:0"
DISPATCH_ARM="$w" DISPATCH_LABEL=org.example.claude.dispatch.repo.sr.q1 "$B/dispatch" claude/laptop/2026-11-02-sr --repo "$R" --dry-run > "$T/dry-o" 2>&1
has "$T/dry-o" "--model opus --effort xhigh (builder coin $w)" "dispatch --dry-run on opus-xhigh runs Claude at opus, xhigh"
check "$(grep -c 'run_vendor\|needs agy\|--model gemini' "$T/dry-o")" "0" "  never the vendor road"
# a typed agy build with no model follows Claude's tier (the owner, 2026-12-22): Hydrogen for Sonnet's, Neon for Opus's
seed landing "$(printf 'Tier: worker\n\n## Fix round 2026-12-22\n\nReview: landing antigravity 1234567890ab')"
seed parked "$(printf 'Tier: worker\n\n## Build fix round 2026-12-22\n\nfix each finding below')"
seed cut "$(printf 'Tier: worker\n\n## Build fix round 2026-12-22\n\nfix\n\n### D1 — go on?\n\n## Continue from here (requeued from laptop, 21:00)\n\nread the commits')"
for c in "worker gemini-4-hydrogen-high" "sonnet gemini-4-hydrogen-high" "sr gemini-4-neon-high" "plain gemini-4-neon-high" \
         "landing gemini-4-neon-high" "parked gemini-4-neon-high" "cut gemini-4-neon-high"; do
  DISPATCH_LABEL="org.example.claude.dispatch.repo.${c%% *}.q1" "$B/dispatch" "claude/laptop/2026-11-02-${c%% *}" --repo "$R" --harness agy --dry-run > "$T/dry-h" 2>&1
  has "$T/dry-h" "with ${c#* } high, needs agy" "  and --harness agy on the ${c%% *} brief defaults to ${c#* }"
done

lane_out ) > "$T/lane2.out" 2>&1 & lane_on 2
rm -f "$(cfg_own wharf-runs/builder-odds-worker)"   # as this span left it, for the cases below
echo "coin-fixes: a row says whether its run started, and a step keeps its first started arm"
# no queue home and the default odds, the key on and the registry open: each case below sets what it needs
rm -f "$(cfg_own wharf-runs/queue-repo)" "$ODK"; echo "until $UNTIL" > "$KEY"; cp "$T/open.json" "$T/repos.json"; clean
echo claude > "$OVR"   # the owner's override: a kept vendor arm with no builder host runs as its Opus fallback (case 9)
SG=$(python3 "$B/buildercoin.py" step-grammar)
check "$SG" "kept:[A-Za-z0-9-]{1,64}|new|redrawn:(odds0|confidential)" "the step's grammar: kept from a session, new, or redrawn and why"
check "$(grep -c -F -- "[[ \"\$arm_step\" =~ ^($SG)\$ ]]" "$B/dispatch")" "2" "  dispatch's two tests (a carried step, the draw's) are the grammar, word for word"
check "$(grep -c -F -- "ARM_STEP = re.compile(r\"$SG\")" "$B/dispatch-queue")" "1" "  dispatch-queue's ARM_STEP is the grammar"
cat > "$T/step.py" <<'PY'
import argparse, datetime, json, os, sys
sys.path.insert(0, sys.argv[1]); import buildercoin as c
R, U, ODK = os.path.realpath(sys.argv[2]), sys.argv[3], sys.argv[4]
# rows are dated yesterday, not a fixed day: shippable() drops rows older than SHIP_DAYS, so a fixed date ages out
DAY = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
br = "claude/laptop/2026-11-02-worker"
path = os.path.join(c.LOGS, c.ROTATION_LOG)
def put(*rs):
    os.makedirs(c.LOGS, exist_ok=True)
    with open(path, "w") as f:
        for r in rs:
            f.write(json.dumps(r) + "\n")
def row(ts, sid, arm="sonnet-high", coin=1, never=None, step=None, kept=None, fb=False, branch=br, primary=R):
    return {"ts": "%sT10:00:%02dZ" % (DAY, ts), "host": "laptop", "repo": "repo", "primary": primary, "branch": branch,
            "session": sid, "arm": arm, "coin": coin, "forced": False, "until": U, "fallback": fb, "never_started": never,
            "step": step, "kept_from": kept}
os.environ["DISPATCH_COIN"] = "0"   # a fresh draw lands on opus-high, forced
def d(**k):
    w, s, why = c.draw(R, branch=br, **k)
    return "%s %s" % (w, s)
put(row(1, "s-first"))
print("1", d())
print("2", d(fresh=True))
put(row(1, "s-first"), row(2, "s-dead", arm="opus-high", coin=0, never=True))
print("3", d())
put(row(1, "s-dead", never=True))
print("4", d())
put(row(1, "s-first"), row(2, "s-next", never=True, step="new"))
print("5", d())
put(row(1, "s-first"), row(2, "s-second", kept="s-first", step="kept"))
print("6", d())
put(row(1, "s-other", branch=br + "-x"), row(2, "s-there", primary="/elsewhere/repo2"))
print("7", d())
put(row(1, "s-first"))
open(ODK, "w").write("opus-high=1,sonnet-high=0\n")
print("8", d())
os.remove(ODK)
put(row(1, "s-gpt", arm="opus-high", coin=3, fb=True))   # a step whose run fell back keeps its vendor arm
print("9", d())
os.environ["CLAUDE_REPOS_JSON"] = sys.argv[5]   # a confidential scope that draws: never a kept vendor arm
print("10", d())
os.environ["CLAUDE_REPOS_JSON"] = sys.argv[6]
gate, c.vendor_wall = c.vendor_wall, lambda p, conf: c.GUARDED   # the vendor step again, in a guarded repo
print("16", d())
put(row(1, "s-ran", arm=c.ARMS[3][0], coin=3))   # one whose run was the vendor's own
print("18", d())
put(row(1, "s-first"))
print("17", d())
c.vendor_wall = gate
def wr(sid, started="", step=""):
    a = argparse.Namespace(repo=R, branch=br, topic="worker", session=sid, account="", queue="", brief="", started=started, step=step)
    why = c.write_row(c.arm_of("sonnet-high:1:%s:0" % U), a)
    r = c.read_jsonl(path)[-1]
    return "%s %s %s %s %s" % (why, r["never_started"], r["kept_from"], r["step"], r["kept_why"])
print("11", wr("s-retry"))
print("12", wr("s-never", started="0"))
print("13", wr("s-busy", started="1", step="kept:s-first"))
print("14", wr("s-redrawn", started="1", step="redrawn:odds0"))
print("15", wr("s-new", started="1", step="new"))
# work-sizing S10: the row takes the work of the session's own run record, whichever road writes it
runs = os.path.join(c.LOGS, "run-seed-runs"); os.makedirs(runs, exist_ok=True)
def ran(sid, n, oid, **kw):
    w = oid and {"version": 1, "original_id": oid * 24, "bundle_id": oid * 24, "kind": "task", "members": ["unspecified"]}
    with open(os.path.join(runs, "%d-repo.worker.%s.json" % (n, sid[:8])), "w") as f:
        json.dump(dict(kw, session=sid, repo=R, work=w), f)
def links(sid, started="1", end=None):
    a = argparse.Namespace(repo=R, branch=br, topic="worker", session=sid, account="", queue="", brief="", started=started,
                           step="new", end=end)
    c.write_row(c.arm_of("sonnet-high:1:%s:0" % U), a)
    r = c.read_jsonl(path)[-1]
    return " ".join("%s=%s" % (k, str(r[k])[:5]) for k in ("original_id", "fix_kind", "fix_blob", "build_tip") if k in r) or "-"
ran("w-claude", 1, "a", fix_kind="build", fix_blob="b" * 40)
ran("w-null", 1, None); ran("w-two", 1, "a"); ran("w-two", 2, "c")
print("19", links("w-claude"), "|", links("w-claude", started="0"))
print("20", links("w-claude", end={"tip": "d" * 40, "started": 1}), "|", links("w-claude", end={"tip": None, "outcome": "failed"}))
print("21", links("w-null"), "|", links("w-none"), "|", links("w-two"))
PY
python3 "$T/step.py" "$B" "$R" "$UNTIL" "$ODK" "$T/ap.json" "$T/repos.json" > "$T/step.out" 2>&1
sl() { sed -n "s/^$1 //p" "$T/step.out"; }
check "$(sl 1)" "sonnet-high:1:$UNTIL:0 kept:s-first" "a draw for a step that started on Sonnet keeps Sonnet, kept from its session, whatever the coin would say"
check "$(sl 2)" "opus-high:0:$UNTIL:1 new" "  --fresh (a --next) draws its own coin: a new step"
check "$(sl 3)" "sonnet-high:1:$UNTIL:0 kept:s-first" "  a newer draw that never started is passed over: the step keeps its started arm"
check "$(sl 4)" "opus-high:0:$UNTIL:1 None" "  a step whose only draw never started draws afresh: a never-started draw does not stick"
check "$(sl 5)" "opus-high:0:$UNTIL:1 None" "  a --next's draw that never started ends the walk: the new step has no arm yet, never the step before's"
check "$(sl 6)" "sonnet-high:1:$UNTIL:0 kept:s-first" "  a run kept from the first keeps naming the first session"
check "$(sl 7)" "opus-high:0:$UNTIL:1 None" "  another branch's or another repo's row is no step of this one"
check "$(sl 8)" "opus-high:0:$UNTIL:1 redrawn:odds0" "  a kept arm the odds weigh 0 now: a fresh coin, said as redrawn"
check "$(sl 9)" "opus-high:3:$UNTIL:0 kept:s-gpt" "  a step whose run fell back keeps its vendor arm's coin (no builder host: its Opus fallback again)"
check "$(sl 10)" "opus-high:0:$UNTIL:1 redrawn:confidential" "  a confidential scope never keeps a vendor arm: a fresh coin, said"
check "$(sl 18)" "opus-high:0:$UNTIL:1 redrawn:confidential" "  nor does a guarded repo, under the same word"
check "$(sl 16)" "opus-high:3:$UNTIL:0 kept:s-gpt" "  whose step that ran as the arm's Opus fallback keeps that Opus"
check "$(sl 17)" "sonnet-high:1:$UNTIL:0 kept:s-first" "  whose Claude arm is kept as any step's"
check "$(sl 11)" "None None s-first kept None" "a carried word with no step (helm's retry, a requeue op) is judged at its row: kept when the step's arm is its coin"
check "$(sl 12)" "None True None None None" "a never-started row is marked so and keeps no step"
check "$(sl 13)" "None False s-first kept None" "a started row with its step's word says kept and from whom"
check "$(sl 14)" "None False None redrawn odds0" "  a redrawn one says why"
check "$(sl 15)" "None False None new None" "  a --next's says new"
W19="original_id=aaaaa fix_kind=build fix_blob=bbbbb"
check "$(sl 19)" "$W19 | $W19" "a run's row names the work and the fix round its own record holds, one that never started too"
check "$(sl 20)" "$W19 build_tip=ddddd | $W19" "  a vendor end's the commit it ended on beside them, where it has one"
check "$(sl 21)" "- | - | original_id=None" "  null work and no record leave it out; a session whose records disagree says unknown"
grep -q Traceback "$T/step.out" && { echo "  FAIL the step cases crashed"; sed 's/^/         | /' "$T/step.out" | head -20; fails=$((fails+1)); }

echo "the watcher writes a visible run's row once its start is known (dispatch-rc's coin_row)"
check "$(awk '/^run_rc\(\)/ {r=1} r && /arm_row/ {n++} r && /^}/ {r=0} END {print n+0}' "$B/dispatch")" "0" "run_rc writes no coin row at the start"
check "$(grep -cE '^ +coin_row\(path, st, ' "$B/dispatch-rc")" "4" "  the watcher writes it at busy, at claude's end before busy, at an --end before busy, and at the start wait's end"
cat > "$T/coinrow.py" <<'PY'
import importlib.machinery as m, importlib.util as u, json, os, sys
l = m.SourceFileLoader("d", sys.argv[1]); d = u.module_from_spec(u.spec_from_loader("d", l)); l.exec_module(d)
d.say = lambda msg: print("said:", msg)
T, R, U = sys.argv[2], sys.argv[3], sys.argv[4]
rows = os.path.join(os.environ["HOME"], "Library", "Logs", "claude-weekly", "builder-rotation.jsonl")
def rec(name, **kw):
    p = os.path.join(T, name + ".run.json")
    st = dict({"mode": "rc", "session": name + "-0000", "repo": R, "branch": "claude/laptop/2026-11-02-worker", "topic": "worker",
               "arm": {"name": "sonnet-high", "model": "claude-sonnet-5-5", "effort": "high", "coin": 1, "until": U, "forced": False},
               "arm_brief": "gpt-mid"}, **kw)
    json.dump(st, open(p, "w"))
    return p, st
def last():
    with open(rows) as f:
        r = [json.loads(x) for x in f][-1]
    return r
p, st = rec("dead")
d.coin_row(p, st, False)
r = last()
print("A", r["session"], r["never_started"], r["brief_class"], d.load(p)["coin_row"])
d.coin_row(p, st, True)
print("B", sum(1 for _ in open(rows)))
p, st = rec("busy", arm_step="kept:s-first")
d.coin_row(p, st, True)
r = last()
print("C", r["session"], r["never_started"], r["kept_from"], r["step"])
p, st = rec("probe", probe=1)
d.coin_row(p, st, True)
p, st = rec("noarm"); st.pop("arm"); json.dump(st, open(p, "w"))
d.coin_row(p, st, True)
print("D", sum(1 for _ in open(rows)))
PY
rm_own "$ROWS" 2>/dev/null
python3 "$T/coinrow.py" "$B/dispatch-rc" "$T" "$R" "$UNTIL" > "$T/coinrow.out" 2>&1
cl() { sed -n "s/^$1 //p" "$T/coinrow.out"; }
check "$(cl A)" "dead-0000 True gpt-mid never" "a run that never started: its row says never_started, keeps its brief's class, and the record says the row is written"
check "$(cl B)" "1" "  once a run: a later call writes no second row"
check "$(cl C)" "busy-0000 False s-first kept" "a run that turned busy: never_started false, its step's word from the record"
check "$(cl D)" "2" "  a probe, or a run with no arm, writes none"
grep -q "Traceback\|said:" "$T/coinrow.out" && { echo "  FAIL coin_row said or crashed"; sed 's/^/         | /' "$T/coinrow.out" | head -20; fails=$((fails+1)); }

echo "a step's arm rides every road: the one-shot, the fire, the record and the row"
clean
printf '%s\n' "{\"ts\": \"${PAST}T10:00:01Z\", \"host\": \"laptop\", \"repo\": \"repo\", \"primary\": \"$(cd "$R" && pwd -P)\", \"branch\": \"claude/laptop/2026-11-02-worker\", \"session\": \"s-first\", \"arm\": \"sonnet-high\", \"coin\": 1, \"forced\": false, \"until\": \"$UNTIL\", \"fallback\": false, \"never_started\": false}" > "$T/row1"
mkdir -p "${ROWS%/*}"; cp "$T/row1" "$ROWS"
check "$(sched worker DISPATCH_COIN=0)" "sonnet-high:1:$UNTIL:0" "a one-shot of a step that started on Sonnet carries Sonnet, whatever the coin"
check "$(sed -n 's/.*<key>DISPATCH_ARM_STEP<\/key><string>\([^<]*\)<\/string>.*/\1/p' "$(pl worker)")" "kept:s-first" "  and the step's word beside it"
has "$T/out" "the step's arm, kept: sonnet-high, first started in session s-first" "  said"
check "$(sched worker DISPATCH_COIN=0 DISPATCH_ARM_STEP=new)" "opus-high:0:$UNTIL:1" "a plain dispatch told DISPATCH_ARM_STEP=new (helm's S2: the next step) draws its own coin"
: > "$T/env.calls"
env DISPATCH_LOG="$H/fire-step.log" DISPATCH_LABEL="org.example.claude.dispatch.repo.worker.000000000000" DISPATCH_ARM="sonnet-high:1:$UNTIL:0" DISPATCH_ARM_STEP=kept:s-first \
  "$B/dispatch" claude/laptop/2026-11-02-worker --repo "$R" --headless > "$T/fire.out" 2>&1
check "$(python3 -c 'import glob, json, sys
d = [json.load(open(p)) for p in sorted(glob.glob(sys.argv[1] + "/*.worker.*.json"))][-1]
print(d.get("arm_step"), d.get("arm_brief"))' "$RUNS" 2>&1)" "kept:s-first gpt-mid" "the fire's record keeps the step's word and the brief's class (the watcher's row reads them)"
check "$(python3 -c 'import json, sys
r = [json.loads(l) for l in open(sys.argv[1])][-1]
print(r["arm"], r["kept_from"], r["step"], r["never_started"])' "$ROWS" 2>&1)" "sonnet-high s-first kept None" "  a headless run's row, at its start: kept from the first session, its start not known"
check "$(grep -c '^DISPATCH_ARM_STEP=' "$T/env.calls")" "0" "  the session never sees DISPATCH_ARM_STEP"

echo "the queue carries the step's word, and a requeue goes on from the step's first started session"
cat > "$T/rqs.py" <<'PY'
import importlib.machinery, sys
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
w, R = sys.argv[2], sys.argv[3]
arm = {"name": "sonnet-high", "model": "claude-sonnet-5-5", "effort": "high", "coin": 1, "until": w, "forced": False}
base = {"repo": R, "branch": "claude/laptop/2026-11-02-worker", "model": "claude-sonnet-5-5", "effort": "high", "arm": arm, "session": "s-cut"}
for extra in ({"coin_row": "started"}, {"coin_row": "never"}, {"arm_step": "kept:s-first", "coin_row": "started"}, {"mode": "headless"}, {"arm_step": "new"}):
    e = q.entry_of_record(dict(base, **extra), "laptop", 0)
    print(e["env"].get("DISPATCH_ARM_STEP"))
good = {"env": {"DISPATCH_ARM": "sonnet-high:1:%s:0" % w, "DISPATCH_ARM_STEP": "kept:s-first"}}
print(q.ARM_STEP.fullmatch("kept:s-first") is not None, q.ARM_STEP.fullmatch("kept:a b") is None, q.ARM_STEP.fullmatch("redrawn:x") is None)
PY
check "$(python3 "$T/rqs.py" "$B/dispatch-queue" "$UNTIL" "$R" 2>&1 | tr '\n' ' ')" "kept:s-cut None kept:s-first kept:s-cut None True True True " \
  "a requeued coin run: kept from its own session once it started (or headless), from the record's kept one, and none for a run that never started"
check "$(grep -c 'if k == "DISPATCH_ARM_STEP" and not (ARM_STEP.fullmatch(str(v)) and (e.get("env") or {}).get("DISPATCH_ARM")):' "$B/dispatch-queue")" "1" \
  "  an entry's step word is refused without its arm, or off the grammar (bad_args)"

cat > "$T/rqv.py" <<'PY'
import importlib.machinery, os, sys
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
w, R = sys.argv[2], sys.argv[3]
arm = {"name": "sonnet-high", "model": "claude-sonnet-5-5", "effort": "high", "coin": 1, "until": w, "forced": False}
st = {"repo": R, "branch": "claude/laptop/2026-11-02-worker", "model": "claude-sonnet-5-5", "effort": "high", "arm": arm,
      "session": "s-cut", "coin_row": "started", "mode": "agy", "harness": "agy"}
e = q.entry_of_record(st, "laptop", 0)
print(sorted(k for k in e["env"] if k.startswith("DISPATCH_ARM")), q.bad_args(e))
f = q.vendor_fallback_fields({"env": {"DISPATCH_ARM": "opus-high:3:%s:0" % w, "DISPATCH_ARM_STEP": "kept:s-first"}, "args": []})
print(sorted(k for k in (f.get("env") if isinstance(f, dict) else {}) if k.startswith("DISPATCH_ARM")))
calls = []
q.subprocess.Popen = lambda *a, **k: calls.append(a)
q.home = lambda: "/nowhere.git"
os.environ["BUILDERCOIN_PUBLISH"] = "off"
q.rotation_tend()
print(len(calls))
PY
check "$(python3 "$T/rqv.py" "$B/dispatch-queue" "$UNTIL" "$R" 2>&1 | tr '\n' ' ')" "[] None [] 0 " \
  "an agy record's requeue and a Claude word's vendor fallback drop the step with the word (no entry bad_args refuses); the sweep's put honours BUILDERCOIN_PUBLISH=off"

echo "the hosts ref carries each host's rows, fenced, for another host's draw"
git init -q --bare "$T/q5.git"; echo "$T/q5.git" > "$(cfg_own wharf-runs/queue-repo)"
PH="$T/peer"; PROWS="$PH/Library/Logs/claude-weekly/builder-rotation.jsonl"; mkdir -p "${PROWS%/*}"
python3 - "$PROWS" "$(cd "$R" && pwd -P)" "$UNTIL" "$PAST" <<'PY'
import json, sys
rows, R, U, DAY = sys.argv[1:]   # DAY: yesterday, so shippable() (SHIP_DAYS) keeps the rows
base = {"host": "peer", "repo": "repo", "primary": R, "branch": "claude/laptop/2026-11-02-worker", "topic": "secret-topic",
        "account": "acct-a", "queue": "q-1", "scope": "open", "arm": "sonnet-high", "coin": 1, "forced": False, "until": U,
        "fallback": False, "never_started": False, "model": "claude-sonnet-5-5"}
with open(rows, "w") as f:
    f.write(json.dumps(dict(base, ts=DAY + "T10:00:00Z", session="s-old", arm="opus-high", coin=0)) + "\n")
    f.write(json.dumps(dict(base, ts=DAY + "T10:00:01Z", session="s-peer")) + "\n")
    f.write(json.dumps(dict(base, ts=DAY + "T10:00:02Z", session="s-conf", branch="claude/laptop/2026-11-02-hush", confidential=True)) + "\n")
    f.write(json.dumps(dict(base, ts=DAY + "T10:00:03Z", session="s-nowhere", primary="relative/path")) + "\n")
PY
env HOME="$PH" DISPATCH_HOST=peer python3 "$B/dispatch-queue" rotation put > "$T/rput.out" 2>&1
check "$?|$(python3 -c 'import json,sys; d=json.loads(open(sys.argv[1]).read().strip().splitlines()[-1]); print(d["result"], d["rows"])' "$T/rput.out" 2>&1)" "0|pushed 2" "rotation put: the peer's newest started row of the branch goes, and each arm's newest turn (an older one of another arm, for helm's starved card), its confidential one and one with no path stay"
git --git-dir="$T/q5.git" show refs/regatta/hosts:rotation/peer.json > "$T/peer.json" 2>&1
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); t, r=d["rows"]; print(sorted(r), sorted(set(r) - set(t)), d["kept_here"])' "$T/peer.json" 2>&1)" \
  "['arm', 'branch', 'coin', 'fallback', 'forced', 'host', 'never_started', 'primary', 'repo', 'session', 'ts', 'until'] ['branch', 'session'] {'confidential': 1, 'unsafe': 1}" \
  "  the copy holds what a step's lookup reads: never the topic, the login, the queue or the scope, and of a turn kept for the card no branch either; the rest counted"
hasnt "$T/peer.json" "hush" "  the confidential row's branch never leaves its host"
hasnt "$T/peer.json" "$T" "  nor any path"
env HOME="$PH" DISPATCH_HOST=peer python3 "$B/dispatch-queue" rotation put > "$T/rput2.out" 2>&1
has "$T/rput2.out" '"result": "unchanged"' "  a second put with the same rows changes nothing"
cat > "$T/retired.py" <<'PY'
import importlib.machinery, sys
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
q.retirement_view = lambda cached=False: {"peer": {}}
class A:
    host = ""; refresh = False
try:
    q._rotation_put(A(), q.home())
    print("put")
except q.Refused as x:
    print("refused", "retired" in str(x))
PY
check "$(env HOME="$PH" DISPATCH_HOST=peer python3 "$T/retired.py" "$B/dispatch-queue" 2>&1 | tail -1)" "refused True" "  a retired host writes no copy, as hosts put refuses its row"
cp "$T/torn.json" "$T/repos.json"
env HOME="$PH" DISPATCH_HOST=peer python3 "$B/dispatch-queue" rotation put > "$T/rput3.out" 2>&1
check "$?" "3" "  a registry that does not read sends nothing (exit 3)"
cp "$T/open.json" "$T/repos.json"
rm_own "$ROWS" 2>/dev/null
check "$(DISPATCH_COIN=0 python3 "$B/buildercoin.py" draw "$R" --branch claude/laptop/2026-11-02-worker 2> "$T/out" | tr '\n' ' ')" "sonnet-high:1:$UNTIL:0 kept:s-peer " \
  "a draw here keeps the arm the step started on at another host (the hosts ref's copy)"
has "$T/out" "first started in session s-peer on peer" "  said, naming the host"
check "$(DISPATCH_COIN=0 python3 "$B/buildercoin.py" draw "$R" --branch claude/laptop/2026-11-02-worker --fresh 2>/dev/null | tr '\n' ' ')" "opus-high:0:$UNTIL:1 new " "  --fresh draws its own"
cp "$T/ap.json" "$T/repos.json"
check "$(DISPATCH_COIN=0 python3 "$B/buildercoin.py" draw "$R" --branch claude/laptop/2026-11-02-worker 2>/dev/null | tr '\n' ' ')" "opus-high:0:$UNTIL:1 " \
  "  a confidential scope reads its own host's rows alone: no peer's copy decides its step"
cp "$T/open.json" "$T/repos.json"
rm -f "$(cfg_own wharf-runs/queue-repo)"
check "$(DISPATCH_COIN=0 python3 "$B/buildercoin.py" draw "$R" --branch claude/laptop/2026-11-02-worker 2> "$T/out" | tr '\n' ' ')" "opus-high:0:$UNTIL:1 " "  no queue home: this host's rows alone (none here), a fresh coin"
has "$T/out" "the hosts ref, read in part (no queue home here" "  said"

cat > "$T/fresh_timeout.py" <<'PY'
import os, pathlib, subprocess, sys, tempfile, time
sys.path.insert(0, sys.argv[1])
import buildercoin as c
with tempfile.TemporaryDirectory() as t:
    c.HERE=t
    c.FRESH_TIMEOUT=.2
    pathlib.Path(t, "dispatch-queue").write_text("import subprocess,time\nsubprocess.Popen(['sleep','30'])\ntime.sleep(30)\n")
    started=time.monotonic()
    host, why, stranded=c.builder_host(t, "agy")
    assert host is None and "TimeoutExpired" in why and not stranded, (host, why)
    assert time.monotonic()-started < 5, "a git child held the fetch pipes past the timeout"
print("bounded")
PY
check "$(python3 "$T/fresh_timeout.py" "$B")" "bounded" "the draw's timeout kills the fetch process group, including a child holding its pipes"

# fix-odds S1: a bug fix (autofinish's fix_branch, the size cap's rule) draws by wharf-runs/builder-odds-fix alone where
# it is set, in place of builder-odds and the size key, and every reader judges its word by it
echo "a bug fix's own odds (wharf-runs/builder-odds-fix)"
ODK="$(cfg_own wharf-runs/builder-odds)"; FXK="$(cfg_own wharf-runs/builder-odds-fix)"
FB=claude/laptop/2026-12-22-bl-bug-42-crash-a1b2; BB=claude/laptop/2026-12-22-plain-build
echo "until $UNTIL" > "$KEY"; rm -f "$FXK"
echo "opus-high=1,sonnet-high=1" > "$ODK"
check "$(python3 "$B/buildercoin.py" odds --fix 2>/dev/null)" "none" "odds --fix: unset reads none, the limits file's default"
check "$(DISPATCH_COIN=1 python3 "$B/buildercoin.py" draw "$R" --branch "$FB" --brief-class gpt-big 2> "$T/out")" "opus-high:0:$UNTIL:0" \
  "unset: a fix draws as before (a sr-worker brief's size weighs Sonnet 0, so the forced coin is unforced)"
hasnt "$T/out" "builder-odds-fix" "  and names no fix key"
echo "opus-high=1" > "$ODK"
echo "gpt-big=1,neon-xhigh=1" > "$FXK"
check "$(python3 "$B/buildercoin.py" odds --fix)" "gpt-big=1,neon-xhigh=1" "odds --fix prints the value in force"
# each coin forced: the two the fix key weighs come back forced; every other is unforced onto one of them (deterministic)
coins=""; for k in 3 10 0 1 6; do
  w=$(DISPATCH_COIN=$k python3 "$B/buildercoin.py" draw "$R" --branch "$FB" --brief-class gpt-mid 2> "$T/out"); w=${w#*:}; coins="$coins ${w%%:*}:${w##*:}"; done
check "$(printf '%s\n' $coins | head -2 | tr '\n' ' '):$(printf '%s\n' $coins | tail -3 | grep -cvE '^(3|10):0$')" "3:1 10:1 :0" \
  "builder-odds Opus only, the fix key at two vendor arms: a fix draws only those two, neither multiplied by builder-odds nor its size (a worker weighs Neon xhigh 0)"
has "$T/out" "odds gpt-big=1,neon-xhigh=1 (a fix: wharf-runs/builder-odds-fix)" "  the draw names the fix key's odds"
check "$(DISPATCH_COIN=0 python3 "$B/buildercoin.py" draw "$R" --branch "$FB" 2>/dev/null | cut -d: -f4)" "0" "  a forced coin the fix odds weigh 0 is unforced"
coins=""; for i in 1 2 3 4 5 6; do
  w=$(DISPATCH_COIN=3 python3 "$B/buildercoin.py" draw "$R" --branch "$BB" 2>/dev/null); coins="$coins ${w%%:*}"; done
check "$(printf '%s\n' $coins | LC_ALL=C sort -u | tr '\n' ' ')" "opus-high " "  every other build draws only Opus, by builder-odds"
# the check where the run fires: dispatch passes its branch to `arm --repo` and `keeps`
check "$(grep -c -- '--branch "$branch"} 2>/dev/null' "$B/dispatch")" "3" "dispatch hands the branch to keeps (twice) and arm --repo at fire"
python3 "$B/buildercoin.py" arm "gpt-big:3:$UNTIL:0" --repo "$R" --branch "$FB" > /dev/null 2>&1
check "$?" "0" "at fire: the fix's arm is kept, though builder-odds weighs it 0"
python3 "$B/buildercoin.py" arm "gpt-big:3:$UNTIL:0" --repo "$R" --branch "$BB" > "$T/out" 2>&1
check "$?" "4" "  a build's word on that arm is owed (ARM_OWED), as before"
python3 "$B/buildercoin.py" arm "opus-high:0:$UNTIL:0" --repo "$R" --branch "$FB" > "$T/out" 2>&1
check "$?" "4" "  and a fix's Opus word, which the fix odds weigh 0, is owed too"
has "$T/out" "wharf-runs/builder-odds-fix gpt-big=1,neon-xhigh=1 gives opus-high 0 now" "  said"
r=""; for b in "$FB" "$BB"; do python3 "$B/buildercoin.py" keeps "neon-xhigh:10:$UNTIL:0" gpt-mid --branch "$b"; r="$r$?"; done
# a builder row (wharf-runs/only) judges by its own copies: with no fix key there (the unset default too) builder-odds
# judges a fix as a build, and its 0 is owed to the owner's host; a malformed fix key reads as unset, as the draw reads it
aw() { python3 "$B/buildercoin.py" arm "gpt-big:3:$UNTIL:0" --repo "$R" --branch "$1" > "$T/out" 2>&1; echo $?; }
mv "$FXK" "$T/fxk.saved"; echo codex > "$(cfg_own wharf-runs/only)"
check "$(aw "$FB") $(aw "$BB")" "4 4" "a builder row, the fix key unset: a fix's word builder-odds weighs 0 is owed, as a build's (unset changes nothing)"
echo "gpt-big=x" > "$FXK"
check "$(aw "$FB")" "4" "  a malformed fix key there: builder-odds' 0 still owes it"
echo "opus-high=1,gpt-big=1" > "$ODK"
check "$(aw "$FB")" "0" "  and an arm builder-odds weighs is kept, as the draw and the owner's sweep judge it"
rm -f "$FXK"; mkdir "$FXK"
r2="$(aw "$FB") $(aw "$BB")"; echo "opus-high=1" > "$ODK"
check "$r2 $(aw "$FB") $(aw "$BB")" "0 0 5 4" "  a fix key copy that cannot be read: a word builder-odds weighs is kept, one it weighs 0 the row's own failure (ARM_UNREAD) for a fix"
rmdir "$FXK"; echo "opus-high=1" > "$ODK"; printf 'gpt-big=1 \377\376\n' > "$FXK"
check "$(aw "$FB")" "4" "  bytes that do not decode are the owner's, no failure of the row: owed, as a malformed value"
echo "gpt-big=1" > "$FXK"; echo "opus-high=x" > "$ODK"
r2=$(aw "$FB"); rm -f "$(cfg_own wharf-runs/only)"
check "$r2 $(aw "$FB")" "4 1" "builder-odds that do not read: a fix's word is no keep at fire either (owed on a builder row, could not tell off it)"
echo "opus-high=1" > "$ODK"; rm -f "$FXK"
rm -f "$(cfg_own wharf-runs/only)"; mv "$T/fxk.saved" "$FXK"
check "$r" "01" "  keeps: a fix's Neon xhigh stays on a worker brief, a build's does not (its size weighs it 0)"
# the queue's sweep re-draws an owed word on the owner's odds (dispatch-queue's owed_redraw_op): a fix's by its own
cat > "$T/fix-owed.py" <<'PY'
import contextlib, importlib.machinery, importlib.util, os, sys
from unittest.mock import patch
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
c = q.coin_mod()
until, repo = sys.argv[2], sys.argv[3]
out = []
for branch in sys.argv[4:]:
    word = "gpt-big:3:%s:0" % until
    e = dict(id="e", repo=repo, branch=branch, state="queued", args=[], needs=["codex"], arm_need="codex",
             env={"DISPATCH_ARM": word}, redraw_owed=word, redraw_owed_at=1, owed_rounds=1)
    q._OWED_PASS.clear()
    with patch.object(q, "only_here", return_value=(None, None)), \
            patch.object(q, "dispatch_host_read", return_value=("", False)), \
            patch.object(q, "event"), patch.object(c, "builder_row", return_value=False), \
            patch.object(c, "draw", return_value=("opus-high:0:%s:0" % until, None, "drawn")) as draw, \
            (patch.object(c, "fence_verdict", return_value=("fenced", {})) if os.environ.get("FENCED") else contextlib.nullcontext()):
        op = q.owed_redraw_op("Q", "k", e, 10)
        if not op:   # a fix held spends no slot: a build owed behind it is drawn in the same pass
            assert q.owed_redraw_op("Q2", "k2", dict(e, branch=sys.argv[5]), 10)
    out.append("%s %s" % (op["fields"]["env"]["DISPATCH_ARM"].split(":")[0] if op else "none", draw.call_count))
    out.append(str(c.judged_odds(branch)[0][3]))
print(" ".join(out))
PY
check "$(python3 "$T/fix-owed.py" "$B/dispatch-queue" "$UNTIL" "$R" "$FB" "$BB" 2>&1)" "gpt-big 0 1 opus-high 1 0" \
  "the queue's re-draw: a fix's owed word its own odds weigh goes back as it was; a build's is drawn afresh"
mv "$FXK" "$T/fxk.saved"; mkdir "$FXK"
check "$(python3 "$T/fix-owed.py" "$B/dispatch-queue" "$UNTIL" "$R" "$FB" "$BB" 2>&1)" "none 1 0 opus-high 1 0" \
  "  a fix key that cannot be read here is no owner's word: the fix's mark stays for the next sweep, and a build owed behind it is drawn in the same pass"
echo "opus-high=1,gpt-big=1" > "$ODK"
check "$(python3 "$T/fix-owed.py" "$B/dispatch-queue" "$UNTIL" "$R" "$FB" "$BB" 2>&1)" "none 0 1 gpt-big 0 1" \
  "  nor does builder-odds weighing its arm settle it; a build's word goes back as it was"
echo "opus-high=1" > "$ODK"; echo "until 2026-01-01" > "$KEY"
r2="$(python3 "$T/fix-owed.py" "$B/dispatch-queue" "$UNTIL" "$R" "$FB" "$BB" 2>&1)"; echo "until $UNTIL" > "$KEY"
check "$r2" "opus-high 1 0 opus-high 1 0" "  past the window's end that key does not matter: the fix is settled by the draw, as a build"
check "$(FENCED=1 python3 "$T/fix-owed.py" "$B/dispatch-queue" "$UNTIL" "$R" "$FB" "$BB" 2>&1)" "opus-high 1 0 opus-high 1 0" "  nor behind a fence"
rmdir "$FXK"; mv "$T/fxk.saved" "$FXK"
check "$(python3 "$B/buildercoin.py" keeps "opus-high:0:$UNTIL:0" gpt-big --branch "$FB")" "wharf-runs/builder-odds-fix gpt-big=1,neon-xhigh=1 gives opus-high 0 now" \
  "keeps names the fix key where it drops a Claude word, not the brief's size"
mkdir -p "$T/lone/wharf-runs/bin"; cp "$B/buildercoin.py" "$T/lone/wharf-runs/bin/"; ln -s "$B/../lib" "$T/lone/wharf-runs/lib"
printf 'def fix_branch(b): return True\n' > "$T/lone/wharf-runs/bin/autofinish"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import buildercoin as c; print(c.fix_of(sys.argv[2]))' "$T/lone/wharf-runs/bin" "$FB" 2>&1 | tail -1)" \
  "(None, None)" "an autofinish without the names fix_of reads: no fix rule, so a row says fix null and is never lost"
printf 'raise SystemExit(2)\n' > "$T/lone/wharf-runs/bin/autofinish"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import buildercoin as c; print(c.fix_unread(sys.argv[2]) == c.FIX_UNTOLD, c.judged_odds(sys.argv[2])[1])' "$T/lone/wharf-runs/bin" "$FB" 2>&1 | tail -1)" \
  "True wharf-runs/builder-odds opus-high=1; wharf-runs/builder-odds-fix: whether this is a bug fix could not be told, autofinish's rule does not load" \
  "a fix rule that does not load is said, and no word of the owner's"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import buildercoin as c; print(c.fix_unread(sys.argv[2]), c.judged_odds(sys.argv[2])[1])' "$T/lone/wharf-runs/bin" "$BB" 2>&1 | tail -1)" \
  "None wharf-runs/builder-odds opus-high=1" "  a branch that cannot be a fix is judged as a build, the fix key unnamed"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import buildercoin as c; print(c.FIX_MARK == "-" + c._fix_rule().FIX_TOPIC)' "$B")" "True" "  FIX_MARK is autofinish's FIX_TOPIC"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import buildercoin as c
n = len(sys.path)
print([c.fix_of("claude/h/2026-12-22-" + t) for t in ("bl-bug-12", "bl-bug-012-x", "bl-bug-x", "plain")], len(sys.path) == n)' "$B")" \
  "[(True, 12), (True, 12), (True, None), (False, None)] True" "fix_of: the issue as fix_riders reads it (no slug, a leading zero); the caller's sys.path put back"
# the row: fix true and its issue on a fix's, false on every other
rm_own "$ROWS" 2>/dev/null
python3 "$B/buildercoin.py" row "gpt-big:3:$UNTIL:0" --repo "$R" --branch "$FB" --topic t --session s-fix --model m --effort e
python3 "$B/buildercoin.py" row "opus-high:0:$UNTIL:0" --repo "$R" --branch "$BB" --topic t --session s-build --model m --effort e
check "$(python3 -c 'import json, sys
for l in open(sys.argv[1]):
    r = json.loads(l); print(r["session"], r["fix"], r["issue"], r["odds"])' "$ROWS")" "s-fix True 42 0:0:0:1:0:0:0:0:0:0:1
s-build False None 1:0:0:0:0:0:0:0:0:0:0" "a fix's row says fix, its issue and the fix odds; every other row fix false"
rm_own "$ROWS" 2>/dev/null   # no step kept from those rows below
echo "opus-high=x" > "$ODK"
check "$(DISPATCH_COIN=3 python3 "$B/buildercoin.py" draw "$R" --branch "$FB" 2> "$T/out")" "" "builder-odds that do not read: no arm for a fix either, as dispatch's coin gate reads it"
echo "opus-high=1" > "$ODK"
echo "opus-high=x" > "$FXK"
python3 "$B/buildercoin.py" odds --fix > /dev/null 2>&1; check "$?" "2" "odds --fix refuses a value that does not read (exit 2)"
check "$(DISPATCH_COIN=0 python3 "$B/buildercoin.py" draw "$R" --branch "$FB" 2> "$T/out")" "opus-high:0:$UNTIL:1" "  and a fix then draws as a build"
has "$T/out" "(wharf-runs/builder-odds-fix says" "  said"
echo "none" > "$FXK"
check "$(python3 "$B/buildercoin.py" odds --fix 2>/dev/null)" "none" "  \`none\` written reads as unset"
rm -f "$FXK" "$ODK"

# account-drain S5: the steer (the desk's weight per vendor) where a run is drawn and where it fires
python3 "$(dirname "$0")/steer_cases.py" "$B" "$T" > "$T/steer.out" 2>&1; rc=$?
cat "$T/steer.out"
check "$rc" "0" "the steer's cases (steer_cases.py)"
# queue-root-cause S35 to S37: how long a drawn arm has not started, its re-draw among the arms with room, and the count
python3 "$(dirname "$0")/redraw_cases.py" "$B" > "$T/redraw.out" 2>&1; rc=$?
cat "$T/redraw.out"
check "$rc" "0" "the stamps and the re-draw of an arm that has not started (redraw_cases.py)"

echo "principal-draw: principal-worker draws 1:1 opus-xhigh and neon-xhigh under Claude-off base odds; Neon queues needing agy, falls back to Opus xhigh, and principal-architect stays Fable xhigh"
rm -f "$(cfg_own wharf-runs/queue-repo)" "$(cfg_own wharf-runs/builder-odds-principal-worker)" "$OVR"; echo "until $UNTIL" > "$KEY"; cp "$T/open.json" "$T/repos.json"; clean
# Claude-off live base odds (opus-xhigh=0): principal-worker still prints and rolls 1:1 opus-xhigh and neon-xhigh alone
echo "opus-high=0,sonnet-high=0,opus-xhigh=0,neon-high=18,neon-xhigh=1" > "$ODK"
check "$(python3 "$B/buildercoin.py" odds --size principal-worker)" \
  "opus-high=0,sonnet-high=0,argon-high=0,gpt-big=0,gpt-mid=0,carbon-high=0,neon-high=0,hydrogen-high=0,hydrogen-xhigh=0,opus-xhigh=1,neon-xhigh=1" \
  "under Claude-off base odds (opus-xhigh=0), odds --size principal-worker still prints 1:1 opus-xhigh and neon-xhigh"
cat > "$T/prin_seed.py" <<'PY'
import random, sys
sys.path.insert(0, sys.argv[1])
import buildercoin as c
R = sys.argv[2]
c.builder_host = lambda *a, **k: ("buildbox", None, False)
rng = random.Random(20261205)
c.random.SystemRandom = lambda: rng
seen = {}
for _ in range(40):
    w, step, why = c.draw(R, brief_class="principal-worker")
    arm = w.split(":")[0]
    seen[arm] = seen.get(arm, 0) + 1
print(sorted(seen), seen.get("opus-xhigh", 0) > 0 and seen.get("neon-xhigh", 0) > 0)
PY
check "$(python3 "$T/prin_seed.py" "$B" "$R")" "['neon-xhigh', 'opus-xhigh'] True" \
  "seeded draws under base opus-xhigh=0 give both opus-xhigh and neon-xhigh, and no other arm"
# Queue road with fresh agy host: Neon xhigh queues needing agy and fires as gemini-4-neon-xhigh at xhigh
echo "$T/q3.git" > "$(cfg_own wharf-runs/queue-repo)"
qreset
echo "buildbox:agy" > "$(cfg_own wharf-runs/features)"
hostrow "$(date +%s)"
DISPATCH_COIN=10 env -u DISPATCH_LABEL "$B/dispatch" claude/laptop/2026-11-02-prin --repo "$R" > "$T/out" 2>&1
check "$(qentry | cut -d' ' -f1-2)" "neon-xhigh:10:$UNTIL:1 ['agy']" "a principal-worker brief that drew Neon queues needing agy"
check "$(git --git-dir="$T/q3.git" show "refs/regatta/queue:$(git --git-dir="$T/q3.git" ls-tree -r --name-only refs/regatta/queue | grep '^queue/' | head -1)" | python3 -c 'import json, sys; print(json.load(sys.stdin).get("brief_class"))')" \
  "principal-worker" "  its queue entry preserves the principal draw class"
DISPATCH_ARM="neon-xhigh:10:$UNTIL:0" DISPATCH_LABEL=org.example.claude.dispatch.repo.prin.q1 "$B/dispatch" claude/laptop/2026-11-02-prin --repo "$R" --dry-run > "$T/dry-pw" 2>&1
has "$T/dry-pw" "DRY RUN: would run_vendor neon-xhigh:10:$UNTIL:0 in " "  its fire takes the Antigravity vendor road"
has "$T/dry-pw" "with gemini-4-neon-xhigh xhigh, needs agy" "  as gemini-4-neon-xhigh at xhigh"
PRIN_NOW=$(date +%s)
hostrow $((PRIN_NOW - 3600))   # the Antigravity host disappears after the Neon draw queued
DISPATCH_QUEUE_NOW=$((PRIN_NOW + 1900)) "$B/dispatch" --sweep > "$T/sweep.out" 2>&1
check "$(qentry | cut -d' ' -f1-2)" "neon-xhigh:10:$UNTIL:1 ['agy']" "  a sweep off the dispatch host leaves the aged draw to it (the fix round)"
PRIN_DH=$(cat "$(cfg_own wharf-runs/dispatch-host)"); rm -f "$(cfg_own wharf-runs/dispatch-host)"; echo laptop > "$(cfg_own wharf-runs/dispatch-host)"
DISPATCH_QUEUE_NOW=$((PRIN_NOW + 1900)) "$B/dispatch" --sweep > "$T/sweep.out" 2>&1
echo "$PRIN_DH" > "$(cfg_own wharf-runs/dispatch-host)"
check "$(qentry | cut -d' ' -f1-2)" "opus-xhigh:10:$UNTIL:1 []" \
  "  with its agy host gone, the aged unstarted principal draw becomes Opus xhigh without a draw override"
qreset
# Opus xhigh draw under base opus-xhigh=0: fires Claude at opus xhigh and records brief_class principal-worker
rm -f "$(cfg_own wharf-runs/queue-repo)"
clean; : > "$H/fire-prin.log"
fire prin "opus-xhigh:9:$UNTIL:0"
has "$T/claude.calls" "--model opus --effort xhigh --permission-mode auto" "an Opus xhigh draw on principal-worker fires opus at xhigh even under base opus-xhigh=0"
check "$(rowsof)" "1 ('prin', 'opus-xhigh', 9, False, 'opus', 'xhigh', True, 'principal-worker')" "  its rotation row carries brief_class principal-worker"
check "$(sched prin DISPATCH_COIN=10)" "opus-xhigh:9:$UNTIL:0" "  and kept_step keeps a started principal-worker arm under base opus-xhigh=0"
# No Antigravity host: falls back to Opus xhigh (never Opus high), at draw, at enqueue fallback, and at fire pre-flight
clean
check "$(sched prin DISPATCH_COIN=10)" "opus-xhigh:10:$UNTIL:1" "with no Antigravity host or draw override, a fresh Neon draw falls back to opus-xhigh:10"
clean; : > "$H/fire-prin.log"
fire prin "neon-xhigh:10:$UNTIL:0"
has "$T/claude.calls" "--model opus --effort xhigh --permission-mode auto" "  at fire with no Antigravity builder home, Neon falls back to Claude Opus xhigh"
check "$(grep -c -- '--effort high' "$T/claude.calls")" "0" "  never Opus high"
check "$(python3 -c 'import json, sys; r = json.loads(open(sys.argv[1]).readline()); print(r["arm"], r["coin"], r["drawn"], r["effort"], r["fallback"], r["brief_class"])' "$ROWS")" \
  "opus-xhigh 10 neon-xhigh xhigh True principal-worker" "  its fallback row records opus-xhigh, coin 10, drawn neon-xhigh, effort xhigh, brief_class principal-worker"
check "$(sched prin DISPATCH_COIN=9)" "opus-xhigh:10:$UNTIL:0" "  a kept Neon draw falls back to Opus xhigh without the general override too"
# Even a queue-rewritten opus-high:10 word upgrades to opus-xhigh:10 at fire on principal-worker
clean; : > "$H/fire-prin.log"
fire prin "opus-high:10:$UNTIL:0"
has "$T/claude.calls" "--model opus --effort xhigh --permission-mode auto" "  a queue-redrawn opus-high:10 word also fires at Opus xhigh on principal-worker"
# a standalone fix-round brief names no tier: the class carried beside the word keeps it principal, under Claude-off odds
seed prinfix "$(printf '\n## Fix round 2026-12-23\n\nfix it')"
for w in "opus-xhigh:9:$UNTIL:0" "neon-xhigh:10:$UNTIL:0"; do
  clean; : > "$H/fire-prinfix.log"
  DISPATCH_ARM_CLASS=principal-worker fire prinfix "$w"
  has "$T/claude.calls" "--model opus --effort xhigh --permission-mode auto" "a Tier-less fix round of a principal build ($w) runs Opus xhigh"
  check "$(rowsof | grep -c "'xhigh', True, 'principal-worker'")" "1" "  its row keeps the principal class"
done
# an arm check that could not tell (exit 1: a rotation that is no bool) is this host's fault: the draw stands
clean; : > "$H/fire-prin.log"; cp "$T/odd.json" "$T/repos.json"
fire prin "neon-xhigh:10:$UNTIL:0"
has "$H/fire-prin.log" "the draw stands" "a principal Neon fire whose arm check could not tell keeps its draw"
check "$(wc -c < "$T/claude.calls" | tr -d ' ')" "0" "  no Claude run in its place"
cp "$T/open.json" "$T/repos.json"
clean; : > "$H/fire-prinfix.log"
fire prinfix "opus-xhigh:9:$UNTIL:0"
hasnt "$T/claude.calls" "--effort xhigh" "  without the class the word is judged by the base odds, as before"
# the fix round, 2026-12-22: principal's own fallback word on a brief no longer principal runs that class's Opus high;
# a principal draw whose fallback's Claude shape is off stands and waits; a retargeted neon-xhigh model still passes
cat > "$T/prin_fix.py" <<'PY'
import contextlib, io, sys
sys.path.insert(0, sys.argv[1])
import blueprintlib, buildercoin as c
c.fence_verdict = lambda p: (None, {}, False)
c._arm_odds = lambda arm, cls, branch="": ((1,) * len(c.ARMS), None, False)
out = []
for cls in ("gpt-big", "", "principal-worker"):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = c.main(["arm", "opus-xhigh:10:2099-01-01:0", "--repo", sys.argv[2], "--brief-class", cls])
    out.append("%s=%s:%s" % (cls or "plain", rc, " ".join(buf.getvalue().split()[:2])))
print(" ".join(out))
print(blueprintlib.principal_vendor_ok("principal-worker", "antigravity", "gemini-4-1-neon-xhigh", "xhigh"),
      blueprintlib.principal_vendor_ok("principal-worker", "antigravity", "gemini-4-1-neon-xhigh", "xhigh",
                                       "gemini-4-1-neon-xhigh"))
PY
check "$(python3 "$T/prin_fix.py" "$B" "$R")" "gpt-big=0:opus high plain=0:opus high principal-worker=0:opus xhigh
False True" "  principal's opus-xhigh:10 on a brief no longer principal runs Opus high; a retargeted Neon model passes when the table names it"
python3 - "$B/../settings/models.json" "$(cfg_own wharf-runs/models.json)" <<'PY'
import json, sys
t = json.load(open(sys.argv[1]))
t["sites"]["vendor.build"]["shapes"]["claude"] = "off"
json.dump(t, open(sys.argv[2], "w"))
PY
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import buildercoin as c
print(c.fallback_allowed("principal-worker"), c.fallback_allowed("principal-worker", "agy models exited 1"))' "$B")" "False False" \
  "  with Claude's build shape off, principal-worker's own fallback stands down: its draw waits for an agy host"
rm -f "$(cfg_own wharf-runs/models.json)"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import buildercoin as c; print(c.fallback_allowed("principal-worker"))' "$B")" "True" \
  "  and keeps it while the shape is on"
# principal-architect draws nothing and runs Fable xhigh; typed flags pin; Codex stays refused
check "$(sched prin-arch DISPATCH_COIN=10)" "" "principal-architect draws nothing on the coin"
clean; : > "$H/fire-prin-arch.log"
fire prin-arch ""
has "$T/claude.calls" "--model fable --effort xhigh --permission-mode auto" "  and runs Fable xhigh"
check "$(sched prin DISPATCH_COIN=10 -- --model-why "test: pin principal-worker" --effort max)" "" "a typed --effort max pins principal-worker off the coin"
"$B/dispatch" claude/laptop/2026-11-02-prin --repo "$R" --model-why "test: demote" --effort high --dry-run > "$T/out" 2>&1
check "$?" "2" "  principal_flags still refuses --effort high"
"$B/dispatch" claude/laptop/2026-11-02-prin --repo "$R" --harness codex --dry-run > "$T/out" 2>&1
check "$?" "2" "Codex is still refused for principal-worker"
has "$T/out" "principal tiers run Claude" "  in Codex's refusal words"
rm -f "$ODK"
lanes_end
echo
[ "$fails" = 0 ] && echo "test_builder_coin: all passed" || echo "test_builder_coin: $fails failed"
[ "$fails" = 0 ]
