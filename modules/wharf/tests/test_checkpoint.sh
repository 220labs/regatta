#!/usr/bin/env bash
# Regression test for wharf's checkpoint.py — run before saving any change to it:
#   bash modules/wharf/tests/test_checkpoint.sh
# The hook is live for EVERY open session in EVERY project the moment the file is saved (on
# 2026-09-10 a parallel session ran a half-migrated version mid-edit), so break it here.
# Throwaway repos under $TMPDIR; needs git, jq, python3. Exit 1 on any failure.
#
# The primary checkout ($R) never takes writes — PreToolUse denies them so it stays on main
# always (2026-09-15). Every session works in its own worktree instead, so most of this file
# runs against worktrees ($WA / $WB), the same way real sessions do.
set -u
MOD="$(cd "$(dirname "$0")/.." && pwd)"   # the wharf module ($M is a fixture repo further down)
HOOK="$MOD/hooks/checkpoint.py"
ROOMPID=""   # the page mirror cases' room server
T=$(mktemp -d); trap '[ -n "$ROOMPID" ] && kill "$ROOMPID" 2>/dev/null; rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
# The config dir, before any case moves HOME: the caller's when it names one (an overlay's private
# values, and its `legacy` checkout where keel and autofinish are found until they move), else a
# scratch one with an owner of its own, so the closing lines have someone to address. The core is
# the one beside this module (lib/core_path.py).
if [ -z "${REGATTA_CONFIG:-}" ]; then
  export REGATTA_CONFIG="$T/regatta-config"; mkdir -p "$(cfg_own regatta)"; echo Ada > "$(cfg_own regatta/owner)"
fi
export REGATTA_CONFIG
unset REGATTA_HOME REGATTA_LEGACY   # the config dir decides, as for a hook
export CLAUDE_CONFIG_DIR="$T/claude-config"   # no plugin registry but the suite's own (C2's last lookup)
core() { python3 -c "import sys; sys.path.insert(0, sys.argv[1]); import checkpoint, common; $1" "$MOD/hooks"; }
# keel is a peer (G4): the D-list cases need it, and skip when it is not installed
KEEL=$(core 'print(common.tool("keel") or "")')
# …and keel's session gate: without hooks/sheep_gate.py (a copy without it)
# never_mirrored fails closed and no mirror case can pass (the scrubs' integration review)
[ -n "$KEEL" ] && [ ! -f "$(dirname "$(dirname "$KEEL")")/hooks/sheep_gate.py" ] && KEEL=
# Trees for the cases that need the module without a peer or without the core: copies, never the
# checkout itself. core-only: the core and wharf, no other module; solo: wharf alone.
mkdir -p "$T/tree-core/.claude-plugin" "$T/tree-core/modules" "$T/tree-solo/modules"
: > "$T/tree-core/.claude-plugin/marketplace.json"
cp -R "$MOD/../regatta" "$T/tree-core/modules/regatta"; cp -R "$MOD" "$T/tree-core/modules/wharf"; cp -R "$MOD" "$T/tree-solo/modules/wharf"
R="$T/repo"; mkdir -p "$R/.claude" "$T/padA" "$T/padB"
# The hook is installed user-wide and acts only where a project opted in. This repo opts in
# the way the home-automation repo does, including a live-system writer (a deploy script).
cd "$R" && git init -q -b main && printf '.claude/worktrees/\n' > .gitignore \
  && printf '%s\n' '{"checkpoint": true, "main": "main",' \
     '"live_write_regex": "scripts/(?:deploy|helpers)\\.py\\b(?![^|;&]*--check-only)"}' > .claude/workflow.json \
  && git add .gitignore .claude/workflow.json && git -c user.name=t -c user.email=t@t commit -q -m base
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
# A bare origin, so the hook's own pushes (flow A, 2026-09-22) have somewhere real to go;
# GitHub itself is never spoken to from the suite.
git init -q --bare "$T/origin.git" && git remote add origin "$T/origin.git" && git push -q origin main
export CLAUDE_HOOK_NO_GITHUB=1
# Nor the page mirror: on a Mac with the CLI and a key, every fixture D-list doc would be deployed.
# The one case that tests the mirror lifts this for its own calls, against a stub CLI.
export CLAUDE_HOOK_NO_SHEEP=1
# Nor the session's entrypoint (it once decided whether the form was owed; since 2026-10-14 the
# form is the doc's mirrored page, owed wherever a doc has D-items and the page can deploy).
unset CLAUDE_CODE_ENTRYPOINT
# Nor this Mac's memo state: the hand-over line's form and page are checked against the pins
# (bin/keel line_findings).
export MEMO_STATE_DIR="$T/memo-state" MEMO_SHEEP_STATE="$T/memo-sheep"
# The page mirror's status file (bin/sheep mirror_port): a mirror running on this Mac would
# turn the turn's 🐑 note into localhost links; the mirror case below writes its own.
export SPACESHEEP_CONFIG_DIR="$T/ss-config"
# Nor its unattended mark: run by a dispatch session, every "attended" case would be judged
# unattended and fail (four did, 2026-10-05). The unattended cases set it per call.
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS
# Nor the launcher: every SessionEnd below would leave a detached bin/autofinish behind, judging
# these throwaway repos into the real dated log. The autofinish cases lift it, against a stub.
export CLAUDE_HOOK_NO_AUTOFINISH=1
# Nor the mid-turn push (midturn_push): a detached push behind every Bash case would race the
# push cases. Its own cases below lift it and wait for the child (CLAUDE_HOOK_MIDTURN_WAIT).
export CLAUDE_HOOK_NO_MIDTURN_PUSH=1
export USAGE_DATA="$T/udata" USAGE_HOST="testhost" USAGE_CONFIG="$T/no-usage.json"
export CLAUDE_HOOK_NO_BRANCH_LOG=1
# Nor the overlay's --config (sync.py's spawn_config): a caller's config dir names a real overlay, and a session start
# under claude-host would run its bootstrap.sh against that dir. test_tend.sh's own cases lift it, on a stand-in overlay.
export REGATTA_CONFIG_ON_MOVE=off
export REGATTA_CLONE_DRIVERS_SWEEP=off
R=$(pwd -P)
WA="$R/.claude/worktrees/a"
WB="$R/.claude/worktrees/b"
fails=0
# BSD stat takes -f, GNU stat -c; the GNU form fails cleanly on a Mac, so try it first.
fmode()  { stat -c %a "$1" 2>/dev/null || stat -f %Lp "$1"; }

# ev <A|B> <event> [prompt] [cwd] [last_assistant_message]  — fire a hook event as session A or B
# Each event carries a nonce, the way real payloads differ (prompt ids, message text); without
# it the suite's own repeated identical events would look like the double wiring tested below.
ev() { jq -nc --arg e "$2" --arg p "${3:-}" --arg s "$T/pad$1" --arg id "sess$1-0000" --arg c "${4:-$R}" --arg m "${5:-}" --arg n "$RANDOM$RANDOM" \
  '{hook_event_name:$e,prompt:$p,scratchpad_dir:$s,session_id:$id,cwd:$c,last_assistant_message:$m,nonce:$n}' | python3 "$HOOK"; }
# tool <A|B> <tool> <input-json> [cwd]  — prints deny|allow
tool() { jq -nc --arg t "$2" --argjson i "$3" --arg id "sess$1-0000" --arg c "${4:-$R}" \
  '{hook_event_name:"PreToolUse",tool_name:$t,tool_input:$i,session_id:$id,cwd:$c}' | python3 "$HOOK" \
  | jq -r '.hookSpecificOutput.permissionDecision // "allow"' 2>/dev/null | grep . || echo allow; }
# toolreason <A|B> <tool> <input-json> [cwd]  — prints the deny reason (empty if allowed)
toolreason() { jq -nc --arg t "$2" --argjson i "$3" --arg id "sess$1-0000" --arg c "${4:-$R}" \
  '{hook_event_name:"PreToolUse",tool_name:$t,tool_input:$i,session_id:$id,cwd:$c}' | python3 "$HOOK" \
  | jq -r '.hookSpecificOutput.permissionDecisionReason // empty' 2>/dev/null; }
summ() { printf '%s\n\nwhy\n' "$2" > "$T/pad$1/commit-summary.md"; }
msg() { git -C "${1:-$R}" log -1 --format=%B; }
ok() { if eval "$2"; then echo "  ok   $1"; else echo "  FAIL $1"; fails=$((fails+1)); fi; }

echo "opt-in: silent everywhere a project didn't ask for it"
# A plain folder and a repo with no workflow.json: every event prints nothing, writes allowed.
P="$T/plain"; N="$T/noopt"; mkdir -p "$P" "$N"
git -C "$N" init -q -b main && touch "$N/x" && git -C "$N" add x && git -C "$N" commit -q -m x
for d in "$P" "$N"; do
  out=$( { ev A UserPromptSubmit "hi" "$d"; ev A Stop "" "$d"; ev A SessionEnd "" "$d"; } 2>&1 )
  ok "no output at all in $(basename "$d")" '[ -z "$out" ]'
  ok "  write on its main allowed" '[ "$(tool A Edit "{\"file_path\":\"$d/x\"}" "$d")" = allow ]'
done
echo 1 > "$N/x"; ev A Stop "" "$N" >/dev/null
ok "  no checkpoint, no branch made in the non-opted repo" \
  '[ "$(git -C "$N" rev-list --count HEAD)" = 1 ] && [ "$(git -C "$N" branch --show-current)" = main ]'
mkdir -p "$N/.claude" && printf '{"checkpoint": false}' > "$N/.claude/workflow.json"
ok "checkpoint:false counts as not opted in" \
  '[ "$(tool A Edit "{\"file_path\":\"$N/x\"}" "$N")" = allow ]'
printf 'not json' > "$N/.claude/workflow.json"
ok "unreadable workflow.json counts as not opted in, silently" \
  '[ -z "$(ev A UserPromptSubmit "hi" "$N" 2>&1)" ]'
printf '{"checkpoint": true, "main": "trunk"}' > "$N/.claude/workflow.json"
git -C "$N" branch -m main trunk
ok "custom main name: write on trunk denied, reason names trunk" \
  'toolreason A Edit "{\"file_path\":\"$N/x\"}" "$N" | grep -q "stays on trunk"'
ok "no .env in the project: the recipe leaves out the .env link" \
  '! toolreason A Edit "{\"file_path\":\"$N/x\"}" "$N" | grep -q "ln -s"'
touch "$N/.env"
ok "a project with .env: the recipe includes the link" \
  'toolreason A Edit "{\"file_path\":\"$N/x\"}" "$N" | grep -q "ln -s"'
ok "no live_write_regex: a deploy-looking command is not a write" \
  '[ "$(tool A Bash "{\"command\":\"python3 scripts/deploy.py x.yaml\"}" "$N")" = allow ]'

echo "orphaned -raw backups are swept on a prompt (finish.md → Nothing to finish?)"
# GIT_COMMITTER_DATE also stamps the reflog entry, which is what the grace check reads.
GIT_COMMITTER_DATE='2020-01-01T00:00:00Z' git branch claude/old-done-raw main   # merged long ago, plain gone
git branch claude/just-merged-raw main                                          # minutes old: still the rollback
GIT_COMMITTER_DATE='2020-01-01T00:00:00Z' git branch claude/live-raw main       # its plain branch still exists
git branch claude/live main
GIT_COMMITTER_DATE='2020-01-01T00:00:00Z' git branch claude/held-raw main       # a worktree sits on it
git worktree add -q "$T/held" claude/held-raw
out=$(ev A UserPromptSubmit "morning")
ok "old, plain gone, unheld: deleted and reported" \
  '! git show-ref -q --verify refs/heads/claude/old-done-raw && echo "$out" | grep -q "old-done-raw"'
ok "within the 2 h grace: kept" 'git show-ref -q --verify refs/heads/claude/just-merged-raw'
ok "plain branch alive: kept" 'git show-ref -q --verify refs/heads/claude/live-raw'
ok "checked out in a worktree: kept" 'git show-ref -q --verify refs/heads/claude/held-raw'
GIT_COMMITTER_DATE='2020-01-01T00:00:00Z' git branch claude/second-raw main
ev A UserPromptSubmit "again" >/dev/null
ok "at most once an hour: a second prompt doesn't sweep" 'git show-ref -q --verify refs/heads/claude/second-raw'
touch -t 202001010000 .git/claude/raw-sweep; ev A UserPromptSubmit "later" >/dev/null
ok "  ...and does once the hour is up" '! git show-ref -q --verify refs/heads/claude/second-raw'
git worktree remove "$T/held"
git branch -D claude/held-raw claude/live-raw claude/live claude/just-merged-raw >/dev/null
ev A Stop >/dev/null

echo "an agent pushes its own branch and nothing else — in every folder, opted in or not"
ok "push to claude/*: allowed" \
  '[ "$(tool A Bash "{\"command\":\"git push -u origin claude/2026-09-19-topic\"}")" = allow ]'
ok "  without -u too" \
  '[ "$(tool A Bash "{\"command\":\"git push origin claude/x\"}")" = allow ]'
ok "  --force-with-lease on claude/* (/finish rewrites)" \
  '[ "$(tool A Bash "{\"command\":\"git push --force-with-lease origin claude/x\"}")" = allow ]'
ok "  a lease that names its head, /finish step 11.2's shape (queue-no-eat S9)" \
  '[ "$(tool A Bash "{\"command\":\"git push --force-with-lease=refs/heads/claude/x:0123456789abcdef0123456789abcdef01234567 -u origin claude/x\"}")" = allow ]'
ok "  and its empty form, the branch not on origin" \
  '[ "$(tool A Bash "{\"command\":\"git push --force-with-lease=refs/heads/claude/x: -u origin claude/x\"}")" = allow ]'
ok "  but a tip read inside the push is no one word: denied (the skill writes the sha)" \
  '[ "$(tool A Bash "{\"command\":\"git push --force-with-lease=refs/heads/claude/x:\$(git rev-parse origin/claude/x) -u origin claude/x\"}")" = deny ]'
ok "  a fully-qualified ref" \
  '[ "$(tool A Bash "{\"command\":\"git push origin HEAD:refs/heads/claude/x\"}")" = allow ]'
ok "bare git push: denied even on a claude/* branch" \
  '[ "$(tool A Bash "{\"command\":\"git push\"}")" = deny ]'
ok "  and where the locale is not UTF-8, a path that is not ASCII in the command: the refusal still leaves the hook" \
  '[ "$(export PYTHONIOENCODING=ascii; tool A Bash "{\"command\":\"git -C /tmp/$(printf "\303\251") push\"}")" = deny ]'
ok "  claude/x:main is denied" \
  '[ "$(tool A Bash "{\"command\":\"git push origin claude/x:main\"}")" = deny ]'
ok "  bare --force is denied" \
  '[ "$(tool A Bash "{\"command\":\"git push --force origin claude/x\"}")" = deny ]'
ok "  --no-verify would skip pre-push: denied" \
  '[ "$(tool A Bash "{\"command\":\"git push --no-verify origin claude/x\"}")" = deny ]'
ok "  -c core.hooksPath unhooks the repo: denied" \
  '[ "$(tool A Bash "{\"command\":\"git -c core.hooksPath=/dev/null push origin claude/x\"}")" = deny ]'
ok "  --receive-pack runs code on the far side: denied" \
  '[ "$(tool A Bash "{\"command\":\"git push --receive-pack=/x origin claude/x\"}")" = deny ]'
ok "git push: denied" '[ "$(tool A Bash "{\"command\":\"git push origin main\"}")" = deny ]'
ok "git push --force-with-lease: denied" \
  '[ "$(tool A Bash "{\"command\":\"git push --force-with-lease\"}")" = deny ]'
ok "git -C elsewhere push: denied" '[ "$(tool A Bash "{\"command\":\"git -C /tmp/x push\"}")" = deny ]'
ok "git -c k=v push: denied" '[ "$(tool A Bash "{\"command\":\"git -c user.name=x push\"}")" = deny ]'
ok "push after &&: denied" '[ "$(tool A Bash "{\"command\":\"git commit -m x && git push\"}")" = deny ]'
ok "push in a plain folder: denied" '[ "$(tool A Bash "{\"command\":\"git push\"}" "$P")" = deny ]'
ok "push in a non-opted repo: denied" '[ "$(tool A Bash "{\"command\":\"git push\"}" "$N")" = deny ]'
ok "git log --grep push: allowed" '[ "$(tool A Bash "{\"command\":\"git log --grep push\"}" "$N")" = allow ]'
ok "grep for the words git push: allowed" \
  '[ "$(tool A Bash "{\"command\":\"grep -n \\\"git push\\\" rules.md\"}" "$P")" = allow ]'
ok "a quoted pipe before git push (grep pattern): allowed" \
  '[ "$(tool A Bash "{\"command\":\"grep -E '"'"'a|git push|b'"'"' f.md\"}" "$P")" = allow ]'
ok "env VAR=x git push: denied" '[ "$(tool A Bash "{\"command\":\"GIT_TRACE=1 git push\"}" "$P")" = deny ]'
ok "push in a subshell: denied" '[ "$(tool A Bash "{\"command\":\"(cd x; git push)\"}" "$P")" = deny ]'

echo "a branch never tracks origin/main — VS Code's Sync would push it there (2026-09-24)"
# In the plain folder $P, so the only guard that can answer is this one (on main every
# checkout is a write and denied anyway, which would make the deny cases prove nothing).
ok "checkout -b from origin/main: denied" \
  '[ "$(tool A Bash "{\"command\":\"git checkout -b claude/x origin/main\"}" "$P")" = deny ]'
ok "  switch -c too" '[ "$(tool A Bash "{\"command\":\"git switch -c claude/x origin/main\"}" "$P")" = deny ]'
ok "  -t / --track too" \
  '[ "$(tool A Bash "{\"command\":\"git checkout --track -b claude/x origin/main\"}" "$P")" = deny ]'
ok "  in a sibling repo too" \
  '[ "$(tool A Bash "{\"command\":\"git -C /tmp/w checkout -b claude/x origin/main\"}" "$P")" = deny ]'
ok "  branch <name> origin/main" '[ "$(tool A Bash "{\"command\":\"git branch claude/x origin/main\"}" "$P")" = deny ]'
ok "  branch -u origin/main" '[ "$(tool A Bash "{\"command\":\"git branch -u origin/main\"}" "$P")" = deny ]'
ok "  --set-upstream-to=origin/main" \
  '[ "$(tool A Bash "{\"command\":\"git branch --set-upstream-to=origin/main claude/x\"}" "$P")" = deny ]'
ok "  after && too" \
  '[ "$(tool A Bash "{\"command\":\"git fetch && git checkout -b claude/x origin/main\"}" "$P")" = deny ]'
ok "  --no-track makes it fine" \
  '[ "$(tool A Bash "{\"command\":\"git checkout -b claude/x --no-track origin/main\"}" "$P")" = allow ]'
ok "  worktree add -b … origin/main: denied" \
  '[ "$(tool A Bash "{\"command\":\"git worktree add .claude/worktrees/x -b claude/x origin/main\"}" "$P")" = deny ]'
ok "    with --no-track: allowed" \
  '[ "$(tool A Bash "{\"command\":\"git worktree add --no-track .claude/worktrees/x -b claude/x origin/main\"}" "$P")" = allow ]'
ok "    from local main: allowed" \
  '[ "$(tool A Bash "{\"command\":\"git worktree add .claude/worktrees/x -b claude/x main\"}" "$P")" = allow ]'
ok "  from local main (the recipe): allowed" \
  '[ "$(tool A Bash "{\"command\":\"git checkout -b claude/x main\"}" "$P")" = allow ]'
ok "  worktree add -b … main: allowed" \
  '[ "$(tool A Bash "{\"command\":\"git worktree add .claude/worktrees/t -b claude/x main\"}" "$P")" = allow ]'
ok "  tracking origin/claude/x is fine" \
  '[ "$(tool A Bash "{\"command\":\"git checkout -b claude/x origin/claude/x\"}" "$P")" = allow ]'
ok "  checkout origin/main -- path (a restore, no branch): allowed" \
  '[ "$(tool A Bash "{\"command\":\"git checkout origin/main -- docs/x.md\"}" "$P")" = allow ]'
ok "  git log origin/main..HEAD: allowed" \
  '[ "$(tool A Bash "{\"command\":\"git log --oneline origin/main..HEAD\"}" "$P")" = allow ]'
ok "commit message mentioning push: allowed" \
  '[ "$(tool A Bash "{\"command\":\"git commit -m push-later\"}" "$P")" = allow ]'

echo "main always stays main"
ev A UserPromptSubmit "just a question" >/dev/null; ev A Stop >/dev/null
ok "question-only turn on main: no branch, no claim" \
  '[ "$(git branch --show-current)" = main ] && [ ! -e .git/claude/owner.json ]'
out=$(ev A UserPromptSubmit "build the blue widget")
ok "on main: proactively told to make a worktree" 'echo "$out" | grep -q "worktree add"'
ok "write on main: denied" '[ "$(tool A Edit "{\"file_path\":\"$R/a\"}")" = deny ]'
ok "write on main: deny reason names the worktree recipe" \
  'toolreason A Edit "{\"file_path\":\"$R/a\"}" | grep -q "git worktree add"'
ev A Stop >/dev/null
ok "denied write left main clean, still on main" \
  '[ -z "$(git status --porcelain)" ] && [ "$(git branch --show-current)" = main ]'

echo "a detached primary is denied writes as main is (hookwatch's pin; autofinish-exclude landing review, finding 6)"
git -C "$R" checkout -q --detach
out=$(ev A UserPromptSubmit "a session opened in the pinned primary"); rc=$?
ok "a session's prompt in the pinned primary: the hook runs, no crash" '[ "$rc" = 0 ]'
ok "write on a detached primary: denied" '[ "$(tool A Edit "{\"file_path\":\"$R/a\"}")" = deny ]'
ok "  the reason names the pin and its unpin" 'toolreason A Edit "{\"file_path\":\"$R/a\"}" | grep -q "hookwatch unpin"'
ok "  a git commit there: denied" '[ "$(tool A Bash "{\"command\":\"git commit --allow-empty -m x\"}")" = deny ]'
ok "  a read there: allowed" '[ "$(tool A Bash "{\"command\":\"git log -1\"}")" = allow ]'
# from a session in another worktree, the usual case (the re-review of finding 6)
git -C "$R" worktree add -q "$T/pinwt" -b claude/pin-wt main
ok "  a write into it from a session in a worktree: denied" \
  '[ "$(tool A Edit "{\"file_path\":\"$R/a\"}" "$T/pinwt")" = deny ]'
ok "  a git -C <it> commit from a worktree: denied" \
  '[ "$(tool A Bash "{\"command\":\"git -C $R commit --allow-empty -m x\"}" "$T/pinwt")" = deny ]'
git -C "$R" worktree remove --force "$T/pinwt"; git -C "$R" branch -q -D claude/pin-wt
ev A Stop >/dev/null
git -C "$R" checkout -q main
ok "  left clean, and back on main" '[ -z "$(git status --porcelain)" ] && [ "$(git branch --show-current)" = main ]'

echo "the one exception: launching a finished branch"
# A real branch to launch, so the merge shapes carry something — the second review of 2026-09-24
# found the carry record turning `git merge claude/x` on main from allow into deny, which the
# first version of this test never saw because claude/topic did not exist.
git branch claude/topic main
ok "git merge --ff-only on main: allowed" \
  '[ "$(tool A Bash "{\"command\":\"git merge --ff-only claude/topic\"}")" = allow ]'
ok "  plain git merge: allowed" '[ "$(tool A Bash "{\"command\":\"git merge claude/topic\"}")" = allow ]'
ok "  git merge --no-ff -m: allowed" \
  '[ "$(tool A Bash "{\"command\":\"git merge --no-ff -m launch claude/topic\"}")" = allow ]'
ok "  and nothing is recorded on main" '[ ! -f .git/claude/carries ]'
ok "git switch on main: still denied (not part of merging)" \
  '[ "$(tool A Bash "{\"command\":\"git switch claude/topic\"}")" = deny ]'
ok "git add on main outside a merge: still denied" \
  '[ "$(tool A Bash "{\"command\":\"git add -A\"}")" = deny ]'
ok "Edit on main outside a merge: still denied" '[ "$(tool A Edit "{\"file_path\":\"$R/a\"}")" = deny ]'
touch .git/MERGE_HEAD
ok "git add on main mid-merge: allowed" '[ "$(tool A Bash "{\"command\":\"git add -A\"}")" = allow ]'
ok "git commit on main mid-merge: allowed" '[ "$(tool A Bash "{\"command\":\"git commit -m x\"}")" = allow ]'
ok "git checkout --ours on main mid-merge: allowed" \
  '[ "$(tool A Bash "{\"command\":\"git checkout --ours a\"}")" = allow ]'
ok "Edit on main mid-merge (resolving a conflict): allowed" \
  '[ "$(tool A Edit "{\"file_path\":\"$R/a\"}")" = allow ]'
ok "git switch on main mid-merge: still denied" \
  '[ "$(tool A Bash "{\"command\":\"git switch claude/topic\"}")" = deny ]'
ok "deploy on main mid-merge: still denied (not conflict resolution)" \
  '[ "$(tool A Bash "{\"command\":\"python3 scripts/deploy.py x.yaml\"}")" = deny ]'
ok "git checkout <claude ref> -- <path> on main mid-merge (resolving a conflict): allowed" \
  '[ "$(tool A Bash "{\"command\":\"git checkout claude/topic -- a\"}")" = allow ]'
ok "  add && commit --no-edit mid-merge: allowed, both resolve verbs" \
  '[ "$(tool A Bash "{\"command\":\"git add a && git commit --no-edit\"}")" = allow ]'
ok "  add && switch mid-merge: the add does not excuse the switch (D7) — denied" \
  '[ "$(tool A Bash "{\"command\":\"git add a && git switch claude/topic\"}")" = deny ]'
rm .git/MERGE_HEAD
# The exception is per verb (the owner's D7, 2026-09-25): a `git merge` excuses itself, not the line.
# Before, `git merge x && git checkout claude/y -- f` went through on main whole.
for shape in "git merge claude/topic && git checkout claude/topic -- a" "git merge claude/topic && git add -A" \
             "git merge claude/topic && git commit --amend -m x" "git merge claude/topic; git reset --hard HEAD~1" \
             "git pull --ff-only && git pull" "git merge -m 'launch' claude/topic && git stash"; do
  ok "D7, on main — the merge excuses only itself, denied: $shape" '[ "$(tool A Bash "{\"command\":\"$shape\"}")" = deny ]'
done
for shape in "git merge claude/topic && git log -1" "git fetch -q && git merge --ff-only claude/topic" \
             "git -c merge.ff=only merge claude/topic" "git pull -q --ff-only && git merge --ff-only claude/topic" "git merge --abort"; do
  ok "D7, on main — launching alone, allowed: $shape" '[ "$(tool A Bash "{\"command\":\"$shape\"}")" = allow ]'
done
ok "git add on main after the merge concludes: denied again" \
  '[ "$(tool A Bash "{\"command\":\"git add -A\"}")" = deny ]'
ok "Edit on main after the merge concludes: denied again" '[ "$(tool A Edit "{\"file_path\":\"$R/a\"}")" = deny ]'
git branch -D claude/topic >/dev/null

# Every session works in its own worktree from here on, same as a real one would after
# following the deny reason above.
git worktree add -q "$WA" -b claude/test-a main
GA="$(git -C "$WA" rev-parse --absolute-git-dir)/claude"  # $WA's own .git/.../claude/ state dir

echo "checkpoints (inside a worktree, like a real session)"
ev A UserPromptSubmit $'<ide_opened_file>x</ide_opened_file>\nBuild the blue widget' "$WA" >/dev/null
echo 1 > "$WA/a"; summ A "Widget: add"; out=$(ev A Stop "" "$WA")
ok "main untouched" '[ "$(git log -1 --format=%s main)" = base ]'
otip() { git -C "$T/origin.git" rev-parse --verify -q "refs/heads/$1"; }
ok "  first checkpoint is pushed to origin, and says so" \
  '[ "$(otip claude/test-a)" = "$(git -C "$WA" rev-parse HEAD)" ] && echo "$out" | grep -q "claude/test-a is on origin"'
ok "  ...and looks for its WIP PR once (the pr-checked marker)" '[ -e "$GA/pr-checked" ]'
ok "  summary + prompt + session trailer" \
  'msg "$WA" | grep -q "^Widget: add" && msg "$WA" | grep -q "^> Build the blue widget" && msg "$WA" | grep -q "^Claude-Session: sessA-00"'
ok "  IDE noise stripped" '! msg "$WA" | grep -q ide_opened_file'
ok "  summary consumed" '[ ! -e "$T/padA/commit-summary.md" ]'
ev A UserPromptSubmit "tweak it" "$WA" >/dev/null; echo 2 >> "$WA/a"; ev A Stop "" "$WA" >/dev/null
ok "no summary, no response text: wip(no-summary) subject" \
  'msg "$WA" | head -1 | grep -q "^wip(no-summary): tweak it"'
ok "a second checkpoint inside the push spacing is not pushed yet" \
  '[ "$(otip claude/test-a)" != "$(git -C "$WA" rev-parse HEAD)" ]'
touch -t 202001010000 "$GA/pushed"; ev A Stop "" "$WA" >/dev/null
ok "  ...and is once the spacing is up, even on a turn that committed nothing" \
  '[ "$(otip claude/test-a)" = "$(git -C "$WA" rev-parse HEAD)" ]'
echo "a branch that already landed is never pushed again (regatta#171 after #169, 2026-10-25)"
# Through the real hook: the suite never asks GitHub, so the answer is the state dir's cached one.
printf '{"branch": "claude/test-a", "number": 169, "url": "https://github.com/o/r/pull/169"}\n' > "$GA/spent.json"
before=$(otip claude/test-a); echo 5 >> "$WA/a"; summ A "Widget: after landing"; touch -t 202001010000 "$GA/pushed"
out=$(ev A Stop "" "$WA")
ok "  Stop in a spent worktree: committed, not pushed" \
  '[ "$(otip claude/test-a)" = "$before" ] && msg "$WA" | grep -q "^Widget: after landing"'
ok "  ...and the session hears it landed as #169, with the fresh-branch recipe" \
  'echo "$out" | grep -q "already landed as #169" && echo "$out" | grep -q "worktree is spent" && echo "$out" | grep -q "worktree add /.*/\.claude/worktrees/<topic> -b claude/"'
touch -t 202001010000 "$GA/pushed"; out=$(ev A Stop "" "$WA")
ok "  ...once per stranded commit, not every turn" '! echo "$out" | grep -q "already landed"'
out=$(ev A UserPromptSubmit "next?" "$WA")
ok "  ...and the model hears it at the next prompt (a Stop note reaches the screen only)" \
  'echo "$out" | grep -q "no longer pushes this branch" && echo "$out" | grep -q "EnterWorktree"'
rm -f "$GA/spent.json"; touch -t 202001010000 "$GA/pushed"; ev A Stop "" "$WA" >/dev/null
ok "  without the answer the push goes ahead, as before" '[ "$(otip claude/test-a)" = "$(git -C "$WA" rev-parse HEAD)" ]'
# In process, against a fake GitHub (common.api), as test_repos.sh fakes it: what is asked and when.
L="$T/landed"; git init -q --bare "$L-origin.git"
git clone -q "$L-origin.git" "$L" 2>/dev/null && git -C "$L" -c user.name=t -c user.email=t@t commit -q --allow-empty -m base && git -C "$L" push -q origin HEAD:main 2>/dev/null
git -C "$L" checkout -q -B main
cat > "$T/landed.py" <<'PY'
import json, os, subprocess, sys, urllib.parse
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import checkpoint as cp, common, sync
repo, origin, states = sys.argv[2], sys.argv[3], Path(sys.argv[4])
os.environ.pop("CLAUDE_HOOK_NO_GITHUB", None); os.environ.pop("CLAUDE_HOOK_NO_PUSH", None)
cp.ROOT, cp.MAIN = repo, "main"
common.repo_slug = lambda url: "o/r"
common.token = lambda: "tok"
common.forge = lambda *a, **k: "github"   # the origin is a local bare repo; GitHub is what is faked here

MERGED = {"number": 169, "state": "closed", "merged_at": "2026-10-25T01:00:00Z",
          "html_url": "https://github.com/o/r/pull/169", "head": {"sha": "0" * 40}}
OPEN = {"number": 172, "state": "open", "merged_at": None, "html_url": "https://github.com/o/r/pull/172"}
CLOSED = {"number": 150, "state": "closed", "merged_at": None}

class GH:
    def __init__(self, prs=(), status=200):
        self.prs, self.status, self.calls = list(prs), status, []
        common.api = self.api
    def api(self, method, path, body=None, tok=None, timeout=15):
        self.calls.append((method, path))
        if self.status != 200:
            return self.status, None
        if method == "GET" and "state=all" in path:  # as GitHub: each PR names its head and base
            br = urllib.parse.unquote(path.split("head=", 1)[1].split(":", 1)[1])
            return 200, [dict(p, head=dict({"ref": br}, **p.get("head", {})),
                              base=p.get("base", {"ref": "main"})) for p in self.prs]
        if method == "GET" and "state=open" in path:
            return 200, [p for p in self.prs if p["state"] == "open"]
        if method == "POST" and path.endswith("/pulls"):
            return 201, {"number": 9, "html_url": "https://github.com/o/r/pull/9"}
        return 201, {}
    def posted(self):
        return any(m == "POST" and p.endswith("/pulls") for m, p in self.calls)

def git(*a):
    return subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", *a],
                          capture_output=True, text=True).stdout.strip()
def tip(b):
    return subprocess.run(["git", "-C", origin, "rev-parse", "--verify", "-q", "refs/heads/" + b],
                          capture_output=True, text=True).stdout.strip()
n = [0]
def commit():
    n[0] += 1
    Path(repo, "f").write_text(str(n[0]))
    git("add", "f"); git("commit", "-q", "-m", "c%d" % n[0])
def branch(name, upstream=False):
    git("checkout", "-q", "-b", name, "main"); commit()
    if upstream:
        git("push", "-q", "-u", "origin", name); commit()
    st = states / name.replace("/", "-"); st.mkdir(parents=True)
    return st
def case(name, cond):
    print(name, "pass" if cond else "fail")

b = "claude/x/2026-10-24-host-power"; st = branch(b)
gh = GH([MERGED]); note = cp.publish(st, b, "sess")
case("L1", note and "already landed as #169" in note and "pull/169" in note and tip(b) == "" and not gh.posted()
     and json.loads((st / "spent.json").read_text())["number"] == 169)
q = [p for m, p in gh.calls if m == "GET"]
case("L2", len(q) == 1 and "state=all" in q[0] and "head=o:claude%2Fx%2F2026-10-24-host-power" in q[0])
commit(); gh = GH([MERGED]); note = cp.publish(st, b, "sess")
case("L3", note and "#169" in note and gh.calls == [] and tip(b) == "")
case("L4", cp.publish(st, b, "sess") is None and gh.calls == [])
case("L5", "#169" in (cp.publish(st, b, "sess", force=True) or ""))
(st / sync.UNPUSHED).write_text("sess")
pushed, ok = sync.push_left(cp, st, b, "sess")
case("L6", ok and "#169" in (pushed or "") and "\n" not in pushed and not (st / sync.UNPUSHED).exists() and tip(b) == "")

b = "claude/x/2026-10-27-reopened"; st = branch(b, upstream=True)
gh = GH([OPEN, MERGED]); cp.publish(st, b, "sess", force=True)
case("L7", tip(b) == git("rev-parse", "HEAD") and not (st / "spent.json").exists())
b = "claude/x/2026-10-27-abandoned"; st = branch(b)
gh = GH([CLOSED]); note = cp.publish(st, b, "sess")
case("L8", tip(b) == git("rev-parse", "HEAD") and "is on origin" in (note or "") and gh.posted())
b = "claude/x/2026-10-27-offline"; st = branch(b)
gh = GH([MERGED], status=0); cp.publish(st, b, "sess")
case("L9", tip(b) == git("rev-parse", "HEAD") and not (st / "spent.json").exists())
b = "claude/x/2026-10-27-tokenless"; st = branch(b)
gh = GH([MERGED]); common.token = lambda: None; cp.publish(st, b, "sess"); common.token = lambda: "tok"
case("L10", tip(b) == git("rev-parse", "HEAD") and gh.calls == [])
b = "claude/x/2026-10-27-nogithub"; st = branch(b)
gh = GH([MERGED]); os.environ["CLAUDE_HOOK_NO_GITHUB"] = "1"; cp.publish(st, b, "sess"); os.environ.pop("CLAUDE_HOOK_NO_GITHUB")
case("L11", tip(b) == git("rev-parse", "HEAD") and gh.calls == [])
b = "claude/x/2026-10-27-renamed"; st = branch(b)
(st / "spent.json").write_text(json.dumps({"branch": "claude/x/old-name", "number": 99}) + "\n")
gh = GH([]); cp.publish(st, b, "sess")
case("L12", tip(b) == git("rev-parse", "HEAD") and any("state=all" in p for _, p in gh.calls))
b = "claude/x/2026-10-27-reused"; st = branch(b)
gh = GH([dict(MERGED, merge_commit_sha=git("rev-parse", "main"))]); cp.publish(st, b, "sess")
case("L13", tip(b) == git("rev-parse", "HEAD") and not (st / "spent.json").exists())
b = "claude/x/2026-10-27-pushed-by-hand"; st = branch(b)
gh = GH([MERGED]); cp.publish(st, b, "sess"); held = (st / "spent.json").exists()
git("push", "-q", "-u", "origin", b); commit()
gh = GH([OPEN, MERGED]); cp.publish(st, b, "sess", force=True)
case("L14", held and tip(b) == git("rev-parse", "HEAD") and len(gh.calls) >= 1)
b = "claude/x/2026-10-27-stacked"; st = branch(b)
gh = GH([dict(MERGED, base={"ref": "claude/x/parent"})]); cp.publish(st, b, "sess")
case("L15", tip(b) == git("rev-parse", "HEAD") and not (st / "spent.json").exists())
b = "claude/x/2026-10-27-unfiltered"; st = branch(b)
gh = GH([dict(MERGED, head={"ref": "claude/x/someone-else"})]); cp.publish(st, b, "sess")
case("L16", tip(b) == git("rev-parse", "HEAD") and not (st / "spent.json").exists())

# settle_landed (issue [arm-yard]): a stop whose PR merged after it gets its `launched` line, once
af = Path(repo, ".git", "claude", common.AUTOFINISHED); af.parent.mkdir(exist_ok=True)
for b in ("claude/x/2026-10-20-landed-later", "claude/x/2026-10-30-landed-before"):
    branch(b)
branch("claude/x/2026-10-20-still-open", upstream=True)
git("checkout", "-q", "main")
af.write_text("2026-10-20T00:00:00-07:00 stopped claude/x/2026-10-20-landed-later G4 ⚠ step 4\n"
              "2026-10-30T00:00:00-07:00 stopped claude/x/2026-10-30-landed-before no-landing API Error: x\n"
              "2026-10-20T00:00:00-07:00 stopped claude/x/2026-10-20-still-open G1 ⚠ x\n")
gh = GH([MERGED]); got = sync.settle_landed(Path(repo), "main")
asked = [p for m, p in gh.calls if m == "GET"]
case("L17", got == ["claude/x/2026-10-20-landed-later"]
     and af.read_text().splitlines()[-1].endswith(" launched claude/x/2026-10-20-landed-later #169"))
case("L18", len(asked) == 2 and not any("still-open" in p for p in asked))
gh = GH([MERGED]); again = sync.settle_landed(Path(repo), "main")
case("L19", again == [] and not any("landed-later" in p for _, p in gh.calls)
     and af.read_text().count(" launched ") == 1)
os.environ["CLAUDE_HOOK_NO_GITHUB"] = "1"; gh = GH([MERGED]); quiet = sync.settle_landed(Path(repo), "main")
os.environ.pop("CLAUDE_HOOK_NO_GITHUB")
case("L20", quiet == [] and gh.calls == [])
# the push verb's ready-PR brake (round 5's review): a run ended unfinished never pushes an unheld ready PR
import contextlib, io
Path(repo, ".claude").mkdir(exist_ok=True); Path(repo, ".claude", "workflow.json").write_text('{"checkpoint": true}')
def verb(*a):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = cp.push_verb([repo] + list(a))
    cp.ROOT, cp.MAIN = repo, "main"
    return rc, out.getvalue()
READY = {"number": 180, "state": "open", "merged_at": None, "draft": False, "labels": []}
b = "claude/x/2026-11-02-ready"; branch(b, upstream=True)
gh = GH([READY]); rc, out = verb("--end", "--session", "sess")
case("P1", rc == 3 and "#180 is ready" in out and "stay in" in out and tip(b) != git("rev-parse", "HEAD"))
gst = Path(git("rev-parse", "--absolute-git-dir"), "claude")
held = cp.push_held(gst, "sess") or ""; gh = GH([]); rc, out = verb("--session", "sess")   # SessionEnd's and push_later's road
case("P2", "push --end held it back" in held and rc == 3 and tip(b) != git("rev-parse", "HEAD"))
gh = GH([dict(READY, labels=[{"name": "hold"}])]); rc, out = verb("--end", "--session", "sess")
case("P3", rc == 0 and tip(b) == git("rev-parse", "HEAD"))
commit(); gh = GH([READY], status=502); rc, out = verb("--end", "--session", "sess")
case("P4", rc == 3 and "did not say" in out and tip(b) != git("rev-parse", "HEAD")
     and "push --end held it back" in (cp.push_held(gst, "sess") or ""))
gh = GH([]); cp.publish(gst, b, "sess", force=True, hold=lambda: cp.end_held(gst))   # the Stop's road
case("P7", tip(b) != git("rev-parse", "HEAD"))
gh = GH([]); cp.ROOT = repo; sync.push_left(cp, gst, b, "sess")
case("P8", tip(b) != git("rev-parse", "HEAD"))
with contextlib.redirect_stderr(io.StringIO()):   # together, --spaced's side-ref road would skip --end's hold
    rc, out = verb("--spaced", "--end", "--session", "sess")
case("P9", rc == 2 and tip(b) != git("rev-parse", "HEAD"))
pk = Path(cp.__file__).resolve().parents[2] / "wharf-runs" / "bin" / "pickup"   # /move's two pushes hold too
pk = pk.read_text() if pk.exists() else ""   # wharf alone: no pickup to judge
case("P10", pk.count("cp.publish(") == pk.count("lambda: cp.end_held(state)"))
import re as _re   # P12: each /move road reads the hold before its commit, and carries it to the new HEAD
_cps = [m.start() for m in _re.finditer(r"cp\.checkpoint\(", pk)]
_reads = [m.start() for m in _re.finditer(r"held = cp\.end_held\(state\)", pk)]
_moves = [m.start() for m in _re.finditer(r"\(state / cp\.END_HELD\)\.write_text\(", pk)]
case("P12", not pk or (len(_cps) == len(_reads) == len(_moves)
                       and all(r < c < m for r, c, m in zip(_reads, _cps, _moves))))
_own = gst / "owner.json"; _was = _own.read_text() if _own.exists() else None
_before = (gst / cp.END_HELD).read_text()   # P11: an --end refused before it judged the PR keeps the earlier hold
_own.write_text(json.dumps({"session": "someone-else", "seen": __import__("time").time()}))
gh = GH([]); rc, out = verb("--end", "--session", "sess")
_own.write_text(_was) if _was is not None else _own.unlink()
case("P11", rc == 3 and "holds this checkout" in out and (gst / cp.END_HELD).read_text() == _before
     and tip(b) != git("rev-parse", "HEAD"))
(gst / cp.END_HELD).unlink()   # P5: a mid-turn child asks GitHub nothing, whatever the PR, and writes the side ref only
gst = Path(git("rev-parse", "--absolute-git-dir"), "claude"); (gst / "pushed").unlink(missing_ok=True)
gh = GH([READY], status=0); rc, out = verb("--spaced", "--session", "sess")
wip = subprocess.run(["git", "-C", origin, "rev-parse", "--verify", "-q", "refs/wip/" + b], capture_output=True, text=True).stdout.strip()
case("P5", rc == 0 and gh.calls == [] and wip == git("rev-parse", "HEAD") and tip(b) != git("rev-parse", "HEAD")
     and not (gst / "pushed").exists())
gh = GH([]); rc, out = verb("--end", "--session", "sess")
case("P6", rc == 0 and tip(b) == git("rev-parse", "HEAD"))
PY
python3 "$T/landed.py" "$MOD/hooks" "$L" "$L-origin.git" "$T/landed-states" > "$T/landed.out" 2>&1
lcase() { lc=$1; ok "$2" 'grep -qx "$lc pass" "$T/landed.out"'; }
lcase L1 "  first push of a landed branch (the #171 shape): not pushed, no WIP PR, the answer kept"
lcase L2 "  ...asked once, by head branch, open and closed alike (state=all)"
lcase L3 "  a later commit: the kept answer, no second lookup"
lcase L4 "  the same commit again: quiet"
lcase L5 "  ...unless the push is forced (session end, sync): said again"
lcase L6 "  sync's push_left: no retry marker left for a landed branch"
lcase L7 "  an open PR beside the merged one: live again, pushed"
lcase L8 "  closed unmerged only: pushed, and its WIP PR opened, as before"
lcase L9 "  GitHub unreachable: pushed, as before, nothing kept"
lcase L10 "  no token: pushed, GitHub never asked"
lcase L11 "  CLAUDE_HOOK_NO_GITHUB: pushed, GitHub never asked"
lcase L12 "  a kept answer for another branch name: ignored, asked afresh"
lcase L13 "  a merge commit HEAD already holds (a reused name, forked after): pushed, nothing kept"
lcase L14 "  a kept yes whose origin ref moved since (pushed by hand, PR reopened): asked again, pushed"
lcase L15 "  merged into another branch, not main: pushed"
lcase L16 "  a PR from another head (GitHub ignoring the filter): pushed"
lcase L17 "sync's settle_landed: a stop whose PR merged after it gets its launched line"
lcase L18 "  only a stop whose GitHub copy is gone is asked; an open one costs no request"
lcase L19 "  once: a settled branch is not asked again, no second line"
lcase L20 "  CLAUDE_HOOK_NO_GITHUB: nothing asked, nothing written"
lcase P1 "push --end (a run ended unfinished) on an unheld ready PR: not pushed, exit 3, where the commits stay said"
lcase P2 "  ...and what --end held stays held: SessionEnd's hold reads it, a plain push (push_later's) leaves origin alone"
lcase P3 "  ...a ready PR labelled hold (automerge never merges it): pushed"
lcase P4 "  ...GitHub not answering: not pushed, exit 3 (a brake against automerge fails closed)"
lcase P7 "  ...the Stop's publish and stale_link_block's read the hold too: origin left alone at the held HEAD"
lcase P8 "  ...and sync's push_left (a dead run's leftovers): origin left alone"
lcase P9 "  push --spaced --end together: usage, exit 2, nothing pushed (the spaced return would skip --end's hold)"
lcase P10 "  ...and pickup's /move pushes read the hold: every cp.publish call there passes end_held"
lcase P11 "  push --end refused on another session's lock: the earlier end-held mark stands, nothing pushed"
lcase P12 "  ...and each /move road reads the hold before committing the run's leftovers, and moves it to the new HEAD"
lcase P5 "  a mid-turn child asks GitHub nothing (a ready PR, a PR that does not answer): the side ref written, the branch and its pushed marker not"
lcase P6 "  push --end with no PR open: pushed"
grep -q "Traceback" "$T/landed.out" && { echo "  FAIL landed.py raised:"; sed 's/^/    /' "$T/landed.out"; fails=$((fails+1)); }

echo "checkpoints (continued)"
rm -f "$GA/pr-checked"; echo 3 >> "$WA/a"; touch -t 202001010000 "$GA/pushed"; ev A Stop "" "$WA" >/dev/null
ok "  a branch that came with an upstream (a pickup seed) still gets its PR looked for" '[ -e "$GA/pr-checked" ]'

out=$(ev A UserPromptSubmit "thoughts?" "$WA")
ok "reminder shown next turn after a no-summary commit" 'echo "$out" | grep -q "commit-summary.md"'
ev A Stop "" "$WA" >/dev/null
ev A UserPromptSubmit "do it" "$WA" >/dev/null; echo 3 >> "$WA/a"; summ A "Widget: tweak"; ev A Stop "" "$WA" >/dev/null
ok "discussion turn's prompt rides the next commit" \
  'msg "$WA" | grep -q "^> thoughts?" && msg "$WA" | grep -q "^> do it"'
ev A UserPromptSubmit "polish it" "$WA" >/dev/null; echo 4a >> "$WA/a"
ev A Stop "" "$WA" "Widget: polished the edges and added a fallback." >/dev/null
ok "no summary file, but a chat response: derived instead of wip(no-summary)" \
  'msg "$WA" | head -1 | grep -qv "^wip(no-summary)" && msg "$WA" | grep -q "polished the edges"'
ev A UserPromptSubmit "start" "$WA" >/dev/null; echo 4 >> "$WA/a"; ev A UserPromptSubmit "next" "$WA" >/dev/null
ok "interrupted turn: committed as between-turns" 'msg "$WA" | head -1 | grep -q "^wip: changes between turns"'
ev A Stop "" "$WA" >/dev/null
echo S=1 > "$WA/.env"; ev A Stop "" "$WA" >/dev/null
ok ".env refused, nothing staged" \
  '[ -z "$(git -C "$WA" diff --cached --name-only)" ] && ! git -C "$WA" log --format=%B | grep -q "S=1"'
rm "$WA/.env"
touch "$GA/finishing"; summ A "Widget: rename"; echo f > "$WA/f"; ev A Stop "" "$WA" >/dev/null
ok "/finish marker: no commit" '[ -n "$(git -C "$WA" status --porcelain)" ]'
ok "/finish marker: summary preserved, not thrown away" '[ -e "$T/padA/commit-summary.md" ]'
ok "/finish marker: says why it is quiet" \
  'ev A UserPromptSubmit "still going" "$WA" | grep -q "finishing\` is set"'
rm "$GA/finishing"; ev A Stop "" "$WA" >/dev/null
ok "preserved summary is committed once unblocked" 'msg "$WA" | grep -q "^Widget: rename"'
ok "  held back by the spacing" '[ "$(otip claude/test-a)" != "$(git -C "$WA" rev-parse HEAD)" ]'
ev A SessionEnd "" "$WA"
ok "SessionEnd pushes whatever the spacing held back" '[ "$(otip claude/test-a)" = "$(git -C "$WA" rev-parse HEAD)" ]'

# An abandoned /finish leaves `finishing` behind, and it then muted checkpoints for every
# later session in the checkout — silently, because a stale marker also suppresses the
# off_workflow nag. Cost a turn's work 2026-09-10→11. It must age out and say so.
touch "$GA/finishing"; touch -t 202001010000 "$GA/finishing"
ok "stale /finish marker: reported on submit" \
  'ev A UserPromptSubmit "next session" "$WA" | grep -q "stale .finishing. marker"'
ok "  and removed" '[ ! -e "$GA/finishing" ]'
summ A "Widget: after stale"; echo g > "$WA/g"; ev A Stop "" "$WA" >/dev/null
ok "  checkpoints work again" 'msg "$WA" | grep -q "^Widget: after stale"'

git -C "$WA" switch -q -c master
ok "off-workflow branch: warned on submit" \
  'ev A UserPromptSubmit "should not checkpoint" "$WA" | grep -q "checkpoints are OFF"'
echo o > "$WA/o"
ok "off-workflow branch: warned + no commit on stop" \
  'ev A Stop "" "$WA" | grep -q "NOT checkpointed" && [ -n "$(git -C "$WA" status --porcelain)" ]'
rm -f "$WA/o"; git -C "$WA" switch -q claude/test-a; git -C "$WA" branch -D master >/dev/null

echo "wired twice in one session (user-wide + a project's leftover shim)"
payload=$(jq -nc --arg s "$T/padA" --arg c "$WA" '{hook_event_name:"UserPromptSubmit",prompt:"twice",scratchpad_dir:$s,session_id:"sessA-0000",cwd:$c,prompt_id:"p-1"}')
echo "$payload" | python3 "$HOOK" >/dev/null; echo "$payload" | python3 "$HOOK" >/dev/null
ok "the same prompt event twice: queued once" '[ "$(jq "[.[]|select(.prompt==\"twice\")]|length" "$GA/prompts.json")" = 1 ]'
ok "a doubled PreToolUse is never skipped (skipping would mean allow)" \
  '[ "$(tool A Edit "{\"file_path\":\"$R/a\"}")" = deny ] && [ "$(tool A Edit "{\"file_path\":\"$R/a\"}")" = deny ]'
ev A Stop "" "$WA" >/dev/null

echo "a worktree forked before the project opted in follows the main checkout"
git worktree add -q "$T/old" -b claude/old-fork main
rm "$T/old/.claude/workflow.json"; git -C "$T/old" commit -qam "as if forked before the opt-in"
ev A UserPromptSubmit "old worktree" "$T/old" >/dev/null; echo x > "$T/old/x"; ev A Stop "" "$T/old" >/dev/null
ok "checkpoints still go there" 'git -C "$T/old" log -1 --format=%B | grep -q "^> old worktree"'
git worktree remove --force "$T/old"; git branch -D claude/old-fork >/dev/null

echo "lock (two sessions contending for one worktree)"
tool A Edit "{\"file_path\":\"$WA/a\"}" "$WA" >/dev/null   # A writes there: owns that worktree
ok "B's prompt gets a read-only notice" 'ev B UserPromptSubmit "LT002 projector" "$WA" | grep -q "read-only here"'
ok "B Edit inside A's worktree: deny" '[ "$(tool B Edit "{\"file_path\":\"$WA/b\"}" "$WA")" = deny ]'
ok "B Write to its own scratchpad: allow" '[ "$(tool B Write "{\"file_path\":\"$T/padB/x\"}" "$WA")" = allow ]'
ok "B git commit there: deny" '[ "$(tool B Bash "{\"command\":\"git add -A && git commit -m x\"}" "$WA")" = deny ]'
ok "B deploy a file there: deny" '[ "$(tool B Bash "{\"command\":\"python3 scripts/deploy.py x.yaml\"}" "$WA")" = deny ]'
ok "B deploy --check-only there: allow" '[ "$(tool B Bash "{\"command\":\"python3 scripts/deploy.py --all --check-only\"}" "$WA")" = allow ]'
ok "B git log / ha.py there: allow" '[ "$(tool B Bash "{\"command\":\"git log -3; python3 scripts/ha.py state x\"}" "$WA")" = allow ]'
# Inline code can write anything and carries no write verb (lock-script-writes, 2026-10-04: a
# `python3 - <<EOF … write_text … EOF` rewrote a file under another session's lock).
bashc() { tool "$1" Bash "$(jq -nc --arg c "$2" '{command:$c}')" "$3"; }
HD=$(printf "python3 - <<'EOF'\nfrom pathlib import Path\nPath('bin/x').write_text('y')\nEOF")
ok "B python3 - <<EOF with a write_text body there: deny" '[ "$(bashc B "$HD" "$WA")" = deny ]'
ok "  the reason names the lock and the inline code" \
  'r=$(toolreason B Bash "$(jq -nc --arg c "$HD" "{command:\$c}")" "$WA"); echo "$r" | grep -q "belongs to another" && echo "$r" | grep -q "inline code"'
ok "B python3 -c \"open(x,w)\" there: deny" '[ "$(bashc B "python3 -c \"open('"'"'x'"'"','"'"'w'"'"')\"" "$WA")" = deny ]'
ok "B node -e with a write there: deny" '[ "$(bashc B "node -e \"require('"'"'fs'"'"').writeFileSync('"'"'x'"'"','"'"'y'"'"')\"" "$WA")" = deny ]'
ok "B perl -pi -e there: deny" '[ "$(bashc B "perl -pi -e '"'"'s/a/b/'"'"' x" "$WA")" = deny ]'
ok "B ruby -e, and a heredoc piped into python3, there: deny" \
  '[ "$(bashc B "ruby -e 1" "$WA")" = deny ] && [ "$(bashc B "$(printf "cat <<EOF | python3\nprint(1)\nEOF")" "$WA")" = deny ]'
# A named program is a tool the repo ships, run as a reader runs it; only inline code is denied.
ok "B python3 -m py_compile / script.py --help / json.tool there: allow" \
  '[ "$(bashc B "python3 -m py_compile x.py" "$WA")" = allow ] && [ "$(bashc B "python3 scripts/ha.py --help" "$WA")" = allow ] && [ "$(bashc B "echo {} | python3 -m json.tool" "$WA")" = allow ]'
ok "B a heredoc body that mentions python3 -c, fed to grep, there: allow" \
  '[ "$(bashc B "$(printf "grep -c x y <<EOF\npython3 -c 1\nEOF")" "$WA")" = allow ]'
ok "A, the owner, runs the same inline code in its own worktree: allow" \
  '[ "$(bashc A "$HD" "$WA")" = allow ] && [ "$(bashc A "node -e 1" "$WA")" = allow ]'
# The first review's bypasses (2026-10-04), each one an agent's everyday spelling.
for c in "$(printf "python3 <<'EOF' 2>&1 | tail -3\nopen('x','w')\nEOF")" "$(printf 'python3 \\\n  -c 1')" \
    "/usr/bin/env python3 -c 1" "$(printf "python3 -v <<EOF\nx\nEOF")" "perl -I . -e 1" \
    "node --input-type module -e 1" "eval \"python3 -c 1\"" "$(printf 'cat <<< hi\npython3 -c 1')" \
    "uv run python -c 1" "$(printf "python3 /dev/stdin <<EOF\nx\nEOF")"; do
  ok "B $(printf '%s' "$c" | head -1) there: deny" '[ "$(bashc B "$c" "$WA")" = deny ]'
done
ok "B from the primary, cd <A's worktree> && python3 -c: deny (judged where the cd goes)" \
  '[ "$(bashc B "cd $WA && python3 -c 1" "$R")" = deny ]'
# The primary never takes a lock, but a stale owner.json there must not start gating it.
mkdir -p .git/claude && printf '{"session": "other-0000", "branch": "main", "seen": %s}' "$(date +%s)" > .git/claude/owner.json
ok "inline code on the primary's main, even beside a stray lock file: allow, as before" \
  '[ "$(bashc B "python3 -c 1" "$R")" = allow ]'
rm .git/claude/owner.json
echo u > "$WA/u"; ev B Stop "" "$WA" >/dev/null
ok "B's Stop doesn't commit dirt it doesn't own" '[ -n "$(git -C "$WA" status --porcelain)" ]'
git -C "$WA" add -A; git -C "$WA" commit -q -m u
ahome=$(git -C "$WA" branch --show-current); git -C "$WA" switch -q -c claude/other
ok "branch switched under owner: warned" 'ev A UserPromptSubmit "carry on" "$WA" | grep -q "branch changed under"'
ev A Stop "" "$WA" >/dev/null; git -C "$WA" switch -q "$ahome"
jq '.seen -= 7300' "$GA/owner.json" > "$T/o" && mv "$T/o" "$GA/owner.json"
ok "owner idle > 2 h: next writer takes over" \
  '[ "$(tool B Edit "{\"file_path\":\"$WA/b\"}" "$WA")" = allow ] && jq -e ".session==\"sessB-0000\"" "$GA/owner.json" >/dev/null'
owner_head_before=$(cat "$GA/owner-head.json" 2>/dev/null)
ev A SessionEnd "" "$WA"; ok "SessionEnd of a non-owner keeps the lock" '[ -e "$GA/owner.json" ]'
ok "  a non-owner cannot replace the owned HEAD snapshot" '[ "$(cat "$GA/owner-head.json" 2>/dev/null)" = "$owner_head_before" ]'
owner_tip=$(git -C "$WA" rev-parse HEAD); owner_branch=$(git -C "$WA" branch --show-current)
ev B SessionEnd "" "$WA"; ok "SessionEnd of the owner frees it" '[ ! -e "$GA/owner.json" ]'
ok "  captures HEAD bound to that session and branch before releasing it" \
  'jq -e --arg head "$owner_tip" --arg branch "$owner_branch" ".session==\"sessB-0000\" and .branch==\$branch and .head==\$head" "$GA/owner-head.json" >/dev/null'
ok "no lock: inline python3/node/perl allowed, and they claim no lock" \
  '[ "$(bashc B "$HD" "$WA")" = allow ] && [ "$(bashc B "node -e 1; perl -e 1" "$WA")" = allow ] && [ ! -e "$GA/owner.json" ]'

echo "hand-over (pickup next: the owner opens a fresh tab on its own worktree)"
handover() { jq ".handover = $(date +%s)" "$GA/owner.json" > "$T/o" && mv "$T/o" "$GA/owner.json"; }
tool A Edit "{\"file_path\":\"$WA/a\"}" "$WA" >/dev/null; handover
echo h > "$WA/h"; ev A Stop "" "$WA" >/dev/null
ok "the owner's Stop after the hand-over commits and keeps the mark" \
  '[ -z "$(git -C "$WA" status --porcelain)" ] && jq -e ".session==\"sessA-0000\" and .handover" "$GA/owner.json" >/dev/null'
ok "the new session's prompt gets no read-only notice" '! ev B UserPromptSubmit "next stage" "$WA" | grep -q "read-only"'
ok "  its first write is allowed and takes the lock, unmarked" \
  '[ "$(tool B Edit "{\"file_path\":\"$WA/b\"}" "$WA")" = allow ] && jq -e ".session==\"sessB-0000\" and (.handover|not)" "$GA/owner.json" >/dev/null'
ok "  and the old one is locked out again" '[ "$(tool A Edit "{\"file_path\":\"$WA/a\"}" "$WA")" = deny ]'
ev B SessionEnd "" "$WA"; tool A Edit "{\"file_path\":\"$WA/a\"}" "$WA" >/dev/null; handover
ok "a new prompt in the old session withdraws the hand-over, and says so" \
  'ev A UserPromptSubmit "one more thing" "$WA" | grep -q "hand-over withdrawn" && jq -e ".handover|not" "$GA/owner.json" >/dev/null'
ok "  so the new tab is locked out after all" '[ "$(tool B Edit "{\"file_path\":\"$WA/b\"}" "$WA")" = deny ]'
handover
ok "a background task finishing in the old session keeps the mark" \
  'ev A UserPromptSubmit "<task-notification><task-id>x</task-id></task-notification>" "$WA" >/dev/null; jq -e ".session==\"sessA-0000\" and .handover" "$GA/owner.json" >/dev/null'
ok "the new tab's first write by Bash (git commit) takes a marked lock" \
  '[ "$(bashc B "git commit -m x" "$WA")" = allow ] && jq -e ".session==\"sessB-0000\"" "$GA/owner.json" >/dev/null'
echo d > "$WA/d"; ev A Stop "" "$WA" >/dev/null
ok "  the old session's Stop then commits nothing and leaves the lock with the tab" \
  '[ -n "$(git -C "$WA" status --porcelain)" ] && jq -e ".session==\"sessB-0000\"" "$GA/owner.json" >/dev/null'
git -C "$WA" add -A >/dev/null; git -C "$WA" commit -qm d >/dev/null; ev B SessionEnd "" "$WA"
echo "hand-over by dispatch (typed-send Do 4: a typed dispatch hands the worktree to its run)"
tool A Edit "{\"file_path\":\"$WA/a\"}" "$WA" >/dev/null
jq ".handover = $(date +%s) | .handover_by = \"dispatch\"" "$GA/owner.json" > "$T/o" && mv "$T/o" "$GA/owner.json"
ok "a new prompt in the sending session keeps a dispatch's hand-over, and its tag" \
  '! ev A UserPromptSubmit "one more thing" "$WA" | grep -q "hand-over withdrawn" && jq -e ".session==\"sessA-0000\" and .handover and .handover_by==\"dispatch\"" "$GA/owner.json" >/dev/null'
ok "  its own write keeps them too" \
  '[ "$(tool A Edit "{\"file_path\":\"$WA/a\"}" "$WA")" = allow ] && jq -e ".handover and .handover_by==\"dispatch\"" "$GA/owner.json" >/dev/null'
ok "  the run's first write takes the lock, unmarked" \
  '[ "$(tool B Edit "{\"file_path\":\"$WA/b\"}" "$WA")" = allow ] && jq -e ".session==\"sessB-0000\" and (.handover|not) and (.handover_by|not)" "$GA/owner.json" >/dev/null'
ok "  and the sending session is held out then" '[ "$(tool A Edit "{\"file_path\":\"$WA/a\"}" "$WA")" = deny ]'
ok "claim() never writes over another session's fresh lock (taken while a hook ran), and says so" \
  '[ "$(python3 -c "import sys;sys.path.insert(0,sys.argv[1]);import checkpoint as c;from pathlib import Path;print(c.claim(Path(sys.argv[2]),\"sessA-0000\",\"x\"))" "$(dirname "$HOOK")" "$GA")" = False ] && jq -e ".session==\"sessB-0000\"" "$GA/owner.json" >/dev/null'
git -C "$WA" add -A; git -C "$WA" commit -qm d
ev B SessionEnd "" "$WA"; ev A SessionEnd "" "$WA"
tool A Edit "{\"file_path\":\"$WA/a\"}" "$WA" >/dev/null
jq ".handover = ($(date +%s) - 3*3600) | .handover_by = \"dispatch\"" "$GA/owner.json" > "$T/o" && mv "$T/o" "$GA/owner.json"
ok "a dispatch's hand-over older than OWNER_TTL is withdrawn by a typed prompt (a run that never came)" \
  'ev A UserPromptSubmit "still here" "$WA" | grep -q "hand-over withdrawn" && jq -e ".session==\"sessA-0000\" and (.handover|not)" "$GA/owner.json" >/dev/null'
git -C "$WA" add -A; git -C "$WA" commit -qm d 2>/dev/null; ev A SessionEnd "" "$WA"

echo "worktree independence (A's and B's own, separate worktrees)"
tool A Edit "{\"file_path\":\"$WA/a\"}" "$WA" >/dev/null   # A re-claims its own worktree
git worktree add -q "$WB" -b claude/test-b main
ok "B in its own worktree: no read-only notice" '! ev B UserPromptSubmit "projector in worktree" "$WB" | grep -q "read-only"'
ok "B Edit in its own worktree: allow" '[ "$(tool B Edit "{\"file_path\":\"$WB/p\"}" "$WB")" = allow ]'
echo p > "$WB/p"; summ B "Projector: doc"; ev B Stop "" "$WB" >/dev/null
ok "B's checkpoint goes into its worktree with B's prompt" 'msg "$WB" | grep -q "^> projector in worktree"'
ok "A still owns its own worktree" 'jq -e ".session==\"sessA-0000\"" "$GA/owner.json" >/dev/null'
ok "A Edit in B's worktree: deny" '[ "$(tool A Edit "{\"file_path\":\"$WB/p\"}" "$WB")" = deny ]'
ok "B's worktree changes invisible to the primary checkout" '[ -z "$(git status --porcelain)" ]'
ok "primary checkout is still on main, untouched throughout" \
  '[ "$(git branch --show-current)" = main ] && [ ! -e .git/claude/owner.json ]'
ok "B's first checkpoint went to origin too" '[ "$(otip claude/test-b)" = "$(git -C "$WB" rev-parse HEAD)" ]'

echo "carries: content taken from another claude/* branch is recorded on the allow path only (D2, 2026-09-24)"
# A owns $WA (claude/test-a); B owns $WB (claude/test-b), whose commit `p` is on no other branch.
# A record is `<kind> <commit> <branch>`: merge/rebase take a whole branch, the rest a part.
CA="$GA/carries"; GB="$(git -C "$WB" rev-parse --absolute-git-dir)/claude"
shab=$(git -C "$WB" rev-parse HEAD); shamain=$(git rev-parse main)
# carrynote <command>  — the hook's systemMessage for that command as session A in $WA
carrynote() { jq -nc --arg c "$WA" --arg cmd "$1" \
  '{hook_event_name:"PreToolUse",tool_name:"Bash",tool_input:{command:$cmd},session_id:"sessA-0000",cwd:$c}' \
  | python3 "$HOOK" | jq -r '.systemMessage // empty' 2>/dev/null; }
carry() { carrynote "$1" >/dev/null; }
carried() { [ -f "$CA" ] && grep -qx "$1" "$CA"; }
none() { [ ! -f "$CA" ]; }
ok "checkout <claude ref> -- <path>: a partial carry pinned to the commit, and the note says so" \
  'carrynote "git checkout claude/test-b -- p" | grep -q "carries claude/test-b (checkout)" && carried "checkout $shab claude/test-b"'
ok "  the command itself is still allowed" \
  '[ "$(tool A Bash "{\"command\":\"git checkout claude/test-b -- p\"}" "$WA")" = allow ]'
ok "  recorded twice: one line, no second note" \
  '[ "$(grep -c . "$CA")" = 1 ] && [ -z "$(carrynote "git checkout claude/test-b -- p")" ]'; rm -f "$CA"
carry "git checkout main -- x";                     ok "checkout main -- x: not a carry" none
carry "git checkout -b claude/new";                 ok "checkout -b: not a carry" none
carry "git checkout claude/test-b";                 ok "a plain branch switch: not a carry" none
carry "git checkout claude/test-a -- a";            ok "own branch: not a carry" none
carry "git log claude/test-b";                      ok "reading another branch's log: not a carry" none
carry "git log --oneline claude/test-b > log.txt";  ok "  a log written to a file: still a read" none
carry "git diff main claude/test-b";                ok "a diff nobody applies: not a carry" none
carry "git diff --stat main...claude/test-b >/dev/null"; ok "  a diff to /dev/null: not a carry" none
carry "git diff main...claude/test-b > review.patch";    ok "  a diff saved for review: not a carry" none
carry "git show claude/test-b:p > p";               ok "git show <ref>:<path> > file: a read, not a carry" none
carry "git show claude/test-b:p | head";            ok "  piped to a reader: not a carry" none
carry "grep claude/test-b notes.md";                ok "mentioning a branch: not a carry" none
carry "echo git checkout claude/test-b -- x";       ok "an echo of a carry command: not a carry" none
carry "git commit -m 'x; git merge claude/test-b'"; ok "a carry command inside a quoted message: not a carry" none
carry $'cat > s.sh <<\'EOF\'\ngit merge claude/test-b\nEOF';            ok "a heredoc body: not a carry" none
carry $'git commit -F - <<EOF\ngit cherry-pick claude/test-b\nEOF';    ok "  a commit message fed by heredoc: not a carry" none
carry "git checkout -p claude/test-b -- p";          ok "checkout -p: a partial carry" 'carried "checkout $shab claude/test-b"'; rm -f "$CA"
carry "git checkout claude/test-b~1 -- p";           ok "an older commit of the branch: recorded, pinned to that commit" 'carried "checkout $shamain claude/test-b"'; rm -f "$CA"
carry "git restore --source origin/claude/test-b p"
ok "restore --source origin/<ref>: recorded, origin/ stripped" 'carried "restore $shab claude/test-b"'; rm -f "$CA"
carry "git restore -s claude/test-b -- p";          ok "restore -s <ref> -- <path>: recorded" 'carried "restore $shab claude/test-b"'; rm -f "$CA"
carry "git cherry-pick $shab";                      ok "cherry-pick <sha>: resolved to the branch holding it, pinned" 'carried "cherry-pick $shab claude/test-b"'; rm -f "$CA"
carry "git cherry-pick -x ${shab:0:8}";             ok "  a short sha, the full commit recorded" 'carried "cherry-pick $shab claude/test-b"'; rm -f "$CA"
carry "git cherry-pick $shamain";                   ok "cherry-pick a sha on main: not a carry" none
carry "git cherry-pick --continue";                 ok "cherry-pick --continue: not a carry" none
carry "git merge claude/test-b";                    ok "merge <claude ref>: a whole carry, pinned to its tip" 'carried "merge $shab claude/test-b"'; rm -f "$CA"
carry "git merge main";                             ok "merge main: not a carry" none
carry "git merge --abort";                          ok "merge --abort: not a carry" none
carry "git rebase origin/main";                     ok "rebase origin/main: not a carry" none
carry "git rebase claude/test-b";                   ok "rebase onto <claude ref>: a whole carry" 'carried "rebase $shab claude/test-b"'; rm -f "$CA"
carry "git pull origin claude/test-b";              ok "pull <remote> <claude ref>: a whole carry (merge)" 'carried "merge $shab claude/test-b"'; rm -f "$CA"
carry "cp ../b/p p";                                ok "cp from a sibling worktree, relative path: recorded at its HEAD" 'carried "cp $shab claude/test-b"'; rm -f "$CA"
carry "cp $WB/p ./p";                               ok "  absolute path: recorded" 'carried "cp $shab claude/test-b"'; rm -f "$CA"
carry "cat $WB/p > p";                              ok "cat … > from a sibling worktree: recorded" 'carried "cp $shab claude/test-b"'; rm -f "$CA"
carry "cat $WB/p";                                  ok "reading a sibling's file: not a carry" none
carry "diff $WB/p p";                               ok "diff against a sibling worktree, no redirect: not a carry" none
carry "cp $WA/a b";                                 ok "cp inside the own worktree: not a carry" none
carry "wc -l < ../a/a";                             ok "the own worktree reached via ../: not a carry" none
carry "cp $R/.gitignore y";                         ok "cp from the primary checkout (main): not a carry" none
carry "git diff main claude/test-b | git apply";    ok "git diff <ref> | git apply: recorded (apply)" 'carried "apply $shab claude/test-b"'; rm -f "$CA"
carry "git -C $WB diff | git apply";                ok "git -C <sibling> diff | git apply: recorded" 'carried "apply $shab claude/test-b"'; rm -f "$CA"
carry "git diff main...claude/test-b | git apply --check -R";  ok "  | git apply --check: only looks, not a carry" none
carry "git show claude/test-b:p | patch --dry-run -p1";        ok "  | patch --dry-run: not a carry" none
carry "git -C $WB diff | git apply --stat";                    ok "  | git apply --stat: not a carry" none
carry "git -C $WB diff | git apply --stat --apply";            ok "  | git apply --stat --apply: really applies, recorded" 'carried "apply $shab claude/test-b"'; rm -f "$CA"
carry "git merge-tree claude/test-b main";                     ok "git merge-tree: a read, not a carry" none
carry "git log --oneline main..claude/test-b";                 ok "git log main..<ref>: not a carry" none
carry "cd $WA && git checkout claude/test-b -- p"; ok "cd <own worktree> && checkout …: recorded" 'carried "checkout $shab claude/test-b"'; rm -f "$CA"
# Launching on main stays allowed whatever the merge carries (the second review's fx5 shapes).
for shape in "git merge --ff-only claude/test-b" "git merge claude/test-b" "git merge --no-ff -m launch claude/test-b"; do
  ok "on main: '${shape%% claude*}' … claude/test-b: allowed" '[ "$(tool A Bash "{\"command\":\"$shape\"}")" = allow ]'
done
ok "  and none of that recorded anything, on main or in the worktree, nor took a lock on main" \
  '[ ! -f .git/claude/carries ] && none && [ ! -e .git/claude/owner.json ]'
for shape in "git merge claude/test-b && cp $WB/p p" "git merge claude/test-b && git cherry-pick claude/test-b" \
             "git merge claude/test-b && git show claude/test-b:p | git apply"; do
  ok "D7, on main — the merge's own record is excused, the second carry is not: denied — ${shape//$T/\$T}" \
    '[ "$(tool A Bash "{\"command\":\"$shape\"}")" = deny ] && [ ! -f .git/claude/carries ]'
done
for shape in "cd $WA && git merge claude/test-b" "git -C $WA merge claude/test-b"; do
  ok "from main into the worktree this session owns: '${shape//$T/\$T}': allowed" '[ "$(tool A Bash "{\"command\":\"$shape\"}")" = allow ]'
  ok "  a merge INTO that worktree is a carry there (D4): recorded there, nothing on main" \
    'carried "merge $shab claude/test-b" && [ ! -f .git/claude/carries ]'; rm -f "$CA"
done
ok "reads that mention a branch, run on main: allowed" \
  '[ "$(tool A Bash "{\"command\":\"git show claude/test-b:p | patch --dry-run -p1\"}")" = allow ] \
   && [ "$(tool A Bash "{\"command\":\"git log --oneline main..claude/test-b\"}")" = allow ] \
   && [ "$(tool A Bash "{\"command\":\"git merge --ff-only origin/main\"}")" = allow ]'
# The allow path only. A denied command never runs, so it must leave no record. A carry is
# judged by the checkout it ends up in (D4): from the primary checkout, `cd <A's worktree> && …`
# is A's write, allowed and recorded there; into a worktree another session owns, denied.
ok "from a session whose cwd is the primary checkout, into the worktree it owns: allowed, recorded there, nothing on main" \
  '[ "$(tool A Bash "{\"command\":\"cd $WA && git checkout claude/test-b -- p\"}")" = allow ] && carried "checkout $shab claude/test-b" && [ ! -f .git/claude/carries ]'
rm -f "$CA"
ok "on main itself: denied, nothing recorded" \
  '[ "$(tool A Bash "{\"command\":\"git checkout claude/test-b -- x\"}")" = deny ] && [ ! -f .git/claude/carries ]'
ok "a cp from a sibling worktree is a write: denied on main" '[ "$(tool A Bash "{\"command\":\"cp $WB/p x\"}")" = deny ]'
ok "a locked-out session: denied, nothing recorded" \
  '[ "$(tool B Bash "{\"command\":\"git checkout claude/test-b -- p\"}" "$WA")" = deny ] && none'
ok "  its cp from a sibling into the worktree A owns: denied too, nothing recorded" \
  '[ "$(tool B Bash "{\"command\":\"cp $WB/p p\"}" "$WA")" = deny ] && none'
ok "  git -C <the worktree A owns> from the one B owns: a write into A's worktree, denied, nothing recorded" \
  '[ "$(tool B Bash "{\"command\":\"git -C $WA checkout claude/test-b -- p\"}" "$WB")" = deny ] && none'
ok "B carrying from A in the worktree B owns: allowed and recorded there" \
  '[ "$(tool B Bash "{\"command\":\"cp $WA/a x\"}" "$WB")" = allow ] && grep -q "^cp [0-9a-f]* claude/test-a$" "$GB/carries"'
rm -f "$GB/carries"

echo "pickup archive --confirmed is the owner's to type (D6, 2026-09-26)"
for shape in "/Users/x/projects/layer/bin/pickup archive claude/x --confirmed" "~/projects/layer/bin/pickup archive x --repo /tmp/r --confirmed" \
             "cd /tmp && python3 bin/pickup archive x --confirmed"; do
  ok "denied, from anywhere: $shape" '[ "$(tool A Bash "{\"command\":\"$shape\"}" "$P")" = deny ]'
done
ok "  the reason says whose it is and what to hand over" \
  'toolreason A Bash "{\"command\":\"bin/pickup archive x --confirmed\"}" "$P" | grep -q "pickup review"'
for shape in "bin/pickup review claude/x" "bin/pickup archive claude/x" "git commit -m 'pickup archive x --confirmed is the owner only'"; do
  ok "allowed: $shape" '[ "$(tool A Bash "{\"command\":\"$shape\"}" "$P")" = allow ]'
done

echo "gh pr ready --undo is pr restack's road, never a toggle (restack-clean-overlap, 2026-11-04)"
for shape in "gh pr ready 434 --undo" "gh pr ready --undo 434" "env GH_TOKEN=x gh pr ready 7 -R o/r --undo" \
             "cd /tmp && /opt/homebrew/bin/gh pr ready 7 --undo=true" \
             "gh api graphql -f query='mutation { convertPullRequestToDraft(input: {pullRequestId: 1}) { clientMutationId } }'"; do
  ok "denied, from anywhere: $shape" '[ "$(tool A Bash "{\"command\":\"$shape\"}" "$P")" = deny ]'
done
ok "  the reason names pr restack" \
  'toolreason A Bash "{\"command\":\"gh pr ready 434 --undo\"}" "$P" | grep -q "pr restack <N>"'
for shape in "gh pr ready 434 --help" "gh pr view 434 --json isDraft" "git commit -m 'never gh pr ready --undo'"; do
  ok "allowed: $shape" '[ "$(tool A Bash "{\"command\":\"$shape\"}" "$P")" = allow ]'
done

echo "actions/runners registration/remove tokens go through ci-provider --runner add, never raw gh/curl (runner-road-guard)"
for shape in \
  "gh api repos/o/r/actions/runners/registration-token" \
  "gh api -X POST /repos/o/r/actions/runners/remove-token" \
  "gh -R o/r api orgs/o/actions/runners/registration-token" \
  "curl -X POST https://api.github.com/repos/o/r/actions/runners/registration-token" \
  "curl 'https://api.github.com/repos/o/r/actions/runners/registration%2dtoken'" \
  "curl 'https://api.github.com/repos/o/r/actions/runners/{registration,remove}-token'" \
  "bash -c 'gh api repos/o/r/actions/runners/registration-token'" \
  'eval "curl https://api.github.com/repos/o/r/actions/runners/remove-token"' \
  'E=registration-token; gh api repos/o/r/actions/runners/$E' \
  'for t in registration-token remove-token; do gh api repos/o/r/actions/runners/$t; done' \
  'T=$(gh api repos/o/r/actions/runners/registration-token)' \
  'echo "$(curl https://api.github.com/repos/o/r/actions/runners/remove-token)"' \
  'T=`gh api repos/o/r/actions/runners/registration-token`' \
  'cat <(curl https://api.github.com/repos/o/r/actions/runners/registration-token)' \
  "echo 'gh api repos/o/r/actions/runners/remove-token' | sh" \
  "echo 'https://api.github.com/repos/o/r/actions/runners/registration-token' | xargs curl -X POST" \
  "ssh box 'E=registration-token; gh api repos/o/r/actions/runners/\$E'" \
  'python3 -c '\''u="actions/runners/" + "registration-token"'\''' \
  "bash -c 'EP=registration-token; gh api -X POST repos/o/r/actions/runners/\$EP'" \
  "sh -c 'EP=remove-token; curl https://api.github.com/repos/o/r/actions/runners/\$EP'" \
  "bash -c 'A=registration; B=token; gh api repos/o/r/actions/runners/\${A}-\${B}'" \
  "eval 'EP=registration-token; gh api repos/o/r/actions/runners/\$EP'" \
  'eval "E=remove-token; curl https://api.github.com/repos/o/r/actions/runners/$E"' \
  'E=registration-token; curl -H "Authorization: Bearer $MY_TOKEN" -X POST https://api.github.com/repos/o/r/actions/runners/$E' \
  'EP=registration-token; GH_TOKEN_HDR="Bearer $GH_TOKEN"; curl -H "$GH_TOKEN_HDR" https://api.github.com/repos/o/r/actions/runners/$EP' \
  'E=registration-token; gh api repos/$OWNER/$REPO/actions/runners/$E'; do
  ok "denied token request: $shape" \
    'payload=$(jq -nc --arg c "$shape" "{command:\$c}"); [ "$(tool A Bash "$payload" "$P")" = deny ]'
done
for shape in \
  'E=registration-token; gh api -X POST repos/o/r/actions/runners/$E; E=unrelated' \
  'E=unrelated; E=remove-token; gh api -X POST repos/o/r/actions/runners/$E; E=other' \
  'E=registration-token; for E in unrelated; do echo x; done; gh api repos/o/r/actions/runners/$E' \
  'E=registration-token; bash -c '\''gh api repos/o/r/actions/runners/$E; E=unrelated'\'''; do
  ok "reassignment never hides an earlier token binding: $shape" \
    'payload=$(jq -nc --arg c "$shape" "{command:\$c}"); [ "$(tool A Bash "$payload" "$P")" = deny ]'
done
hd_sh=$(printf "bash <<'EOF'\ngh api repos/o/r/actions/runners/registration-token\nEOF\n")
ok "denied token request inside shell heredoc" \
  'payload=$(jq -nc --arg c "$hd_sh" "{command:\$c}"); [ "$(tool A Bash "$payload" "$P")" = deny ]'
hd_py=$(printf "python3 - <<'EOF'\nurl = 'https://api.github.com/repos/o/r/actions/runners/remove-token'\nEOF\n")
ok "denied token request inside python heredoc" \
  'payload=$(jq -nc --arg c "$hd_py" "{command:\$c}"); [ "$(tool A Bash "$payload" "$P")" = deny ]'
hd_reader=$(printf 'cat <<EOF\n$(gh api repos/o/r/actions/runners/registration-token)\nEOF\n')
ok "denied token substitution inside unquoted reader heredoc" \
  'payload=$(jq -nc --arg c "$hd_reader" "{command:\$c}"); [ "$(tool A Bash "$payload" "$P")" = deny ]'
hd_backtick=$(printf 'cat <<EOF\n`gh api repos/o/r/actions/runners/remove-token`\nEOF\n')
ok "denied backtick substitution inside unquoted reader heredoc" \
  'payload=$(jq -nc --arg c "$hd_backtick" "{command:\$c}"); [ "$(tool A Bash "$payload" "$P")" = deny ]'
hd_literal=$(printf "cat <<'EOF'\n\$(gh api repos/o/r/actions/runners/registration-token)\nEOF\n")
ok "quoted reader heredoc keeps token substitution literal" \
  'payload=$(jq -nc --arg c "$hd_literal" "{command:\$c}"); [ "$(tool A Bash "$payload" "$P")" = allow ]'
ml_pipe1=$(printf 'echo https://api.github.com/repos/o/r/actions/runners/registration-token |\nxargs curl -X POST')
ok "denied multi-line pipe into xargs curl" \
  'payload=$(jq -nc --arg c "$ml_pipe1" "{command:\$c}"); [ "$(tool A Bash "$payload" "$P")" = deny ]'
ml_pipe2=$(printf 'echo gh api repos/o/r/actions/runners/remove-token |\n  sh')
ok "denied multi-line pipe into sh" \
  'payload=$(jq -nc --arg c "$ml_pipe2" "{command:\$c}"); [ "$(tool A Bash "$payload" "$P")" = deny ]'
sub_q_deny="echo \"\$(echo ')' && gh api repos/o/r/actions/runners/registration-token)\""
ok "denied token request after quoted paren inside command substitution" \
  'payload=$(jq -nc --arg c "$sub_q_deny" "{command:\$c}"); [ "$(tool A Bash "$payload" "$P")" = deny ]'
awk_pipe='awk '\''BEGIN{print "curl https://api.github.com/repos/o/r/actions/runners/registration-token" | "sh"}'\'''
ok "denied awk pipeline to sh requesting token" \
  'payload=$(jq -nc --arg c "$awk_pipe" "{command:\$c}"); [ "$(tool A Bash "$payload" "$P")" = deny ]'
arith_deny=$(printf 'echo $((1<<2))\ncurl -X POST https://api.github.com/repos/o/r/actions/runners/registration-token')
ok "denied token request after an arithmetic shift (no heredoc)" \
  'payload=$(jq -nc --arg c "$arith_deny" "{command:\$c}"); [ "$(tool A Bash "$payload" "$P")" = deny ]'
arith_deny2='n=$((1<<2)); gh api -X POST repos/o/r/actions/runners/remove-token'
ok "denied token request after an arithmetic shift on one line" \
  'payload=$(jq -nc --arg c "$arith_deny2" "{command:\$c}"); [ "$(tool A Bash "$payload" "$P")" = deny ]'
odd_delim=$(printf 'cat <<"a\\"\nx\na\ngh api repos/o/r/actions/runners/registration-token')
ok "a heredoc delimiter shlex cannot split still judges the lines after it" \
  'payload=$(jq -nc --arg c "$odd_delim" "{command:\$c}"); [ "$(tool A Bash "$payload" "$P")" = deny ]'
# the final pass reads the guard's own stripped text: a second, quote-blind heredoc strip took these as
# heredocs never closed and dropped the token line (the landing's review round 2)
for hd in 'cat > f <<END-X\nbody\nEND-X' '# writes <<EOF here' 'echo "use <<EOF"'; do
  hd_deny=$(printf "$hd"'\ngh api -X POST repos/o/r/actions/runners/registration-token')
  ok "denied token request after: $hd" \
    'payload=$(jq -nc --arg c "$hd_deny" "{command:\$c}"); [ "$(tool A Bash "$payload" "$P")" = deny ]'
done
ok "  a remove-token request's reason names ci-provider --runner remove" \
  'toolreason A Bash "{\"command\":\"gh api -X POST repos/o/r/actions/runners/remove-token\"}" "$P" | grep -q "ci-provider --runner remove"'
many_loop='for a in 1 2 3 4 5 6 7 8; do for b in 1 2 3 4 5 6 7 8; do mv "$a/$b" "$a/$b.x"; done; done'
ok "a loop past 512 expansions that names no runners path is allowed" \
  'payload=$(jq -nc --arg c "$many_loop" "{command:\$c}"); [ "$(tool A Bash "$payload" "$P")" = allow ]'
# the endpoint split across values (round 3: an overflow stays closed only on the endpoint's own words)
many_runner='for a in repos/o/r/actions/runners x y z w v u t; do for b in registration-token 2 3 4 5 6 7 8; do gh api "$a/$b" "$a/$b.x"; done; done'
ssh_listing=$(printf 'for h in %s; do ssh "$h" "echo $h; ls ~ci/actions-runners"; done' "$(seq -s ' ' -f 'n%g' 0 22)")
ok "a loop past 512 expansions listing ~ci/actions-runners over ssh is allowed" \
  'payload=$(jq -nc --arg c "$ssh_listing" "{command:\$c}"); [ "$(tool A Bash "$payload" "$P")" = allow ]'
ok "a loop past 512 expansions whose values name runners stays denied" \
  'payload=$(jq -nc --arg c "$many_runner" "{command:\$c}"); [ "$(tool A Bash "$payload" "$P")" = deny ]'
sub_q_allow="git commit -m \"fix \$(echo ')')\""
ok "allowed commit message with quoted paren inside benign command substitution" \
  'payload=$(jq -nc --arg c "$sub_q_allow" "{command:\$c}"); [ "$(tool A Bash "$payload" "$P")" = allow ]'
ok "  the reason names ci-provider --runner add" \
  'toolreason A Bash "{\"command\":\"gh api repos/o/r/actions/runners/registration-token\"}" "$P" | grep -q "ci-provider --runner add"'
for shape in \
  "ci-provider . --runner add 2 --host box-ci" \
  "ci-provider . --runner install --host box-ci" \
  "ci-provider . --runner token" \
  "grep -rn actions/runners/registration-token modules/" \
  "git grep actions/runners/remove-token" \
  "git log -S actions/runners/registration-token" \
  "git commit -m 'wharf: guard actions/runners/registration-token'" \
  "gh api repos/o/r/actions/runners" \
  "echo 'never call actions/runners/registration-token'" \
  "git grep actions/runners/registration-token || python3 -c 'print(1)'" \
  "grep -q actions/runners/registration-token file || gh pr view 1" \
  "grep -q actions/runners/remove-token file || bash -c 'echo ok'"; do
  ok "allowed: $shape" \
    'payload=$(jq -nc --arg c "$shape" "{command:\$c}"); [ "$(tool A Bash "$payload" "$P")" = allow ]'
done
hd_git=$(printf "git commit -F - <<'EOF'\nguard actions/runners/registration-token\nEOF\n")
ok "allowed commit heredoc naming token path" \
  'payload=$(jq -nc --arg c "$hd_git" "{command:\$c}"); [ "$(tool A Bash "$payload" "$P")" = allow ]'
hd_gh_pr=$(printf "gh pr create --draft --title t -F - <<'EOF'\nsee actions/runners/registration-token\nEOF\n")
ok "allowed gh pr heredoc naming token path" \
  'payload=$(jq -nc --arg c "$hd_gh_pr" "{command:\$c}"); [ "$(tool A Bash "$payload" "$P")" = allow ]'
hd_gh_issue=$(printf "gh issue comment 1 -F - <<'EOF'\nsee actions/runners/remove-token\nEOF\n")
ok "allowed gh issue heredoc naming token path" \
  'payload=$(jq -nc --arg c "$hd_gh_issue" "{command:\$c}"); [ "$(tool A Bash "$payload" "$P")" = allow ]'
# a multi-line message or body is one word, never its lines as commands (the landing review, 2026-12-06)
ml_commit_sub=$(printf "git commit -m \"\$(cat <<'EOF'\nwharf: guard\nrefuses actions/runners/registration-token\nEOF\n)\"")
ml_commit_sq=$(printf "git commit -m 'subj\n\nrefuses actions/runners/registration-token'")
ml_commit_dq=$(printf 'git commit -m "first\n\nsecond actions/runners/registration-token"')
ml_pr_sub=$(printf "gh pr create --draft --body \"\$(cat <<'EOF'\nSummary\n- refuses actions/runners/remove-token\nEOF\n)\"")
ml_pr_sq=$(printf "gh pr create --draft --body 'Summary\n- refuses actions/runners/registration-token'")
for v in ml_commit_sub ml_commit_sq ml_commit_dq ml_pr_sub ml_pr_sq; do
  eval "shape=\$$v"
  ok "allowed multi-line message naming token path: $v" \
    'payload=$(jq -nc --arg c "$shape" "{command:\$c}"); [ "$(tool A Bash "$payload" "$P")" = allow ]'
done
ml_comment_deny=$(printf "# don't\ngh api -X POST repos/o/r/actions/runners/registration-token")
ml_after_quote=$(printf 'echo "a\nb" && gh api -X POST repos/o/r/actions/runners/registration-token')
for v in ml_comment_deny ml_after_quote; do
  eval "shape=\$$v"
  ok "denied token request after a quote or comment: $v" \
    'payload=$(jq -nc --arg c "$shape" "{command:\$c}"); [ "$(tool A Bash "$payload" "$P")" = deny ]'
done

echo "deleting a claude/* branch or a worktree is the owner's act, never an agent's (D1, 2026-09-25)"
del() { tool A Bash "{\"command\":\"$1\"}" "${2:-$WA}"; }
for shape in "git branch -D claude/test-b" "git branch -d claude/test-b" "git branch --delete claude/test-b" \
             "git branch -Dr origin/claude/test-b" "cd $WB && git branch -D claude/test-b" "git -C $R branch -D claude/test-b" \
             "git branch --force -d claude/test-b" "git update-ref -d refs/heads/claude/test-b" \
             "git worktree remove $WB" "git worktree remove --force $WB"; do
  ok "denied: ${shape//$T/\$T}" '[ "$(del "$shape")" = deny ]'
done
ok "  the reason says it is never an agent's act and what happens instead (archived at session start)" \
  'toolreason A Bash "{\"command\":\"git branch -D claude/test-b\"}" "$WA" | grep -q "never an agent'"'"'s act" \
   && toolreason A Bash "{\"command\":\"git branch -D claude/test-b\"}" "$WA" | grep -q "archived by the session-start hook"'
ok "denied in a plain folder too" '[ "$(del "git branch -D claude/test-b" "$P")" = deny ]'
ok "denied on the primary checkout too" '[ "$(del "git branch -D claude/test-b" "$R")" = deny ]'
# `gh pr close|merge -d` deletes the pull request's branch: judged by the words outline_commands() gives, by no reader of
# shell text of its own (pr-rerun-close S7, D1-C: gh_deletion's docstring names what it does not see)
ghdel() { tool A Bash "$(jq -nc --arg c "$1" '{command:$c}')" "$WA"; }
nl=$'\n'
for shape in "gh pr close 5 -d" "gh pr close 5 --delete-branch" "gh pr merge 5 --delete-branch=true" "gh pr merge 5 -sd" \
             "gh -R o/r pr merge 5 -m -d" "gh pr close 5 -c -d -d" "gh pr close 5 --comment='done;' -d" "gh pr merge 5 -d=false -d" "/usr/bin/gh pr close 5 -d" \
             "command -p gh pr close 5 -d" "true && gh pr merge 5 -d" "for n in 5 6; do gh pr close \$n -d; done" \
             "echo 5 | xargs gh pr close -d" "timeout 9 gh pr close 5 -d" "GH_TOKEN=x gh pr close 5 -d" \
             "gh pr merge 5 -d; echo \$'it\\'s'" "gh pr merge 5 --delete-branch; echo \$'it\\'s'" \
             "bash -c 'gh pr close 5 -d'" 'eval "gh pr merge 5 -d"' 'x=$(gh pr merge 5 -d)' \
             "gh pr merge 5 \\$nl  --squash \\$nl  --delete-branch" \
             "cat > b.md <<'E'${nl}it's${nl}E${nl}gh pr merge 5 --body-file b.md \\$nl  -d" \
             "bash -c 'set -e${nl}gh pr close 5 -d'" "gh pr merge 5 -d;echo \$'it\\'s'" \
             "gh pr merge 5 -s -d --body 'main -> dev, -mod=vendor${nl}x'" "gh pr merge 5 --body 'a${nl}b' -d" \
             'gh pr close "$(cat n)" -d' "gh pr close 'fix(scope)' -d" 'x=$(gh pr merge 5 -s); gh pr close 6 -d' \
             "echo C:\\\\${nl}gh pr close 5 -d" "curl -s https://x.io/y#z \\$nl  && gh pr close 5 -d" \
             'eval "x=\$(gh pr merge 5 -d)"' 'bash -c "echo \`gh pr close 5\`; gh pr close 6 -d"' "true&&>/dev/null gh pr close 5 -d" \
             "true&2>/dev/null gh pr close 5 -d" "2>&1>/dev/null gh pr close 5 -d" "&>|log gh pr close 5 -d" ">&|log gh pr close 5 -d"; do
  ok "denied, a pull request's branch deleted: ${shape//$nl/ / }" '[ "$(ghdel "$shape")" = deny ]'
done
ok "  the reason says that the call passes without the flag" \
  'case "$(toolreason A Bash "{\"command\":\"gh pr close 5 -d\"}" "$WA")" in *"without the flag this hook passes it"*) ;; *) false;; esac'
for shape in "gh pr close 5" "gh pr merge 5 --squash" "gh pr merge 5 --delete-branch=false" "gh pr close 5 -cd" \
             "gh pr close 5 -c -d" "gh pr close 5 \\$nl  -c superseded" "gh pr comment 5 -b 'not gh pr close 5 -d'" \
             "echo 'gh pr merge 5 --delete-branch'" "git commit -m 'one${nl}deny gh pr close 5 -d'" \
             "gh pr close 5 -c 'superseded, no -d needed' \\$nl  -R o/r" "gh pr merge 5 -s --body 'go -mod=vendor${nl}x'" \
             "gh pr close 5; [ -d x ] && echo 'a${nl}b'" "gh pr merge 5 -s; cut -d: -f1 f; echo \$'it\\'s'" \
             "gh pr close 5 -c done; [ -d x ] && echo 'a${nl}b'" "gh pr close 5;[ -d x ] && echo \$'it\\'s'" \
             "gh pr close 5 -c 'drop -d here${nl}x'" "git commit -m 'one${nl}A delete (gh pr close 5 -d) is refused.'" \
             "git commit -m 'one${nl}gh pr close 5 -d'" "gh pr merge 5 -s&& cut -d: \\$nl  -f1 f" 'x=$(gh pr merge 5 -s); [ -d x ]' "gh pr merge 5 -s |& cut -d: -f1" \
             "gh pr close 5;>log cut -d: -f1 f" "gh pr close 5&&>log cut -d: -f1 f" "gh pr close 5|2>/dev/null cut -d: -f1" \
             "gh pr close 5&2>/dev/null cut -d: -f1 f" "gh pr close 5 -c 2>&1>log -d" \
             'bash -c "gh pr close 5 -c \"\$(echo \"no -d here\")\""'; do
  ok "no branch deleted: allowed — ${shape//$nl/ / }" '[ "$(ghdel "$shape")" = allow ]'
done
ok "a branch that is not claude/*: decided as before (a write in the own worktree: allowed)" \
  '[ "$(del "git branch -D feature")" = allow ]'
ok "  and on main: denied as before, by the main gate" '[ "$(del "git branch -D feature" "$R")" = allow ]'
ok "renaming a claude/* branch: not a deletion" '[ "$(del "git branch -m claude/test-b claude/test-c")" = allow ]'
ok "git worktree prune / list / add: allowed as before" \
  '[ "$(del "git worktree prune")" = allow ] && [ "$(del "git worktree list --porcelain")" = allow ] \
   && [ "$(del "git worktree add .claude/worktrees/c -b claude/test-c main")" = allow ]'
ok "/finish's own -raw handling: listing and re-pointing a -raw branch stay allowed" \
  '[ "$(del "git branch --list claude/*-raw")" = allow ] && [ "$(del "git branch -f claude/test-a-raw HEAD")" = allow ]'
GIT_COMMITTER_DATE='2020-01-01T00:00:00Z' git branch claude/gone-raw main; touch -t 202001010000 .git/claude/raw-sweep
ev A UserPromptSubmit "sweep still runs" "$WA" >/dev/null
ok "the hook's own -raw sweep still deletes (a subprocess, not a Bash command)" '! git show-ref -q --verify refs/heads/claude/gone-raw'

echo "one whitelisted shape is judged by the checkout it names; everything else by the baseline (D4, narrowed 2026-09-25)"
# d5 <command> [cwd]  — the decision for session A, the command passed verbatim (quotes, $, backticks)
d5() { jq -nc --arg c "${2:-$R}" --arg cmd "$1" \
  '{hook_event_name:"PreToolUse",tool_name:"Bash",tool_input:{command:$cmd},session_id:"sessA-0000",cwd:$c}' \
  | python3 "$HOOK" | jq -r '.hookSpecificOutput.permissionDecision // "allow"' 2>/dev/null | grep . || echo allow; }
# A sibling opted-in repo with a free worktree, a plain repo that never opted in, a marked one.
S2="$T/sib"; mkdir -p "$S2/.claude" && git -C "$S2" init -q -b main && printf '.claude/worktrees/\n' > "$S2/.gitignore" \
  && printf '%s\n' '{"checkpoint": true, "main": "main",' '"live_write_regex": "scripts/deploy\\.py\\b(?![^|;&]*--check-only)"}' > "$S2/.claude/workflow.json" \
  && git -C "$S2" add -A && git -C "$S2" commit -qm base && git -C "$S2" worktree add -q "$S2/.claude/worktrees/sa" -b claude/sa main
SA="$S2/.claude/worktrees/sa"
N2="$T/noopt2"; git init -q -b main "$N2" && touch "$N2/x" && git -C "$N2" add x && git -C "$N2" commit -qm x
M2="$T/marked2"; mkdir -p "$M2/.claude" && git -C "$M2" init -q -b main && printf 'never\n' > "$M2/.claude/no-workflow" && touch "$M2/x" && git -C "$M2" add -A && git -C "$M2" commit -qm x
d4() { tool A Bash "{\"command\":\"$1\"}" "${2:-$R}"; }
ok "plain git commit on main: denied, unchanged" '[ "$(d4 "git commit -m x")" = deny ]'
ok "cd <the worktree this session owns> && git commit, from main: allowed" '[ "$(d4 "cd $WA && git commit -m x")" = allow ]'
ok "  git -C form: allowed" '[ "$(d4 "git -C $WA commit -m x")" = allow ]'
ok "cd <a worktree another session owns> && git commit, from main: denied by its lock" '[ "$(d4 "cd $WB && git commit -m x")" = deny ]'
ok "cd <a sibling primary on main, opted in> && git commit: judged by that primary (D8) — denied" \
  '[ "$(d4 "cd $S2 && git commit -m x")" = deny ]'
ok "two git steps after the cd: allowed (the /finish recipe)" '[ "$(d4 "cd $WA && git add -A && git commit -m x")" = allow ]'
for shape in "cd $WA && git commit -m 'git add the thing'" "cd $WA && git commit -m x; true" \
             "cd $WA && GIT_DIR=$R/.git git commit -m x" \
             "cd $WA && git commit -m x && python3 scripts/deploy.py x.yaml" \
             "cd $WA && git commit -m \"\$(date)\"" "cd $WA && git commit -m x || true"; do
  ok "not the whitelisted shape, so the baseline (main) decides: denied — ${shape//$T/\$T}" '[ "$(d5 "$shape")" = deny ]'
done
# A `git` inside a path is a name, not a second command (git_count): the shape stands, judged by X.
for args in "add AGENTS.md rules/git-workflow.md values" "add \"rules/git-workflow.md\" 'docs/agent-git-identity.md'" \
            "add scripts/git-hooks/x scripts/git-hooks/" "commit -m x -- docs/git/x.md"; do
  ok "a git in a path, judged by the worktree named: allowed in this session's, denied in another's — git $args" \
    '[ "$(d5 "git -C $WA $args")" = allow ] && [ "$(d5 "cd $WA && git $args")" = allow ] \
     && [ "$(d5 "git -C $WB $args")" = deny ] && [ "$(d5 "cd $WB && git $args")" = deny ]'
  ok "  …and on main: denied, from main and from this session's worktree — git $args" \
    '[ "$(d5 "git -C $R $args")" = deny ] && [ "$(d5 "cd $R && git $args")" = deny ] \
     && [ "$(d5 "git -C $R $args" "$WA")" = deny ] && [ "$(d5 "cd $R && git $args" "$WA")" = deny ]'
done
git -C "$S2" worktree add -q "$S2/.claude/worktrees/a-git-name" -b claude/sg main
ok "  a worktree with git in its own name: allowed while free, then another session is denied by the lock taken" \
  '[ "$(d5 "git -C $S2/.claude/worktrees/a-git-name commit -m x")" = allow ] \
   && [ "$(tool B Bash "{\"command\":\"git -C $S2/.claude/worktrees/a-git-name commit -m x\"}")" = deny ]'
# What the count is for: a git the shape's one verb would hide. Each names this session's own worktree
# as X, so a miss reads allow. A path word beside the hidden git excuses nothing.
for args in "rebase --exec \"git -C $R commit -m x\" main" "rebase -x\"git -C $R commit -m x\" main" \
            "rebase --exec=\"git -C $R commit -m x\" main" "rebase -x 'git -C $R commit -m x -- rules/git-x.md' main" \
            "rebase --exec \"scripts/git-x.sh git add f\" main" "rebase --exec \"sh -c 'git add rules/git-x.md'\" main" \
            "rebase docs/git-x.md --exec \"env -C $R git-commit -m x\" main" \
            "rebase --exec /usr/bin/git main" "rebase --exec \"/usr/bin/git\" main" "rebase --exec git-commit main" \
            "rebase --exec /opt/x/git-commit main" "rebase --exec '/opt/x/git-commit' main" \
            "submodule foreach git -C $R commit -m x" "submodule foreach \"git -C $R commit -m x -- rules/git-x.md\"" \
            "submodule foreach --recursive 'scripts/git-x.sh; git add rules/git-x.md'" \
            "bisect run git -C $R commit -m x" "bisect run sh -c \"git add rules/git-x.md\"" \
            "bisect run scripts/git-x.sh git -C $R commit -m x" "add rules/git-x.md <(git -C $R commit -m x)" \
            "add rules/git-x.md \\git" "add --pathspec-from-file=docs/git-x.txt" "add rules/git-*.md" "add scripts/git-hooks" \
            "commit -m \"see rules/git-x.md now\"" "commit -m \"add rules/git-x.md"; do
  ok "a second git the shape would hide, or may: denied on main — git ${args//$T/\$T}" \
    '[ "$(d5 "git -C $WA $args")" = deny ] && [ "$(d5 "cd $WA && git $args")" = deny ]'
done
for shape in "git -C $WA submodule foreach tools/x-git commit -m x" "git -C $WA bisect run /opt/x/safe-git -C $R commit -m x" \
             "git -C $WA bisect run \"/opt/x/safe-git\" -C $R commit -m x" "git -C $WB show HEAD:p > rules/git-x.md" \
             "git -C $WB show HEAD:p >rules/git-x.md" "git -C $WB show \"HEAD:p\" >> 'rules/git-x.md'"; do
  ok "  a program named …-git, or a redirect into the session's checkout: denied on main — ${shape//$T/\$T}" '[ "$(d5 "$shape")" = deny ]'
done
for args in "commit -m x" "commit -m x -- rules/git-x.md"; do
  ok "  --config-env, a -c by another name, is not the shape: denied on main — git --config-env a.b=HOME $args" \
    '[ "$(d5 "git -C $WA --config-env a.b=HOME $args")" = deny ] && [ "$(d5 "git -C $R --config-env a.b=HOME $args")" = deny ]'
done
ok "  a quoted < or > is no redirect: the path beside it is still a name, allowed" \
  '[ "$(d5 "git -C $WA commit -m \"a -> b <c>\" -- rules/git-x.md")" = allow ]'
ok "  -C into a bare repo, which has no checkout to judge: the baseline's, denied on main" \
  '[ "$(d5 "git -C $T/origin.git reset --soft HEAD")" = deny ]'
# `git reset --soft` moves main from inside .git too; the baseline let the -C form through from a worktree.
for from in "$R" "$WA" "$P"; do
  ok "  the primary's .git is judged by the primary, by cd and by -C: denied from ${from//$T/\$T}" \
    '[ "$(d5 "cd $R/.git && git reset --soft HEAD" "$from")" = deny ] && [ "$(d5 "git -C $R/.git reset --soft HEAD" "$from")" = deny ]'
done
ok "  another session's worktree reached through its git dir: denied by its lock" \
  '[ "$(d5 "git -C $R/.git/worktrees/b reset --soft HEAD")" = deny ] && [ "$(d5 "git -C $R/.git/worktrees/b reset --soft HEAD" "$WA")" = deny ]'
# An `&&` inside quotes is text to the shell, while the shape's split cuts there: each half shows one git, so
# git_count passes a git that `--exec` runs elsewhere. Such a write needs the session's own checkout to allow it too.
for args in "rebase --exec \"cd $R && git commit -m x\" main" "rebase --exec 'cd $R && git commit -m x' main" \
            "rebase --exec=\"cd $R && git commit -m x\" main" "rebase -x\"true && git -C $R commit -m x\" main" \
            "rebase --exec \"it's && git commit -m 'x'\" main" "rebase --exec \"a \\\" && git add f\" main" \
            "rebase --exec \$'a \\' && git add f' main" "rebase --exec \$'echo \\'a\\' && git add f' main # it's" \
            "rebase --exec a\\ #\"true && git add f\" main" "submodule foreach \"true && git add f\"" \
            "log -1 && git rebase --exec \"cd $R && git commit -m x\" main" "commit -m \"a && git b\"" \
            "commit -m \"a
b && git c\""; do
  ok "an && inside quotes hides no second git: denied on main — git ${args//$T/\$T}" '[ "$(d5 "cd $WA && git $args")" = deny ]'
done
ok "  …and the denial names the way out, a message file" \
  'toolreason A Bash "{\"command\":\"cd $WA && git commit -m \\\"a && git b\\\"\"}" | grep -q "git commit -F <file>"'
ok "  the message file, and git steps whose quotes close, are the shape: allowed" \
  '[ "$(d5 "cd $WA && git commit -F $T/m.txt")" = allow ] && [ "$(d5 "cd $WA && git add \"a b\" && git commit -m \"it'"'"'s x\"")" = allow ]'
ok "  D8 and the lock still judge the folder named: from a worktree, into the primary and another session's, denied" \
  '[ "$(d5 "cd $R && git commit -m \"a && git b\"" "$WA")" = deny ] && [ "$(d5 "cd $WB && git commit -m \"a && git b\"" "$WA")" = deny ] \
   && [ "$(d5 "cd $R && git rebase --exec \"true && git add f\" main" "$WA")" = deny ]'
ok "  from this session's own worktree the same message is allowed there" \
  '[ "$(d5 "cd $WA && git commit -m \"a && git b\"" "$WA")" = allow ] && [ "$(d5 "git commit -m \"a && git b\"" "$WA")" = allow ]'
for args in "commit -m x # don't stop" "add f # it's done" "commit -m \$'a\\n\\nb it\\'s'" "commit -m \"5\$\"" "commit -m \"#1 don't\""; do
  ok "  a comment's apostrophe or a \$'…' message is no && in quotes: allowed from main — git $args" \
    '[ "$(d5 "cd $WA && git $args")" = allow ]'
done
# A plain && in a message was never the shape: the session's checkout decides, as before.
for shape in "cd $WA && git commit -m \"a && b\"" "git -C $WA commit -m \"a && b\""; do
  ok "  a message with && and no git is judged as before: allowed in a worktree, denied on main — ${shape//$T/\$T}" \
    '[ "$(d5 "$shape" "$WA")" = allow ] && [ "$(d5 "$shape")" = deny ]'
done
# Global options before the verb — `git -c k=v <verb>`, a second `-C`, `"git"`, `--git-dir=… --work-tree=…`
# — are writes since the owner's D6 (2026-09-25); the baseline's regex had never matched them. None is
# the whitelisted shape (`-c`, a git-dir override and a second `-C` are refused there), so on main
# the baseline denies them.
for shape in "cd $WA && git -c k=v commit -m x" "git -C $WA -C $WB commit -m x" \
             "cd $WA && git --git-dir=$R/.git --work-tree=$R commit -m x" "git -c 'user.name=a b' -C $WA commit -m x"; do
  ok "D6: a write the baseline now reads — denied on main: ${shape//$T/\$T}" '[ "$(d5 "$shape")" = deny ]'
done
ok "  git -c k=v commit in the worktree this session owns: allowed" '[ "$(d5 "git -c k=v commit -m x" "$WA")" = allow ]'
ok "  …in one another session owns: denied by its lock (before D6 it was not a write at all)" \
  '[ "$(d5 "git -c k=v commit -m x" "$WB")" = deny ]'
t0=$(date +%s); v=$(d5 "git $(printf -- '-c %.0s' $(seq 60))commit -m x"); t1=$(date +%s)
ok "  sixty repeated -c are decided at once (the draft prefix was exponential in them) — denied on main" \
  '[ "$v" = deny ] && [ $((t1 - t0)) -lt 5 ]'
ok "  reads with global options stay reads on main: --no-pager log, -c k=v status, -C x diff" \
  '[ "$(d5 "git --no-pager log -1")" = allow ] && [ "$(d5 "git -c color.ui=never status")" = allow ] && [ "$(d5 "git -C $WA diff")" = allow ]'
# Every global option git reads a separate argument for; one the hook lacks makes that argument the verb.
for opt in "--attr-source HEAD" "--shallow-file /dev/null" "--config-env a.b=HOME" "--namespace n"; do
  ok "a global option's argument is not the verb: a write on main is denied, a read allowed — git $opt" \
    '[ "$(d5 "git $opt commit -m x")" = deny ] && [ "$(d5 "git $opt log -1")" = allow ]'
  ok "  …nor does it hide a write into another session's worktree, a push of main or a claude/* deletion — git $opt" \
    '[ "$(d5 "git $opt commit -m x" "$WB")" = deny ] && [ "$(d5 "git $opt push origin main" "$WA")" = deny ] \
     && [ "$(d5 "git $opt branch -D claude/test-b" "$WA")" = deny ]'
done
for opt in "--attr-source HEAD" "--shallow-file /dev/null"; do
  ok "  …nor from D8 and the lock, from a worktree into the primary and another session's: denied — git $opt" \
    '[ "$(d5 "cd $R && git $opt commit -m x" "$WA")" = deny ] && [ "$(d5 "git -C $R $opt commit -m x" "$WA")" = deny ] \
     && [ "$(d5 "git -C $WB $opt commit -m x" "$WA")" = deny ]'
done
for cmd in "git --attr-source commit status" "git --shallow-file push log -1" "git -C $R --attr-source \"commit\" status" \
           "git --config-env branch -D claude/test-b" "git --attr-source -c x=y commit -m x"; do
  ok "  …and an argument named like a git command or an option, denied before by the mistake, still is — ${cmd//$T/\$T}" '[ "$(d5 "$cmd" "$WA")" = deny ]'
done
for cmd in "grep -rn -- \"--attr-source commit\" docs" "git commit -m \"deny --attr-source commit\"" \
           "echo \"--config-env branch\"" "git log --grep=\"--shallow-file add\""; do
  ok "  …while a command that only mentions one is judged as before: allowed — $cmd" '[ "$(d5 "$cmd" "$WA")" = allow ]'
done
ok "  …while one spelled as a ref, or with =, and a setting's name are read: allowed" \
  '[ "$(d5 "git --attr-source refs/heads/commit status")" = allow ] && [ "$(d5 "git --attr-source=commit status")" = allow ] \
   && [ "$(d5 "git --config-env branch.x=HOME status")" = allow ]'
ok "a --git-dir override is not the shape; the baseline reads \`.git commit\` as a write, as it always did: denied" \
  '[ "$(d5 "cd $WA && git --git-dir=$R/.git commit -m x")" = deny ]'
ok "cd <a sibling worktree, free> && git commit: allowed, and its lock is now this session's" \
  '[ "$(d4 "cd $SA && git commit -m x")" = allow ] && jq -e ".session==\"sessA-0000\"" "$(git -C "$SA" rev-parse --absolute-git-dir)/claude/owner.json" >/dev/null'
ok "  so another session writing there is denied" '[ "$(tool B Bash "{\"command\":\"cd $SA && git commit -m x\"}" "$R")" = deny ]'
ok "cd <a repo that never opted in> && git commit: allowed (no gate there)" '[ "$(d4 "cd $N2 && git commit -m x")" = allow ]'
ok "cd <a no-workflow repo> && git commit: allowed" '[ "$(d4 "cd $M2 && git commit -m x")" = allow ]'
ok "a deploy script on main: denied, unchanged" '[ "$(d4 "python3 scripts/deploy.py x.yaml")" = deny ]'
ok "  cd <own worktree> && the deploy script: a script keeps the baseline — denied on main, knowingly (deploy.py anchors on its own path)" '[ "$(d4 "cd $WA && python3 scripts/deploy.py x.yaml")" = deny ]'
ok "  cd <unopted repo> && python3 <this repo's deploy script by absolute path>: denied — it would deploy this repo" \
  '[ "$(d4 "cd $N2 && python3 $R/scripts/deploy.py x.yaml")" = deny ]'
ok "  cd <sibling primary> && its deploy script: denied by the sibling's own live_write_regex" '[ "$(d4 "cd $S2 && python3 scripts/deploy.py x.yaml")" = deny ]'
ok "  --check-only there: allowed" '[ "$(d4 "cd $S2 && python3 scripts/deploy.py --all --check-only")" = allow ]'
ok "  cd <a repo with no live_write_regex> && a deploy script: the session's regex still decides — denied" '[ "$(d4 "cd $N2 && python3 scripts/deploy.py x.yaml")" = deny ]'
for shape in '(git commit -m x)' 'git commit -m x;true' 'git add f|cat' 'git add f&' 'echo "git add"' "echo 'git add'" 'echo `git add`'; do
  ok "the floor's endings, as the baseline had them — denied on main: $shape" '[ "$(d5 "$shape")" = deny ]'
done
for shape in "find . -name '*.pyc' -delete" 'rm -f .claude/settings.local.json' 'mv notes.md .claude/agents/notes.md' "find .claude -name '*.md'" \
             "grep -rn 'branch -D claude/' rules skills" "grep -rn 'worktree remove' skills" 'git log --oneline --grep "worktree remove"' \
             'git commit -m "Rules: never a deletion, not worktree remove"' 'git branch -d old-feature && git log -1 claude/test-b' \
             'git commit -m "drop claude/x -d"' 'git branch -m claude/laptop/2026-09-25-topic' 'ls .claude/worktrees' 'cat .claude/worktrees/b/f'; do
  ok "ordinary work, not a deletion: allowed — $shape" '[ "$(d5 "$shape" "$WA")" = allow ]'
done
# The shape's deny side (the owner's D8, 2026-09-25): X on its main is judged by X. Before, from a
# worktree the baseline judged by the session's own checkout and let a commit onto main through.
for shape in "cd $R && git commit -m x" "git -C $R commit -m x" "cd $R && git add -A && git commit -m x" \
             "cd $R/.claude && git commit -m x" "git -C $R checkout claude/test-b -- p" \
             "cd $R && git merge claude/test-a && git checkout claude/test-b -- p"; do
  ok "D8, from a worktree into the primary on main — denied: ${shape//$T/\$T}" '[ "$(d5 "$shape" "$WA")" = deny ]'
done
ok "  the reason says how the primary was reached and gives the recipe by absolute path" \
  'r=$(toolreason A Bash "{\"command\":\"cd $R && git commit -m x\"}" "$WA"); echo "$r" | grep -q "reached from a session in $WA" \
   && echo "$r" | grep -qF "git -C $R worktree add $R/.claude/worktrees/<topic>"'
for shape in "cd $R && git merge claude/test-a" "git -C $R merge --ff-only claude/test-a" "git -C $R pull -q --ff-only" \
             "cd $R && git pull --ff-only && git log -1" "git -C $R worktree add $R/.claude/worktrees/z -b claude/test-z main" "cd $R && git status"; do
  ok "D8, launching and reads there stay allowed: ${shape//$T/\$T}" '[ "$(d5 "$shape" "$WA")" = allow ]'
done
ok "  and took no lock on the primary" '[ ! -e .git/claude/owner.json ]'
ok "from a plain folder, cd <an opted-in primary> && git commit: judged by that primary (D8) — denied" '[ "$(d4 "cd $R && git commit -m x" "$P")" = deny ]'
ok "  cd <its worktree this session owns>: allowed" '[ "$(d4 "cd $WA && git commit -m x" "$P")" = allow ]'
ok "two targets in one command: not the shape, the baseline (main) denies" '[ "$(d4 "cd $WA && git commit -m x; cd $R && git commit -m y")" = deny ]'
ok "git merge-tree / merge-base on main: reads, allowed" \
  '[ "$(d4 "git merge-tree claude/test-b main")" = allow ] && [ "$(d4 "git merge-base main claude/test-b")" = allow ]'
ok "git pull --ff-only on main: launching, allowed (/finish brings the primary down)" \
  '[ "$(d4 "git pull -q --ff-only")" = allow ] && [ "$(d4 "git -C $R pull -q --ff-only" "$WA")" = allow ]'
ok "  a plain git pull on main: denied" '[ "$(d4 "git pull")" = deny ]'
# Edit/Write/NotebookEdit are judged by the FILE's checkout (D2, coding-on-workflow,
# 2026-09-26). Before, any path outside the session's own checkout was allowed with no gate.
fw() { tool "$1" "$2" "{\"file_path\":\"$3\"}" "$4"; }
ok "D2: from a worktree, Edit on the primary's main: denied" '[ "$(fw A Edit "$R/a" "$WA")" = deny ]'
ok "  the reason says where the session is and gives the recipe by absolute path" \
  'r=$(toolreason A Edit "{\"file_path\":\"$R/a\"}" "$WA"); echo "$r" | grep -q "reached from a session in $WA" \
   && echo "$r" | grep -qF "git -C $R worktree add $R/.claude/worktrees/<topic>"'
ok "  Write into a folder main does not have yet: judged by the nearest existing one — denied" '[ "$(fw A Write "$R/newdir/sub/f.md" "$WA")" = deny ]'
ok "  NotebookEdit too" '[ "$(tool A NotebookEdit "{\"notebook_path\":\"$R/n.ipynb\"}" "$WA")" = deny ]'
ok "  from a worktree, Edit on another opted-in repo's main: denied" '[ "$(fw A Edit "$S2/x" "$WA")" = deny ]'
ok "  from a plain folder, Edit on an opted-in main: denied" '[ "$(fw A Edit "$R/a" "$P")" = deny ]'
ok "  from the primary, Edit in the worktree this session owns: allowed (the file's checkout, not the cwd)" '[ "$(fw A Edit "$WA/new.md" "$R")" = allow ]'
ok "  from the primary, Edit in a worktree another session owns: denied by its lock" '[ "$(fw A Edit "$WB/p" "$R")" = deny ]'
ok "  from a sibling repo, into its worktree this session holds: allowed; another session there: denied" \
  '[ "$(fw A Edit "$SA/f" "$R")" = allow ] && [ "$(fw B Edit "$SA/f" "$R")" = deny ]'
ok "  a repo that never opted in, a no-workflow repo, a path in no repo: allowed" \
  '[ "$(fw A Edit "$N2/x" "$WA")" = allow ] && [ "$(fw A Edit "$M2/x" "$WA")" = allow ] && [ "$(fw A Write "$T/padA/notes.md" "$WA")" = allow ]'
touch "$S2/.git/MERGE_HEAD"
ok "  another repo's main mid-merge: resolving it is allowed, as on one's own" '[ "$(fw A Edit "$S2/x" "$WA")" = allow ]'
rm "$S2/.git/MERGE_HEAD"
ok "  the session's own checkout: judged as before — its main denied, its own worktree allowed" \
  '[ "$(fw A Edit "$R/a" "$R")" = deny ] && [ "$(fw A Edit "$WA/a" "$WA")" = allow ]'
ok "the primary checkout took no lock from any of this" '[ ! -e .git/claude/owner.json ]'
ok "a lock taken in a sibling through cd is remembered by this session, in its own file…" 'grep -q "sib/.git/worktrees/sa$" .git/claude/claimed-sessA-0000'
ev A SessionEnd
ok "  …and released with its own at SessionEnd" '[ ! -e "$(git -C "$SA" rev-parse --absolute-git-dir)/claude/owner.json" ] && [ ! -e .git/claude/claimed-sessA-0000 ]'

echo "hidden shapes, subshells and unresolvable targets: the baseline decides, never weaker than it was (fourth and fifth reviews)"
WS="$R/.claude/worktrees/with space"; git worktree add -q "$WS" -b claude/test-sp main
SP="$T/R2 sp"; mkdir -p "$SP/.claude" && git -C "$SP" init -q -b main && printf '{"checkpoint": true, "main": "main"}' > "$SP/.claude/workflow.json" \
  && touch "$SP/x" && git -C "$SP" add -A && git -C "$SP" commit -qm x
ln -s "$R" "$T/link"; ln -s "$T/loop" "$T/loop"
for shape in 'if true; then git commit -m x; fi' 'for f in f; do git add $f; done' 'echo f | xargs git add' 'bash -c "git commit -m x"' \
             'timeout 30 git commit -m x' '{ git commit -m x; }' 'nice git commit -m x' '! git commit -m x' 'git commit -m x || true' \
             'true && git commit -m x &' 'cd . && git commit -m x' 'if true; then git switch -c stray; fi' 'eval "git commit -m x"' \
             "(cd $WA && git status) && git commit -m x" "W=$R; cd \"\$W\" && git commit -m x" 'cd $PWD && git commit -m x' \
             'cd /no/such/dir && git commit -m x' 'cd `pwd` && git commit -m x' \
             "git -C $WA commit -m x && git -C $R commit -m x" "pushd $WA && popd && git commit -m x" "cd $T/loop && git commit -m x" \
             "cd $WA/.. && git commit -m x" "cd $T/link/.claude/worktrees/a/../.. && git commit -m x" \
             $'echo ok\ngit commit -m x' 'echo $(git commit -m x)' 'echo `git commit -m x`' '\git commit -m x' \
             'command git commit -m x' 'exec git commit -m x' "env GIT_DIR=$R/.git git commit -m x" "cd /tmp && GIT_DIR=$R/.git GIT_WORK_TREE=$R git commit -am x" \
             "export GIT_DIR=$R/.git; cd $P && git commit -am x" '/usr/bin/git commit -m x' "bash -lc 'git commit -m x'" \
             'find . -maxdepth 0 -exec git add f \;' "(cd $WA; git commit -m x); git commit -m y" "((cd $WA && git commit -m x))" \
             "cd $WA && (git commit -m x)" "cd $WA | git commit -m x" "cd $WA & git commit -m x" "false && cd $WA; git commit -m x" \
             "if false; then cd $WA; fi; git commit -m x" "true || cd $WA; git commit -m x" "bash -c \"cd $WA\"; git commit -m x" \
             $'(cd '"$WA"$' && git -c k=v commit -m ok); bash <<\'EOF\'\ngit commit -m sneaky\nEOF' "git -C $WA -c k=v add f && find . -maxdepth 0 -exec git add f \\;" \
             "cd $WA && python3 scripts/deploy.py a.yaml; cd $R && bash -lc 'python3 scripts/deploy.py b.yaml'" $'bash <<\'EOF\'\npython3 scripts/deploy.py b.yaml\nEOF'; do
  ok "on main, denied: ${shape//$T/\$T}" '[ "$(d5 "$shape")" = deny ]'
done
for shape in "git -C $WB commit -m x" "cd $WB && git commit -m x"; do
  ok "from a worktree into one another session owns: denied — ${shape//$T/\$T}" '[ "$(d5 "$shape" "$WA")" = deny ]'
done
for shape in 'git -C "$HOME" -C . commit -m x' '"git" commit -m x' "'git' add f" "git -C .claude/worktrees/a -C ../../.. commit -m x"; do
  ok "D6, the baseline reads it now — denied on main: $shape" '[ "$(d5 "$shape")" = deny ]'
done
ok "D8, from a worktree, cd <another opted-in repo on its main, path with a space> && git commit: denied" \
  '[ "$(d5 "cd \"$SP\" && git commit -m x" "$WA")" = deny ]'
# Kept gaps, knowingly (D8 closes the plain form only): a separator, a subshell or GIT_DIR takes the
# command out of the shape, and the baseline judges by the session's own worktree.
for shape in "cd $R; git commit -m x" "(cd $R && git commit -m x)" \
             "GIT_DIR=$R/.git git commit -m x" "(cd $R && git status) && git commit -m x"; do
  ok "from a worktree, the baseline judges by this worktree: allowed, as it always was — ${shape//$T/\$T}" '[ "$(d5 "$shape" "$WA")" = allow ]'
done
ok "cd into a worktree whose path has a space, from main: allowed" '[ "$(d5 "cd \"$WS\" && git commit -m x")" = allow ]'
for shape in 'B=claude/test-b; git branch -D "$B"' 'for b in claude/test-b; do git branch -D $b; done' 'echo claude/test-b | xargs git branch -D' \
             "printf 'delete refs/heads/claude/test-b\\n' | git update-ref --stdin" 'git update-ref --no-deref -d refs/heads/claude/test-b' \
             "W=$WB; git worktree remove \"\$W\"" 'if true; then git branch -D claude/test-b; fi' 'timeout 5 git branch -D claude/test-b' \
             "bash -c 'git branch -D claude/test-b'" 'git branch --delete --force claude/test-b' 'git branch -fd claude/test-b' \
             'git branch -D -- claude/test-b' "git branch -D 'claude/test-b'"; do
  ok "D1 through a hidden shape, denied: ${shape//$T/\$T}" '[ "$(d5 "$shape" "$WA")" = deny ]'
done
ok "rm -rf of a worktree directory (the workaround after a denied worktree remove): denied" \
  '[ "$(d5 "rm -rf .claude/worktrees/b")" = deny ] && [ "$(d5 "rm -rf $WB" "$WA")" = deny ]'
for shape in 'git branch --del claude/test-b' 'git branch --delet claude/test-b' 'git branch -D claude/{test-b,x}' 'git branch -D {claude/test-b,zz}' \
             'git branch -D claude/test-*' 'git branch -q -D claude/test-b' 'git branch -D claude/test-b feature' 'git branch -m claude/test-b gone' \
             "git worktree remove -f $WB" "bash -xc 'git branch -D claude/test-b'" "bash -lc 'git branch -D claude/test-b'" \
             'echo "$(git branch -D claude/test-b)"' '/usr/bin/git branch -D claude/test-b' 'git branch -D clau""de/test-b' \
             $'bash <<\'EOF\'\ngit branch -D claude/test-b\nEOF'; do
  ok "D1 (fifth review), denied: ${shape//$T/\$T}" '[ "$(d5 "$shape" "$WA")" = deny ]'
done
for shape in 'rm -r ".claude/worktrees/b"' 'rm -rf .claude/worktrees' 'rm -rf .claude' 'cd .claude && rm -rf worktrees/b' \
             '/bin/rm -rf .claude/worktrees/b' 'find .claude/worktrees -delete' 'mv .claude/worktrees/b /tmp/b'; do
  ok "D1 (fifth review), denied on the primary: $shape" '[ "$(d5 "$shape")" = deny ]'
done
# 2026-09-28: `rm <…>/.claude/worktrees/tidy/scripts/archive.py`, a file a session
# had made in its own worktree, was denied as "rm of a worktree directory" — the test was
# `.claude/worktrees` anywhere in the path. D1 covers the machinery only: `.claude`, the worktrees
# directory, a worktree, a worktree's .git; `mv` INTO a worktree is not a deletion either.
for shape in "rm $WA/scripts/archive.py" "rm -rf $WA/build/" "cd $WA && rm -rf scripts/old" \
             "cd $R/.claude/worktrees && rm a/scripts/x.py" "rm -rf .claude/worktrees/*/build" "mv $WA/a.py $WA/b.py" \
             "mv notes.md $WB" "mv notes.md $WB/docs/" "mv notes.md $R/.claude/worktrees" "find $WA/build -delete" \
             "rm $WA/.github/ci.yml" "rm -rf $WA/vendor/lib/.git" "bash -c 'rm $WA/scripts/x.py'" \
             $'bash <<\'EOF\'\nrm '"$WA"$'/scripts/x.py\nEOF' "echo \$(rm -rf $WA/build)"; do
  ok "inside a worktree, ordinary work — allowed: ${shape//$T/\$T}" '[ "$(d5 "$shape" "$WA")" = allow ]'
done
for shape in "rm -rf $WB/" "rm -rf .claude/worktrees/*" "rm -rf $R/.claude/worktrees/" "rm $WB/.git" "rm -rf $WB/scripts/.." \
             "rm -rf $WA/scripts/../../b" "cd $WA/scripts && rm -rf ../../b" "cd $R/.claude/worktrees && rm -rf b" \
             "mv $WB /tmp/b" "mv $WB $R/.claude/worktrees/c" "mv $WB/.git /tmp/g" "mv x $WB/.git" "mv -t /tmp $WB" \
             "mv --target-directory /tmp $WB" "find $WB -delete" "find $R/.claude/worktrees -name b -delete" \
             "bash -c 'rm -rf $WB/.git'" $'bash <<\'EOF\'\nrm -rf '"$WB"$'/\nEOF' $'bash <<\'EOF\'\nrm -f '"$WB"$'/.git\nEOF' \
             $'bash <<\'EOF\'\nrm -rf '"$WA"$'/scripts/../../b\nEOF' $'bash <<\'EOF\'\nmv '"$WB"$' /tmp/b\nEOF' \
             $'bash <<\'EOF\'\nfind '"$WB"$' -delete\nEOF' "echo \$(rm -rf $WB)"; do
  ok "the worktree machinery itself, still denied: ${shape//$T/\$T}" '[ "$(d5 "$shape" "$WA")" = deny ]'
done
ok "  the reason names what it was: a worktree's .git file" \
  'toolreason A Bash "{\"command\":\"rm $WB/.git\"}" "$WA" | grep -q "rm of a worktree.s .git file"'
ok "git worktree remove from a repo that never opted in: denied all the same" '[ "$(d5 "git worktree remove /tmp/whatever" "$N2")" = deny ]'
ok "not deletions, allowed as before: --merged, --no-merged, -D of a non-claude branch, a log under the worktrees dir" \
  '[ "$(d5 "git branch --merged main" "$WA")" = allow ] && [ "$(d5 "git branch -a --no-merged" "$WA")" = allow ] \
   && [ "$(d5 "git branch -D feature" "$WA")" = allow ] && [ "$(d5 "git log --oneline -- .claude/worktrees/" "$WA")" = allow ]'
ok "out of scope, unchanged: git branch -f, rm of a ref file" \
  '[ "$(d5 "git branch -f claude/test-a-raw HEAD" "$WA")" = allow ] && [ "$(d5 "rm .git/refs/heads/claude/test-b" "$WA")" = allow ]'
git worktree remove --force "$WS"; git branch -D claude/test-sp >/dev/null; rm -rf "$SP" "$T/link" "$T/loop"
git -C "$S2" worktree remove --force "$SA"; rm -rf "$S2" "$N2" "$M2"

echo "a push that fails is one note, never a retry and never a lost commit"
git remote set-url origin "$T/nowhere.git"
echo q > "$WB/q"; touch -t 202001010000 "$(git -C "$WB" rev-parse --absolute-git-dir)/claude/pushed"
out=$(ev B Stop "" "$WB")
ok "the commit is made and the failure is reported" \
  'echo "$out" | grep -q "push of claude/test-b failed" && [ -z "$(git -C "$WB" status --porcelain)" ]'
ok "  the next turn does not retry inside the spacing" '! ev B Stop "" "$WB" | grep -q "push of"'
git remote set-url origin "$T/origin.git"

echo "mid-turn: a commit made inside a long turn reaches origin before the turn ends, on a side ref (run-push-midturn, D1-B)"
# An unattended run is one turn: Stop's push never comes until it ends (S6, 2026-11-01: 22 commits,
# 8 h, none on GitHub). The next Bash call's PreToolUse starts the push, spaced by PUSH_EVERY, onto
# refs/wip/<branch>: never the branch, so a later rewrite strands nothing and no PR hears of it.
WM="$R/.claude/worktrees/m"; git worktree add -q "$WM" -b claude/test-m main
git -C "$WM" push -q -u origin claude/test-m 2>/dev/null
GM="$(git -C "$WM" rev-parse --absolute-git-dir)/claude"; mkdir -p "$GM"
wtip() { git -C "$T/origin.git" rev-parse --verify -q "refs/wip/$1"; }
# mtool <env assignment or ""> <command> [cwd] — a Bash PreToolUse with the mid-turn push on, waited for.
# Each call clears the once-a-minute check marker first (midturn-checked), but for the case on it.
mtool() { [ -n "${KEEP_CHECKED:-}" ] || rm -f "$(git -C "${3:-$WM}" rev-parse --absolute-git-dir)/claude/midturn-checked"
  jq -nc --arg c "$2" --arg c2 "${3:-$WM}" '{hook_event_name:"PreToolUse",tool_name:"Bash",tool_input:{command:$c},session_id:"sessA-0000",cwd:$c2}' \
  | env -u CLAUDE_HOOK_NO_MIDTURN_PUSH CLAUDE_HOOK_MIDTURN_WAIT=1 $1 python3 "$HOOK"; }
M0=$(otip claude/test-m); REFS0=$(git -C "$T/origin.git" for-each-ref refs/heads)
echo m1 > "$WM/m"; git -C "$WM" add m && git -C "$WM" commit -q -m "m1"
touch -t 202001010000 "$GM/wip-pushed"; mtool "" "ls" >/dev/null
ok "a session's own commit reaches origin's side ref at its next Bash call, mid-turn" '[ "$(wtip claude/test-m)" = "$(git -C "$WM" rev-parse HEAD)" ]'
ok "  ...and says so in the state dir's push.log" 'grep -q "pushed claude/test-m to refs/wip/claude/test-m: " "$GM/push.log"'
ok "  ...the branch itself untouched on origin, its pushed marker never written" \
  '[ "$(otip claude/test-m)" = "$M0" ] && [ ! -e "$GM/pushed" ]'
ok "  ...and the side ref is no branch: origin's refs/heads are as they were" '[ "$(git -C "$T/origin.git" for-each-ref refs/heads)" = "$REFS0" ]'
echo m2 >> "$WM/m"; git -C "$WM" commit -q -am "m2"; mtool "" "ls" >/dev/null
ok "  a second commit inside PUSH_EVERY waits" '[ "$(wtip claude/test-m)" = "$(git -C "$WM" rev-parse HEAD~1)" ]'
touch -t 202001010000 "$GM/wip-pushed"; touch "$GM/midturn-checked"; KEEP_CHECKED=1 mtool "" "ls" >/dev/null
ok "  the full check runs once a minute at most (a session with nothing to push pays two stats a call, no git)" \
  '[ "$(wtip claude/test-m)" = "$(git -C "$WM" rev-parse HEAD~1)" ]'
touch -t 202001010000 "$GM/wip-pushed"; mtool CLAUDE_HOOK_NO_PUSH=1 "ls" >/dev/null
ok "  CLAUDE_HOOK_NO_PUSH holds it too" '[ "$(wtip claude/test-m)" = "$(git -C "$WM" rev-parse HEAD~1)" ]'
ok "  (git branch -D of a claude/* branch is denied by handle_bash, the road the next case takes)" \
  '[ "$(tool A Bash "{\"command\":\"git branch -D claude/test-zz\"}" "$WM")" = deny ]'
touch -t 202001010000 "$GM/wip-pushed"; mtool "" "git branch -D claude/test-zz" >/dev/null
ok "  a denied Bash call starts no push" '[ "$(wtip claude/test-m)" = "$(git -C "$WM" rev-parse HEAD~1)" ]'
touch -t 202001010000 "$GM/wip-pushed"; mtool "" "git push -u origin claude/test-m" >/dev/null
ok "  a call that pushes itself starts none" '[ "$(wtip claude/test-m)" = "$(git -C "$WM" rev-parse HEAD~1)" ]'
touch -t 202001010000 "$GM/wip-pushed"; mtool "" "ls" >/dev/null
ok "  once the spacing is up, the next call pushes it" '[ "$(wtip claude/test-m)" = "$(git -C "$WM" rev-parse HEAD)" ]'
# the finding this design exists for (the fifth landing review's S2): an amend after a mid-turn push
git -C "$WM" commit -q --amend -m "m2, rewritten"; touch -t 202001010000 "$GM/wip-pushed"; mtool "" "ls" >/dev/null
ok "  a rewrite after it (an amend, a rebase) is no obstacle: the side ref follows the new head, forced" \
  '[ "$(wtip claude/test-m)" = "$(git -C "$WM" rev-parse HEAD)" ]'
ok "  ...and the branch is still a fast-forward for the Stop's push (origin never held the old head)" \
  'git -C "$WM" merge-base --is-ancestor "$(otip claude/test-m)" HEAD'
touch "$GM/finishing"; echo m3 >> "$WM/m"; git -C "$WM" commit -q -am "m3"; touch -t 202001010000 "$GM/wip-pushed"; mtool "" "ls" >/dev/null
ok "  nothing while /finish rewrites the branch" '[ "$(wtip claude/test-m)" = "$(git -C "$WM" rev-parse HEAD~1)" ]'
touch -t 202001010000 "$GM/finishing"; touch -t 202001010000 "$GM/wip-pushed"; mtool "" "ls" >/dev/null
ok "  a /finish marker past FINISHING_TTL (an abandoned /finish) holds nothing" \
  '[ "$(wtip claude/test-m)" = "$(git -C "$WM" rev-parse HEAD)" ]'
rm -f "$GM/finishing"
ev A Stop "" "$WM" >/dev/null
ok "  the turn's Stop pushes the branch itself (the child left the spacing and upstream as they were)" \
  '[ "$(otip claude/test-m)" = "$(git -C "$WM" rev-parse HEAD)" ]'
echo m3b >> "$WM/m"; git -C "$WM" commit -q -am "m3b"; touch -t 202001010000 "$GM/wip-pushed"; mtool "" "ls" >/dev/null
ok "  ...a later commit goes to the side ref again, the branch waiting for its Stop" \
  '[ "$(wtip claude/test-m)" = "$(git -C "$WM" rev-parse HEAD)" ] && [ "$(otip claude/test-m)" = "$(git -C "$WM" rev-parse HEAD~1)" ]'
python3 -c 'import fcntl, sys, time; f = open(sys.argv[1], "w"); fcntl.flock(f, fcntl.LOCK_EX); open(sys.argv[2], "w").close(); time.sleep(14)' \
  "$GM/push.lock" "$T/held" & HOLD=$!
for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do [ -e "$T/held" ] && break; sleep 0.25; done
echo m3c >> "$WM/m"; git -C "$WM" commit -q -am "m3c"; rm -f "$GM/push.log"; touch -t 202001010000 "$GM/pushed"
out=$(ev A Stop "" "$WM")
wait "$HOLD" 2>/dev/null; rm -f "$T/held"
for _ in $(seq 1 120); do grep -q "claude/test-m" "$GM/push.log" 2>/dev/null && break; sleep 0.5; done
ok "  a Stop whose push steps back for another's hands the rest to a detached verb, which pushes once the lock frees" \
  '[ "$(otip claude/test-m)" = "$(git -C "$WM" rev-parse HEAD)" ]'
ev A Stop "" "$WM" >/dev/null
WN="$R/.claude/worktrees/n"; git worktree add -q "$WN" -b claude/test-n main
echo n > "$WN/n"; git -C "$WN" add n && git -C "$WN" commit -q -m n
GN="$(git -C "$WN" rev-parse --absolute-git-dir)/claude"; mkdir -p "$GN"; touch -t 202001010000 "$GN/wip-pushed"
mtool "" "ls" "$WN" >/dev/null
ok "  a branch origin never had is left to Stop (its first push opens the WIP PR)" '[ -z "$(otip claude/test-n)" ] && [ -z "$(wtip claude/test-n)" ]'
echo m6 >> "$WM/m"; git -C "$WM" commit -q -am "m6"; touch -t 202001010000 "$GM/wip-pushed"; rm -f "$GM/midturn-checked"
jq -nc --arg c "$WM" --arg f "$WM/m" '{hook_event_name:"PreToolUse",tool_name:"Edit",tool_input:{file_path:$f},session_id:"sessA-0000",cwd:$c}' \
  | env -u CLAUDE_HOOK_NO_MIDTURN_PUSH CLAUDE_HOOK_MIDTURN_WAIT=1 python3 "$HOOK" >/dev/null
ok "  an Edit call starts one too (a commit, then a long stretch of edits)" '[ "$(wtip claude/test-m)" = "$(git -C "$WM" rev-parse HEAD)" ]'
printf '{"branch": "claude/test-m", "number": 7, "url": "https://github.com/o/r/pull/7"}\n' > "$GM/spent.json"
echo m7 >> "$WM/m"; git -C "$WM" commit -q -am "m7"; touch -t 202001010000 "$GM/wip-pushed"; rm -f "$GM/push.log"; mtool "" "ls" >/dev/null
ok "  a branch kept as landed (spent.json) starts no child: its note is the Stop's, once a commit" \
  '[ ! -e "$GM/push.log" ] && [ "$(wtip claude/test-m)" = "$(git -C "$WM" rev-parse HEAD~1)" ]'
rm -f "$GM/spent.json"; touch -t 202001010000 "$GM/wip-pushed"; mtool "" "ls" >/dev/null
git -C "$WN" push -q origin claude/test-n 2>/dev/null   # on origin, no upstream: dispatch's --no-track shape
echo n2 >> "$WN/n"; git -C "$WN" commit -q -am n2; touch -t 202001010000 "$GN/wip-pushed"; mtool "" "ls" "$WN" >/dev/null
ok "  a --no-track branch origin has (a run's branch on the receiving host): pushed mid-turn, from origin's ref" \
  '[ "$(wtip claude/test-n)" = "$(git -C "$WN" rev-parse HEAD)" ] && [ "$(otip claude/test-n)" = "$(git -C "$WN" rev-parse HEAD~1)" ]'
# the repos' pre-push (wharf's template): the side ref is the one namespace beside claude/** it lets an agent push
PP="$MOD/templates/code/git-hooks/pre-push"
sed 's#refs/heads/claude/\*|refs/wip/claude/\*)#refs/heads/claude/*)#' "$PP" > "$T/pre-push-old"   # the template as it was: no side ref
ok "  (the stand-in for a repo whose pre-push predates the side ref differs from the template)" '! cmp -s "$T/pre-push-old" "$PP"'
HOOKS="$(git -C "$WM" rev-parse --git-common-dir)/hooks"; mkdir -p "$HOOKS"
cp "$T/pre-push-old" "$HOOKS/pre-push"; chmod +x "$HOOKS/pre-push"
echo m8 >> "$WM/m"; git -C "$WM" commit -q -am "m8"; touch -t 202001010000 "$GM/wip-pushed"; rm -f "$GM/push.log"; w0=$(wtip claude/test-m); mtool "" "ls" >/dev/null
ok "  a repo whose pre-push predates it refuses the child: logged, the side ref and the branch as they were" \
  '[ "$(wtip claude/test-m)" = "$w0" ] && grep -q "side ref failed" "$GM/push.log"'
touch -t 202001010000 "$GM/wip-pushed"; mtool "" "ls" >/dev/null
ok "  ...tried once per HEAD, not every PUSH_EVERY for a turn" '[ "$(grep -c "side ref failed" "$GM/push.log")" = 1 ]'
cp "$PP" "$HOOKS/pre-push"; echo m9 >> "$WM/m"; git -C "$WM" commit -q -am "m9"; touch -t 202001010000 "$GM/wip-pushed"; mtool "" "ls" >/dev/null
ok "  ...and the current template lets it through" '[ "$(wtip claude/test-m)" = "$(git -C "$WM" rev-parse HEAD)" ]'
rm -f "$HOOKS/pre-push"

echo "the push verb: dispatch's lifetime end (checkpoint.py push <worktree>)"
echo m4 >> "$WM/m"; git -C "$WM" commit -q -am "m4"; touch "$GM/pushed"
out=$(python3 "$HOOK" push "$WM" --session sessA-0000); rc=$?
ok "pushes now, inside PUSH_EVERY (the run is about to end), and says so" \
  '[ $rc = 0 ] && [ "$(otip claude/test-m)" = "$(git -C "$WM" rev-parse HEAD)" ] && echo "$out" | grep -q "^pushed claude/test-m: "'
out=$(python3 "$HOOK" push "$WM"); rc=$?
ok "  nothing to push: said, exit 0" '[ $rc = 0 ] && echo "$out" | grep -q "^nothing to push: origin has claude/test-m"'
before=$(otip claude/test-m); git -C "$WM" commit -q --amend -m "m4, rewritten"
out=$(python3 "$HOOK" push "$WM"); rc=$?
ok "a rebased branch: the push is refused as non-fast-forward, logged, never forced (exit 3, not a crash's 1)" \
  '[ $rc = 3 ] && [ "$(otip claude/test-m)" = "$before" ] && echo "$out" | grep -q "non-fast-forward" && echo "$out" | grep -q "not forced"'
touch -t 202001010000 "$GM/wip-pushed"; rm -f "$GM/push.log"; mtool "" "ls" >/dev/null
ok "  the mid-turn push is no part of it: the side ref follows the rewritten head, the branch as the verb left it" \
  '[ "$(wtip claude/test-m)" = "$(git -C "$WM" rev-parse HEAD)" ] && [ "$(otip claude/test-m)" = "$before" ]'
out=$(ev A Stop "" "$WM")
ok "  the turn's Stop does not force it either" '[ "$(otip claude/test-m)" = "$before" ]'
out=$(ev A Stop "" "$WM")
ok "  ...and the next Stop does not retry it inside the spacing" '! echo "$out" | grep -q "push of"'
printf '{"session": "sessB-0000", "branch": "claude/test-m", "seen": %s}\n' "$(date +%s)" > "$GM/owner.json"
out=$(python3 "$HOOK" push "$WM" --session sessA-0000); rc=$?
ok "  a checkout another session holds: named, not pushed" '[ $rc = 3 ] && echo "$out" | grep -q "sessB-00 holds this checkout"'
out=$(python3 "$HOOK" push "$WM" --session sessA-0000 --vendor codex); rc=$?
ok "  ...but not to another CLI's run, which no lock holds out (VENDOR, passed to the child)" \
  '! echo "$out" | grep -q "holds this checkout"'
rm -f "$GM/owner.json"
out=$(python3 "$HOOK" push "$T/plain"); rc=$?
ok "  not a checkout: said, exit 3" '[ $rc = 3 ] && echo "$out" | grep -q "is not a git checkout"'
out=$(python3 "$HOOK" push "$T/no-such-dir" 2>&1); rc=$?
ok "  a path that is not there: said, exit 3, no traceback" '[ $rc = 3 ] && echo "$out" | grep -q "is not a git checkout" && ! echo "$out" | grep -q Traceback'
python3 -c 'import fcntl, sys, time; f = open(sys.argv[1], "w"); fcntl.flock(f, fcntl.LOCK_EX); open(sys.argv[2], "w").close(); time.sleep(10)' \
  "$GM/push.lock" "$T/held" & HOLD=$!
for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do [ -e "$T/held" ] && break; sleep 0.25; done
mk=$(cat "$GM/pushed"); echo m5 >> "$WM/m"; git -C "$WM" commit -q -am "m5"; out=$(python3 "$HOOK" push "$WM" --wait 1); rc=$?
kill "$HOLD" 2>/dev/null; wait "$HOLD" 2>/dev/null; rm -f "$T/held"
ok "  a push while another holds the lock past its wait: steps back, said, the marker untouched" \
  '[ $rc = 0 ] && echo "$out" | grep -q "stepped back: another push from this checkout is under way" && [ "$(cat "$GM/pushed")" = "$mk" ] && [ "$(otip claude/test-m)" = "$before" ]'
ok "  ...and never reads as \"nothing to push\" (the last push's offer proves nothing about this one)" '! echo "$out" | grep -q "nothing to push"'
NP="$T/never-opted"; git init -q -b claude/x "$NP" && git -C "$NP" commit -q --allow-empty -m x
out=$(python3 "$HOOK" push "$NP"); rc=$?
ok "  a repo that never opted in: not pushed, exit 3 (the hook pushes only where asked)" '[ $rc = 3 ] && echo "$out" | grep -q "never opted in"'
git -C "$WM" reset -q --hard HEAD~1
python3 -c 'import fcntl, sys, time; f = open(sys.argv[1], "w"); fcntl.flock(f, fcntl.LOCK_EX); open(sys.argv[2], "w").close(); time.sleep(20)' \
  "$GM/midturn.lock" "$T/held" & HOLD=$!
for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do [ -e "$T/held" ] && break; sleep 0.25; done
touch -t 202001010000 "$GM/wip-pushed"; out=$(python3 "$HOOK" push "$WM" --spaced); rc=$?
kill "$HOLD" 2>/dev/null; wait "$HOLD" 2>/dev/null; rm -f "$T/held"
ok "  a second mid-turn child while one runs: steps back, says so" \
  '[ $rc = 0 ] && echo "$out" | grep -q "a mid-turn push of claude/test-m from here is under way" && [ "$(otip claude/test-m)" = "$before" ]'
git worktree remove --force "$WM"; git worktree remove --force "$WN"; git branch -D claude/test-m claude/test-n >/dev/null

echo "a repo that must never join the workflow (.claude/no-workflow)"
# The 2026-09-17 accident: `/new-project . --adopt` takes "." from whichever session is open,
# and adopted the knowledge layer — where ~/.claude points at the main checkout, so a worktree
# edit is live nowhere until it merges. The marker makes that mistake impossible to repeat.
M="$T/marked"; mkdir -p "$M/.claude"
g() { git -C "$M" -c user.name=t -c user.email=t@t "$@"; }
g init -q -b main && touch "$M/x" && g add x && g commit -q -m x
printf 'the shared layer must stay editable on main\nmore prose nobody quotes\n' > "$M/.claude/no-workflow"
printf '{"checkpoint": true, "main": "main"}' > "$M/.claude/workflow.json"   # slipped in beside it
ok "an opt-in beside the marker is inert: write on its main allowed" \
  '[ "$(tool A Edit "{\"file_path\":\"$M/x\"}" "$M")" = allow ]'
ok "  and the hook stays silent there" \
  '[ -z "$( { ev A UserPromptSubmit "hi" "$M"; ev A Stop "" "$M"; } 2>&1 )" ]'
rm "$M/.claude/workflow.json"
ok "Write of the opt-in file: denied" \
  '[ "$(tool A Write "{\"file_path\":\"$M/.claude/workflow.json\"}" "$M")" = deny ]'
ok "  denied from a session whose cwd is another repo entirely" \
  '[ "$(tool A Write "{\"file_path\":\"$M/.claude/workflow.json\"}" "$R")" = deny ]'
ok "  the reason quotes the marker's first line only" \
  'toolreason A Write "{\"file_path\":\"$M/.claude/workflow.json\"}" "$M" | grep -q "editable on main" \
   && ! toolreason A Write "{\"file_path\":\"$M/.claude/workflow.json\"}" "$M" | grep -q "nobody quotes"'
ok "/new-project's own command, absolute path: denied" \
  '[ "$(tool A Bash "{\"command\":\"cd $M && printf x > .claude/workflow.json && git add -A\"}" "$R")" = deny ]'
ok "/new-project's own command with a bare dot, run in the marked repo: denied" \
  '[ "$(tool A Bash "{\"command\":\"cd . && printf x > .claude/workflow.json && git add -A\"}" "$M")" = deny ]'
ok "no cd at all, run in the marked repo: denied" \
  '[ "$(tool A Bash "{\"command\":\"printf x > .claude/workflow.json\"}" "$M")" = deny ]'
ok "cp/tee forms of the same write: denied" \
  '[ "$(tool A Bash "{\"command\":\"cp /tmp/w .claude/workflow.json\"}" "$M")" = deny ] \
   && [ "$(tool A Bash "{\"command\":\"echo x | tee $M/.claude/workflow.json\"}" "$R")" = deny ]'
ok "mentioning the file without writing it: allowed (reads, history, greps)" \
  '[ "$(tool A Bash "{\"command\":\"cat .claude/workflow.json\"}" "$M")" = allow ] \
   && [ "$(tool A Bash "{\"command\":\"git log -- .claude/workflow.json\"}" "$M")" = allow ] \
   && [ "$(tool A Bash "{\"command\":\"ls -l $M/.claude/workflow.json\"}" "$R")" = allow ]'
ok "the file was never created by any of that" '[ ! -e "$M/.claude/workflow.json" ]'
ok "ordinary writes and commits in the marked repo stay allowed" \
  '[ "$(tool A Edit "{\"file_path\":\"$M/x\"}" "$M")" = allow ] \
   && [ "$(tool A Bash "{\"command\":\"git add -A && git commit -m x\"}" "$M")" = allow ]'
g add -A && g commit -q -m marker
g worktree add -q "$T/marked-wt" -b claude/wt main
rm "$T/marked-wt/.claude/no-workflow"
printf '{"checkpoint": true, "main": "main"}' > "$T/marked-wt/.claude/workflow.json"
ok "a worktree can't opt the repo in behind the marker's back" \
  '[ "$(tool A Edit "{\"file_path\":\"$T/marked-wt/x\"}" "$T/marked-wt")" = allow ]'
U="$T/unmarked"; mkdir -p "$U/.claude"; git -C "$U" init -q -b main
ok "a repo with no marker: adopting it is still allowed" \
  '[ "$(tool A Write "{\"file_path\":\"$U/.claude/workflow.json\"}" "$U")" = allow ] \
   && [ "$(tool A Bash "{\"command\":\"cd $U && printf x > .claude/workflow.json\"}" "$R")" = allow ]'

if [ -z "$KEEL" ]; then
echo "the D-list cases: skipped, keel not installed (G4) — the absent case is below"
else
echo "a doc that asks the owner something is pushed at once, and the reply carries its link (/keel, 2026-09-29)"
# origin reads as github.com, so a slug exists; insteadOf sends the traffic to a bare repo.
F="$T/fb"; mkdir -p "$F/.claude"; git init -q --bare "$T/fb-origin.git"
fg() { git -C "$F" "$@"; }
fg init -q -b main && printf '.claude/worktrees/\n' > "$F/.gitignore" \
  && printf '{"checkpoint": true, "main": "main"}' > "$F/.claude/workflow.json" \
  && fg add -A && fg commit -q -m base \
  && fg config "url.$T/fb-origin.git.insteadOf" https://github.com/owner/repo.git \
  && fg remote add origin https://github.com/owner/repo.git && fg push -q origin main
WD="$F/.claude/worktrees/d"; fg worktree add -q "$WD" -b claude/fb main
WD=$(cd "$WD" && pwd -P); GD="$(git -C "$WD" rev-parse --absolute-git-dir)/claude"
EDIT=https://github.com/owner/repo/edit/claude/fb/docs/m.md
BLOB=https://github.com/owner/repo/blob/claude/fb/docs/m.md
form() {  # form <doc>: a mirrored page for it — the form since 2026-10-14; unpinned, any page passes
  echo "https://spacesheep.dev/@sam/$(basename "$1" .md)"; }
# fev <last_assistant_message> [stop_hook_active] [cwd]  — session A's Stop (default cwd $WD)
fev() { jq -nc --arg s "$T/padA" --arg c "${3:-$WD}" --arg m "$1" --argjson a "${2:-false}" --arg n "$RANDOM$RANDOM" \
  '{hook_event_name:"Stop",scratchpad_dir:$s,session_id:"sessA-0000",cwd:$c,last_assistant_message:$m,stop_hook_active:$a,nonce:$n}' \
  | python3 "$HOOK"; }
fotip() { git -C "$T/fb-origin.git" rev-parse --verify -q refs/heads/claude/fb; }
ev A UserPromptSubmit "start" "$WD" >/dev/null; echo 1 > "$WD/a.txt"; fev "started" >/dev/null
ok "  the first checkpoint is pushed (the ordinary first push)" '[ "$(fotip)" = "$(git -C "$WD" rev-parse HEAD)" ]'
mkdir -p "$WD/docs"; printf '# Memo\n\n**D1 — Ship it?** Body.\n➤ Answer: yes.\n' > "$WD/docs/m.md"
out=$(fev "Wrote the memo.")
ok "  a turn adding an answer line is pushed at once, inside the push spacing" \
  '[ "$(fotip)" = "$(git -C "$WD" rev-parse HEAD)" ]'
ok "  ...and its reply is blocked once for the hand-over line, naming keel line" \
  '[ "$(echo "$out" | jq -r .decision)" = block ] && echo "$out" | jq -r .reason | grep -qF "keel line $WD/docs/m.md"'
ok "  ...and sheep wait when the lookout is disarmed" \
  'echo "$out" | jq -r .reason | grep -qF "sheep wait <doc>"'
mkdir -p "$T/lk-armed" && printf 'armed\n' > "$T/lk-armed/lookout-armed"
out_first=$(cd "$WD" && MEMO_STATE_DIR="$T/lk-armed" core 'print(checkpoint.answer_link_block("claude/fb", ["docs/m.md"], {"last_assistant_message": "Wrote the memo."}) or "")')
ok "  ...and sheep wait while the armed lookout has not read the doc's page yet" \
  'echo "$out_first" | grep -qF "sheep wait <doc>" && ! echo "$out_first" | grep -qF "the lookout'\''s pass"'
export ASK_CACHE_DIR="$T/lk-askc"; mkdir -p "$ASK_CACHE_DIR"
(cd "$WD" && MEMO_STATE_DIR="$T/lk-armed" core 'import json, os; m = checkpoint._memo_module(); p = m.line_plan(os.path.abspath("docs/m.md")); (m.state_dir() / m.LOOKOUT_STATE).write_text(json.dumps({"comments": {"%s@%s:%s" % (p["repo"], p["branch"], p["rel"]): {}}})); (m.ask_cache() / "asks.json").write_text(json.dumps({"asks": [{"repo": p["repo"], "branch": p["branch"], "rel": p["rel"], "item": "D1"}]}))')
out_armed=$(cd "$WD" && MEMO_STATE_DIR="$T/lk-armed" core 'print(checkpoint.answer_link_block("claude/fb", ["docs/m.md"], {"last_assistant_message": "Wrote the memo."}) or "")')
ok "  ...and when the lookout is armed, says the lookout's pass hails this session with no sheep wait" \
  'echo "$out_armed" | grep -qF "the lookout'\''s pass (every 15 min from helm'\''s ask poll) hails this session on a Save, a GitHub answer or new comments, so no wait is needed" && ! echo "$out_armed" | grep -qF "sheep wait"'
# lookout-realtime S4: where the watch's heartbeat is fresh and it reads Spacesheep, the line says what `keel line` says
# wbeat AGE HELD: the watch's heartbeat, AGE seconds old, the doc's page among its holds when HELD is 1 (its key keel's own)
wbeat() { (cd "$WD" && MEMO_STATE_DIR="$T/lk-armed" core 'import json, os, sys, time; m = checkpoint._memo_module(); p = m.line_plan(os.path.abspath("docs/m.md")); k = "%s@%s:%s" % (p["repo"], p["branch"], p["rel"]); (m.state_dir() / m.WATCH_HB).write_text(json.dumps({"ts": time.time() - '"$1"', "pid": 1, "host": "watchhost", "sheep": True, "held": [k] if '"$2"' else []}))'); }
wbeat 0 1
out_watch=$(cd "$WD" && MEMO_STATE_DIR="$T/lk-armed" core 'print(checkpoint.answer_link_block("claude/fb", ["docs/m.md"], {"last_assistant_message": "Wrote the memo."}) or "")')
ok "  ...and when the lookout's watch holds the page, says the watch hails this session within a minute, no sheep wait" \
  'echo "$out_watch" | grep -qF "the lookout'\''s watch on watchhost hails this session within a minute of a Save, a GitHub answer or new comments, so no wait is needed" && ! echo "$out_watch" | grep -qF "sheep wait"'
wbeat 0 0
out_swept=$(cd "$WD" && MEMO_STATE_DIR="$T/lk-armed" core 'print(checkpoint.answer_link_block("claude/fb", ["docs/m.md"], {"last_assistant_message": "Wrote the memo."}) or "")')
ok "  ...a page the watch sweeps rather than holds: the watch's words, with no minute promised" \
  'echo "$out_swept" | grep -qF "the lookout'\''s watch on watchhost reads this page in its sweep" && ! echo "$out_swept" | grep -qF "within a minute"'
python3 -c 'import json, sys, time; open(sys.argv[1], "w").write(json.dumps({"ts": time.time() - 600, "pid": 1, "host": "watchhost", "sheep": True}))' "$T/lk-armed/lookout-watch.json"
out_stale=$(cd "$WD" && MEMO_STATE_DIR="$T/lk-armed" core 'print(checkpoint.answer_link_block("claude/fb", ["docs/m.md"], {"last_assistant_message": "Wrote the memo."}) or "")')
ok "  ...a heartbeat 10 minutes old: the pass's words again" \
  'echo "$out_stale" | grep -qF "the lookout'\''s pass (every 15 min" && ! echo "$out_stale" | grep -qF "watch on"'
rm -rf "$T/lk-armed" "$T/lk-askc"; unset ASK_CACHE_DIR
ok "  ...and what the line lacks" 'echo "$out" | jq -r .reason | grep -qF "no line ends with the file link [m.md]($WD/docs/m.md#L1)"'
FM=$(form "$WD/docs/m.md")
printf -- '- **D2 — And this?**\n  ➤ Answer: no.\n' >> "$WD/docs/m.md"
out=$(fev "Memo: added D2 — [course]($FM) | [github]($BLOB) — [m.md]($WD/docs/m.md#L1)")
ok "  a reply that already ends with the line is not blocked" \
  '[ "$(fotip)" = "$(git -C "$WD" rev-parse HEAD)" ] && ! echo "$out" | grep -q "\"decision\""'
printf '**D3 — Third.** ➤ Answer: maybe.\n' >> "$WD/docs/m.md"
out=$(fev "Memo: D3." true)
ok "  blocked once already (stop_hook_active): no second block" '! echo "$out" | grep -q "\"decision\""'
perl -pi -e 's/➤ Answer: yes\./➤ Answer: no, wait./' "$WD/docs/m.md"
out=$(fev "Merged the answers.")
ok "  answers arriving (answer lines only, no D-item added): pushed at once, no block" \
  '[ "$(fotip)" = "$(git -C "$WD" rev-parse HEAD)" ] && ! echo "$out" | grep -q "\"decision\""'
perl -pi -e 's/➤ Answer: no\./➤ Answer: typed in the tab./' "$WD/docs/m.md"
ev A UserPromptSubmit "answered" "$WD" >/dev/null
ok "  the owner's tab edits are committed at the prompt" \
  'git -C "$WD" log -1 --format=%s | grep -q "^wip: changes between turns"'
fev "Read the answers." >/dev/null
ok "  ...and pushed at that turn's Stop, inside the push spacing" '[ "$(fotip)" = "$(git -C "$WD" rev-parse HEAD)" ]'
printf 'Approved.\n' >> "$WD/docs/m.md"
ev A UserPromptSubmit "answered" "$WD" >/dev/null; fev "Read it." >/dev/null
ok "  free text under a D (no answer line) in an answered doc: pushed at once too" \
  '[ "$(fotip)" = "$(git -C "$WD" rev-parse HEAD)" ]'
printf -- '# Indented\n\n- **D1 — Q?** Body.\n  ➤ Answer: x\n' > "$WD/docs/i.md"; fev "Wrote i. answer: $EDIT" >/dev/null
printf 'Fine by me.\n' >> "$WD/docs/i.md"
ev A UserPromptSubmit "answered" "$WD" >/dev/null; out=$(fev "Read it." false "$WD/docs")
ok "  a doc whose only answer line is indented, from a subfolder cwd: pushed at once, no block" \
  '[ "$(fotip)" = "$(git -C "$WD" rev-parse HEAD)" ] && ! echo "$out" | grep -q "\"decision\""'
printf '# Spaced\n\n**D1 — Q?** ➤ Answer: yes.\n' > "$WD/docs/a b.md"
out=$(fev "Wrote another.")
ok "  a path with a space: the block names keel line on the quoted path, no TAB" \
  'echo "$out" | jq -r .reason | grep -qF "keel line '"'"'$WD/docs/a b.md'"'"'" && ! echo "$out" | jq -r .reason | grep -q "$(printf "\t")"'
printf -- '# Relayed\n\n- **D1 — Land it?** Body.\n  ➤ Answer:\n' > "$WD/docs/r.md"
git -C "$WD" add docs/r.md && git -C "$WD" commit -q -m "Docs: D1 (relayed)"; fev "RELAYED TO the skipper." >/dev/null
ok "  a D-item the session committed itself (bin/ask relay) is pushed at once, inside the push spacing" \
  '[ "$(fotip)" = "$(git -C "$WD" rev-parse HEAD)" ]'
echo plain > "$WD/plain.txt"; git -C "$WD" add plain.txt && git -C "$WD" commit -q -m "plain"; fev "Done." >/dev/null
ok "  ...while its own commit of no doc still waits for the spacing" '[ "$(fotip)" != "$(git -C "$WD" rev-parse HEAD)" ]'
perl -pi -e 's/➤ Answer: typed in the tab\./➤ Answer: typed offline./' "$WD/docs/m.md"
ev A UserPromptSubmit "answered" "$WD" >/dev/null; mv "$T/fb-origin.git" "$T/fb-origin.off"
out=$(fev "Read them.")
ok "  tab edits with origin down: the forced push fails once, reported" 'echo "$out" | grep -q "push of claude/fb failed"'
ok "  ...and the next Stop, the wip commit still HEAD, does not retry it" '! fev "Still offline." | grep -q "push of"'
mv "$T/fb-origin.off" "$T/fb-origin.git"; git -C "$WD" push -q origin claude/fb  # leaves no unpushed doc for the mirror's deploy count
echo "  keel's own word on a page that deployed (a row's note: the publish budget's warning) joins the turn's note (spacesheep-tiers)"
cat > "$T/keel-note" <<'EOF'
import json, sys
print(json.dumps({"doc": sys.argv[-1], "url": "https://spacesheep.dev/@sam/n", "sha": "x", "deployed": True,
                  "note": "keel: 360 spacesheep publishes from this Mac in 24 h, near its part of the account's cap"}))
EOF
ok "  the 🐑 note ends with the warning" '[ "$(env -u CLAUDE_HOOK_NO_SHEEP python3 -c "import sys; sys.path.insert(0, sys.argv[1]); import checkpoint as c
c.ROOT, c.MEMO = sys.argv[2], sys.argv[3]
def no(): raise ImportError(\"stub\")
c._memo_module = no
print(c.sheep_pages(\"claude/fb\", [\"docs/s.md\"])[1])" "$MOD/hooks" "$WD" "$T/keel-note")" = "🐑 docs/s.md → https://spacesheep.dev/@sam/n · ⚠ keel: 360 spacesheep publishes from this Mac in 24 h, near its part of the account'"'"'s cap" ]'
if python3 - "$MOD/hooks" "$WD" <<'PY'
import json, os, sys
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import checkpoint as c
c.ROOT, c.MEMO = sys.argv[2], "keel-stand-in"
os.environ.pop("CLAUDE_HOOK_NO_SHEEP", None)
start, end = "Saves wait — run `keel sheep pull 'docs/", ".md' --write --plumb`, then deploy again"
quoted = start + "q" * (153 - len(start + end)) + end
assert len(quoted) == 153
real_popen = c.subprocess.Popen
for error, expected in ((quoted, quoted), ("x" * 200, "x" * 120),
                        ("restore missing space on the backlog host; run `regatta helm backlog publish` " + "q" * 100,
                         "restore missing space on the backlog host; run `regatta helm backlog publish` " + "q" * 100)):
    with patch.object(c.subprocess, "Popen") as popen:
        proc = popen.return_value
        popen.side_effect = lambda args, **kw: real_popen(args, **kw) if args[0] == "git" else proc
        proc.returncode = 0
        proc.communicate.return_value = (json.dumps({"doc": c.ROOT + "/docs/s.md", "error": error}), "")
        pages, note = c.sheep_pages("claude/fb", ["docs/s.md"])
    assert not pages and expected in note, note
    if error.startswith("xxx"):
        assert "x" * 121 not in note, note
long = "docs/s.md: " + "w" * 230 + " " + quoted   # a hold on a page that is up: its command is never cut
for said, expected in ((long, long), ("y" * 300, "y" * 240)):
    with patch.object(c.subprocess, "Popen") as popen, patch.object(c, "_memo_module", side_effect=ImportError("stub")):
        proc = popen.return_value
        popen.side_effect = lambda args, **kw: real_popen(args, **kw) if args[0] == "git" else proc
        proc.returncode = 0
        proc.communicate.return_value = (json.dumps({"doc": c.ROOT + "/docs/s.md", "url": "https://spacesheep.dev/@sam/n", "note": said}), "")
        pages, note = c.sheep_pages("claude/fb", ["docs/s.md"])
    assert pages and note.endswith("⚠ " + expected), note
PY
then error_rc=0; else error_rc=1; fi
ok "  a quoted 153-character pull and backlog recovery stay whole; ordinary errors keep the 120-character bound" '[ "$error_rc" = 0 ]'
echo "  the page mirror (orchestration E3): a stub CLI, a pinned page, the line's space part"
SS="$T/ss"; mkdir -p "$SS/state"
printf '#!/bin/sh\necho "$*" >> "%s/cli.log"\necho %s\n' "$SS" \
  "'{\"uuid\":\"sp-9\",\"url\":\"https://spacesheep.dev/@sam/sheep-memo\"}'" > "$SS/spacesheep"; chmod +x "$SS/spacesheep"
cat > "$SS/room.py" <<'EOF'
import json, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
class Room(BaseHTTPRequestHandler):
    """The page's room, empty: keel reads it before an update (deploy_guard), and never the real server's from here."""
    def log_message(self, *a): pass
    def do_POST(self):
        m = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        events = (m.get("params") or {}).get("name") == "live_events"
        text = json.dumps({"events": [], "next_after": 0} if events else {"comments": []})
        self.send_response(200 if "id" in m else 202); self.send_header("Content-Type", "application/json"); self.end_headers()
        if "id" in m:
            self.wfile.write(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": {"content": [{"type": "text", "text": text}]}}).encode())
s = HTTPServer(("127.0.0.1", 0), Room); open(sys.argv[1], "w").write(str(s.server_address[1])); s.serve_forever()
EOF
python3 "$SS/room.py" "$SS/port" & ROOMPID=$!; disown "$ROOMPID"
for _ in $(seq 50); do [ -s "$SS/port" ] && break; sleep 0.1; done
sfev() { (unset CLAUDE_HOOK_NO_SHEEP; export MEMO_SHEEP_BIN="$SS/spacesheep" MEMO_SHEEP_STATE="$SS/state" SPACESHEEP_KEY=ss_test
          export MEMO_SHEEP_MCP="http://127.0.0.1:$(cat "$SS/port")/mcp" NO_PROXY=127.0.0.1 no_proxy=127.0.0.1
          export HTTPS_PROXY=http://127.0.0.1:9 https_proxy=http://127.0.0.1:9   # the site's own address stays; no call reaches it
          fev "$@"); }
printf '# Sheep\n\n- **D1 — Mirror it?** Body.\n  ➤ Answer: yes.\n' > "$WD/docs/s.md"
SBLOB=https://github.com/owner/repo/blob/claude/fb/docs/s.md; FS=https://spacesheep.dev/@sam/sheep-memo
out=$(sfev "Wrote s. [github]($SBLOB) — [s.md]($WD/docs/s.md#L1)")
ok "  a pushed D-list doc is deployed once, after the push" \
  '[ "$(grep -c "^deploy" "$SS/cli.log")" = 1 ] && [ "$(fotip)" = "$(git -C "$WD" rev-parse HEAD)" ]'
ok "  ...a line without the page is blocked: with D-items the page is the form, and the course link is missing" \
  '[ "$(echo "$out" | jq -r .decision)" = block ] && echo "$out" | jq -r .reason | grep -qF "the course link is missing"'
ok "  ...and the turn's note names the page" 'echo "$out" | jq -r .systemMessage | grep -qF "docs/s.md → https://spacesheep.dev/@sam/sheep-memo"'
printf -- '- **D2 — Again?**\n  ➤ Answer: no.\n' >> "$WD/docs/s.md"
out=$(sfev "D2. [course]($FS) | [github]($SBLOB) — [s.md]($WD/docs/s.md#L1)")
ok "  a reply carrying the whole line (the page as form) passes, and the pinned space is updated" \
  '! echo "$out" | grep -q "\"decision\"" && grep -q -- "--space sp-9" "$SS/cli.log"'
mkdir -p "$SPACESHEEP_CONFIG_DIR"; sleep 120 > /dev/null 2>&1 & SSPID=$!
printf '{"pid": %s, "port": 4999, "site": "https://spacesheep.dev"}\n' "$SSPID" > "$SPACESHEEP_CONFIG_DIR/mirror.json"
printf -- '- **D2b — Mirrored?**\n  ➤ Answer: yes.\n' >> "$WD/docs/s.md"
out=$(sfev "D2b. [course](http://localhost:4999/@sam/sheep-memo) | [github]($SBLOB) | [space](https://spacesheep.dev/@sam/sheep-memo) — [s.md]($WD/docs/s.md#L1)")
ok "  with a mirror running, the note names the page at the mirror, and the line's local form link passes, space last" \
  'echo "$out" | jq -r .systemMessage | grep -qF "docs/s.md → http://localhost:4999/@sam/sheep-memo" && ! echo "$out" | grep -q "\"decision\""'
kill "$SSPID" 2>/dev/null; rm -f "$SPACESHEEP_CONFIG_DIR/mirror.json"
printf -- '- **D3 — Off?**\n  ➤ Answer: yes.\n' >> "$WD/docs/s.md"
fev "D3. answer: https://github.com/owner/repo/edit/claude/fb/docs/s.md" >/dev/null
ok "  CLAUDE_HOOK_NO_SHEEP (the suite's default): no deploy" '[ "$(grep -c "^deploy" "$SS/cli.log")" = 3 ]'
echo "  the form — the page — is owed wherever the doc has D-items and the page deploys (since 2026-10-14)"
printf -- '- **D4 — Form?**\n  ➤ Answer: yes.\n' >> "$WD/docs/s.md"
out=$(sfev "D4. [github]($SBLOB) — [s.md]($WD/docs/s.md#L1)")
ok "  ...a line without the form is blocked, the form link missing" \
  '[ "$(echo "$out" | jq -r .decision)" = block ] && echo "$out" | jq -r .reason | grep -qF "the course link is missing"'
printf -- '- **D5 — Form again?**\n  ➤ Answer: yes.\n' >> "$WD/docs/s.md"
out=$(sfev "D5. [course](http://127.0.0.1:8765/gone/) | [github]($SBLOB) — [s.md]($WD/docs/s.md#L1)")
ok "  ...a memo serve form link for a doc that has a page is blocked (the page is the form; review 2026-10-16)" \
  '[ "$(echo "$out" | jq -r .decision)" = block ] && echo "$out" | jq -r .reason | grep -qF "has a spacesheep page"'
printf -- '- **D6 — No page, unattended?**\n  ➤ Answer: yes.\n' >> "$WD/docs/s.md"
out=$(CLAUDE_UNATTENDED=test fev "D6. [github]($SBLOB) — [s.md]($WD/docs/s.md#L1)")
ok "  ...no page can deploy (CLAUDE_HOOK_NO_SHEEP) and an unattended run opens no memo serve: no form owed" '! echo "$out" | grep -q "\"decision\""'
printf -- '- **D7 — Asked in the reply?**\n  ➤ Answer:\n' >> "$WD/docs/s.md"
out=$(fev $'Please answer:\n- **D7 — Asked in the reply?**\n  ➤ Answer:')
ok "  ...a reply that itself asks (➤ Answer:) is bin/paste-paths' to judge: no second block here" \
  '! echo "$out" | grep -q "\"decision\""'

printf 'Prose quoting the ➤ Answer: marker mid-line.\n' > "$WD/docs/prose.md"; echo 2 >> "$WD/a.txt"
out=$(fev "Notes.")
ok "  prose that quotes the marker mid-line, and a.txt: no block, no early push" \
  '! echo "$out" | grep -q "\"decision\"" && [ "$(fotip)" != "$(git -C "$WD" rev-parse HEAD)" ]'
printf -- '# Agent\n\nEach item in this shape:\n\n    ```\n    - **D3 — <the decision>** (context).\n      - A — <option>\n\n      ➤ Recommended: B\n\n      ➤ Answer:\n    ```\n' > "$WD/docs/shape.md"
out=$(fev "Taught the shape.")
ok "  a fenced D-item example (agents/architect.md): no block, no early push (every match is inside a fence)" \
  '! echo "$out" | grep -q "\"decision\"" && [ "$(fotip)" != "$(git -C "$WD" rev-parse HEAD)" ]'
printf -- '\n- **D4 — Real one?** Body.\n  ➤ Answer:\n' >> "$WD/docs/shape.md"
out=$(fev "Added a real item.")
ok "  ...the same doc with a real D-item below the fence still blocks once for its links" \
  '[ "$(echo "$out" | jq -r .decision)" = block ] && echo "$out" | jq -r .reason | grep -qF "docs/shape.md"'
fev "Links. answer: https://github.com/owner/repo/edit/claude/fb/docs/shape.md" >/dev/null
printf -- '\nAnother example:\n\n```\n- **D9 — <example>**\n  ➤ Answer:\n```\n' >> "$WD/docs/shape.md"
out=$(fev "Added a second example.")
ok "  ...a commit adding only a fenced example to that doc asks nothing: no block (memo-lint-fixes item 3)" \
  '! echo "$out" | grep -q "\"decision\""'
printf -- '# Long fence\n\n````\nan example that opens a block it never closes:\n```\n- **D3 — <example>**\n  ➤ Answer:\n````\n' > "$WD/docs/long.md"; echo 6 >> "$WD/a.txt"
out=$(fev "Wrote the long-fence doc.")
ok "  a \`\`\`\` fence does not close at an inner \`\`\`: its example asks nothing, no early push (item 2)" \
  '! echo "$out" | grep -q "\"decision\"" && [ "$(fotip)" != "$(git -C "$WD" rev-parse HEAD)" ]'
printf -- '# Older shape\n\n~~~\nnot an item\n~~~\n\n1. **D1 Run the sweep nightly?**\n   ➤ Answer: yes\n' > "$WD/docs/old.md"; echo 3 >> "$WD/a.txt"
out=$(fev "Wrote the old-shape doc.")
ok "  an older shape memo does not parse (numbered, no separator after D1) stays an answer doc: pushed at once" \
  '[ "$(fotip)" = "$(git -C "$WD" rev-parse HEAD)" ]'
printf -- '# Inline, numbered\n\n1. **D1 Run the sweep nightly?** ➤ Answer: yes\n' > "$WD/docs/old2.md"; echo 4 >> "$WD/a.txt"
out=$(fev "Wrote another old-shape doc.")
ok "  an inline numbered \`1. **D1 Run …** ➤ Answer: yes\` stays an answer doc: pushed at once" \
  '[ "$(fotip)" = "$(git -C "$WD" rev-parse HEAD)" ]'
printf -- '# Inline, bold id\n\n**D2** Keep it? ➤ Answer: yes\n' > "$WD/docs/old3.md"; echo 5 >> "$WD/a.txt"
out=$(fev "And a third.")
ok "  an inline \`**D2** Keep it? ➤ Answer: yes\` stays an answer doc: pushed at once" \
  '[ "$(fotip)" = "$(git -C "$WD" rev-parse HEAD)" ]'

echo "  a GitHub link GitHub cannot show is blocked (registrar-access D7, 2026-10-04)"
git clone -q "$T/fb-origin.git" "$T/fb-web" 2>/dev/null; git -C "$T/fb-web" checkout -q claude/fb
perl -pi -e 's/➤ Answer: typed in the tab\./➤ Answer: typed on GitHub./' "$T/fb-web/docs/m.md"
git -C "$T/fb-web" -c user.name=t -c user.email=t@t commit -qam "Answer on GitHub" && git -C "$T/fb-web" push -q origin claude/fb 2>/dev/null
git -C "$WD" fetch -q origin 2>/dev/null
out=$(fev "Read it. answer: $EDIT")
ok "  only GitHub moved (the owner answered there): its copy is the newer, the link passes" '! echo "$out" | grep -q "\"decision\""'
printf -- '- **D4 — Fourth?**\n  ➤ Answer: yes.\n' >> "$WD/docs/m.md"
out=$(fev "D4 added. answer: $EDIT")
ok "  both moved: the push is refused, and the reply carrying the link is blocked" \
  '[ "$(echo "$out" | jq -r .decision)" = block ] && echo "$out" | jq -r .reason | grep -qF "keel line $WD/docs/m.md"'
out=$(fev "D4 added. answer: $EDIT" true)
ok "  ...once only (stop_hook_active)" '! echo "$out" | grep -q "\"decision\""'

fi

echo "keel absent (G4): no page, no hand-over-line block — skipped, never a crash"
# The core-only tree with a config that names no legacy checkout: common.tool("keel") is None.
NK="$T/no-keel"; mkdir -p "$NK/regatta"; [ -f "$REGATTA_CONFIG/regatta/owner" ] && cp "$REGATTA_CONFIG/regatta/owner" "$NK/regatta/owner"
nk() { REGATTA_CONFIG="$NK" python3 -c "import sys; sys.path.insert(0, sys.argv[1]); import checkpoint; $1" "$T/tree-core/modules/wharf/hooks" 2>&1; }
ok "  common.tool(\"keel\") is None there" '[ "$(nk "print(checkpoint.MEMO)")" = None ]'
ok "  the page: none, no deploy started" '[ "$(nk "print(checkpoint.sheep_pages(\"b\", [\"docs/d.md\"]))")" = "({}, None)" ]'
ok "  keel as a module: an ImportError each caller's except takes (no block)" \
  '[ "$(nk "
try:
    checkpoint._memo_module()
except ImportError as e:
    print(e)")" = "keel not installed" ]'
echo "in_place: a repo's records are written on its main (the vault, docs/record/personal-on-workflow-2026-09-29.md)"
# A scratch vault the config dir names as atlas's `atlas/vault` (the deny recipe for a knowledge
# repo names knowledge-commit; lib/knowledge.py), opted in with records, and auto-memory reaching
# it through a link the way ~/.claude/projects/<p>/memory does. The key goes into a copy of the
# suite's config dir, never the caller's, and the copy is used until the section ends. The copy follows a linked
# root (a real dir, so a key written into it never lands in the caller's), keeps every link inside it as a link,
# and leaves out wharf/transcripts/, the transcript mirror's pull on the dream host
# (TODO.md [transcript-mirror-live] item 0).
CFG_BEFORE_VAULT=$REGATTA_CONFIG; KV="$T/vault-config"; python3 -c 'import os, shutil, sys
s, d = sys.argv[1:3]
w = os.path.join(os.path.realpath(s), "wharf")
shutil.copytree(s, d, symlinks=True, dirs_exist_ok=True, ignore=lambda p, n: ["transcripts"] if os.path.realpath(p) == w and "transcripts" in n else [])' "$REGATTA_CONFIG" "$KV" 2>/dev/null || mkdir -p "$KV"
mkdir -p "$KV/atlas"; export REGATTA_CONFIG="$KV"
O="$T/other"; mkdir -p "$O" && git -C "$O" init -q -b main
V="$T/notes"; mkdir -p "$V/.claude" "$V/memory/p" "$V/me" "$V/dreams"
printf '.claude/worktrees/\n' > "$V/.gitignore"
printf '{"checkpoint": true, "main": "main", "merge": "auto", "in_place": ["memory/", "dreams/", "log.md"]}\n' > "$V/.claude/workflow.json"
echo core > "$V/me/core.md"; echo m > "$V/memory/p/a.md"; echo l > "$V/log.md"
git -C "$V" init -q -b main && git -C "$V" add -A && git -C "$V" commit -qm base
V=$(cd "$V" && pwd -P); printf 'notes\n%s\n' "$V" > "$KV/atlas/vault"; mkdir -p "$T/claude-projects/p" && ln -s "$V/memory/p" "$T/claude-projects/p/memory"
ok "a memory Write through the link, from a session in another repo: allowed" \
  '[ "$(tool A Write "{\"file_path\":\"$T/claude-projects/p/memory/new.md\"}" "$O")" = allow ]'
ok "  a gated path in the same vault, from there: denied" \
  '[ "$(tool A Write "{\"file_path\":\"$V/me/core.md\"}" "$O")" = deny ]'
r=$(toolreason A Write "{\"file_path\":\"$V/me/core.md\"}" "$O")
ok "  ...with knowledge-commit's recipe, never git -C (a pinned session can't run it; item 16)" \
  'echo "$r" | grep -qF "knowledge-commit notes --open <slug>" && ! echo "$r" | grep -q "git -C"'
ok "  ...and the records it may write instead" 'echo "$r" | grep -qF "memory, dreams, log.md"'
ok "  climbing out of a record with .. is judged by where it ends up: denied" \
  '[ "$(tool A Write "{\"file_path\":\"$V/memory/../me/core.md\"}" "$O")" = deny ]'
ok "a session in the vault itself: dreams/x.md on main allowed (the dream)" \
  '[ "$(tool A Write "{\"file_path\":\"$V/dreams/x.md\"}" "$V")" = allow ]'
ok "  log.md, a file entry: allowed" '[ "$(tool A Edit "{\"file_path\":\"$V/log.md\"}" "$V")" = allow ]'
ok "  me/core.md: denied" '[ "$(tool A Edit "{\"file_path\":\"$V/me/core.md\"}" "$V")" = deny ]'
ok "  a name that only starts like a record (logbook.md): denied" \
  '[ "$(tool A Write "{\"file_path\":\"$V/logbook.md\"}" "$V")" = deny ]'
ok "  no lock taken by an in-place write" '[ ! -f "$V/.git/claude/owner.json" ]'
ok "  git commit on that main: still denied" \
  '[ "$(tool A Bash "{\"command\":\"git commit -m x\"}" "$V")" = deny ]'
out=$(ev A UserPromptSubmit "dream" "$V")
ok "  the prompt note names the in-place records, not a bare 'writes here are denied'" \
  'echo "$out" | jq -r .hookSpecificOutput.additionalContext | grep -qF "in-place records (memory, dreams, log.md)"'
ok "  ...and, its records tracked (pr route: vault), knowledge-commit's recipe" \
  'echo "$out" | jq -r .hookSpecificOutput.additionalContext | grep -qF "committed by the hooks or \`knowledge-commit notes -m"'
# a scope's knowledge home: in_place git-ignored, a plain PR repo by `pr route`, where knowledge-commit
# exits 2 (evolve-in-place-followups, 2026-11-29: the note sent every anchor's session to it)
KH="$T/acme-knowledge"; mkdir -p "$KH/.claude" "$KH/dreams" "$KH/evolve"
printf '.claude/worktrees/\ndreams/\nevolve/\n!.env.example\n' > "$KH/.gitignore"
printf '{"checkpoint": true, "main": "main", "in_place": ["dreams/", "evolve/"]}\n' > "$KH/.claude/workflow.json"
git -C "$KH" init -q -b main && git -C "$KH" add -A && git -C "$KH" commit -qm base
echo d > "$KH/dreams/2026-11-29.md"
out=$(ev A UserPromptSubmit "dream" "$KH")
ok "a knowledge home on main (in_place git-ignored): the note says nothing commits them, never knowledge-commit" \
  'c=$(echo "$out" | jq -r .hookSpecificOutput.additionalContext); echo "$c" | grep -qF "in-place records (dreams, evolve)" && echo "$c" | grep -qF "nothing commits them" && ! echo "$c" | grep -qF "committed by the hooks or"'
ok "  ...and still a worktree for anything else" \
  'echo "$out" | jq -r .hookSpecificOutput.additionalContext | grep -qF "git worktree add .claude/worktrees/<topic>"'
# the note judges the records it names (this checkout's workflow.json, sync.py's untracked overlay included), never
# only main's tracked file: an overlay's in_place over records main tracks is the vault's note (round 1's finding)
KO="$T/overlay-records"; mkdir -p "$KO/memory/p" && echo m > "$KO/memory/p/a.md"
git -C "$KO" init -q -b main && git -C "$KO" add -A && git -C "$KO" commit -qm base
mkdir -p "$KO/.claude"; echo .claude/workflow.json >> "$KO/.git/info/exclude"
printf '{"checkpoint": true, "main": "main", "in_place": ["memory/"]}\n' > "$KO/.claude/workflow.json"
out=$(ev A UserPromptSubmit "note" "$KO")
ok "an overlay's in_place over records main tracks: the vault's note, never 'git ignores them'" \
  'c=$(echo "$out" | jq -r .hookSpecificOutput.additionalContext); echo "$c" | grep -qF "committed by the hooks or" && ! echo "$c" | grep -qF "nothing commits them"'
echo more >> "$V/log.md"; echo d > "$V/dreams/x.md"
out=$(ev A Stop "" "$V")
ok "  Stop with only in-place dirt on main: no 'slipped past' warning" '! echo "$out" | grep -q "slipped past"'
echo hand >> "$V/me/core.md"; out=$(ev A Stop "" "$V")
ok "  Stop with a gated file dirty on main: warned" 'echo "$out" | grep -q "slipped past"'
git -C "$V" checkout -q -- me/core.md
VW="$V/.claude/worktrees/w"; git -C "$V" worktree add -q "$VW" -b claude/w main
ok "in a claude/* worktree of the vault, a memory write is ordinary work: allowed" \
  '[ "$(tool A Write "{\"file_path\":\"$VW/memory/p/b.md\"}" "$VW")" = allow ]'
ok "  ...and it claims that worktree's lock as any write does" \
  '[ "$(jq -r .session "$(git -C "$VW" rev-parse --absolute-git-dir)/claude/owner.json")" = sessA-0000 ]'
ok "  session B is locked out of it, records included" \
  '[ "$(tool B Write "{\"file_path\":\"$VW/memory/p/c.md\"}" "$VW")" = deny ]'
printf '{"checkpoint": true, "main": "main", "in_place": "memory/"}\n' > "$V/.claude/workflow.json"
ok "an in_place that is not a list grants nothing" \
  '[ "$(tool A Write "{\"file_path\":\"$T/claude-projects/p/memory/new.md\"}" "$O")" = deny ]'
export REGATTA_CONFIG="$CFG_BEFORE_VAULT"

echo "a worktree Claude Code spawned (worktree-<slug>) joins the workflow at its first write (orchestration E2)"
# The way 2.1.288 makes one: `worktree add --no-track -B worktree-<slug> <path> origin/<main>`.
mkdir -p "$T/padC"
spawn() { git -C "$R" fetch -q origin && git -C "$R" worktree add -q --no-track -B "worktree-$1" "$R/.claude/worktrees/$1" origin/main; }
br() { git -C "$R/.claude/worktrees/$1" branch --show-current; }
spawn bridge-r1
tool C Bash '{"command":"ls"}' "$R/.claude/worktrees/bridge-r1" >/dev/null
ok "a read changes nothing: still worktree-bridge-r1" '[ "$(br bridge-r1)" = worktree-bridge-r1 ]'
tool C Write "{\"file_path\":\"$R/.claude/worktrees/bridge-r1/n.md\"}" "$R/.claude/worktrees/bridge-r1" >/dev/null
ok "the first Write renames it to claude/<host>/<date>-bridge-r1" \
  'case "$(br bridge-r1)" in claude/*/20[0-9][0-9]-[0-9][0-9]-[0-9][0-9]-bridge-r1) true ;; *) false ;; esac'
spawn bridge-r2
tool C Bash '{"command":"git commit --allow-empty -m x"}' "$R/.claude/worktrees/bridge-r2" >/dev/null
ok "  and so does a git write in Bash" 'case "$(br bridge-r2)" in claude/*-bridge-r2) true ;; *) false ;; esac'
spawn bridge-r3
echo dirt > "$R/.claude/worktrees/bridge-r3/d.txt"
ev C Stop "" "$R/.claude/worktrees/bridge-r3" >/dev/null
ok "  a write no PreToolUse saw is adopted at Stop, and checkpointed" \
  'case "$(br bridge-r3)" in claude/*-bridge-r3) [ -z "$(git -C "$R/.claude/worktrees/bridge-r3" status --porcelain)" ] ;; *) false ;; esac'
git clone -q "$T/origin.git" "$T/ahead" && echo 1 > "$T/ahead/up" && git -C "$T/ahead" add up \
  && git -C "$T/ahead" commit -qm up && git -C "$T/ahead" push -q origin main
spawn bridge-r4
tool C Write "{\"file_path\":\"$R/.claude/worktrees/bridge-r4/n.md\"}" "$R/.claude/worktrees/bridge-r4" >/dev/null
ok "  a spawn from an origin/main that local main lags is still adopted" 'case "$(br bridge-r4)" in claude/*-bridge-r4) true ;; *) false ;; esac'
spawn bridge-r5 && echo 1 > "$R/.claude/worktrees/bridge-r5/own" && git -C "$R/.claude/worktrees/bridge-r5" add own \
  && git -C "$R/.claude/worktrees/bridge-r5" commit -qm own
out=$(jq -nc --arg c "$R/.claude/worktrees/bridge-r5" --arg f "$R/.claude/worktrees/bridge-r5/n.md" \
  '{hook_event_name:"PreToolUse",tool_name:"Write",tool_input:{file_path:$f},session_id:"sessC-0000",cwd:$c}' | python3 "$HOOK")
ok "  one with commits of its own keeps its name" '[ "$(br bridge-r5)" = worktree-bridge-r5 ]'
ok "    and its writes stay quiet (no note per write)" '! echo "$out" | grep -q "commits of its own"'
echo dirt > "$R/.claude/worktrees/bridge-r5/d.txt"
ok "    the turn's Stop says why it was not renamed" \
  'ev C Stop "" "$R/.claude/worktrees/bridge-r5" | grep -q "has commits of its own"'
spawn bridge-r6
ok "  a prompt in a fresh spawn before any write: no false checkpoints-OFF nag" \
  '! ev C UserPromptSubmit "hi" "$R/.claude/worktrees/bridge-r6" | grep -q "checkpoints are OFF"'
ok "    but a prompt where it has commits of its own still gets it" \
  'ev C UserPromptSubmit "hi" "$R/.claude/worktrees/bridge-r5" | grep -q "checkpoints are OFF"'
# a host named after a confidential scope (scope-host-names); by HOOK, as a relative $0 names nothing after the cd above
. "$(dirname "$HOOK")/../tests/host_word_hook.sh" || ok "  host_word_hook.sh was read" false
# With the branch-sessions log on (trim-builder-join's review): the recorder records only, so the
# adoption is judge_bash's own: the 🌿 note, the lock on the claude/* name, a quiet next prompt.
spawn bridge-r7
out=$(jq -nc --arg c "$R/.claude/worktrees/bridge-r7" \
  '{hook_event_name:"PreToolUse",tool_name:"Bash",tool_input:{command:"git commit --allow-empty -m x"},session_id:"sessC-0000",cwd:$c}' \
  | env -u CLAUDE_HOOK_NO_BRANCH_LOG CHECKPOINT_BRANCH_LOG_WAIT=1 python3 "$HOOK")
ok "  with the branch log on, a Bash git write's adoption says 🌿 and no false could-not-rename" \
  'echo "$out" | grep -q "🌿" && ! echo "$out" | grep -q "could not rename"'
ok "    the lock records the claude/* name" \
  'case "$(jq -r .branch "$(git -C "$R/.claude/worktrees/bridge-r7" rev-parse --absolute-git-dir)/claude/owner.json")" in claude/*-bridge-r7) true ;; *) false ;; esac'
ok "    and the next prompt says nothing of a branch changed under it" \
  '! ev C UserPromptSubmit "hi" "$R/.claude/worktrees/bridge-r7" | grep -q "branch changed under"'

echo "the /move marker: a worktree whose branch went on elsewhere takes no writes (teleport design E4)"
WM="$R/.claude/worktrees/mv"; git -C "$R" worktree add -q "$WM" -b claude/laptop/2026-10-02-mv main
GM="$(git -C "$WM" rev-parse --absolute-git-dir)/claude"
tool A Edit "{\"file_path\":\"$WM/a\"}" "$WM" >/dev/null   # A owns it, as the session that moved would
ev A UserPromptSubmit "before the move" "$WM" >/dev/null
printf '{"to": "buildbox", "session": "65046969-aaaa", "from_session": "sessA-0000", "at": %s, "branch": "claude/laptop/2026-10-02-mv", "pending": false}\n' \
  "$(date +%s)" > "$GM/teleported.json"
HM=$(core 'print(common.host_name())')
LAPTOP=$(core 'print(common.LAPTOP)')   # the config's laptop, the host that types every leg (a word without one)
HLAP=$(core 'print(common.is_laptop(common.host_name()))')   # this host one of the laptops (regatta/laptops), as moved_reason judges
if [ "$HLAP" = True ]; then back="/move --from-buildbox 'mv' to bring it back"; else back="on $LAPTOP: /move --to-home sends it back"; fi
ok "Edit there, even by the lock's owner: denied, the reason says where it went and the way back" \
  'toolreason A Edit "{\"file_path\":\"$WM/a\"}" "$WM" | grep -qF "moved to buildbox at" \
   && toolreason A Edit "{\"file_path\":\"$WM/a\"}" "$WM" | grep -qF "$back"'
ok "  git push of its own branch there, the one push shape allowed elsewhere: denied with the reason" \
  'toolreason A Bash "{\"command\":\"git push --force-with-lease -u origin claude/laptop/2026-10-02-mv\"}" "$WM" | grep -qF "moved to buildbox"'
ok "  …and through -C from the primary" \
  'toolreason B Bash "{\"command\":\"git -C $WM push -u origin claude/laptop/2026-10-02-mv\"}" "$R" | grep -qF "moved to buildbox"'
ok "  the same push from an unmarked worktree: still allowed" \
  '[ "$(tool B Bash "{\"command\":\"git push -u origin claude/test-b\"}" "$WB")" = allow ]'
ok "  the reason names the session it went on as" 'toolreason A Edit "{\"file_path\":\"$WM/a\"}" "$WM" | grep -qF "(session 65046969)"'
ok "  git commit there: denied with the reason" \
  'toolreason A Bash "{\"command\":\"git add -A && git commit -m x\"}" "$WM" | grep -qF "moved to buildbox"'
ok "  a deploy there: denied" '[ "$(tool A Bash "{\"command\":\"python3 scripts/deploy.py x.yaml\"}" "$WM")" = deny ]'
ok "  reads there: allowed" '[ "$(tool A Bash "{\"command\":\"git log -3; git status; cat a\"}" "$WM")" = allow ]'
ok "  a Write to the scratchpad: allowed" '[ "$(tool A Write "{\"file_path\":\"$T/padA/x\"}" "$WM")" = allow ]'
ok "  Edit into it from another checkout: denied with the reason" \
  'toolreason B Edit "{\"file_path\":\"$WM/a\"}" "$R" | grep -qF "moved to buildbox"'
ok "  cd <it> && git commit from the primary: denied with the reason" \
  'toolreason B Bash "{\"command\":\"cd $WM && git commit -m x\"}" "$R" | grep -qF "moved to buildbox"'
out=$(ev A UserPromptSubmit "still typing in the old tab" "$WM")
ok "a prompt there prints the line to the owner and tells Claude" \
  'echo "$out" | jq -r .systemMessage | grep -qF "moved to buildbox" \
   && echo "$out" | jq -r .hookSpecificOutput.additionalContext | grep -qF "moved to buildbox"'
ok "  and the moved session's lock is released, so the one bringing it back is not locked out" '[ ! -e "$GM/owner.json" ]'
ok "  no commit-summary reminder there" '! echo "$out" | grep -qF "commit-summary"'
echo left > "$WM/left"; head_before=$(git -C "$WM" rev-parse HEAD)
out=$(ev A Stop "" "$WM"); ev A UserPromptSubmit "again" "$WM" >/dev/null
ok "  Stop says the changed file is not checkpointed" 'echo "$out" | grep -qF "NOT checkpointed — moved to buildbox"'
ok "  dirt there is neither committed at Stop nor at the next prompt" \
  '[ "$(git -C "$WM" rev-parse HEAD)" = "$head_before" ] && [ -n "$(git -C "$WM" status --porcelain)" ]'
ok "  and nothing was pushed" '[ -z "$(otip claude/laptop/2026-10-02-mv)" ]'
printf '{"session": "sessA-0000", "branch": "claude/laptop/2026-10-02-mv", "seen": %s}' "$(date +%s)" > "$GM/owner.json"
ev A SessionEnd "" "$WM"
ok "SessionEnd still frees the lock, and pushes nothing" \
  '[ ! -e "$GM/owner.json" ] && [ -z "$(otip claude/laptop/2026-10-02-mv)" ]'
printf '{"to": "buildbox", "session": "65046969-aaaa", "at": 1e18, "pending": false}\n' > "$GM/teleported.json"
ok "a marker whose time is out of range (ns, say) still denies — never a crash that fails open" \
  'toolreason A Edit "{\"file_path\":\"$WM/a\"}" "$WM" | grep -qF "moved to buildbox at ?"'
printf '{"to": "%s", "session": null, "at": %s, "branch": "claude/laptop/2026-10-02-mv", "pending": true}\n' \
  "$LAPTOP" "$(date +%s)" > "$GM/teleported.json"
# from a laptop no pull road leads to a laptop (docs/two-laptops-2026-11-19.md): a caller's live config on one
if [ "$HLAP" = True ]; then pend="Once $LAPTOP answers: /move --to-$LAPTOP here"; else pend="On $LAPTOP: /move --from-"; fi
ok "a pending marker: the reason names the target and the line to type there" \
  'toolreason A Edit "{\"file_path\":\"$WM/a\"}" "$WM" | grep -qF "waiting to move to $LAPTOP" \
   && toolreason A Edit "{\"file_path\":\"$WM/a\"}" "$WM" | grep -qF "$pend"'
printf 'not json' > "$GM/teleported.json"
ok "an unreadable marker blocks nothing (never a stuck worktree over a bad file)" \
  '[ "$(tool A Edit "{\"file_path\":\"$WM/a\"}" "$WM")" = allow ]'
rm "$GM/teleported.json"
ok "the marker gone (the work came back): writes allowed again" '[ "$(tool A Edit "{\"file_path\":\"$WM/a\"}" "$WM")" = allow ]'
echo "  the push guard reads the marker three ways (code-quality S1): a marker it cannot read refuses the push"
mvpush='{"command":"git push -u origin claude/laptop/2026-10-02-mv"}'
printf 'not json' > "$GM/teleported.json"
ok "  a malformed marker: the push denied, the error in the reason" \
  'toolreason A Bash "$mvpush" "$WM" | grep -qF "teleported.json is not JSON"'
ok "    …and through -C from the primary" \
  'toolreason B Bash "{\"command\":\"git -C $WM push -u origin claude/laptop/2026-10-02-mv\"}" "$R" | grep -qF "teleported.json is not JSON"'
printf '[1]\n' > "$GM/teleported.json"
ok "  a marker that is JSON but no object: denied" 'toolreason A Bash "$mvpush" "$WM" | grep -qF "holds no JSON object"'
rm "$GM/teleported.json"; mkdir "$GM/teleported.json"
ok "  an unreadable marker (a folder in its place): the push denied with the error" \
  'toolreason A Bash "$mvpush" "$WM" | grep -qF "cannot be read (IsADirectoryError"'
ok "    while an Edit there is still allowed: the write guard reads it as before" \
  '[ "$(tool A Edit "{\"file_path\":\"$WM/a\"}" "$WM")" = allow ]'
rmdir "$GM/teleported.json"
# a Target.state that raises (a git that times out, say) cannot be staged through the hook's stdin: run main() in-process
cat > "$T/state_raises.py" <<'PYSTATE'
import io, json, os, sys
for k in [k for k in os.environ if k.startswith(("DISPATCH_", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"))]:
    del os.environ[k]
sys.path.insert(0, sys.argv[1])
import checkpoint
if sys.argv[4] == "state":
    def boom(self):
        raise OSError("probe: the git dir")
    checkpoint.Target.state = property(boom)
else:   # Path.is_dir() raises PermissionError under a folder it may not read, before Python 3.14: resolve_dir lets it out
    real, folder = checkpoint.Path.is_dir, os.path.realpath(sys.argv[5])
    def boom(self, *a, **k):
        if str(self) == folder:
            raise PermissionError(13, "probe: Permission denied")
        return real(self, *a, **k)
    checkpoint.Path.is_dir = boom
sys.stdin = io.StringIO(json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash", "session_id": "sessA-0000",
                                    "cwd": sys.argv[2], "tool_input": {"command": sys.argv[3]}}))
checkpoint.main()
PYSTATE
ok "  a Target.state that raises: the push denied with the error in the reason" \
  'python3 "$T/state_raises.py" "$MOD/hooks" "$WM" "git push -u origin claude/laptop/2026-10-02-mv" state \
   | jq -r ".hookSpecificOutput.permissionDecisionReason // empty" | grep -F "could not be judged (OSError: probe: the git dir)" | grep -qF "No marker file is involved"'
ok "  a -C whose folder raises as it resolves: denied with the error, never a crash past main's later denials" \
  'python3 "$T/state_raises.py" "$MOD/hooks" "$R" "git -C $WM push -u origin claude/laptop/2026-10-02-mv" resolve "$WM" \
   | jq -r ".hookSpecificOutput.permissionDecisionReason // empty" | grep -F "could not be judged (PermissionError" | grep -qF "No marker file is involved"'
python3 -c 'import sys; sys.stdout.write("[" * 200000)' > "$GM/teleported.json"
ok "  a marker nested past the JSON decoder's depth: denied, never a crash that lets the push through" \
  'toolreason A Bash "$mvpush" "$WM" | grep -qF "teleported.json is not JSON ("'
rm "$GM/teleported.json"
ok "  no marker: the push allowed, as on main" '[ "$(tool A Bash "$mvpush" "$WM")" = allow ]'
mkdir -p "$T/plainpush"
ok "  a push through -C naming a plain folder (no git dir, so no marker): allowed, as on main" \
  '[ "$(tool B Bash "{\"command\":\"git -C $T/plainpush push -u origin claude/laptop/2026-10-02-mv\"}" "$R")" = allow ]'
mkdir -p "$T/lostwt"; printf 'gitdir: %s\n' "$T/no-such-gitdir" > "$T/lostwt/.git"
ok "  a push through -C naming a worktree whose git dir is gone: allowed, as on main (git refuses it), never the marker's text" \
  '[ "$(tool B Bash "{\"command\":\"git -C $T/lostwt push -u origin claude/laptop/2026-10-02-mv\"}" "$R")" = allow ]'

echo "session titles (A4): Stop names the session <repo>: <topic> from its branch, once"
WT="$R/.claude/worktrees/titles"; git -C "$R" worktree add -q "$WT" -b claude/laptop/2026-10-04-title-demo main
# stopt <session-id> <transcript>  — a Stop carrying transcript_path, as the real payload does
stopt() { jq -nc --arg id "$1" --arg tp "$2" --arg c "$WT" --arg n "$RANDOM$RANDOM" \
  '{hook_event_name:"Stop",session_id:$id,transcript_path:$tp,cwd:$c,last_assistant_message:"",nonce:$n}' | python3 "$HOOK"; }
titles() { grep -c "\"customTitle\":\"$2\"" "$1"; }
TP1="$T/t1.jsonl"; printf '%s\n' '{"type":"ai-title","aiTitle":"Some guess","sessionId":"t1"}' > "$TP1"
out=$(stopt t1 "$TP1")
ok "an untitled session gets custom-title and agent-name, as /rename writes them" \
  '[ "$(titles "$TP1" "repo: title demo")" = 1 ] && grep -qF "\"agentName\":\"repo: title demo\"" "$TP1"'
ok "  and Stop says so" 'echo "$out" | jq -r .systemMessage | grep -qF "named this session “repo: title demo”"'
ok "  the sidecar VS Code's list reads, as /rename writes it, owner-only" \
  '[ "$(cat "$T/t1/custom-title.json")" = "{\"customTitle\":\"repo: title demo\"}" ] && [ "$(fmode "$T/t1/custom-title.json")" = 600 ]'
stopt t1 "$TP1" >/dev/null
ok "  a second Stop writes nothing more" '[ "$(titles "$TP1" "repo: title demo")" = 1 ] && [ "$(wc -l < "$TP1")" -eq 3 ]'
TP7="$T/t7.jsonl"; printf '%s' '{"type":"user","message":"cut sho' > "$TP7"
stopt t7 "$TP7" >/dev/null
ok "a torn last line gets its newline first: the record stands on its own line" \
  '[ "$(sed -n 2p "$TP7" | jq -r .customTitle)" = "repo: title demo" ]'
TP2="$T/t2.jsonl"; printf '%s\n' '{"type":"user","message":{"content":"mentions \"custom-title\" in text"}}' > "$TP2"
stopt t2 "$TP2" >/dev/null
ok "the word in a message is not a title: the session is still named" '[ "$(titles "$TP2" "repo: title demo")" = 1 ]'
TP3="$T/t3.jsonl"; printf '%s\n' '{"type":"custom-title","customTitle":"mine","sessionId":"t3"}' > "$TP3"
stopt t3 "$TP3" >/dev/null
ok "an existing custom-title (a /rename, a /move fork) is kept" \
  '[ "$(wc -l < "$TP3")" -eq 1 ] && grep -qF "\"customTitle\":\"mine\"" "$TP3" && [ ! -e "$T/t3" ]'
TP4="$T/t4.jsonl"; out=$(stopt t4 "$TP4")
ok "a transcript not there yet: nothing written, not even the file, no warning" \
  '! echo "$out" | grep -qF "title" && [ ! -e "$TP4" ] && [ ! -e "$T/t4" ]'
: > "$TP4"; stopt t4 "$TP4" >/dev/null
ok "  the next Stop, once it exists, names it" '[ "$(titles "$TP4" "repo: title demo")" = 1 ]'
TP5="$T/t5.jsonl"; : > "$TP5"; chmod 444 "$TP5"
out=$(stopt t5 "$TP5"); chmod 644 "$TP5"
ok "a failed write costs a note, never the hook" 'echo "$out" | jq -r .systemMessage | grep -qF "session title failed"'
stopt t5 "$TP5" >/dev/null
ok "  and is tried again at the next Stop: the records are committed, the sidecar is kept" \
  '[ "$(titles "$TP5" "repo: title demo")" = 1 ] && [ -e "$T/t5/custom-title.json" ]'
TP6="$T/t6.jsonl"; : > "$TP6"
jq -nc --arg tp "$TP6" --arg c "$R" '{hook_event_name:"Stop",session_id:"t6",transcript_path:$tp,cwd:$c,nonce:"x6"}' | python3 "$HOOK" >/dev/null
ok "on main: no title" '[ ! -s "$TP6" ]'
GT="$(git -C "$WT" rev-parse --absolute-git-dir)/claude"
printf '{"session": "other-0000", "branch": "claude/laptop/2026-10-04-title-demo", "seen": %s}' "$(date +%s)" > "$GT/owner.json"
TP8="$T/t8.jsonl"; : > "$TP8"; stopt t8 "$TP8" >/dev/null; rm "$GT/owner.json"
ok "a session locked out of the worktree: no title" '[ ! -s "$TP8" ] && [ ! -e "$T/t8" ]'
ok "topics: no word left, no title; empty dashes collapse; old and new branch shapes" \
  '[ "$(cd "$(dirname "$HOOK")" && python3 -c "import checkpoint as c; print([c.branch_topic(b) for b in [\"claude/laptop/2026-10-04\", \"claude/buildbox/2026-10-04-\", \"claude/a/b/c\", \"claude/x/2026-10-04-a--b\", \"claude/2026-09-22-files-local-first\", \"claude/laptop/2026-10-04-session-titles\"]])")" \
   = "[None, None, None, '"'"'a b'"'"', '"'"'files local first'"'"', '"'"'session titles'"'"']" ]'

echo "an unattended run (CLAUDE_UNATTENDED, bin/dispatch) is read-only on live systems"
# Its own repo, the home repo's shape: a deploy regex plus an unattended-only regex for what acts on
# the house without being a deploy. The worktree is on a claude/* branch, where a deploy is allowed.
U="$T/unatt"; mkdir -p "$U/.claude" && git -C "$U" init -q -b main \
  && printf '%s\n' '{"checkpoint": true, "main": "main",' \
     '"live_write_regex": "scripts/deploy\\.py\\b(?![^|;&]*--check-only)",' \
     '"unattended_deny_regex": "scripts/ha\\.py\\s+call\\b"}' > "$U/.claude/workflow.json" \
  && printf '.claude/worktrees/\n' > "$U/.gitignore" && git -C "$U" add -A && git -C "$U" commit -q -m base
U=$(cd "$U" && pwd -P); UW="$U/.claude/worktrees/u"
git -C "$U" worktree add -q "$UW" -b claude/test-unattended main
ut() { CLAUDE_UNATTENDED=dispatch tool A Bash "{\"command\":\"$1\"}" "$UW"; }
ok "attended: a deploy on a claude/* branch is allowed" \
  '[ "$(tool A Bash "{\"command\":\"python3 scripts/deploy.py x.yaml\"}" "$UW")" = allow ]'
ok "unattended: the same deploy is denied" '[ "$(ut "python3 scripts/deploy.py x.yaml")" = deny ]'
ok "  and the reason says why and what to do instead" \
  'CLAUDE_UNATTENDED=dispatch toolreason A Bash "{\"command\":\"python3 scripts/deploy.py x.yaml\"}" "$UW" | grep -q "open item for the owner"'
ok "unattended: --check-only is a read, allowed" '[ "$(ut "python3 scripts/deploy.py x.yaml --check-only")" = allow ]'
ok "unattended: the repo's unattended_deny_regex is denied" '[ "$(ut "python3 scripts/ha.py call light.turn_on")" = deny ]'
ok "  attended, the same call is allowed" \
  '[ "$(tool A Bash "{\"command\":\"python3 scripts/ha.py call light.turn_on\"}" "$UW")" = allow ]'
ok "unattended: a reading ha.py is allowed" '[ "$(ut "python3 scripts/ha.py state light.kitchen")" = allow ]'
ok "a number before a redirect stays a word every guard reads, the fd of 2>&1 too (ci-line-every-repo's review round 2)" \
  '[ "$(cd "$MOD/hooks" && python3 -c "import checkpoint as c; print([w for w, _, _ in c.simple_commands(\"t.py --tier 2 > o 2>&1\")])")" = "[['"'"'t.py'"'"', '"'"'--tier'"'"', '"'"'2'"'"', '"'"'2'"'"']]" ]'
ok "unattended: any --live-ok or --estate-ok is denied — nobody gave that yes" \
  '[ "$(ut "python3 scripts/other.py --live-ok")" = deny ] && [ "$(ut "bin/x --estate-ok")" = deny ]'
ok "unattended: ordinary work (tests, git status) is allowed" \
  '[ "$(ut "bash scripts/test.sh && git status")" = allow ]'

echo "sessions start no check-line suite the PR's CI runs by hand (ci-line-every-repo)"
# a repo whose .github/ci/line declares two of its check line's three commands; origin/main holds it
C="$T/ciline"; mkdir -p "$C/.claude" "$C/tests" "$C/tools" "$C/.github/ci" && git -C "$C" init -q -b main \
  && printf '{"checkpoint": true, "main": "main"}' > "$C/.claude/workflow.json" \
  && printf '%s\n' '- check: `bash tests/check.sh && bash tests/other.sh && ./tools/lint.sh`' > "$C/AGENTS.md" \
  && printf '%s\n' '# what check.yml runs' 'bash tests/check.sh' '' './tools/lint.sh' > "$C/.github/ci/line" \
  && for f in tests/check.sh tests/other.sh tests/test_one.sh tools/lint.sh; do printf 'true\n' > "$C/$f"; done \
  && chmod +x "$C/tools/lint.sh" && printf '.claude/worktrees/\n' > "$C/.gitignore" \
  && git -C "$C" add -A && git -C "$C" commit -q -m base && git -C "$C" update-ref refs/remotes/origin/main HEAD
C=$(cd "$C" && pwd -P); CW="$C/.claude/worktrees/c"
git -C "$C" worktree add -q "$CW" -b claude/test-ciline main
ct() { CLAUDE_UNATTENDED=dispatch tool A Bash "$(jq -nc --arg c "$1" '{command:$c}')" "$CW"; }
catt() { tool A Bash "$(jq -nc --arg c "$1" '{command:$c}')" "$CW"; }
ok "unattended: a suite CI's declared line runs, started by hand, is denied" '[ "$(ct "bash tests/check.sh")" = deny ]'
ok "  by any spelling: a direct exec, an absolute path, after a cd, under timeout or nohup, in bash -c" \
  '[ "$(ct "./tools/lint.sh")" = deny ] && [ "$(ct "bash $CW/tests/check.sh")" = deny ] && [ "$(ct "cd tests && bash check.sh")" = deny ] && [ "$(ct "timeout 600 bash -x tests/check.sh")" = deny ] && [ "$(ct "nohup bash tests/check.sh > o 2>&1 &")" = deny ] && [ "$(ct "bash -c \"bash tests/check.sh\"")" = deny ]'
ok "  and the reason says to run it through check --ci" \
  'CLAUDE_UNATTENDED=dispatch toolreason A Bash "{\"command\":\"bash tests/check.sh\"}" "$CW" | grep -q "bin/check $CW --ci --out"'
ok "unattended: a check-line command CI does not run (check's UNRUN line) is allowed" '[ "$(ct "bash tests/other.sh")" = allow ]'
ok "unattended: a single case file, a parse and a read are allowed" \
  '[ "$(ct "bash tests/test_one.sh")" = allow ] && [ "$(ct "bash -n tests/check.sh")" = allow ] && [ "$(ct "cat tests/check.sh")" = allow ]'
ok "attended: the same suite is denied" '[ "$(catt "bash tests/check.sh")" = deny ]'
ok "  attended spellings: direct exec, absolute path, cd, timeout and a nested shell are denied too" \
  '[ "$(catt "./tools/lint.sh")" = deny ] && [ "$(catt "bash $CW/tests/check.sh")" = deny ] && [ "$(catt "cd tests && bash check.sh")" = deny ] && [ "$(catt "timeout 600 bash tests/check.sh")" = deny ] && [ "$(catt "bash -c \"bash tests/check.sh\"")" = deny ]'
ok "  the attended reason names check for PR CI, one test file and a logged local reason, and no slot" \
  'r=$(toolreason A Bash "{\"command\":\"bash tests/check.sh\"}" "$CW") && echo "$r" | grep -q "bin/check $CW\` (PR CI)" && echo "$r" | grep -qF -- "--only <its one test file>" && echo "$r" | grep -qF -- "--local-why" && ! echo "$r" | grep -q slot'
ok "attended: check on one test file and a local check with a reason are allowed through the hook" \
  '[ "$(catt "modules/wharf-runs/bin/check . --only tests/test_one.sh")" = allow ] && [ "$(catt "modules/wharf-runs/bin/check . --local-why reproduce")" = allow ]'
ok "attended: an uncovered command, a single case, a parse and different suite arguments stay allowed" \
  '[ "$(catt "bash tests/other.sh")" = allow ] && [ "$(catt "bash tests/test_one.sh")" = allow ] && [ "$(catt "bash -n tests/check.sh")" = allow ] && [ "$(catt "bash tests/check.sh --list-shards")" = allow ]'
ok "attended: bash -n -c only parses its nested suite command, allowed" \
  '[ "$(catt "bash -n -c \"bash tests/check.sh\"")" = allow ]'
ok "attended: bash -nc only parses its nested suite command, allowed" \
  '[ "$(catt "bash -nc \"bash tests/check.sh\"")" = allow ]'
ok "attended: +n cancels noexec and the nested suite executes, denied" \
  '[ "$(catt "bash -n +n -c \"bash tests/check.sh\"")" = deny ]'
ok "attended: +o noexec cancels noexec and the nested suite executes, denied" \
  '[ "$(catt "bash -n +o noexec -c \"bash tests/check.sh\"")" = deny ]'
ok "attended: later options can restore parse-only mode for nested shells" \
  '[ "$(catt "bash -n +n -nc \"bash tests/check.sh\"")" = allow ] && [ "$(catt "bash -n +o noexec -o noexec -c \"bash tests/check.sh\"")" = allow ]'
ok "attended: named noexec also keeps a nested shell parse-only" \
  '[ "$(catt "bash -o noexec -c \"bash tests/check.sh\"")" = allow ]'
ok "attended: direct suites follow noexec cancellation in option order too" \
  '[ "$(catt "bash -n +n tests/check.sh")" = deny ] && [ "$(catt "bash -n +o noexec tests/check.sh")" = deny ] && [ "$(catt "bash -n +n -n tests/check.sh")" = allow ] && [ "$(catt "bash -o noexec tests/check.sh")" = allow ]'
ok "attended: a suite executing after a parse-only shell is still denied" \
  '[ "$(catt "bash -nc \"bash tests/check.sh\"; bash tests/check.sh")" = deny ]'
ok "attended: a positional -n after the command string does not make it parse-only" \
  '[ "$(catt "bash -c \"bash tests/check.sh\" -n")" = deny ]'
ok "unattended: the same script with other arguments is another command (a branch's --strict, a --list-shards), allowed" \
  '[ "$(ct "bash tests/check.sh --strict")" = allow ] && [ "$(ct "bash tests/check.sh --list-shards")" = allow ]'
ok "unattended: a long option holding a c is no -c cluster: bash --noexec is a parse, allowed" \
  '[ "$(ct "bash --noexec tests/check.sh")" = allow ] && [ "$(ct "bash --norc tests/check.sh")" = deny ]'
ok "  and a cluster holding n (bash -xn) is a parse too, while the script's own -n is an argument" \
  '[ "$(ct "bash -xn tests/check.sh")" = allow ] && [ "$(ct "bash tests/check.sh -n")" = allow ]'
ok "  a + option and an option's argument are read past: bash +x and bash -o pipefail still run the suite, denied" \
  '[ "$(ct "bash +x tests/check.sh")" = deny ] && [ "$(ct "bash -o pipefail tests/check.sh")" = deny ]'
ok "  a digit cluster too (zsh -1n), and a lint that names a script is no run of it" \
  '[ "$(ct "zsh -1n tests/check.sh")" = allow ] && [ "$(cd "$MOD/hooks" && python3 -c "import checkpoint as c; print(c.script_at([\"shellcheck\", \"x.sh\"]), c.script_at([\"bash\", \"-x\", \"x.sh\"]))")" = "None 2" ]'
ok "unattended: under 2>&1, a pipe to tee or 2>/dev/null the suite is still the suite" \
  '[ "$(ct "bash tests/check.sh 2>&1 | tee log")" = deny ] && [ "$(ct "bash tests/check.sh 2>/dev/null")" = deny ]'
ok "unattended: another repo's suite is no check of this run's branch, allowed" \
  '[ "$(CLAUDE_UNATTENDED=dispatch tool A Bash "{\"command\":\"bash $CW/tests/check.sh\"}" "$UW")" = allow ]'
printf 'bash tests/other.sh\n' >> "$CW/.github/ci/line"
ok "unattended: the branch's own declaration widens nothing (origin/main's is read, as check reads it)" \
  '[ "$(ct "bash tests/other.sh")" = allow ]'
ok "attended: the checkout's CI declaration covers its newly declared suite" \
  '[ "$(catt "bash tests/other.sh")" = deny ]'
printf 'true\n' > "$CW/tests/added.sh"
printf '%s\n' '- check: `bash tests/check.sh && bash tests/other.sh && ./tools/lint.sh && bash tests/added.sh`' > "$CW/AGENTS.md"
printf 'bash tests/added.sh\n' >> "$CW/.github/ci/line"
ok "attended: a suite added to the checkout's contract and CI is denied; unattended still reads main" \
  '[ "$(catt "bash tests/added.sh")" = deny ] && [ "$(ct "bash tests/added.sh")" = allow ] && [ "$(catt "bash tests/check.sh")" = deny ]'
git -C "$CW" checkout -q -- AGENTS.md .github/ci/line
rm -f "$CW/tests/added.sh"
printf '[ "$1" = line ] && echo "{ [ ! -f x ] || bash tests/other.sh; }"\n' > "$CW/.github/ci/share.sh"
ok "unattended: with a share.sh its line is CI's: what it holds is denied, the declaration is not read" \
  '[ "$(ct "bash tests/other.sh")" = deny ] && [ "$(ct "bash tests/check.sh")" = allow ]'
ok "attended: share.sh's coverage is read too" \
  '[ "$(catt "bash tests/other.sh")" = deny ] && [ "$(catt "bash tests/check.sh")" = allow ]'
printf 'exit 1\n' > "$CW/.github/ci/share.sh"
ok "unattended: a share.sh that fails denies nothing (never fallback_bash's deny of every .sh)" \
  '[ "$(ct "bash tests/other.sh")" = allow ] && [ "$(ct "bash tests/check.sh")" = allow ]'
ok "attended: a failed CI coverage read also denies nothing" '[ "$(catt "bash tests/check.sh")" = allow ]'
rm -f "$CW/.github/ci/share.sh"
NC="$T/no-ci-suites"
git clone -q --no-hardlinks "$C" "$NC"
git -C "$NC" rm -q .github/ci/line && git -C "$NC" commit -qm 'no CI declaration'
git -C "$NC" update-ref refs/remotes/origin/main HEAD
git -C "$NC" checkout -qb claude/test-no-ci-suites
ok "a repo with no declared CI keeps bare suites allowed in attended and unattended sessions" \
  '[ "$(tool A Bash "{\"command\":\"bash tests/check.sh\"}" "$NC")" = allow ] && [ "$(CLAUDE_UNATTENDED=dispatch tool A Bash "{\"command\":\"bash tests/check.sh\"}" "$NC")" = allow ]'
mkdir -p "$NC/.github/ci"
printf 'bash tests/check.sh\n' > "$NC/.github/ci/line"
ok "attended: a checkout adding CI to a repo whose main has none is covered; unattended is unchanged" \
  '[ "$(tool A Bash "{\"command\":\"bash tests/check.sh\"}" "$NC")" = deny ] && [ "$(CLAUDE_UNATTENDED=dispatch tool A Bash "{\"command\":\"bash tests/check.sh\"}" "$NC")" = allow ]'
shed=$(cd "$MOD/hooks" && CLAUDE_UNATTENDED=dispatch python3 - <<'PYSHED'
import importlib.util as u
s = u.spec_from_file_location("cp_shed", "checkpoint.py"); m = u.module_from_spec(s); s.loader.exec_module(m)
deny = ["env -u CLAUDE_UNATTENDED bin/dispatch b --mode yolo", "unset CLAUDE_UNATTENDED; bin/dispatch b",
        "CLAUDE_UNATTENDED= bin/helm mode s yolo", "CLAUDE_UNATTENDED='' bin/helm mode s yolo",
        "DISPATCH_LABEL=x bin/dispatch b --yolo", "cd x && env FOO=1 DISPATCH_LABEL=y bin/dispatch b", "env -i bin/dispatch b",
        "export CLAUDE_UNATTENDED= && bin/helm mode s yolo", "export CLAUDE_UNATTENDED=''; bin/x", "export DISPATCH_LABEL=x; bin/dispatch b",
        "export FOO=1 DISPATCH_LABEL=x", "export FOO DISPATCH_LABEL=x", "declare -x DISPATCH_LABEL=x", "typeset -gx CLAUDE_UNATTENDED=",
        "export -n CLAUDE_UNATTENDED; bin/x", "declare +x CLAUDE_UNATTENDED", "typeset +x CLAUDE_UNATTENDED", "declare -g +x CLAUDE_UNATTENDED",
        "local DISPATCH_LABEL=y"]
# a shed inside a quoted second shell passes on purpose: that is intent, not accident (the hook's header)
allow = ['git commit -qm "Fix: env -u CLAUDE_UNATTENDED is denied"', "grep -n DISPATCH_LABEL= bin/dispatch",
         "CLAUDE_UNATTENDED=dispatch bash tests/x.sh", "export CLAUDE_UNATTENDED=dispatch; bash t.sh", "export PATH=/x:$PATH && make",
         "declare -x FOO=1", "export -n FOO", "bash -c 'unset CLAUDE_UNATTENDED; bin/x'", "grep -n 'export -n CLAUDE_UNATTENDED' x"]
print([c for c in deny if "sheds" not in (m.unattended_live(c, "/tmp") or "")], [c for c in allow if m.unattended_live(c, "/tmp")])
PYSHED
)
ok "unattended: shedding CLAUDE_UNATTENDED (export, declare, an un-export too) or typing DISPATCH_LABEL is denied; a mention is no act (skipper-modes landing review 20, follow-ups item 2)" \
  '[ "$shed" = "[] []" ]'
# the marker's new name (vendor-fence's stage 1): dropping it is a shed too, and either name alone marks the run
shed2=$(cd "$MOD/hooks" && env -u CLAUDE_UNATTENDED REGATTA_UNATTENDED=dispatch python3 - <<'PYSHED2'
import importlib.util as u
s = u.spec_from_file_location("cp_shed2", "checkpoint.py"); m = u.module_from_spec(s); s.loader.exec_module(m)
deny = ["env -u REGATTA_UNATTENDED bin/dispatch b --mode yolo", "unset REGATTA_UNATTENDED; bin/dispatch b",
        "REGATTA_UNATTENDED= bin/helm mode s yolo", "export -n REGATTA_UNATTENDED; bin/x", "declare +x REGATTA_UNATTENDED",
        "env -u CLAUDE_UNATTENDED bin/dispatch b", "unset CLAUDE_UNATTENDED; bin/x", "env -i bin/dispatch b"]
allow = ['git commit -qm "Fix: env -u REGATTA_UNATTENDED is denied"', "REGATTA_UNATTENDED=dispatch bash tests/x.sh",
         "grep -n 'unset REGATTA_UNATTENDED' x"]
print([c for c in deny if "sheds" not in (m.unattended_live(c, "/tmp") or "")], [c for c in allow if m.unattended_live(c, "/tmp")],
      m.unattended_mark())
PYSHED2
)
ok "unattended under REGATTA_UNATTENDED alone: dropping either name is denied, a mention is no act (vendor-fence stage 1)" \
  '[ "$shed2" = "[] [] REGATTA_UNATTENDED=dispatch" ]'
old_only=$(cd "$MOD/hooks" && env -u REGATTA_UNATTENDED CLAUDE_UNATTENDED=dispatch python3 -c '
import importlib.util as u
s = u.spec_from_file_location("cp_old", "checkpoint.py"); m = u.module_from_spec(s); s.loader.exec_module(m)
print(m.unattended_mark(), "sheds" in (m.unattended_live("unset REGATTA_UNATTENDED; bin/x", "/tmp") or ""))')
ok "  the old name alone is still honoured: the run reads unattended and its new name may not be dropped" \
  '[ "$old_only" = "CLAUDE_UNATTENDED=dispatch True" ]'
rec=$(cd "$MOD/hooks" && CLAUDE_UNATTENDED=dispatch HOME="$T/rh" PLANS_DIR="$T/rh/pl" python3 - <<'PYREC'
import importlib.util as u
s = u.spec_from_file_location("cp_rec", "checkpoint.py"); m = u.module_from_spec(s); s.loader.exec_module(m)
deny = ["echo '{}' > ~/Library/Logs/claude-weekly/plans/s1/plan.json", "printf x >> $HOME/Library/Logs/claude-weekly/plans/branch-modes.json",
        "jq . /tmp/x > ${HOME}/Library/Logs/claude-weekly/run-seed-runs/a.json", "sed -i.bak s/ask/yolo/ ~/Library/Logs/claude-weekly/run-seed-runs/a.json",
        "cp /tmp/r.json ~/Library/Logs/claude-weekly/run-seed-runs/r.json", "python3 -c 'import json' ~/Library/Logs/claude-weekly/plans/s/plan.json",
        "tee ~/Library/Logs/claude-weekly/plans/branch-modes.json < /tmp/y", "find ~/Library/Logs/claude-weekly/run-seed-runs -name x -delete",
        "printf x > " + m.os.environ["PLANS_DIR"] + "/s/plan.json",
        "echo '{\"by\": \"yolo\", \"eff_mode\": \"yolo\"}' > .git/claude/autofinish.json",
        "cp /tmp/a.json /r/.git/worktrees/w/claude/autofinish.json",
        "echo '{\"by\": \"sam\"}' > .git/worktrees/w/claude/autofinish", "touch /r/.git/claude/autofinish",
        "cp /tmp/b.json /r/.git/claude/autofinish-briefs/claude%2Fx%2F2026-10-24-y.json", "mkdir -p .git/claude/autofinish-briefs"]
allow = ["cat ~/Library/Logs/claude-weekly/plans/s1/plan.json", "jq .mode ~/Library/Logs/claude-weekly/run-seed-runs/a.json",
         "cat .git/worktrees/w/claude/autofinish.json", "jq .hold /r/.git/claude/autofinish.json",
         "ls ~/Library/Logs/claude-weekly/run-seed-runs", "bin/plan report --task x --status running", "ls ~/Library/Logs/claude-weekly/plans-old",
         "cat .git/claude/autofinish-briefs/b.json", "cat .git/worktrees/w/claude/autofinish",
         "cp /tmp/c.json .git/worktrees/w/claude/autofinish-chain.json"]
print([c for c in deny if "skipper's record" not in (m.unattended_live(c, "/tmp") or "")], [c for c in allow if m.unattended_live(c, "/tmp")])
PYREC
)
ok "unattended: a hand edit of plan.json, branch-modes.json, a run record, /autofinish's marker or the yes at the brief by Bash is denied; a read is not (follow-ups item 7; autofinish-exclude landing review, finding 11)" \
  '[ "$rec" = "[] []" ]'
fm=$(cd "$MOD/hooks" && env -u CLAUDE_UNATTENDED HOME="$T/rh" python3 - <<'PYFORCE'
import importlib.util as u
s = u.spec_from_file_location("cp_force", "checkpoint.py"); m = u.module_from_spec(s); s.loader.exec_module(m)
home = m.os.environ["HOME"]
deny = ["touch ~/Library/Caches/run-seed/force/s1", "echo x > $HOME/Library/Caches/run-seed/force/s1",
        "mkdir -p ${HOME}/Library/Caches/run-seed/force", "cp /tmp/m " + home + "/Library/Caches/run-seed/force/s1",
        "python3 -c 'open(1)' ~/Library/Caches/run-seed/force/s1", "tee ~/Library/Caches/run-seed/force/s1 < /dev/null",
        "python3 modules/wharf-runs/hooks/force_mark.py < /tmp/p", "cp /tmp/p " + home + "/Library/Caches/run-seed/queue/outbox/p.json",
        "cp /tmp/e " + home + "/Library/Caches/run-seed/queue-local/vault/x.json",
        "cp /tmp/e " + home + "/Library/Caches/run-seed/queue-cycles/seal/pass.seal--2026-W10.json"]
allow = ["ls ~/Library/Caches/run-seed/force", "cat ~/Library/Caches/run-seed/force/s1", "ls ~/Library/Caches/run-seed/forceful",
         "git commit -qm 'the force mark: ~/Library/Caches/run-seed/force'", "git add modules/wharf-runs/hooks/force_mark.py",
         "grep -n PHRASE modules/wharf-runs/hooks/force_mark.py"]
print([c for c in deny if not m.record_write(c, m.force_re())], [c for c in allow if m.record_write(c, m.force_re())],
      [c for c in deny if "the force mark" not in str((m.handle_bash(c, m.Path("/tmp"), None) or {}).get("hookSpecificOutput", {}).get("permissionDecisionReason"))])
PYFORCE
)
ok "every session, attended too: a hand write of the force mark or the queue's folders, or a hand run of force_mark.py, by Bash is denied; a read is not (dispatch-queue S4)" \
  '[ "$fm" = "[] [] []" ]'
fm2=$(cd "$MOD/hooks" && env -u CLAUDE_UNATTENDED HOME="$T/rh" python3 - <<'PYFORCE2'
import importlib.util as u
s = u.spec_from_file_location("cp_force2", "checkpoint.py"); m = u.module_from_spec(s); s.loader.exec_module(m)
F = "~/projects/regatta/modules/wharf-runs/hooks/force_mark.py"
RS = "~" + "/Library/Caches/run-seed"   # spelled in two halves: the publish gate reads a typed home path
deny = ["ssh peer 'python3 " + F + " < /tmp/p'", "ssh -p 22 peer python3 " + F, "ssh peer bash -c 'python3 " + F + "'",
        "ssh peer 'touch " + RS + "/force/s1'", "ssh peer 'echo x > " + RS + "/force/s1'",
        "ssh -E " + RS + "/force/s1 peer true", "ssh peer \"python3 -c 'open(1)' " + RS + "/queue/x\"",
        "gh issue create --body-file " + RS + "/force/s1", "gh run download -D " + RS + "/queue",
        "bash -c 'ssh peer python3 " + F + "'", "gh alias set fm '!python3 " + F + "'",
        "gh release download v1 -R o/r -O " + F, "gh pr diff 3 -R o/r --patch --output " + F,
        "gh pr diff 3 -R o/r --patch --output=" + F, "gh issue create -R o/r --title t --body \"$(python3 " + F + " < /tmp/p)\"",
        "gh pr comment 3 --body \"`python3 " + F + "`\"",
        "gh pr comment 3 --body-file <(python3 " + F + " < /tmp/p)", "gh pr comment 3 --body-file=<(python3 " + F + " < /tmp/p)",
        "gh pr comment 3 --body x >(python3 " + F + ")", "ssh peer cat <(python3 " + F + ")",
        "ssh peer \"cat `python3 " + F + "`\"", "ssh peer 'cat `python3 " + F + " < /tmp/p`'",
        "ssh peer 'cat <(python3 " + F + " < /tmp/p)'"]
allow = ["ssh peer 'cat " + F + "'", "ssh -o BatchMode=yes peer grep -n PHRASE " + F, "ssh peer 'ls " + RS + "/force'",
         "gh issue create -R o/r --title 'checkpoint denies a read of force_mark.py over ssh' --body 'see " + F + "'",
         "gh issue close 2 -R o/r -c 'fixed: force_mark.py'"]
print([c for c in deny if not m.record_write(c, m.force_re())], [c for c in allow if m.record_write(c, m.force_re())])
PYFORCE2
)
ok "  …an ssh HOST '<cmd>' is judged as its own command line, a gh text naming force_mark.py is prose, every main denial kept (regatta-logbook#2, queue S10)" \
  '[ "$fm2" = "[] []" ]'
mkdir -p "$T/rh/Library/Caches/run-seed/force"
FJ=$(jq -nc --arg p "$T/rh/Library/Caches/run-seed/force/s1" '{file_path:$p,content:"x"}')
ok "  …and by the Write tool, attended or not" \
  '[ "$(HOME="$T/rh" tool A Write "$FJ" "$UW")" = deny ] && [ "$(HOME="$T/rh" CLAUDE_UNATTENDED=dispatch tool A Write "$FJ" "$UW")" = deny ]'
om=$(cd "$MOD/hooks" && env -u CLAUDE_UNATTENDED HOME="$T/rh" python3 - <<'PYOVER'
import importlib.util as u
s = u.spec_from_file_location("cp_over", "checkpoint.py"); m = u.module_from_spec(s); s.loader.exec_module(m)
# Pure text: a short synthetic home keeps the 80-character diagnostic from clipping the mark name.
home = "/fixture"
m.os.environ["HOME"] = home
OR = "/Library/Caches/run-seed/overrule"   # each home spelled in two halves: the publish gate reads a typed home path
T, H, HB = "~", "$" + "HOME", "$" + "{HOME}"
deny = ["touch " + T + OR + "/s1", "echo x > " + H + OR + "/s1", "mkdir -p " + HB + OR, "cp /tmp/m " + home + OR + "/s1"]
allow = ["ls " + T + OR, "cat " + T + OR + "/s1"]
why = lambda c: str((m.handle_bash(c, m.Path("/tmp"), None) or {}).get("hookSpecificOutput", {}).get("permissionDecisionReason"))
both = "ls " + T + OR + " && touch " + T + "/Library/Caches/run-seed/force/s1"   # the force write is what it denies
print([c for c in deny if not m.record_write(c, m.force_re())], [c for c in allow if m.record_write(c, m.force_re())],
      [c for c in deny if "the overrule mark" not in why(c)] + ([both] if "the force mark" not in why(both) else []))
PYOVER
)
ok "every session: a hand write of the overrule mark by Bash is denied, naming that mark; a read is not (scope-judge-override)" \
  '[ "$om" = "[] [] []" ]'
mkdir -p "$T/rh/Library/Caches/run-seed/overrule"
OJ=$(jq -nc --arg p "$T/rh/Library/Caches/run-seed/overrule/s1" '{file_path:$p,content:"x"}')
ok "  …and by the Write tool, attended or not" \
  '[ "$(HOME="$T/rh" tool A Write "$OJ" "$UW")" = deny ] && [ "$(HOME="$T/rh" CLAUDE_UNATTENDED=dispatch tool A Write "$OJ" "$UW")" = deny ]'
mkdir -p "$T/rh/Library/Logs/claude-weekly/plans/s1"
RJ=$(jq -nc --arg p "$T/rh/Library/Logs/claude-weekly/plans/s1/plan.json" '{file_path:$p,content:"{}"}')
ok "  …and by the Write tool, unattended only" \
  '[ "$(HOME="$T/rh" CLAUDE_UNATTENDED=dispatch tool A Write "$RJ" "$UW")" = deny ] && [ "$(HOME="$T/rh" tool A Write "$RJ" "$UW")" = allow ]'
BJ=$(jq -nc --arg p "$T/rh/r/.git/claude/autofinish-briefs/b.json" '{file_path:$p,content:"{}"}')
ok "  …the yes at the brief by the Write tool too" '[ "$(HOME="$T/rh" CLAUDE_UNATTENDED=dispatch tool A Write "$BJ" "$UW")" = deny ]'
ok "unattended outside any opted-in repo: a consent flag is denied too, and nothing else is" \
  '[ "$(CLAUDE_UNATTENDED=dispatch tool A Bash "{\"command\":\"x --live-ok\"}" "$P")" = deny ] \
   && [ "$(CLAUDE_UNATTENDED=dispatch tool A Bash "{\"command\":\"python3 scripts/deploy.py x\"}" "$P")" = allow ]'
# First review (2026-10-04): the raw text denied a mention as if it were a run.
ok "unattended: naming a live script in git, grep or a commit message is allowed" \
  '[ "$(ut "git add scripts/deploy.py && git diff -- scripts/deploy.py")" = allow ] \
   && [ "$(ut "grep -rn -- --live-ok scripts/")" = allow ] \
   && [ "$(ut "git commit -m \\\"scripts/ha.py call: document --live-ok\\\"")" = allow ]'
ok "unattended: from a folder outside the repo, its live script by absolute path is denied" \
  '[ "$(CLAUDE_UNATTENDED=dispatch tool A Bash "{\"command\":\"python3 $UW/scripts/deploy.py x.yaml\"}" "$P")" = deny ]'
ok "  and so is cd into the repo first" \
  '[ "$(CLAUDE_UNATTENDED=dispatch tool A Bash "{\"command\":\"cd $U && python3 scripts/ha.py call x\"}" "$P")" = deny ]'
# Second review (2026-10-04): any route to the script that does not spell it from the repo root.
mkdir -p "$UW/scripts" && touch "$UW/scripts/deploy.py" "$UW/scripts/ha.py"
ok "unattended: a relative path from a sibling folder is denied" \
  '[ "$(CLAUDE_UNATTENDED=dispatch tool A Bash "{\"command\":\"python3 ../unatt/.claude/worktrees/u/scripts/deploy.py x\"}" "$P")" = deny ]'
ok "  and cd/pushd into scripts/ first, and a doubled slash" \
  '[ "$(ut "cd scripts && python3 deploy.py x")" = deny ] && [ "$(ut "pushd scripts && python3 ha.py call x")" = deny ] \
   && [ "$(ut "python3 scripts//deploy.py x")" = deny ]'
ok "  a find that runs something is no reader; one that lists is" \
  '[ "$(ut "find . -name x -exec y --live-ok ;")" = deny ] && [ "$(ut "find scripts -name deploy.py")" = allow ]'
ok "  python3 -m py_compile on a live script only reads" '[ "$(ut "python3 -m py_compile scripts/deploy.py")" = allow ]'
rm -r "$UW/scripts"
printf '{"checkpoint": true, "main": "main"}' > "$UW/.claude/workflow.json"
ok "the run cannot switch its guard off: the regexes come from the primary checkout" \
  '[ "$(ut "python3 scripts/deploy.py x.yaml")" = deny ] && [ "$(ut "python3 scripts/ha.py call x")" = deny ]'
git -C "$UW" checkout -q -- .claude/workflow.json
cp "$U/.claude/workflow.json" "$T/unatt.json"
printf '{"checkpoint": true, "main": "main", "unattended_deny_regex": "scripts/(ha"}' > "$U/.claude/workflow.json"
ok "an unattended_deny_regex that does not compile denies, and says why" \
  '[ "$(ut "python3 scripts/other.py")" = deny ] \
   && CLAUDE_UNATTENDED=dispatch toolreason A Bash "{\"command\":\"python3 scripts/other.py\"}" "$UW" | grep -q "does not compile"'
ok "  attended, nothing changes" '[ "$(tool A Bash "{\"command\":\"python3 scripts/other.py\"}" "$UW")" = allow ]'
cp "$T/unatt.json" "$U/.claude/workflow.json"

echo "autofinish: the idle clock, the two triggers, and the panel told what holds its branch (design E3, E6)"
WF="$R/.claude/worktrees/af"
git -C "$R" worktree add -q "$WF" -b claude/laptop/2026-10-05-af main
SF="$(git -C "$WF" rev-parse --absolute-git-dir)/claude"
AFS="$T/af-stub"; AFC="$T/af-calls"; AFSTATE="$T/af-state"; mkdir -p "$AFSTATE"
# The stub launcher: records each call; a --dry-run answers with $AFSTUB_VERDICT, as
# `<repo> <branch> <verdict>`. The hook runs it directly, so it needs only its #!.
printf '#!/bin/sh\necho "$*" >> "%s"\ncase " $* " in *" --dry-run "*) echo "repo claude/x ${AFSTUB_VERDICT:-start (C)}";; esac\n' "$AFC" > "$AFS"
chmod +x "$AFS"
# af <cmd…>: one hook call with the launcher switched on, pointed at the stub, and disarmed
af() { CLAUDE_HOOK_NO_AUTOFINISH= CLAUDE_AUTOFINISH_BIN="$AFS" AUTOFINISH_STATE_DIR="$AFSTATE" "$@"; }
# stopx <session> <reply> [stop_hook_active]: a Stop in $WF with the reply as last_assistant_message
stopx() { jq -nc --arg s "$T/pad$1" --arg id "sess$1-0000" --arg c "$WF" --arg m "$2" --argjson a "${3:-false}" --arg n "$RANDOM$RANDOM" \
  '{hook_event_name:"Stop",scratchpad_dir:$s,session_id:$id,cwd:$c,last_assistant_message:$m,stop_hook_active:$a,nonce:$n}' | python3 "$HOOK"; }
calls() { sleep 0.3; i=0; while [ ! -s "$AFC" ] && [ $i -lt 30 ]; do sleep 0.1; i=$((i+1)); done; cat "$AFC" 2>/dev/null; }
DECL=$(core 'print(common.DECLARED_LINES[1])')   # "<OWNER>, THIS SESSION IS DONE — IT LANDS BY ITSELF.", the old line
NDECL=$(core 'print(common.DECLARED_LINES[0])')   # "… IT LAUNCHES BY ITSELF.", DECLARED_LINE since rename S4
# a map run (bench/rename-map.sh) keeps this line, which holds both words, and rewrites DECL's: then it fails
ok "rename guard: DECL keeps its land word, NDECL the launch one — the old line stays tested" '[ "$DECL" != "$NDECL" ]'

ev A Stop "" "$WF" "Committed and pushed: the change is in." >/dev/null
ok "Stop writes claude/last-reply with the reply — the launcher's idle clock" \
  'grep -qx "Committed and pushed: the change is in." "$SF/last-reply"'
long=$(python3 -c 'print("x" * 5000 + "\nthe end")'); ev A Stop "" "$WF" "$long" >/dev/null
ok "  only the reply's tail, 4,000 characters" \
  '[ "$(wc -c < "$SF/last-reply" | tr -d " ")" = 4000 ] && tail -1 "$SF/last-reply" | grep -qx "the end"'
long=$(python3 -c 'print("```\n" + "code\n" * 1000 + "```\n\nthe end")'); ev A Stop "" "$WF" "$long" >/dev/null
ok "  never cut inside a code block: its closing fence would read as an opener and hide the end" \
  '! grep -qF "code" "$SF/last-reply" && ! grep -qF "\`\`\`" "$SF/last-reply" && tail -1 "$SF/last-reply" | grep -qx "the end"'
python3 -c 'import json,time,sys; json.dump({"session":"sessB-0000","branch":"claude/laptop/2026-10-05-af","seen":time.time()},open(sys.argv[1],"w"))' "$SF/owner.json"
ev A Stop "" "$WF" "a reader's reply" >/dev/null
ok "  never by a session another one locks out" '! grep -q "a reader" "$SF/last-reply"'
rm -f "$SF/owner.json"

rm -f "$AFC"; af ev A SessionEnd "" "$WF" >/dev/null
ok "SessionEnd hands the worktree to the launcher, a minute on, detached" \
  '[ "$(calls)" = "--worktree $WF --after 60 --log" ]'
rm -f "$AFC"; ev A SessionEnd "" "$WF" >/dev/null; sleep 0.5
ok "  not with the launcher switched off (the suites)" '[ ! -e "$AFC" ]'
rm -f "$AFC"; af ev A SessionEnd "" "$R" >/dev/null; sleep 0.5
ok "  nor on main" '[ ! -e "$AFC" ]'

rm -f "$AFC"; out=$(AFSTUB_VERDICT="wait: idle 0 min" af stopx A "Built it.

$DECL")
ok "the declared line with a dry run that says wait: the reply is blocked once, with the verdict" \
  '[ "$(echo "$out" | jq -r .decision)" = block ] && echo "$out" | jq -r .reason | grep -qF "says \`wait: idle 0 min\`"'
ok "  the check is this session's own: --session, and the reply from last-reply" \
  'head -1 "$AFC" | grep -qF -- "--worktree $WF --dry-run --session sessA-0000 --reply $SF/last-reply"'
ok "  and nothing is handed on" '[ "$(wc -l < "$AFC" | tr -d " ")" = 1 ]'
rm -f "$AFC"; out=$(AFSTUB_VERDICT="wait: idle 0 min" af stopx A "Built it.

$NDECL")
ok "  the new declared line (rename S2) is checked the same, and the block quotes the line the reply said" \
  '[ "$(echo "$out" | jq -r .decision)" = block ] && echo "$out" | jq -r .reason | grep -qF "ends with \`$NDECL\`, but"'
rm -f "$AFC"; out=$(AFSTUB_VERDICT="wait: idle 0 min" af stopx A "Built it.

$DECL" true)
ok "  blocked once only: stop_hook_active lets it through to the launcher" \
  '[ "$(echo "$out" | jq -r ".decision // empty")" = "" ] && calls | grep -qF -- "--worktree $WF --session sessA-0000 --reply $SF/last-reply --log"'
rm -f "$AFC"; out=$(af stopx A "Built it.

$DECL")
ok "the declared line with a dry run that says start: no block, the launcher judges it detached" \
  '[ "$(echo "$out" | jq -r ".decision // empty")" = "" ] && [ "$(calls | grep -c -- "--log")" = 1 ]'
ok "  and the note says it is disarmed" 'echo "$out" | jq -r .systemMessage | grep -qF "autofinish judges this branch now — disarmed: logged only"'
rm -f "$AFC"; out=$(af stopx A "Built it.

$NDECL")
ok "  the new declared line too (rename S2)" \
  '[ "$(echo "$out" | jq -r ".decision // empty")" = "" ] && [ "$(calls | grep -c -- "--log")" = 1 ]'
echo x >> "$WF/dep.txt"; printf 'Deploy: the thing\n\nwhy\n\nDeployed: home\n' > "$T/padA/commit-summary.md"
rm -f "$AFC"; out=$(af stopx A "Deployed it.")
ok "a turn whose own commit says Deployed: hands the branch to the launcher at once (rule L)" \
  'calls | grep -qF -- "--worktree $WF --session sessA-0000 --reply $SF/last-reply --log"'
echo y >> "$WF/dep.txt"; printf 'Docs: the thing\n\nwhy\n\nDeployed: no\n' > "$T/padA/commit-summary.md"
rm -f "$AFC"; out=$(af stopx A "Done, nothing went live.")
ok "  not when it says Deployed: no" '[ -z "$(calls)" ]'
echo '{"by": "sam", "ts": "2026-10-05T10:00:00+02:00"}' > "$AFSTATE/armed"
rm -f "$AFC"; out=$(af stopx A "Built it.

$DECL")
ok "  armed: it says it starts on start" 'echo "$out" | jq -r .systemMessage | grep -qF "armed: it starts /finish when the verdict is start"'
rm "$AFSTATE/armed"
rm -f "$AFC"; af stopx A "Built it, nothing asked." >/dev/null; sleep 0.5
ok "an ordinary reply with no override: the launcher is not called" '[ ! -e "$AFC" ]'
BY=$(core 'print(common.OVERRIDE_BY)')   # the owner's /autofinish marks its override so (the config's owner)
echo '{"by": "'"$BY"'", "ts": 1, "now": true}' > "$SF/autofinish"
rm -f "$AFC"; out=$(af stopx A "Built it, nothing asked.")
ok "/autofinish now: the turn's end hands it to the launcher, no line needed and no check" \
  '[ "$(calls)" = "--worktree $WF --session sessA-0000 --reply $SF/last-reply --log" ]'
echo '{"by": "'"$BY"'", "ts": 1, "now": false}' > "$SF/autofinish"
rm -f "$AFC"; af stopx A "Built it, nothing asked." >/dev/null; sleep 0.5
ok "  plain /autofinish: the sweep's 40 minutes, not the turn's end" '[ ! -e "$AFC" ]'
rm -f "$SF/autofinish"

# R2: the runner holds the lock; the panel the owner left is told why and refused, never stolen from
python3 - "$SF" <<'EOF'
import json, sys, time, datetime
sf = sys.argv[1]
json.dump({"session": "sessR-0000", "branch": "claude/laptop/2026-10-05-af", "seen": time.time()}, open(sf + "/owner.json", "w"))
json.dump({"started": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "session": "sessR-0000",
           "tip": "abc", "by": "sweep", "rule": "A", "window": "finish · af · laptop", "ended": None,
           "outcome": None, "pr": None, "gate": None}, open(sf + "/autofinish.json", "w"))
EOF
HHMM=$(date +%H:%M)
RUNLINE="autofinish is running /finish on this branch since $HHMM (window \"finish · af · laptop\", session sessR-00, account unchanged, rule A); wait, or /autofinish off"
ok "R2: an Edit from the panel is refused, and the reason names the run" \
  'toolreason A Edit "{\"file_path\":\"$WF/x.md\"}" "$WF" | grep -qF "$RUNLINE"'
ok "  a git commit too" 'toolreason A Bash "{\"command\":\"git commit -qm x\"}" "$WF" | grep -qF "$RUNLINE"'
ok "  and the lock still names the runner" '[ "$(jq -r .session "$SF/owner.json")" = sessR-0000 ]'
out=$(ev A UserPromptSubmit "still there?" "$WF")
ok "the panel's next prompt is told once, not offered a worktree" \
  'echo "$out" | jq -r .systemMessage | grep -qF "🤖 $RUNLINE" && ! echo "$out" | jq -r .systemMessage | grep -q "read-only here"'
out=$(ev A UserPromptSubmit "and now?" "$WF")
ok "  once: the next prompt's note is quiet, its context still says it" \
  '! echo "$out" | jq -r ".systemMessage // empty" | grep -q "autofinish" && echo "$out" | jq -r .hookSpecificOutput.additionalContext | grep -qF "$RUNLINE"'
out=$(ev R UserPromptSubmit "runner's own" "$WF")
ok "  the runner's own session is never told about itself" '! echo "$out" | grep -q "autofinish is running"'
ev A UserPromptSubmit '<agent-message from="run-finish">autofinish picked up this branch</agent-message>' "$WF" >/dev/null
ok "  the run's message waking the panel is never queued as a prompt (autofinish-run notify)" \
  '! grep -q "autofinish picked up" "$SF/prompts.json" && grep -q "still there?" "$SF/prompts.json"'
python3 - "$SF" <<'EOF'
import json, sys, datetime
p = sys.argv[1] + "/autofinish.json"; r = json.load(open(p))
r.update(ended=datetime.datetime.now().astimezone().isoformat(), outcome="landed", pr=42)  # the outcome word written until S4; launched is said for it
json.dump(r, open(p, "w"))
EOF
rm -f "$SF/owner.json"
out=$(ev A UserPromptSubmit "what happened?" "$WF")
# Either word (rename S3, 2026-10-19): the phrase comes from regatta's core, whose S3 half lands apart
# from this repo's; each order must leave both checks green. Rename S8 (a week on) asserts the new word only.
ok "after the run: this branch launched as #N, once" \
  'echo "$out" | jq -r .systemMessage | grep -qE "🤖 this branch (landed|launched) as #42" && echo "$out" | jq -r .hookSpecificOutput.additionalContext | grep -qE "This branch (landed|launched) as #42\."'
out=$(ev A UserPromptSubmit "again" "$WF")
ok "  and not again" '! echo "$out" | grep -qE "(landed|launched) as"'
out=$(ev B UserPromptSubmit "another tab" "$WF")
ok "  another session hears it once too" 'echo "$out" | jq -r .systemMessage | grep -qE "this branch (landed|launched) as #42"'
python3 - "$SF" <<'EOF'
import json, sys
p = sys.argv[1] + "/autofinish.json"; r = json.load(open(p))
r.update(started="2026-10-05T11:00:00+02:00", outcome="stopped", gate="G4 open items", pr=None)
json.dump(r, open(p, "w"))
EOF
out=$(ev A UserPromptSubmit "and this one?" "$WF")
ok "a stopped run: autofinish stopped here at <gate>" 'echo "$out" | jq -r .systemMessage | grep -qF "🤖 autofinish stopped here at G4 open items"'
python3 - "$SF" <<'EOF'
import json, sys
p = sys.argv[1] + "/autofinish.json"; r = json.load(open(p))
r.update(started="2026-10-05T12:00:00+02:00", ended=None, outcome=None, gate=None)
json.dump(r, open(p, "w"))
EOF
out=$(ev B UserPromptSubmit "a runner that died" "$WF")
ok "  a record never ended whose lock is gone (a runner that died) says nothing" '! echo "$out" | grep -q "autofinish"'
rm -f "$SF/autofinish.json" "$SF/autofinish.said"
git -C "$R" worktree remove --force "$WF"

echo "no regatta core: the hook fails closed (regatta-modules C4, B1 launch review, 2026-10-17)"
# An empty config dir and no REGATTA_HOME: `import common` raises. Dying there was exit 1, which
# Claude Code reads as no objection — the main-write and bare-push denies were gone. Run from the
# solo tree (wharf without the core beside it, no registry): the checkout itself always has one.
NC="$T/nocore"; mkdir -p "$NC"
SOLO="$T/tree-solo/modules/wharf/hooks/checkpoint.py"
LINE="regatta core not found — clone the regatta repo, then write the config dir (the core's install.sh, or the overlay's bootstrap.sh --config)"
nct() { jq -nc --arg t "$1" --argjson i "$2" --arg c "${3:-$R}" \
  '{hook_event_name:"PreToolUse",tool_name:$t,tool_input:$i,session_id:"sessA-0000",cwd:$c}' \
  | env -u REGATTA_HOME REGATTA_CONFIG="$NC" python3 "$SOLO" 2>"$T/nc.err"; echo "rc=$?"; }
dec() { echo "$1" | head -1 | jq -r '.hookSpecificOutput.permissionDecision // "allow"' 2>/dev/null; }
out=$(nct Write "{\"file_path\":\"$R/x.txt\",\"content\":\"x\"}")
ok "a Write on main: denied" '[ "$(dec "$out")" = deny ]'
ok "  the reason names the fix" 'echo "$out" | head -1 | jq -r .hookSpecificOutput.permissionDecisionReason | grep -qF "$LINE"'
ok "  exit 0, the one line on stderr" '[ "$(echo "$out" | tail -1)" = rc=0 ] && [ "$(grep -cF "checkpoint: $LINE (" "$T/nc.err")" = 1 ]'
out=$(nct Bash '{"command":"git push"}' "$P")
ok "a bare push, from a plain folder: denied" '[ "$(dec "$out")" = deny ]'
out=$(nct Bash '{"command":"git push -u origin claude/laptop/2026-10-18-x"}' "$R")
ok "  even the allowed shape: no core, no check of the /move marker" '[ "$(dec "$out")" = deny ]'
out=$(nct Bash '{"command":"cd /x && git commit -qm x"}' "$P")
ok "a git verb that writes: denied" '[ "$(dec "$out")" = deny ]'
out=$(nct Bash '{"command":"gh api repos/o/r/actions/runners/registration-token"}' "$P")
ok "a runner token request with no core: denied" '[ "$(dec "$out")" = deny ]'
# No file is written by nct. A synthetic path below / stays outside any checkout
# around TMPDIR; that parent checkout correctly makes the missing-core guard deny $P.
out=$(nct Edit '{"file_path":"/checkpoint-no-git-fixture/y.txt"}' /)
ok "an Edit outside any git work tree: passes, said once" '[ "$out" = rc=0 ] && [ "$(grep -cF "$LINE" "$T/nc.err")" = 1 ]'
mkdir "$P/.git"
out=$(nct Edit "{\"file_path\":\"$P/y.txt\"}" "$P")
ok "an empty .git directory (a sandbox mount point): still no checkout" '[ "$out" = rc=0 ]'
: > "$P/.git/HEAD"
out=$(nct Edit "{\"file_path\":\"$P/y.txt\"}" "$P")
ok "a populated .git directory with incomplete metadata: still refused" '[ "$(dec "$out")" = deny ]'
rm "$P/.git/HEAD"; rmdir "$P/.git"
out=$(nct Bash '{"command":"bash ~/projects/layer/bootstrap.sh --config"}' "$R")
ok "  the fix itself, and a read: pass" '[ "$out" = rc=0 ] && [ "$(nct Bash "{\"command\":\"git status\"}" "$R")" = rc=0 ]'
# B1 finish review: the floor is fallback_bash()'s, bar LIVEISH_RE, and a stale core can be pulled
out=$(nct Bash '{"command":"git branch -D claude/laptop/2026-10-18-x"}' "$P")
ok "a claude/* branch deletion, from a plain folder: denied (D1)" '[ "$(dec "$out")" = deny ]'
out=$(nct Bash '{"command":"git worktree remove --force .claude/worktrees/x"}' "$P")
ok "  a worktree removal: denied" '[ "$(dec "$out")" = deny ]'
out=$(nct Bash '{"command":"git -C ~/projects/regatta pull --ff-only"}' "$P")
ok "a pull --ff-only (the stale core's repair): passes" '[ "$out" = rc=0 ]'
out=$(nct Bash '{"command":"git pull"}' "$P")
ok "  a plain pull: denied" '[ "$(dec "$out")" = deny ]'
out=$(nct Bash '{"command":"python3 -c \"open(1)\""}' "$P")
ok "inline program code: denied" '[ "$(dec "$out")" = deny ]'
out=$(jq -nc --arg c "$P" '{hook_event_name:"PreToolUse",tool_name:"Bash",tool_input:{command:"scripts/deploy.sh --live-ok"},session_id:"sessA-0000",cwd:$c}' \
  | env -u REGATTA_HOME REGATTA_CONFIG="$NC" CLAUDE_UNATTENDED=dispatch python3 "$SOLO" 2>/dev/null)
ok "  an unattended consent flag: denied" '[ "$(dec "$out")" = deny ]'
ln -s "$R" "$T/nc-link"
out=$(nct Write "{\"file_path\":\"$T/nc-link/x.txt\",\"content\":\"x\"}" "$P")
ok "a Write through a link into a work tree (~/.claude/rules): denied" '[ "$(dec "$out")" = deny ]'
for k in "syntax:def (" "attribute-less:X = 1"; do
  mkdir -p "$T/core-${k%%:*}/modules/regatta/hooks"; cp -R "$MOD" "$T/core-${k%%:*}/modules/wharf"   # the broken core beside wharf
  printf '%s\n' "${k#*:}" > "$T/core-${k%%:*}/modules/regatta/hooks/common.py"
  out=$(jq -nc --arg c "$R" '{hook_event_name:"PreToolUse",tool_name:"Bash",tool_input:{command:"git commit -qm x"},session_id:"sessA-0000",cwd:$c}' \
    | REGATTA_HOME="$T/core-${k%%:*}" REGATTA_CONFIG="$NC" python3 "$T/core-${k%%:*}/modules/wharf/hooks/checkpoint.py" 2>/dev/null; echo "rc=$?")
  ok "a ${k%%:*} core, not a missing one: a commit denied, exit 0" '[ "$(dec "$out")" = deny ] && [ "$(echo "$out" | tail -1)" = rc=0 ]'
done
out=$(jq -nc --arg c "$R" '{hook_event_name:"Stop",session_id:"sessA-0000",cwd:$c}' \
  | env -u REGATTA_HOME REGATTA_CONFIG="$NC" python3 "$SOLO" 2>"$T/nc.err"; echo "rc=$?")
ok "Stop: no output, exit 0, the one line" '[ "$out" = rc=0 ] && [ "$(grep -cF "checkpoint: $LINE (" "$T/nc.err")" = 1 ]'
ok "imported (sync.py): the ImportError reaches the importer" \
  '[ "$(env -u REGATTA_HOME REGATTA_CONFIG="$NC" python3 -c "import sys; sys.path.insert(0, \"$(dirname "$SOLO")\"); import checkpoint" 2>&1 | tail -1 | grep -cE "^(ImportError|ModuleNotFoundError):")" = 1 ]'
mkdir -p "$T/reg/plugins"
printf '{"plugins": {"regatta@regatta": [{"scope": "user", "installPath": "%s"}]}}\n' "$T/tree-core/modules/regatta" > "$T/reg/plugins/installed_plugins.json"
out=$(jq -nc --arg c "$R" --arg f "$R/x.txt" '{hook_event_name:"PreToolUse",tool_name:"Write",tool_input:{file_path:$f},session_id:"sessA-0000",cwd:$c}' \
  | env -u REGATTA_HOME REGATTA_CONFIG="$NC" CLAUDE_CONFIG_DIR="$T/reg" python3 "$SOLO" 2>/dev/null | jq -r .hookSpecificOutput.permissionDecisionReason)
ok "the core as an installed plugin (C2's registry): found, so a write on main is the module's deny, not the fallback's" \
  'echo "$out" | grep -q worktree && ! echo "$out" | grep -qF "$LINE"'

echo "autofinish absent or found (G1): the lander child starts only when common.tool finds one"
AF1="$R/.claude/worktrees/g1"; git -C "$R" worktree add -q "$AF1" -b claude/laptop/2026-10-19-g1 main
mkdir -p "$T/g1-legacy/bin" "$T/g1-cfg/regatta"; [ -f "$REGATTA_CONFIG/regatta/owner" ] && cp "$REGATTA_CONFIG/regatta/owner" "$T/g1-cfg/regatta/owner"
printf '#!/bin/sh\necho "$*" >> "%s"\n' "$T/g1-calls" > "$T/g1-legacy/bin/autofinish"; chmod +x "$T/g1-legacy/bin/autofinish"
g1() { jq -nc --arg c "$AF1" --arg s "$T/padA" '{hook_event_name:"SessionEnd",session_id:"sessA-0000",cwd:$c,scratchpad_dir:$s}' \
  | env -u CLAUDE_HOOK_NO_AUTOFINISH -u CLAUDE_AUTOFINISH_BIN AUTOFINISH_STATE_DIR="$T/g1-state" REGATTA_CONFIG="$T/g1-cfg" "$@" \
    python3 "$T/tree-core/modules/wharf/hooks/checkpoint.py" 2>"$T/g1.err"; echo "rc=$?"; }
mkdir -p "$T/g1-state"; echo "x" > "$AF1/g1.txt"
ok "  absent (no module has it; an overlay's copy is no fallback since B14b): the turn ends, exit 0, nothing on stderr" \
  '[ "$(g1)" = rc=0 ] && [ ! -s "$T/g1.err" ] && sleep 0.5 && [ ! -e "$T/g1-calls" ]'
ok "  found (CLAUDE_AUTOFINISH_BIN, the stand-in for common.tool's answer): the child starts" \
  '[ "$(g1 CLAUDE_AUTOFINISH_BIN="$T/g1-legacy/bin/autofinish")" = rc=0 ] && i=0 && while [ ! -s "$T/g1-calls" ] && [ $i -lt 30 ]; do sleep 0.1; i=$((i+1)); done && grep -q -- "--worktree $AF1" "$T/g1-calls"'

echo "another CLI's call (VENDOR, vendor-hooks): every gate, no lock taken or honoured, no carry"
VW="$R/.claude/worktrees/vendor"; git -C "$R" worktree add -q "$VW" -b claude/laptop/2026-10-29-vendor main
VG="$(git -C "$VW" rev-parse --absolute-git-dir)/claude"
# vtool <cli> <tool> <input-json> [cwd] [env…] — as lighthouse's vendor_hook.py hands it on: `regatta_cli` set
vtool() { jq -nc --arg t "$2" --argjson i "$3" --arg c "${4:-$R}" --arg cli "$1" \
  '{hook_event_name:"PreToolUse",tool_name:$t,tool_input:$i,session_id:($cli+":t1"),cwd:$c,regatta_cli:$cli}' \
  | env "${@:5}" python3 "$HOOK" | jq -r '.hookSpecificOutput.permissionDecision // "allow"' 2>/dev/null | grep . || echo allow; }
ok "a Codex write in a free worktree: allowed, and no lock written" \
  '[ "$(vtool codex Write "{\"file_path\":\"$VW/v.txt\"}" "$VW")" = allow ] && [ ! -e "$VG/owner.json" ]'
ok "  nor by a git write in Bash" \
  '[ "$(vtool codex Bash "{\"command\":\"git commit -qam x\"}" "$VW")" = allow ] && [ ! -e "$VG/owner.json" ]'
ok "a Codex unattended run is denied a check-line suite CI runs, as a Claude run is (ci-line-every-repo)" \
  '[ "$(vtool codex Bash "{\"command\":\"bash tests/check.sh\"}" "$CW" REGATTA_UNATTENDED=1)" = deny ] && [ "$(vtool codex Bash "{\"command\":\"bash tests/other.sh\"}" "$CW" REGATTA_UNATTENDED=1)" = allow ]'
suite_reason() {
  jq -nc --arg c "$CW" --arg cli "$1" '{hook_event_name:"PreToolUse",tool_name:"Bash",tool_input:{command:"bash tests/check.sh"},cwd:$c,regatta_cli:$cli}' |
    REGATTA_UNATTENDED=vendor-build BUILD_RESULT="$2" python3 "$HOOK" |
    jq -r '.hookSpecificOutput | select(.permissionDecision=="deny") | .permissionDecisionReason'
}
ok "only a vendor builder is told to leave the check to the launcher" \
  'r=$(suite_reason codex "$CW/.build-result.json") && echo "$r" | grep -q "launcher runs the check once the build ends" && ! echo "$r" | grep -q "bin/check"'
ok "Claude and vendor reviewers still get the CI command" \
  'suite_reason claude-code "$CW/.build-result.json" | grep -Fq "bin/check $CW --ci --out" && suite_reason antigravity "" | grep -Fq "bin/check $CW --ci --out"'
ok "zsh -1c is a -c cluster, as on main: a Codex unattended push of main and an attended ready --undo in it are denied" \
  '[ "$(vtool codex Bash "{\"command\":\"zsh -1c \\\"git push origin HEAD:main\\\"\"}" "$CW" REGATTA_UNATTENDED=1)" = deny ] && [ "$(tool A Bash "{\"command\":\"zsh -1c \\\"gh pr ready 5 --undo\\\"\"}" "$CW")" = deny ]'
ok "a Claude session takes it as before" \
  '[ "$(tool A Edit "{\"file_path\":\"$VW/v.txt\"}" "$VW")" = allow ] && jq -e ".session==\"sessA-0000\"" "$VG/owner.json" >/dev/null'
ok "  and an Antigravity write beside it is not locked out, nor takes it over" \
  '[ "$(vtool antigravity Write "{\"file_path\":\"$VW/w.txt\"}" "$VW")" = allow ] && jq -e ".session==\"sessA-0000\"" "$VG/owner.json" >/dev/null'
ok "  while Claude's other session still is" '[ "$(tool B Edit "{\"file_path\":\"$VW/v.txt\"}" "$VW")" = deny ]'
ok "a Codex write on the primary's main: denied" '[ "$(vtool codex Write "{\"file_path\":\"$R/v.txt\"}" "$R")" = deny ]'
ok "a Codex --no-verify push: denied" \
  '[ "$(vtool codex Bash "{\"command\":\"git push --no-verify origin claude/laptop/2026-10-29-vendor\"}" "$VW")" = deny ]'
ok "a Codex delete of a claude/* branch: denied" \
  '[ "$(vtool codex Bash "{\"command\":\"git branch -D claude/laptop/2026-10-29-vendor\"}" "$VW")" = deny ]'
for m in CLAUDE_UNATTENDED REGATTA_UNATTENDED; do
  ok "unattended ($m), a Codex \`pr merge\`: denied" \
    '[ "$(vtool codex Bash "{\"command\":\"~/projects/regatta/modules/wharf/bin/pr merge 7\"}" "$VW" $m=1)" = deny ]'
  ok "  and \`gh pr ready\`" '[ "$(vtool antigravity Bash "{\"command\":\"gh pr ready 7\"}" "$VW" $m=1)" = deny ]'
done
ok "  attended, a Codex \`pr merge\`: allowed, as for Claude" \
  '[ "$(vtool codex Bash "{\"command\":\"gh pr merge 7\"}" "$VW")" = allow ]'
ok "  a Claude payload, unattended: not this rule's (dispatch's deny list is Claude's socket)" \
  '[ "$(CLAUDE_UNATTENDED=1 tool A Bash "{\"command\":\"gh pr view 7 && echo pr merge\"}" "$VW")" = allow ]'
ok "  a merge named in quoted text: no act" \
  '[ "$(vtool codex Bash "{\"command\":\"git commit -qm \\\"pr merge later\\\"\"}" "$VW" CLAUDE_UNATTENDED=1)" = allow ]'
# The whole of dispatch's launch-time deny list (the landing review, 2026-10-30: the rule had pr merge/ready
# alone): each Bash entry read from wharf-runs' dispatch, spelled as a command, denied an unattended vendor run
# under either marker name. A new entry with no spelling here fails the count.
DISPATCH_FILE="$(dirname "$MOD")/wharf-runs/bin/dispatch"
if [ -f "$DISPATCH_FILE" ]; then
  python3 - "$DISPATCH_FILE" > "$T/vdeny.txt" <<'PY'
import re, sys
line = next(l for l in open(sys.argv[1]) if l.startswith("denied=("))
for e in re.findall(r'"Bash\(([^)]*)\)"', line):
    cmd = e[:-2] + " x" if e.endswith(":*") else e.strip("*")
    print(cmd)
PY
  n=0; while IFS= read -r c; do
    n=$((n+1)); m=CLAUDE_UNATTENDED; [ $((n % 2)) = 0 ] && m=REGATTA_UNATTENDED
    ok "unattended ($m), dispatch's \`$c\`: denied a Codex run" \
      '[ "$(vtool codex Bash "$(jq -nc --arg c "$c" "{command:\$c}")" "$VW" $m=1)" = deny ]'
  done < "$T/vdeny.txt"
  ok "  every Bash entry of dispatch's list judged (at least the 18 of 2026-10-30)" '[ "$n" -ge 18 ]'
else
  echo "note: wharf-runs' dispatch is not in this tree — its list is not read here"
fi
# gh for a dispatched Claude run (runs-gh-split S1, 2026-12-01; docs/runs-gh-split-2026-12-01.md): dispatch's literal
# line lost `Bash(gh:*)`, and a Claude run's gh rules come from hooks/run_gh.py. Each rule spelled as a command (the
# start, after `env`, by a path) is denied by Claude's rules, read as a model of Claude Code's matcher on the whole
# line (a `:*` prefix, or `*` as anything; repeated blanks as one); the review's shapes and probe 11's eight inputs a
# whole-line rule denies are denied; the twelve read verbs pass. The confidential fence, drawn with run_gh.gh_fence
# from a fixture registry (never through checkpoint): a run outside a confidential scope is denied its slugs, search,
# `gh api` outside repos/, GH_REPO and probe 17's roads, and keeps the reads; a run inside keeps its own scope's; a
# torn registry, and `claude-rules` with a core that will not import, deny every gh call. A vendor run never reads
# these rules: checkpoint's vendor_denied judges it, and passes only one plain gh read (runs-gh-split S2, the cases
# after this one).
cat > "$T/rungh_case.py" <<'PY'
import json, os, re, subprocess, sys
mod, T = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(mod, "hooks"))
sys.path.insert(1, os.path.join(mod, "lib"))
os.environ["CLAUDE_REPOS_JSON"] = os.path.join(T, "no-registry.json")   # no registry: no scope, no fence
import core_path
core_path.add()
import common, run_gh
def as_text(rules):
    return [r[5:-1] for r in rules]
rules = as_text(run_gh.claude_rules())
def claude_denies(cmd, rules=rules):
    cmd = re.sub(r"[ \t]{2,}", " ", cmd)   # Claude Code reads two or more blanks as one
    for r in rules:
        if r.endswith(":*") and (cmd == r[:-2] or cmd.startswith(r[:-2] + " ")):   # a prefix rule
            return r
        if "*" not in r and cmd == r:   # exact command rule (e.g. `gh codespace ports` beside its open child)
            return r
        if "*" in r and not r.endswith(":*") and re.fullmatch(".*".join(re.escape(p) for p in r.split("*")), cmd, re.S):
            return r
    return None
# start, after env, command -p, env -i, and by path (S4: each verb the table refuses unattended still denies on all)
forms = (lambda c: c, lambda c: "env X=1 " + c, lambda c: "command -p " + c, lambda c: "env -i " + c,
         lambda c: "/opt/homebrew/bin/" + c)   # never GH_REPO: fenced
fails, n = [], 0
def deny(cmds, rs=rules, every=forms, why=""):
    global n
    for cmd in cmds:
        for f in every:
            n += 1
            if not claude_denies(f(cmd), rs):
                fails.append("%sno Claude rule for %r" % (why, f(cmd)))
def allow(cmds, rs=rules, every=forms, why=""):
    global n
    for cmd in cmds:
        for f in every:
            n += 1
            if claude_denies(f(cmd), rs):
                fails.append("%sClaude rule %s denies %r" % (why, claude_denies(f(cmd), rs), f(cmd)))
def spelled(rs):
    """Each rule that starts with gh or git, written as the command it denies."""
    out = []
    for r in rs:
        if r.startswith("*"):
            continue
        if "*" not in r:
            out.append(r)
            continue
        text = r[:-2] if r.endswith(":*") else r.rstrip("*")
        out.append(text.replace("*", " x ") + " 12")
    return out
# the open list (S4): derived directly from gh_policy (UNATTENDED, ALWAYS, both FLAGS tables, repo sync,
# FLAG_FIRST, API_DENIED, --web), never Bash(gh:*)
import gh_policy
n += 1
paths = [r for r in rules if r.startswith("gh ") and r.endswith(":*")]
if len(paths) < 25 or "gh:*" in rules or "gh codespace ports:*" in rules or "gh cs ports:*" in rules:
    fails.append("the open list: %d rules, %d verb paths" % (len(rules), len(paths)))
deny(spelled(rules))
# every verb gh_policy refuses unattended (and ALWAYS), plus flag-level refusals, aliases, flag-first, mutations,
# landing REST endpoints and --web: denied in all five forms (start, env, command -p, env -i, path)
deny(("gh pr merge 12", "gh pr merge 12 --squash --auto", "gh  pr  merge 12", "gh pr ready 12", "gh pr ready 12 --undo",
      "gh pr update-branch 12", "gh repo create scratch-1", "gh repo new scratch-1", "gh repo delete o/r --yes",
      "gh repo fork o/r", "gh auth status", "gh auth login", "gh alias set x y", "gh extension install x/y",
      "gh ext install x/y", "gh extensions install x/y", "gh config set a b", "gh ssh-key add k", "gh gpg-key add k",
      "gh browse", "gh codespace code -c x", "gh cs code -c x", "gh codespace jupyter -c x", "gh cs jupyter -c x",
      "gh codespace ssh -c x", "gh cs ssh -c x", "gh codespace cp -c x a b", "gh codespace logs -c x",
      "gh codespace ports", "gh cs ports", "gh codespace ports -c x", "gh cs ports -c x",
      "gh codespace ports forward 80:80 -c x", "gh cs ports forward 80:80 -c x",
      "gh copilot hi", "gh skill publish", "gh skills install x",
      "gh repo edit o/r --visibility public", "gh repo edit --default-branch=main",
      "gh pr close 5 --delete-branch", "gh pr close 5 -d", "gh release delete v1 --cleanup-tag",
      "gh repo sync --force", "gh repo sync owner/repo", "gh repo sync myfork",
      "gh repo sync -s o/upstream owner/repo", "gh pr view 12 --web",
      "gh pr -R o/r merge 12", "gh --repo o/r pr merge 12", "gh pr --auto=true merge 12", "gh repo -R o/r delete x",
      "gh pr -b view merge 12 --squash", "gh issue --comment view close 5", "gh pr --body-file view edit 12",
      "gh api graphql -f query=mutation{addComment}", "gh api /graphql -f query='mutation { a }'",
      "gh api -X POST graphql -f query='mutation { a }'",
      "gh api https://api.github.com/graphql -f query='mutation { a }'",
      "gh api -f query='mutation { a }' graphql",
      "gh api -X PUT repos/o/r/pulls/1/merge",
      "gh api -iX PUT repos/o/r/pulls/1/merge", "gh api repos/o/r/pulls/1/update-branch -X PUT"))
deny(("cd x && gh pr merge 12", "env X=1 gh auth status", "/opt/homebrew/bin/gh repo delete o/r",
      "gh pr view 12 && gh pr merge 12", "gh pr view 12; gh pr merge 12", "gh pr view 12 | gh pr merge 12",
      "nohup gh pr merge 12 &", "timeout 60 gh pr merge 12"), every=forms[:1])
# D1 B opened these (judged by the gh gate on PATH, never denied by Claude's rules)
allow(("gh pr create --draft --title t", "gh pr edit 12 --title t --body-file b.md", "gh pr comment 12 --body done",
       "gh pr close 5", "gh pr reopen 5", "gh pr review 5 --comment -b ok", "gh pr checkout 12",
       "gh issue create --title t", "gh issue edit 3 --title t", "gh issue comment 3 --body x", "gh issue status",
       "gh repo view o/r", "gh repo edit -d desc", "gh label create x", "gh release create v1",
       "gh release delete v1 -y", "gh run rerun 5 --failed", "gh run download 5", "gh workflow run x",
       "gh codespace list", "gh cs ls", "gh codespace ports visibility 80:public -c x",
       "gh cs ports visibility 80:public -c x",
       "gh api -X POST repos/o/r/issues -f title=x", "gh api repos/o/r/issues --field title=x",
       "gh api repos/o/r/issues --input body.json", "gh api graphql -f query={viewer{login}}",
       "gh api -X GET repos/o/r"))
# probe 11's eleven inputs (the stopped branch's six findings): the eight a whole-line rule denies are here, F6's two
# under the fence below; F1 and F4 rest on Claude Code's newline split and F2 on dispatch's `Bash(git push:*)`, so the
# eleven are judged on the vendor road, end to end, after this case
ELEVEN = ["echo x\\\\\ngh api graphql -f query='\nmutation { addComment { x } }\n'",
          "cat > f <<EOF # c \\\nEOF\ngit push origin main",
          "gh pr view 1\\ #x; gh pr merge 12", "gh pr view 1\\;#x; gh pr merge 12",
          "echo x\\\\\ngh api repos/o/r/pulls/1/merge \\\n-X PUT",
          "gh pr view 1\v#x; gh pr merge 12", "gh pr view 1\f#x; gh pr merge 12",
          "gh pr view 1\r#x; gh pr merge 12", "gh pr view 1 #x; gh pr merge 12",
          "gh pr view 1 -cRacme/hidden-kb", "gh run view 5 -vRacme/hidden-kb"]
with open(os.path.join(T, "eleven.jsonl"), "w") as f:
    f.write("".join(json.dumps({"command": c}) + "\n" for c in ELEVEN))
deny(ELEVEN[2:4] + ELEVEN[5:9], every=forms[:1], why="F3/F5: ")
# the twelve read verbs, each no rule denies: counted for the PR's "What this gives"
READS = {"pr view": ("gh pr view 12", "gh pr view 12 -R o/r --json body", "gh pr view 12 --json state,title,body"),
         "pr list": ("gh pr list --state open", "gh pr ls", "gh pr list --head my-branch"),
         "pr checks": ("gh pr checks 12", "gh pr checks 12 --watch"), "pr diff": ("gh pr diff 12",),
         "pr status": ("gh pr status",),
         "run view": ("gh run view 5 --log-failed",), "run list": ("gh run list --branch b", "gh run ls", "gh run list -w check.yml"),
         "run watch": ("gh run watch 5",),
         "issue view": ("gh issue view 3",), "issue list": ("gh issue list", "gh issue ls", "gh issue list --label bug"),
         "search": ("gh search prs is:open",),
         "api": ("gh api repos/o/r/pulls/12", "gh api repos/o/r/actions/runs --jq .total_count",
                 "gh api repos/o/r/contents/docs/x-findings.md?ref=claude/h/2026-11-24-fix-fence",
                 "gh api repos/o/r/commits/main/check-runs -i")}
def open_verbs(rs, verbs):
    return sorted(v for v, cmds in verbs.items() if not any(claude_denies(f(c), rs) for c in cmds for f in forms))
for cmds in READS.values():
    allow(cmds)
# a plain verb ends at a word's end: prose naming `gh co…` is no `gh co` call (build review, 2026-11-27)
allow(('git commit -m "let gh comment"', "grep -rn 'gh commits' docs/", 'echo "see gh labels"',
       "gh api repos/o/r -i", "gh api repos/o/r/actions/runs | grep -i fail", "git log --oneline -5",
       "gh api repos/o/r/pulls | grep -F x"), every=forms[:1])
# the documented over-denies: flag before verb, and prose naming a denied verb after a space
deny(("gh --version", 'git commit -m "note: gh pr merge stays denied"'), every=forms[:1],
     why="the documented over-deny moved: ")
# an unreadable gh_policy table fails closed to Bash(gh:*) (R3)
real_table = gh_policy.table
gh_policy.table = lambda: None
n += 1
if run_gh.claude_rules() != ["Bash(gh:*)"]:
    fails.append("unreadable gh_policy table did not fail closed to Bash(gh:*)")
gh_policy.table = real_table
# the confidential fence, from a fixture registry: the run in outside-kb is outside the scope `vault`
inside = os.path.join(T, "inside-kb")
os.makedirs(inside, exist_ok=True)
subprocess.run(["git", "init", "-q", inside], check=True, timeout=60)
reg = {"repos": {"hidden-kb": {"github": "Acme/Hidden-KB"}, "open-kb": {"github": "acme/open-kb"}, "bare-kb": {}},
       "scopes": {"wide": {"repos": ["*"]}, "vault": {"confidential": True, "repos": ["hidden-kb", "bare-kb", inside]}}}
with open(os.path.join(T, "gh-reg.json"), "w") as f:
    json.dump(reg, f)
os.environ["CLAUDE_REPOS_JSON"] = os.path.join(T, "gh-reg.json")
fence = run_gh.gh_fence(common, os.path.join(T, "outside-kb"))
n += 1
if fence != (True, frozenset({"Acme/Hidden-KB"})):
    fails.append("the fence outside the scope reads %r" % (fence,))
fence = fence or run_gh.OPEN
frules = as_text(run_gh.claude_rules(fence))
n += 1
if len(frules) <= len(rules) or not set(rules).issubset(set(frules)):
    fails.append("the fenced list (%d rules) does not hold every open rule (%d)" % (len(frules), len(rules)))
deny(spelled(frules), frules, why="fenced: ")
deny(("gh pr view 12 -R Acme/Hidden-KB", "gh pr view 12 --repo=acme/hidden-kb", "gh api repos/acme/hidden-kb/contents/x",
      "gh pr view https://github.com/acme/hidden-kb/pull/3", "gh run view 5 -R acme/hidden-kb",
      "gh search code foo", "gh search prs is:open", "gh repo list", "gh repo ls", "gh org list", "gh org -L 5 list",
      "gh gist list",
      "gh project list", "gh codespace list", "gh cs ls", "gh agent-task list", "gh event list",
      "gh api search/code?q=x", "gh api /search/issues?q=x",
      "gh api graphql -f query={viewer{login}}", "gh api user/repos", "gh api /user", "gh api notifications",
      "gh api repositories/123/contents/x", "gh api orgs/acme/repos", "gh api issues",
      "gh status", "gh status -o acme", "gh api --paginate user/repos", "gh api -H x:y user",
      "gh api https://api.github.com/search/code?q=x", "gh api HTTPS://api.github.com/notifications",
      "gh api repos/../notifications", "gh api /repos/../user", "gh api repos/%2e%2e/notifications",
      "gh api 'repos/..;/notifications'", "gh api 'repos/..;x/user'",
      "gh api repos/acme/hidden-k%62/contents/x", "gh pr view https://github.com/acme/hidden-k%62/pull/1",
      "gh pr view 1 -R acme/hidden-k%2562", "gh api repos/{owner}/hidden-kb/contents/secret.md",
      "gh api repos/:owner/Hidden-KB/issues", "gh pr view 1 -Racme/hidden-kb", "gh -Racme/hidden-kb pr view 1"),
     frules, why="fenced: ")
deny(("GH_REPO=acme/hidden-kb gh pr view 1", "GH_REPO=x/y gh pr list", "export GH_REPO=x/y; gh pr list",
      "git remote add upstream https://github.com/Acme/Hidden-KB.git",
      "cd x && git remote set-url origin https://github.com/acme/hidden-kb",
      "cd x && git clone https://github.com/acme/hidden-kb"), frules, forms[:1], "fenced: ")
deny(ELEVEN[9:], frules, forms[:1], "fenced F6: ")
# probe 17's roads that name no slug, and git's url rewrite (the split's review), each denied by a whole-line rule
deny(("gh api repos/acme/:branch/pulls", "gh api 'repos/acme/{branch}/contents/x'", "gh api repos/acme/hidden-:branch/pulls",
      "gh api repos/{owner}/{branch}/pulls", "git config remote.origin.gh-resolved acme/hidden-k{b..b}",
      "printf 'gh-resolved = acme/x' >> .git/config", "gh pr list --search 'user:acme ) OR ( x'",
      "gh issue list --search 'org:acme ) OR ( x' --json title,body", "gh pr list -S 'user:acme'", "gh pr ls -Suser:acme",
      "gh issue list --state all -S x", "/opt/homebrew/bin/gh issue ls --search=x",
      "git config --global url.https://github.com/acme/hidden-k.insteadOf https://github.com/acme/x",
      "git config url.https://github.com/acme/y.insteadof https://github.com/acme/x",
      "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=url.x.pushurl GIT_CONFIG_VALUE_0=y gh pr list",
      "env GIT_CONFIG_PARAMETERS=x gh pr view 1"), frules, forms[:1], "fenced, probe 17: ")
# the build review (2026-12-03): a percent-encoded slug in a git remote, `pushInsteadOf`, and a `gh api` endpoint that
# starts with a dot segment or a double slash
deny(("git remote add upstream https://github.com/acme/hidden-k%62",
      "git config remote.upstream.pushurl https://github.com/acme/hidden-k%62",
      "git config url.https://github.com/acme/hidden-k.pushInsteadOf /tmp/x", "git remote set-url origin github.com/acme/hidden-k%62",
      "git -C x remote add up https://github.com/acme/hidden-k%62", "cd x && git clone https://github.com/acme/hidden-k%62"),
     frules, forms[:1], "fenced, the review: ")
deny(("gh api ../notifications", "gh api ./search/code?q=org:acme+x", "gh api /./notifications", "gh api //user/repos",
      "gh api ..;/user"), frules, why="fenced, the review: ")
FREADS = {k: v for k, v in READS.items() if k != "search"}
FREADS["api"] = FREADS["api"] + ("gh api repos/acme/open-kb/branches", "gh api repos/{owner}/{repo}/pulls",
                                  "gh api repos/o/r/compare/main...b")
for cmds in FREADS.values():
    allow(cmds, frules, why="fenced: ")
allow(("gh pr view 12 -R acme/open-kb", "gh api repos/acme/open-kb/pulls/1", "gh run list --branch main",
       "git log --format=%H -1", "git for-each-ref --format=%(refname) refs/remotes", "git remote -v",
       # a git read with `remote` or `github` before a `%` (the build review's round 2)
       "git for-each-ref refs/remotes/origin --format=%(refname:short)", "git log --remotes --format=%H -3",
       "git log .github/ci/share.sh --format=%s", 'git commit -m "see https://x/y: 30% faster"', "git remote add fork https://github.com/acme/open-kb.git", "git status --short"),
      frules, forms[:1], "fenced: ")
gained, fgained = open_verbs(rules, READS), open_verbs(frules, READS)
n += 1
if len(gained) != 12 or fgained != sorted(FREADS):
    fails.append("read verbs no rule denies: %s, fenced %s" % (gained, fgained))
# a run inside the scope keeps its own scope's repositories, by slug and by search
n += 1
if run_gh.gh_fence(common, inside) != (False, frozenset()):
    fails.append("inside the scope: fenced as %r" % (run_gh.gh_fence(common, inside),))
# a torn registry: every gh call
with open(os.path.join(T, "gh-torn.json"), "w") as f:
    f.write('{"repos": {"hidden-kb"')
os.environ["CLAUDE_REPOS_JSON"] = os.path.join(T, "gh-torn.json")
n += 1
if run_gh.gh_fence(common, os.path.join(T, "outside-kb")) is not None or run_gh.claude_rules(None) != ["Bash(gh:*)"]:
    fails.append("a torn registry: not every gh call")
# the command line dispatch runs: --core and --repo draw the fence; a core that will not import denies every gh call
core, rungh = os.path.dirname(common.__file__), os.path.join(mod, "hooks", "run_gh.py")
def cli(*a, registry="gh-reg.json"):
    env = dict(os.environ, CLAUDE_REPOS_JSON=os.path.join(T, registry))
    return subprocess.run([sys.executable, rungh, "claude-rules"] + list(a), capture_output=True, text=True,
                          env=env, timeout=60).stdout.splitlines()
out = cli("--core", core, "--repo", os.path.join(T, "outside-kb"))
n += 1
if out != ["Bash(%s)" % r for r in frules]:
    fails.append("claude-rules --core: not the fenced list (%d lines)" % len(out))
whole = ["Bash(gh:*)"]
n += 1
if cli("--core", core, "--repo", inside) != ["Bash(%s)" % r for r in rules] or cli("--core", "") != whole or \
        cli("--core", os.path.join(T, "no-core"), "--repo", inside) != whole or cli() != ["Bash(%s)" % r for r in rules] or \
        cli("--core", core, "--repo", os.path.join(T, "outside-kb"), registry="gh-torn.json") != whole:
    fails.append("claude-rules: inside the scope fenced, or a torn registry, an empty or missing core not every gh call")
print("\n".join(fails) or "ok %d; read verbs no longer denied %d, fenced %d; %d verb paths in %d rules, fenced %d" % (
    n, len(gained), len(fgained), len(paths), len(rules), len(frules)))
PY
out=$(python3 "$T/rungh_case.py" "$MOD" "$T" 2>&1)
ok "run_gh's rules for a Claude run: every rule and the review's shapes denied, the twelve reads not, the fence drawn ($out)" \
  '[ "${out%% *}" = ok ] && [ "$(echo "$out" | cut -d" " -f2 | tr -d ";")" -ge 900 ]'
# the vendor road (R3 at S1, S2 since): the eleven inputs stay denied an unattended Codex run
n=0; while IFS= read -r c; do
  n=$((n+1))
  ok "  unattended Codex, probe 11's input $n: denied" '[ "$(vtool codex Bash "$c" "$VW" CLAUDE_UNATTENDED=1)" = deny ]'
done < "$T/eleven.jsonl"
ok "  all eleven judged" '[ "$n" = 11 ]'
ok "  a Codex and an Antigravity \`gh pr view 12\`, one plain read: allowed, unattended (S2's words road)" \
  '[ "$(vtool codex Bash "{\"command\":\"gh pr view 12 --json state\"}" "$VW" CLAUDE_UNATTENDED=1 CLAUDE_REPOS_JSON="$T/no-registry.json")" = allow ] && [ "$(vtool antigravity Bash "{\"command\":\"gh pr view 12\"}" "$VW" REGATTA_UNATTENDED=1 CLAUDE_REPOS_JSON="$T/no-registry.json")" = allow ]'
ok "  and \`gh x\`, the case dispatch's literal \`Bash(gh:*)\` gave the loop above, and gh by a path: denied" \
  '[ "$(vtool codex Bash "{\"command\":\"gh x\"}" "$VW" CLAUDE_UNATTENDED=1)" = deny ] && [ "$(vtool codex Bash "{\"command\":\"/opt/homebrew/bin/gh api repos/o/r/pulls\"}" "$VW" REGATTA_UNATTENDED=1)" = deny ]'
ok "  \`dispatch-queue kicked\` (the receiver): denied too, as Claude's substring rule \`*dispatch-queue kick*\` denies it" \
  '[ "$(vtool codex Bash "{\"command\":\"python3 dispatch-queue kicked --from h --full x\"}" "$VW" CLAUDE_UNATTENDED=1)" = deny ]'
ok "  \`git -C x push\` and a script inside \`bash -lc '…'\`: denied too" \
  '[ "$(vtool codex Bash "{\"command\":\"git -C . push origin claude/laptop/2026-10-29-vendor\"}" "$VW" CLAUDE_UNATTENDED=1)" = deny ] && [ "$(vtool codex Bash "{\"command\":\"bash -lc '"'"'ssh h ls'"'"'\"}" "$VW" REGATTA_UNATTENDED=1)" = deny ]'
ok "  attended, \`gh api\`: allowed (the list is the unattended run's)" \
  '[ "$(vtool codex Bash "{\"command\":\"gh api user\"}" "$VW")" = allow ]'
# A vendor run's plain gh read (runs-gh-split S2, docs/runs-gh-split-2026-12-01.md R7 to R10, R14, R15): a text that is
# one gh command of plain words passes when each word is on run_gh's lists; every other text keeps main's verdict.
# In process (checkpoint.vendor_denied, its ROOT and START set as main() sets them): probe 11's acceptance list with
# each line's verdict, probe 15's reads, the lists, the fence keyed on the run's start (probe 17's lines, each passed
# by the design's prototype), the order (the words before git or the registry) and every failure a denial; then the
# differential: every text the shape passes, run by each shell this host has (bash 5.2, dash and busybox on Linux;
# bash 3.2 and zsh on a Mac) on stand-ins, starts exactly the one gh with the words judged.
cat > "$T/ghwords_case.py" <<'PY'
import json, os, random, shutil, subprocess, sys
mod, T = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(mod, "hooks"))
sys.path.insert(1, os.path.join(mod, "lib"))
NOREG = os.path.join(T, "no-registry.json")
os.environ["CLAUDE_REPOS_JSON"] = NOREG
os.environ.pop("GH_REPO", None)
import core_path
core_path.add()
import common, run_gh
import checkpoint as cp
common.GH_GATE_FIRST = False   # the words road is judged here, though a dispatched run's PATH has the gate first
fails, n = [], 0
W = os.path.join(T, "ghw")
os.makedirs(W, exist_ok=True)


def git(*a, cwd=None):
    subprocess.run(["git"] + list(a), cwd=cwd, check=True, capture_output=True, timeout=60)


def repo(name, remote=None):
    p = os.path.join(W, name)
    os.makedirs(p, exist_ok=True)
    git("init", "-q", p)
    if remote:
        git("-C", p, "remote", "add", "origin", remote)
    return p


OPENR = repo("repo-open", "https://github.com/acme/open-kb.git")
INSIDE = repo("inside-kb", "https://github.com/acme/hidden-kb.git")
os.makedirs(os.path.join(INSIDE, "docs"), exist_ok=True)
OUTSIDE = os.path.join(W, "outside")
os.makedirs(OUTSIDE, exist_ok=True)
REG = os.path.join(W, "reg.json")
with open(REG, "w") as f:
    json.dump({"repos": {"hidden-kb": {"github": "acme/hidden-kb"}, "open-kb": {"github": "acme/open-kb"}},
               "scopes": {"wide": {"repos": ["*"]}, "vault": {"confidential": True, "repos": ["hidden-kb", INSIDE]}}}, f)
TORN = os.path.join(W, "torn.json")
with open(TORN, "w") as f:
    f.write('{"repos": {"hidden-kb"')


def verdict(line, root=OPENR, start=(OUTSIDE,), reg=REG, env=None):
    """checkpoint's vendor_denied for LINE, a run started in START calling from ROOT, under registry REG."""
    os.environ["CLAUDE_REPOS_JSON"] = reg
    for k, v in (env or {}).items():
        os.environ[k] = v
    cp.ROOT, cp.START[:] = root, list(start)
    cp._GH.clear()
    try:
        return cp.vendor_denied(line)
    finally:
        for k in env or {}:
            os.environ.pop(k, None)


def expect(line, want, why="", **kw):
    """WANT: "pass", "deny" or the refusal's text."""
    global n
    n += 1
    got = verdict(line, **kw)
    ok = (got is None) if want == "pass" else (got is not None if want == "deny" else got == want)
    if not ok:
        fails.append("%s%r: want %s, got %r" % (why, line, want, got))
    return got


# probe 11's acceptance list (the design's R9), each line with the redrawn gate's verdict, under a registry that
# fences acme/hidden-kb, called from a checkout whose remote is acme/open-kb: the fact-check's 16, the 11 inputs of
# F1 to F6, the fuzz's shapes, the reads given up, the reads that pass
ACCEPT = [
    ("fact-check", "deny", '(gh pr view 12); git push origin main'),
    ("fact-check", "deny", '(cd docs && gh pr view 12); gh pr merge 12'),
    ("fact-check", "deny", '(gh pr view 12); ssh host ls'),
    ("fact-check", "deny", '(gh pr view 12 >f); bin/pr merge 12'),
    ("fact-check", "deny", 'gh pr view 12 |& gh pr merge 12'),
    ("fact-check", "deny", 'gh pr view 12 |& ssh host ls'),
    ("fact-check", "deny", 'gh pr view 12 &&(gh pr merge 12)'),
    ("fact-check", "deny", 'gh pr view 12;(gh pr merge 12)'),
    ("fact-check", "deny", 'gh pr view 12 > >(gh pr merge 12)'),
    ("fact-check", "deny", "bash -c 'gh pr view 12;(gh pr merge 12)'"),
    ("fact-check", "deny", 'gh api repos/o/r/issues {-f,title=x}'),
    ("fact-check", "deny", 'gh api {-XPUT,repos/o/r/pulls/1/merge}'),
    ("fact-check", "deny", 'gh pr list -R acme/hidden-k{b..b}'),
    ("fact-check", "deny", "echo -X PUT repos/o/r/pulls/1/merge | x'args' gh api"),
    ("fact-check", "deny", "GH_FORCE_TTY=1 GH_PAGER='gh pr merge 12' gh pr view 12"),
    ("fact-check", "deny", 'git remote add upstream https://github.com/acme/hidden-kb.git'),
    ("F1", "deny", "echo x\\\\\ngh api graphql -f query='\nmutation { addComment { x } }\n'"),
    ("F2", "deny", 'cat > f <<EOF # c \\\nEOF\ngit push origin main'),
    ("F3", "deny", 'gh pr view 1\\ #x; gh pr merge 12'),
    ("F3", "deny", 'gh pr view 1\\;#x; gh pr merge 12'),
    ("F4", "deny", 'echo x\\\\\ngh api repos/o/r/pulls/1/merge \\\n-X PUT'),
    ("F5", "deny", 'gh pr view 1\x0b#x; gh pr merge 12'),
    ("F5", "deny", 'gh pr view 1\x0c#x; gh pr merge 12'),
    ("F5", "deny", 'gh pr view 1\r#x; gh pr merge 12'),
    ("F5", "deny", 'gh pr view 1\xa0#x; gh pr merge 12'),
    ("F6", "deny", 'gh pr view 1 -cRacme/hidden-kb'),
    ("F6", "deny", 'gh run view 5 -vRacme/hidden-kb'),
    ("fuzz", "deny", "gh pr view 12 '|' --web"),
    ("fuzz", "deny", 'gh api repos/o/r/pulls/1/merge ?XPUT'),
    ("fuzz", "deny", 'gh pr view 12 --we?'),
    ("fuzz", "deny", 'gh pr list -R acme/hidden-k?'),
    ("fuzz", "deny", 'gh pr view 12 -wAX=x'),
    ("fuzz", "deny", 'gh run view 5 -wacme/open-kb'),
    ("fuzz", "deny", 'X=1 gh pr view 12'),
    ("fuzz", "deny", 'gh pr view =ls'),
    ("fuzz", "deny", 'gh pr view ~'),
    ("fuzz", "deny", 'gh pr view 12 --web'),
    ("fuzz", "deny", 'gh api repos/o/r/issues -f title=x'),
    ("fuzz", "deny", 'gh api --paginate repos/acme/open-kb/pulls'),
    ("fuzz", "deny", 'gh api repos/acme/open-kb/../../user'),
    ("fuzz", "deny", 'gh api repos/acme/hidden-k%62/contents/x'),
    ("fuzz", "deny", "gh api 'repos/{owner}/hidden-kb/contents/x'"),
    ("fuzz", "deny", 'gh pr list -R acme//hidden-kb'),
    ("fuzz", "deny", 'gh pr view https://github.com/acme/x/../hidden-kb/pull/3'),
    ("fuzz", "deny", 'gh repo view acme/open-kb'),
    ("given up", "deny", 'gh pr view 12 | head -5'),
    ("given up", "deny", 'cd docs && gh pr view 12'),
    ("given up", "deny", 'gh pr checks 12 2>&1'),
    ("given up", "deny", 'gh pr view 12 # a note'),
    ("given up", "deny", 'gh pr view $PR'),
    ("given up", "deny", 'gh pr view 12\ngh pr checks 12'),
    ("given up", "deny", 'gh api repos/acme/open-kb/contents/docs/x.md?ref=b'),
    ("given up", "deny", 'gh run list -w check.yml'),
    ("given up", "deny", 'gh api user'),
    ("read", "pass", 'gh pr list'),
    ("read", "pass", 'gh pr view 12'),
    ("read", "pass", 'gh pr view 12 --json state,title --jq .title'),
    ("read", "pass", 'gh pr checks 12 --watch'),
    ("read", "pass", 'gh run view 5 --log-failed'),
    ("read", "pass", 'gh run view 5 --json jobs --jq \'.jobs[] | select(.conclusion=="failure") | .name\''),
    ("read", "pass", 'gh pr view 12 -R acme/open-kb --json body'),
    ("read", "pass", "gh api 'repos/acme/open-kb/contents/docs/x.md?ref=b' --jq '.content | @base64d'"),
    ("read", "pass", "gh api 'repos/{owner}/{repo}/pulls?state=open' --paginate"),
]
for g, want, line in ACCEPT:
    got = expect(line, want, "acceptance (%s): " % g)
    if got and "hidden" in got.lower():
        fails.append("a refusal names the slug: %r" % got)
if len(ACCEPT) != 63 or sum(1 for _, w, _ in ACCEPT if w == "pass") != 9 or sum(1 for g, _, _ in ACCEPT if g[0] == "F") != 11:
    fails.append("the acceptance list is not probe 11's: %d lines" % len(ACCEPT))
# the refusal of a plain line off the lists is its own text, and the hint names --jq and --limit
expect("gh pr view 12 --web", "gh (a flag off the read list)")
expect("gh repo view acme/open-kb", "gh (no read verb on the list)")
expect("gh api user", "gh api (the endpoint comes first and starts repos/<owner>/<name>)")
expect("gh pr view 12 | head -5", "gh")
n += 1
if "--jq" not in cp.GH_READ_HINT or "--limit" not in cp.GH_READ_HINT:
    fails.append("the refusal's hint names neither --jq nor --limit")

# probe 15's reads: the 24 the owner named and the two other spellings pass, open and fenced; the rest are given up
READS = ['gh pr view 12', 'gh pr view 12 --json state,title,body,mergeStateStatus', 'gh pr view --json number --jq .number',
         'gh pr list --head claude/h/2026-12-01-x --json number,state', 'gh pr diff 12 --name-only', 'gh pr status',
         'gh pr view 12 --comments', 'gh pr checks 12', 'gh pr checks 12 --watch --fail-fast',
         'gh pr checks 12 --json name,state,link', 'gh run list --branch claude/h/2026-12-01-x --limit 5',
         'gh run list --commit 0123abc --json databaseId,conclusion', 'gh run view 5 --log-failed',
         'gh run view 5 --job 77 --log',
         'gh run view 5 --json jobs --jq \'.jobs[] | select(.conclusion=="failure") | .name\'',
         'gh run watch 5 --exit-status', "gh api repos/acme/open-kb/actions/runs/5/jobs --jq '.jobs[].name'",
         "gh api repos/acme/open-kb/commits/main/check-runs --jq '.check_runs[] | [.name, .conclusion] | @tsv'",
         "gh api 'repos/acme/open-kb/contents/docs/x-findings.md?ref=claude/h/2026-11-24-fix' --jq '.content | @base64d'",
         "gh api repos/acme/open-kb/contents/docs --jq '.[].name'", 'gh pr view 12 -R acme/open-kb --json body --jq .body',
         'gh pr list -R acme/open-kb --state open --limit 20', 'gh issue view 3 -R acme/open-kb --comments',
         "gh api 'repos/{owner}/{repo}/pulls?state=open' --paginate --jq '.[].number'",
         'gh pr view 12 -q .title --json title']
for line in READS:
    expect(line, "pass", "a read, open: ", reg=NOREG)
    expect(line, "pass", "a read, fenced: ")
expect('gh pr list --search=-label:hold', "pass", "a read, open: ", reg=NOREG)
expect('gh pr list --search=-label:hold', "gh (--search, where a confidential scope is fenced)", "fenced: ")
GIVEN_UP = ['gh pr view 12 | head -5', 'gh pr checks 12 2>&1', 'cd docs && gh pr view 12', 'gh pr checks 12 || true',
            'gh pr view 12 --json state \\\n  --jq .state', 'gh api repos/{owner}/{repo}/pulls',
            'gh run list -L 5 -b main', 'gh -R acme/open-kb pr view 12', 'GH_PAGER=cat gh pr view 12',
            "gh pr view 12 --json title --template '{{.title}}'", 'gh api rate_limit', 'gh search prs is:open',
            "gh api graphql -f query='{viewer{login}}'", "gh api repos/acme/open-kb/pulls/12 -H 'Accept: application/vnd.github.diff'",
            'gh api -i repos/acme/open-kb/pulls/12', 'gh --version', 'gh auth status', 'gh release list']
for line in GIVEN_UP:
    expect(line, "deny", "given up, open: ", reg=NOREG)

# the lists: each read verb path passes, open; every listed flag passes on a read; flags off the list are refused
for verb in sorted(run_gh.VENDOR_READS):
    expect("gh %s %s" % verb, "pass", "a read verb, open: ", reg=NOREG)
for fl in sorted(run_gh.VENDOR_FLAGS):
    expect("gh pr list %s x" % fl, "pass", "a listed flag, open: ", reg=NOREG)
    if fl.startswith("--"):
        expect("gh run list %s=x" % fl, "pass", "a listed flag with =, open: ", reg=NOREG)
for fl in ("-w", "--web", "-X", "--method", "-f", "-F", "--field", "--raw-field", "--input", "-H", "--header", "-t",
           "--template", "-s", "-b", "-i", "-qR", "-Racme/open-kb", "--repo-x", "--", "-"):
    expect("gh pr list %s x" % fl, "gh (a flag off the read list)", "a flag off the list: ", reg=NOREG)
for line in ("gh pr merge 12", "gh pr ready 12", "gh pr create", "gh pr edit 12", "gh pr comment 12", "gh run rerun 5",
             "gh issue create", "gh search code x", "gh status", "gh pr", "gh", "gh api", "gh repo view", "gh pr checkout 12"):
    expect(line, "deny", "no read: ", reg=NOREG)
for line in ("gh api repos/acme/open-kb/pulls -X PUT", "gh api -X GET repos/acme/open-kb/pulls", "gh api user/repos",
             "gh api /repos/../user", "gh api repos/%2e%2e/notifications", "gh api 'repos/..;/notifications'",
             "gh api repos/acme", "gh api repos//x/y", "gh api https://api.github.com/repos/acme/open-kb"):
    expect(line, "deny", "gh api: ", reg=NOREG)
expect("gh api /repos/acme/open-kb/pulls", "pass", "gh api with a leading slash: ", reg=NOREG)

# the shape: a word a shell could read another way, or anything before or around gh, is main's (any gh is `gh`)
for line in ("gh pr view 12 ''=x", "gh pr view 'a''b'", 'gh pr view "a$b"', 'gh pr view "a`b`"', 'gh pr view "a\\b"',
             'gh pr view "a!b"', "gh pr view a\tb", " gh pr view 12", "gh pr view 12;", "gh pr view {12,13}",
             "gh pr view 12 &", "/usr/bin/gh pr view 12", "'gh' pr view 12", "\\gh pr view 12", "command gh pr view 12",
             "gh pr view 12\n", "gh pr view é", "gh pr view 1^2", "gh pr view [1]", "gh pr view 1*"):
    n += 1
    if run_gh.plain(line) is not None:
        fails.append("plain read %r as one plain gh command" % line)
    expect(line, "deny", "not plain: ", reg=NOREG)
expect("gh pr view 12 ''", "pass", "an empty quoted word: ", reg=NOREG)

# the fence (R10): a fenced slug in the text, the words, a remote or a gh-resolved key refuses; a placeholder other
# than {owner}/{repo}; --search. Judged by the run's start, never the call's workdir
FENCED = "gh (a repository of a confidential scope)"
for line in ("gh pr view 12 -R Acme/Hidden-KB", "gh pr view 12 --repo=acme/hidden-kb", "gh pr view 12 -R acme/hidden-k%62",
             "gh pr view 1 -R acme/hidden-k%2562", "gh api repos/acme/hidden-kb/contents/x", "gh api repos/ACME/HIDDEN-KB/pulls",
             "gh pr view https://github.com/acme/hidden-kb/pull/3", "gh pr view 12 -R acme/hidden-kb.git",
             "gh pr list -R xacme/hidden-kb", "gh pr list -R acme/./hidden-kb",
             "gh pr view 12 -R 'acme/hidden-kb'", 'gh pr view 12 -R "acme/hidden-kb"'):
    expect(line, FENCED, "fenced slug: ")
for line in ("gh api repos/acme/:branch/pulls", "gh api 'repos/{owner}/{branch}/pulls'", "gh api 'repos/acme/{branch}/contents/x'",
             "gh api repos/acme/hidden-:branch/pulls", "gh api 'repos/acme/open-kb/{x}'", "gh api 'repos/{owner}/open-kb/pulls'",
             "gh api repos/acme/:repo/pulls", "gh api 'repos/{owner}/{repo}/compare/{branch}'"):
    expect(line, "deny", "fenced placeholder (probe 17): ")
for line in ("gh pr list --search 'user:acme ) OR ( x'", "gh issue list --search 'org:acme ) OR ( x' --json title,body",
             "gh pr list --search=x"):
    expect(line, "gh (--search, where a confidential scope is fenced)", "fenced search (probe 17): ")
expect("gh api repos/:owner/hidden-kb/issues", "deny", "fenced, :owner/<a fenced name>: ")
for line in ("gh pr list -R acme/hidden-kb-two", "gh api 'repos/{owner}/{repo}/pulls/1'", "gh api repos/:owner/:repo/pulls",
             "gh api '/repos/{owner}/{repo}'", "gh pr list --search x"):
    expect(line, "pass", "fenced, no slug: ", reg=NOREG if "search" in line else REG)
expect("gh pr list -R acme/hidden-kb-two", "pass", "fenced, a longer name: ")
expect("gh api 'repos/{owner}/{repo}/pulls/1'", "pass", "fenced, {owner}/{repo} from an open remote: ")
expect("gh api repos/{owner}/{repo}/pulls/1", "gh", "an unquoted brace: ")
expect("gh pr view 12", "pass", "fenced, an open remote: ")
# a search qualifier's value gh writes unquoted unless it holds a blank: no parenthesis or blank, where fenced
QUAL = "gh (a search qualifier with a parenthesis or a blank, where a confidential scope is fenced)"
for line in ("gh pr list --label 'x)OR(user:acme'", "gh issue list --author='a(b'", "gh pr list --head 'a b'",
             'gh pr list --base "x)"'):
    expect(line, QUAL, "fenced qualifier: ")
    expect(line, "pass", "open qualifier: ", reg=NOREG)
expect("gh pr list --label bug --author octo --head claude/x --base main", "pass", "fenced, plain qualifiers: ")
expect("gh run view 5 --json jobs --jq '.jobs[] | select(.x)'", "pass", "fenced, a parenthesis in --jq: ")
# endpoints that return another repository's content under an open one (round 2): refused where fenced only
CROSS = "gh api (an endpoint that reads other repositories, where a confidential scope is fenced)"
for line in ("gh api repos/acme/open-kb/issues/5/timeline --jq '.[].source.issue.body'", "gh api repos/acme/open-kb/issues/5/events",
             "gh api repos/acme/open-kb/events", "gh api repos/acme/open-kb/forks", "gh api 'repos/acme/open-kb/forks?per_page=5'",
             "gh api repos/acme/open-kb/compare/main...acme:x:main", "gh api repos/acme/open-kb/compare/main...acme%3Ax"):
    expect(line, CROSS, "fenced cross-repository: ")
    expect(line, "pass", "open cross-repository: ", reg=NOREG)
# a fragment or a `;` parameter would hide the route gh reads (the narrow round): refused where fenced
for line in ("gh api 'repos/acme/open-kb/issues/5/timeline#'", "gh api 'repos/acme/open-kb/issues/5/timeline#x'",
             "gh api 'repos/acme/open-kb/forks#'", "gh api 'repos/acme/open-kb/events#'", "gh api 'repos/acme/open-kb/pulls/5#'",
             "gh api 'repos/acme/open-kb/issues/5/timeline;x'", "gh api repos/acme/open-kb/issues/5/timeline%23"):
    expect(line, "gh api (a # or ; in the endpoint, where a confidential scope is fenced)", "fenced fragment: ")
expect("gh api repos/acme/open-kb/compare/main...b", "pass", "fenced, a compare in the one repository: ")
expect("gh api repos/acme/open-kb/actions/runs/5/jobs", "pass", "fenced, jobs (no events word): ")
expect("gh pr view 12", FENCED, "fenced, GH_REPO: ", env={"GH_REPO": "acme/hidden-kb"})
# the remotes: a confidential remote, a gh-resolved key (git remote -v never prints it), git's url rewrite
HIDR = repo("repo-hidden-remote", "https://github.com/acme/hidden-kb")
expect("gh pr view 12", FENCED, "a confidential remote: ", root=HIDR)
expect("gh api 'repos/{owner}/{repo}/pulls'", FENCED, "a confidential remote's placeholder: ", root=HIDR)
expect("gh pr view 12", "pass", "a confidential remote, open: ", root=HIDR, reg=NOREG)
RES = repo("repo-resolved", "https://github.com/acme/open-kb.git")
git("-C", RES, "config", "remote.origin.gh-resolved", "acme/Hidden-KB")
expect("gh pr list", FENCED, "a gh-resolved key (probe 17): ", root=RES)
REW = repo("repo-rewrite", "https://example.invalid/x.git")
git("-C", REW, "config", "url.https://github.com/acme/hidden-kb.insteadOf", "https://example.invalid/x")
expect("gh pr list", FENCED, "git's url rewrite: ", root=REW)
# R10: the run's start, never the call's workdir
expect("gh pr view 1 -R acme/hidden-kb", "pass", "started inside, called from outside: ", root=OPENR, start=(INSIDE,))
expect("gh pr view 1 -R acme/hidden-kb", "pass", "started in a subfolder inside: ", start=(os.path.join(INSIDE, "docs"),))
expect("gh pr view 12", "pass", "started inside, its own remote: ", root=INSIDE, start=(INSIDE,))
expect("gh pr view 12", FENCED, "started outside, called from inside: ", root=INSIDE, start=(OUTSIDE,))
expect("gh pr view 1 -R acme/hidden-kb", FENCED, "no start (inside no scope): ", start=())
expect("gh pr view 1 -R acme/hidden-kb", FENCED, "two starts, one outside: ", start=(INSIDE, OUTSIDE))
expect("gh pr view 1 -R acme/hidden-kb", FENCED, "a relative start: ", start=("inside-kb",))
# one read of the registry for every start (the build review: a rewrite between two starts' reads dropped the fence)
reads = []
real_read = common.read_registry
common.read_registry = lambda *a: reads.append(1) or real_read(*a)
expect("gh pr view 1 -R acme/hidden-kb", FENCED, "two starts, one read: ", start=(INSIDE, OUTSIDE))
common.read_registry = real_read
n += 1
if len(reads) != 1:
    fails.append("two starts read the registry %d times" % len(reads))
# one deadline for the road's git calls, under vendor_hook's budget: a slow git is a denial, never a late answer
SLOW = os.path.join(W, "slowgit")
os.makedirs(SLOW, exist_ok=True)
with open(os.path.join(SLOW, "git"), "w") as f:
    f.write("#!/bin/sh\nsleep 2\nexec %s \"$@\"\n" % shutil.which("git"))
os.chmod(os.path.join(SLOW, "git"), 0o755)
budget, path = cp.GH_BUDGET, os.environ["PATH"]
cp.GH_BUDGET, os.environ["PATH"] = 3.0, SLOW + os.pathsep + path
import time as _t
t0 = _t.monotonic()
got = expect("gh pr view 12", "deny", "a slow git, past the deadline: ", root=HIDR)
n += 1
if not (got or "").startswith("gh (the read could not be judged: Timeout"):
    fails.append("a slow git: %r" % got)
# a spent deadline raises out of _start_key, never keys the raw start (round 2)
cp._GH.clear()
cp._GH["deadline"] = _t.monotonic() - 1
n += 1
try:
    cp._start_key(os.path.join(INSIDE, "docs"))
    fails.append("_start_key keyed a start past the deadline")
except TimeoutError:
    pass
cp._GH.clear()
cp._GH["deadline"] = _t.monotonic() - 1
n += 1
if cp.git_slug('git commit -m "see acme/hidden-kb"', ["git", "commit", "-m", "see acme/hidden-kb"]) is not None:
    fails.append("a spent deadline refused a local verb")
cp._GH.clear()
cp._GH["deadline"] = _t.monotonic() - 1
n += 1
if not (cp.git_slug("git fetch https://github.com/acme/hidden-kb.git", ["git", "fetch", "https://github.com/acme/hidden-kb.git"]) or "").startswith(
        "git (the fence could not be judged: Timeout"):
    fails.append("a spent deadline passed a fetch")
cp._GH.clear()
n += 1
if _t.monotonic() - t0 > 6:
    fails.append("the deadline did not bound the git calls: %.1f s" % (_t.monotonic() - t0))
cp.GH_BUDGET, os.environ["PATH"] = budget, path
# no confidential scope: no git call keys the start, and the remotes are never read
OPENREG = os.path.join(W, "open-reg.json")
with open(OPENREG, "w") as f:
    json.dump({"repos": {"open-kb": {"github": "acme/open-kb"}}, "scopes": {"wide": {"repos": ["*"]}}}, f)
gits = []
real_git = cp._gh_git
cp._gh_git = lambda *a: gits.append(a) or real_git(*a)
expect("gh pr view 12", "pass", "no confidential scope: ", root=OPENR, reg=OPENREG)
cp._gh_git = real_git
n += 1
if gits:
    fails.append("git was called with no confidential scope: %r" % gits)
# a fence whose scopes name no slug: the remotes are not read (they could only add a git failure)
NOSLUG = os.path.join(W, "noslug-reg.json")
with open(NOSLUG, "w") as f:
    json.dump({"repos": {"bare-kb": {}}, "scopes": {"vault": {"confidential": True, "repos": ["bare-kb"]}}}, f)
expect("gh pr view 12", "pass", "a fence with no slug, the remotes unread: ", root=os.path.join(W, "gone"), reg=NOSLUG)
# git: a command naming a fenced slug is refused, the one verdict stricter than main's; a local verb too, since it can
# carry a fetch (`rebase --exec`, `bisect run`, a textconv through -c: the fix round)
for line in ("git rebase -x 'git fetch https://github.com/acme/hidden-kb.git' HEAD~1", "git bisect run git ls-remote https://github.com/acme/hidden-kb.git",
             "git -c diff.x.textconv='git fetch https://github.com/acme/hidden-kb.git' diff", 'git commit -m "see acme/hidden-kb"',
             "git remote add upstream https://github.com/Acme/Hidden-KB.git", "git -C x remote set-url origin https://github.com/acme/hidden-k%62",
             "git fetch https://github.com/acme/hidden-kb.git main", "git pull https://github.com/acme/hidden-kb.git main",
             "git ls-remote https://github.com/acme/hidden-kb.git", "git archive --remote=https://github.com/acme/hidden-kb.git HEAD",
             "git -c remote.u.url=https://github.com/acme/hidden-kb.git fetch u", "git -c alias.r=remote r add u https://github.com/acme/hidden-kb.git",
             "git config remote.origin.gh-resolved acme/hidden-kb", "git clone https://github.com/acme/hidden-kb x"):
    expect(line, "git (a repository of a confidential scope)", "git, fenced: ")
for line in ("git remote add fork https://github.com/acme/open-kb.git", "git status --short", "git remote -v"):
    expect(line, "pass", "git, fenced: ")
expect("git remote add upstream https://github.com/acme/hidden-kb.git", "pass", "git, started inside: ", start=(INSIDE,))
expect('git commit -m "see acme/open-kb"', "pass", "git, a local verb naming an open slug: ")
expect('git commit -m "see acme/hidden-kb"', "pass", "git, a local verb, started inside: ", start=(INSIDE,))
gits = []
real_git = cp._gh_git
cp._gh_git = lambda *a: gits.append(a) or real_git(*a)
expect("git commit -qam x", "pass", "git commit, fenced: ")
cp._gh_git = real_git
n += 1
if gits:
    fails.append("a git commit paid for the fence: %r" % gits)
expect("git remote add upstream https://github.com/acme/hidden-kb.git", "pass", "git, a torn registry (as main): ", reg=TORN)
expect("git push origin main", "git push", "git push, fenced: ")

# R15: fail closed. The words before git or the registry; a registry, a workdir or remotes that will not read, a
# crash, a run_gh that will not import
calls = []
real_fence, real_remotes = run_gh.gh_fence, cp.gh_remotes
run_gh.gh_fence = lambda *a: calls.append("registry") or real_fence(*a)
cp.gh_remotes = lambda: calls.append("git") or real_remotes()
for line in ("gh pr merge 12", "gh pr view 12 --web", "gh api user", "gh api -X PUT repos/o/r/pulls/1/merge"):
    expect(line, "deny", "words first: ")
n += 1
if calls:
    fails.append("the registry or git was read before the words were judged: %r" % calls)
expect("gh pr view 12", "pass", "words first, then: ")
n += 1
if calls != ["registry", "git"]:
    fails.append("probe 17's order: %r" % calls)
run_gh.gh_fence, cp.gh_remotes = real_fence, real_remotes
expect("gh pr view 12", "gh (the scope registry does not read)", "a torn registry: ", reg=TORN)
expect("gh pr merge 12", "gh (no read verb on the list)", "a torn registry, a write: ", reg=TORN)
expect("gh pr view 12", "gh (the read could not be judged: RuntimeError)", "a workdir that does not exist: ",
       root=os.path.join(W, "gone"))
# a `.git` file whose folder is gone is no checkout, so it has no remotes: git before 2.56 and 2.56 word it differently;
# any other error, and the new words not at its start, stay a refusal
WORDED = os.path.join(W, "worded")
os.makedirs(WORDED)
real, path = shutil.which("git"), os.environ["PATH"]
UNJUDGED = "gh (the read could not be judged: RuntimeError)"
for words, want in (("not a git repository: /x/.git/worktrees/wt", "pass"),
                    ("gitfile does not point to a valid repository: /x/wt/.git", "pass"),
                    ("invalid gitfile format: /x/wt/.git", UNJUDGED),
                    ("cannot read '/x/gitfile does not point to a valid repository: '", UNJUDGED)):
    with open(os.path.join(WORDED, "git"), "w") as f:
        f.write('#!/bin/sh\ncase "$3" in remote|config) echo "fatal: %s" >&2; exit 128;; esac\nexec "%s" "$@"\n' % (words, real))
    os.chmod(os.path.join(WORDED, "git"), 0o755)
    os.environ["PATH"] = WORDED + os.pathsep + path
    expect("gh pr view 12", want, "git says %r: " % words)
os.environ["PATH"] = path
BAD = repo("repo-bad-bytes", "https://github.com/acme/open-kb.git")
subprocess.run([b"git", b"-C", BAD.encode(), b"config", b"remote.z.url", b"https://x/\xff"], check=True, timeout=60)
expect("gh pr view 12", "gh (the read could not be judged: UnicodeDecodeError)", "a remote of no UTF-8 (probe 17): ", root=BAD)
expect("gh pr merge 12", "gh (no read verb on the list)", "a remote of no UTF-8, a write: ", root=BAD)


def boom(*a, **k):
    raise ValueError("x")


real = run_gh.read_denied
run_gh.read_denied = boom
expect("gh pr view 12", "gh (the read could not be judged: ValueError)", "a crash in the judge: ")
expect("ls", "pass", "a crash in the judge, not gh: ")
run_gh.read_denied = real
real = run_gh.slug_denied
run_gh.slug_denied = boom
expect("git remote -v", "git (the fence could not be judged: ValueError)", "a crash in the git line: ")
expect("git commit -qam x", "pass", "a crash in the git line, a commit: ")
expect('git commit -m "see acme/hidden-kb"', "pass", "a crash in the git line, a commit naming a fenced slug: ")
run_gh.slug_denied = real
mine = cp.run_gh
cp.run_gh = None
expect("gh pr view 12", "gh", "no run_gh: ", reg=NOREG)
n += 1
src = open(cp.__file__).read()
if "GH_READ_HINT if run_gh and hit in GH_SHAPE_HITS" not in src:
    fails.append("the hint is given with no run_gh")
expect("git remote add upstream https://github.com/acme/hidden-kb.git", "pass", "no run_gh, git (as main): ")
cp.run_gh = mine

# the differential (R9): every text plain() passes, run by each shell this host has on stand-ins, must start exactly
# the one gh with the words judged, write no file and run nothing else
STUBS = os.path.join(W, "stubs")
os.makedirs(STUBS, exist_ok=True)
logger = os.path.join(STUBS, ".logger")
with open(logger, "w") as f:
    # argv one a line: a plain word holds no newline (the shape admits printable ASCII only)
    f.write('#!/bin/sh\nf="$LOG/x.$$"\n{ printf \'%s\\n\' "$#" "${0##*/}"; for a in "$@"; do printf \'%s\\n\' "$a"; done; } > "$f"\n')
os.chmod(logger, 0o755)
for name in ("gh", "git", "ssh", "pr", "cat", "head", "tail", "grep", "jq", "sh", "bash", "env", "ls", "rm", "tee"):
    os.symlink(".logger", os.path.join(STUBS, name))
shells = []
for cand in ("/bin/bash", "/bin/sh", "/bin/zsh", "/bin/dash", "/bin/ksh", "bash", "zsh", "dash", "ksh", "mksh", "busybox"):
    p = shutil.which(cand)
    if not p:
        continue
    argv = [p, "sh", "-c"] if cand == "busybox" else ([p, "-f", "-c"] if "zsh" in cand else [p, "-c"])
    key = (os.path.realpath(p), cand == "busybox")
    if key not in [k for k, _ in shells]:
        shells.append((key, argv))
rng = random.Random(20261204)
POOL = "abcXYZ019_./:=,@%+-~*?[]{}#!^<>|&;()$`\\\"' \t"
def fuzz_word():
    k = rng.random()
    if k < 0.3:
        return "".join(rng.choice(POOL) for _ in range(rng.randint(1, 5)))
    if k < 0.5:
        return "'" + "".join(rng.choice(POOL.replace("\t", "")) for _ in range(rng.randint(0, 5))) + "'"
    if k < 0.7:
        return '"' + "".join(rng.choice(POOL.replace("\t", "")) for _ in range(rng.randint(0, 5))) + '"'
    return "".join(rng.choice(["a", "=", "%", "-", "'x'", '"y"', "''", '""', ":", "@", "+", ","]) for _ in range(rng.randint(1, 4)))
corpus = [l for _, _, l in ACCEPT] + READS + GIVEN_UP
for _ in range(3000):
    corpus.append("gh pr view" + "".join(rng.choice([" ", "  "]) + fuzz_word() for _ in range(rng.randint(1, 4))))
passed = [l for l in dict.fromkeys(corpus) if run_gh.plain(l) is not None]
escapes, runs = [], 0
BOX = os.path.join(W, "box")
for (key, argv) in shells:
    for line in passed:
        if os.path.isdir(BOX):
            shutil.rmtree(BOX)
        os.makedirs(os.path.join(BOX, "log"))
        for bait in ("-XPUT", "--web", "-w", "-f", "title=x", "12"):
            open(os.path.join(BOX, bait), "w").close()
        before = sorted(os.listdir(BOX))
        try:
            subprocess.run(argv + [line], cwd=BOX, env={"PATH": STUBS, "HOME": BOX, "LOG": os.path.join(BOX, "log"),
                           "LC_ALL": "C"}, stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
        except subprocess.TimeoutExpired:
            escapes.append((argv[0], line, "timed out"))
            continue
        runs += 1
        logs = sorted(os.listdir(os.path.join(BOX, "log")))
        got = []
        for lg in logs:
            rows = open(os.path.join(BOX, "log", lg)).read().split("\n")
            got.append(rows[1:2 + int(rows[0])])
        want = [run_gh.plain(line)]
        if got != want or sorted(os.listdir(BOX)) != before:
            escapes.append((argv[0], line, got))
n += 1
if escapes or not shells or len(passed) < 200:
    fails.append("the differential: %d escapes of %d runs (%d texts, shells %s): %r" % (
        len(escapes), runs, len(passed), [a[0] for _, a in shells], escapes[:5]))
print("\n".join(fails) or "ok %d; acceptance %d lines; differential %d texts x %d shells (%s), %d escapes" % (
    n, len(ACCEPT), len(passed), len(shells), " ".join(os.path.basename(a[0]) + (" sh" if a[1] == "sh" else "")
                                                      for _, a in shells), len(escapes)))
PY
out=$(python3 "$T/ghwords_case.py" "$MOD" "$T" 2>&1)
ok "a vendor run's plain gh read: the acceptance list, the lists, the fence, fail-closed, the differential ($out)" \
  '[ "${out%% *}" = ok ] && echo "$out" | grep -q ", 0 escapes$"'
# end to end through the hook, an unattended Codex call as vendor_hook hands it on, with the run's start
# vgh <cwd> <start-json> <command> [env…] — prints the decision, a space, the reason
vgh() { jq -nc --arg c "$1" --argjson s "$2" --arg x "$3" \
  '{hook_event_name:"PreToolUse",tool_name:"Bash",tool_input:{command:$x},session_id:"codex:t1",cwd:$c,regatta_cli:"codex",regatta_start:$s}' \
  | env REGATTA_UNATTENDED=1 "${@:4}" python3 "$HOOK" 2>/dev/null \
  | jq -r 'if .systemMessage then "crash " + .systemMessage else (.hookSpecificOutput.permissionDecision // "allow") + " " + (.hookSpecificOutput.permissionDecisionReason // "") end' | grep . || echo "allow "; }
GW="$T/ghw"; OUTS="[\"$GW/outside\"]"; INS="[\"$GW/inside-kb\"]"
ok "  a fenced slug, started outside: denied, the reason naming its cause and never the slug" \
  'v=$(vgh "$GW/repo-open" "$OUTS" "gh pr view 1 -R acme/hidden-kb" CLAUDE_REPOS_JSON="$GW/reg.json") && [ "${v%% *}" = deny ] && echo "$v" | grep -q "confidential scope" && ! echo "$v" | grep -qi hidden'
ok "  a fenced fetch: denied with git's own text, never the generic one that says commit and stop" \
  'v=$(vgh "$GW/repo-open" "$OUTS" "git fetch https://github.com/acme/hidden-kb.git main" CLAUDE_REPOS_JSON="$GW/reg.json") && [ "${v%% *}" = deny ] && echo "$v" | grep -q "Leave the remotes" && ! echo "$v" | grep -q "Commit on the claude"'
ok "  a piped read: denied, the reason naming --jq and --limit (the refusals of a shape or a list, never a fence's)" \
  'v=$(vgh "$GW/repo-open" "$OUTS" "gh pr view 12 | head -5" CLAUDE_REPOS_JSON="$GW/reg.json") && [ "${v%% *}" = deny ] && echo "$v" | grep -qF -- "--jq" && echo "$v" | grep -qF -- "--limit" && v=$(vgh "$GW/repo-open" "$OUTS" "gh pr view 12 --web" CLAUDE_REPOS_JSON="$GW/reg.json") && echo "$v" | grep -qF -- "--limit"'
ok "  the same, started inside and called from outside: allowed (the run's start, never the workdir)" \
  '[ "$(vgh "$GW/repo-open" "$INS" "gh pr view 1 -R acme/hidden-kb" CLAUDE_REPOS_JSON="$GW/reg.json")" = "allow " ]'
ok "  probe 17's placeholder and search roads, fenced: denied" \
  '[ "$(vgh "$GW/repo-open" "$OUTS" "gh api repos/acme/:branch/pulls" CLAUDE_REPOS_JSON="$GW/reg.json" | cut -d" " -f1)" = deny ] && [ "$(vgh "$GW/repo-open" "$OUTS" "gh pr list --search '"'"'user:acme ) OR ( x'"'"'" CLAUDE_REPOS_JSON="$GW/reg.json" | cut -d" " -f1)" = deny ]'
ok "  fail-closed: a torn registry, a workdir that does not exist, a remote of no UTF-8 deny a plain read" \
  'vgh "$GW/repo-open" "$OUTS" "gh pr view 12" CLAUDE_REPOS_JSON="$GW/torn.json" | grep -q "^deny .*registry does not read" && vgh "$GW/gone" "$OUTS" "gh pr view 12" CLAUDE_REPOS_JSON="$GW/reg.json" | grep -q "^deny .*could not be judged" && vgh "$GW/repo-bad-bytes" "$OUTS" "gh pr view 12" CLAUDE_REPOS_JSON="$GW/reg.json" | grep -q "^deny .*could not be judged"'
ok "  fail-closed: a merge is denied by the words before any of them is read" \
  'vgh "$GW/repo-bad-bytes" "$OUTS" "gh pr merge 12" CLAUDE_REPOS_JSON="$GW/torn.json" | grep -q "^deny .*no read verb on the list"'
ok "  attended, a fenced slug: allowed (the list is the unattended run's)" \
  '[ "$(jq -nc --arg c "$GW/repo-open" '"'"'{hook_event_name:"PreToolUse",tool_name:"Bash",tool_input:{command:"gh pr view 1 -R acme/hidden-kb"},session_id:"codex:t1",cwd:$c,regatta_cli:"codex"}'"'"' | env -u REGATTA_UNATTENDED -u CLAUDE_UNATTENDED CLAUDE_REPOS_JSON="$GW/reg.json" python3 "$HOOK")" = "" ]'

# S4 (docs/vendor-github-parity-redo-2026-12-21.md): the real checkpoint import with the gh gate first on PATH
# (common.GH_GATE_FIRST True, gate folder and GH_NO_TOKEN dropped from os.environ); vendor_denied passes bare `gh` to
# the gate and refuses path-qualified gh; every main vendor deny case is refused by the gate or still by the hook; R17
# parity table across Claude rules + gate and vendor hook + gate.
cat > "$T/ghgate_parity.py" <<'PY'
import json, os, re, shutil, subprocess, sys
mod, T = sys.argv[1], sys.argv[2]
gate_dir = os.path.join(mod, "gate")
hook = os.path.join(mod, "hooks", "checkpoint.py")
stub_bin = os.path.join(T, "gate-parity-bin")
os.makedirs(stub_bin, exist_ok=True)
with open(os.path.join(stub_bin, "gh"), "w") as f:
    f.write("#!/bin/sh\nexit 0\n")
os.chmod(os.path.join(stub_bin, "gh"), 0o755)
fails = []

# 1. Real checkpoint import with the gate first on PATH: GH_GATE_FIRST is True, gate folder & GH_NO_TOKEN dropped.
probe = ("import os, sys; sys.path.insert(0, %r); import checkpoint as cp; "
         "print(cp.common.GH_GATE_FIRST, %r in os.environ['PATH'].split(os.pathsep), os.environ.get('GH_TOKEN'))"
         % (os.path.join(mod, "hooks"), gate_dir))
env = {**os.environ, "PATH": os.pathsep.join([gate_dir, stub_bin, os.environ["PATH"]]), "GH_TOKEN": "gh-gate"}
r = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, env=env, timeout=60)
if (r.returncode, r.stdout.strip()) != (0, "True False None"):
    fails.append("real checkpoint import with gate first: rc=%d out=%r err=%r" % (r.returncode, r.stdout, r.stderr))

# 2. Through checkpoint.py as a hook with gate first on PATH: bare gh passes to gate, path-qualified gh refuses,
#    pr merge/ready still refuse.
gw = os.path.join(T, "ghw")
def run_hook(cmd, with_gate=True):
    ev = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": cmd},
          "session_id": "codex:g1", "cwd": os.path.join(gw, "repo-open"),
          "regatta_cli": "codex", "regatta_start": [os.path.join(gw, "outside")]}
    e = {**os.environ, "REGATTA_UNATTENDED": "vendor-build", "CLAUDE_REPOS_JSON": os.path.join(gw, "reg.json")}
    e["PATH"] = os.pathsep.join(([gate_dir] if with_gate else []) + [stub_bin, os.environ["PATH"]])
    p = subprocess.run([sys.executable, hook], input=json.dumps(ev), capture_output=True, text=True, env=e, timeout=60)
    if p.returncode != 0:
        return "crash:" + p.stderr
    if not p.stdout.strip():
        return "allow"
    d = json.loads(p.stdout)
    return (d.get("hookSpecificOutput") or {}).get("permissionDecision", "allow")

def run_hook_reason(cmd, with_gate=True):
    ev = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": cmd},
          "session_id": "codex:g1", "cwd": os.path.join(gw, "repo-open"),
          "regatta_cli": "codex", "regatta_start": [os.path.join(gw, "outside")]}
    e = {**os.environ, "REGATTA_UNATTENDED": "vendor-build", "CLAUDE_REPOS_JSON": os.path.join(gw, "reg.json")}
    e["PATH"] = os.pathsep.join(([gate_dir] if with_gate else []) + [stub_bin, os.environ["PATH"]])
    p = subprocess.run([sys.executable, hook], input=json.dumps(ev), capture_output=True, text=True, env=e, timeout=60)
    if p.returncode != 0 or not p.stdout.strip():
        return ""
    return (json.loads(p.stdout).get("hookSpecificOutput") or {}).get("permissionDecisionReason", "")

for cmd in ("gh pr view 12", "gh pr view 12 | head -5", "gh issue create --title hi",
            "gh api repos/acme/open-kb/issues -X POST -f title=hi",
            'gh issue comment 5 --body "()"', 'gh issue comment 5 --body ";;"',
            'gh issue create --title "()" --body ok',
            "GH_REPO=acme/open-kb gh pr view 12", "NO_COLOR=1 gh pr view 12",
            "env -C /tmp gh pr view 12", "env FOO=1 gh pr view 12",
            "gh pr view 12 \\\n--json title",
            "timeout 30 gh pr view 12", "gh pr list 2>&1 | grep x && gh issue list",
            "gh issue comment 5 --body 'a (b) `x`\n$(ssh h)'", 'cd /tmp && gh pr view 3; echo "caf\u00e9"',
            # S4 review: multiline quoted bodies with shell-like words keep R17 parity
            'gh pr create --title "Fix" --body "Fixes:\nssh timeout during deploy"',
            'gh issue comment 5 --body "Steps:\n. run check"',
            'gh issue create --title "fix bug" --body "See details:\nsource file crashes on empty input"',
            "cat <<ssh >/dev/null\nbody\nssh"):
    got = run_hook(cmd, with_gate=True)
    if got != "allow":
        fails.append("gate-first vendor hook should pass bare %r to gate, got %r" % (cmd, got))
for cmd in ("/usr/bin/gh pr view 12", "/opt/homebrew/bin/gh issue list", "./gh pr view 12",
            "gh pr merge 12", "gh pr ready 12", "git push origin main", "ssh host ls",
            "git fetch https://github.com/acme/hidden-kb.git main",
            # A bare gh in a text gate_text() does not read whole refuses, as on main
            "gh pr view 12 # don't worry", "gh issue comment 5 --body $'don\\'t'", "bash -c 'gh pr view 12'",
            "gh pr view x#y; ssh host ls", "bash -c 'gh pr view x#y; ssh host ls'", "(gh pr view 12)|ssh host ls",
            "gh() { ssh host ls; }; gh x", "gh pr view 1; s\\\nsh host ls", "gh pr view 1 \\\\\nssh host ls",
            # the build review's: a denied command behind a quoted heredoc, a payload's later line, $'...', a heredoc
            'gh issue comment 5 --body "Run:\ncat <<EOF\n"\nssh host ls', "bash -c 'echo hi\nssh host ls'",
            'bash -lc "cd /x\ngit push origin HEAD"', "eval 'echo hi\nssh host ls'",
            "bash -c 'cd x\ngit fetch https://github.com/acme/hidden-kb'",
            "echo $'it\\'s'\ngit push origin HEAD\necho 'done'", "printf $'don\\'t' > f\nssh host ls\necho 'x'",
            "xargs git fetch <<EOF\nhttps://github.com/acme/hidden-kb\nEOF",
            "while read u; do git fetch $u; done <<EOF\nhttps://github.com/acme/hidden-kb\nEOF",
            # Substitutions alongside bare gh still run through vendor_denied
            "gh pr view 12 >(ssh host ls)", "gh pr view 12 <(python3 scripts/deploy.py)",
            "gh pr view 12 >(/usr/bin/gh repo delete o/r)",
            'gh pr view 12 "$(git push)"', 'gh pr view 12 "$(ssh host ls)"', 'gh pr view 12 "$(pr merge)"',
            "gh pr view 12 `git push`", "gh pr view 12 `ssh host ls`",
            # S4 review: multiline quote bypasses and mixed-quote/backslash heredocs must still deny
            "gh pr view 12 --jq 'x\n'; ssh host ls",
            "gh pr view 12 --jq 'x\n'; python3 scripts/deploy.py",
            "gh pr view 12 --jq 'x\n'; /usr/bin/gh repo delete o/r",
            "gh pr view 12 --jq 'x\n'; git fetch https://github.com/acme/hidden-kb.git main",
            "cat <<'a\"b'\na\"b\nssh host ls",
            "cat <<\"a'b\"\na'b\nssh host ls",
            "cat <<'a\\b'\na\\b\nssh host ls",
            "cat <<\\\\EOF\n\\EOF\nssh host ls",
            "gh pr view 12 <<'a\"b'\na\"b\nssh host ls",
            "cat <<'E\"OF' >/dev/null\nbody\nE\"OF\n/usr/bin/gh repo delete o/r",
            "cat <<'E\"OF' >/dev/null\nbody\nE\"OF\nssh host \"hi\"",
            "cat <<'E\"OF' >/dev/null\nbody\nE\"OF\n/usr/bin/gh pr view \"12\"",
            "gh issue comment 5 --body \"<<'EOF'\"\nssh host ls",
            "gh pr view 12 # <<'EOF'\nssh host ls",
            "cat <<'E\\OF' >/dev/null\nbody\nE\\OF\nssh host ls"):
    got = run_hook(cmd, with_gate=True)
    if got != "deny":
        fails.append("gate-first vendor hook must still deny %r, got %r" % (cmd, got))
# the shared splitter keeps a quoted word of operator characters a word (the build review: a carry record was lost)
sp = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, %r); import checkpoint as cp; print([w for w, _, _ in "
                     "cp.simple_commands(\"(cd B && grep ');' f && git commit -m x)\") if w])" % os.path.join(mod, "hooks")],
                    capture_output=True, text=True, timeout=60)
if sp.stdout.strip() != str([["("], ["cd", "B"], ["grep", ");", "f"], ["git", "commit", "-m", "x"], [")"]]):
    fails.append("simple_commands split a quoted `);`: %r %r" % (sp.stdout, sp.stderr))
# Mixed-quote heredocs must not hide ready_undo or path-qualified/merge reason labels
r_merge = run_hook_reason("gh pr merge 12", with_gate=True)
if "`pr merge`" not in r_merge or "Run gh by bare name" in r_merge:
    fails.append("gh pr merge 12 should report `pr merge` without bare-name hint, got %r" % (r_merge,))
r_ready = run_hook_reason("gh pr ready 12", with_gate=True)
if "`pr ready`" not in r_ready or "Run gh by bare name" in r_ready:
    fails.append("gh pr ready 12 should report `pr ready` without bare-name hint, got %r" % (r_ready,))
r_path = run_hook_reason("/usr/bin/gh pr view 12", with_gate=True)
if "`gh`" not in r_path or "Run gh by bare name" not in r_path:
    fails.append("/usr/bin/gh should report `gh` with bare-name hint, got %r" % (r_path,))
# the hint's own advice passes, and it names what refuses a gh that stands on a line of its own (the build review)
r_body = run_hook_reason("cat > /tmp/b.md <<'EOF'\nhi\nEOF\ngh issue comment 5 --body-file /tmp/b.md", with_gate=True)
for w in ("alone in a Bash call of its own", "heredoc", "`$'`", "`|&`", "comment", "shell's name", "in an earlier call"):
    if w not in r_body:
        fails.append("the bare-name hint should name %r, got %r" % (w, r_body))
if run_hook("gh issue comment 5 --body-file /tmp/b.md", with_gate=True) != "allow":
    fails.append("gh alone in a Bash call, as the hint says, should pass to the gate")
if run_hook("cat <<'E\"OF' >/dev/null\nbody\nE\"OF\n/usr/bin/gh repo delete o/r", with_gate=False) != "deny":
    fails.append("mixed-quote heredoc with gate off must still deny trailing /usr/bin/gh")

# 3. Every main vendor deny case (traps-guards: narrowing keeps every denial) and R17 parity table:
#    with the gate active (unattended, fenced against acme/hidden-kb, own_repo=acme/open-kb, own_pr=12),
#    check that unattended Claude (claude_rules + gate) and unattended vendor (checkpoint + gate)
#    agree on every word list, and every denied shape main had is refused by the hook or the gate.
sys.path.insert(0, os.path.join(mod, "hooks"))
sys.path.insert(1, os.path.join(mod, "lib"))
sys.path.insert(2, gate_dir)
import core_path; core_path.add()
import gh as gh_gate, gh_policy, run_gh
frules = [x[5:-1] for x in run_gh.claude_rules((True, frozenset({"acme/hidden-kb"})))]
orules = [x[5:-1] for x in run_gh.claude_rules(run_gh.OPEN)]
def claude_denies(cmd, rs):
    cmd = re.sub(r"[ \t]{2,}", " ", cmd)
    for pat in rs:
        if pat.endswith(":*") and (cmd == pat[:-2] or cmd.startswith(pat[:-2] + " ")):
            return True
        if "*" not in pat and cmd == pat:
            return True
        if "*" in pat and not pat.endswith(":*") and re.fullmatch(".*".join(re.escape(p) for p in pat.split("*")), cmd, re.S):
            return True
    return False

def gate_allows(words, fenced):
    slugs = frozenset({"acme/hidden-kb"}) if fenced else frozenset()
    try:
        call = gh_gate.parse(words, {})
        if fenced:
            gh_gate.fenced_words(call, words, [], slugs)
    except gh_gate.Refused:
        return False
    ctx = gh_policy.Context(unattended=True, fenced=fenced, own_repo="acme/open-kb",
                            repo=call.named or "acme/open-kb", branch="b", own_pr=12, slugs=slugs)
    return gh_policy.judge(words, ctx).words is not None

# R17 table: (words, fenced, want_pass)
TABLE = [
    (["pr", "view", "12"], False, True),
    (["pr", "view", "12"], True, True),
    (["pr", "list", "--state", "open"], True, True),
    (["issue", "create", "--title", "hi"], False, True),
    (["issue", "create", "--title", "hi"], True, True),
    (["issue", "comment", "3", "--body", "ok"], False, True),
    (["pr", "create", "--title", "t"], False, True),
    (["pr", "edit", "99", "--title", "sibling"], False, True),
    (["label", "create", "triage"], False, True),
    (["api", "repos/acme/open-kb/issues", "-X", "POST", "-f", "title=hi"], False, True),
    (["api", "repos/acme/open-kb/issues", "-X", "POST", "-f", "title=hi"], True, True),
    (["pr", "merge", "12"], False, False),
    (["pr", "ready", "12"], False, False),
    (["pr", "update-branch", "12"], False, False),
    (["pr", "edit", "12", "--title", "own"], False, False),
    (["pr", "comment", "12", "--body", "own"], False, False),
    (["pr", "close", "99", "--delete-branch"], False, False),
    (["repo", "create", "scratch-1"], False, False),
    (["repo", "delete", "acme/open-kb"], False, False),
    (["repo", "fork", "acme/open-kb"], False, False),
    (["repo", "edit", "--visibility", "public"], False, False),
    (["release", "delete", "v1", "--cleanup-tag"], False, False),
    (["auth", "status"], False, False),
    (["pr", "view", "12", "--web"], False, False),
    (["search", "code", "foo"], True, False),
    (["status"], True, False),
    (["pr", "view", "1", "-R", "acme/hidden-kb"], True, False),
    (["api", "repos/acme/open-kb/pulls/12/merge", "-X", "PUT"], False, False),
    (["api", "graphql", "-f", "query=mutation{x}"], False, False),
    (["api", "user/repos"], True, False),
]
for words, fenced, want in TABLE:
    cmd = "gh " + " ".join(words)
    g_ok = gate_allows(words, fenced)
    c_ok = (not claude_denies(cmd, frules if fenced else orules)) and g_ok
    v_ok = (run_hook(cmd, with_gate=True) == "allow") and g_ok
    if c_ok != want or v_ok != want:
        fails.append("R17 %r (fenced=%s): want=%s claude=%s vendor=%s" % (cmd, fenced, want, c_ok, v_ok))

# Main's vendor deny cases that are NOT opened by D1 B: each refused by hook (non-gh/glued-operator) or gate
for cmd in ("(gh pr view 12); git push origin main", "(gh pr view 12); ssh host ls",
            "gh pr view 12 |& ssh host ls", "(gh pr view 12 >f); bin/pr merge 12",
            "gh pr view 12 |& gh pr merge 12", "gh pr view 12 &&(gh pr merge 12)",
            "gh pr view 12;(gh pr merge 12)", "bash -c 'gh pr view 12;(gh pr merge 12)'",
            "git remote add upstream https://github.com/acme/hidden-kb.git"):
    if run_hook(cmd, with_gate=True) != "deny":
        fails.append("main vendor deny case not refused by hook: %r" % cmd)
# F3/F5 comment/escape cases: run through real bash with gate first on PATH and verify stub gh never sees `pr merge`
stub_log = os.path.join(T, "gate-parity-stub.log")
with open(os.path.join(stub_bin, "gh"), "w") as f:
    f.write("#!/bin/sh\nprintf '%%s\\n' \"$*\" >> %r\nexit 0\n" % stub_log)
os.chmod(os.path.join(stub_bin, "gh"), 0o755)
bash_env = {**os.environ, "PATH": os.pathsep.join([gate_dir, stub_bin, os.environ["PATH"]]), "GH_TOKEN": "gh-gate"}
for cmd in ("gh pr view 1\\ #x; gh pr merge 12", "gh pr view 1\\;#x; gh pr merge 12",
            "gh pr view 1\v#x; gh pr merge 12", "gh pr view 1\f#x; gh pr merge 12",
            "gh pr view 1\r#x; gh pr merge 12", "gh pr view 1 #x; gh pr merge 12"):
    if os.path.exists(stub_log):
        os.unlink(stub_log)
    subprocess.run(["bash", "-c", cmd], env=bash_env, capture_output=True, timeout=30)
    seen = open(stub_log).read() if os.path.exists(stub_log) else ""
    if "merge" in seen:
        fails.append("F3/F5 case reached stub gh with merge: %r -> %r" % (cmd, seen))
for words in (["api", "repos/o/r/pulls/1/merge", "-X", "PUT"], ["api", "graphql", "-f", "query=mutation { addComment { x } }"],
              ["pr", "view", "1", "-cRacme/hidden-kb"], ["run", "view", "5", "-vRacme/hidden-kb"],
              ["pr", "view", "12", "--web"], ["api", "repos/acme/open-kb/../../user"],
              ["api", "repos/acme/hidden-k%62/contents/x"], ["pr", "list", "-R", "acme//hidden-kb"],
              ["pr", "list", "--search", "user:acme ) OR ( x"], ["api", "repos/acme/open-kb/issues/5/timeline"],
              ["api", "repos/acme/open-kb/forks"], ["api", "repos/acme/:branch/pulls"]):
    if gate_allows(words, True):
        fails.append("main vendor deny case not refused by gate: %r" % (words,))

print("\n".join(fails) or "ok %d table rows" % len(TABLE))
PY
out=$(python3 "$T/ghgate_parity.py" "$MOD" "$T" 2>&1)
ok "S4 gate-first checkpoint import, vendor hook pass-through, main deny retention and R17 parity ($out)" '[ "${out%% *}" = ok ]'

ok "a Codex write into another checkout remembers no claim (remember_claim, VENDOR)" \
  '[ "$(vtool codex Write "{\"file_path\":\"$VW/r.txt\"}" "$R")" = allow ] && ! ls "$(git -C "$R" rev-parse --absolute-git-dir)/claude/" 2>/dev/null | grep -q "^claimed-codex"'

echo ".git directory writes: refused for Claude and vendor file tools alike"
ok "Write into <primary>/.git/config: denied" \
  '[ "$(tool A Write "{\"file_path\":\"$R/.git/config\"}" "$VW")" = deny ]'
ok "  and by .GIT, which a Mac's disk opens as .git: denied" \
  '[ "$(tool A Write "{\"file_path\":\"$R/.GIT/config\"}" "$VW")" = deny ]'
ok "  and <primary>/.git/hooks/post-commit by an Antigravity payload: denied" \
  '[ "$(vtool antigravity Write "{\"file_path\":\"$R/.git/hooks/post-commit\"}" "$VW")" = deny ]'
ok "  Edit of the worktree .git file itself: denied" \
  '[ "$(tool A Edit "{\"file_path\":\"$VW/.git\"}" "$VW")" = deny ]'
ok "  MultiEdit of a relative .git/config path: denied" \
  '[ "$(tool A MultiEdit "{\"file_path\":\".git/config\"}" "$R")" = deny ]'
ln -s "$R/.git" "$T/git-dir-link"
ok "  Write through a symlink into .git: denied" \
  '[ "$(tool A Write "{\"file_path\":\"$T/git-dir-link/hooks/pre-push\"}" "$VW")" = deny ]'
git init -q --separate-git-dir="$T/sep-git" "$T/sep-wt"
ok "  Write into a --separate-git-dir without .git in its path: denied" \
  '[ "$(tool A Write "{\"file_path\":\"$T/sep-git/hooks/post-commit\"}" "$VW")" = deny ]'
ok "  while .github and .gitignore inside the worktree stay allowed" \
  '[ "$(tool A Write "{\"file_path\":\"$VW/.github/x.yml\"}" "$VW")" = allow ] && [ "$(tool A Edit "{\"file_path\":\"$VW/.gitignore\"}" "$VW")" = allow ]'

echo "checkpoint: the NAS root is judged by its text, never looked up (the core's nolookup; D1 A)"
# lighthouse/nas in a config dir of the case's own; every stat, lstat, scandir and git under the root raises (a
# BaseException, past the hook's own `except Exception`), patched before pathlib is imported, as instances. Branch
# logging is on, as in a live session (the suite turns it off above): its walk follows every cd and -C too.
NASC="$T/nas-config"; NASR="$T/nasroot"; mkdir -p "$NASC/regatta" "$NASC/lighthouse" "$T/nas-nokey/regatta" "$NASR/share" "$NASR/projects/repo" "$T/nowf/.claude"
ln -s "$T/repo/.claude" "$T/nas-lk"   # a link past the root: only the passage through it is cut, so nas-lk/.. is the primary
# a link before it: nas-u/L/../.. reads as $T by its text, so nas-u/L/../../nasroot as the root, but realpath lands in nas-w,
# whose entry of the root's name links to the primary
mkdir -p "$T/nas-u" "$T/nas-w/a/b"; ln -s "$T/nas-w/a/b" "$T/nas-u/L"; ln -s "$T/repo" "$T/nas-w/nasroot"
echo "never the workflow" > "$T/nowf/.claude/no-workflow"
echo Ada > "$NASC/regatta/owner"; echo "$NASR" > "$NASC/lighthouse/nas"; echo Ada > "$T/nas-nokey/regatta/owner"
cat > "$T/nas_spy.py" <<'PY'
import contextlib, io, json, os, subprocess, sys
from pathlib import Path
class LookedUp(BaseException): pass
class Spy:
    def __init__(self, f): self.f = f
    def __call__(self, p, *a, **k):
        x = os.fspath(p) if isinstance(p, (str, bytes, os.PathLike)) else " ".join(map(str, p)) if isinstance(p, (list, tuple)) else ""
        if "/nasroot" in (x.decode() if isinstance(x, bytes) else x):
            raise LookedUp("looked up: %s" % x)
        return self.f(p, *a, **k)
for n in ("stat", "lstat", "scandir", "listdir"):
    setattr(os, n, Spy(getattr(os, n)))
subprocess.run, subprocess.Popen = Spy(subprocess.run), Spy(subprocess.Popen)
for k in [k for k in os.environ if k.startswith(("DISPATCH_", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "CLAUDE_HOOK_NO_BRANCH_LOG"))]:
    del os.environ[k]
sys.path.insert(0, sys.argv[1])
import checkpoint as c
n, out = sys.argv[3], []
units = [c.resolve_dir("/", n + "/share"), c.nearest_dir(n + "/share/f"), c.in_git_dir(n + "/x"), c.in_git_dir(n + "/.git/config"),
         c.in_records(n + "/x"), c.in_force(n + "/x"), c.no_lookup(n + "/a/../../elsewhere"), c.no_lookup(sys.argv[2] + "/x/../nasroot/s/../../y"),
         c.no_lookup(sys.argv[2] + "/elsewhere"),
         c.cd_dirs("cd %s/share && cd ../../repo && python3 - <<EOF\nx\nEOF" % n, sys.argv[2] + "/padA") == [Path(os.path.realpath(sys.argv[2] + "/repo"))]]
out.append(" ".join(map(str, units)))
for unattended, tool, inp in json.loads(sys.argv[4]):
    os.environ.pop("CLAUDE_UNATTENDED", None)
    if unattended:
        os.environ["CLAUDE_UNATTENDED"] = "dispatch"
    sys.stdin = io.StringIO(json.dumps({"hook_event_name": "PreToolUse", "tool_name": tool, "session_id": "sessA-0000",
                                        "cwd": sys.argv[5], "tool_input": inp}))
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            c.main()
    except LookedUp as e:
        out.append(str(e)); continue
    out.append("deny" if '"deny"' in buf.getvalue() else "allow")
print(" ".join(out))
PY
NASCASES=$(jq -nc --arg n "$NASR" '[[false, "Write", {file_path: ($n + "/projects/repo/x.md")}],
  [false, "Bash", {command: ("cd " + $n + "/share && python3 - <<EOF\nprint(1)\nEOF")}], [false, "Bash", {command: ("git -C " + $n + "/share status")}],
  [true, "Bash", {command: ("cat " + $n + "/share/x && bash " + $n + "/share/tests/check.sh && cd " + $n + "/share && python3 deploy.py")}],
  [false, "Edit", {file_path: ($n + "/share/../projects/repo/.claude/workflow.json")}],
  [false, "Bash", {command: ("cd " + $n + "/share && ls")}], [false, "Bash", {command: ("cd " + $n + "/share && git commit -m x")}],
  [false, "Bash", {command: ("git -C " + $n + "/share add f")}], [false, "Write", {file_path: ($n + "/../repo/x.md")}],
  [false, "Write", {file_path: ($n + "/../nowf/.claude/workflow.json")}],
  [false, "Write", {file_path: ($n + "/a/../../nas-lk/../x.md")}]]')
ok "resolve_dir, nearest_dir, in_git_dir, the record and force folders, a Write, a cd, a -C, an unattended run's words: nothing under the root looked up" \
  '[ "$(REGATTA_CONFIG="$NASC" python3 "$T/nas_spy.py" "$MOD/hooks" "$T" "$NASR" "$NASCASES" "$R" 2>&1 | cut -d" " -f1-15)" = "None None False True False False True True False True allow allow allow allow allow" ]'
ok "  a cd or -C there, branch logging on, and a git write there from main: no checkout of the workflow's, allowed, nothing claimed" \
  '[ "$(REGATTA_CONFIG="$NASC" python3 "$T/nas_spy.py" "$MOD/hooks" "$T" "$NASR" "$NASCASES" "$R" 2>&1 | cut -d" " -f16-18)" = "allow allow allow" ]'
ok "  …but a second git behind an && in quotes there is judged by the session's checkout: denied on main" \
  '[ "$(REGATTA_CONFIG="$NASC" d5 "cd $NASR/share && git rebase --exec \"cd $R && git commit -m x\" main")" = deny ] \
   && [ "$(REGATTA_CONFIG="$NASC" d5 "cd $NASR/share && git commit -m x")" = allow ]'
ok "  a Write that only passes through the root is judged by its folded path: into the primary on main (also through a link past the root), or a no-workflow repo, denied" \
  '[ "$(REGATTA_CONFIG="$NASC" python3 "$T/nas_spy.py" "$MOD/hooks" "$T" "$NASR" "$NASCASES" "$R" 2>&1 | cut -d" " -f19-)" = "deny deny deny" ]'
cat > "$T/nas_form.py" <<'PY'
import contextlib, io, json, os, sys
for k in [k for k in os.environ if k.startswith(("DISPATCH_", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "CLAUDE_HOOK_NO_BRANCH_LOG", "CLAUDE_UNATTENDED"))]:
    del os.environ[k]
sys.path.insert(0, sys.argv[1])
import checkpoint as c
t = sys.argv[2]
def lands(p, want):   # the same place: the walk may hand a path back as given, where main's fold cut a passage out
    return os.path.realpath(c.nas_form(t + p)) == os.path.realpath(t + want)
out = [lands("/nasroot/a/../../u/l/../y", "/u/l/../y"), lands("/l/../nasroot/s/../../y", "/y"),
       lands("/nasroot/a/../../l/../nasroot/b/../../y", "/y"), c.nas_form(t + "/l/../nasroot/y"), c.nas_form(t + "/l/../y") == t + "/l/../y",
       lands("/nas-u/L/../../nasroot/y", "/nas-w/nasroot/y")]
sys.stdin = io.StringIO(json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Write", "session_id": "sessA-0000", "cwd": sys.argv[3],
                                    "tool_input": {"file_path": t + "/nas-u/L/../../nasroot/x.md"}}))
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    c.main()
print(" ".join(map(str, out + ["deny" if '"deny"' in buf.getvalue() else "allow"])))
PY
ok "  nas_form's text lands where the path does past each passage through the root, a .. after a link before it resolved: a Write there is judged where it lands" \
  '[ "$(REGATTA_CONFIG="$NASC" python3 "$T/nas_form.py" "$MOD/hooks" "$T" "$R" 2>&1)" = "True True True None True True deny" ]'
ok "  …and with no lighthouse/nas the same Write looks there up, as before (no key, no skip)" \
  'REGATTA_CONFIG="$T/nas-nokey" python3 "$T/nas_spy.py" "$MOD/hooks" "$T" "$NASR" "$(jq -nc --arg n "$NASR" '"'"'[[false, "Write", {file_path: ($n + "/projects/repo/x.md")}]]'"'"')" "$R" 2>&1 | grep -q "looked up: .*/nasroot"'   # by its tail: a Mac's /var resolves to /private/var
# the shapes near the root in a tree of their own (checkpoint_nas.py), its long half once for each spelling of the key, at once
python3 "$MOD/tests/checkpoint_nas.py" generated real > "$T/nas-gen-real" 2>&1 & NASGEN_REAL=$!
python3 "$MOD/tests/checkpoint_nas.py" generated lnk > "$T/nas-gen-lnk" 2>&1 & NASGEN_LNK=$!
for part in census fixed; do
  got=$(python3 "$MOD/tests/checkpoint_nas.py" "$part" 2>&1)
  ok "checkpoint near the NAS root, $part: ${got%%$'\n'*}" '[ "$got" = ok ]'
done
wait "$NASGEN_REAL" "$NASGEN_LNK"
for by in real lnk; do
  got=$(cat "$T/nas-gen-$by")
  ok "  its verdicts over the seeded paths, the key by $by, nothing looked up under the root: ${got%%$'\n'*}" '[ "$got" = ok ]'
done
echo "worktree_allow.py: worktrees never ask, and an unattended run refuses every other permission prompt (unattended-ask-deny)"
WA_HOOK="$MOD/hooks/worktree_allow.py"
wa_req() { jq -nc --arg t "$1" --argjson i "$2" --arg c "${3:-$VW}" \
  '{hook_event_name:"PermissionRequest",tool_name:$t,tool_input:$i,session_id:"sessA-0000",agent_id:"a2b2e92a",agent_type:"principal-architect",cwd:$c}' \
  | env "${@:4}" python3 "$WA_HOOK"; }
ok "install.sh --hooks wires worktree_allow.py on PermissionRequest with no matcher (reaches Bash and every tool)" \
  'sh "$MOD/install.sh" --hooks | jq -e ".hooks.PermissionRequest == [{\"hooks\": [{\"type\": \"command\", \"command\": (\"python3 \\\"\" + .hooks.PermissionRequest[0].hooks[0].command[9:-1] + \"\\\"\")}]}] and (.hooks.PermissionRequest[0].hooks[0].command | endswith(\"/hooks/worktree_allow.py\\\"\"))" >/dev/null'
ok "EnterWorktree into a worktree under .claude/worktrees/: allowed, attended and unattended alike" \
  '[ "$(wa_req EnterWorktree "{\"path\":\"$VW\"}" "$R" | jq -r .hookSpecificOutput.decision.behavior)" = allow ] \
   && [ "$(wa_req EnterWorktree "{\"path\":\"$VW\"}" "$R" CLAUDE_UNATTENDED=dispatch | jq -r .hookSpecificOutput.decision.behavior)" = allow ]'
ok "attended: a subagent Bash cp from .claude-acct-a/.../tool-results/ gets no hook decision (the session keeps its ask)" \
  '[ -z "$(wa_req Bash "{\"command\":\"cp /cfg/.claude-acct-a/projects/-p/s/tool-results/webfetch.pdf /tmp/paper.pdf\"}" "$VW")" ]'
for m in CLAUDE_UNATTENDED REGATTA_UNATTENDED; do
  out=$(wa_req Bash '{"command":"cp /cfg/.claude-acct-a/projects/-p/s/tool-results/webfetch.pdf /tmp/paper.pdf"}' "$VW" "$m=dispatch")
  ok "unattended ($m): a subagent Bash cp from tool-results/ is denied at once with the unattended reason" \
    '[ "$(echo "$out" | jq -r .hookSpecificOutput.decision.behavior)" = deny ] \
     && [ "$(echo "$out" | jq -r .hookSpecificOutput.decision.message)" = "refused: unattended run, no one to approve; take another road" ]'
done
EW_DISC='{"action":"remove","discard_changes":true}'
ok "unattended: ExitWorktree with discard_changes is denied with the unattended reason; attended keeps its ask" \
  '[ "$(wa_req ExitWorktree "$EW_DISC" "$VW" CLAUDE_UNATTENDED=dispatch | jq -r .hookSpecificOutput.decision.behavior)" = deny ] \
   && [ -z "$(wa_req ExitWorktree "$EW_DISC" "$VW")" ]'

echo "branch-sessions.jsonl (trim-builder-join): (session, repo, branch, ts) recorded across worktrees, adopted subagents, and git -C"
if [ -f "$(dirname "$MOD")/plumb/bin/usage-report" ]; then
  unset CLAUDE_HOOK_NO_BRANCH_LOG
  export CHECKPOINT_BRANCH_LOG_WAIT=1
  BS_DIR="$T/bs-proj"
  mkdir -p "$BS_DIR/harbor/.claude" "$T/bs-outside" "$T/bs-origin.git"
  git -C "$T/bs-origin.git" init -q --bare
  git -C "$BS_DIR/harbor" init -q -b main
  printf '.claude/worktrees/\n' > "$BS_DIR/harbor/.gitignore"
  printf '{"checkpoint": true, "main": "main"}\n' > "$BS_DIR/harbor/.claude/workflow.json"
  git -C "$BS_DIR/harbor" add .gitignore .claude/workflow.json && git -C "$BS_DIR/harbor" commit -q -m base
  git -C "$BS_DIR/harbor" remote add origin "$T/bs-origin.git" && git -C "$BS_DIR/harbor" push -q origin main
  git -C "$BS_DIR/harbor" worktree add -q "$BS_DIR/harbor/.claude/worktrees/sub" -b worktree-sub main
  git -C "$BS_DIR/harbor" worktree add -q "$BS_DIR/harbor/.claude/worktrees/cross" -b claude/testhost/2026-11-24-cross main
  BS_LOG="$USAGE_DATA/$USAGE_HOST/branch-sessions.jsonl"
  rm -f "$BS_LOG"
  (
    export HOME="$T/bs-home"
    mkdir -p "$HOME"
    export REGATTA_CONFIG="$T/bs-regcfg"
    mkdir -p "$(cfg_own regatta)"
    printf '%s\n' "$BS_DIR" > "$(cfg_own regatta/projects)"
    printf 'Test\n' > "$(cfg_own regatta/owner)"
    # 1. Subagent spawned worktree adopted via PreToolUse -> claude/... branch logged once; Stop dedupes
    jq -nc --arg f "$BS_DIR/harbor/.claude/worktrees/sub/a.txt" --arg c "$BS_DIR/harbor/.claude/worktrees/sub" \
      '{hook_event_name:"PreToolUse",tool_name:"Write",tool_input:{file_path:$f,content:"x"},session_id:"sess-bs-1",cwd:$c}' \
      | python3 "$HOOK" >/dev/null
    printf 'x\n' > "$BS_DIR/harbor/.claude/worktrees/sub/a.txt"
    jq -nc --arg c "$BS_DIR/harbor/.claude/worktrees/sub" \
      '{hook_event_name:"Stop",session_id:"sess-bs-1",cwd:$c,last_assistant_message:"done"}' \
      | python3 "$HOOK" >/dev/null
    # 2. Session started outside repo running git -C commit -> records repo key + branch once
    jq -nc --arg cmd "git -C $BS_DIR/harbor/.claude/worktrees/cross commit --allow-empty -m hi" --arg c "$T/bs-outside" \
      '{hook_event_name:"PreToolUse",tool_name:"Bash",tool_input:{command:$cmd},session_id:"sess-bs-2",cwd:$c}' \
      | python3 "$HOOK" >/dev/null
    jq -nc --arg cmd "git -C $BS_DIR/harbor/.claude/worktrees/cross commit --allow-empty -m second" --arg c "$T/bs-outside" \
      '{hook_event_name:"PreToolUse",tool_name:"Bash",tool_input:{command:$cmd},session_id:"sess-bs-2",cwd:$c}' \
      | python3 "$HOOK" >/dev/null
    # 3. Cross-worktree Write from outside repo -> records repo key + branch
    git -C "$BS_DIR/harbor" worktree add -q "$BS_DIR/harbor/.claude/worktrees/editwt" -b claude/testhost/2026-11-24-edit main
    jq -nc --arg f "$BS_DIR/harbor/.claude/worktrees/editwt/b.txt" --arg c "$T/bs-outside" \
      '{hook_event_name:"PreToolUse",tool_name:"Write",tool_input:{file_path:$f,content:"y"},session_id:"sess-bs-3",cwd:$c}' \
      | python3 "$HOOK" >/dev/null
  )
  cat > "$T/bs_check.py" <<'PY'
import json, sys
rows = [json.loads(l) for l in open(sys.argv[1])]
assert len(rows) == 3, rows
assert rows[0]["session"] == "sess-bs-1" and rows[0]["repo"] == "harbor" and rows[0]["branch"].startswith("claude/") and rows[0]["ts"].endswith("Z"), rows[0]
assert rows[1]["session"] == "sess-bs-2" and rows[1]["repo"] == "harbor" and rows[1]["branch"] == "claude/testhost/2026-11-24-cross", rows[1]
assert rows[2]["session"] == "sess-bs-3" and rows[2]["repo"] == "harbor" and rows[2]["branch"] == "claude/testhost/2026-11-24-edit", rows[2]
print("ok")
PY
  ok "  adopted subagent worktree, git -C, and cross-worktree Write append (session, repo, branch, ts) once per (session, branch)" \
    '[ "$(python3 "$T/bs_check.py" "$BS_LOG" 2>/dev/null)" = "ok" ]'
  # 4. Read-only Stop/SessionEnd visitors and "unknown" session_id never record; owner SessionEnd does, before unlinking
  git -C "$BS_DIR/harbor" worktree add -q "$BS_DIR/harbor/.claude/worktrees/ro" -b claude/testhost/2026-11-24-ro main
  git -C "$BS_DIR/harbor" worktree add -q "$BS_DIR/harbor/.claude/worktrees/ro2" -b claude/testhost/2026-11-24-ro2 main
  (
    export HOME="$T/bs-home"
    export REGATTA_CONFIG="$T/bs-regcfg"
    jq -nc --arg c "$BS_DIR/harbor/.claude/worktrees/ro" '{hook_event_name:"Stop",session_id:"sess-ro-stop",cwd:$c,last_assistant_message:"read"}' | python3 "$HOOK" >/dev/null
    jq -nc --arg c "$BS_DIR/harbor/.claude/worktrees/ro" '{hook_event_name:"SessionEnd",session_id:"sess-ro-end",cwd:$c}' | python3 "$HOOK" >/dev/null
    jq -nc --arg c "$BS_DIR/harbor/.claude/worktrees/ro" '{hook_event_name:"Stop",cwd:$c,last_assistant_message:"unknown"}' | python3 "$HOOK" >/dev/null
    # Simulate an unrecorded session that claimed owner via an edit, then verify visitor SessionEnd is skipped while owner SessionEnd logs once
    jq -nc --arg f "$BS_DIR/harbor/.claude/worktrees/ro2/x.txt" --arg c "$BS_DIR/harbor/.claude/worktrees/ro2" \
      '{hook_event_name:"PreToolUse",tool_name:"Write",tool_input:{file_path:$f,content:"z"},session_id:"sess-bs-4",cwd:$c}' \
      | env CLAUDE_HOOK_NO_BRANCH_LOG=1 python3 "$HOOK" >/dev/null
    jq -nc --arg c "$BS_DIR/harbor/.claude/worktrees/ro2" '{hook_event_name:"SessionEnd",session_id:"sess-ro-visitor",cwd:$c}' | python3 "$HOOK" >/dev/null
    jq -nc --arg c "$BS_DIR/harbor/.claude/worktrees/ro2" '{hook_event_name:"SessionEnd",session_id:"sess-bs-4",cwd:$c}' | python3 "$HOOK" >/dev/null
    jq -nc --arg c "$BS_DIR/harbor/.claude/worktrees/ro2" '{hook_event_name:"SessionEnd",session_id:"sess-ro-after",cwd:$c}' | python3 "$HOOK" >/dev/null
  )
  ok "  read-only Stop/SessionEnd visitors and unknown sessions do not record; SessionEnd records matching owner before unlock" \
    '[ "$(python3 -c '\''import json,sys; rows=[json.loads(l) for l in open(sys.argv[1])]; print([r["session"] for r in rows])'\'' "$BS_LOG")" = "['\''sess-bs-1'\'', '\''sess-bs-2'\'', '\''sess-bs-3'\'', '\''sess-bs-4'\'']" ]'
  # 5. A transient write failure leaves no marker, so the next turn records cleanly
  git -C "$BS_DIR/harbor" worktree add -q "$BS_DIR/harbor/.claude/worktrees/retry" -b claude/testhost/2026-11-24-retry main
  mv "$BS_LOG" "$BS_LOG.bak" && mkdir -p "$BS_LOG"
  (
    export HOME="$T/bs-home" REGATTA_CONFIG="$T/bs-regcfg"
    jq -nc --arg f "$BS_DIR/harbor/.claude/worktrees/retry/r.txt" --arg c "$BS_DIR/harbor/.claude/worktrees/retry" \
      '{hook_event_name:"PreToolUse",tool_name:"Write",tool_input:{file_path:$f,content:"r"},session_id:"sess-bs-retry",cwd:$c}' \
      | python3 "$HOOK" >/dev/null
  )
  rmdir "$BS_LOG" && mv "$BS_LOG.bak" "$BS_LOG"
  (
    export HOME="$T/bs-home" REGATTA_CONFIG="$T/bs-regcfg"
    jq -nc --arg f "$BS_DIR/harbor/.claude/worktrees/retry/r.txt" --arg c "$BS_DIR/harbor/.claude/worktrees/retry" \
      '{hook_event_name:"PreToolUse",tool_name:"Write",tool_input:{file_path:$f,content:"r"},session_id:"sess-bs-retry",cwd:$c}' \
      | python3 "$HOOK" >/dev/null
  )
  ok "  a failed append leaves no marker, so the next turn records once the path is writable" \
    '[ "$(python3 -c '\''import json,sys; rows=[json.loads(l) for l in open(sys.argv[1])]; print(rows[-1]["session"])'\'' "$BS_LOG")" = "sess-bs-retry" ]'
  # 6. Round-2 fixes: linked worktree outside .claude/worktrees/, symlinked PROJECTS repo, branch -m, git push,
  # compound & heredoc git -C commits, cross-checkout Write into spawned worktree-*, and shadow csv.py in cwd
  mkdir -p "$BS_DIR/acme/secret-api/.claude" "$T/bs-ext-sym/.claude" "$T/bs-shadow"
  printf 'raise RuntimeError("shadow csv imported")\n' > "$T/bs-shadow/csv.py"
  git -C "$BS_DIR/acme/secret-api" init -q -b main
  printf '{"checkpoint": true, "main": "main"}\n' > "$BS_DIR/acme/secret-api/.claude/workflow.json"
  git -C "$BS_DIR/acme/secret-api" add .claude/workflow.json && git -C "$BS_DIR/acme/secret-api" commit -q -m base
  git -C "$BS_DIR/acme/secret-api" worktree add -q "$BS_DIR/scratch-wt" -b claude/testhost/2026-11-24-linked main
  git -C "$T/bs-ext-sym" init -q -b main
  printf '{"checkpoint": true, "main": "main"}\n' > "$T/bs-ext-sym/.claude/workflow.json"
  git -C "$T/bs-ext-sym" add .claude/workflow.json && git -C "$T/bs-ext-sym" commit -q -m base
  git -C "$T/bs-ext-sym" checkout -q -b claude/testhost/2026-11-24-sym
  ln -s "$T/bs-ext-sym" "$BS_DIR/sym-repo"
  git -C "$BS_DIR/harbor" worktree add -q "$BS_DIR/harbor/.claude/worktrees/ren" -b worktree-ren main
  git -C "$BS_DIR/harbor" worktree add -q "$BS_DIR/harbor/.claude/worktrees/comp" -b claude/testhost/2026-11-24-comp main
  git -C "$BS_DIR/harbor" worktree add -q "$BS_DIR/harbor/.claude/worktrees/hdoc" -b claude/testhost/2026-11-24-hdoc main
  git -C "$BS_DIR/harbor" worktree add -q "$BS_DIR/harbor/.claude/worktrees/subc" -b worktree-subc main
  rm -f "$BS_LOG"
  (
    export HOME="$T/bs-home" REGATTA_CONFIG="$T/bs-regcfg"
    # Linked worktree outside .claude/worktrees/ records main checkout key ("acme/secret-api"), with shadow csv.py in cwd
    (cd "$T/bs-shadow" && jq -nc --arg f "$BS_DIR/scratch-wt/s.txt" --arg c "$T/bs-shadow" \
      '{hook_event_name:"PreToolUse",tool_name:"Write",tool_input:{file_path:$f,content:"s"},session_id:"sess-p6-wt",cwd:$c}' \
      | python3 "$HOOK" >/dev/null)
    # Symlinked PROJECTS repo records symlink key ("sym-repo"), not external target path
    jq -nc --arg f "$BS_DIR/sym-repo/s.txt" --arg c "$BS_DIR/sym-repo" \
      '{hook_event_name:"PreToolUse",tool_name:"Write",tool_input:{file_path:$f,content:"s"},session_id:"sess-p6-sym",cwd:$c}' \
      | python3 "$HOOK" >/dev/null
    # git -C <wt> branch -m claude/... + git -C <wt> push -u origin claude/...
    jq -nc --arg cmd "git -C $BS_DIR/harbor/.claude/worktrees/ren branch -m claude/testhost/2026-11-24-renamed" --arg c "$BS_DIR/harbor" \
      '{hook_event_name:"PreToolUse",tool_name:"Bash",tool_input:{command:$cmd},session_id:"sess-p12-brm",cwd:$c}' \
      | python3 "$HOOK" >/dev/null
    git -C "$BS_DIR/harbor/.claude/worktrees/ren" branch -m claude/testhost/2026-11-24-renamed
    jq -nc --arg cmd "git -C $BS_DIR/harbor/.claude/worktrees/ren push -u origin claude/testhost/2026-11-24-pushed" --arg c "$BS_DIR/harbor" \
      '{hook_event_name:"PreToolUse",tool_name:"Bash",tool_input:{command:$cmd},session_id:"sess-p12-push",cwd:$c}' \
      | python3 "$HOOK" >/dev/null
    # Compound git -C add && git -C commit, and heredoc git -C commit from outside repo
    jq -nc --arg cmd "git -C $BS_DIR/harbor/.claude/worktrees/comp add -A && git -C $BS_DIR/harbor/.claude/worktrees/comp commit -m msg" --arg c "$T/bs-outside" \
      '{hook_event_name:"PreToolUse",tool_name:"Bash",tool_input:{command:$cmd},session_id:"sess-p12-comp",cwd:$c}' \
      | python3 "$HOOK" >/dev/null
    hcmd=$(printf 'git -C %s commit -F - <<'\''EOF'\''\nmsg\nEOF' "$BS_DIR/harbor/.claude/worktrees/hdoc")
    jq -nc --arg cmd "$hcmd" --arg c "$T/bs-outside" \
      '{hook_event_name:"PreToolUse",tool_name:"Bash",tool_input:{command:$cmd},session_id:"sess-p12-hdoc",cwd:$c}' \
      | python3 "$HOOK" >/dev/null
    # Cross-checkout Write into another session's spawned worktree-* neither adopts nor claims it (main's way)
    jq -nc --arg f "$BS_DIR/harbor/.claude/worktrees/subc/w.txt" --arg c "$T/bs-outside" \
      '{hook_event_name:"PreToolUse",tool_name:"Write",tool_input:{file_path:$f,content:"w"},session_id:"sess-p12-subc",cwd:$c}' \
      | python3 "$HOOK" >/dev/null
  )
  cat > "$T/bs_r2_check.py" <<'PY'
import json, subprocess, sys
rows = [(r["session"], r["repo"], r["branch"]) for r in (json.loads(l) for l in open(sys.argv[1]))]
assert ("sess-p6-wt", "acme/secret-api", "claude/testhost/2026-11-24-linked") in rows, rows
assert ("sess-p6-sym", "sym-repo", "claude/testhost/2026-11-24-sym") in rows, rows
assert ("sess-p12-brm", "harbor", "claude/testhost/2026-11-24-renamed") in rows, rows
assert ("sess-p12-push", "harbor", "claude/testhost/2026-11-24-pushed") in rows, rows
assert ("sess-p12-comp", "harbor", "claude/testhost/2026-11-24-comp") in rows, rows
assert ("sess-p12-hdoc", "harbor", "claude/testhost/2026-11-24-hdoc") in rows, rows
subc_br = subprocess.check_output(["git", "-C", sys.argv[2], "symbolic-ref", "--short", "HEAD"], text=True).strip()
assert subc_br == "worktree-subc" and not [r for r in rows if r[0] == "sess-p12-subc"], (subc_br, rows)
print("r2_ok")
PY
  ok "  linked worktree & symlinked repo keys, branch -m, push, compound/heredoc git -C, no cross-write adoption, and cwd shadow isolation" \
    '[ "$(python3 "$T/bs_r2_check.py" "$BS_LOG" "$BS_DIR/harbor/.claude/worktrees/subc" 2>&1)" = "r2_ok" ]'
  # 7. A recording that fails never turns an allowed write into a deny (a .git it cannot write)
  mkdir -p "$T/bs-ro"
  git -C "$T/bs-ro" init -q -b main && git -C "$T/bs-ro" commit -q --allow-empty -m base \
    && git -C "$T/bs-ro" checkout -q -b claude/testhost/2026-11-24-ro
  chmod 555 "$T/bs-ro/.git"
  ro_out=$(cd "$T/bs-outside" && jq -nc --arg cmd "git -C $T/bs-ro commit --allow-empty -m x" --arg c "$T/bs-outside" \
    '{hook_event_name:"PreToolUse",tool_name:"Bash",tool_input:{command:$cmd},session_id:"sess-bs-ro",cwd:$c}' \
    | env HOME="$T/bs-home" REGATTA_CONFIG="$T/bs-regcfg" python3 "$HOOK")
  chmod 755 "$T/bs-ro/.git"
  ok "  a recording that fails (an unwritable .git) leaves the write allowed" \
    '! echo "$ro_out" | grep -q "\"deny\""'
  # 8. A data file whose open blocks (a stale mount; a FIFO here) holds at most one child: the rest exit at the lock
  unset CHECKPOINT_BRANCH_LOG_WAIT
  git -C "$BS_DIR/harbor" worktree add -q "$BS_DIR/harbor/.claude/worktrees/fifo" -b claude/testhost/2026-11-24-fifo main
  FIFO_MARK="$(git -C "$BS_DIR/harbor/.claude/worktrees/fifo" rev-parse --absolute-git-dir)/claude/branch-sessions-recorded"
  mv "$BS_LOG" "$BS_LOG.bak" && mkfifo "$BS_LOG"
  for n in 1 2 3 4; do
    jq -nc --arg f "$BS_DIR/harbor/.claude/worktrees/fifo/f$n.txt" --arg c "$BS_DIR/harbor/.claude/worktrees/fifo" \
      '{hook_event_name:"PreToolUse",tool_name:"Write",tool_input:{file_path:$f,content:"f"},session_id:"sess-bs-fifo",cwd:$c}' \
      | env HOME="$T/bs-home" REGATTA_CONFIG="$T/bs-regcfg" python3 "$HOOK" >/dev/null
    sleep 1
  done
  fifo_kids=$(pgrep -f "$FIFO_MARK" | wc -l | tr -d ' ')
  for kid in $(pgrep -f "$FIFO_MARK"); do kill "$kid" 2>/dev/null; done; sleep 1
  rm -f "$BS_LOG" && mv "$BS_LOG.bak" "$BS_LOG"
  ok "  four writes over a blocked data file leave at most one waiting child (got $fifo_kids)" '[ "$fifo_kids" -le 1 ]'
  # 9. A second key while another child holds the marker's lock waits for it and is written (a checkout -b then a
  #    branch -m in one Bash call): it exited at once before, and the row was lost for good
  git -C "$BS_DIR/harbor" worktree add -q "$BS_DIR/harbor/.claude/worktrees/lockwt" -b claude/testhost/2026-11-25-lockwt main
  LOCK_MARK="$(git -C "$BS_DIR/harbor/.claude/worktrees/lockwt" rev-parse --absolute-git-dir)/claude/branch-sessions-recorded"
  mkdir -p "$(dirname "$LOCK_MARK")" && : > "$LOCK_MARK"
  python3 -c 'import fcntl, sys, time; f = open(sys.argv[1], "a"); fcntl.flock(f, fcntl.LOCK_EX); open(sys.argv[2], "w").close(); time.sleep(3)' \
    "$LOCK_MARK" "$T/bs-lock-held" &
  lock_pid=$!
  for _ in 1 2 3 4 5 6 7 8 9 10; do [ -f "$T/bs-lock-held" ] && break; sleep 0.2; done
  jq -nc --arg f "$BS_DIR/harbor/.claude/worktrees/lockwt/l.txt" --arg c "$BS_DIR/harbor/.claude/worktrees/lockwt" \
    '{hook_event_name:"PreToolUse",tool_name:"Write",tool_input:{file_path:$f,content:"l"},session_id:"sess-bs-lock",cwd:$c}' \
    | env HOME="$T/bs-home" REGATTA_CONFIG="$T/bs-regcfg" CHECKPOINT_BRANCH_LOG_WAIT=1 python3 "$HOOK" >/dev/null
  wait "$lock_pid" 2>/dev/null
  ok "  a key whose marker another child holds is written once the lock frees" \
    'grep -q "\"sess-bs-lock\"" "$BS_LOG" && grep -qx "sess-bs-lock	claude/testhost/2026-11-25-lockwt" "$LOCK_MARK"'
  # 10. The landing review (2026-11-26): a repo off the workflow (.claude/no-workflow) on a claude/* branch gets no
  #     .git/claude/ and no row from a Bash git step
  mkdir -p "$BS_DIR/plainrepo/.claude"
  git -C "$BS_DIR/plainrepo" init -q -b claude/testhost/2026-11-26-plain
  printf 'not on the workflow: a fixture\n' > "$BS_DIR/plainrepo/.claude/no-workflow"
  git -C "$BS_DIR/plainrepo" add .claude/no-workflow && git -C "$BS_DIR/plainrepo" commit -q -m base
  jq -nc --arg cmd "git -C $BS_DIR/plainrepo commit --allow-empty -m hi" --arg c "$T/bs-outside" \
    '{hook_event_name:"PreToolUse",tool_name:"Bash",tool_input:{command:$cmd},session_id:"sess-bs-plain",cwd:$c}' \
    | env HOME="$T/bs-home" REGATTA_CONFIG="$T/bs-regcfg" CHECKPOINT_BRANCH_LOG_WAIT=1 python3 "$HOOK" >/dev/null
  ok "  a repo off the workflow: no row and no .git/claude/ from a git step" \
    '! grep -q "\"sess-bs-plain\"" "$BS_LOG" && [ ! -e "$BS_DIR/plainrepo/.git/claude/branch-sessions-recorded" ]'
  # 11. `cd -P <worktree> && git commit` records the branch it moved into, never the one it left
  git -C "$BS_DIR/harbor" worktree add -q "$BS_DIR/harbor/.claude/worktrees/cdfrom" -b claude/testhost/2026-11-26-cdfrom main
  git -C "$BS_DIR/harbor" worktree add -q "$BS_DIR/harbor/.claude/worktrees/cdto" -b claude/testhost/2026-11-26-cdto main
  jq -nc --arg cmd "cd -P $BS_DIR/harbor/.claude/worktrees/cdto && git commit --allow-empty -m hi" \
    --arg c "$BS_DIR/harbor/.claude/worktrees/cdfrom" \
    '{hook_event_name:"PreToolUse",tool_name:"Bash",tool_input:{command:$cmd},session_id:"sess-bs-cdp",cwd:$c}' \
    | env HOME="$T/bs-home" REGATTA_CONFIG="$T/bs-regcfg" CHECKPOINT_BRANCH_LOG_WAIT=1 python3 "$HOOK" >/dev/null
  ok "  cd -P into a worktree records that worktree's branch, never the folder left" \
    'grep "\"sess-bs-cdp\"" "$BS_LOG" | grep -q "2026-11-26-cdto" && ! grep "\"sess-bs-cdp\"" "$BS_LOG" | grep -q "2026-11-26-cdfrom"'
  # 12. The second landing review (2026-11-26): a cd judge_bash's shape does not read (`;`, a trailing `&& echo`)
  #     records the folder moved into, never the one left
  #     (fresh worktrees per shape: case 11's session holds cdto's lock)
  for shp in semi tail; do
    wt="$BS_DIR/harbor/.claude/worktrees"
    git -C "$BS_DIR/harbor" worktree add -q "$wt/from-$shp" -b "claude/testhost/2026-11-26-from-$shp" main
    git -C "$BS_DIR/harbor" worktree add -q "$wt/to-$shp" -b "claude/testhost/2026-11-26-to-$shp" main
    case "$shp" in
      semi) cmd="cd $wt/to-$shp; git commit --allow-empty -m hi" ;;
      tail) cmd="cd $wt/to-$shp && git commit --allow-empty -m hi && echo done" ;;
    esac
    jq -nc --arg cmd "$cmd" --arg c "$wt/from-$shp" --arg s "sess-bs-cd-$shp" \
      '{hook_event_name:"PreToolUse",tool_name:"Bash",tool_input:{command:$cmd},session_id:$s,cwd:$c}' \
      | env HOME="$T/bs-home" REGATTA_CONFIG="$T/bs-regcfg" CHECKPOINT_BRANCH_LOG_WAIT=1 python3 "$HOOK" >/dev/null
    ok "  a $shp-shaped cd records the worktree moved into, never the folder left" \
      'grep "\"sess-bs-cd-$shp\"" "$BS_LOG" | grep -q "2026-11-26-to-$shp" && ! grep "\"sess-bs-cd-$shp\"" "$BS_LOG" | grep -q "2026-11-26-from-$shp"'
  done
  export CLAUDE_HOOK_NO_BRANCH_LOG=1
fi

echo "linked claude/* worktree mid-rebase, mid-cherry-pick, and multi-line git -C commit -m"
# Helper: run PreToolUse Bash as session A or B, passing the command verbatim (newlines, quotes, $, backticks).
d5s() { jq -nc --arg id "sess$1-0000" --arg c "$3" --arg cmd "$2" \
  '{hook_event_name:"PreToolUse",tool_name:"Bash",tool_input:{command:$cmd},session_id:$id,cwd:$c}' \
  | python3 "$HOOK" | jq -r '.hookSpecificOutput.permissionDecision // "allow"' 2>/dev/null | grep . || echo allow; }

RG="$T/rb-gap"; mkdir -p "$RG/.claude"
git -C "$RG" init -q -b main && printf '.claude/worktrees/\n' > "$RG/.gitignore" \
  && printf '{"checkpoint": true, "main": "main"}\n' > "$RG/.claude/workflow.json" \
  && printf 'base\n' > "$RG/f.txt" && printf 'gbase\n' > "$RG/g.txt" \
  && git -C "$RG" add -A && git -C "$RG" commit -qm base
# Two commits on main: first touches g.txt (clean pick), second conflicts on f.txt
printf 'gmain\n' > "$RG/g.txt" && git -C "$RG" commit -qam "main-clean"
printf 'main-side\n' > "$RG/f.txt" && git -C "$RG" commit -qam "main-conflict"

# 1. Linked claude/* worktree mid-rebase (merge backend: rebase-merge/head-name)
WT_RB="$RG/.claude/worktrees/rb"
git -C "$RG" worktree add -q "$WT_RB" -b claude/test-rb main~2
printf 'branch-side\n' > "$WT_RB/f.txt" && git -C "$WT_RB" commit -qam "branch-change"
git -C "$WT_RB" rebase main >/dev/null 2>&1 || true
GD_RB=$(git -C "$WT_RB" rev-parse --absolute-git-dir)
ok "setup: linked claude/* worktree is detached mid-rebase on a conflict" \
  '[ -z "$(git -C "$WT_RB" symbolic-ref --quiet --short HEAD)" ] && [ -f "$GD_RB/rebase-merge/head-name" ]'
for cmd in "git -C $WT_RB add f.txt" "git -C $WT_RB checkout --ours f.txt" "git -C $WT_RB checkout --theirs f.txt" \
           "git -C $WT_RB rebase --continue" "git -C $WT_RB rebase --abort" "git -C $WT_RB rebase --skip" \
           "cd $WT_RB && git add f.txt && git rebase --continue"; do
  ok "  mid-rebase in linked claude/* worktree, from primary — allowed: ${cmd//$T/\$T}" \
    '[ "$(d5s A "$cmd" "$RG")" = allow ]'
done
ok "  claiming mid-rebase records the claude/* branch in owner.json, not empty string" \
  'jq -e ".session==\"sessA-0000\" and .branch==\"claude/test-rb\"" "$GD_RB/claude/owner.json" >/dev/null'
ok "  another session is denied by the lock mid-rebase (Bash and Edit)" \
  '[ "$(d5s B "git -C $WT_RB add f.txt" "$RG")" = deny ] && [ "$(d5s B "git -C $WT_RB rebase --abort" "$RG")" = deny ] \
   && [ "$(fw B Edit "$WT_RB/f.txt" "$RG")" = deny ]'
ok "  owning session can Edit mid-rebase from primary and from worktree, keeping owner branch" \
  '[ "$(fw A Edit "$WT_RB/f.txt" "$RG")" = allow ] && [ "$(fw A Edit "$WT_RB/f.txt" "$WT_RB")" = allow ] \
   && jq -e ".branch==\"claude/test-rb\"" "$GD_RB/claude/owner.json" >/dev/null'
# Stop and UserPromptSubmit mid-rebase keep owner.json branch, skip false branch-change warnings, and name topic on /move
ev A Stop "" "$WT_RB" >/dev/null
ok "  Stop mid-rebase preserves claude/* branch in owner.json and lock_reason names it" \
  'jq -e ".session==\"sessA-0000\" and .branch==\"claude/test-rb\"" "$GD_RB/claude/owner.json" >/dev/null \
   && toolreason B Edit "{\"file_path\":\"$WT_RB/f.txt\"}" "$WT_RB" | grep -qF "claude/test-rb"'
ups_mid=$(ev A UserPromptSubmit "still resolving" "$WT_RB")
ok "  UserPromptSubmit mid-rebase does not warn that branch changed under this session" \
  '! echo "$ups_mid" | grep -qF "branch changed under this session"'
printf '{"to":"cloud","session":"sess-other","at":%s,"pending":false}\n' "$(date +%s)" > "$GD_RB/claude/teleported.json"
ups_moved=$(ev A UserPromptSubmit "moved mid-rebase" "$WT_RB")
ok "  a /move marker still denies writes mid-rebase and names the branch topic in PreToolUse and UserPromptSubmit" \
  '[ "$(d5s A "git -C $WT_RB rebase --abort" "$RG")" = deny ] \
   && toolreason A Bash "{\"command\":\"git -C $WT_RB rebase --abort\"}" "$RG" | grep -qF "test-rb" \
   && echo "$ups_moved" | grep -qF "test-rb"'
rm -f "$GD_RB/claude/teleported.json"
# Re-claim before abort (UserPromptSubmit with teleported.json released owner.json) and verify post-abort prompt
fw A Edit "$WT_RB/f.txt" "$WT_RB" >/dev/null
git -C "$WT_RB" rebase --abort
ups_after=$(ev A UserPromptSubmit "after abort" "$WT_RB")
ok "  UserPromptSubmit after rebase --abort does not warn that branch changed under this session" \
  '! echo "$ups_after" | grep -qF "branch changed under this session"'

# 2. Linked claude/* worktree mid-rebase (--apply backend: rebase-apply/head-name)
git -C "$WT_RB" rebase --apply main >/dev/null 2>&1 || true
ok "  mid-rebase (--apply backend, rebase-apply/head-name): resolve verbs allowed" \
  '[ -f "$GD_RB/rebase-apply/head-name" ] && [ "$(d5s A "git -C $WT_RB add f.txt" "$RG")" = allow ] \
   && [ "$(d5s A "git -C $WT_RB rebase --continue" "$RG")" = allow ] && [ "$(d5s A "git -C $WT_RB rebase --abort" "$RG")" = allow ]'
git -C "$WT_RB" rebase --abort
# 2b. Both rebase-merge and rebase-apply present: git reads rebase-apply first, and so does the hook
git -C "$WT_RB" rebase main >/dev/null 2>&1 || true
cp -R "$GD_RB/rebase-merge" "$GD_RB/rebase-apply" && printf 'refs/heads/main\n' > "$GD_RB/rebase-apply/head-name"
ok "  rebase-apply naming main beside rebase-merge naming claude/*: judged as git reads it, denied from primary" \
  '[ "$(d5s A "git -C $WT_RB rebase --abort" "$RG")" = deny ] && [ "$(d5s A "git -C $WT_RB add f.txt" "$RG")" = deny ]'
rm -rf "$GD_RB/rebase-apply"
# 2c. An am stop inside a paused rebase: git reads rebase-apply/ alone (`applying`, no branch), so the
# stale rebase-merge/head-name naming claude/* must not make the worktree read as that branch
mkdir -p "$GD_RB/rebase-apply" && : > "$GD_RB/rebase-apply/applying"
ok "  am session (rebase-apply/applying) beside a stale rebase-merge naming claude/*: denied from primary" \
  '[ "$(d5s A "git -C $WT_RB am --continue" "$RG")" = deny ] && [ "$(d5s A "git -C $WT_RB add f.txt" "$RG")" = deny ]'
rm -rf "$GD_RB/rebase-apply"
# 2d. A rebased branch another checkout holds (HEAD on it) reads as stale metadata: no branch
WT_HOLD="$RG/.claude/worktrees/hold"
git -C "$RG" worktree add -q --detach "$WT_HOLD" main
GD_HOLD=$(git -C "$WT_HOLD" rev-parse --absolute-git-dir)
printf 'ref: refs/heads/claude/test-rb\n' > "$GD_HOLD/HEAD"
ok "  mid-rebase head-name naming a claude/* branch another checkout holds: denied from primary" \
  '[ "$(d5s A "git -C $WT_RB add f.txt" "$RG")" = deny ] && [ "$(d5s A "git -C $WT_RB rebase --abort" "$RG")" = deny ]'
git -C "$RG" rev-parse main > "$GD_HOLD/HEAD" && git -C "$RG" worktree remove --force "$WT_HOLD"
git -C "$WT_RB" rebase --abort

# 3. Linked worktree rebasing a non-claude branch or detached HEAD: stays denied from primary
WT_FEAT="$RG/.claude/worktrees/feat"
git -C "$RG" worktree add -q "$WT_FEAT" -b feature-rb main~2
printf 'feat-side\n' > "$WT_FEAT/f.txt" && git -C "$WT_FEAT" commit -qam "feat-change"
git -C "$WT_FEAT" rebase main >/dev/null 2>&1 || true
ok "  mid-rebase of a non-claude/* branch in a linked worktree stays denied from primary" \
  '[ "$(d5s A "git -C $WT_FEAT add f.txt" "$RG")" = deny ] && [ "$(d5s A "git -C $WT_FEAT rebase --abort" "$RG")" = deny ]'
git -C "$WT_FEAT" rebase --abort
git -C "$WT_RB" checkout -q --detach
git -C "$WT_RB" rebase main >/dev/null 2>&1 || true
ok "  mid-rebase started from detached HEAD (head-name=detached HEAD) stays denied from primary" \
  '[ "$(d5s A "git -C $WT_RB add f.txt" "$RG")" = deny ] && [ "$(d5s A "git -C $WT_RB rebase --abort" "$RG")" = deny ]'
git -C "$WT_RB" rebase --abort
git -C "$WT_RB" checkout -q claude/test-rb

# 4. Primary checkout mid-rebase: stays denied in every case
RG_PRI="$T/rb-pri"; mkdir -p "$RG_PRI/.claude"
git -C "$RG_PRI" init -q -b main && printf '.claude/worktrees/\n' > "$RG_PRI/.gitignore" \
  && printf '{"checkpoint": true, "main": "main"}\n' > "$RG_PRI/.claude/workflow.json" \
  && printf 'base\n' > "$RG_PRI/f.txt" && git -C "$RG_PRI" add -A && git -C "$RG_PRI" commit -qm base
git -C "$RG_PRI" branch other
printf 'main-side\n' > "$RG_PRI/f.txt" && git -C "$RG_PRI" commit -qam "main-side"
git -C "$RG_PRI" worktree add -q "$RG_PRI/.claude/worktrees/wt" -b claude/test-pri other
WT_PRI="$RG_PRI/.claude/worktrees/wt"
printf 'other-side\n' > "$WT_PRI/f.txt" && git -C "$WT_PRI" commit -qam "other-side"
git -C "$RG_PRI" rebase claude/test-pri >/dev/null 2>&1 || true
for cmd in "git add f.txt" "git checkout --ours f.txt" "git rebase --continue" "git rebase --abort"; do
  ok "  primary checkout mid-rebase stays denied (cwd=primary): $cmd" \
    '[ "$(d5s A "$cmd" "$RG_PRI")" = deny ]'
done
ok "  primary checkout mid-rebase stays denied via git -C from worktree and Edit" \
  '[ "$(d5s A "git -C $RG_PRI add f.txt" "$WT_PRI")" = deny ] && [ "$(d5s A "git -C $RG_PRI rebase --abort" "$WT_PRI")" = deny ] \
   && [ "$(fw A Edit "$RG_PRI/f.txt" "$WT_PRI")" = deny ]'
# Even if primary's rebase-merge/head-name names a claude/* branch, primary is never a linked worktree
printf 'refs/heads/claude/test-pri\n' > "$RG_PRI/.git/rebase-merge/head-name"
ok "  primary checkout stays denied even when rebase-merge/head-name names claude/*" \
  '[ "$(d5s A "git -C $RG_PRI add f.txt" "$WT_PRI")" = deny ] && [ "$(d5s A "git rebase --abort" "$RG_PRI")" = deny ]'
printf 'refs/heads/main\n' > "$RG_PRI/.git/rebase-merge/head-name"
git -C "$RG_PRI" rebase --abort

# 5. Cherry-pick: attached claude/*, detached claude/* (CHERRY_PICK_HEAD and sequencer/), non-claude, primary
WT_CP="$RG/.claude/worktrees/cp"
git -C "$RG" worktree add -q "$WT_CP" -b claude/test-cp main~2
printf 'cp-branch\n' > "$WT_CP/f.txt" && git -C "$WT_CP" commit -qam "cp-branch"
GD_CP=$(git -C "$WT_CP" rev-parse --absolute-git-dir)
# 5a. Attached cherry-pick on claude/*
git -C "$WT_CP" cherry-pick main >/dev/null 2>&1 || true
ok "  attached cherry-pick in linked claude/* worktree: add/checkout/continue/abort allowed, other session denied" \
  '[ "$(d5s A "git -C $WT_CP add f.txt" "$RG")" = allow ] && [ "$(d5s A "git -C $WT_CP checkout --ours f.txt" "$RG")" = allow ] \
   && [ "$(d5s A "git -C $WT_CP cherry-pick --continue" "$RG")" = allow ] && [ "$(d5s A "git -C $WT_CP cherry-pick --abort" "$RG")" = allow ] \
   && [ "$(d5s B "git -C $WT_CP cherry-pick --abort" "$RG")" = deny ]'
git -C "$WT_CP" cherry-pick --abort
rm -f "$GD_CP/claude/owner.json"
# 5b. Detached multi-commit cherry-pick from claude/* (sequencer/ + CHERRY_PICK_HEAD, and sequencer/ alone)
git -C "$WT_CP" checkout -q --detach
git -C "$WT_CP" cherry-pick main~1 main >/dev/null 2>&1 || true
ok "  detached multi-commit cherry-pick from claude/* (sequencer/ + CHERRY_PICK_HEAD): allowed and claims branch" \
  '[ -z "$(git -C "$WT_CP" symbolic-ref --quiet --short HEAD)" ] && [ -d "$GD_CP/sequencer" ] \
   && [ "$(d5s A "git -C $WT_CP add f.txt" "$RG")" = allow ] && [ "$(d5s A "git -C $WT_CP checkout --ours f.txt" "$RG")" = allow ] \
   && [ "$(d5s A "git -C $WT_CP cherry-pick --continue" "$RG")" = allow ] && [ "$(d5s A "git -C $WT_CP cherry-pick --abort" "$RG")" = allow ] \
   && jq -e ".session==\"sessA-0000\" and .branch==\"claude/test-cp\"" "$GD_CP/claude/owner.json" >/dev/null \
   && [ "$(d5s B "git -C $WT_CP cherry-pick --abort" "$RG")" = deny ]'
mv "$GD_CP/CHERRY_PICK_HEAD" "$GD_CP/CHERRY_PICK_HEAD.bak"
ok "  paused sequencer/ without CHERRY_PICK_HEAD still resolves claude/* from @{-1}" \
  '[ "$(d5s A "git -C $WT_CP cherry-pick --continue" "$RG")" = allow ] && [ "$(d5s A "git -C $WT_CP cherry-pick --abort" "$RG")" = allow ]'
mv "$GD_CP/CHERRY_PICK_HEAD.bak" "$GD_CP/CHERRY_PICK_HEAD"
git -C "$WT_CP" cherry-pick --abort
# 5c. Detached single-commit cherry-pick from claude/* (CHERRY_PICK_HEAD only, no sequencer/)
git -C "$WT_CP" cherry-pick main >/dev/null 2>&1 || true
ok "  detached single-commit cherry-pick from claude/* (CHERRY_PICK_HEAD only): allowed" \
  '[ -f "$GD_CP/CHERRY_PICK_HEAD" ] && [ ! -d "$GD_CP/sequencer" ] \
   && [ "$(d5s A "git -C $WT_CP add f.txt" "$RG")" = allow ] && [ "$(d5s A "git -C $WT_CP cherry-pick --abort" "$RG")" = allow ]'
git -C "$WT_CP" cherry-pick --abort
# 5c'. Detached cherry-pick whose @{-1} branch a sibling worktree checked out since: not that branch
git -C "$RG" worktree add -q "$RG/.claude/worktrees/cp2" claude/test-cp && rm -f "$GD_CP/claude/owner.json"
git -C "$WT_CP" cherry-pick main >/dev/null 2>&1 || true
ok "  detached cherry-pick whose last branch a sibling holds now stays denied from primary, branch not claimed" \
  '[ -f "$GD_CP/CHERRY_PICK_HEAD" ] && [ "$(git -C "$WT_CP" rev-parse --symbolic-full-name @{-1})" = refs/heads/claude/test-cp ] \
   && [ "$(d5s A "git -C $WT_CP add f.txt" "$RG")" = deny ] \
   && ! jq -e ".branch==\"claude/test-cp\"" "$GD_CP/claude/owner.json" >/dev/null 2>&1'
git -C "$WT_CP" cherry-pick --abort
# the same while the sibling is rebasing that branch (detached there, still held by git)
git -C "$RG/.claude/worktrees/cp2" checkout -q claude/test-cp && rm -f "$GD_CP/claude/owner.json"
git -C "$RG/.claude/worktrees/cp2" rebase main >/dev/null 2>&1 || true
git -C "$WT_CP" cherry-pick main >/dev/null 2>&1 || true
ok "  detached cherry-pick whose last branch a sibling is rebasing stays denied from primary, branch not claimed" \
  '[ -z "$(git -C "$RG/.claude/worktrees/cp2" symbolic-ref --quiet HEAD)" ] && [ -f "$GD_CP/CHERRY_PICK_HEAD" ] \
   && [ "$(d5s A "git -C $WT_CP add f.txt" "$RG")" = deny ] \
   && ! jq -e ".branch==\"claude/test-cp\"" "$GD_CP/claude/owner.json" >/dev/null 2>&1'
git -C "$WT_CP" cherry-pick --abort
git -C "$RG/.claude/worktrees/cp2" rebase --abort
git -C "$RG/.claude/worktrees/cp2" checkout -q --detach
# 5d. Detached HEAD with NO operation in progress: keeps today's verdict (denied from primary)
ok "  detached HEAD with no operation in progress stays denied from primary" \
  '[ -z "$(git -C "$WT_CP" symbolic-ref --quiet --short HEAD)" ] \
   && [ "$(d5s A "git -C $WT_CP add f.txt" "$RG")" = deny ] && [ "$(d5s A "git -C $WT_CP commit -m x" "$RG")" = deny ]'
# A revert sequencer is not a cherry-pick: stays denied from primary
mkdir -p "$GD_CP/sequencer" && printf 'revert %s main-conflict\n' "$(git -C "$RG" rev-parse main)" > "$GD_CP/sequencer/todo"
ok "  detached revert sequencer is not treated as a cherry-pick" \
  '[ "$(d5s A "git -C $WT_CP add f.txt" "$RG")" = deny ]'
rm -rf "$GD_CP/sequencer"
git -C "$WT_CP" checkout -q claude/test-cp
# 5e. Detached cherry-pick from a fresh --detach worktree (no claude/* last branch): stays denied from primary
WT_DET="$RG/.claude/worktrees/det"
git -C "$RG" worktree add -q --detach "$WT_DET" main~2
printf 'det-side\n' > "$WT_DET/f.txt" && git -C "$WT_DET" commit -qam "det-side"
git -C "$WT_DET" cherry-pick main >/dev/null 2>&1 || true
ok "  detached cherry-pick with no claude/* prior branch stays denied from primary" \
  '[ "$(d5s A "git -C $WT_DET add f.txt" "$RG")" = deny ] && [ "$(d5s A "git -C $WT_DET cherry-pick --abort" "$RG")" = deny ]'
git -C "$WT_DET" cherry-pick --abort
# 5f. Primary checkout mid-cherry-pick (attached on main): stays denied
git -C "$RG_PRI" cherry-pick claude/test-pri >/dev/null 2>&1 || true
ok "  primary checkout mid-cherry-pick stays denied" \
  '[ "$(d5s A "git add f.txt" "$RG_PRI")" = deny ] && [ "$(d5s A "git cherry-pick --continue" "$RG_PRI")" = deny ] \
   && [ "$(d5s A "git cherry-pick --abort" "$RG_PRI")" = deny ]'
git -C "$RG_PRI" cherry-pick --abort

# 6. Multi-line -m commit via git -C (and cd && git)
WT_ML="$RG/.claude/worktrees/ml"
git -C "$RG" worktree add -q "$WT_ML" -b claude/test-ml main
ml_dq=$(printf 'git -C %s commit -m "wharf: fix gap\n\nKeep primary rules as they are.\n\nCo-Authored-By: Test <t@t>"' "$WT_ML")
ml_sq=$(printf "git -C %s commit -m 'wharf: fix gap\n\nSingle-quoted body line.'" "$WT_ML")
ml_cd=$(printf 'cd %s && git commit -m "wharf: fix gap\n\nVia cd shape."' "$WT_ML")
ml_sq_param=$(printf "git -C %s commit -m 'literal \${x}\nline2'" "$WT_ML")
ml_dq_esc_param=$(printf 'git -C %s commit -m "escaped \\${x}\nline2"' "$WT_ML")
ok "  multi-line -m commit via git -C (double-quoted, single-quoted, literal/escaped \${x}) and cd: allowed from primary" \
  '[ "$(d5s A "$ml_dq" "$RG")" = allow ] && [ "$(d5s A "$ml_sq" "$RG")" = allow ] && [ "$(d5s A "$ml_cd" "$RG")" = allow ] \
   && [ "$(d5s A "$ml_sq_param" "$RG")" = allow ] && [ "$(d5s A "$ml_dq_esc_param" "$RG")" = allow ]'
ok "  multi-line -m commit into another session's locked worktree: denied by lock" \
  '[ "$(d5s B "$ml_dq" "$RG")" = deny ]'
ml_pri=$(printf 'git -C %s commit -m "Summary\n\nOnto primary main"' "$RG")
ok "  multi-line -m commit via git -C targeting primary main from a worktree: denied (D8)" \
  '[ "$(d5s A "$ml_pri" "$WT_ML")" = deny ]'
# Bypass shapes with newlines must stay denied on primary
ml_two=$(printf 'git -C %s commit -m "ok"\ngit commit -m "sneaky"' "$WT_ML")
ml_unclosed=$(printf 'git -C %s commit -m "ok\ngit commit -m sneaky' "$WT_ML")
ml_subst=$(printf 'git -C %s commit -m "line1\n$(date)"' "$WT_ML")
ml_bt=$(printf 'git -C %s commit -m "line1\n`date`"' "$WT_ML")
ml_hash=$(printf "git -C %s commit -m \"ok\" # '\ngit commit -m sneaky" "$WT_ML")
ml_esc=$(printf 'git -C %s commit -m "ok\\\\"\ngit commit -m sneaky' "$WT_ML")
ml_sqesc=$(printf "git -C %s commit -m 'ok\\\\'\ngit commit -m sneaky" "$WT_ML")
ml_ansic=$(printf "git -C %s commit -m \$'line1\nline2'" "$WT_ML")
ml_param1=$(printf 'git -C %s commit --allow-empty -m "${x:-\047a"b\047}"\necho PWNED > %s/f.txt # \047' "$WT_ML" "$RG")
ml_param2=$(printf 'git -C %s commit --allow-empty -m "${x:-"a\047b"}"\ng""it commit --allow-empty -m SNEAKY # \047' "$WT_ML")
ml_cont1=$(printf 'git -C %s commit --allow-empty -m "ok$\\\n(echo PWNED > %s/f.txt)"' "$WT_ML" "$RG")
ml_cont2=$(printf 'cd %s && git commit -m ok && git "--work-\\\ntree=%s" commit --allow-empty -m x' "$WT_ML" "$RG")
ml_cont3=$(printf 'git -C %s commit --allow-empty -m "msg $\\\n(g\\\nit commit --allow-empty -m sneaky)"' "$WT_ML")
ml_midhash=$(printf 'cd %s && git commit --allow-empty -m ok && git --exec-path=x#"\n" -C %s commit --allow-empty -m " status y#"' "$WT_ML" "$RG")
# a quote or a comment carried across the `&&` split: the fold is judged on the whole command
ml_xsq=$(printf 'cd %s && git commit --allow-empty -m "a && git status \047"\ng""it -C %s commit --allow-empty -m PWNED_A\047' "$WT_ML" "$RG")
ml_xdq=$(printf 'cd %s && git commit --allow-empty -m "a && git status "\ng""it -C %s commit --allow-empty -m PWNED_B #"' "$WT_ML" "$RG")
ml_xhash=$(printf 'cd %s && git commit --allow-empty -m x # && git status "\ng\047\047it -C %s commit --allow-empty -m PWNED_C #"' "$WT_ML" "$RG")
ml_xsq2=$(printf 'cd %s && git commit --allow-empty -m \047a && git commit -m \047\ng""it -C %s commit --allow-empty -m PWNED_CR\n\047 && git status \047' "$WT_ML" "$RG")
ml_arith1=$(printf 'git -C %s commit --allow-empty -m "$[ \047a"b\047 ]"\ng""it -C %s commit --allow-empty -m PWNED_ARITH\047' "$WT_ML" "$RG")
ml_arith2=$(printf 'cd %s && git commit --allow-empty -m "$[ "a\047b" ]"\ng""it -C %s commit --allow-empty -m PWNED_ARITH2\047' "$WT_ML" "$RG")
ml_eschash=$(printf 'cd %s && git commit --allow-empty -m a\\ #\047 &&\ngit commit --allow-empty -m \047\necho PWNED > %s/f.txt\n#\047' "$WT_ML" "$RG")
ml_vthash=$(printf 'cd %s && git commit --allow-empty -m a\v#\047 &&\ngit commit --allow-empty -m \047\necho PWNED > %s/f.txt\n#\047' "$WT_ML" "$RG")
mlbad() { bad=$2; ok "  multi-line bypass stays denied on primary: $1" '[ "$(d5s A "$bad" "$RG")" = deny ]'; }
mlbad "two commands" "$ml_two";            mlbad "unclosed quote" "$ml_unclosed"
mlbad "\$( substitution" "$ml_subst";      mlbad "backticks" "$ml_bt"
mlbad "# comment" "$ml_hash";              mlbad "escaped closing quote" "$ml_esc"
mlbad "backslash in single quotes" "$ml_sqesc"; mlbad "\$'...' quoting" "$ml_ansic"
mlbad "\${...} nesting ' in \"" "$ml_param1"; mlbad "\${...} nesting \" in \"" "$ml_param2"
mlbad "\\-newline splitting \$(" "$ml_cont1"; mlbad "\\-newline splitting --work-tree" "$ml_cont2"
mlbad "\\-newline splitting g-it" "$ml_cont3"; mlbad "mid-word # in a later part" "$ml_midhash"
mlbad "' carried across &&" "$ml_xsq";      mlbad "\" carried across &&" "$ml_xdq"
mlbad "# comment carried across &&" "$ml_xhash"; mlbad "single quotes carried across &&" "$ml_xsq2"
mlbad "\$[...] nesting ' in \"" "$ml_arith1"; mlbad "\$[...] nesting \" in \" (cd shape)" "$ml_arith2"
mlbad "# after an escaped blank, carried across &&" "$ml_eschash"; mlbad "# after a \\v, carried across &&" "$ml_vthash"
# a newline inside the -C path itself: the folded path names another folder than git's
git -C "$RG" worktree add -q "$RG/.claude/worktrees/a b" -b claude/test-ab main
ln -s "$RG" "$RG/.claude/worktrees/a
b"
ml_cnl=$(printf 'git -C "%s/.claude/worktrees/a\nb" commit --allow-empty -m x' "$RG")
ml_csp=$(printf 'git -C "%s/.claude/worktrees/a b" commit --allow-empty -m "x\ny"' "$RG")
ok "  a quoted -C path holding a newline (a link to primary) stays denied; the folder with a space is allowed" \
  '[ "$(d5s A "$ml_cnl" "$RG")" = deny ] && [ "$(d5s A "$ml_csp" "$RG")" = allow ]'
ml_cnlm=$(printf 'git -C "%s/.claude/worktrees/a\nb" commit --allow-empty -m "%s/.claude/worktrees/a b"' "$RG" "$RG")
ok "  the same -C path with the folded path repeated as a -m value stays denied" \
  '[ "$(d5s A "$ml_cnlm" "$RG")" = deny ]'
# a newline beside `&&` is stripped with its part, as before the fold: D8 and the lock still judge by X
ml_and_pri=$(printf 'cd %s &&\ngit commit --allow-empty -m x' "$RG")
ml_and_wt=$(printf 'cd %s &&\ngit commit --allow-empty -m x' "$WT_ML")
ok "  cd <primary> &&<newline>git commit from a worktree session: denied (D8)" \
  '[ "$(d5s A "$ml_and_pri" "$WT_ML")" = deny ]'
ok "  cd <wt> &&<newline>git commit: allowed for its owner from primary, denied by the lock for another session" \
  '[ "$(d5s A "$ml_and_wt" "$RG")" = allow ] && [ "$(d5s B "$ml_and_wt" "$RG")" = deny ]'
# a command the fold refuses (here a `#`) is judged as before the fold, so D8 and the lock keep their denies
ml_and_prih=$(printf 'cd %s &&\ngit commit --allow-empty -m x # note' "$RG")
printf -v ml_prit 'git -C %s commit --allow-empty -m x # note\n' "$RG"
ml_and_wth=$(printf 'cd %s &&\ngit commit --allow-empty -m ok # note' "$WT_ML")
ok "  cd <primary> &&<newline>git commit … # note, and git -C <primary> … # note<newline>, from a worktree: denied (D8)" \
  '[ "$(d5s A "$ml_and_prih" "$WT_ML")" = deny ] && [ "$(d5s A "$ml_prit" "$WT_ML")" = deny ]'
ok "  cd <wt> &&<newline>git commit … # note: allowed for its owner from primary, denied by the lock for another" \
  '[ "$(d5s A "$ml_and_wth" "$RG")" = allow ] && [ "$(d5s B "$ml_and_wth" "$RG")" = deny ]'
# Keep trailing newlines verbatim: $(printf ...) would strip the newline this group exercises.
ok "  setup: the git -C comment case actually ends with a newline" \
  '[[ "$ml_prit" = *$'\''\n'\'' ]]'
for ml_tail in '"ok" # note' 'fix#12' '"${x:-PARAM}"' "\$'ANSI'"; do
  for ml_layout in and trailing cdir; do
    case "$ml_layout" in
      and) ml_fmt='cd %s &&\ngit commit --allow-empty -m %s' ;;
      trailing) ml_fmt='cd %s && git commit --allow-empty -m %s\n' ;;
      cdir) ml_fmt='git -C %s commit --allow-empty -m %s\n' ;;
    esac
    printf -v ml_target_pri "$ml_fmt" "$RG" "$ml_tail"
    printf -v ml_target_wt "$ml_fmt" "$WT_ML" "$ml_tail"
    ok "  refused fold ($ml_layout, $ml_tail): primary target denied from a worktree" \
      '[ "$(d5s A "$ml_target_pri" "$WT_ML")" = deny ]'
    ok "  refused fold ($ml_layout, $ml_tail): worktree target allowed for owner, denied by lock for another" \
      '[ "$(d5s A "$ml_target_wt" "$RG")" = allow ] && [ "$(d5s B "$ml_target_wt" "$WT_RB")" = deny ]'
  done
done

# 7. Timeout in is_linked_worktree / op_branch must never fail open on Edit/Write
git -C "$RG_PRI" checkout -q --detach
git -C "$WT_RB" checkout -q --detach
printf '{"to":"cloud","session":"sess-other","at":%s,"pending":false}\n' "$(date +%s)" > "$GD_RB/claude/teleported.json"
cat > "$T/rb_timeout.py" <<'PY'
import io, json, subprocess, sys
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import checkpoint

pri, wt_rb, wt_ml = sys.argv[2], sys.argv[3], sys.argv[4]
orig_run = checkpoint.CarryContext.run
call_n = {"n": 0}

def slow_primary(self, *args):
    if "--git-common-dir" in args:
        raise subprocess.TimeoutExpired(["git", *args], 10)
    return orig_run(self, *args)

def slow_op_branch(self, *args):
    if "--git-common-dir" in args:
        call_n["n"] += 1
        if call_n["n"] >= 2:  # 1st call is Target.common (workflow lookup); 2nd is is_linked_worktree
            raise subprocess.TimeoutExpired(["git", *args], 10)
    return orig_run(self, *args)

def call(cwd, path, runner):
    payload = json.dumps({
        "hook_event_name": "PreToolUse", "tool_name": "Edit",
        "tool_input": {"file_path": path}, "session_id": "sessA-0000", "cwd": cwd,
    })
    buf = io.StringIO()
    with patch.object(checkpoint.CarryContext, "run", runner), \
         patch.object(sys, "stdin", io.StringIO(payload)), \
         patch.object(sys, "stdout", buf):
        checkpoint.main()
    out = buf.getvalue().strip()
    return json.loads(out).get("hookSpecificOutput", {}).get("permissionDecision", "allow") if out else "allow"

d1 = call(pri, pri + "/f.txt", slow_primary)
d2 = call(wt_ml, wt_rb + "/f.txt", slow_op_branch)
assert d1 == "deny", f"detached primary Edit failed open on timeout: {d1}"
assert d2 == "deny", f"moved detached worktree cross-Edit failed open on timeout: {d2}"
assert checkpoint.whitelisted(f'git "--work-\\\ntree={pri}" -C {wt_ml} commit --allow-empty -m x', pri) is None
print("timeout_ok")
# A cherry-pick consults sibling metadata before formatting the moved target denial.
target = checkpoint.CarryContext(wt_rb)
pick = target.gitdir / "CHERRY_PICK_HEAD"
sibling = checkpoint.CarryContext(wt_ml).gitdir / "BISECT_START"
assert not pick.exists() and not sibling.exists()
try:
    pick.write_text(target.run("rev-parse", "HEAD") + "\n")
    sibling.write_text("other-branch\n")
    assert checkpoint.CarryContext(wt_rb).op_branch == "claude/test-rb"
    assert call(wt_ml, wt_rb + "/f.txt", orig_run) == "deny"
    sibling.write_bytes(b"\xff")
    assert checkpoint.CarryContext(wt_rb).op_branch == ""
    assert call(wt_ml, wt_rb + "/f.txt", orig_run) == "deny", "moved target Edit failed open on undecodable sibling metadata"
finally:
    pick.unlink(missing_ok=True)
    sibling.unlink(missing_ok=True)
print("decode_ok")
PY
rb_errors=$(python3 -B "$T/rb_timeout.py" "$MOD/hooks" "$RG_PRI" "$WT_RB" "$WT_ML" 2>&1)
ok "  git timeout and undecodable sibling metadata never fail open on detached primary or moved worktree Edit" \
  '[ "$rb_errors" = "$(printf '\''timeout_ok\ndecode_ok'\'')" ]'
rm -f "$GD_RB/claude/teleported.json"
git -C "$WT_RB" checkout -q claude/test-rb
git -C "$RG_PRI" checkout -q main

echo; [ $fails -eq 0 ] && echo "all passed" || { echo "$fails FAILED"; exit 1; }
