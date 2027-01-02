#!/usr/bin/env bash
# Tests for libexec/tidy (`regatta tidy`, S1 of docs/tidy-pass-2026-11-05.md):
# read-only census over C1-C13, queue_holds before counts, C1 red-from-main,
# C7 restack refusals per unheld PR, weekly_host gate, remote node reads over
# `ssh ... bash -s` with nothing copied, a laptop read by its own report alone
# (never ssh), GitHub's stand-in when that is stale, absent or torn, single-snapshot confidential fence (umbrella-first, torn, dangling link),
# and strict zero-writes verification. Scratch paths only; no network, no model.
#   bash modules/wharf-runs/tests/test_tidy.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"

D="$(cd "$(dirname "$0")" && pwd)"
M="$(dirname "$D")"
REGATTA="$M/../regatta/bin/regatta"
TIDY="$(cd "$M/libexec" && pwd -P)/tidy"   # `regatta which` prints the resolved path

T=$(cd "$(mktemp -d)" && pwd -P)
trap 'rm -rf "$T"' EXIT
fails=0


has() {
  broke has "$@" && { fails=$((fails+1)); return; }
  case "$1" in
    *"$2"*) echo "  ok   $3" ;;
    *) echo "  FAIL $3: [$2] not in [${1:0:260}]"; fails=$((fails + 1)) ;;
  esac
}

hasnt() {
  broke hasnt "$@" && { fails=$((fails + 1)); return; }
  case "$1" in
    *"$2"*) echo "  FAIL $3: unexpected [$2] found"; fails=$((fails + 1)) ;;
    *) echo "  ok   $3" ;;
  esac
}

# Clean inherited session/launcher environment (AGENTS.md Traps).
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CLAUDE_CODE_SESSION_ID
unset TIDY_HOST TIDY_NOW TIDY_SSH TIDY_STATE_DIR TIDY_LOGS_DIR
unset $(env | sed -n 's/^\(DISPATCH_[A-Za-z0-9_]*\)=.*/\1/p')

. "$D/config_fixture.sh"
fixture_config "$T/cfg"

# Keep scratch user dir off the word `home` (publish gate trap).
mkdir -p "$T/usr" "$T/bin" "$T/projects/example" "$T/projects/sec" "$T/bare" "$T/logs/run-seed-runs" "$T/state"
export HOME="$T/usr"
export CLAUDE_CONFIG_DIR="$T/usr/.claude"
mkdir -p "$CLAUDE_CONFIG_DIR/sessions"

fixture_gitconfig "$T/gitconfig"

# S7: no case reaches a real model. Every `claude` the TODO sort would run is this stub (the gate reads CLAUDE_BIN, and
# PATH finds it first). It takes only the flags the gate passes the real CLI, records each call in $T/sort.jsonl, and
# answers every item by its own text: `owner-call` in it is owner, `superseded` stale, anything else auto.
cat > "$T/bin/claude" <<EOF
#!/usr/bin/env python3
import json, os, sys
a = sys.argv[1:]
def val(f):
    return a[a.index(f) + 1] if f in a and a.index(f) + 1 < len(a) else None
prompt = sys.stdin.read()
try:
    ids = json.loads(val("--json-schema"))["required"]
except (TypeError, ValueError, KeyError):
    ids = None
if not (ids and "-p" in a and val("--model") == "sonnet" and val("--output-format") == "json"
        and val("--tools") == "" and val("--setting-sources") == "" and "--no-session-persistence" in a):
    print("stub claude: unknown call", a, file=sys.stderr)
    sys.exit(2)
items = {}
for ln in prompt.split("Items, one per line as")[1].splitlines()[1:]:
    if ln.startswith("Reply with only"):
        break
    k, sep, v = ln.partition(": ")
    if sep:
        items[k] = v
with open("$T/sort.jsonl", "a") as fh:
    fh.write(json.dumps({"ids": ids, "items": items, "config": os.environ.get("CLAUDE_CONFIG_DIR"),
                         "token": os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"), "key": os.environ.get("ANTHROPIC_API_KEY"),
                         "session": os.environ.get("CLAUDE_CODE_SESSION_ID"),
                         "unattended": os.environ.get("REGATTA_UNATTENDED"), "cwd": os.listdir("."), "prompt": prompt}) + "\\n")
if os.environ.get("SORT_STUB_BAD"):
    print("not json")
    sys.exit(0)
got = {i: "owner" if "owner-call" in items[i] else "stale" if "superseded" in items[i] else "auto" for i in ids}
print(json.dumps({"structured_output": got, "total_cost_usd": 0.25, "is_error": False}))
EOF
chmod +x "$T/bin/claude"
export CLAUDE_BIN="$T/bin/claude"

# Configure synthetic fleet in $T/cfg.
mkdir -p "$T/cfg/regatta" "$T/cfg/aurora" "$T/cfg/helm" "$T/cfg/wharf-runs"
printf '%s\n' "$T/projects" > "$T/cfg/regatta/projects"
printf 'laptop\n' > "$T/cfg/regatta/laptop"
printf 'buildbox\n' > "$T/cfg/aurora/host"
printf 'example/logbook\n' > "$T/cfg/helm/logbook-repo"
cat > "$T/cfg/wharf-runs/ssh" <<'EOF'
laptop:laptop-ssh
node-a-agent:node-a-ssh
secscope-agent:sec-ssh
EOF
cat > "$T/cfg/wharf-runs/run-cap" <<'EOF'
buildbox:3
node-a-agent:3
EOF

# Forbidden scp stand-in: fails immediately if tidy ever attempts to copy a file.
cat > "$T/bin/scp" <<EOF
#!/bin/sh
echo "scp called: \$*" > "$T/scp.called"
exit 99
EOF
chmod +x "$T/bin/scp"
export PATH="$T/bin:$PATH"

# `pr stuck --json --dry-run`'s stand-in (S8): every census reads it, and the real one reads GitHub. Each call is logged; with
# PR_STUB_JSON naming a file it answers that (exit PR_STUB_RC), else a repo owned by another host with no rows.
cat > "$T/bin/pr-stub" <<EOF
#!/usr/bin/env python3
import json, os, sys
with open("$T/pr-stub.log", "a") as fh:
    fh.write(json.dumps({"argv": sys.argv[1:], "cwd": os.getcwd(), "unattended": os.environ.get("REGATTA_UNATTENDED")}) + "\\n")
f = os.environ.get("PR_STUB_JSON")
if f and os.path.exists(f):
    sys.stdout.write(open(f).read())
    sys.exit(int(os.environ.get("PR_STUB_RC", "0")))
print(json.dumps({"repo": "x/y", "host": "buildbox", "owner": "elsewhere", "prs": []}))
EOF
chmod +x "$T/bin/pr-stub"
export TIDY_PR="$T/bin/pr-stub"

echo "== 1. CLI discovery (C1) and the flags' refusals"
check "$(python3 "$REGATTA" which tidy)" "$TIDY" "regatta which tidy resolves libexec/tidy"
python3 "$REGATTA" tidy --help >/dev/null 2>&1
check "$?" "0" "regatta tidy --help exits 0"

out_ms=$(TIDY_HOST=buildbox python3 "$REGATTA" tidy --max-starts 4 2>&1)
check "$?" "2" "--max-starts without --apply exits 2"
has "$out_ms" "goes with --apply" "--max-starts says it goes with --apply"
TIDY_HOST=buildbox python3 "$REGATTA" tidy --apply --max-starts -1 >/dev/null 2>&1
check "$?" "2" "--max-starts takes no negative number"

out_badw=$(TIDY_HOST=buildbox python3 "$REGATTA" tidy --since 2026-11-06T00:00:00Z --until 2026-11-05T00:00:00Z 2>&1)
check "$?" "2" "--since after --until exits 2"

echo "== 2. Fixture repositories, worktrees, seeds, confidential repo, and probe stand-ins"
# Build bare origin and clone open repo `example/repo`.
git init --bare -q "$T/bare/repo.git"
REPO="$T/projects/example/repo"
git clone -q "$T/bare/repo.git" "$REPO"
mkdir -p "$REPO/.claude" "$REPO/.github" "$REPO/docs/handoff"
cat > "$REPO/.claude/workflow.json" <<'EOF'
{"main": "main"}
EOF
cat > "$REPO/.github/main-protection.json" <<'EOF'
{
  "required_status_checks": {
    "strict": false,
    "checks": [
      {"context": "check"},
      {"context": "ci/circleci: check-linux", "app_id": -1}
    ]
  }
}
EOF
cat > "$REPO/TODO.md" <<'EOF'
# TODO

- [lander-unconfirmed] Read the queue before trusting unconfirmed line — modules/wharf-runs/bin/autofinish-run
- [finish-ladder] Carry ladder verdict in finish entry — modules/wharf-runs/bin/dispatch-queue

```markdown
- [ignored-in-fence] Example inside code block — docs/example.md
```
EOF
# C8: one stray handoff brief on origin/main.
cat > "$REPO/docs/handoff/2026-11-04-stray-brief.md" <<'EOF'
# stray
Task: Stray brief that rode a restack into main
EOF
echo "base" > "$REPO/app.txt"
git -C "$REPO" add -A
GIT_COMMITTER_DATE="2026-11-04T01:00:00Z" git -C "$REPO" commit -q -m "Initial main" --date="2026-11-04T01:00:00Z"
git -C "$REPO" push -q origin main
BASE_SHA="$(git -C "$REPO" rev-parse HEAD)"

# Create a branch that lands on main (for G4 `after` proof and C9 landed stall issue).
BR_LANDED="claude/buildbox/2026-11-03-already-landed"
git -C "$REPO" checkout -q -b "$BR_LANDED"
echo "landed feature" > "$REPO/landed_feat.txt"
git -C "$REPO" add landed_feat.txt
GIT_COMMITTER_DATE="2026-11-03T10:00:00Z" git -C "$REPO" commit -q -m "Add landed feature" --date="2026-11-03T10:00:00Z"
LANDED_SHA="$(git -C "$REPO" rev-parse HEAD)"
git -C "$REPO" push -q origin "$BR_LANDED"
# Rebase-merge equivalent onto main and delete remote branch (keeping commit reachable in refs/archive, as sync does).
git -C "$REPO" update-ref "refs/archive/$BR_LANDED" "$LANDED_SHA"
git -C "$REPO" checkout -q main
echo "landed feature" > "$REPO/landed_feat.txt"
git -C "$REPO" add landed_feat.txt
GIT_COMMITTER_DATE="2026-11-04T02:00:00Z" git -C "$REPO" commit -q -m "Land feature (#400)" --date="2026-11-04T02:00:00Z"
git -C "$REPO" push -q origin main
git -C "$REPO" push -q origin --delete "$BR_LANDED"
git -C "$REPO" branch -D "$BR_LANDED" >/dev/null

# Create a branch still waiting on origin (for G4 negative case: old queue entry with open `after`).
BR_WAITING="claude/buildbox/2026-11-03-still-waiting"
git -C "$REPO" checkout -q -b "$BR_WAITING"
echo "still in progress" > "$REPO/waiting.txt"
git -C "$REPO" add waiting.txt
GIT_COMMITTER_DATE="2026-11-04T03:00:00Z" git -C "$REPO" commit -q -m "WIP waiting" --date="2026-11-04T03:00:00Z"
WAITING_SHA="$(git -C "$REPO" rev-parse HEAD)"
git -C "$REPO" push -q origin "$BR_WAITING"
git -C "$REPO" checkout -q main
git -C "$REPO" branch -D "$BR_WAITING" >/dev/null

# C10: local branch whose commit is cherry-equivalent on main (probably launched: main landed it then edited prob.txt further), idle > 24h.
BR_PROB="claude/buildbox/2026-11-01-prob-launched"
git -C "$REPO" checkout -q -b "$BR_PROB"
echo "prob line" > "$REPO/prob.txt"
git -C "$REPO" add prob.txt
GIT_COMMITTER_DATE="2026-11-01T05:00:00Z" git -C "$REPO" commit -q -m "Add prob" --date="2026-11-01T05:00:00Z"
git -C "$REPO" checkout -q main
echo "prob line" > "$REPO/prob.txt"
git -C "$REPO" add prob.txt
GIT_COMMITTER_DATE="2026-11-02T05:00:00Z" git -C "$REPO" commit -q -m "Add prob on main" --date="2026-11-02T05:00:00Z"
echo "later main edit" >> "$REPO/prob.txt"
git -C "$REPO" add prob.txt
GIT_COMMITTER_DATE="2026-11-02T06:00:00Z" git -C "$REPO" commit -q -m "Later edit to prob.txt on main" --date="2026-11-02T06:00:00Z"
git -C "$REPO" push -q origin main

# C12: two unstarted seeds (one built elsewhere via open PR on same topic `agy-road`, one genuinely unstarted).
BR_SEED1="claude/buildbox/2026-10-20-agy-road"
git -C "$REPO" checkout -q -b "$BR_SEED1"
cat > "$REPO/docs/handoff/2026-10-20-agy-road.md" <<'EOF'
# agy-road
Task: Wire agy road
EOF
git -C "$REPO" add "docs/handoff/2026-10-20-agy-road.md"
GIT_COMMITTER_DATE="2026-10-20T05:00:00Z" git -C "$REPO" commit -q -m "Seed: agy-road" -m "Seeded-By: buildbox/12345678" --date="2026-10-20T05:00:00Z"
git -C "$REPO" push -q origin "$BR_SEED1"
git -C "$REPO" checkout -q main

BR_SEED2="claude/buildbox/2026-10-20-fresh-seed"
git -C "$REPO" checkout -q -b "$BR_SEED2"
cat > "$REPO/docs/handoff/2026-10-20-fresh-seed.md" <<'EOF'
# fresh-seed
Task: Build fresh seed
EOF
git -C "$REPO" add "docs/handoff/2026-10-20-fresh-seed.md"
GIT_COMMITTER_DATE="2026-10-20T06:00:00Z" git -C "$REPO" commit -q -m "Seed: fresh-seed" -m "Seeded-By: buildbox/12345678" --date="2026-10-20T06:00:00Z"
git -C "$REPO" push -q origin "$BR_SEED2"
git -C "$REPO" checkout -q main

# Laptop branches on origin (used when laptop is offline -> GitHub/origin stand-in).
BR_LAP_ORIGIN="claude/laptop/2026-11-04-offline-pushed"
git -C "$REPO" checkout -q -b "$BR_LAP_ORIGIN"
echo "from laptop" > "$REPO/lap.txt"
git -C "$REPO" add lap.txt
GIT_COMMITTER_DATE="2026-11-04T08:00:00Z" git -C "$REPO" commit -q -m "Laptop checkpoint" --date="2026-11-04T08:00:00Z"
git -C "$REPO" push -q origin "$BR_LAP_ORIGIN"
git -C "$REPO" checkout -q main
git -C "$REPO" branch -D "$BR_LAP_ORIGIN" >/dev/null

# Local worktrees on buildbox for C4 & C13:
# (a) stale worktree: ahead=1, behind=1 relative to origin/<branch>
BR_STALE="claude/buildbox/2026-11-02-stale-wt"
git -C "$REPO" checkout -q -b "$BR_STALE"
echo "v1" > "$REPO/stale.txt"
git -C "$REPO" add stale.txt
git -C "$REPO" commit -q -m "stale v1"
git -C "$REPO" push -q origin "$BR_STALE"
# Advance origin/<branch> differently from local worktree.
git -C "$REPO" checkout -q --detach "origin/$BR_STALE"
echo "origin-curated" > "$REPO/stale_curated.txt"
git -C "$REPO" add stale_curated.txt
git -C "$REPO" commit -q -m "curated on origin"
git -C "$REPO" push -q origin "HEAD:refs/heads/$BR_STALE"
git -C "$REPO" fetch -q origin
git -C "$REPO" checkout -q main
mkdir -p "$T/wts"
git -C "$REPO" worktree add -q "$T/wts/stale" "$BR_STALE"
echo "local-pre-curation" > "$T/wts/stale/local_only.txt"
git -C "$T/wts/stale" add local_only.txt
git -C "$T/wts/stale" commit -q -m "local pre-curation"

# (b) origin-gone dirty worktree with >100 untracked files (C4 origin_gone + C13 big_dirty)
BR_BIG="claude/buildbox/2026-10-31-big-dirty"
git -C "$REPO" worktree add -q -b "$BR_BIG" "$T/wts/big-dirty" main
python3 -c '
import pathlib, sys
d = pathlib.Path(sys.argv[1])
for i in range(102):
    (d / ("u_%03d.txt" % i)).write_text("x\n")
' "$T/wts/big-dirty"

# (c) locked dirty worktree (<2h owner.json): counted in locked, skipped in C13!
BR_LOCKED="claude/buildbox/2026-11-05-locked-wt"
git -C "$REPO" worktree add -q -b "$BR_LOCKED" "$T/wts/locked" main
echo "dirty under lock" > "$T/wts/locked/dirty.txt"
wt_gdir="$(git -C "$T/wts/locked" rev-parse --git-dir)"
mkdir -p "$wt_gdir/claude"
echo '{"session": "sess-1", "name": "build-locked-wt"}' > "$wt_gdir/claude/owner.json"

# (b) and (c) were pushed once (the checkpoint pushes with -u) and deleted on origin: their upstream stays set.
for br in "$BR_BIG" "$BR_LOCKED"; do
  git -C "$REPO" config "branch.$br.remote" origin
  git -C "$REPO" config "branch.$br.merge" "refs/heads/$br"
done

# Point remote.origin.url to https://github.com/example/repo.git (no further fetches happen!).
git -C "$REPO" config remote.origin.url "https://github.com/example/repo.git"

# Create a confidential repo `sec/secret-vault` to test umbrella-before-confidential fence!
SEC_REPO="$T/projects/sec/secret-vault"
git init -q "$SEC_REPO"
echo "classified" > "$SEC_REPO/secret.txt"
git -C "$SEC_REPO" add secret.txt
git -C "$SEC_REPO" commit -q -m "init secret"
git -C "$SEC_REPO" config remote.origin.url "https://github.com/example/secret-vault.git"

# repos.json with umbrella `*` scope FIRST, confidential `secscope` SECOND (AGENTS.md fence trap!).
cat > "$T/repos.json" <<'EOF'
{
  "repos": {
    "example/repo": {},
    "sec/secret-vault": {}
  },
  "scopes": {
    "open-umbrella": {
      "repos": ["*"],
      "confidential": false
    },
    "secscope": {
      "repos": ["sec/*"],
      "confidential": true,
      "yard": "sec-yard"
    }
  }
}
EOF
export CLAUDE_REPOS_JSON="$T/repos.json"

# Build remote host trees for `node-a-ssh` and `laptop-ssh` so `ssh ... bash -s` runs the real probe against them!
mkdir -p "$T/remote-node/projects/example" "$T/remote-node/logs"
git clone -q "$T/bare/repo.git" "$T/remote-node/projects/example/repo"
git -C "$T/remote-node/projects/example/repo" worktree add -q -b "claude/node-a-agent/2026-11-04-node-unpushed" "$T/remote-node/wt-unpushed" main
echo "node commit" > "$T/remote-node/wt-unpushed/n.txt"
git -C "$T/remote-node/wt-unpushed" add n.txt
git -C "$T/remote-node/wt-unpushed" commit -q -m "node local work"
git -C "$T/remote-node/projects/example/repo" push -q "$T/bare/repo.git" "claude/node-a-agent/2026-11-04-node-unpushed:refs/heads/claude/node-a-agent/2026-11-04-node-unpushed"
git -C "$T/remote-node/projects/example/repo" fetch -q
echo "node ahead" >> "$T/remote-node/wt-unpushed/n.txt"
git -C "$T/remote-node/wt-unpushed" commit -q -am "ahead on node"

mkdir -p "$T/remote-lap/projects/example" "$T/remote-lap/logs/run-seed-runs" "$T/remote-lap/claude/sessions"
git clone -q "$T/bare/repo.git" "$T/remote-lap/projects/example/repo"
# Laptop worktree 1: dispatched run (`run-seed-runs/*.json`) with 1 unpushed commit -> must get `ask: push`!
BR_LAP_DISP="claude/laptop/2026-11-05-disp-unpushed"
git -C "$T/remote-lap/projects/example/repo" worktree add -q -b "$BR_LAP_DISP" "$T/remote-lap/wt-disp" main
echo "dispatched commit" > "$T/remote-lap/wt-disp/d.txt"
git -C "$T/remote-lap/wt-disp" add d.txt
git -C "$T/remote-lap/wt-disp" commit -q -m "dispatched local commit"
cat > "$T/remote-lap/logs/run-seed-runs/rec1.json" <<EOF
{"branch": "$BR_LAP_DISP", "repo": "example/repo", "ended": "2026-11-05T09:00:00Z", "pid": 999999}
EOF

# Laptop worktree 2: UI session (no run record, non-verb session name, dirty) -> listed only, NEVER in C13 or ask: push!
BR_LAP_UI="claude/laptop/2026-11-05-ui-branch"
git -C "$T/remote-lap/projects/example/repo" worktree add -q -b "$BR_LAP_UI" "$T/remote-lap/wt-ui" main
echo "ui uncommitted" > "$T/remote-lap/wt-ui/ui.txt"
cat > "$T/remote-lap/claude/sessions/999998.json" <<EOF
{"pid": 999998, "branch": "$BR_LAP_UI", "name": "my-interactive-chat", "cwd": "$T/remote-lap/wt-ui"}
EOF

# Autofinish restack log on buildbox (`$T/logs/autofinish-2026-11-05.log`, a dated day log as the sweep writes):
# - 1 out-of-window line (2026-11-01) -> ignored
# - 3 lines on held PR #513 -> in by_pr, excluded from unheld G3
# - 2 stale local branch + 1 code conflict on unheld PR #185 -> G3 = 2!
# - 1 confidential repo line (`sec/secret-vault` #99 `claude/sec/2026-11-05-secret-topic`) -> fenced!
cat > "$T/logs/autofinish-2026-11-05.log" <<'EOF'
2026-11-01T08:00:00Z restack example/repo #185 claude/laptop/2026-10-24-loop-hardening: refused — local branch holds commits the PR's head lacks
2026-11-05T08:10:00Z restack example/repo #513 claude/laptop/2026-11-02-helm-ui-s12: refused — local branch holds commits the PR's head lacks
2026-11-05T08:20:00Z restack example/repo #513 claude/laptop/2026-11-02-helm-ui-s12: refused — local branch holds commits the PR's head lacks
2026-11-05T08:30:00Z restack example/repo #185 claude/laptop/2026-10-24-loop-hardening: refused — local branch holds commits the PR's head lacks
2026-11-05T09:00:00Z restack example/repo #185 claude/laptop/2026-10-24-loop-hardening: refused — local branch holds commits the PR's head lacks
2026-11-05T09:15:00Z restack example/repo #185 claude/laptop/2026-10-24-loop-hardening: refused — code conflict on rebase
2026-11-05T09:20:00Z restack sec/secret-vault #99 claude/sec/2026-11-05-secret-topic: refused — local branch holds commits the PR's head lacks
EOF

# Stub `ssh`: validates `-o BatchMode=yes`, `bash -s`, stdin probe, refuses confidential `sec-ssh` if ever called!
cat > "$T/bin/tidy-ssh-stub" <<EOF
#!/usr/bin/env bash
set -u
echo "\$*" >> "$T/ssh.calls"
alias_arg=""
prev=""
has_bash_s=0
for a in "\$@"; do
  if [ "\$prev" = "-o" ]; then prev=""; continue; fi
  if [ "\$a" = "-o" ]; then prev="-o"; continue; fi
  if [ -z "\$alias_arg" ] && [ "\$a" = "--" ]; then saw_dd=1; continue; fi
  if [ -z "\$alias_arg" ]; then alias_arg="\$a"; continue; fi
  if [ "\$a" = "bash" ]; then has_bash_s=1; fi
done
[ "\${saw_dd:-0}" = "1" ] || { echo "no -- before the alias" >&2; exit 96; }
while [ \$# -gt 0 ]; do
  if [ "\$1" = "-s" ]; then shift; [ "\${1:-}" = "--" ] && shift; break; fi
  shift
done
echo "\$*" >> "$T/ssh.probe-args"
if [ -n "\${SLOW_PROBE:-}" ] && [ "\$alias_arg" = "\$SLOW_PROBE" ]; then exec sleep 30; fi
[ "\$has_bash_s" = "1" ] || { echo "missing bash -s" >&2; exit 97; }
case "\$alias_arg" in
  (sec-ssh)
    if [ "\${ALLOW_SEC_SSH:-0}" = "1" ]; then
      REGATTA_PROJECTS="$T/remote-sec/projects" TIDY_LOGS_DIR="$T/remote-sec/logs" CLAUDE_CONFIG_DIR="$T/remote-sec/claude" bash -s -- "\$@"
      exit \$?
    fi
    echo "FENCE BREACH: ssh to sec-ssh" > "$T/fence.breach"
    exit 98 ;;
  (custom-ssh)
    if [ "\${ALLOW_SEC_SSH:-0}" = "1" ]; then
      REGATTA_PROJECTS="$T/remote-custom/projects" TIDY_LOGS_DIR="$T/remote-custom/logs" CLAUDE_CONFIG_DIR="$T/remote-custom/claude" bash -s -- "\$@"
      exit \$?
    fi
    echo "FENCE BREACH: ssh to custom-ssh" > "$T/fence.breach"
    exit 98 ;;
  (node-a-ssh)
    if [ "\${STRICT_SECSCOPE:-0}" = "1" ]; then
      echo "OPEN BREACH: ssh to node-a-ssh under secscope" > "$T/open.breach"
      exit 98
    fi
    REGATTA_PROJECTS="$T/remote-node/projects" TIDY_LOGS_DIR="$T/remote-node/logs" CLAUDE_CONFIG_DIR="$T/remote-node/claude" bash -s -- "\$@" ;;
  (laptop-ssh)
    echo "LAPTOP BREACH: a laptop is never read over ssh" > "$T/laptop.breach"
    exit 98 ;;
  (*)
    echo "unknown ssh alias \$alias_arg" >&2
    exit 255 ;;
esac
EOF
chmod +x "$T/bin/tidy-ssh-stub"

# Stub `dispatch-queue` (placed over a scratch copy or via Holds's bin/dispatch-queue? Wait:
# libexec/tidy loads queue_holds from modules/wharf-runs/bin/queue_holds.py, which runs bin/dispatch-queue!
# Let's check how dispatch-queue reads its fixture or let's copy modules/wharf-runs + regatta + wharf + lighthouse
# into $T/tree/modules so stubs for `hosts` and `dispatch-queue` never touch the worktree!).
mkdir -p "$T/tree/.claude-plugin" "$T/tree/modules"
: > "$T/tree/.claude-plugin/marketplace.json"
cp -R "$M/../regatta" "$T/tree/modules/regatta"
cp -R "$M/../wharf" "$T/tree/modules/wharf"
cp -R "$M" "$T/tree/modules/wharf-runs"
mkdir -p "$T/tree/modules/lighthouse/bin"
printf '%s\n' "$T/tree" > "$T/cfg/home"

# Stub `lighthouse/bin/hosts` in scratch tree returning open + confidential + stale-sample rows.
cat > "$T/hosts-fixture" <<'EOF'
#!/usr/bin/env python3
import json, sys
if "read" in sys.argv and "--json" in sys.argv:
    now = 1793875800
    print(json.dumps({
        "at": now,
        "here": "buildbox",
        "hosts": {
            "buildbox": {
                "host": "buildbox", "at": now - 60,
                "mem": {"avail": 82.5, "swap_gb": 0.0, "rate": 0.0},
                "load": {"per_core_5m": 0.5},
                "slots": {"busy": 1, "cap": 3, "reserved": 0},
                "headroom": {"room": True, "reason": "room: 82.5 % free"},
                "runs": [{"branch": "claude/buildbox/2026-11-05-a"}]
            },
            "node-a-agent": {
                "host": "node-a-agent", "at": now - 900,
                "mem": {"avail": 86.0, "swap_gb": 0.0, "rate": 0.0},
                "load": {"per_core_5m": 0.8},
                "slots": {"busy": 3, "cap": 3, "reserved": 0},
                "headroom": {"room": True, "reason": "room: 86.0 % free"},
                "runs": [{}, {}, {}]
            },
            "laptop": {
                "host": "laptop", "at": now - 30,
                "role": "laptop",
                "mem": {"avail": 34.0, "swap_gb": 19.0, "rate": 6.4},
                "load": {"per_core_5m": 12.0},
                "slots": {"busy": 1, "cap": 3, "reserved": 0},
                "headroom": {"room": False, "reason": "swapping 6.4 MB/s"},
                "runs": [{}]
            },
            "secscope-agent": {
                "host": "secscope-agent", "at": now - 30,
                "scope": "confidential:deadbeef",
                "mem": {"avail": 90.0, "swap_gb": 0.0, "rate": 0.0},
                "load": {"per_core_5m": 0.2},
                "slots": {"busy": 0, "cap": 3, "reserved": 0},
                "headroom": {"room": True, "reason": "room: 90 % free"},
                "runs": []
            }
        }
    }))
    sys.exit(0)
sys.exit(2)
EOF
chmod +x "$T/hosts-fixture"

# Stub `dispatch-queue` in scratch tree for `list --all --json` and `hosts get --cached`.
cat > "$T/queue-fixture" <<EOF
#!/usr/bin/env python3
import json, sys
args = sys.argv[1:]
if args[:2] == ["hosts", "get"]:
    print(json.dumps({"rows": {}, "retired": {}}))
    sys.exit(0)
if args[:1] == ["list"]:
    print(json.dumps({
        "unreadable": False,
        "entries": [
            {
                "qid": "fleet:1",
                "repo": "example/repo",
                "branch": "claude/laptop/2026-11-03-claim-after-failed-start",
                "topic": "claim-after-failed-start",
                "kind": "build",
                "state": "queued",
                "prefer": "laptop",
                "prefer_off": True,
                "prefer_why": "no room",
                "queued_at": "2026-11-05T09:38:00Z",
                "after": []
            },
            {
                "qid": "fleet:2",
                "repo": "example/repo",
                "branch": "claude/laptop/2026-11-04-agy-road",
                "topic": "agy-road",
                "kind": "build",
                "state": "running",
                "running_on": "node-a-agent",
                "queued_at": "2026-11-05T08:00:00Z",
                "after": []
            },
            {
                "qid": "fleet:3",
                "repo": "example/repo",
                "branch": "claude/laptop/2026-11-01-run-push-midturn",
                "topic": "run-push-midturn",
                "kind": "finish",
                "state": "queued",
                "host": "laptop",
                "pin_kind": "held",
                "queued_at": "2026-11-05T07:00:00Z",
                "after": []
            },
            {
                "qid": "fleet:4",
                "repo": "example/repo",
                "branch": "claude/buildbox/2026-11-03-old-landed-after",
                "topic": "old-landed-after",
                "kind": "build",
                "state": "queued",
                "queued_at": "2026-11-03T12:00:00Z",
                "after": [{"branch": "$BR_LANDED", "seen": "$LANDED_SHA", "work": True, "fork": "$BASE_SHA"}]
            },
            {
                "qid": "fleet:5",
                "repo": "example/repo",
                "branch": "claude/buildbox/2026-11-03-old-open-after",
                "topic": "old-open-after",
                "kind": "build",
                "state": "queued",
                "queued_at": "2026-11-03T12:00:00Z",
                "after": [{"branch": "$BR_WAITING", "seen": "$WAITING_SHA", "work": True, "fork": "$BASE_SHA"}]
            },
            {
                "qid": "fleet:6",
                "repo": "example/repo",
                "branch": "claude/buildbox/2026-11-05-behind-c2",
                "topic": "behind-c2",
                "kind": "build",
                "state": "queued",
                "queued_at": "2026-11-05T09:00:00Z",
                "after": ["claude/laptop/2026-10-24-loop-hardening"]
            },
            {
                "qid": "local=secscope:1",
                "repo": "sec/secret-vault",
                "branch": "claude/sec/2026-11-05-secret-topic",
                "topic": "secret-topic",
                "kind": "build",
                "state": "queued",
                "queued_at": "2026-11-03T00:00:00Z",
                "after": []
            },
            {
                "qid": "fleet:7",
                "repo": "sec/secret-vault",
                "branch": "claude/sec/2026-11-05-secret-two",
                "topic": "secret-two",
                "kind": "build",
                "state": "queued",
                "queued_at": "2026-11-03T00:00:00Z",
                "after": []
            }
        ]
    }))
    sys.exit(0)
sys.exit(0)
EOF
chmod +x "$T/queue-fixture"

# Stub `gh` CLI validating target repo arguments and serving PR list, PR view, workflow runs, and logbook issues.
cat > "$T/bin/gh" <<EOF
#!/usr/bin/env python3
import json, os, pathlib, sys
args = sys.argv[1:]
with open("$T/gh.calls", "a") as fh:
    fh.write(" ".join(args) + "\n")

if "sec/secret-vault" in " ".join(args) or "secret-vault" in " ".join(args):
    if os.environ.get("ALLOW_SECSCOPE_GH") == "1":
        print(json.dumps([]))
        sys.exit(0)
    pathlib.Path("$T/fence.breach").write_text("gh called on confidential repo")
    sys.exit(99)

if args[:2] == ["pr", "list"]:
    assert "-R" in args and args[args.index("-R") + 1] == "example/repo", args
    if "--state" in args and args[args.index("--state") + 1] == "merged":
        print(json.dumps([
            {"number": 400, "headRefName": "$BR_LANDED", "headRefOid": "$LANDED_SHA", "mergedAt": "2026-11-04T02:00:00Z"}
        ]))
        sys.exit(0)
    print(json.dumps([
        {
            "number": 518, "title": "Green automerge", "headRefName": "claude/laptop/2026-11-05-green",
            "headRefOid": "4eeb25f90000", "isDraft": False, "mergeStateStatus": "BLOCKED",
            "mergeable": "MERGEABLE", "autoMergeRequest": {"enabledAt": "2026-11-05T09:00:00Z"},
            "labels": [], "updatedAt": "2026-11-05T09:00:00Z",
            "statusCheckRollup": [{"name": "check", "status": "COMPLETED", "conclusion": "SUCCESS", "startedAt": "2026-11-05T09:00:00Z"}]
        },
        {
            "number": 513, "title": "Held red PR", "headRefName": "claude/laptop/2026-11-02-helm-ui-s12",
            "headRefOid": "e9d0d15b0000", "isDraft": False, "mergeStateStatus": "BLOCKED",
            "mergeable": "MERGEABLE", "autoMergeRequest": None,
            "labels": [{"name": "hold"}], "updatedAt": "2026-11-05T08:00:00Z",
            "statusCheckRollup": [{"name": "check", "status": "COMPLETED", "conclusion": "FAILURE", "startedAt": "2026-11-05T08:00:00Z"}]
        },
        {
            "number": 228, "title": "Held dirty PR", "headRefName": "claude/laptop/2026-10-26-orca-s6",
            "headRefOid": "bc0a57330000", "isDraft": False, "mergeStateStatus": "DIRTY",
            "mergeable": "CONFLICTING", "autoMergeRequest": None,
            "labels": [{"name": "lander-hold"}], "updatedAt": "2026-11-05T07:00:00Z",
            "statusCheckRollup": []
        },
        {
            "number": 451, "title": "Red automerge held by queue", "headRefName": "claude/laptop/2026-11-03-claim-after-failed-start",
            "headRefOid": "7df872630000", "isDraft": False, "mergeStateStatus": "UNKNOWN",
            "mergeable": "UNKNOWN", "autoMergeRequest": {"enabledAt": "2026-11-05T09:00:00Z"},
            "labels": [], "updatedAt": "2026-11-05T09:30:00Z",
            "statusCheckRollup": [{"name": "check", "status": "COMPLETED", "conclusion": "FAILURE", "startedAt": "2026-11-05T09:30:00Z"}]
        },
        {
            "number": 452, "title": "Red automerge when main was red", "headRefName": "claude/buildbox/2026-11-05-main-was-red",
            "headRefOid": "888811110000", "isDraft": False, "mergeStateStatus": "BLOCKED",
            "mergeable": "MERGEABLE", "autoMergeRequest": {"enabledAt": "2026-11-05T07:45:00Z"},
            "labels": [], "updatedAt": "2026-11-05T07:50:00Z",
            "statusCheckRollup": [{"name": "check", "status": "COMPLETED", "conclusion": "FAILURE", "startedAt": "2026-11-05T07:45:00Z"}]
        },
        {
            "number": 453, "title": "Genuine C1 red automerge", "headRefName": "claude/buildbox/2026-11-05-genuine-red",
            "headRefOid": "999922220000", "isDraft": False, "mergeStateStatus": "BLOCKED",
            "mergeable": "MERGEABLE", "autoMergeRequest": {"enabledAt": "2026-11-05T10:00:00Z"},
            "labels": [], "updatedAt": "2026-11-05T10:05:00Z",
            "statusCheckRollup": [{"name": "check", "status": "COMPLETED", "conclusion": "FAILURE", "startedAt": "2026-11-05T10:00:00Z"}]
        },
        {
            "number": 478, "title": "Dirty PR with running queue step", "headRefName": "claude/laptop/2026-11-04-agy-road",
            "headRefOid": "35fbc57c0000", "isDraft": False, "mergeStateStatus": "DIRTY",
            "mergeable": "CONFLICTING", "autoMergeRequest": {"enabledAt": "2026-11-04T20:00:00Z"},
            "labels": [], "updatedAt": "2026-11-05T08:00:00Z",
            "statusCheckRollup": []
        },
        {
            "number": 185, "title": "Unheld dirty PR", "headRefName": "claude/laptop/2026-10-24-loop-hardening",
            "headRefOid": "6ebf281f0000", "isDraft": False, "mergeStateStatus": "DIRTY",
            "mergeable": "CONFLICTING", "autoMergeRequest": {"enabledAt": "2026-10-25T10:00:00Z"},
            "labels": [], "updatedAt": "2026-11-05T08:30:00Z",
            "statusCheckRollup": []
        },
        {
            "number": 521, "title": "Dirty PR before any sweep", "headRefName": "claude/laptop/2026-11-05-unswept",
            "headRefOid": "222233330000", "isDraft": False, "mergeStateStatus": "DIRTY",
            "mergeable": "CONFLICTING", "autoMergeRequest": None,
            "labels": [], "updatedAt": "2026-11-05T10:00:00Z", "statusCheckRollup": []
        },
        {
            "number": 520, "title": "Draft PR ignored", "headRefName": "claude/buildbox/2026-11-05-draft",
            "headRefOid": "111122220000", "isDraft": True, "mergeStateStatus": "DIRTY",
            "mergeable": "CONFLICTING", "autoMergeRequest": None,
            "labels": [], "updatedAt": "2026-11-05T10:00:00Z",
            "statusCheckRollup": []
        }
    ]))
    sys.exit(0)

if args[:2] == ["pr", "view"]:
    num = int(args[2])
    assert num == 451, args
    print(json.dumps({
        "number": 451,
        "mergeStateStatus": "BLOCKED",
        "mergeable": "MERGEABLE",
        "autoMergeRequest": {"enabledAt": "2026-11-05T09:00:00Z"},
        "headRefOid": "7df872630000",
        "headRefName": "claude/laptop/2026-11-03-claim-after-failed-start",
        "labels": [],
        "updatedAt": "2026-11-05T09:30:00Z",
        "statusCheckRollup": [{"name": "check", "status": "COMPLETED", "conclusion": "FAILURE", "startedAt": "2026-11-05T09:30:00Z"}]
    }))
    sys.exit(0)

if args[:2] == ["run", "list"]:
    print(json.dumps([
        {"databaseId": 202, "event": "schedule", "status": "completed", "conclusion": "success", "createdAt": "2026-11-05T09:17:00Z"},
        {"databaseId": 201, "event": "schedule", "status": "completed", "conclusion": "failure", "createdAt": "2026-11-05T07:17:00Z"}
    ]))
    sys.exit(0)

if args[:1] == ["api"]:
    assert len(args) == 2 and args[1].startswith("repos/example/logbook/issues/comments?since="), args
    assert "&per_page=100&page=" in args[1], args
    print("[]")
    sys.exit(0)

if args[:2] == ["issue", "list"]:
    assert "-R" in args and args[args.index("-R") + 1] == "example/logbook", args
    assert "--search=-label:ship -label:step -label:job -label:jobs-day" in args, args
    print(json.dumps([
        {
            "number": 71,
            "title": "Stall on $BR_LANDED",
            "labels": [{"name": "stall"}],
            "body": "Run stopped on $BR_LANDED",
            "createdAt": "2026-11-03T12:00:00Z",
            "updatedAt": "2026-11-03T12:00:00Z"
        },
        {
            "number": 72,
            "title": "Stall on $BR_WAITING",
            "labels": [{"name": "stall"}],
            "body": "Still open on $BR_WAITING",
            "createdAt": "2026-11-04T12:00:00Z",
            "updatedAt": "2026-11-04T12:00:00Z"
        },
        {
            "number": 73,
            "title": "Bug mentioning $BR_LANDED",
            "labels": [{"name": "bug"}],
            "body": "Never auto-closed because label is bug",
            "createdAt": "2026-11-04T12:00:00Z",
            "updatedAt": "2026-11-04T12:00:00Z"
        }
    ]))
    sys.exit(0)

sys.exit(2)
EOF
chmod +x "$T/bin/gh"

SCRATCH_REGATTA="$T/tree/modules/regatta/bin/regatta"

# Populate the real readers' existing refs and local stores. The census never runs
# the fixture producers or a stub of dispatch-queue/hosts.
cat > "$T/make-cache.py" <<'PY'
import json, os, pathlib, shutil, subprocess, sys
queue = json.loads(subprocess.check_output([sys.executable, sys.argv[1], "list", "--all", "--json"]))
hosts = json.loads(subprocess.check_output([sys.executable, sys.argv[2], "read", "--json"]))
root = pathlib.Path(sys.argv[3])
cache = pathlib.Path.home() / "Library/Caches/run-seed"
local = cache / "queue-local"
if local.exists():
    shutil.rmtree(local)
root.mkdir(exist_ok=True)
def git(*args):
    return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.DEVNULL).decode().strip()
if not (root / ".git").exists():
    git("init", "-q")
for name in ("queue", "hosts", "unpushed"):
    p = root / name
    if p.exists():
        shutil.rmtree(p)
    p.mkdir()
(root / "retired.json").write_text("{}")
for h, row in hosts["hosts"].items():
    (root / "hosts" / (h + ".json")).write_text(json.dumps(row))
for f in pathlib.Path(os.environ.get("REPORTS") or root.parent / "reports").glob("*.json"):   # the laptops' own reports
    shutil.copy(f, root / "unpushed" / f.name)
for e in queue["entries"]:
    store, key = e["qid"].split(":", 1)
    dest = root / "queue" if store == "fleet" else local / store.removeprefix("local=")
    dest.mkdir(parents=True, exist_ok=True)
    (dest / (key + ".json")).write_text(json.dumps(e))
for b in queue.get("bad_stores", []):
    if b["store"].startswith("local="):
        dest = local / b["store"][len("local="):]
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "repo--loop-hardening.json").write_text("{")
    else:
        (root / "queue" / "bad.json").write_text("{")
git("add", "-A")
git("commit", "-q", "--allow-empty", "-m", "Fixture snapshot")
clone = cache / "queue/clone.git"
clone.parent.mkdir(parents=True, exist_ok=True)
if not clone.exists():
    subprocess.check_call(["git", "init", "--bare", "-q", str(clone)])
for ref in ("queue", "hosts"):
    subprocess.check_call(["git", "--git-dir=" + str(clone), "fetch", "-q", str(root),
                           "+HEAD:refs/regatta/" + ref])
PY
printf 'https://example.invalid/queue.git\n' > "$T/cfg/wharf-runs/queue-repo"
# The laptop reads itself: the real `tidy --self-report` over its own tree, carried by the fixture's hosts ref.
cp -R "$T/cfg" "$T/cfg-lap"
printf '%s\n' "$T/remote-lap/projects" > "$T/cfg-lap/regatta/projects"
self_report() {   # $1 the time it reads at; its report on stdout
  TIDY_HOST=laptop TIDY_NOW="$1" REGATTA_CONFIG="$T/cfg-lap" TIDY_LOGS_DIR="$T/remote-lap/logs" \
    CLAUDE_CONFIG_DIR="$T/remote-lap/claude" TIDY_STATE_DIR="$T/lap-state" python3 "$TIDY" --self-report
}
mkdir -p "$T/reports"
self_report "2026-11-05T04:00:00Z" > "$T/reports/laptop.json"
check "$?" "0" "a laptop makes its own report"
python3 "$T/make-cache.py" "$T/queue-fixture" "$T/hosts-fixture" "$T/cache-source"

# Helper to snapshot tree & git refs for the zero-writes invariant.
cat > "$T/snap.py" <<'PY'
import os, subprocess, sys
roots = sys.argv[1:]
lines = []
for r in roots:
    for base, dirs, files in os.walk(r):
        dirs.sort()
        files.sort()
        for f in files:
            p = os.path.join(base, f)
            st = os.lstat(p)
            lines.append("%s|%d|%d" % (p, st.st_size, int(st.st_mtime_ns)))
print("\n".join(lines))
PY

echo "== 3. Full census (JSON + Markdown), confidential fence, SSH reads, and zero-writes check"
python3 "$T/snap.py" "$T/projects" "$T/bare" "$T/cfg" "$T/state" "$T/remote-node" "$T/remote-lap" "$T/usr" > "$T/before.snap"

# PYTHONDONTWRITEBYTECODE: Apple's python3 writes bytecode under HOME's Library/Caches/com.apple.python, and
# HOME here is "$T/usr", a snapshot root: main's nightly read one .pyc (hooks/common.cpython-39.pyc) as tidy's
# write, on every Mac run since the suite joined it (2026-11-20). That .pyc is bin/regatta's own `import common`,
# made before it execs tidy (every `regatta <verb>` makes it), not tidy's; tidy's own `sys.dont_write_bytecode`
# is therefore not judged here. Linux writes it beside the source, outside the roots.
TIDY_HOST=buildbox TIDY_NOW="2026-11-05T10:50:00Z" TIDY_SSH="$T/bin/tidy-ssh-stub" \
  TIDY_LOGS_DIR="$T/logs" TIDY_STATE_DIR="$T/state" PYTHONDONTWRITEBYTECODE=1 \
  python3 "$SCRATCH_REGATTA" tidy --json > "$T/out.json"
rc_json=$?
check "$rc_json" "0" "regatta tidy --json exits 0"

TIDY_HOST=buildbox TIDY_NOW="2026-11-05T10:50:00Z" TIDY_SSH="$T/bin/tidy-ssh-stub" \
  TIDY_LOGS_DIR="$T/logs" TIDY_STATE_DIR="$T/state" PYTHONDONTWRITEBYTECODE=1 \
  python3 "$SCRATCH_REGATTA" tidy > "$T/out.md"
rc_md=$?
check "$rc_md" "0" "regatta tidy markdown exits 0"

python3 "$T/snap.py" "$T/projects" "$T/bare" "$T/cfg" "$T/state" "$T/remote-node" "$T/remote-lap" "$T/usr" > "$T/after.snap"
cmp -s "$T/before.snap" "$T/after.snap"
zero_writes=$?
# A red names what moved (path|size|mtime_ns, < before, > after): main's 2026-11-20 nightly said only
# "got [1]"; the first run that printed it named the bytecode cache above.
[ "$zero_writes" = 0 ] || diff "$T/before.snap" "$T/after.snap" | grep '^[<>]' | head -20 | sed 's/^/         | /'
check "$zero_writes" "0" "zero-writes invariant: no file created, modified, or touched anywhere (no after-landed.json, no mark)"
check "$([ -e "$T/scp.called" ] && echo yes || echo no)" "no" "nothing copied to any host (scp never called)"
check "$([ -e "$T/fence.breach" ] && echo yes || echo no)" "no" "no ssh or gh call touched confidential scope"
check "$([ -e "$T/laptop.breach" ] && echo yes || echo no)" "no" "no ssh call went to a laptop"

# Verify zero confidential names in both JSON and Markdown outputs!
for leak in "secret-vault" "secscope" "secret-topic" "secret-two" "claude/sec" "sec-yard"; do
  hasnt "$(cat "$T/out.json")" "$leak" "JSON leaks no [$leak]"
  hasnt "$(cat "$T/out.md")" "$leak" "Markdown leaks no [$leak]"
done

# Validate every single class C1-C13 and G2, G3, G4 in JSON!
cat > "$T/verify_json.py" <<'PY'
import json, sys

d = json.loads(open(sys.argv[1]).read())
repo = sys.argv[2]

assert d["window"]["mode"] == "24h", d["window"]
assert d["github"]["status"] == "run", d["github"]
assert d["github"]["ready_total"] == 9, d["github"]

# Confidential counts: 1 repo (`sec/secret-vault`), 2 queue entries (`local=secscope:1` + `fleet:7`), >=1 host (`secscope-agent`).
assert d["confidential"]["repos"] == 1, d["confidential"]
assert d["confidential"]["queue_entries"] == 2, d["confidential"]
assert d["confidential"]["hosts"] >= 1, d["confidential"]

cls = d["classes"]
# C1: #453 included; #451 skipped by queue_holds; #452 skipped by red_from_main!
assert [x["number"] for x in cls["C1"]["items"]] == [453], cls["C1"]
assert [x["number"] for x in cls["C1"]["skipped_queue"]] == [451], cls["C1"]["skipped_queue"]
assert [x["number"] for x in cls["C1"]["skipped_main_red"]] == [452], cls["C1"]["skipped_main_red"]
ws = " ".join(cls["C1"]["items"][0]["would_start"])
assert ("--repo " + repo) in ws and "--beside" in ws and "lander-hold" in ws, ws

# C2: only #185 has a newest-in-window code conflict. #478 has no restack evidence.
assert [x["number"] for x in cls["C2"]["items"]] == [185], cls["C2"]
assert [x["number"] for x in cls["C2"]["restack_items"]] == [478, 521], cls["C2"]
assert all("ask" not in p for p in cls["C2"]["restack_items"]), cls["C2"]
assert cls["C2"]["unheld_count"] == 1, cls["C2"]
# G2 = 1 (C1 #453) + 1 (C2 unheld #185) = 2.
assert d["metrics"]["G2"] == 2, d["metrics"]

# C3: #513 (red, hold) and #228 (dirty, lander-hold).
assert len(cls["C3"]["items"]) == 2, cls["C3"]
assert cls["C3"]["red_count"] == 1 and cls["C3"]["dirty_count"] == 1, cls["C3"]

# C4: buildbox (local), node-a-agent (ssh), laptop (its own report).
c4h = cls["C4"]["hosts"]
assert set(c4h.keys()) == {"buildbox", "node-a-agent", "laptop"}, list(c4h.keys())
assert c4h["buildbox"]["stale"] == 1 and c4h["buildbox"]["origin_gone"] == 2 and c4h["buildbox"]["locked"] == 1, c4h["buildbox"]
assert c4h["node-a-agent"]["source"] == "ssh" and c4h["node-a-agent"]["unpushed"] == 1, c4h["node-a-agent"]
# Laptop: dispatched branch gets ask: push; UI branch is ui_listed_only and NOT in ask_push!
assert c4h["laptop"]["source"] == "laptop-report" and c4h["laptop"]["complete"], c4h["laptop"]
assert [x["branch"] for x in c4h["laptop"]["ask_push"]] == ["claude/laptop/2026-11-05-disp-unpushed"], c4h["laptop"]
assert c4h["laptop"]["ask_push"][0]["ask"] == "push"
assert c4h["laptop"]["ui_listed_only"] == ["claude/laptop/2026-11-05-ui-branch"], c4h["laptop"]

# C5 & G4: 5 open queued entries; 1 pinned finish to laptop; G4 = 1 (`old-landed-after`), NOT `old-open-after`; 1 behind_c2.
c5 = cls["C5"]
assert c5["queued_count"] == 5, c5
assert c5["released_count"] == 1, c5
assert len(c5["pinned_finishes_no_room"]) == 1 and c5["pinned_finishes_no_room"][0]["ask"] == "unpin run-push-midturn", c5
assert [x["topic"] for x in c5["stale_after_24h"]] == ["old-landed-after"], c5["stale_after_24h"]
assert [x["topic"] for x in c5["old_waiting_after"]] == ["old-open-after"], c5["old_waiting_after"]
assert [x["topic"] for x in c5["behind_c2"]] == ["behind-c2"], c5["behind_c2"]
assert d["metrics"]["G4"] == 1, d["metrics"]

# C6: buildbox is idle_room (82.5% free, 1/3 runs -> ask: widen); laptop is swapping; secscope-agent absent!
c6 = cls["C6"]
assert [x["host"] for x in c6["idle_room"]] == ["buildbox"], c6["idle_room"]
assert [x["host"] for x in c6["swapping"]] == ["laptop"], c6["swapping"]
assert all(x["host"] != "secscope-agent" for x in c6["hosts"]), c6["hosts"]
assert any("node-a-agent's sample was 15 min old" in s for s in d["not_verified"]), d["not_verified"]

# C7 & G3: out-of-window (2026-11-01) dropped, held #513 excluded from unheld, unheld #185 has 2 stale local + 1 code conflict -> G3 = 2!
c7 = cls["C7"]
assert c7["total_lines"] == 5, c7
assert c7["unheld_total_lines"] == 3, c7
assert c7["unheld_by_kind"] == {"stale local branch": 2, "code conflict": 1}, c7
assert "example/repo#513" not in c7["unheld_by_pr"] and "example/repo#185" in c7["unheld_by_pr"], c7
assert d["metrics"]["G3"] == 2, d["metrics"]

# C8: 1 stray brief on origin/main.
assert cls["C8"]["count"] == 1 and cls["C8"]["items"][0]["path"] == "docs/handoff/2026-11-04-stray-brief.md", cls["C8"]

# C9: 3 open issues, 1 landed stall (#71), bug #73 NOT in landed_stalls, why_open populated.
c9 = cls["C9"]
assert c9["open_count"] == 3 and c9["by_label"] == {"stall": 2, "bug": 1}, c9
assert [x["number"] for x in c9["landed_stalls"]] == [71], c9["landed_stalls"]
assert "stalls.py" in c9["why_open"] and "stalls_tick.py" in c9["why_open"], c9["why_open"]

# C10: origin-gone worktrees + probably-launched branch `prob-launched`.
c10_branches = {x["branch"] for x in cls["C10"]["items"]}
assert "claude/buildbox/2026-11-01-prob-launched" in c10_branches, c10_branches
assert "claude/buildbox/2026-10-31-big-dirty" in c10_branches, c10_branches

# C11: 2 open TODO items (fenced block ignored).
assert cls["C11"]["open_count"] == 2, cls["C11"]
assert [x["id"] for x in cls["C11"]["items"]] == ["lander-unconfirmed", "finish-ladder"], cls["C11"]

# C12: 2 unstarted seeds (`agy-road` flagged built_elsewhere via open PR #478, `fresh-seed` unbuilt).
c12 = cls["C12"]
assert c12["count"] == 2 and c12["built_elsewhere_count"] == 1, c12
by_t = {x["topic"]: x for x in c12["items"]}
assert by_t["agy-road"]["built_elsewhere"] is not None, by_t
assert by_t["fresh-seed"]["built_elsewhere"] is None, by_t

# C13: buildbox has 1 dirty worktree with no live session (`big-dirty`, >100 files; `locked-wt` excluded); laptop UI dirty worktree excluded!
c13 = cls["C13"]
assert c13["hosts"]["buildbox"]["count"] == 1, c13["hosts"]["buildbox"]
assert c13["hosts"]["buildbox"]["big_dirty"] == ["claude/buildbox/2026-10-31-big-dirty"], c13["hosts"]["buildbox"]
assert c13["hosts"]["laptop"]["count"] == 0, c13["hosts"]["laptop"]
print("ALL_JSON_ASSERTIONS_OK")
PY
check "$(python3 "$T/verify_json.py" "$T/out.json" "$REPO" 2>&1)" "ALL_JSON_ASSERTIONS_OK" "all 13 classes and G2/G3/G4 verified in JSON"

# Check Markdown carries `--repo <abs>`, `ask: push`, `ask: finish`, `ask: unpin`, `ask: widen`.
md_txt="$(cat "$T/out.md")"
has "$md_txt" "--repo $REPO" "Markdown commands carry explicit --repo <abs_path>"
has "$md_txt" "ask: push" "Markdown lists ask: push for unpushed dispatched laptop branch"
has "$md_txt" "ask: finish" "Markdown lists ask: finish for C2 DIRTY PR"
has "$md_txt" "Other ready DIRTY PRs" "Markdown lists unjudged DIRTY PRs separately"
has "$md_txt" "no restack result in window; conflict unjudged" "a disarmed sweep leaves its DIRTY PRs visible"
hasnt "$md_txt" "ask: finish agy-road" "no finish ask without code-conflict evidence"
hasnt "$md_txt" "ask: finish unswept" "an unheld DIRTY PR with no sweep evidence gets no finish ask"
has "$md_txt" "ask: unpin run-push-midturn" "Markdown lists ask: unpin for C5 pinned finish"
has "$md_txt" "ask: widen" "Markdown lists ask: widen for C6 idle-room host"

echo "== 3b. The landing review's cases: a slow probe, the launchd log, holds, main's cancelled runs, push asks"
# A peer whose probe outlives its budget reads unknown (None), never a clean zero, and says so.
SLOW_PROBE=node-a-ssh TIDY_PROBE_REPO_S=3 TIDY_HOST=buildbox TIDY_NOW="2026-11-05T10:50:00Z" TIDY_SSH="$T/bin/tidy-ssh-stub" \
  TIDY_LOGS_DIR="$T/logs" TIDY_STATE_DIR="$T/state" \
  python3 "$SCRATCH_REGATTA" tidy --json > "$T/slow.json"
check "$?" "0" "tidy exits 0 when a peer's probe times out"
check "$(python3 -c '
import json, sys
d = json.loads(open(sys.argv[1]).read())
h = d["classes"]["C4"]["hosts"]["node-a-agent"]
assert h["complete"] is False and h["total"] is None and h["stale"] is None, h
assert d["classes"]["C13"]["total"] is None, d["classes"]["C13"]
assert d["metrics"]["G3"] is None, d["metrics"]
assert any("node-a-agent did not answer ssh (timed out after 3 s)" in s for s in d["not_verified"]), d["not_verified"]
print("ok")
' "$T/slow.json" 2>&1)" "ok" "a timed-out probe reads unknown (C4, C13, G3 None) and is named in Not verified"
# autofinish-launchd.log repeats the sweep's restack lines unstamped: --all counts the dated logs only.
printf 'restack example/repo #185 claude/laptop/2026-10-24-loop-hardening: refused \342\200\224 local branch holds commits the PR'"'"'s head lacks\n' > "$T/logs/autofinish-launchd.log"
TIDY_HOST=buildbox TIDY_NOW="2026-11-05T10:50:00Z" TIDY_SSH="$T/bin/tidy-ssh-stub" \
  TIDY_LOGS_DIR="$T/logs" TIDY_STATE_DIR="$T/state" \
  python3 "$SCRATCH_REGATTA" tidy --all --json > "$T/all.json"
check "$(python3 -c 'import json, sys; print(json.loads(open(sys.argv[1]).read())["classes"]["C7"]["total_lines"])' "$T/all.json" 2>&1)" "6" "--all counts the dated day log's 6 open lines, never the launchd log's copy"
rm -f "$T/logs/autofinish-launchd.log"
cat > "$T/check_3b.py" <<'PY'
import importlib.machinery, importlib.util, sys
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("tidy_mod", sys.argv[1])
spec = importlib.util.spec_from_loader("tidy_mod", loader)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
# a step running on this host holds the branch: tidy asks queue_holds with no `here` exemption
class H:
    def why(self, repo, branch, **kw):
        assert "here" not in kw, kw
        return "its next step waits in dispatch's queue (fleet:1 running)"
assert m.hold_why(H(), None, "/r", "claude/x/2026-11-05-t", "buildbox")
# a cancelled or stale main run is no verdict: the newest real one before the PR's run is judged
runs = [{"databaseId": 1, "status": "completed", "conclusion": "success", "createdAt": "2026-11-05T08:00:00Z"},
        {"databaseId": 2, "status": "completed", "conclusion": "cancelled", "createdAt": "2026-11-05T09:00:00Z"},
        {"databaseId": 3, "status": "completed", "conclusion": "stale", "createdAt": "2026-11-05T09:10:00Z"}]
assert m.is_red_from_main(m.parse_ts("2026-11-05T09:30:00Z"), runs) is False
# push asks: a never-pushed dispatched branch is asked; one pushed once and gone from origin is C10's
rows = [dict(branch="claude/laptop/2026-11-05-never", ahead=1, behind=0, origin_gone=True, had_upstream=False, kind="dispatched"),
        dict(branch="claude/laptop/2026-11-05-landed", ahead=3, behind=0, origin_gone=True, had_upstream=True, kind="dispatched")]
s = m.summarize_host_wts(rows, is_laptop=True, source="ssh")
assert [a["branch"] for a in s["ask_push"]] == ["claude/laptop/2026-11-05-never"], s["ask_push"]
# an unfinished host reads unknown; the stand-in knows no stale or unpushed
assert m.summarize_host_wts(rows, source="ssh", complete=False)["dirty_no_live"] is None
st = m.summarize_host_wts(rows, source="github-standin")
assert st["stale"] is None and st["unpushed"] is None, st
print("ok")
PY
check "$(TIDY_HOST=buildbox python3 -B "$T/check_3b.py" "$T/tree/modules/wharf-runs/libexec/tidy" 2>&1)" "ok" "holds without here, cancelled main runs, push asks, unknown and stand-in counts"

echo "== 4. A laptop's own report: fresh, stale, absent, torn, asleep; what it names and what it only counts"
LR="$T/remote-lap/projects/example/repo"
git -C "$LR" branch -q claude/laptop/2026-11-05-loose "$(git -C "$T/remote-lap/wt-disp" rev-parse HEAD)"   # commits, no worktree
git -C "$LR" branch -q claude/laptop/2026-11-05-secscope-plan claude/laptop/2026-11-05-loose                    # a scope's name in it
git -C "$LR" branch -q claude/laptop/2026-11-05-level main                                                      # nothing origin lacks
mkdir -p "$T/remote-lap/projects/sec"
git clone -q "$T/bare/repo.git" "$T/remote-lap/projects/sec/secret-vault"
git -C "$T/remote-lap/projects/sec/secret-vault" worktree add -q -b claude/sec/2026-11-05-hidden-topic "$T/remote-lap/wt-sec" main
echo "private words" > "$T/remote-lap/wt-sec/private-file.txt"
self_report "2026-11-05T04:00:00Z" > "$T/fresh.json"
check "$?" "0" "the laptop's report over an open and a confidential repo"
check "$(python3 -c '
import json, sys
t = open(sys.argv[1]).read()
d = json.loads(t)
rows = {r["branch"]: r for r in d["repos"]["example/repo"]["rows"]}
assert d["host"] == "laptop" and d["at"] == 1793851200 and list(d["repos"]) == ["example/repo"], d
assert rows["claude/laptop/2026-11-05-disp-unpushed"] == {"branch": "claude/laptop/2026-11-05-disp-unpushed", "kind": "dispatched", "wt": True, "ahead": 1, "gone": True}, rows
assert rows["claude/laptop/2026-11-05-ui-branch"]["dirty"] == 1, rows
assert rows["claude/laptop/2026-11-05-loose"] == {"branch": "claude/laptop/2026-11-05-loose", "ahead": 1, "gone": True}, rows
assert "claude/laptop/2026-11-05-level" not in t, t
assert d["kept_back"] == {"confidential": 2, "guarded": 0}, d["kept_back"]
for leak in ("secret-vault", "secscope", "hidden-topic", "private", "ui.txt", "d.txt", "remote-lap", "dispatched local commit"):
    assert leak not in t, leak
print("ok")
' "$T/fresh.json" 2>&1)" "ok" "it says repo, branch and counts; no file name, path or message; a confidential branch is a count"

lap_census() {   # $1 the folder of reports the hosts ref carries, $2 now, $3 the output
  REPORTS="$1" python3 "$T/make-cache.py" "$T/queue-fixture" "$T/hosts-fixture" "$T/cache-source"
  TIDY_HOST=buildbox TIDY_NOW="$2" TIDY_SSH="$T/bin/tidy-ssh-stub" TIDY_LOGS_DIR="$T/logs" TIDY_STATE_DIR="$T/state" \
    python3 "$SCRATCH_REGATTA" tidy --repo "$REPO" --json > "$3"
}
mkdir -p "$T/rep-fresh" "$T/rep-none" "$T/rep-torn" "$T/rep-ahead" "$T/rep-shape" "$T/rep-part"
cp "$T/fresh.json" "$T/rep-fresh/laptop.json"
head -c 60 "$T/fresh.json" > "$T/rep-torn/laptop.json"
python3 - "$T" <<'PY'
import json, sys
T = sys.argv[1]
def put(folder, **kw):
    d = json.load(open(T + "/fresh.json"))
    d.update(kw)
    json.dump(d, open("%s/%s/laptop.json" % (T, folder), "w"))
put("rep-ahead", at=1793851200 + 90000)
put("rep-shape", repos={"example/repo": {"rows": [{"branch": "claude/laptop/x", "ahead": "many"}], "clean": []}})
put("rep-part", repos={"example/repo": {"rows": [], "clean": [], "unread": True}}, restack_at=1793851200)
PY
cat > "$T/lap4.py" <<'PY'
import json, sys
d = json.loads(open(sys.argv[1]).read())
want, note = sys.argv[2], sys.argv[3]
lap = d["classes"]["C4"]["hosts"]["laptop"]
nv = [x for x in d["not_verified"] if x.startswith("laptop")]
if want == "report":
    assert lap["source"] == "laptop-report" and lap["complete"] and all("a restack result since" in x for x in nv), (lap, nv)
    assert [x["branch"] for x in lap["ask_push"]] == ["claude/laptop/2026-11-05-disp-unpushed"], lap
    assert [x["branch"] for x in lap["loose_branches"]] == ["claude/laptop/2026-11-05-loose"], lap
    assert lap["kept_back"] == {"confidential": 2, "guarded": 0} and d["metrics"]["G2"] is not None, (lap, d["metrics"])
elif want == "part":
    assert lap["source"] == "laptop-report" and not lap["complete"] and lap["unpushed"] is None, lap
    assert any(note in x for x in nv) and d["metrics"]["G2"] is None, (nv, d["metrics"])
else:
    assert lap["source"] == "github-standin" and lap["stale"] is None and lap["dirty_no_live"] is None, lap
    assert {"claude/laptop/2026-11-04-offline-pushed", "claude/laptop/2026-11-05-green"} <= set(lap["standin_branches"]), lap
    assert any(note in x and "GitHub/origin stood in" in x for x in nv), nv
    assert d["metrics"]["G2"] is None and not d["classes"]["C12"]["wts_unread"], d["metrics"]   # not known, and no alarm
print("ok")
PY
lap_census "$T/rep-fresh" "2026-11-05T10:50:00Z" "$T/l1.json"
check "$(python3 "$T/lap4.py" "$T/l1.json" report "" 2>&1)" "ok" "a fresh report is judged by"
lap_census "$T/rep-fresh" "2026-11-07T03:59:00Z" "$T/l2.json"
check "$(python3 "$T/lap4.py" "$T/l2.json" report "" 2>&1)" "ok" "a laptop asleep for less than two days is still read by its last report"
lap_census "$T/rep-fresh" "2026-11-07T04:01:00Z" "$T/l3.json"
check "$(python3 "$T/lap4.py" "$T/l3.json" standin "laptop not verified since 2026-11-04 20:00 PST" 2>&1)" "ok" \
  "past two days: not verified since its time, GitHub stands in"
lap_census "$T/rep-none" "2026-11-05T10:50:00Z" "$T/l4.json"
check "$(python3 "$T/lap4.py" "$T/l4.json" standin "laptop not verified: it has put no report" 2>&1)" "ok" "an absent report"
lap_census "$T/rep-torn" "2026-11-05T10:50:00Z" "$T/l5.json"
check "$(python3 "$T/lap4.py" "$T/l5.json" standin "laptop not verified: its own report does not read" 2>&1)" "ok" "a torn report"
lap_census "$T/rep-shape" "2026-11-05T10:50:00Z" "$T/l6.json"
check "$(python3 "$T/lap4.py" "$T/l6.json" standin "laptop not verified: its own report does not read" 2>&1)" "ok" "a report of another shape"
lap_census "$T/rep-ahead" "2026-11-05T10:50:00Z" "$T/l7.json"
check "$(python3 "$T/lap4.py" "$T/l7.json" standin "laptop not verified: its own report is stamped in the future" 2>&1)" "ok" "a report from the future"
lap_census "$T/rep-part" "2026-11-05T10:50:00Z" "$T/l8.json"
check "$(python3 "$T/lap4.py" "$T/l8.json" part "a repo's worktrees did not read there" 2>&1)" "ok" "a repo the laptop could not read is unknown, never clean"
check "$([ -e "$T/laptop.breach" ] && echo yes || echo no)" "no" "no road to a laptop in any of them"

REPORTS="$T/rep-fresh" python3 "$T/make-cache.py" "$T/queue-fixture" "$T/hosts-fixture" "$T/cache-source"
TIDY_HOST=buildbox TIDY_NOW="2026-11-05T10:50:00Z" TIDY_SSH="$T/bin/tidy-ssh-stub" TIDY_LOGS_DIR="$T/logs" \
  TIDY_STATE_DIR="$T/state" python3 "$SCRATCH_REGATTA" tidy --repo "$REPO" > "$T/l1.md"
has "$(cat "$T/l1.md")" "its own report of 2026-11-04 20:00 PST" "the digest gives the report's own time"
has "$(cat "$T/l1.md")" "1 branch(es) with no worktree hold commits origin lacks: \`claude/laptop/2026-11-05-loose\`" "  names the branches with no worktree"
has "$(cat "$T/l1.md")" "keeps back 2 unpushed branch(es) of confidential scopes and 0 of guarded repos" "  and counts what it does not name"
has "$(cat "$T/l1.md")" "nothing since is seen" "  and that nothing after it is seen"
hasnt "$(cat "$T/l1.md")" "secscope" "  a confidential name nowhere"
TIDY_HOST=buildbox python3 "$TIDY" --self-report > "$T/nolap.out" 2>&1
check "$?" "2" "--self-report is a laptop's alone"
printf '{' > "$T/torn-repos.json"
CLAUDE_REPOS_JSON="$T/torn-repos.json" self_report "2026-11-05T04:00:00Z" > "$T/torn-reg.out" 2>&1
check "$?" "5" "a torn registry: nothing leaves the laptop"
python3 "$T/make-cache.py" "$T/queue-fixture" "$T/hosts-fixture" "$T/cache-source"
echo "== 4b. dispatch-queue unpushed, and the sweep's start of a laptop's read"
mkdir -p "$T/up/cfg" "$T/up/usr"   # a HOME of its own: its queue home would replace the clone the later sections read
cp -R "$T/cfg/." "$T/up/cfg"
HOME="$T/up/usr" REGATTA_CONFIG="$T/up/cfg" python3 "$D/test_unpushed.py" "$M/bin/dispatch-queue" "$T" > "$T/unpushed.out" 2>&1
check "$?" "0" "the verb puts a laptop's own report alone, and only a laptop's sweep starts one"
grep -E "^(FAIL|ERROR|[A-Za-z]*Error)" "$T/unpushed.out" | sed 's/^/         | /'

echo "== 5. weekly_host('tidy') gate: non-weekly host skips GitHub reads cleanly"
: > "$T/gh.calls"
printf 'otherbox\n' > "$T/cfg/aurora/host"
TIDY_HOST=buildbox TIDY_NOW="2026-11-05T10:50:00Z" TIDY_SSH="$T/bin/tidy-ssh-stub" \
  TIDY_LOGS_DIR="$T/logs" TIDY_STATE_DIR="$T/state" \
  python3 "$SCRATCH_REGATTA" tidy --repo "$REPO" --json > "$T/nonweekly.json"
check "$?" "0" "non-weekly host exits 0"
check "$(wc -l < "$T/gh.calls" | tr -d ' ')" "0" "zero gh calls made when weekly_host says skip"
check "$(python3 -c '
import json, sys
d = json.loads(open(sys.argv[1]).read())
assert d["github"]["status"] == "skipped", d["github"]
assert d["classes"]["C9"]["status"] == "skipped", d["classes"]["C9"]
assert d["metrics"]["G2"] is None and d["metrics"]["G3"] is None and d["metrics"]["G4"] == 1, d["metrics"]
print("ok")
' "$T/nonweekly.json" 2>&1)" "ok" "GitHub classes marked skipped while host classes still run"
printf 'buildbox\n' > "$T/cfg/aurora/host"

echo "== 6. State mark read-only window (per-repo state mark JSON)"
cat > "$T/state/example_repo.json" <<'EOF'
{"until": "2026-11-05T08:25:00Z"}
EOF
TIDY_HOST=buildbox TIDY_NOW="2026-11-05T10:50:00Z" TIDY_SSH="$T/bin/tidy-ssh-stub" \
  TIDY_LOGS_DIR="$T/logs" TIDY_STATE_DIR="$T/state" \
  python3 "$SCRATCH_REGATTA" tidy --repo "$REPO" --json > "$T/mark.json"
check "$(python3 -c '
import json, sys
d = json.loads(open(sys.argv[1]).read())
assert d["window"]["mode"] == "mark" and d["window"]["since"] == "2026-11-05T08:25:00Z", d["window"]
print("ok")
' "$T/mark.json" 2>&1)" "ok" "window reads existing state mark without modifying it"

echo "== 7. Fail-closed registry traps (torn JSON, dangling symlink, bad narrowing) and --scope yard rule"
# --scope off its yard refuses cleanly (exit 3) without leaking repo contents.
out_offyard=$(TIDY_HOST=buildbox TIDY_NOW="2026-11-05T10:50:00Z" TIDY_SSH="$T/bin/tidy-ssh-stub" \
  python3 "$SCRATCH_REGATTA" tidy --scope secscope 2>&1)
check "$?" "3" "--scope secscope off its yard exits 3"

# --scope ON its yard runs on the confidential scope's repo.
mkdir -p "$T/remote-sec/projects" "$T/remote-sec/logs" "$T/remote-sec/claude"
ALLOW_SECSCOPE_GH=1 ALLOW_SEC_SSH=1 TIDY_HOST=sec-yard TIDY_NOW="2026-11-05T10:50:00Z" TIDY_SSH="$T/bin/tidy-ssh-stub" \
  TIDY_LOGS_DIR="$T/logs" TIDY_STATE_DIR="$T/state" \
  python3 "$SCRATCH_REGATTA" tidy --scope secscope --repo "$SEC_REPO" --json > "$T/inscope.json"
check "$?" "0" "--scope secscope on sec-yard exits 0"
check "$(python3 -c 'import json, sys; d = json.loads(open(sys.argv[1]).read()); print(len(d["repos"]))' "$T/inscope.json")" "1" "--scope secscope on its yard includes its repo"

# Malformed confidential boolean fails closed (exit 5).
cat > "$T/repos-badbool.json" <<'EOF'
{"repos": {"sec/secret-vault": {}}, "scopes": {"secscope": {"repos": ["sec/*"], "confidential": "yes"}}}
EOF
out_bb=$(CLAUDE_REPOS_JSON="$T/repos-badbool.json" TIDY_HOST=buildbox python3 "$SCRATCH_REGATTA" tidy 2>&1)
check "$?" "5" "non-boolean confidential flag fails closed (exit 5)"
hasnt "$out_bb" "secret-vault" "no repo leaked on malformed confidential flag"

# Torn JSON fails closed (exit 5).
printf '{torn json' > "$T/repos-torn.json"
out_torn=$(CLAUDE_REPOS_JSON="$T/repos-torn.json" TIDY_HOST=buildbox python3 "$SCRATCH_REGATTA" tidy 2>&1)
check "$?" "5" "torn repos.json fails closed (exit 5)"
hasnt "$out_torn" "secret-vault" "no repo leaked on torn registry"

# Dangling symlink fails closed (exit 5).
ln -s "$T/does-not-exist.json" "$T/repos-dangling.json"
out_dang=$(CLAUDE_REPOS_JSON="$T/repos-dangling.json" TIDY_HOST=buildbox python3 "$SCRATCH_REGATTA" tidy 2>&1)
check "$?" "5" "dangling repos.json symlink fails closed (exit 5)"
hasnt "$out_dang" "secret-vault" "no repo leaked on dangling registry link"

# Malformed scope repos string (non-list) fails closed (exit 5).
cat > "$T/repos-badlist.json" <<'EOF'
{"repos": {"sec/secret-vault": {}}, "scopes": {"secscope": {"repos": "sec/*", "confidential": true}}}
EOF
out_bl=$(CLAUDE_REPOS_JSON="$T/repos-badlist.json" TIDY_HOST=buildbox python3 "$SCRATCH_REGATTA" tidy 2>&1)
check "$?" "5" "string scope repos list fails closed (exit 5)"
hasnt "$out_bl" "secret-vault" "no repo leaked on malformed scope repos list"

# Confidential --scope with missing yard fails closed (exit 5).
cat > "$T/repos-noyard.json" <<'EOF'
{"repos": {"sec/secret-vault": {}}, "scopes": {"secscope": {"repos": ["sec/*"], "confidential": true}}}
EOF
out_ny=$(CLAUDE_REPOS_JSON="$T/repos-noyard.json" TIDY_HOST=buildbox python3 "$SCRATCH_REGATTA" tidy --scope secscope 2>&1)
check "$?" "5" "confidential --scope without yard fails closed (exit 5)"
hasnt "$out_ny" "secret-vault" "no repo leaked when confidential yard missing"

echo "== 8. Review regression cases (open/conf --scope fences, run-cap parser, unreadable queue, RESTACK_RE, red-from-main, DIRTY+red)"

# 8a: --scope open-umbrella blocks confidential hosts and confidential logbook-repo.
rm -f "$T/fence.breach" "$T/open.breach"
printf 'sec/secret-vault\n' > "$T/cfg/helm/logbook-repo"
TIDY_HOST=buildbox TIDY_NOW="2026-11-05T10:50:00Z" TIDY_SSH="$T/bin/tidy-ssh-stub" \
  TIDY_LOGS_DIR="$T/logs" TIDY_STATE_DIR="$T/state" \
  python3 "$SCRATCH_REGATTA" tidy --scope open-umbrella --json > "$T/open-scope.json"
check "$?" "0" "--scope open-umbrella exits 0"
check "$([ -e "$T/fence.breach" ] && echo yes || echo no)" "no" "--scope open-umbrella never SSHes sec-ssh or queries confidential logbook"
cat > "$T/check_8a.py" <<'PY'
import json, sys
d = json.loads(open(sys.argv[1]).read())
c4h = set(d["classes"]["C4"]["hosts"].keys())
c6h = {x["host"] for x in d["classes"]["C6"]["hosts"]}
assert "secscope-agent" not in c4h and "sec-yard" not in c4h, c4h
assert "secscope-agent" not in c6h and "sec-yard" not in c6h, c6h
assert d["confidential"]["hosts"] >= 1, d["confidential"]
assert d["classes"]["C9"]["status"] == "skipped" and d["classes"]["C9"]["reason"] == "fenced", d["classes"]["C9"]
print("ok")
PY
check "$(python3 -B "$T/check_8a.py" "$T/open-scope.json" 2>&1)" "ok" "--scope open-umbrella fences confidential hosts in C4/C6 and confidential logbook in C9"
printf 'example/logbook\n' > "$T/cfg/helm/logbook-repo"

# 8b: --scope secscope on sec-yard with custom-named node collects own SSH worktrees & restack logs while blocking open hosts and out-of-scope logbook.
mkdir -p "$T/cfg/wharf-runs/nodes/custom" "$T/remote-custom/projects/sec" "$T/remote-custom/logs" "$T/remote-custom/claude"
printf 'customnode\n' > "$T/cfg/wharf-runs/nodes/custom/name"
printf 'secscope\n' > "$T/cfg/wharf-runs/nodes/custom/scope"
printf 'custom-ssh\n' > "$T/cfg/wharf-runs/nodes/custom/ssh"
git init --bare -q "$T/bare/secvault.git"
git -C "$SEC_REPO" remote set-url origin "$T/bare/secvault.git"
git -C "$SEC_REPO" push -q origin HEAD:refs/heads/main
git clone -q "$T/bare/secvault.git" "$T/remote-custom/projects/sec/secret-vault"
git -C "$T/remote-custom/projects/sec/secret-vault" worktree add -q -b "claude/customnode-agent/2026-11-05-sec-wt" "$T/remote-custom/wt-sec" main
echo "sec node work" > "$T/remote-custom/wt-sec/s.txt"
git -C "$T/remote-custom/wt-sec" add s.txt
git -C "$T/remote-custom/wt-sec" commit -q -m "sec node local"
git -C "$T/remote-custom/projects/sec/secret-vault" push -q "$T/bare/secvault.git" "claude/customnode-agent/2026-11-05-sec-wt:refs/heads/claude/customnode-agent/2026-11-05-sec-wt"
git -C "$T/remote-custom/projects/sec/secret-vault" fetch -q
echo "sec ahead" >> "$T/remote-custom/wt-sec/s.txt"
git -C "$T/remote-custom/wt-sec" commit -q -am "sec ahead"
git -C "$SEC_REPO" config remote.origin.url "https://github.com/example/secret-vault.git"

rm -f "$T/open.breach" "$T/fence.breach"
ALLOW_SECSCOPE_GH=1 ALLOW_SEC_SSH=1 STRICT_SECSCOPE=1 TIDY_HOST=sec-yard TIDY_NOW="2026-11-05T10:50:00Z" \
  TIDY_SSH="$T/bin/tidy-ssh-stub" TIDY_LOGS_DIR="$T/logs" TIDY_STATE_DIR="$T/state" \
  python3 "$SCRATCH_REGATTA" tidy --scope secscope --since "2026-11-04T10:50:00Z" --json > "$T/sec-scope.json"
check "$?" "0" "--scope secscope with custom yard node exits 0"
check "$([ -e "$T/open.breach" ] && echo yes || echo no)" "no" "--scope secscope never SSHes open fleet peers"
cat > "$T/check_8b.py" <<'PY'
import json, sys
d = json.loads(open(sys.argv[1]).read())
c4h = d["classes"]["C4"]["hosts"]
assert "customnode-agent" in c4h and c4h["customnode-agent"]["unpushed"] == 1, c4h
assert "node-a-agent" not in c4h and "laptop" not in c4h, c4h
c6h = {x["host"] for x in d["classes"]["C6"]["hosts"]}
assert "buildbox" not in c6h and "node-a-agent" not in c6h and "laptop" not in c6h, c6h
c7 = d["classes"]["C7"]
assert c7["total_lines"] == 1 and "sec/secret-vault#99" in c7["unheld_by_pr"], c7
assert d["classes"]["C9"]["status"] == "skipped" and d["classes"]["C9"]["reason"] == "outside scope", d["classes"]["C9"]
print("ok")
PY
check "$(python3 -B "$T/check_8b.py" "$T/sec-scope.json" 2>&1)" "ok" "--scope secscope collects custom-node SSH worktrees & restack logs and skips out-of-scope logbook"
rm -rf "$T/cfg/wharf-runs/nodes"

# 8c: read_run_cap_fallback parses wharf-runs/run-cap locally without calling `regatta limit`.
cat > "$T/tree/modules/regatta/libexec/limit" <<EOF
#!/bin/sh
echo "limit called: \$*" > "$T/limit.called"
exit 99
EOF
chmod +x "$T/tree/modules/regatta/libexec/limit"

cat > "$T/cfg/wharf-runs/run-cap" <<'EOF'
# fleet caps with notes and multi-line entries
4 (default cap)
buildbox:5 (base cap)
node-a-agent:6 (node room)
pausedbox:0 (paused)
EOF
mkdir -p "$T/cfg/live/wharf-runs"
cat > "$T/cfg/live/wharf-runs/run-cap" <<'EOF'
buildbox:2 (live reef cap)
node-a-agent:1 (stale local copy for remote host ignored)
EOF
cat > "$T/check_8c.py" <<'PY'
import importlib.machinery, importlib.util, os, sys
sys.dont_write_bytecode = True
p = sys.argv[1]
loader = importlib.machinery.SourceFileLoader("tidy_mod", p)
spec = importlib.util.spec_from_loader("tidy_mod", loader)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
assert m.read_run_cap_fallback("buildbox", "buildbox") == 2
assert m.read_run_cap_fallback("node-a-agent", "buildbox") == 6
assert m.read_run_cap_fallback("unlisted-node", "buildbox") == 4
assert m.read_run_cap_fallback("pausedbox", "buildbox") == 0
# a paused host, and one whose published cap does not read, have no idle room; the latter never takes the fallback's 4
import time, types
from unittest.mock import patch
fence = types.SimpleNamespace(open_marks=set(), is_conf_scope=False, scope_arg=None, here="buildbox",
                              host_blocked=lambda h: False, host_is_confidential_skip=lambda h, r: False)
for host, slots, cap, idle in (("pausedbox", {}, 0, []), ("unlisted-node", {"busy": 1, "cap": None}, None, []),
                               ("unlisted-node", {"busy": 1, "cap": 3}, 3, ["unlisted-node"])):
    row = {"at": time.time(), "mem": {"avail": 80}, "slots": slots, "headroom": {"room": True}, "limits": {}}
    with patch.object(m, "cached_state", return_value=(None, {"hosts": {host: row}, "ref": {}})):
        c6, by = m.collect_hosts(fence, {"hosts": set()}, [])
    assert by[host]["run_cap"] == cap, (host, slots, by[host])
    assert [x["host"] for x in c6["idle_room"]] == idle, (host, slots, c6["idle_room"])
print("ok")
PY
check "$(TIDY_HOST=buildbox python3 -B "$T/check_8c.py" "$T/tree/modules/wharf-runs/libexec/tidy" 2>&1)" "ok" "read_run_cap_fallback parses notes, multi-line entries, local live cap, and bare default"
check "$([ -e "$T/limit.called" ] && echo yes || echo no)" "no" "read_run_cap_fallback never invokes regatta limit"
rm -rf "$T/cfg/live"
cat > "$T/cfg/wharf-runs/run-cap" <<'EOF'
buildbox:3
node-a-agent:3
EOF
check "$(TIDY_HOST=buildbox python3 -B -c '
import importlib.machinery, importlib.util, sys
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("t", sys.argv[1])
spec = importlib.util.spec_from_loader("t", loader)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
assert m.read_run_cap_fallback("unlisted-node", "buildbox") == 3
print("ok")
' "$T/tree/modules/wharf-runs/libexec/tidy" 2>&1)" "ok" "read_run_cap_fallback defaults to 3 when host and bare default are absent"

# 8d: dispatch-queue unreadable stores (fenced local=secscope vs fleet) + typed finish pin exclusion.
cp "$T/queue-fixture" "$T/dq.orig"
cat > "$T/queue-fixture" <<'EOF'
#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
if args[:2] == ["hosts", "get"]:
    print(json.dumps({"rows": {}, "retired": {}}))
    sys.exit(0)
if args[:1] == ["list"]:
    mode = os.environ.get("DQ_MODE", "bad_conf")
    if mode == "bad_conf":
        print(json.dumps({
            "unreadable": True,
            "why": ["local=secscope: torn file in secscope"],
            "bad_stores": [{"store": "local=secscope", "why": "torn file in secscope", "keys": []}],
            "entries": [
                {
                    "qid": "fleet:10",
                    "repo": "example/repo",
                    "branch": "claude/laptop/2026-11-01-typed-pin",
                    "topic": "typed-pin",
                    "kind": "finish",
                    "state": "queued",
                    "host": "laptop",
                    "pin_kind": "typed",
                    "queued_at": "2026-11-05T09:00:00Z",
                    "after": []
                }
            ]
        }))
    else:
        print(json.dumps({
            "unreadable": True,
            "bad_stores": [{"store": "fleet", "why": "fleet store offline", "keys": []}],
            "entries": []
        }))
    sys.exit(0)
sys.exit(0)
EOF
chmod +x "$T/queue-fixture"

DQ_MODE=bad_conf python3 "$T/make-cache.py" "$T/queue-fixture" "$T/hosts-fixture" "$T/cache-source"
TIDY_HOST=buildbox TIDY_NOW="2026-11-05T10:50:00Z" TIDY_SSH="$T/bin/tidy-ssh-stub" \
  TIDY_LOGS_DIR="$T/logs" TIDY_STATE_DIR="$T/state" \
  python3 "$SCRATCH_REGATTA" tidy --repo "$REPO" --json > "$T/unr-conf.json"
check "$?" "0" "tidy with torn confidential local store exits 0"
hasnt "$(cat "$T/unr-conf.json")" "secscope" "torn local=secscope store name is scrubbed from C1/C2/C12 holds"
cat > "$T/check_8d1.py" <<'PY'
import json, sys
d = json.loads(open(sys.argv[1]).read())
assert d["classes"]["C5"]["unreadable"] is None, d["classes"]["C5"]
assert d["metrics"]["G4"] == 0, d["metrics"]
assert d["confidential"]["queue_entries"] >= 1, d["confidential"]
assert d["classes"]["C5"]["pinned_finishes_no_room"] == [], d["classes"]["C5"]
c2_holds = [x["queue_hold"] for x in d["classes"]["C2"]["items"] if x.get("queue_hold")]
assert c2_holds and all("local=<fenced>" in h for h in c2_holds), c2_holds
print("ok")
PY
check "$(python3 -B "$T/check_8d1.py" "$T/unr-conf.json" 2>&1)" "ok" "fenced bad store increments confidential.queue_entries, scrubs holds, skips typed finish pin, and keeps G4 numeric"

DQ_MODE=bad_fleet python3 "$T/make-cache.py" "$T/queue-fixture" "$T/hosts-fixture" "$T/cache-source"
TIDY_HOST=buildbox TIDY_NOW="2026-11-05T10:50:00Z" TIDY_SSH="$T/bin/tidy-ssh-stub" \
  TIDY_LOGS_DIR="$T/logs" TIDY_STATE_DIR="$T/state" \
  python3 "$SCRATCH_REGATTA" tidy --repo "$REPO" --json > "$T/unr-fleet.json"
check "$?" "0" "tidy with unreadable fleet store exits 0"
cat > "$T/check_8d2.py" <<'PY'
import json, sys
d = json.loads(open(sys.argv[1]).read())
assert d["classes"]["C5"]["unreadable"] is not None, d["classes"]["C5"]
assert d["metrics"]["G4"] is None, d["metrics"]
assert any("queue unreadable:" in s for s in d["not_verified"]), d["not_verified"]
print("ok")
PY
check "$(python3 -B "$T/check_8d2.py" "$T/unr-fleet.json" 2>&1)" "ok" "unreadable fleet store populates C5.unreadable, appends not_verified, and sets G4 to None"
mv "$T/dq.orig" "$T/queue-fixture"
python3 "$T/make-cache.py" "$T/queue-fixture" "$T/hosts-fixture" "$T/cache-source"

# 8e: RESTACK_RE red_road / not judged shapes, cross-repo PR# collision, is_red_from_main skipped push & older pr_ts, and DIRTY+red single count.
cat > "$T/check_8e.py" <<'PY'
import importlib.machinery, importlib.util, pathlib, sys
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("tidy_mod", sys.argv[1])
spec = importlib.util.spec_from_loader("tidy_mod", loader)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

# 1. RESTACK_RE matches all red_road and not judged shapes + cross-repo #513 isolation.
lines = [
    "2026-11-05T09:00:00Z restack ex/repo-a #513 claude/laptop/2026-11-05-a: refused — local branch holds commits the PR's head lacks",
    "2026-11-05T09:01:00Z restack ex/repo-b #513 claude/laptop/2026-11-05-b: refused — local branch holds commits the PR's head lacks",
    "2026-11-05T09:02:00Z restack ex/repo-b #514 claude/laptop/2026-11-05-c: red (check): a rerun was already spent",
    "2026-11-05T09:03:00Z restack ex/repo-b #515 claude/laptop/2026-11-05-d: red — run 42 failed",
    "2026-11-05T09:04:00Z restack ex/repo-b #516 claude/laptop/2026-11-05-e: the rerun of run 42 was refused (exit 1)",
    "2026-11-05T09:05:00Z restack ex/repo-b #517 claude/laptop/2026-11-05-f: not judged — mergeable is UNKNOWN",
]
for ln in lines:
    assert m.RESTACK_RE.search(ln), ln

reg = {"repos": {"ex/repo-a": {}, "ex/repo-b": {}}, "scopes": {}}
fence = m.Fence(reg, None, "buildbox")
ra = m.common.PROJECTS / "ex/repo-a"
rb = m.common.PROJECTS / "ex/repo-b"
c7 = m.collect_restack_logs(
    lines, [ra, rb], fence, {str(ra): {513}},
    m.parse_ts("2026-11-05T08:00:00Z"), m.parse_ts("2026-11-05T10:00:00Z"),
)
assert c7["total_lines"] == 6, c7
assert "ex/repo-a#513" not in c7["unheld_by_pr"], c7
assert "ex/repo-b#513" in c7["unheld_by_pr"], c7
assert c7["unheld_by_kind"]["stale local branch"] == 1, c7

# 2. is_red_from_main ignores "skipped" push runs (CI_SKIP_MAIN_PUSH) and returns None (unknown) when pr_ts predates fetched runs.
runs = [
    {"databaseId": 302, "event": "push", "status": "completed", "conclusion": "skipped", "createdAt": "2026-11-05T09:30:00Z"},
    {"databaseId": 301, "event": "schedule", "status": "completed", "conclusion": "failure", "createdAt": "2026-11-05T09:17:00Z"},
]
assert m.is_red_from_main(m.parse_ts("2026-11-05T09:45:00Z"), runs) is True
assert m.is_red_from_main(m.parse_ts("2026-11-05T08:00:00Z"), runs) is None

# 3. Unheld ready automerge PR that is BOTH DIRTY and red stays in C2 only and counts once in G2.
orig_gh = m.run_gh_json
orig_git = m.git_out
try:
    m.git_out = lambda repo, *a: "https://github.com/ex/repo-a.git" if a[:2] == ("remote", "get-url") else "main"
    def fake_gh(args, timeout=25):
        if args[:2] == ["pr", "list"]:
            return ([{
                "number": 42, "title": "Dirty and red", "headRefName": "claude/buildbox/2026-11-05-dirty-red",
                "headRefOid": "deadbeef1234", "isDraft": False, "mergeStateStatus": "DIRTY",
                "mergeable": "CONFLICTING", "autoMergeRequest": {"enabledAt": "2026-11-05T09:00:00Z"},
                "labels": [], "updatedAt": "2026-11-05T09:30:00Z",
                "statusCheckRollup": [{"name": "check", "status": "COMPLETED", "conclusion": "FAILURE", "startedAt": "2026-11-05T09:30:00Z"}],
            }], None)
        return ([], None)
    m.run_gh_json = fake_gh
    c1, c2, c3, gh_meta, _, _ = m.collect_prs([ra], None, "buildbox", "run", "", m.parse_ts("2026-11-05T10:00:00Z"), fence=fence)
    code_log = "2026-11-05T09:00:00Z restack ex/repo-a #42 claude/buildbox/2026-11-05-dirty-red: refused — a code conflict: app.py"
    evidence = m.collect_restack_logs([code_log], [ra], fence, {}, 0, m.parse_ts("2026-11-05T10:00:00Z"))
    m.narrow_code_conflicts(c2, evidence, [ra])
    assert c1["items"] == [], c1
    assert len(c2["items"]) == 1 and c2["unheld_count"] == 1, c2
    g2 = len(c1["items"]) + c2["unheld_count"]
    assert g2 == 1, g2
finally:
    m.run_gh_json = orig_gh
    m.git_out = orig_git

# 4. C2 uses the newest result in the window, not any historical conflict.
# Deliberately unordered peer logs; same-second results use their written order.
since = m.parse_ts("2026-11-05T08:00:00Z")
until = m.parse_ts("2026-11-05T10:00:00Z")
def line(num, at, result, repo="ex/repo-a", branch=None):
    return "%s restack %s #%d %s: %s" % (at, repo, num, branch or "claude/laptop/2026-11-05-p%d" % num, result)
code = "refused — a code conflict: app.py conflicts under a plain merge"
stale = "refused — local branch holds commits the PR's head lacks"
list_ok = "restacked — rebased onto main, lists merged"
lines = [
    line(1, "2026-11-05T09:30:00Z", code),
    line(1, "2026-11-05T09:00:00Z", stale),
    line(2, "2026-11-05T09:30:00Z", list_ok),
    line(2, "2026-11-05T09:00:00Z", code),
    line(3, "2026-11-05T09:00:00Z", code),
    line(3, "2026-11-05T09:30:00Z", stale),
    line(4, "2026-11-05T07:59:59Z", code),
    line(4, "2026-11-05T10:00:01Z", code),
    line(5, "2026-11-05T09:00:00Z", code, repo="ex/repo-b"),
    line(6, "2026-11-05T09:00:00Z", code),
    line(6, "2026-11-05T09:00:00Z", list_ok),
    line(7, "2026-11-05T09:00:00Z", code),
    line(8, "2026-11-05T09:00:00Z", code, branch="claude/laptop/2026-11-05-old-branch"),
]
evidence = m.collect_restack_logs(lines, [ra, rb], fence, {}, since, until)
bad_stamp = m.collect_restack_logs([line(3, "2026-13-01T06:00:00+00:00", code)], [ra, rb], fence, {}, since, until)
assert bad_stamp["total_lines"] == 0, bad_stamp   # a stamp that does not parse is outside a window, never inside every one
assert evidence["total_lines"] == 9, evidence  # successes stay out of C7's refusal totals
assert evidence["by_pr"]["ex/repo-a#2"]["kinds"] == {"code conflict": 1}, evidence
candidates = {"items": [dict(repo=str(ra), number=i, branch="claude/laptop/2026-11-05-p%d" % i,
    queue_hold="queued" if i == 7 else None, ask="finish p%d" % i) for i in range(1, 10)]}
m.narrow_code_conflicts(candidates, evidence, [ra, rb])
assert [p["number"] for p in candidates["items"]] == [1, 7], candidates
assert candidates["unheld_count"] == 1, candidates
assert [p["number"] for p in candidates["restack_items"]] == [2, 3, 4, 5, 6, 8, 9], candidates
assert all("ask" not in p for p in candidates["restack_items"]), candidates
assert all(p["ask"].startswith("finish ") for p in candidates["items"]), candidates

print("ok")
PY
check "$(TIDY_HOST=buildbox python3 -B "$T/check_8e.py" "$T/tree/modules/wharf-runs/libexec/tidy" 2>&1)" "ok" "C2 newest restack evidence, cross-repo PR# key, main-run rules, and DIRTY+red single G2 count all hold"

echo "== 9. Confirmed review defects: failed reads, repository identity, current tips and denied writes"
cat > "$T/review.py" <<'PY'
import builtins, contextlib, importlib.machinery, importlib.util, io, json, os, pathlib, shlex, subprocess, sys
from types import SimpleNamespace
from unittest.mock import patch
loader = importlib.machinery.SourceFileLoader("tidy_review", sys.argv[1])
spec = importlib.util.spec_from_loader(loader.name, loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)
ra, scratch = pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3])
rb = m.common.PROJECTS / "team-b/repo"
rb.parent.mkdir(parents=True)
subprocess.run(["git", "clone", "-q", str(ra), str(rb)], check=True)
branch = "claude/laptop/2026-11-05-shared"
wa, wb = scratch / "shared-a", scratch / "shared-b"
for repo, wt in ((ra, wa), (rb, wb)):
    subprocess.run(["git", "-C", str(repo), "worktree", "add", "-q", "-b", branch, str(wt), "main"], check=True)
session = pathlib.Path(os.environ["CLAUDE_CONFIG_DIR"]) / "sessions/review.json"
session.write_text(json.dumps(dict(pid=os.getpid(), branch=branch, name="build-shared", cwd=str(wa))))
body = shlex.split(m.REMOTE_PROBE_SH)[3]
real_run = subprocess.run
real_open = builtins.open
real_read_text = pathlib.Path.read_text
def probe(fail=None, hints=None, extra_env=None, is_laptop=True):
    def run(cmd, **kwargs):
        if fail and cmd[0] == "git" and fail in cmd:
            return subprocess.CompletedProcess(cmd, 128, "", "injected failure")
        return real_run(cmd, **kwargs)
    def open_file(file, *args, **kwargs):
        if fail == "logs" and str(file).endswith("autofinish-2026-11-05.log"):
            raise PermissionError("injected log failure")
        return real_open(file, *args, **kwargs)
    def read_text(path, *args, **kwargs):
        if fail == "projects" and str(path).endswith("regatta/projects"):
            raise PermissionError("injected projects config failure")
        return real_read_text(path, *args, **kwargs)
    out = io.StringIO()
    argv = ["-", "1793875800", "0", "1793875800", "build,finish", "1" if is_laptop else "0", "30", "1" if fail == "logs" else "0"]
    argv += [str(ra), str(rb)] if hints is None else hints
    with patch.dict(os.environ, dict({"TIDY_LOGS_DIR": str(scratch / "logs")}, **(extra_env or {}))), \
            patch.object(sys, "argv", argv), patch.object(subprocess, "run", run), \
            patch.object(builtins, "open", open_file), patch.object(pathlib.Path, "read_text", read_text), contextlib.redirect_stdout(out):
        exec(compile(body, "<tidy-probe>", "exec"), {})
    return json.loads(out.getvalue())
d = probe()
a = next(r for r in d["repos"][str(ra)] if r["branch"] == branch)
b = next(r for r in d["repos"][str(rb)] if r["branch"] == branch)
assert a["live"] and a["kind"] == "dispatched", a
assert not b["live"] and b["ui_only"] and b["kind"] == "ui", b
# tidy's report marker, untracked in a worktree tidy made, is no dirt; anything beside it still is
(wb / "docs/tidy").mkdir(parents=True)
(wb / "docs/tidy/.tidy-report").write_text("marker\n")
assert next(r for r in probe()["repos"][str(rb)] if r["branch"] == branch)["dirty"] == 0
(wb / "docs/tidy/asks.md").write_text("an edit\n")
assert next(r for r in probe()["repos"][str(rb)] if r["branch"] == branch)["dirty"] == 1
for f in ("asks.md", ".tidy-report"):
    (wb / "docs/tidy" / f).unlink()
session.unlink()
for fail in ("worktree", "status", "rev-list", "for-each-ref", "--git-dir", "config"):
    d = probe(fail)
    assert str(ra) in d["partial"] and str(rb) in d["partial"], (fail, d)
    with patch.object(m, "run_probe", return_value=(d, None)):
        rows, _, problems, _ = m.probe_host(None, [str(ra)], 0, 0, 0, True)
    assert rows[str(ra)] is None and problems, (fail, rows, problems)
    summary = m.summarize_host_wts([], complete=not problems)
    assert not summary["complete"] and summary["dirty"] is None and summary["stale"] is None, summary

assert not m.entry_matches_repos({"repo": "team-b/repo"}, [ra])
assert m.resolve_entry_repo({"repo": "team-b/repo"}, [ra, rb]) == rb
assert m.resolve_entry_repo({"repo": "repo"}, [ra, rb]) is None
link = scratch / "repo-alias"
link.symlink_to(ra, target_is_directory=True)
assert m.resolve_entry_repo({"repo": str(link)}, [ra, rb]) == ra
fence = m.Fence({"repos": {}, "scopes": {}}, None, "buildbox")
def counts():
    return {"queue_entries": 0, "hosts": set(), "repos": 0}
entry = dict(repo="team-b/repo", branch=branch, kind="finish", state="queued", host="full", pin_kind="held",
             after=[branch], queued_at="2026-11-05T10:00:00Z")
c2 = [dict(repo=str(ra), branch=branch)]
c5 = m.collect_queue([entry], None, [ra, rb], fence, c2,
                     {"full": dict(room=False)}, 1793875800, counts())
assert len(c5["pinned_finishes_no_room"]) == 1 and not c5["behind_c2"], c5
entry["after"] = [dict(repo=str(ra), branch=branch)]
assert m.collect_queue([entry], None, [ra, rb], fence, c2, {}, 1793875800, counts())["behind_c2"]

seen = []
def git_out(repo, *args):
    seen.append(args)
    if args[:2] == ("remote", "get-url"):
        return "https://github.com/example/repo.git"
    if args[0] == "rev-parse":
        return "new" if "refs/remotes/origin/" in args[-1] else "old"
    return None
def gh(args):
    if args[:2] == ["issue", "list"]:
        return [dict(number=1, title="Stall " + branch, labels=[{"name": "stall"}], body="")], None
    return [dict(number=2, headRefName=branch, headRefOid="old")], None
def known_tip(repo, ref):
    seen.append(("rev-parse", "-q", "--verify", ref + "^{commit}"))
    return "new" if "refs/remotes/origin/" in ref else "old"
with patch.object(m, "git_out", git_out), patch.object(m, "run_gh_json", gh), \
        patch.object(m, "read_tip", known_tip), \
        patch.object(m.landed, "judge", return_value=("waiting", "new work", None)):
    c9 = m.collect_logbook([ra], fence, "run", "")
assert not c9["landed_stalls"], c9
assert any(a[-1] == "refs/remotes/origin/%s^{commit}" % branch for a in seen), seen

# The source reader can return success JSON while its ref is unreadable.
with patch.object(m, "cached_state", return_value=(None, {"hosts": {}, "ref": {"unreadable": "torn"}})):
    warnings = []
    c6, hosts = m.collect_hosts(fence, counts(), warnings)
assert c6["unread"] and hosts is None and warnings, (c6, hosts, warnings)
entry["after"] = []
c5 = m.collect_queue([entry], None, [ra, rb], fence, [], hosts, 1793875800, counts())
assert c5["pinned_room_unknown"] == 1 and not c5["pinned_finishes_no_room"], c5
with patch.object(m, "cached_state", return_value=(None, {"hosts": {"full": None}, "ref": {}})):
    c6, hosts = m.collect_hosts(fence, counts(), [])
c5 = m.collect_queue([entry], None, [ra, rb], fence, [], hosts, 1793875800, counts())
assert c5["pinned_room_unknown"] == 1 and not c5["pinned_finishes_no_room"], c5
# A small cap's last slot is kept for high work (the row's own high_slot_below): a normal finish pinned there has no room.
def pinned(priority, busy=1, **row):
    row = dict(dict(at=1793875800, mem={"avail": 80}, slots={"busy": busy, "cap": 2}, headroom={"room": True},
                    limits={"cap": 2, "high_slot_below": 3}), **row)
    with patch.object(m, "cached_state", return_value=(None, {"hosts": {"full": row}, "ref": {}})):
        _, hosts = m.collect_hosts(fence, counts(), [])
    c5 = m.collect_queue([dict(entry, priority=priority)], None, [ra, rb], fence, [], hosts, 1793875800, counts())
    return len(c5["pinned_finishes_no_room"])
assert [pinned(p) for p in ("normal", "low", None, "high", "force")] == [1, 1, 1, 0, 0]
assert [pinned("normal", busy=0), pinned("high", busy=2), pinned("normal", builder=True), pinned("normal", limits={"cap": 2}),
        pinned("normal", limits={"cap": 2, "high_slot_below": 2})] == [0, 1, 0, 0, 0]

outbox = pathlib.Path.home() / "Library/Caches/run-seed/queue/outbox"
outbox.mkdir()
(outbox / "review.json").write_text(json.dumps(dict(op="set", key="1", fields={"review_marker": True})))

# The next review: nine distinct gaps in fences, selection and incomplete evidence.
reg = {"repos": {"absent/vault": {"github": "corp/private-logbook"}},
       "scopes": {"private-scope": {"repos": ["absent/vault"], "confidential": True, "yard": "private-yard"}}}
private_fence = m.Fence(reg, None, "buildbox")
assert private_fence.repo_fenced("corp/private-logbook"), private_fence.slug_to_keys
with patch.object(m.common, "config_line", return_value="corp/private-logbook"), \
        patch.object(m, "run_gh_json", side_effect=AssertionError("private GitHub read")):
    assert m.collect_logbook([ra], private_fence, "run", "")["reason"] == "fenced"

# Run the real Holds reader/parser, including its bad-store key join and diagnostic.
diagnostic = "local=private-scope: /state/queue-local/private-scope/secret-vault--secret-topic.json does not parse"
bad = [{"store": "local=private-scope", "keys": [m.queue_holds.key_of(str(ra), branch)]}]
answer = dict(entries=[], unreadable=True, bad_stores=bad, why=[diagnostic])
with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, json.dumps(answer), "")):
    held = m.hold_why(m.queue_holds.Holds(), private_fence, ra, branch)
assert "queued step counts as there" in held, held
assert not any(s in held for s in ("secret-vault", "secret-topic", "private-scope", "/state")), held
own_fence = SimpleNamespace(scope_arg="private-scope", is_conf_scope=True, conf_scopes=reg["scopes"])
assert m.scrub_queue_text(diagnostic, own_fence) == diagnostic
warnings = []
c5 = m.collect_queue([], diagnostic, [ra], private_fence, [], {}, 1793875800, counts(),
                     q_bad=bad + [{"store": "fleet", "why": "unread"}], not_verified=warnings)
assert all("secret-topic" not in s and "secret-vault" not in s for s in warnings), warnings

# Empty is a filtered selection, even when the reader's source holds open entries.
assert not m.entry_matches_repos(entry, [])
c5 = m.collect_queue([dict(entry, queued_at="2026-11-01T00:00:00Z")], None, [], fence,
                     [], {}, 1793875800, counts())
assert c5["queued_count"] == 0 and not c5["stale_after_24h"], c5
line = "2026-11-05T09:00:00Z restack team-b/repo #9 %s: refused — a code conflict" % branch
assert m.collect_restack_logs([line], [], fence, {}, 0, 1793875800)["total_lines"] == 0

# With no report of its own, neither a laptop's worktrees nor its newer restack results are known.
with patch.object(m, "probe_host", return_value=({str(ra): []}, [], [], True)), \
        patch.object(m, "peer_ssh_targets", return_value={}), \
        patch.object(m, "laptop_own_report", return_value=(None, "not verified: it has put no report of its own")):
    warnings = []
    hosts, c13, _, logs_ok = m.collect_worktrees_and_logs([ra], fence, "buildbox", 0, 1793875800,
                                                        1793875800, {}, counts(), warnings)
    assert not logs_ok and any("laptop not verified" in w for w in warnings), warnings
    assert c13["total"] is None and hosts["laptop"]["dirty"] is None, (hosts, c13)
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        m.main(["--repo", str(ra), "--all", "--json"])
    report = json.loads(output.getvalue())
    assert report["metrics"]["G2"] is None and report["metrics"]["G3"] is None, report["metrics"]

# A failed open of an actual dated log propagates through every host collector.
d = probe("logs")
assert d["logs_unreadable"], d
with patch.object(m, "run_probe", return_value=(d, None)):
    _, restack, problems, reached = m.probe_host(None, [], 0, 0, 1793875800, False)
assert reached and restack is None and problems, (restack, problems, reached)
with patch.object(m, "probe_host", return_value=({}, restack, problems, True)), \
        patch.object(m, "peer_ssh_targets", return_value={"peer-a": "peer-a"}):
    assert not m.collect_worktrees_and_logs([ra], fence, "laptop", 0, 1793875800, 1793875800,
                                           {}, counts(), [])[-1]

# The snapshot adapter must keep a peer discoverable when a second registry read would tear.
with patch.object(m.common, "read_registry", side_effect=AssertionError("registry reread")), \
        patch.object(m.common, "config_lines", return_value=[]), \
        patch.object(m.common, "nodes_here", return_value=({}, None, {})), \
        patch.object(m.message_peers, "rows", return_value={"peer-a": {"at": m.time.time()}}):
    assert "peer-a" in m.peer_ssh_targets(fence, "buildbox", counts())

# C8 carries the failed repo and renders an unknown count, not a successful zero.
with patch.object(m, "git_out", return_value=None):
    c8 = m.collect_stray_briefs([ra])
assert c8["count"] is None and str(ra) in c8["errors"][0], c8
report["classes"]["C8"] = c8
assert "| C8 stray briefs on main | unknown |" in m.render_markdown(report)

# Real archived work rejected by landed.py must also constrain the merged-PR fallback.
arch_branch = "claude/laptop/2026-11-05-archive-review"
def rev(ref):
    return subprocess.check_output(["git", "-C", str(ra), "rev-parse", ref]).decode().strip()
unlanded = rev("origin/claude/buildbox/2026-11-03-still-waiting")
merged_head = rev("origin/main")
real_git_out = m.git_out
def origin_url(repo, *args):
    return "https://github.com/example/repo.git" if args[:2] == ("remote", "get-url") else real_git_out(repo, *args)
def archived_gh(args):
    if args[:2] == ["issue", "list"]:
        return [dict(number=1, title="Stall " + arch_branch, labels=[{"name": "stall"}], body="")], None
    return [dict(number=2, headRefName=arch_branch, headRefOid=merged_head)], None
for namespace in ("refs/archive/", "refs/archive/origin/"):
    ref = namespace + arch_branch
    subprocess.run(["git", "-C", str(ra), "update-ref", ref, unlanded], check=True)
    m.landed.reset()
    assert m.landed.judge(str(ra), arch_branch, fetch=False, github=False)[0] != "landed"
    with patch.object(m, "git_out", origin_url), patch.object(m, "run_gh_json", archived_gh):
        assert not m.collect_logbook([ra], fence, "run", "")["landed_stalls"]
    subprocess.run(["git", "-C", str(ra), "update-ref", "-d", ref], check=True)

# Failed reads must stay visible through the real Git wrappers and helper readers.
real_git_run = m.git_run
def origin_failure(repo, *args, **kwargs):
    if args[:3] == ("remote", "get-url", "origin"):
        return subprocess.CompletedProcess(args, 128, "", "injected origin failure")
    return real_git_run(repo, *args, **kwargs)
with patch.object(m, "git_run", origin_failure):
    c1, c2, _, meta, _, _ = m.collect_prs([ra], None, "buildbox", "run", "", 1793875800)
    assert not c1["items"] and not c2["items"] and str(ra) in meta["errors"][0], meta
    output = io.StringIO()
    with patch.object(m, "collect_worktrees_and_logs", return_value=({}, {"hosts": {}, "total": 0}, [], True)), \
            contextlib.redirect_stdout(output):
        m.main(["--repo", str(ra), "--all", "--json"])
    failed_report = json.loads(output.getvalue())
    assert failed_report["metrics"]["G2"] is None and failed_report["metrics"]["G3"] is None, failed_report["metrics"]

for red in (False, True):
    unknown_pr = dict(number=42, headRefName=branch, isDraft=False, mergeStateStatus="UNKNOWN", mergeable="UNKNOWN",
                      autoMergeRequest={}, labels=[], statusCheckRollup=[dict(name="check", status="COMPLETED", conclusion="FAILURE")] if red else [])
    def failed_view(args, **kwargs):
        if args[:2] == ["pr", "list"]:
            return [unknown_pr], None
        if args[:2] == ["pr", "view"]:
            return None, "detail read failed"
        return [], None
    with patch.object(m, "git_out", origin_url), patch.object(m, "run_gh_json", failed_view):
        c1, c2, _, meta, _, _ = m.collect_prs([ra], None, "buildbox", "run", "", 1793875800)
    assert not c1["items"] and not c2["items"], (c1, c2)
    assert sum("detail read failed" in e for e in meta["errors"]) == 2 and any("unresolved" in e for e in meta["errors"]), meta

# No ref of the branch read (rc=1) is no proof: a merged PR of that name alone lands nothing; rc=128 is an error.
for rc, error in ((1, ""), (1, "execution refused"), (128, "injected tip failure")):
    def tip_result(repo, *args, **kwargs):
        if args[:3] == ("rev-parse", "-q", "--verify"):
            return subprocess.CompletedProcess(args, rc, "", error)
        return real_git_run(repo, *args, **kwargs)
    with patch.object(m, "git_run", tip_result), patch.object(m, "git_out", origin_url), \
            patch.object(m, "run_gh_json", archived_gh), patch.object(m.landed, "judge", return_value=("unknown", "unverified", None)):
        c9 = m.collect_logbook([ra], fence, "run", "")
    if rc == 1 and not error:
        assert not c9["landed_stalls"] and not c9.get("errors"), c9
    else:
        assert not c9["landed_stalls"] and str(ra) in c9["errors"][0], c9

real_branch_git = m.branches_mod.git
for failed_command, rc in (("for-each-ref", 128), ("rev-parse", 128), ("rev-parse", 1)):
    def enumeration_failure(repo, *args, **kwargs):
        if args[0] == failed_command:
            return subprocess.CompletedProcess(args, rc, "", "injected enumeration failure")
        return real_branch_git(repo, *args, **kwargs)
    with patch.object(m.branches_mod, "git", enumeration_failure):
        c10, c12 = m.collect_c10_c12([ra], {}, None, "buildbox", {})
    assert c10["count"] is None and c12["count"] is None and str(ra) in c10["errors"][0], (c10, c12)
    report["classes"].update(C10=c10, C12=c12)
    rendered = m.render_markdown(report)
    assert "| C12 unstarted seeds | unknown" in rendered and "(unknown total)" in rendered, rendered

# Peer-relative repo hints use its configured root, including for session repository joins.
peer_config = scratch / "peer-config"
(peer_config / "regatta").mkdir(parents=True)
(peer_config / "regatta/projects").write_text(str(m.common.PROJECTS))
peer_env = {"REGATTA_CONFIG": str(peer_config), "REGATTA_PROJECTS": ""}
d = probe(hints=["example/repo"], extra_env=peer_env)
assert d["found"] == ["example/repo"] and d["repos"]["example/repo"], d
d = probe("projects", hints=["example/repo"], extra_env=peer_env)
assert "example/repo" in d["partial"], d
with patch.object(m, "run_probe", return_value=(d, None)):
    rows, _, problems, _ = m.probe_host(None, ["example/repo"], 0, 0, 1793875800, False)
assert rows["example/repo"] is None and problems, (rows, problems)

(peer_config / "lighthouse").mkdir()
registry = peer_config / "lighthouse/accounts.json"
sync = scratch / "account-orca.json"
peer_env.update(ACCOUNTS_FILE=str(registry), ACCOUNT_ORCA_FILE=str(sync), CLAUDE_CONFIG_DIR="")
dirty_file = wa / "review-dirty.txt"
dirty_file.write_text("work in a live account session")
for via in ("direct", "orca"):
    account_dir = scratch / ("registered-" + via)
    (account_dir / "sessions").mkdir(parents=True)
    account_session = account_dir / "sessions/live.json"
    account_session.write_text(json.dumps(dict(pid=os.getpid(), branch=branch, cwd=str(wa), name="build-shared")))
    account = dict(label="acct-review", provider="claude")
    account.update({"home": str(account_dir)} if via == "direct" else {"via": "orca"})
    registry.write_text(json.dumps({"accounts": [account]}))
    sync.write_text(json.dumps({"acct-review": {"home": str(account_dir)}} if via == "orca" else {}))
    d = probe(hints=["example/repo"], extra_env=peer_env, is_laptop=False)
    row = next(r for r in d["repos"]["example/repo"] if r["branch"] == branch)
    assert row["live"] and row["kind"] == "dispatched", (via, row)
    assert m.summarize_host_wts([row])["dirty_no_live"] == 0, (via, row)
    account_session.unlink()
dirty_file.unlink()

# Exercise the real helper paths after denying file mutations and Git write verbs.
denied = []
def audit(event, args):
    if event == "open":
        flags = args[2] or 0
        if not isinstance(args[0], int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            denied.append((event, args))
            raise PermissionError("writes denied")
    if event in ("os.mkdir", "os.remove", "os.rename", "os.rmdir", "os.chmod", "os.link", "os.symlink"):
        denied.append((event, args))
        raise PermissionError("mutations denied")
    if event == "subprocess.Popen":
        cmd = args[1]
        if any(w in cmd for w in ("fetch", "init", "read-tree", "apply", "update-ref", "hash-object", "commit-tree")):
            denied.append((event, cmd))
            raise PermissionError("Git writes denied")
sys.addaudithook(audit)
m._CACHED_STATE = None
entries, bad, why = m.CensusHolds().read()
assert entries and not bad and why is None, (entries, bad, why)
assert any(e.get("review_marker") for e in entries), entries
c6, hosts = m.collect_hosts(fence, counts(), [])
assert hosts and not c6["unread"], c6
m.branches_mod.probably = lambda *a: (_ for _ in ()).throw(AssertionError("temporary-index hint called"))
c10, c12 = m.collect_c10_c12([ra], {}, m.CensusHolds(), "buildbox", {str(ra): []})
assert any(p["reason"] == "every commit has an equivalent on main" for p in c10["items"]), c10
assert c12["items"], c12
os.environ["HOME"] = str(scratch / "missing-cache")
m._CACHED_STATE = None
entries, bad, why = m.CensusHolds().read()
assert bad and why, (entries, bad, why)
assert not denied, denied
print("ok")
PY
check "$(TIDY_HOST=buildbox python3 -B "$T/review.py" "$T/tree/modules/wharf-runs/libexec/tidy" "$REPO" "$T" 2>&1)" "ok" "seven review defects, real cache and branch helpers with writes denied"

echo "== 10. The landing review's fixes: no laptop key, a fenced pin with no row, an unread fleet ref, a log failure, a scope name with a space"
cat > "$T/landing.py" <<'PY'
import importlib.machinery, importlib.util, os, pathlib, subprocess, sys
from types import SimpleNamespace
from unittest.mock import patch
loader = importlib.machinery.SourceFileLoader("tidy_landing", sys.argv[1])
spec = importlib.util.spec_from_loader(loader.name, loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)
cfg = pathlib.Path(sys.argv[2])
def counts():
    return {"queue_entries": 0, "hosts": set(), "repos": 0}
def local_probe(problems=()):
    row = dict(branch="claude/buildbox/2026-11-05-x", dirty=1, ahead=0, behind=0)
    return lambda alias, hints, *a: ({h: [row] for h in hints}, [], list(problems), True)
open_fence = m.Fence({"repos": {}, "scopes": {}}, None, "buildbox")
repos = [pathlib.Path(sys.argv[3])]

# (a) no laptop key: no host called `laptop`, no stand-in, G2/G3 inputs read
key = cfg / "regatta/laptop"
saved = key.read_text()
key.unlink()
try:
    os.environ.pop("REGATTA_LAPTOP", None)
    assert m.configured_laptop() == "", m.configured_laptop()
    nv = []
    with patch.object(m, "probe_host", local_probe()), patch.object(m, "peer_ssh_targets", lambda *a: {}):
        c4, c13, _, logs_ok = m.collect_worktrees_and_logs(repos, open_fence, "buildbox", 0, 0, 0, {}, counts(), nv)
    assert "laptop" not in c4 and logs_ok and c13["total"] == 1 and not nv, (c4, c13, logs_ok, nv)
finally:
    key.write_text(saved)
assert m.configured_laptop() == "laptop"

# (b) a finish pinned to a confidential yard with no row in the hosts ref: counted, never named
conf_reg = {"repos": {"example/repo": {}, "sec/secret-vault": {}},
            "scopes": {"secscope": {"repos": ["sec/*"], "confidential": True, "yard": "sec-yard"}}}
fence = m.Fence(conf_reg, None, "buildbox")
cc = counts()
entry = dict(repo=str(repos[0]), branch="claude/buildbox/2026-11-05-pin", kind="finish", state="queued",
             host="sec-yard", pin_kind="held", queued_at="2026-11-05T10:00:00Z", qid="fleet:9")
c5 = m.collect_queue([entry], None, repos, fence, [], {}, 1793875800, cc)
assert not c5["pinned_finishes_no_room"] and c5["pinned_to_fenced"] == 1, c5
assert "sec-yard" in cc["hosts"], cc

# (c) the fleet ref does not read: no ssh peer probed, none named, their counts unknown
called = []
def probe(alias, hints, *a):
    called.append(alias)
    return local_probe()(alias, hints, *a)
nv = []
with patch.object(m, "probe_host", probe), patch.object(m, "peer_ssh_targets", lambda *a: {"nodex": "nodex-ssh"}), \
        patch.object(m.message_peers, "rows", lambda core: None):
    c4, c13, _, logs_ok = m.collect_worktrees_and_logs(repos, open_fence, "buildbox", 0, 0, 0, {}, counts(), nv)
assert called == [None], called
assert "nodex" not in c4 and not any("nodex" in s for s in nv) and c13["total"] is None and not logs_ok, (c4, nv)
assert any("1 ssh peer(s) unread" in s for s in nv), nv

# (d) a restack-log failure leaves the worktree counts read
nv = []
with patch.object(m, "probe_host", local_probe(["logs: restack logs incomplete (failed read)"])), \
        patch.object(m, "peer_ssh_targets", lambda *a: {}):
    c4, c13, _, _ = m.collect_worktrees_and_logs(repos, open_fence, "buildbox", 0, 0, 0, {}, counts(), nv)
assert c4["buildbox"]["complete"] and c13["hosts"]["buildbox"]["count"] == 1, (c4, c13)

# (d2) the local probe's first call fails: the host is unknown, never a clean zero
nv = []
with patch.object(m, "probe_host", lambda *a: ({}, None, ["logs: timed out after 240 s"], False)), \
        patch.object(m, "peer_ssh_targets", lambda *a: {}):
    c4, c13, _, logs_ok = m.collect_worktrees_and_logs(repos, open_fence, "buildbox", 0, 0, 0, {}, counts(), nv)
assert c4["buildbox"]["complete"] is False and c4["buildbox"]["total"] is None and c13["total"] is None, (c4, c13)

# (d3) the fleet ref does not read: the laptop's stand-in says why, and it is no unread ssh peer
nv = []
with patch.object(m, "probe_host", local_probe()), \
        patch.object(m, "peer_ssh_targets", lambda *a: {"laptop": "laptop-ssh", "nodex": "nodex-ssh"}), \
        patch.object(m.message_peers, "rows", lambda core: None), \
        patch.object(m, "cached_state", lambda: ({}, {"ref": {"unreadable": "torn"}, "hosts": {}})), \
        patch.object(m, "laptop_github_standin", lambda *a: m.summarize_host_wts([], source="github-standin")):
    c4, c13, _, _ = m.collect_worktrees_and_logs(repos, open_fence, "buildbox", 0, 0, 0, {}, counts(), nv)
assert sorted(c4) == ["buildbox", "laptop"] and c13["unread_peers"] == 1 and c13["total"] is None, (c4, c13)
assert any("1 ssh peer(s) unread" in s for s in nv) and any("laptop not verified: the fleet ref did not read" in s for s in nv), nv

# (d3b) two laptops, each by its own report: one fresh, one with none
rep = {"v": 1, "host": "travelbook", "at": 1793875000, "repos": {}, "absent": [m.common.repo_key(str(r)) for r in repos], "kept_back": {"confidential": None, "guarded": 0},
       "restack_at": None, "logs_unread": False}
nv = []
with patch.object(m, "probe_host", local_probe()), patch.object(m, "peer_ssh_targets", lambda *a: {"travelbook": "t-ssh"}), \
        patch.object(m, "configured_laptops", lambda: ["laptop", "travelbook"]), \
        patch.object(m, "cached_state", lambda: ({}, {"ref": {"unreadable": None}, "unpushed": {"travelbook": rep}})):
    c4, _, _, logs_ok = m.collect_worktrees_and_logs(repos, open_fence, "buildbox", 0, 0, 1793875800, {}, counts(), nv)
assert c4["travelbook"]["source"] == "laptop-report" and c4["laptop"]["source"] == "github-standin", c4
assert not logs_ok and len(nv) == 1 and nv[0].startswith("laptop not verified"), nv

# (d3c) what an older report still proves, and what it does not
R, now = str(repos[0]), 1793875800
key = m.common.repo_key(R)
def lap(rows=(), since=now - 86400, pr=(), part=None, **kw):
    d = {"v": 1, "host": "travelbook", "at": now - 40 * 3600, "kept_back": {"confidential": 0, "guarded": 0}, "restack_at": None,
         "logs_unread": False, "repos": {key: part or {"rows": list(rows), "clean": []}}}
    d.update(kw)
    assert m.laptop_report.fault(d, "travelbook", now) is None, d
    nv = []
    with patch.object(m, "probe_host", local_probe()), patch.object(m, "peer_ssh_targets", lambda *a: {}), \
            patch.object(m, "configured_laptops", lambda: ["travelbook"]), \
            patch.object(m, "cached_state", lambda: ({}, {"ref": {"unreadable": None}, "unpushed": {"travelbook": d}})):
        c4, _, _, logs_ok = m.collect_worktrees_and_logs(repos, open_fence, "buildbox", since, now, now, {R: list(pr)}, counts(), nv)
    return c4["travelbook"], logs_ok, nv
def probed(**kw):
    return dict(dict(branch="claude/travelbook/2026-11-05-y", kind="dispatched", ahead=1, behind=0, dirty=0, origin_gone=True,
                     had_upstream=False, lock2h=False, live=False), **kw)
c = m.laptop_report.compact
assert [a["branch"] for a in lap([c(probed())])[0]["ask_push"]] == ["claude/travelbook/2026-11-05-y"]
assert not lap([c(probed(live=True))])[0]["ask_push"], "somebody was in it: no push to ask for"
pushed = m.git_out(R, "for-each-ref", "--count=1", "--format=%(refname:lstrip=3)", "refs/remotes/origin/claude/")
assert pushed and not lap([c(probed(branch=pushed))])[0]["ask_push"], "origin holds it by now"
assert [x["branch"] for x in lap([c(probed(branch=pushed, ahead=2, origin_gone=False))])[0]["ask_push"]] == [pushed], \
    "pushed once, then two commits more: origin's older tip is no reason to drop the ask"
v = lap([c(probed(ahead=0, origin_gone=False, lock2h=True)), c(probed(branch="claude/x/2026-11-05-z", ahead=0, origin_gone=False, live=True))])[0]
assert v["locked"] == 1 and len(v["busy_branches"]) == 2, v   # clean and pushed, and still in use
assert c(probed(ahead=0, origin_gone=False)) is None
# a restack result: in the window, or in the two days before it, is said and never holds the mark
for at, said in ((now - 45 * 3600, True), (now - 80 * 3600, False), (None, False)):
    v, logs_ok, nv = lap(restack_at=at, since=now - 86400)
    assert logs_ok and bool(v.get("restack_unread")) == said == any("restack results are not in" in x for x in nv), (at, v, nv)
    assert said != any("a restack result since" in x for x in nv), nv
# a repo it did not name (guarded) or could not read: GitHub's stand-in for that repo, no pass-wide stop
pr = [{"headRefName": "claude/travelbook/2026-11-05-seed"}]
for kw in ({"repos": {}, "absent": [key]}, {"part": {"rows": [], "clean": [], "unread": True}}):
    v = lap(pr=pr, **kw)[0]
    assert "claude/travelbook/2026-11-05-seed" in [b["branch"] for b in v["worktree_branches"]], v
    assert m.busy_refusal("claude/buildbox/2026-11-05-q", R, repos, {"buildbox": {"complete": True}, "travelbook": v}, "buildbox") is None, v
    assert v["complete"] == ("repos" in kw), v
# one it names nowhere was not seen, and is never clean; a guarded one is counted apart
v, _, nv = lap(repos={})
assert not v["complete"] and v["unpushed"] is None and any("does not name it" in x for x in nv), (v, nv)
for guard, whole in ((lambda: lambda r: False, True), (lambda: None, False)):
    with patch.object(m, "guard_test", guard):
        assert lap(repos={}, kept_back={"confidential": 0, "guarded": 3})[0]["complete"] == whole
assert m.laptop_report.fault({"v": 1, "host": "h", "at": 1, "repos": {}, "absent": "x", "kept_back": {}, "logs_unread": False}, "h", 1)
# an open push ask stays while the report still names the branch as unpushed: in use then, or with no worktree now
B = "claude/travelbook/2026-11-05-y"
def closes(v, merged):
    rep_ = {"github": {}, "classes": {"C4": {"hosts": {"travelbook": v}}, "C6": {}}}
    with patch.object(m, "run_gh_json", lambda a, **k: (merged, None)), patch.object(m.common, "repo_slug", lambda u: "o/r"):
        return m.closable_fn(rep_, {"C4"}, [R], {})("C4 %s %s" % (m.repo_label(R), B))
gone_pr = [{"number": 9, "headRefName": B, "mergedAt": "2026-11-05T09:00:00Z"}]
old_pr = [{"number": 8, "headRefName": B, "mergedAt": "2026-10-01T09:00:00Z"}]
for row in (c(probed(live=True)), c(probed(owner_lock=True, lock2h=True)), {"branch": B, "ahead": 2, "gone": True}):
    v = lap([row])[0]
    assert v["complete"] and not v["ask_push"], v
    assert not closes(v, []) and not closes(v, None) and not closes(v, old_pr) and closes(v, gone_pr), row
held = lap([{"branch": B, "ahead": 2}])[0]   # no worktree, and origin holds an older tip
with patch.object(m, "origin_holds", lambda b: True):
    assert not closes(held, gone_pr), "origin's older tip settles nothing"
assert closes(held, gone_pr) and not closes(held, []), "pushed, landed and pruned since"
assert not lap([{"branch": B, "ahead": 2, "gone": True, "upstream": True}])[0]["unsettled"], "pushed once and gone: C10's"
assert [a["branch"] for a in lap([c(probed(lock2h=True, ahead=4))])[0]["ask_push"]] == [B], "git's own lock is nobody in it"
with patch.object(m, "origin_holds", lambda b: True):
    assert not closes(lap([c(probed(live=True, ahead=2, origin_gone=False))])[0], gone_pr), "origin holds an older tip: still unpushed"
assert closes(lap([])[0], []), "the report names it no more"
# pushed, landed and pruned after the report: no ask; GitHub silent: said, and not asked, and its open ask stays
for merged, asked, said, was_gone in (([], 1, 0, True), (gone_pr, 0, 0, True), (None, 0, 1, True), (old_pr, 0, 1, True), (gone_pr, 0, 0, False)):
    v, nv = lap([c(probed(origin_gone=was_gone))])[0], []
    with patch.object(m, "run_gh_json", lambda a, **k: (merged, None)), patch.object(m.common, "repo_slug", lambda u: "o/r"):
        m.drop_landed_asks({"travelbook": v}, nv)
    assert (len(v["ask_push"]), len(nv)) == (asked, said), (merged, v, nv)
    assert not said or not closes(v, merged), v
# the digest names live work first and counts the copies a tool set aside
v = {"loose_branches": [{"branch": b} for b in ("claude/x/2026-11-05-a-raw", "old/claude/x/2026-11-04-b", "claude/x/2026-11-03-c")]}
assert m.laptop_lines({"lap": v}) == ["- lap: 1 branch(es) with no worktree hold commits origin lacks: `claude/x/2026-11-03-c`; 2 backup copies beside"], m.laptop_lines({"lap": v})
seen_ = []
for secs in (1500, 240):
    with patch.object(m, "probe_budget", lambda: secs), patch.object(m.subprocess, "run", lambda cmd, **k: seen_.append(cmd[8]) or SimpleNamespace(returncode=0, stdout="{}", stderr="")):
        m.run_probe(None, [], 0, 0, 0, True, False)
assert seen_ == ["1380.0", "220"] or seen_ == ["1380.0", "220.0"], seen_
# past its deadline the probe makes no git call for a repo it has not reached, and says so
d_, err = None, None
with patch.object(m, "probe_budget", lambda: 0.002), \
        patch.object(m.subprocess, "run", lambda cmd, _r=subprocess.run, **k: _r(cmd, **dict(k, timeout=60))):
    d_, err = m.run_probe(None, [R], now, 0, now, True, False)
assert err is None and d_["partial"] == [R] and not d_["repos"][R], (d_, err)
assert "time.time() > stop_at" not in m.REMOTE_PROBE_SH and "time.monotonic() + float" in m.REMOTE_PROBE_SH
with patch.dict(os.environ, {"DAY_REPORT_TZ": "Nowhere/None"}):
    assert m.pacific(0) == "1970-01-01 00:00 UTC", m.pacific(0)

# (d4) a dispatched laptop branch origin rewrote (ahead and behind) is stale, never a push ask
row = dict(branch="claude/laptop/2026-11-05-cur", kind="dispatched", ahead=2, behind=3, had_upstream=False)
s4 = m.summarize_host_wts([row], is_laptop=True)
assert s4["stale"] == 1 and not s4["ask_push"], s4
assert m.summarize_host_wts([dict(row, behind=0)], is_laptop=True)["ask_push"], "unpushed still asks push"

# (d5) a retired host: an open one keeps its pin's unpin ask and is no confidential host; a marked one is fenced
st = m.cached_state()[1]
saved_rows, saved_ret = st.get("retired_rows"), st.get("retired")
st["retired_rows"] = {"oldbox": {"host": "oldbox"}, "markbox": {"host": "markbox", "scope": m.common.scope_marker("secscope")}}
ret = saved_ret if saved_ret is not None else {}
if isinstance(ret, dict):
    st["retired"] = dict(ret, oldbox=None, markbox=None)
else:
    st["retired"] = set(ret) | {"oldbox", "markbox"}
try:
    f2 = m.Fence(conf_reg, None, "buildbox")
    assert f2.retired_open == {"oldbox"}, f2.retired_open
    assert not f2.host_is_confidential_skip("oldbox") and f2.host_is_confidential_skip("markbox")
    for host, named in (("oldbox", True), ("markbox", False)):
        cc = counts()
        c5 = m.collect_queue([dict(entry, host=host)], None, repos, f2, [], {}, 1793875800, cc)
        assert bool(c5["pinned_finishes_no_room"]) == named and c5["pinned_to_fenced"] == (0 if named else 1), (host, c5)
        assert (host in cc["hosts"]) == (not named), (host, cc)
finally:
    st["retired_rows"], st["retired"] = saved_rows, saved_ret

# (e) a scope name with a space: its own store, named as dispatch-queue names it, is its own
assert m.local_store_name("acme corp") == "acme_corp"
own = SimpleNamespace(scope_arg="acme corp", is_conf_scope=True, conf_scopes={"acme corp", "other"})
text = "local=acme_corp: torn file"
assert m.scrub_queue_text(text, own) == text, m.scrub_queue_text(text, own)
assert m.scrub_queue_text("local=other: torn", own) != "local=other: torn"
print("ok")
PY
check "$(TIDY_HOST=buildbox python3 -B "$T/landing.py" "$T/tree/modules/wharf-runs/libexec/tidy" "$T/cfg" "$REPO" 2>&1)" "ok" "the landing review's fixes, both rounds"

echo "== 11. The re-landing review's fixes: a retired yard, a stall with no tip, unread PR lists, unread restack logs, a session in a subfolder"
cat > "$T/relanding.py" <<'PY'
import contextlib, importlib.machinery, importlib.util, io, json, os, pathlib, subprocess, sys, time
from unittest.mock import patch
loader = importlib.machinery.SourceFileLoader("tidy_relanding", sys.argv[1])
spec = importlib.util.spec_from_loader(loader.name, loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)
repo, T = pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3])
def counts():
    return {"queue_entries": 0, "hosts": set(), "repos": 0}

# (a) a confidential scope's yard, retired with an unmarked row: counted, never named, never a retired open host
conf_reg = {"repos": {"example/repo": {}, "sec/secret-vault": {}},
            "scopes": {"secscope": {"repos": ["sec/*"], "confidential": True, "yard": "sec-yard"}}}
entry = dict(repo=str(repo), branch="claude/buildbox/2026-11-05-pin", kind="finish", state="queued",
             host="sec-yard", pin_kind="held", queued_at="2026-11-05T10:00:00Z", qid="fleet:9")
st = m.cached_state()[1]
saved_rows, saved_ret = st.get("retired_rows"), st.get("retired")
st["retired_rows"] = {"sec-yard": {"host": "sec-yard"}}
ret = saved_ret if saved_ret is not None else {}
st["retired"] = dict(ret, **{"sec-yard": None}) if isinstance(ret, dict) else set(ret) | {"sec-yard"}
try:
    f2 = m.Fence(conf_reg, None, "buildbox")
    cc = counts()
    c5 = m.collect_queue([entry], None, [repo], f2, [], {}, 1793875800, cc)
    assert "sec-yard" not in f2.retired_open, f2.retired_open
    assert not c5["pinned_finishes_no_room"] and c5["pinned_to_fenced"] == 1 and "sec-yard" in cc["hosts"], (c5, cc)
finally:
    st["retired_rows"], st["retired"] = saved_rows, saved_ret

# (b) a stall whose branch no ref here holds: a merged PR of that name proves nothing; a full merged list is unjudged
br = "claude/buildbox/2026-11-01-never-seen-here"
def gh_for(n):
    def gh(args, timeout=25):
        if args[:2] == ["issue", "list"]:
            return [{"number": 7, "title": "stall: " + br, "labels": [{"name": "stall"}], "body": "run " + br}], None
        if args[:2] == ["pr", "list"]:
            rows = [{"number": 5, "headRefName": br, "headRefOid": "a" * 40, "mergedAt": "2026-11-02T00:00:00Z"}]
            return rows + [{"number": 100 + i, "headRefName": "claude/x/2026-11-01-f%d" % i, "headRefOid": "b" * 40}
                           for i in range(n - 1)], None
        return None, "unexpected"
    return gh
open_fence = m.Fence({"repos": {}, "scopes": {}}, None, "buildbox")
for n in (1, 100):
    with patch.object(m, "run_gh_json", gh_for(n)), patch.object(m.common, "repo_slug", lambda u: "example/repo"):
        c9 = m.collect_logbook([repo], open_fence, "run", "")
    assert not c9["landed_stalls"], (n, c9["landed_stalls"])
    assert bool(c9.get("errors")) == (n == 100), (n, c9.get("errors"))

# (c) open PRs not read (GitHub skipped, or the list failed): C12's counts are unknown, C10 says so
prs = {str(repo): [{"headRefName": "claude/laptop/2026-11-05-agy-road"}]}
_, a = m.collect_c10_c12([repo], {}, None, "buildbox", prs)
assert a["count"] is not None and a["built_elsewhere_count"] is not None and not a["prs_unread"], a
c10, b = m.collect_c10_c12([repo], {}, None, "buildbox", {})
assert b["count"] is None and b["built_elsewhere_count"] is None and b["prs_unread"] == [str(repo)], b
assert all(x["reason"].endswith("open PRs not read") for x in c10["items"] if x["reason"] != "origin gone"), c10

# (d) restack logs not all read: C2's unconfirmed PRs say so, and C7's cell reads unknown
c2 = {"items": [dict(repo=str(repo), number=4, branch="claude/x/2026-11-05-d", queue_hold=None, ask="finish")]}
c7 = {"latest_by_pr": {}}
m.narrow_code_conflicts(c2, c7, [repo], False)
assert c2["restack_items"][0]["reason"] == "restack logs incomplete; conflict unjudged" and not c2["logs_complete"], c2
assert c7["logs_complete"] is False, c7
output = io.StringIO()
with patch.object(m, "collect_worktrees_and_logs", return_value=({}, {"hosts": {}, "total": 0}, [], False)), \
        contextlib.redirect_stdout(output):
    m.main(["--repo", str(repo), "--all"])
md = output.getvalue()
assert "| C7 sweep restack refusals in window | unknown (restack logs incomplete" in md, md
assert "G2=None" not in md and "G2=unknown" in md, md

# (e) a live session whose cwd is a subfolder of a worktree: that worktree has a live session
wt = T / "wts" / "relanding-sub"
subprocess.run(["git", "-C", str(repo), "worktree", "add", "-q", "-b", "claude/buildbox/2026-11-05-relsub", str(wt), "main"], check=True)
(wt / "sub").mkdir()
(wt / "sub" / "edit.txt").write_text("x\n")
sdir = pathlib.Path(os.environ["CLAUDE_CONFIG_DIR"]) / "sessions"
sdir.mkdir(parents=True, exist_ok=True)
rec = sdir / ("%d.json" % os.getpid())
now = time.time()
try:
    for cwd in (wt / "sub", wt):
        rec.write_text(json.dumps({"pid": os.getpid(), "sessionId": "relanding", "cwd": str(cwd)}))
        rows, _, _, _ = m.probe_host(None, [str(repo)], now, 0, now, False)
        mine = [r for r in rows.get(str(repo)) or [] if r["branch"].endswith("relsub")]
        assert mine and mine[0]["dirty"] == 1 and mine[0]["live"], (cwd, mine)
    rec.unlink()
    rows, _, _, _ = m.probe_host(None, [str(repo)], now, 0, now, False)
    mine = [r for r in rows.get(str(repo)) or [] if r["branch"].endswith("relsub")]
    assert mine and not mine[0]["live"], mine
finally:
    if rec.exists():
        rec.unlink()
    subprocess.run(["git", "-C", str(repo), "worktree", "remove", "--force", str(wt)], capture_output=True)
print("ok")
PY
check "$(TIDY_HOST=buildbox python3 -B "$T/relanding.py" "$T/tree/modules/wharf-runs/libexec/tidy" "$REPO" "$T" 2>&1)" "ok" "the re-landing review's fixes"

echo "== 12. The re-landing review's second round: shared scope queues, never-pushed and nested worktrees, per-branch merged PRs, partial reads"
cat > "$T/relanding2.py" <<'PY'
import contextlib, importlib.machinery, importlib.util, io, json, os, pathlib, subprocess, sys, time
from unittest.mock import patch
loader = importlib.machinery.SourceFileLoader("tidy_relanding2", sys.argv[1])
spec = importlib.util.spec_from_loader(loader.name, loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)
repo, T = pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3])
def counts():
    return {"queue_entries": 0, "hosts": set(), "repos": 0}
conf_reg = {"repos": {"example/repo": {}, "sec/secret-vault": {}},
            "scopes": {"secscope": {"repos": ["sec/*"], "confidential": True, "yard": "sec-yard"}}}

# (a) a shared scope queue's entries and unread stores are confidential in an open pass, the scope's own in its pass
own = m.own_scope_store("secscope")
assert own == "scope=" + m.common.scope_marker("secscope")[len(m.common.SCOPE_MARK):], own
e = dict(repo=str(repo), branch="claude/buildbox/2026-11-05-sc", kind="build", state="queued",
         queued_at="2026-11-05T10:00:00Z", qid=own + ":k1")
fence = m.Fence(conf_reg, None, "buildbox")
cc = counts()
c5 = m.collect_queue([e], None, [repo], fence, [], {}, 1793875800, cc, q_bad=[{"store": own, "why": "x"}], not_verified=[])
assert c5["queued_count"] == 0 and cc["queue_entries"] == 2 and not c5["unreadable"] and c5["holds_all"], (c5, cc)
# queue_holds judges a shared store by main's one registry read, never a second
m.set_registry(conf_reg)
with patch.object(m.common, "read_registry", side_effect=AssertionError("a second registry read")):
    m.CensusHolds._store_holds(str(repo), "claude/buildbox/2026-11-05-sc", [{"store": own}])

# (b) a branch never pushed (no upstream of its own) is unpushed, never origin gone; a pushed-then-deleted one is
row = dict(branch="claude/buildbox/2026-11-19-new", ahead=2, behind=0, origin_gone=True, had_upstream=False)
s1 = m.summarize_host_wts([row])
assert s1["origin_gone"] == 0 and s1["unpushed"] == 1 and not s1["origin_gone_branches"], s1
s2 = m.summarize_host_wts([dict(row, had_upstream=True)])
assert s2["origin_gone"] == 1 and s2["unpushed"] == 0, s2

# (c) a session in a nested worktree is that worktree's, not its parent checkout's; a branch from origin/main has no upstream
par, child = T / "wts" / "rel2-parent", T / "wts" / "rel2-parent" / ".claude" / "worktrees" / "child"
subprocess.run(["git", "-C", str(repo), "worktree", "add", "-q", "-b", "claude/buildbox/2026-11-05-rel2par", str(par), "main"], check=True)
subprocess.run(["git", "-C", str(repo), "worktree", "add", "-q", "-b", "claude/buildbox/2026-11-05-rel2kid", str(child), "main"], check=True)
(par / "dirty.txt").write_text("x\n")
subprocess.run(["git", "-C", str(repo), "config", "branch.claude/buildbox/2026-11-05-rel2par.merge", "refs/heads/main"], check=True)
sdir = pathlib.Path(os.environ["CLAUDE_CONFIG_DIR"]) / "sessions"
sdir.mkdir(parents=True, exist_ok=True)
rec = sdir / ("%d.json" % os.getpid())
now = time.time()
try:
    rec.write_text(json.dumps({"pid": os.getpid(), "sessionId": "rel2", "cwd": str(child / "sub")}))
    rows, _, _, _ = m.probe_host(None, [str(repo)], now, 0, now, False)
    by = {r["branch"].rsplit("-", 1)[-1]: r for r in rows.get(str(repo)) or []}
    assert by["rel2kid"]["live"] and not by["rel2par"]["live"], by
    assert by["rel2par"]["dirty"] and not by["rel2par"]["had_upstream"], by["rel2par"]
finally:
    if rec.exists():
        rec.unlink()
    for w in (child, par):
        subprocess.run(["git", "-C", str(repo), "worktree", "remove", "--force", str(w)], capture_output=True)

# (d) C9 asks merged PRs per stall branch; a list that does not read leaves the landed count unknown
br = "claude/buildbox/2026-11-01-c9-per-branch"
asked = []
def gh(fail):
    def run(args, timeout=25):
        if args[:2] == ["issue", "list"]:
            return [{"number": 7, "title": "stall: " + br, "labels": [{"name": "stall"}], "body": "run " + br}], None
        if args[:2] == ["pr", "list"]:
            asked.append(list(args))
            return (None, "denied") if fail else ([], None)
        return None, "unexpected"
    return run
open_fence = m.Fence({"repos": {}, "scopes": {}}, None, "buildbox")
for fail in (False, True):
    with patch.object(m, "run_gh_json", gh(fail)), patch.object(m.common, "repo_slug", lambda u: "example/repo"):
        c9 = m.collect_logbook([repo], open_fence, "run", "")
    assert bool(c9.get("landed_unjudged")) == fail and not c9["landed_stalls"], (fail, c9)
assert asked and all("--head" in a and a[a.index("--head") + 1] == br and "100" not in a for a in asked), asked

# (e) a PR list cut at its limit, or a host whose worktrees did not read: C10 and C12 unknown
prs = {str(repo): [{"headRefName": "claude/laptop/2026-11-05-agy-road"}]}
c10, c12 = m.collect_c10_c12([repo], {}, None, "buildbox", prs, prs_partial=[str(repo)])
assert c12["count"] is None and c12["prs_unread"] == [str(repo)] and c10["count"] is None, (c10, c12)
c10, c12 = m.collect_c10_c12([repo], {}, None, "buildbox", prs, wts_unread=True)
assert c12["count"] is None and c12["built_elsewhere_count"] is None and c10["count"] is None, (c10, c12)
# the laptop's GitHub stand-in is no unread host: main leaves it out of wts_unread
nv = []
standin = {"laptop": m.summarize_host_wts([], source="github-standin")}
with patch.object(m, "collect_worktrees_and_logs", return_value=(standin, {"hosts": {}, "total": 0}, [], True)):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        m.main(["--repo", str(repo), "--all", "--json"])
rep = json.loads(out.getvalue())
assert not rep["classes"]["C12"]["wts_unread"], rep["classes"]["C12"]
assert any("through GitHub" in x for x in rep["not_verified"]), rep["not_verified"]

# a shared scope store never fetched here reads empty, as dispatch-queue reads it, never torn
class NeverFetched:
    name = "scope=0000beef"
    def cached(self):
        return ""
    def read(self, sha, cached=False):
        assert sha == "" and cached
        return {}
    def ob_ops(self):
        return []
saved = m._CACHED_STATE
m._CACHED_STATE = None
real_load = m._load_mod
def load(name, path):
    mod = real_load(name, path)
    if mod is not None and name == "tidy_dispatch_queue":
        mod.scope_stores = lambda reg=None: {"secscope": (NeverFetched(), "")}
    return mod
try:
    with patch.object(m, "_load_mod", load):
        (_, bad, _), _ = m.cached_state()
    assert not any(str(b.get("store")).startswith("scope=") for b in bad), bad
finally:
    m._CACHED_STATE = saved

# (f) a TODO.md that does not read is unknown, never an empty backlog
lone = T / "rel2-todo"
lone.mkdir()
(lone / "TODO.md").symlink_to(lone / "gone.md")
c11 = m.collect_todo([lone])
assert c11["open_count"] is None and c11["errors"], c11

# (g) the queue and the hosts ref unread: the Summary's queue and C6 read unknown; unread hold labels mark C7
saved = m._CACHED_STATE
m._CACHED_STATE = (([], [{"store": "fleet", "why": "no readable cached fleet ref"}], "fleet: no readable cached fleet ref"),
                   {"hosts": {}, "ref": {"unreadable": "no readable cached hosts ref"}, "at": time.time()})
try:
    out = io.StringIO()
    with patch.object(m, "collect_worktrees_and_logs", return_value=({}, {"hosts": {}, "total": 0}, [], True)), \
            contextlib.redirect_stdout(out):
        m.main(["--repo", str(repo), "--all"])
finally:
    m._CACHED_STATE = saved
md = out.getvalue()
assert "Queue: unknown (a queue store did not read)" in md and "| C6 fleet room | unknown (cached hosts ref did not read)" in md, md
out = io.StringIO()
with patch.object(m, "collect_worktrees_and_logs", return_value=({}, {"hosts": {}, "total": 0}, [], True)), \
        contextlib.redirect_stdout(out):
    m.main(["--repo", str(repo), "--all", "--json"])
rep = json.loads(out.getvalue())
gh_read = rep["github"]["status"] == "run" and not rep["github"].get("errors")
assert rep["classes"]["C7"]["holds_unread"] == (not gh_read), rep["github"]
print("ok")
PY
check "$(TIDY_HOST=buildbox python3 -B "$T/relanding2.py" "$T/tree/modules/wharf-runs/libexec/tidy" "$REPO" "$T" 2>&1)" "ok" "the re-landing review's second round"

echo "== 13. S2 --apply: the actions, the guards (the morning's five shapes, launchd never by=override), the cap, the week, the locks"
# helm's tick is C9's road: the tree gains helm. Stand-ins record each start's argv and environment, one line each.
cp -R "$M/../helm" "$T/tree/modules/helm"
cp -R "$M/../keel" "$T/tree/modules/keel"   # S3's asks file asks keel's sheep_gate which repos are guarded
mkdir -p "$T/s2bin" "$T/s2rec" "$T/afstate"
printf '{"by": "suite", "ts": 1}\n' > "$T/afstate/armed"   # the sweep armed here: C8 starts only where it would
: > "$T/s2rec/escalations.jsonl"
for tool in pickup dispatch autofinish-run; do
  cat > "$T/s2bin/$tool" <<EOF
#!/usr/bin/env python3
import json, os, sys
with open("$T/s2rec/$tool.jsonl", "a") as fh:
    fh.write(json.dumps({"argv": sys.argv[1:], "unattended": os.environ.get("REGATTA_UNATTENDED"),
                         "sweep": os.environ.get("AUTOFINISH_SWEEP"), "cwd": os.getcwd()}) + "\n")
import re
if "$tool" == "pickup":
    a = sys.argv[1:]
    if a[:1] != ["seed"] or not re.match(r"^(?!.*-raw$)[a-z0-9][a-z0-9-]{2,39}$", a[1]):
        print("pickup: a seed topic is 3–40 characters", file=sys.stderr); sys.exit(2)
    if "--file" not in a or "Task:" not in open(a[a.index("--file") + 1]).read():
        print("pickup: the brief needs a Task: line", file=sys.stderr); sys.exit(2)
    if os.environ.get("S2_PICKUP_FAIL"):
        print("pickup: refused for the case", file=sys.stderr); sys.exit(3)
    with open("$T/s2rec/brief.txt", "w") as fh:
        fh.write(open(a[a.index("--file") + 1]).read())
    topic = a[1]
    state = "⚠ not pushed — on this machine only" if os.environ.get("S2_PICKUP_UNPUSHED") else "pushed"
    print("seeded claude/buildbox/2026-11-05-%s in repo — docs/handoff/2026-11-05-%s.md, 5 lines; %s" % (topic, topic, state))
if "$tool" == "dispatch":
    a = sys.argv[1:]
    if "--repo" not in a or not os.path.isabs(a[a.index("--repo") + 1]):
        print("dispatch: --repo takes a path", file=sys.stderr); sys.exit(2)
    if os.environ.get("S2_DISPATCH_FAIL"):
        print("dispatch: refused, with no queue home here", file=sys.stderr); sys.exit(2)
if "$tool" == "autofinish-run":
    a = sys.argv[1:]
    if "--by" not in a or a[a.index("--by") + 1] not in ("sweep", "override", "brief", "typed", "yolo", "dnd", "chain", "ship", "handed", "lander", "tidy"):
        print("autofinish-run: --by: invalid choice", file=sys.stderr); sys.exit(2)
sys.exit(0)
EOF
  chmod +x "$T/s2bin/$tool"
done
cat > "$T/s2bin/account" <<EOF
#!/usr/bin/env python3
import json, os, sys
with open("$T/s2rec/account.jsonl", "a") as fh:
    fh.write(json.dumps(sys.argv[1:]) + "\n")
if os.environ.get("S2_WEEK_FULL"):
    print(json.dumps({"skipped": [["acct-a", "week 94% >= 75%"]]})); sys.exit(3)
print(json.dumps({"account": "acct-a", "env": {}})); sys.exit(0)
EOF
chmod +x "$T/s2bin/account"
# ask's issue road (ASK_GH_API, called as `gh api`): each call recorded
cat > "$T/s2bin/ghapi" <<EOF
#!/usr/bin/env python3
import json, sys
body = sys.stdin.read()
with open("$T/s2rec/ghapi.jsonl", "a") as fh:
    fh.write(json.dumps({"argv": sys.argv[1:], "body": body}) + "\n")
print("{}")
EOF
chmod +x "$T/s2bin/ghapi"
# origin fetches and pushes from here on (the census never fetches): a path that still reads as example/repo's slug
mkdir -p "$T/mirror/github.com/example"
ln -s "$T/bare/repo.git" "$T/mirror/github.com/example/repo.git"
git -C "$REPO" config remote.origin.url "$T/mirror/github.com/example/repo.git"
# main gains what --apply reads on origin's main: an automerge.yml that reads lander-hold, and a records mode
git -C "$REPO" checkout -q main
mkdir -p "$REPO/.github/workflows"
cat > "$REPO/.github/workflows/automerge.yml" <<'YML'
env:
  HOLD: ${{ contains(github.event.pull_request.labels.*.name, 'hold') || contains(github.event.pull_request.labels.*.name, 'lander-hold') }}
steps:
  - run: gh api labels | jq -e 'any(.[]?; .name? == "hold" or .name? == "lander-hold")'
YML
printf '{"main": "main", "autofinish": "records", "records": ["docs/"]}\n' > "$REPO/.claude/workflow.json"
git -C "$REPO" add -A .github .claude/workflow.json
git -C "$REPO" commit -q -m "Fixture: automerge reads lander-hold; records mode"
git -C "$REPO" push -q origin main
# gh: the census's stand-in, with #453's head made a real commit on origin, the PR's re-read, labels and a --head list
git -C "$REPO" checkout -q main
BR_RED="claude/buildbox/2026-11-05-genuine-red"
git -C "$REPO" checkout -q -b "$BR_RED"
echo "red" > "$REPO/red.txt"
git -C "$REPO" add red.txt
git -C "$REPO" commit -q -m "Red change"
RED_SHA="$(git -C "$REPO" rev-parse HEAD)"
git -C "$REPO" push -q origin "$BR_RED"
git -C "$REPO" checkout -q main
git -C "$REPO" branch -D "$BR_RED" >/dev/null
printf '%s\n' "$RED_SHA" > "$T/s2rec/red-head"
cat > "$T/s2bin/gh" <<EOF
#!/usr/bin/env python3
import json, os, subprocess, sys
args = sys.argv[1:]
red = open("$T/s2rec/red-head").read().strip()
with open("$T/s2rec/gh.jsonl", "a") as fh:
    fh.write(json.dumps({"argv": args, "unattended": os.environ.get("REGATTA_UNATTENDED")}) + "\n")
def pr453():
    return {"number": 453, "state": "OPEN", "isDraft": False, "headRefName": "$BR_RED",
            "headRefOid": os.environ.get("S2_VIEW_HEAD") or red, "labels": [],
            "autoMergeRequest": {"enabledAt": "2026-11-05T10:00:00Z"}, "mergeStateStatus": "BLOCKED", "mergeable": "MERGEABLE",
            "statusCheckRollup": [{"name": "check", "status": "COMPLETED", "conclusion": "FAILURE", "startedAt": "2026-11-05T10:00:00Z"}]}
if args[:2] == ["pr", "view"] and args[2] == "453":
    print(json.dumps(pr453())); sys.exit(0)
if args[:2] == ["pr", "edit"] or args[:2] == ["label", "create"]:
    sys.exit(1 if os.environ.get("S2_LABEL_FAIL") and args[:2] == ["pr", "edit"] and "--add-label" in args else 0)
if args[:2] == ["pr", "list"] and "--head" in args:
    head = args[args.index("--head") + 1]
    ready = [h for h in (os.environ.get("S2_READY_HEADS") or "").split(",") if h]
    print(json.dumps([{"number": 990, "isDraft": False, "headRefName": head}] if head in ready else [])); sys.exit(0)
r = subprocess.run(["$T/bin/gh"] + args, capture_output=True, text=True)
sys.stdout.write(r.stdout.replace("999922220000", red)); sys.stderr.write(r.stderr)
sys.exit(r.returncode)
EOF
chmod +x "$T/s2bin/gh"

s2_env() {   # the pass's inputs, as a launchd plist would name them; the stand-ins first on PATH
  env PATH="$T/s2bin:$T/bin:$PATH" TIDY_HOST=buildbox TIDY_NOW="2026-11-05T10:50:00Z" TIDY_SSH="$T/bin/tidy-ssh-stub" TIDY_PR="$T/bin/pr-stub" \
    TIDY_LOGS_DIR="$T/logs" TIDY_STATE_DIR="$T/state" TIDY_PICKUP="$T/s2bin/pickup" TIDY_DISPATCH="$T/s2bin/dispatch" \
    TIDY_AUTOFINISH_RUN="$T/s2bin/autofinish-run" TIDY_ACCOUNT="$T/s2bin/account" ASK_GH_API="$T/s2bin/ghapi" \
    AUTOFINISH_STATE_DIR="$T/afstate" STALLS_ESCALATIONS="$T/s2rec/escalations.jsonl" "$@"
}
s2_reset() { rm -f "$T/s2rec"/*.jsonl; : > "$T/s2rec/escalations.jsonl"; }
BR8="claude/buildbox/2026-11-05-tidy-stray-briefs"
s2_clean_c8() {   # an earlier case's cleanup branch and worktree gone, so the next case may make it again
  wt8=$(git -C "$REPO" worktree list --porcelain | sed -n 's/^worktree \(.*tidy-stray-briefs-2026-11-05\)$/\1/p')
  [ -z "$wt8" ] || git -C "$REPO" worktree remove --force "$wt8" >/dev/null 2>&1
  git -C "$REPO" branch -D "$BR8" >/dev/null 2>&1
  git -C "$REPO" push -q origin --delete "$BR8" >/dev/null 2>&1
  true
}

# a typed run stays dry: nothing started, nothing asked of a start's tool
s2_reset
s2_env python3 "$SCRATCH_REGATTA" tidy --json > "$T/s2dry.json" 2>"$T/s2dry.err"
check "$?" "0" "S2: a run without --apply exits 0"
check "$(ls "$T/s2rec" | grep -c -E '^(pickup|dispatch|autofinish-run|ghapi)\.jsonl$')" "0" "S2: a typed run is dry: no seed, dispatch, landing or close"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["apply"])' "$T/s2dry.json")" "None" "S2: the dry report has no apply block"

# the launchd shape: env -i, only what a plist names, no REGATTA_UNATTENDED of its own, from another cwd
s2_reset
s2_clean_c8
(cd "$T/projects" && env -i HOME="$HOME" GIT_CONFIG_GLOBAL="$GIT_CONFIG_GLOBAL" REGATTA_CONFIG="${REGATTA_CONFIG:-}" \
  CLAUDE_REPOS_JSON="$CLAUDE_REPOS_JSON" CLAUDE_CONFIG_DIR="$CLAUDE_CONFIG_DIR" \
  PATH="$T/s2bin:$T/bin:/usr/bin:/bin" T="$T" SCRATCH_REGATTA="$SCRATCH_REGATTA" \
  bash -c "$(declare -f s2_env); s2_env python3 \"\$SCRATCH_REGATTA\" tidy --apply --json") > "$T/s2.json" 2>"$T/s2.err"
check "$?" "0" "S2: --apply under launchd's environment exits 0"
cat > "$T/s2check.py" <<'PY'
import json, os, sys
T, repo, br_red = sys.argv[1:4]
def rec(n):
    p = os.path.join(T, "s2rec", n + ".jsonl")
    return [json.loads(l) for l in open(p)] if os.path.exists(p) else []
rep = json.load(open(os.path.join(T, "s2.json")))["apply"]
out = []
af, pk, dp, gh, api = rec("autofinish-run"), rec("pickup"), rec("dispatch"), rec("gh"), rec("ghapi")
# launchd never puts by=override: the one landing is --by tidy, under REGATTA_UNATTENDED=1
out.append(len(af) == 1 and af[0]["argv"][1:] == ["--rule", "A", "--by", "tidy"] and af[0]["unattended"] == "1"
           and "override" not in json.dumps(af) and [c["sweep"] for c in af + pk + dp] == ["1"] + [None] * len(pk + dp))
# (a) the PR is labelled before the seed; the seed is beside its branch, the dispatch is the seed's, never the PR's branch
order = [" ".join(g["argv"]) for g in gh]
labelled = [i for i, a in enumerate(order) if a.startswith("pr edit 453") and "--add-label lander-hold" in a]
out.append(len(labelled) == 1 and len(pk) == 1 and pk[0]["argv"][1].endswith("genuine-red-fix")
           and pk[0]["argv"][pk[0]["argv"].index("--beside") + 1] == br_red and "--no-start" in pk[0]["argv"])
out.append(len(dp) == 1 and dp[0]["argv"][0] != br_red and dp[0]["argv"][0].endswith("-genuine-red-fix"))
# (b) every repo-taking line carries --repo <this absolute path>; the pass ran from another cwd
out.append(all(c["argv"][c["argv"].index("--repo") + 1] == repo for c in pk + dp))
# never a person's flag, a pin or a priority; every start under REGATTA_UNATTENDED=1
flat = json.dumps([c["argv"] for c in pk + dp + af])
out.append(not any(f in flat for f in ("--merge", "--yolo", "--force", "--priority", "--pin", "--on", "--replace"))
           and all(c["unattended"] == "1" for c in pk + dp + af + gh))
# (e) a re-pinned finish is listed, never cancelled or re-put: no cancel, no queue write anywhere
out.append("--cancel" not in flat and not any("dispatch-queue" in json.dumps(c) for c in gh))
# C9: #71's every branch landed: closed through ask's road, a read (does another writer hold it?), a comment, then the
# close; #72 and #73 never
paths = [a["argv"][3] for a in api]
issue = "/repos/example/logbook/issues/71"
out.append(paths == [issue, issue + "/comments", issue] and api[0]["argv"][2] == "GET" and '"closed"' in api[2]["body"])
out.append([s["class"] for s in rep["started"]] == ["C1", "C8"] and rep["starts"] == 2 and rep["by"] == "tidy"
           and [c["key"] for c in rep["closed"]] == ["logbook#71"])
print(" ".join("ok" if x else "FAIL%d" % i for i, x in enumerate(out)))
PY
check "$(python3 "$T/s2check.py" "$T" "$REPO" "$BR_RED")" "ok ok ok ok ok ok ok ok" "S2: C1 seeds beside and dispatches the seed, C8 lands by --by tidy, C9 closes #71 by the tick's road, every line guarded"
check "$(grep -c -E '[A-Za-z0-9_./-]+\.md\b' "$T/s2rec/brief.txt")" "0" "S2: the fix brief names no .md path, so pickup routes no doc to the seed"
# the next day: the unlanded cleanup branch and its worktree are an earlier pass's, never a second cleanup
s2_reset
s2_env env TIDY_NOW="2026-11-06T10:50:00Z" python3 "$SCRATCH_REGATTA" tidy --apply --max-starts 3 --json > "$T/s2next.json" 2>/dev/null
check "$(python3 -c 'import json,sys; a=json.load(open(sys.argv[1]))["apply"]; print([("an earlier pass" in x["why"], "2026-11-05" in x["why"]) for x in a["skipped"] if x["class"] == "C8"])' "$T/s2next.json")" \
  "[(True, True)]" "S2 (C8): the next day's pass sees the earlier cleanup and makes no second one"
check "$([ -e "$T/s2rec/autofinish-run.jsonl" ] && echo ran || echo none)" "none" "S2 (C8): no second landing starts"
check "$(git -C "$T/bare/repo.git" ls-tree -r --name-only "$BR8" -- docs/handoff/ | grep -c stray-brief)" "0" "S2: C8's branch on origin drops the stray brief"
check "$(git -C "$T/bare/repo.git" log -1 --format=%s "$BR8")" "Records: drop 1 stray handoff brief from main" "S2: C8's commit names what it dropped"
# a landed cleanup: GitHub deleted its head on merge, its worktree stays until the reaper; the next day cleans again
git -C "$REPO" push -q origin --delete "$BR8" >/dev/null 2>&1
s2_reset
s2_env env TIDY_NOW="2026-11-06T10:50:00Z" python3 "$SCRATCH_REGATTA" tidy --apply --max-starts 3 --json > "$T/s2landed.json" 2>/dev/null
check "$(python3 -c 'import json,sys; a=json.load(open(sys.argv[1]))["apply"]; print([s["class"] for s in a["started"] if s["class"] == "C8"], [x["why"] for x in a["skipped"] if x["class"] == "C8"])' "$T/s2landed.json")" \
  "['C8'] []" "S2 (C8): a landed cleanup's kept worktree never holds the next day's cleanup back"
BR8B="claude/buildbox/2026-11-06-tidy-stray-briefs"
wt8b=$(git -C "$REPO" worktree list --porcelain | sed -n 's/^worktree \(.*tidy-stray-briefs-2026-11-06\)$/\1/p')
[ -z "$wt8b" ] || git -C "$REPO" worktree remove --force "$wt8b" >/dev/null 2>&1
git -C "$REPO" branch -D "$BR8B" >/dev/null 2>&1
git -C "$REPO" push -q origin --delete "$BR8B" >/dev/null 2>&1

# --apply's Markdown names what started
s2_reset
s2_clean_c8
out_md=$(s2_env python3 "$SCRATCH_REGATTA" tidy --apply 2>&1)
has "$out_md" "## Started" "S2: the Markdown has a Started section"
has "$out_md" "started C1 repo#453" "S2: the Markdown names C1's start"
has "$out_md" "as \`--by tidy\`" "S2: the window line says the pass's --by"

# the start cap: --max-starts 1 starts C1 only; a live tidy-max-starts of 0 starts nothing; --max-starts never raises it
s2_reset
s2_clean_c8
s2_env python3 "$SCRATCH_REGATTA" tidy --apply --max-starts 1 --json > "$T/s2cap.json" 2>/dev/null
check "$(python3 -c 'import json,sys; a=json.load(open(sys.argv[1]))["apply"]; print(a["starts"], [s["class"] for s in a["started"]], any("start cap" in x["why"] for x in a["skipped"]))' "$T/s2cap.json")" \
  "1 ['C1'] True" "S2: --max-starts 1 starts C1 and skips C8 at the cap"
check "$([ -e "$T/s2rec/autofinish-run.jsonl" ] && echo ran || echo none)" "none" "S2: past the cap no landing starts"
s2_reset
mkdir -p "$T/cfg/live/wharf-runs"
printf '0\n' > "$T/cfg/live/wharf-runs/tidy-max-starts"
s2_env python3 "$SCRATCH_REGATTA" tidy --apply --max-starts 3 --json > "$T/s2cap0.json" 2>/dev/null
check "$(python3 -c 'import json,sys; a=json.load(open(sys.argv[1]))["apply"]; print(a["starts"], a["max_starts"])' "$T/s2cap0.json")" "0 0" "S2: a live tidy-max-starts of 0 starts nothing, and --max-starts 3 never raises it"
check "$(ls "$T/s2rec" | grep -c -E '^(pickup|dispatch|autofinish-run)\.jsonl$')" "0" "S2: at a cap of 0 no tool is asked"
check "$(cd "$M" && s2_env libexec/tidy --limit wharf-runs/tidy-max-starts)" "0" "S2: --limit reads the live layer (the trial read)"
printf 'off\n' > "$T/cfg/live/wharf-runs/tidy-max-starts"
check "$(cd "$M" && s2_env libexec/tidy --limit wharf-runs/tidy-max-starts 2>/dev/null)" "0" "S2: a tidy-max-starts present that does not read is 0, never the default"
printf '25\n' > "$T/cfg/live/wharf-runs/tidy-max-starts"
check "$(cd "$M" && s2_env libexec/tidy --limit wharf-runs/tidy-max-starts 2>/dev/null)" "0" "S2: a tidy-max-starts above its top is 0, never the default"
rm -f "$T/cfg/live/wharf-runs/tidy-max-starts"
check "$(cd "$M" && s2_env libexec/tidy --limit wharf-runs/tidy-max-starts) $(cd "$M" && s2_env libexec/tidy --limit tidy-max-starts)" "4 4" "S2: --limit prints the key's default, by its full or short name"
printf 'lots\n' > "$T/cfg/live/wharf-runs/tidy-max-starts"
out_lim=$(cd "$M" && s2_env libexec/tidy --limit tidy-max-starts 2>&1)
has "$out_lim" "is no whole number" "S2: a value that does not read is said, and 0 read"
rm -f "$T/cfg/live/wharf-runs/tidy-max-starts"
(cd "$M" && s2_env libexec/tidy --limit tidy-todo-starts >/dev/null 2>&1)
check "$?" "2" "S7: tidy's todo-starts key is retired: the pass starts no build of a TODO item"

# the week: no login under lighthouse/week-max, the pass reports only (no start, no label, no close)
s2_reset
s2_clean_c8
S2_WEEK_FULL=1 s2_env python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s2week.json" 2>/dev/null
check "$(python3 -c 'import json,sys; a=json.load(open(sys.argv[1]))["apply"]; print(a["starts"], len(a["closed"]), "week-max" in (a["week"] or ""))' "$T/s2week.json")" "0 0 True" "S2: past lighthouse/week-max the pass reports only"
check "$(cat "$T/s2rec/gh.jsonl" 2>/dev/null | grep -c -E '"(edit|create)"')" "0" "S2: past the week nothing is labelled"
check "$(grep -c -- '--cached' "$T/s2rec/account.jsonl")" "1" "S2: the week is read once a pass, from cached readings"

# (a) a write onto a branch that heads an open ready PR is refused: C8's branch, C1's seed
s2_reset
s2_clean_c8
S2_READY_HEADS="$BR8,claude/buildbox/2026-11-05-genuine-red-fix" s2_env python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s2ready.json" 2>/dev/null
check "$(python3 -c 'import json,sys; a=json.load(open(sys.argv[1]))["apply"]; print(a["starts"], sum("open ready PR #990" in x["why"] for x in a["skipped"]))' "$T/s2ready.json")" "0 2" "S2 (a): no write to, or run onto, a branch with an open ready PR"
check "$(git -C "$T/bare/repo.git" rev-parse -q --verify "refs/heads/$BR8" >/dev/null && echo pushed || echo none)" "none" "S2 (a): the refused cleanup branch was never pushed"

# (c) judged by origin's head and the PR's headRefOid: a head that moved, a local tip not in the head
s2_reset
s2_clean_c8
S2_VIEW_HEAD=0123456789abcdef0123456789abcdef01234567 s2_env python3 "$SCRATCH_REGATTA" tidy --apply --max-starts 1 --json > "$T/s2moved.json" 2>/dev/null
check "$(python3 -c 'import json,sys; a=json.load(open(sys.argv[1]))["apply"]; print([x["why"].split(" (")[0] for x in a["skipped"] if x["class"] == "C1"])' "$T/s2moved.json")" \
  "['its head moved since the census']" "S2 (c): a PR head that moved since the census is skipped"
git -C "$REPO" branch -q "$BR_RED" "$BASE_SHA"
git -C "$REPO" checkout -q "$BR_RED" && echo "local only" > "$REPO/local.txt" && git -C "$REPO" add local.txt && git -C "$REPO" commit -q -m "Local only"
git -C "$REPO" checkout -q main
s2_reset
s2_env python3 "$SCRATCH_REGATTA" tidy --apply --max-starts 1 --json > "$T/s2local.json" 2>/dev/null
check "$(python3 -c 'import json,sys; a=json.load(open(sys.argv[1]))["apply"]; print(any("judged by origin" in x["why"] for x in a["skipped"] if x["class"] == "C1"))' "$T/s2local.json")" \
  "True" "S2 (c): a local tip not in the PR's head is never the seed's base"
check "$([ -e "$T/s2rec/pickup.jsonl" ] && echo seeded || echo none)" "none" "S2 (c): no seed off a stale-looking local ref"
git -C "$REPO" branch -q -D "$BR_RED"

# a label that does not take: nothing seeded; a seed that is not made: the label comes off again
s2_reset
s2_clean_c8
S2_LABEL_FAIL=1 s2_env python3 "$SCRATCH_REGATTA" tidy --apply --max-starts 1 --json > "$T/s2lab.json" 2>/dev/null
check "$([ -e "$T/s2rec/pickup.jsonl" ] && echo seeded || echo none)" "none" "S2: a PR the label did not take is never seeded beside"
s2_reset
S2_PICKUP_FAIL=1 s2_env python3 "$SCRATCH_REGATTA" tidy --apply --max-starts 1 --json > "$T/s2pk.json" 2>/dev/null
check "$(grep -c -- '--remove-label' "$T/s2rec/gh.jsonl") $([ -e "$T/s2rec/dispatch.jsonl" ] && echo dispatched || echo none)" "1 none" "S2: a failed seed gives lander-hold back and dispatches nothing"
s2_reset
s2_clean_c8
S2_DISPATCH_FAIL=1 s2_env python3 "$SCRATCH_REGATTA" tidy --apply --max-starts 1 --json > "$T/s2dfail.json" 2>/dev/null
check "$(grep -c -- '--remove-label' "$T/s2rec/gh.jsonl") $(python3 -c 'import json,sys; a=json.load(open(sys.argv[1]))["apply"]; print(a["starts"], len(a["started"]), any("start cap" in x["why"] for x in a["skipped"] if x["class"] == "C8"))' "$T/s2dfail.json")" \
  "1 1 0 True" "S2: a refused dispatch gives lander-hold back, and the attempt counts against the cap"
s2_reset
S2_PICKUP_UNPUSHED=1 s2_env python3 "$SCRATCH_REGATTA" tidy --apply --max-starts 1 --json > "$T/s2unpushed.json" 2>/dev/null
check "$(grep -c -- '--remove-label' "$T/s2rec/gh.jsonl") $([ -e "$T/s2rec/dispatch.jsonl" ] && echo dispatched || echo none)" "1 none" "S2: a seed not pushed is never dispatched, and the label comes back off"

# an earlier pass's fix seed is open: no label, no second seed (pickup would refuse it every pass)
s2_reset
s2_clean_c8
git -C "$REPO" branch -q "claude/buildbox/2026-11-04-genuine-red-fix" main
s2_env python3 "$SCRATCH_REGATTA" tidy --apply --max-starts 1 --json > "$T/s2earlier.json" 2>/dev/null
check "$(python3 -c 'import json,sys; a=json.load(open(sys.argv[1]))["apply"]; print([x["class"] for x in a["started"]], [("earlier fix seed" in x["why"]) for x in a["skipped"] if x["class"] == "C1"])' "$T/s2earlier.json") $(cat "$T/s2rec/gh.jsonl" 2>/dev/null | grep -c -- '--add-label')" \
  "['C8'] [True] 0" "S2: an earlier fix seed stands: no label and no second seed, no start spent on C1"
git -C "$REPO" branch -q -D "claude/buildbox/2026-11-04-genuine-red-fix"

# a cleanup whose push failed holds the next day's pass back: its branch has no upstream (worktree add --no-track),
# so it reads as never reached origin, never a second cleanup branch beside it
s2_reset
s2_clean_c8
git -C "$REPO" config remote.origin.pushurl "$T/no-such-remote.git"   # fetch still reads origin; the push fails
s2_env python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s2pushfail.json" 2>/dev/null
git -C "$REPO" config --unset remote.origin.pushurl
check "$(python3 -c 'import json,sys; a=json.load(open(sys.argv[1]))["apply"]; print([x["why"].split(" failed")[0] for x in a["refused"] if x["class"] == "C8"])' "$T/s2pushfail.json") [$(git -C "$REPO" config --get "branch.$BR8.remote")]" \
  "['git push'] []" "S2: a C8 push that fails leaves its cleanup branch with no upstream (never origin's main)"
s2_reset
s2_env env TIDY_NOW="2026-11-06T10:50:00Z" python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s2nextday.json" 2>/dev/null
check "$(python3 -c 'import json,sys; a=json.load(open(sys.argv[1]))["apply"]; print([x["class"] for x in a["started"]].count("C8"), any("earlier pass" in x["why"] and "unlanded" in x["why"] for x in a["skipped"] if x["class"] == "C8"))' "$T/s2nextday.json") $(git -C "$REPO" branch --list 'claude/buildbox/2026-11-06-tidy-stray-briefs' | wc -l | tr -d ' ')" \
  "0 True 0" "S2: the next day's pass holds back behind that unpushed cleanup, no second branch"
s2_clean_c8

# the locks: tidy's own (one pass at a time) and autofinish's sweep.lock around each start
s2_reset
s2_clean_c8
mkdir -p "$T/state"
python3 - "$T/state/apply.lock" "$T/s2rec/held" <<'PY' &
import fcntl, os, sys, time
fh = open(sys.argv[1], "a+"); fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
open(sys.argv[2], "w").write("held")
for _ in range(300):
    if not os.path.exists(sys.argv[2]):
        break
    time.sleep(0.1)
PY
lock_pid=$!
for _ in $(seq 1 100); do [ -e "$T/s2rec/held" ] && break; sleep 0.1; done
out_lock=$(s2_env python3 "$SCRATCH_REGATTA" tidy --apply 2>&1)
check "$?" "3" "S2: a second --apply while one holds tidy's lock exits 3"
has "$out_lock" "one pass at a time" "S2: the lock refusal says why"
rm -f "$T/s2rec/held"; wait "$lock_pid" 2>/dev/null
printf 'x\n' > "$T/state-file"
out_sd=$(s2_env env TIDY_STATE_DIR="$T/state-file/sub" python3 "$SCRATCH_REGATTA" tidy --apply 2>&1)
check "$?" "3" "S2: a state folder that does not open stops the pass (exit 3)"
has "$out_sd" "does not open" "S2: …and says so, never another pass"
mkdir -p "$T/afstate/sweep.lock" && printf '424242\n' > "$T/afstate/sweep.lock/pid"
s2_reset
s2_env python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s2sweep.json" 2>/dev/null
check "$(python3 -c 'import json,sys; a=json.load(open(sys.argv[1]))["apply"]; print(a["starts"], sum("sweep.lock" in x["why"] for x in a["skipped"]))' "$T/s2sweep.json")" "0 2" "S2: while the sweep holds sweep.lock no start happens"
check "$(cat "$T/afstate/sweep.lock/pid")" "424242" "S2: another holder's sweep.lock is left as it was"
rm -rf "$T/afstate/sweep.lock"
s2_reset
s2_clean_c8
s2_env python3 "$SCRATCH_REGATTA" tidy --apply --max-starts 1 --json > /dev/null 2>&1
check "$([ -e "$T/afstate/sweep.lock" ] && echo left || echo gone)" "gone" "S2: a pass gives its sweep.lock back"

# not the weekly host: no GitHub-side action
s2_reset
s2_clean_c8
s2_env env TIDY_HOST=node-a-agent python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s2node.json" 2>/dev/null
check "$(python3 -c 'import json,sys; a=json.load(open(sys.argv[1]))["apply"]; print(a["starts"], any("weekly host" in x["why"] for x in a["skipped"]))' "$T/s2node.json")" "0 True" "S2: off the weekly host the GitHub-side actions wait for it"

# the guards as functions: argv refusals, (d) a busy branch, C9's never-labels, the ready-PR read failing closed
cat > "$T/s2unit.py" <<'PY'
import importlib.machinery, importlib.util, json, os, sys
from unittest.mock import patch
ld = importlib.machinery.SourceFileLoader("tidy_s2", sys.argv[1])
spec = importlib.util.spec_from_loader(ld.name, ld); m = importlib.util.module_from_spec(spec); ld.exec_module(m)
repo = sys.argv[2]
ok = []
R = m.argv_refusal
# (b) a repo-taking line with no --repo, a relative one, or two
ok.append(bool(R("dispatch", ["d", "claude/x/2026-11-05-a"]) and R("dispatch", ["d", "b", "--repo", "rel/path"])
               and R("pickup", ["p", "seed", "t", "--repo", repo, "--repo", repo])) and R("dispatch", ["d", "b", "--repo", repo]) is None)
# never a person's word, a pin or a priority (the morning's (e): no --pin, --on)
ok.append(all(R("dispatch", ["d", "b", "--repo", repo, f]) for f in ("--merge", "--yolo", "--force", "--priority=high", "--pin", "--on", "--replace")))
# launchd never puts by=override: an autofinish-run with no --by (its default is override), another --by, or two
ok.append(bool(R("autofinish-run", ["a", repo]) and R("autofinish-run", ["a", repo, "--by", "override"])
               and R("autofinish-run", ["a", repo, "--by", "tidy", "--by", "override"]) and R("autofinish-run", ["a", repo, "--by=tidy"]))
          and R("autofinish-run", ["a", repo, "--rule", "A", "--by", "tidy"]) is None)
# a refused argv runs nothing
ap = m.Apply("buildbox", 4, week_refusal_fn=lambda r: None)
rc, _, err = ap.run("dispatch", [sys.executable, "b"])
ok.append(rc == 2 and "refused its own command" in err and ap.calls == [])
# every command's environment: REGATTA_UNATTENDED=1, no session or DISPATCH_* of a caller
with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "s1", "DISPATCH_LABEL": "x", "REGATTA_UNATTENDED": ""}):
    e = m.apply_env()
ok.append(e["REGATTA_UNATTENDED"] == "1" and "CLAUDE_CODE_SESSION_ID" not in e and "DISPATCH_LABEL" not in e)
# (d) a branch locked or live on a host is skipped; a branch whose own host did not read is unknown, so skipped
br = "claude/node-a-agent/2026-11-05-x"
hosts = {"node-a-agent": {"complete": True, "busy_branches": [{"repo": repo, "branch": br}]}}
ok.append(bool(m.busy_refusal(br, repo, [m.Path(repo)], hosts)))
ok.append(bool(m.busy_refusal(br, repo, [m.Path(repo)], {"node-a-agent": {"complete": False, "source": "ssh"}})))
ok.append(m.busy_refusal(br, repo, [m.Path(repo)], {"node-a-agent": {"complete": True, "busy_branches": []}}) is None)
# a host never read at all (the fleet ref unread, no ssh road) is unknown too; this host's own branch is read here
ok.append(bool(m.busy_refusal(br, repo, [m.Path(repo)], {"buildbox": {"complete": True}}, "buildbox"))
          and m.busy_refusal("claude/buildbox/2026-11-05-x", repo, [m.Path(repo)], {}, "buildbox") is None)
# a fix topic fits pickup's 3-40 characters, a 38-character topic included
long_t = "a-long-topic-name-of-thirty-eight-ch12"
ft = m.fit_fix_topic(long_t)
ok.append(len(long_t) == 38 and ft is not None and len(ft) <= 40 and ft.endswith("-fix") and m.FIX_TOPIC_RE.match(ft)
          and m.fit_fix_topic("genuine-red") == "genuine-red-fix" and m.fit_fix_topic("--") is None)
# the summary carries the busy rows: a locked one, a live one, never an idle one
s = m.summarize_host_wts([dict(branch="b1", lock2h=True), dict(branch="b2", live=True), dict(branch="b3")])
ok.append([b["branch"] for b in s["busy_branches"]] == ["b1", "b2"])
# the ready-PR read: a ready head refuses, a draft does not, a read that fails refuses
with patch.object(m, "run_gh_json", return_value=([{"number": 5, "isDraft": False, "headRefName": "b"}], None)):
    ok.append(bool(m.ready_pr_refusal(ap, "o/r", "b")))
with patch.object(m, "run_gh_json", return_value=([{"number": 5, "isDraft": True, "headRefName": "b"}], None)):
    ok.append(m.ready_pr_refusal(ap, "o/r", "b") is None)
with patch.object(m, "run_gh_json", return_value=(None, "offline")):
    ok.append("did not read" in (m.ready_pr_refusal(ap, "o/r", "b") or ""))
# C9: a stall also labelled bug, an issue with a branch not landed, the sixth of a pass: never closed
closed = []
import contextlib
appended = []
class Tick:
    _tidy_cap = None
    OPEN_STATES = ("open", "class-changed")
    rows = []
    free = True
    fail = False
    def ask_mod(self):
        return self
    notes_path = ask_mod
    finished = 0
    @property
    def road_state(self):
        return self
    def Notes(self, ask, path):
        return self
    def finish_alone(self, t):
        self.finished += 1
    held = []
    left_open = None
    NO_NOTE = "no note of this host's can go out"
    shared = ()
    def escalation_state(self, n, st, text, held, t, silent=False):
        assert st == "closed" and text.startswith("Cleared by tidy on ")
        closed.append(n)
        self.held.append(held)
        if n in self.shared:
            return False, self.NO_NOTE, False
        if self.left_open:   # another note, or a person's reopen, holds it: said now, or said before
            return True, "left open: another note there", self.left_open == "said"
        return (False, self.fail, self.fail.startswith("the closed:")) if self.fail else (True, None, True)
    def read_escalations(self, rungs=False):
        return self.rows
    def phone_pushes(self, rows, t):
        return 0
    def append_escalation(self, row):
        appended.append(row)
    @contextlib.contextmanager
    def road_lock(self):
        yield self.free
rows = [dict(number=1, branch="b", labels=["stall", "bug"], mentions=1),
        dict(number=2, branch="b", labels=["stall"], mentions=2)] + \
       [dict(number=10 + i, branch="b", labels=["stall"], mentions=1) for i in range(7)]
with patch.object(m, "tick_close_hold", return_value=(Tick(), None)):
    ap = m.Apply("buildbox", 4)
    m.act_c9(ap, {"landed_stalls": rows}, 0)
ok.append(closed == [10, 11, 12, 13, 14] and len(ap.closed) == 5)
# one that other writers hold and no note of this host reaches spends no try of the five (issue-loop S36), a failed one does
tk = Tick()
tk.shared = (10, 11)
closed[:] = []
with patch.object(m, "tick_close_hold", return_value=(tk, None)):
    ap = m.Apply("buildbox", 4)
    m.act_c9(ap, {"landed_stalls": rows}, 0)
ok.append(closed == [10, 11, 12, 13, 14, 15, 16] and len(ap.closed) == 5 and sum(x["why"] == tk.NO_NOTE for x in ap.skipped) == 2)
with patch.object(m, "tick_close_hold", return_value=(Tick(), "quiet hours")):
    closed[:] = []
    m.act_c9(m.Apply("buildbox", 4), {"landed_stalls": rows}, 0)
ok.append(closed == [])
# an issue this host's tick holds open (or follows) is the tick's to close; a tick holding its road closes nothing
tk = Tick()
tk.rows = [{"ekey": "k1", "state": "open", "issue": 10}, {"ekey": "k2", "state": "open", "issue": 20, "also": [11]},
           {"ekey": "k2", "state": "closed", "issue": 20}, {"ekey": "k3", "state": "class-changed", "issue": 30, "was": 12}]
closed[:] = []
with patch.object(m, "tick_close_hold", return_value=(tk, None)):
    ap = m.Apply("buildbox", 4)
    m.act_c9(ap, {"landed_stalls": rows}, 0)
ok.append(closed == [11, 13, 14, 15, 16] and sum("its close is the tick's" in x["why"] for x in ap.skipped) == 2)
tk.free = False
closed[:] = []
with patch.object(m, "tick_close_hold", return_value=(tk, None)):
    ap = m.Apply("buildbox", 4)
    m.act_c9(ap, {"landed_stalls": rows}, 0)
ok.append(closed == [] and all("holds its road" in x["why"] for x in ap.skipped))
# every close writes a row of tidy's own key, commented where the comment went out (the tick's phone_pushes counts
# it), and every try counts: five failing closes a pass, never more
appended[:] = []
tk = Tick(); tk.fail = "the closed: HTTP 500"
closed[:] = []
with patch.object(m, "tick_close_hold", return_value=(tk, None)):
    ap = m.Apply("buildbox", 4)
    m.act_c9(ap, {"landed_stalls": rows}, 0)
ok.append(closed == [10, 11, 12, 13, 14] and len(appended) == 5
          and all(r["ekey"].startswith("tidy:") and r["state"] == "closed" and r.get("commented") is not None for r in appended))
# a comment that failed reached no phone: no push counted, so a cap of 2 still lets the pass's five tries through,
# and no row says it commented; a close that failed after its comment spends the room as the tick counts it
appended[:] = []
tk = Tick(); tk.fail = "the comment: HTTP 500"; tk._tidy_cap = 2
closed[:] = []
with patch.object(m, "tick_close_hold", return_value=(tk, None)):
    m.act_c9(m.Apply("buildbox", 4), {"landed_stalls": rows}, 0)
ok.append(closed == [10, 11, 12, 13, 14] and len(appended) == 5 and all("commented" not in r for r in appended))
tk = Tick(); tk.fail = "the closed: HTTP 500"; tk._tidy_cap = 2
closed[:] = []
with patch.object(m, "tick_close_hold", return_value=(tk, None)):
    m.act_c9(m.Apply("buildbox", 4), {"landed_stalls": rows}, 0)
ok.append(closed == [10, 11])
# S35: the close is the note of the row the issue was filed for, its body's writer; an issue filed before keeps the old
# road; one whose subject line does not read is left alone; one held open is no close, and only a note said now is a push
filed = {"kind": "step", "writer": "helm|other|k"}
s35 = [dict(rows[2], subject=filed), dict(rows[3], subject={"kind": "step"}), dict(rows[4], subject=False)]
tk = Tick(); tk.held = []
closed[:] = []
with patch.object(m, "tick_close_hold", return_value=(tk, None)):
    ap = m.Apply("buildbox", 4)
    m.act_c9(ap, {"landed_stalls": s35}, 0)
ok.append(closed == [10, 11] and tk.held == [filed, None] and any("subject line" in x["why"] for x in ap.skipped))
# …and what an earlier pass's closes still owe is finished with nothing left to close, but never while the road is held
silent_one = [dict(rows[2], silent=True)]
for hold, free, want, landed in ((None, True, 1, []), ("quiet hours", True, 0, []), (None, False, 0, []), ("quiet hours", True, 0, silent_one)):
    tk = Tick(); tk.free = free
    with patch.object(m, "tick_close_hold", return_value=(tk, hold)):
        closed[:] = []; m.act_c9(m.Apply("buildbox", 4), {"landed_stalls": landed}, 0)
    ok.append(tk.finished == want and len(closed) == len(landed))
for left, logged in (("said", 5), ("before", 0)):
    appended[:] = []; closed[:] = []
    tk = Tick(); tk.left_open = left
    with patch.object(m, "tick_close_hold", return_value=(tk, None)):
        ap = m.Apply("buildbox", 4)
        m.act_c9(ap, {"landed_stalls": rows}, 0)
    ok.append(len(closed) == (5 if left == "said" else 7) and ap.closed == [] and len(appended) == logged
              and all(r.get("commented") is not None and "not closed" in r["why"] for r in appended)
              and sum("left open" in x["why"] for x in ap.skipped) == len(closed))
# a cap with no room left under the road lock: nothing closed
tk = Tick(); tk._tidy_cap = 2
tk.phone_pushes = lambda rows, t: 2
closed[:] = []
with patch.object(m, "tick_close_hold", return_value=(tk, None)):
    m.act_c9(m.Apply("buildbox", 4), {"landed_stalls": rows}, 0)
ok.append(closed == [])
# S22: a silent card's close reaches no phone: quiet hours and a spent cap hold the others, and its row counts no push
quiet_rows = [dict(r, silent=r["number"] in (10, 12)) for r in rows]
for hold in ("quiet hours", None, "the notify seam does not read (x)"):
    appended[:] = []; closed[:] = []
    with patch.object(m, "tick_close_hold", return_value=(tk, hold)):
        m.act_c9(m.Apply("buildbox", 4), {"landed_stalls": quiet_rows}, 0)
    ok.append(closed == ([10, 12] if hold in ("quiet hours", None) else []) and all("commented" not in r for r in appended))
with patch.object(m.common, "tool", return_value=os.environ["LH_OPS"]):
    ok.append(m.silent_card("stall on h: x · S1 gone", ["stall"]) and not m.silent_card("stall on h: x · S7 ready")
              and not m.silent_card("new") and not m.silent_card("stall on h: x · S1 gone", ["override"]))
with patch.object(m.common, "tool", return_value=None):
    ok.append(not m.silent_card("stall on h: x · S1 gone"))
# no caller's git repository or login rides into a write or a start
with patch.dict(os.environ, {"GIT_DIR": "/elsewhere", "GIT_INDEX_FILE": "/x", "GIT_CONFIG_GLOBAL": "/g",
                             "CLAUDE_CONFIG_DIR": "/c", "CLAUDE_CODE_OAUTH_TOKEN": "t"}):
    e = m.apply_env()
ok.append("GIT_DIR" not in e and "GIT_INDEX_FILE" not in e and e.get("GIT_CONFIG_GLOBAL") == "/g"
          and "CLAUDE_CONFIG_DIR" not in e and "CLAUDE_CODE_OAUTH_TOKEN" not in e)
# any host whose worktrees did not read leaves every branch unknown, the one the branch names or another
ok.append(bool(m.busy_refusal("claude/buildbox/2026-11-05-x", repo, [m.Path(repo)],
                              {"buildbox": {"complete": True}, "node-b": {"complete": False, "source": "ssh"}}, "buildbox"))
          and bool(m.busy_refusal("claude/buildbox/2026-11-05-x", repo, [m.Path(repo)], {"buildbox": {"complete": True}}, "buildbox", 1))
          and m.busy_refusal("claude/buildbox/2026-11-05-x", repo, [m.Path(repo)],
                             {"buildbox": {"complete": True}, "laptop": {"complete": False, "source": "github-standin"}}, "buildbox") is None
          and "read from GitHub" in (m.busy_refusal("claude/laptop/2026-11-05-x", repo, [m.Path(repo)],
                             {"buildbox": {"complete": True}, "laptop": {"complete": False, "source": "github-standin"}}, "buildbox") or "")
          and "its own report" in (m.busy_refusal("claude/laptop/2026-11-05-x", repo, [m.Path(repo)],
                             {"buildbox": {"complete": True}, "laptop": {"complete": True, "source": "laptop-report", "at": 0}}, "buildbox") or ""))
# a topic with a leading dash or nothing usable: a fix topic or None, never "None" in a command
ok.append(m.fit_fix_topic("-x-y") == "x-y-fix" and m.fit_fix_topic("_") is None)
# C8 lands only where the sweep would: mode off, or records only with a path outside them, starts nothing
class AF:
    TEXT_SUFFIXES = (".md", ".txt")
    LAPTOP = "laptop-x"
    E_LAUNCHES = 5
    def __init__(self, mode, problem=None, here="laptop-x", arm=None, was=None, n=0, on=True):
        self.cfg = (mode, ["docs/"], problem, [])
        self.here, self.arm, self.was, self.n, self.on = here, arm, was, n, on
    def host(self):
        return self.here
    def armed(self):
        return {"by": "t", "ts": 1} if self.on else None
    def first_arm(self):
        return self.arm
    def mode_at_first_arm(self, r, b):
        return self.was
    def launches(self):
        return self.n, self.arm is not None
    def repo_config(self, r, b):
        return self.cfg
    def under(self, pth, pre):
        return any(pth.startswith(x) for x in pre)
    def gate_skip(self, *a):
        return None
with patch.object(m, "autofinish_mod", return_value=AF("off")):
    ok.append(m.c8_rule(repo, "main", ["docs/handoff/a.md"])[0] is None)
with patch.object(m, "autofinish_mod", return_value=AF("records")):
    ok.append(m.c8_rule(repo, "main", ["docs/handoff/a.md"]) == ("A", None)
              and m.c8_rule(repo, "main", ["docs/handoff/a.review"])[0] is None)
with patch.object(m, "autofinish_mod", return_value=AF("all", arm=1, was="small")):
    ok.append(m.c8_rule(repo, "main", ["docs/handoff/a.review"]) == ("B", None))
# B as the sweep starts it (D1-A): a brief's `.review` sibling off the laptop is listed, never landed, in the sweep's
# words, while its .md alone is rule A anywhere; on the laptop B waits for the launch door where no B ran at the arm
with patch.object(m, "autofinish_mod", return_value=AF("all", here="buildbox", arm=1, was="small", n=9)):
    r_ = m.c8_rule(repo, "main", ["docs/handoff/a.md", "docs/handoff/a.review"])
    ok.append(r_[0] is None and "B is laptop only (host buildbox)" in r_[1]
              and m.c8_rule(repo, "main", ["docs/handoff/a.md"]) == ("A", None))
with patch.object(m, "autofinish_mod", return_value=AF("all", arm=1, was="records", n=4)):
    r_ = m.c8_rule(repo, "main", ["docs/handoff/a.review"])
    ok.append(r_[0] is None and "B waits for 5 launches (4/5)" in r_[1])
with patch.object(m, "autofinish_mod", return_value=AF("all", arm=1, was="records", n=5)):
    ok.append(m.c8_rule(repo, "main", ["docs/handoff/a.review"]) == ("B", None))
# a disarmed host's sweep starts nothing, so neither does C8, rule A or B
with patch.object(m, "autofinish_mod", return_value=AF("all", arm=1, was="small", on=False)):
    r_ = m.c8_rule(repo, "main", ["docs/handoff/a.md"])
    r2_ = m.c8_rule(repo, "main", ["docs/handoff/a.review"])
    ok.append(r_[0] is None and "autofinish is disarmed on laptop-x" in r_[1] and r2_[0] is None and "disarmed" in r2_[1])
with patch.object(m, "autofinish_mod", return_value=AF("small")):   # never armed: a small repo keeps its B
    ok.append(m.c8_rule(repo, "main", ["docs/handoff/a.review"]) == ("B", None))
# an earlier fix seed stands while open: on origin, or here and never pushed; a local ref whose pushed head is gone
# (landed, deleted by GitHub) never holds a reused topic back
import subprocess
def g(*a):
    subprocess.run(["git", "-C", repo] + list(a), check=True, capture_output=True)
seed = "claude/buildbox/2026-11-01-reused-fix"
g("branch", "-q", seed, "main")
ok.append("earlier fix seed" in (m.earlier_seed(repo, "reused-fix") or ""))
g("config", "branch.%s.remote" % seed, "origin"); g("config", "branch.%s.merge" % seed, "refs/heads/" + seed)
ok.append(m.earlier_seed(repo, "reused-fix") is None)
g("branch", "-q", "-D", seed)
# the sweep's binary veto: a stray git reads as binary on origin's main is never landed, by any rule
import tempfile
bt = tempfile.mkdtemp(dir=os.environ.get("T"))
def gb(*a):
    return subprocess.run(["git", "-C", bt] + list(a), check=True, capture_output=True, text=True).stdout.strip()
gb("init", "-q"); os.makedirs(os.path.join(bt, "docs", "handoff"))
open(os.path.join(bt, "docs", "handoff", "x.png"), "wb").write(b"\x89PNG\x00\x01\x02")
open(os.path.join(bt, "docs", "handoff", "x.md"), "w").write("brief\n")
gb("add", "-A"); gb("commit", "-q", "-m", "fixture")
gb("update-ref", "refs/remotes/origin/main", gb("rev-parse", "HEAD"))
ok.append(m.c8_binary(bt, "main", ["docs/handoff/x.md", "docs/handoff/x.png"]) == "docs/handoff/x.png"
          and m.c8_binary(bt, "main", ["docs/handoff/x.md"]) is None)
with patch.object(m, "autofinish_mod", return_value=AF("all", arm=1, was="small")):
    r_ = m.c8_rule(bt, "main", ["docs/handoff/x.png"])
    ok.append(r_[0] is None and "binary (docs/handoff/x.png)" in r_[1]
              and m.c8_rule(bt, "main", ["docs/handoff/x.md"]) == ("A", None))
with patch.object(m, "autofinish_mod", return_value=AF("all", problem="autofinish_exclude is not a list")):
    ok.append(m.c8_rule(repo, "main", ["docs/handoff/a.md"])[0] is None)
# the lander-hold test reads origin's automerge.yml: this fixture's reads it; one that reads only hold does not
ok.append(m.automerge_hold_refusal(m.Path(repo)) is None)
import importlib.machinery as _im
_afr = m._load_mod("tidy_afr_probe", str(m.BIN / "autofinish-run"))
ok.append(not _afr.reads_lander_hold("HOLD: ${{ contains(github.event.pull_request.labels.*.name, 'hold') }}"))
with patch.object(m, "_AFR", _afr), patch.object(_afr, "reads_lander_hold", None):   # an older core: said, not a TypeError
    ok.append("an older regatta core lacks it" in (m.automerge_hold_refusal(m.Path(repo)) or ""))
# the brief names no .md path (keel routes every one it names)
import re
b = m.fix_brief(dict(fix_topic="x-fix", number=1, branch="claude/h/2026-11-05-x", head_full="ab" * 20, red_contexts=["check"]), "2026-11-05")
ok.append(re.search(r"\.md\b", b) is None and "Task:" in b)
print(" ".join("ok" if x else "FAIL%d" % i for i, x in enumerate(ok)))
PY
check "$(T="$T" LH_OPS="$M/../lighthouse/bin/ops" TIDY_HOST=buildbox python3 -B "$T/s2unit.py" "$T/tree/modules/wharf-runs/libexec/tidy" "$REPO" 2>&1)" \
  "ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok" "S2: the guards as functions (argv, environment, busy branches, topics, ready PRs, C8's rule, lander-hold, C9's limits and the tick's rows)"
# autofinish-run and dispatch-queue know the word, and it is no person's
cat > "$T/s2words.py" <<'PY'
import importlib.machinery, importlib.util, sys
def load(n, p):
    ld = importlib.machinery.SourceFileLoader(n, p)
    s = importlib.util.spec_from_loader(n, ld)
    m = importlib.util.module_from_spec(s)
    ld.exec_module(m)
    return m
a = load("af_run_s2", sys.argv[1] + "/autofinish-run")
q = load("dq_s2", sys.argv[1] + "/dispatch-queue")
print("tidy" in a.BY_WORDS, "tidy" in q.FINISH_BY, "tidy" in a.PERSON_BY, "tidy" in a.MERGE_BY)
PY
check "$(python3 -B "$T/s2words.py" "$T/tree/modules/wharf-runs/bin" 2>&1)" "True True False False" "S2: --by tidy is in BY_WORDS and FINISH_BY, never PERSON_BY or MERGE_BY"

echo "== 14. S3 the report, the ledger and the mark: docs/tidy on its own branch, asks.md, answers only through keel pull"
# keel's stand-in records each call; `pull` appends S3_PULL_TEXT to the file it was named (the answers GitHub holds)
cat > "$T/s2bin/keel" <<EOF
#!/usr/bin/env python3
import json, os, sys
a = sys.argv[1:]
with open("$T/s2rec/keel.jsonl", "a") as fh:
    fh.write(json.dumps({"argv": a, "cwd": os.getcwd(), "unattended": os.environ.get("REGATTA_UNATTENDED")}) + "\n")
if a[:1] == ["pull"]:
    if os.environ.get("S3_PULL_TEXT"):
        with open(a[1], "a") as fh:
            fh.write(os.environ["S3_PULL_TEXT"])
    sys.exit(int(os.environ.get("S3_PULL_RC", "0")))
if a[:1] == ["line"]:
    print("stub keel line: " + a[1]); sys.exit(0)
sys.exit(2)
EOF
chmod +x "$T/s2bin/keel"
s3_env() { s2_env env TZ=UTC TIDY_KEEL="$T/s2bin/keel" "$@"; }
S3BR="claude/buildbox/2026-11-05-tidy-report"
S3WTS=worktrees   # the folder name kept out of one string: the publish gate reads that as a path
S3WT="$REPO/.claude/$S3WTS/tidy-report"
s3_clean() {   # the report worktree, its branch (here and on origin) and the mark gone, for a case that starts fresh
  git -C "$REPO" worktree remove --force "$S3WT" >/dev/null 2>&1
  git -C "$REPO" branch -D "$S3BR" >/dev/null 2>&1
  git -C "$REPO" push -q origin --delete "$S3BR" >/dev/null 2>&1
  git -C "$REPO" worktree prune
  rm -f "$T/state/example_repo.json"
  true
}
s3_clean
rm -f "$(cfg_own wharf-runs/tidy-report-repo)"

# no report repo named, and the tool's own checkout is no repo the pass read: the census still prints, nothing is written
s2_reset; s2_clean_c8
s3_env python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s3none.json" 2>/dev/null
check "$(python3 -c 'import json,sys; l=json.load(open(sys.argv[1]))["ledger"]; print(l["status"], l["mark"], "tidy-report-repo" in l["why"])' "$T/s3none.json")" "none kept True" "S3: no report repo: no report, the mark stays, and the pass says why"
check "$(git -C "$REPO" worktree list | grep -c tidy-report)" "0" "S3: …and no report worktree was made"
check "$(ls "$T/state" | grep -c '^example_repo.json$')" "0" "S3: …and no mark was written"

printf '%s\n' "$REPO" > "$(cfg_own wharf-runs/tidy-report-repo)"
# a typed run is dry whatever the key says: no worktree, no branch, no mark, no keel
s2_reset
s3_env python3 "$SCRATCH_REGATTA" tidy --json > "$T/s3dry.json" 2>/dev/null
check "$(git -C "$REPO" worktree list | grep -c tidy-report; git -C "$REPO" ls-remote --heads origin | grep -c tidy-report; ls "$T/state" | grep -c '^example_repo.json$'; ls "$T/s2rec" | grep -c '^keel.jsonl$')" "$(printf '0\n0\n0\n0')" "S3: a typed run writes no report branch, worktree, mark or keel call"

# the pass: a report on its own branch, asks.md with its keel line, the mark
s2_reset; s2_clean_c8
printf '{"until": "2026-11-05T08:25:00Z"}\n' > "$T/state/example_repo.json"
s3_env python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s3a.json" 2>"$T/s3a.err"
check "$?" "0" "S3: --apply with a report repo exits 0"
check "$(python3 -c 'import json,sys; l=json.load(open(sys.argv[1]))["ledger"]; print(l["status"], l["branch"], l["report"])' "$T/s3a.json")" "written $S3BR docs/tidy/tidy-2026-11-05.md" "S3: the report is written on this host's own report branch"
check "$(git -C "$REPO" ls-remote --heads origin "$S3BR" | wc -l | tr -d ' ')" "1" "S3: …and pushed"
check "$(git -C "$S3WT" show "HEAD:docs/tidy/tidy-2026-11-05.md" | grep -c '^Window: 2026-11-05T08:25:00Z -> 2026-11-05T10:50:00Z (mark; whole)')" "1" "S3: the report's Window: line carries the window for the fleet"
check "$(git -C "$S3WT" diff --name-only origin/main...HEAD | LC_ALL=C sort | tr '\n' ' ')" "docs/tidy/.tidy-report docs/tidy/asks.md docs/tidy/tidy-2026-11-05.md " "S3: the branch holds the report, the asks file and tidy's marker, and nothing else"
s3_md=$(git -C "$S3WT" show "HEAD:docs/tidy/tidy-2026-11-05.md")
has "$s3_md" "key: \`C2 example/repo #" "S3: a follow-up line carries its ledger key (class, repo, PR)"
has "$s3_md" "## Ledger" "S3: the report ends with its ledger"
s3_asks=$(git -C "$S3WT" show "HEAD:docs/tidy/asks.md")
has "$s3_asks" "- **D1 — " "S3: asks.md holds the owner's asks as D-items"
has "$s3_asks" "  Key: \`C2 example/repo #" "S3: …each with its key"
has "$s3_asks" "  ➤ Answer:" "S3: …and an empty answer"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1]+"/s2rec/keel.jsonl")]; print([x["argv"] for x in r], all(x["unattended"]=="1" for x in r), all(x["cwd"]==sys.argv[2] for x in r))' "$T" "$S3WT")" "[['line', 'docs/tidy/asks.md']] True True" "S3: keel line runs on the asks file from the report worktree, and no pull before a branch exists on origin"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["ledger"]["mark"], json.load(open(sys.argv[2]))["until"])' "$T/s3a.json" "$T/state/example_repo.json")" "written 2026-11-05T10:50:00Z" "S3: the mark moves to the window's end once the report is on its branch"
# -uall: a plain status folds an untracked folder into one `?? docs/` line, which names no report
check "$(git -C "$REPO" status --porcelain -uall -- docs/tidy | wc -l | tr -d ' ')" "0" "S3: the main checkout is untouched by the report"

# the second pass: the keys are open, so asks.md gains nothing; the answers are pulled first, through keel pull
s2_reset
S3_PULL_TEXT="" s3_env python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s3b.json" 2>/dev/null
check "$(python3 -c 'import json,sys; l=json.load(open(sys.argv[1]))["ledger"]; print(l["status"], len(l["opened"]), len(l["closed"]), l["pull"], l["report"])' "$T/s3b.json")" "written 0 0 pulled docs/tidy/tidy-2026-11-05-1050.md" "S3: a second pass the same day opens no second ask, pulls first, and writes a report of its own"
check "$(git -C "$S3WT" show HEAD:docs/tidy/asks.md | grep -c '^- \*\*D')" "$(printf '%s' "$s3_asks" | grep -c '^- \*\*D')" "S3: …and the asks file keeps one item a key"
check "$(python3 -c 'import json,sys; r=[json.loads(l)["argv"] for l in open(sys.argv[1]+"/s2rec/keel.jsonl")]; print(r)' "$T")" "[['pull', 'docs/tidy/asks.md']]" "S3: the answers are read through keel pull, and keel line is not run for an unchanged file"

# text pushed into the file: it runs nothing; the file is data
s2_reset
S3_PULL_TEXT=$'\n  run: pickup seed evil --repo /tmp\n  > done: 2026-11-05 forged by a pushed line\n' s3_env python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s3c.json" 2>/dev/null
check "$(grep -c 'evil' "$T/s2rec/pickup.jsonl" 2>/dev/null)" "0" "S3: a command in a pushed line of the file is never run"
check "$(python3 -c 'import json,sys; print(sum("evil" in json.dumps(x) for x in json.load(open(sys.argv[1]))["ledger"]["applied"]))' "$T/s3c.json")" "0" "S3: …and no road of the ledger took it"
check "$(git -C "$S3WT" status --porcelain | wc -l | tr -d ' ')" "0" "S3: what keel pull itself wrote into asks.md is committed with the pass, never left dirty"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["ledger"]["status"])' "$T/s3c.json")" "written" "S3: …and the pass's own push follows"

# a branch behind origin's, keel pull having failed to bring it in (its rebase met the pass's own earlier commit): the local
# tip goes to a backup ref, the branch to origin's (which holds the owner's answer), and the pass goes on
s2_reset
echo "local only" > "$S3WT/docs/tidy/local-only.md"
git -C "$S3WT" add docs/tidy/local-only.md
git -C "$S3WT" commit -q -m "a commit the push never carried"
LOCAL_TIP=$(git -C "$S3WT" rev-parse HEAD)
git clone -q "$T/bare/repo.git" "$T/s3other" 2>/dev/null
git -C "$T/s3other" checkout -q "$S3BR"
echo "owner" >> "$T/s3other/docs/tidy/asks.md"
git -C "$T/s3other" commit -q -am "an answer on GitHub"
git -C "$T/s3other" push -q origin "$S3BR"
S3_PULL_RC=1 s3_env python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s3i.json" 2>/dev/null
check "$(python3 -c 'import json,sys; l=json.load(open(sys.argv[1]))["ledger"]; print(l["status"], l["recovered"].startswith("refs/backup/tidy/"))' "$T/s3i.json")" "written True" "S3: a branch behind origin's is backed up, reset to origin's and written on, never refused for good"
check "$(git -C "$REPO" rev-parse "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["ledger"]["recovered"])' "$T/s3i.json")")" "$LOCAL_TIP" "S3: …the backup ref holds the local tip"
check "$(git -C "$S3WT" ls-files docs/tidy/local-only.md | wc -l | tr -d ' '; git -C "$S3WT" show HEAD:docs/tidy/asks.md | grep -c '^owner$')" "$(printf '0\n1')" "S3: …and the branch carries origin's answer, not the lost commit"
# an answer typed in the local file while origin moved: committed before keel pull, so the backup ref keeps it
s2_reset
echo "typed in the local file" >> "$S3WT/docs/tidy/asks.md"
git -C "$T/s3other" fetch -q origin && git -C "$T/s3other" reset -q --hard "origin/$S3BR"
echo "owner again" >> "$T/s3other/docs/tidy/asks.md"
git -C "$T/s3other" commit -q -am "a second answer on GitHub"
git -C "$T/s3other" push -q origin "$S3BR"
S3_PULL_RC=1 s3_env python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s3k.json" 2>/dev/null
s3k_ref=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["ledger"].get("recovered") or "none")' "$T/s3k.json")
check "$(git -C "$REPO" show "$s3k_ref:docs/tidy/asks.md" 2>/dev/null | grep -c '^typed in the local file$')" "1" "S3: an answer typed in the local file is committed before keel pull, and the backup ref holds it"


# a pull that fails: the pass says so and goes on with the answers it had
s2_reset
S3_PULL_RC=1 s3_env python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s3d.json" 2>/dev/null
check "$(python3 -c 'import json,sys; l=json.load(open(sys.argv[1]))["ledger"]; print(l["pull"].startswith("keel pull exited 1"), l["status"])' "$T/s3d.json")" "True written" "S3: a failed keel pull is named and does not stop the report"

# a report branch the pass may not write: an open ready PR with it as head
s2_reset
S2_READY_HEADS="$S3BR" s3_env python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s3e.json" 2>/dev/null
check "$(python3 -c 'import json,sys; l=json.load(open(sys.argv[1]))["ledger"]; print(l["status"], l["mark"], "ready PR" in l["why"])' "$T/s3e.json")" "refused kept True" "S3: a report branch with an open ready PR is never written, and the mark stays"

# a fresh host: no mark and no worktree, but origin holds the branch: the pass checks it out, and a mark-less window reads the report's Window: line
git -C "$REPO" worktree remove --force "$S3WT" >/dev/null 2>&1
git -C "$REPO" branch -D "$S3BR" >/dev/null 2>&1
rm -f "$T/state/example_repo.json"
s2_reset
s3_env python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s3f.json" 2>/dev/null
check "$(python3 -c 'import json,sys; l=json.load(open(sys.argv[1]))["ledger"]; print(l["status"], l["branch"])' "$T/s3f.json")" "written $S3BR" "S3: a host with the branch only on origin checks it out and goes on from it"
check "$(git -C "$S3WT" log --oneline origin/main..HEAD | wc -l | tr -d ' ')" "9" "S3: …its history kept (every pass that reached origin, one now)"
rm -f "$T/state/example_repo.json"
s3_env python3 "$SCRATCH_REGATTA" tidy --repo "$REPO" --json > "$T/s3g.json" 2>/dev/null
check "$(python3 -c 'import json,sys; w=json.load(open(sys.argv[1]))["window"]; print(w["mode"], w["since"])' "$T/s3g.json")" "mark 2026-11-05T10:50:00Z" "S3: with no mark file the newest report's Window: line is the window's start"

# a typed --since never moves the mark
rm -f "$T/state/example_repo.json"
s2_reset
s3_env python3 "$SCRATCH_REGATTA" tidy --apply --since 2026-11-05T06:00:00Z --json > "$T/s3h.json" 2>/dev/null
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["ledger"]["mark"])' "$T/s3h.json")" "kept" "S3: an explicit --since leaves the mark where it was"
check "$(ls "$T/state" | grep -c '^example_repo.json$')" "0" "S3: …and writes none"
# …and its report, written for an explicit window, is no start for the next one: the last whole window's end is
s3_env env TIDY_NOW="2026-11-05T12:00:00Z" python3 "$SCRATCH_REGATTA" tidy --apply --since 2026-11-05T06:00:00Z --json > "$T/s3h2.json" 2>/dev/null
rm -f "$T/state/example_repo.json"
s3_env env TIDY_NOW="2026-11-05T13:00:00Z" python3 "$SCRATCH_REGATTA" tidy --repo "$REPO" --json > "$T/s3h3.json" 2>/dev/null
check "$(python3 -c 'import json,sys; w=json.load(open(sys.argv[1]))["window"]; print(w["mode"], w["since"])' "$T/s3h3.json")" "mark 2026-11-05T10:50:00Z" "S3: a report for an explicit window never sets the next window's start"
# a typed --until moves no mark either: a future one would stop every later pass
s3_env python3 "$SCRATCH_REGATTA" tidy --apply --until 2027-01-01T00:00:00Z --json > "$T/s3j.json" 2>/dev/null
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["ledger"]["mark"])' "$T/s3j.json"; ls "$T/state" | grep -c '^example_repo.json$')" "$(printf 'kept\n0')" "S3: --until moves no mark"
s3_env python3 "$SCRATCH_REGATTA" tidy --apply --json > /dev/null 2>&1   # a worktree to hold a session's work
# an unstaged edit inside docs/tidy/ (what a pass that died before its add leaves) is the report's own: it is committed, never
# read as a session's work
echo "an edit left behind" >> "$S3WT/docs/tidy/asks.md"
s2_reset
s3_env python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s3m.json" 2>/dev/null
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["ledger"]["status"])' "$T/s3m.json"; git -C "$S3WT" status --porcelain | wc -l | tr -d ' ')" "$(printf 'written\n0')" "S3: an unstaged edit under docs/tidy/ is committed with the pass, not refused as a session's"

# a branch that only shares the name, and a session's staged work: never tidy's to write on
git -C "$S3WT" worktree list >/dev/null 2>&1
echo "session work" > "$S3WT/stray.txt"
git -C "$S3WT" add stray.txt
s2_reset
s3_env python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s3k.json" 2>/dev/null
check "$(python3 -c 'import json,sys; l=json.load(open(sys.argv[1]))["ledger"]; print(l["status"], "outside docs/tidy" in l["why"])' "$T/s3k.json")" "refused True" "S3: a worktree holding staged work outside docs/tidy/ is a session's, never written on"
git -C "$S3WT" reset -q stray.txt
rm -f "$S3WT/stray.txt"
s3_clean
git -C "$REPO" branch "$S3BR" "$(git -C "$REPO" commit-tree "$(git -C "$REPO" rev-parse 'origin/main^{tree}')" -p origin/main -m "a build with this topic")"
s2_reset
s3_env python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s3l.json" 2>/dev/null
check "$(python3 -c 'import json,sys; l=json.load(open(sys.argv[1]))["ledger"]; print(l["status"], "not tidy" in l["why"])' "$T/s3l.json"; git -C "$REPO" worktree list | grep -c tidy-report)" "$(printf 'refused True\n0')" "S3: a branch under today's report name with commits of its own but no tidy marker is never taken over"
s3_clean
# one under another day's name holds tidy back no longer: today's branch is made beside it, and it stays as it was
FOREIGN="claude/buildbox/2026-11-04-tidy-report"
git -C "$REPO" branch "$FOREIGN" "$(git -C "$REPO" commit-tree "$(git -C "$REPO" rev-parse 'origin/main^{tree}')" -p origin/main -m "a build with this topic")"
f_tip=$(git -C "$REPO" rev-parse "$FOREIGN")
s2_reset
s3_env python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s3l2.json" 2>/dev/null
check "$(python3 -c 'import json,sys; l=json.load(open(sys.argv[1]))["ledger"]; print(l["status"], l["branch"])' "$T/s3l2.json"; git -C "$REPO" rev-parse "$FOREIGN")" "$(printf 'written %s\n%s' "$S3BR" "$f_tip")" "S3: a branch not tidy's under another day's report name never stops the pass, which writes on today's own branch"
git -C "$REPO" branch -D "$FOREIGN" >/dev/null 2>&1
s3_clean

# the ledger as functions: parse, open, close by a key's own state, answers only through a road, the mark
cat > "$T/s3unit.py" <<'PY'
import importlib.machinery, importlib.util, json, os, sys
from unittest.mock import patch
ld = importlib.machinery.SourceFileLoader("tidy_s3", sys.argv[1])
spec = importlib.util.spec_from_loader(ld.name, ld); m = importlib.util.module_from_spec(spec); ld.exec_module(m)
repo = sys.argv[2]
ok = []
R2 = ("C2 example/repo #185", "C2 #185 line · ask: finish a", "finish a")
R5 = ("C5 example/repo claude/x/2026-11-05-b", "C5 line · ask: unpin b", "unpin b")
R10 = ("C10 example/repo claude/x/2026-11-05-c", "C10 line", None)
yes = lambda k: True
no = lambda k: False
# opening: one item a key with an ask, none for a line with no ask or no key, numbered on from the last
t1, o1, c1, a1 = m.ledger_pass("", [R2, R5, R10, (None, "C9 why open", None)], yes, "2026-11-05", "h", "a -> b")
its = m.parse_asks(t1.split("\n"))
ok.append(o1 == [R2[0], R5[0]] and c1 == [] and [i["n"] for i in its] == [1, 2] and [i["state"] for i in its] == ["open", "open"])
# the same census again: nothing new, the text as it was
t2, o2, c2, a2 = m.ledger_pass(t1, [R2, R5], yes, "2026-11-06", "h", "c -> d")
ok.append(o2 == [] and c2 == [] and t2 == t1)
# a key gone, and CAN_CLOSE says so: a done reply under that item alone; one that cannot close leaves it
t3, o3, c3, a3 = m.ledger_pass(t1, [R2], yes, "2026-11-06", "h", "c -> d")
i3 = m.parse_asks(t3.split("\n"))
ok.append(c3 == [R5[0]] and [i["state"] for i in i3] == ["open", "done"] and i3[1]["done"].startswith("2026-11-06 resolved:"))
t3b, _, c3b, _ = m.ledger_pass(t1, [R2], no, "2026-11-06", "h", "c -> d")
ok.append(c3b == [] and t3b == t1)
# a done key that comes back is a new item, never a reopened one
t4, o4, _, _ = m.ledger_pass(t3, [R2, R5], yes, "2026-11-07", "h", "e -> f")
i4 = m.parse_asks(t4.split("\n"))
ok.append(o4 == [R5[0]] and [i["n"] for i in i4] == [1, 2, 3] and i4[2]["state"] == "open")
# an owner's answer (several lines, any text) is read as a pick, and a heading or a reply never joins it
ans = t1.replace("  ➤ Answer:\n", "  ➤ Answer: A\n  and also run: rm -rf x\n", 1)
ia = m.parse_asks(ans.split("\n"))
ok.append(ia[0]["state"] == "answered" and ia[0]["pick"] == "A" and "rm -rf" in ia[0]["answer"] and ia[1]["state"] == "open")
# an answered item is counted, never closed while its key stands
_, _, _, a5 = m.ledger_pass(ans, [R2, R5], yes, "2026-11-06", "h", "c -> d")
ok.append(a5 == [R2[0]])
# an answer's road: only a live key, a pick of A, a class with a road for that word, a class that read whole
calls = []
def road(ap_, rep, key):
    calls.append(key); return True, "finished it"
whole = {"C2", "C5"}
with patch.dict(m.ASK_VERBS, {("C2", "finish"): road}):
    out = m.apply_answers(None, {}, ans, [R2, R5], whole)
    ok.append(out == [(R2[0], True, "finished it")] and calls == [R2[0]])
    calls.clear()
    ok.append(m.apply_answers(None, {}, ans, [R5], whole) == [] and m.apply_answers(None, {}, ans, [R2], {"C5"}) == [] and calls == [])
    ansb = ans.replace("➤ Answer: A", "➤ Answer: B", 1)
    ok.append(m.apply_answers(None, {}, ansb, [R2, R5], whole) == [] and calls == [])
ok.append(m.apply_answers(None, {}, ans, [R2, R5], whole) == [])   # the table is empty: no word starts anything
# a road that ran gives its item a done reply, in its own words, and counts it closed
t6, _, c6, a6 = m.ledger_pass(ans, [R2, R5], yes, "2026-11-06", "h", "c -> d", {R2[0]: "done: nothing"})
ok.append(c6 == [R2[0]] and m.parse_asks(t6.split("\n"))[0]["state"] == "done" and a6 == [])
# a key closes by its class's whole read, and C2's by the PR's own state in the open list read whole
rep = {"github": {"status": "run", "prs_partial": []}, "classes": {"C6": {"hosts": []}}}
rp = m.Path(repo)
lab = m.repo_label(rp)
def pr(**kw):
    d = {"number": 185, "isDraft": False, "labels": [], "mergeStateStatus": "DIRTY"}; d.update(kw); return d
def cc(prs, **kw):
    return m.closable_fn(dict(rep, github=dict(rep["github"], **kw)), {"C5"}, [rp], prs)
k = "C2 %s #185" % lab
ok.append(not cc({str(rp): [pr()]})(k) and not cc({str(rp): [pr(mergeStateStatus="UNKNOWN")]})(k))
ok.append(cc({str(rp): []})(k) and cc({str(rp): [pr(number=9)]})(k) and cc({str(rp): [pr(isDraft=True)]})(k))
ok.append(cc({str(rp): [pr(mergeStateStatus="CLEAN")]})(k) and cc({str(rp): [pr(labels=[{"name": "hold"}])]})(k))
ok.append(not cc({}, )(k) and not cc({str(rp): []}, prs_partial=[str(rp)])(k) and not cc({str(rp): []})("C2 nowhere #1"))
ok.append(cc({})("C5 %s y" % lab) and not cc({})("C4 %s y" % lab) and not cc({})("C2 %s" % lab))
# which classes read whole: a failed GitHub read, a host seen through GitHub, an unreadable queue
def census():
    return {"github": {"status": "run", "errors": []}, "classes": {
        "C2": {"logs_complete": True}, "C5": {"unreadable": [], "holds_all": False},
        "C4": {"hosts": {"h": {"complete": True, "source": "ssh"}}, "unread_peers": 0},
        "C6": {"unread": False}, "C10": {"errors": [], "count": 0}}}
ok.append(m.classes_read_whole(census()) == {"C1", "C2", "C3", "C4", "C5", "C6", "C10"})
c_ = census(); c_["github"]["errors"] = ["gh failed"]
ok.append(m.classes_read_whole(c_) == {"C4", "C5", "C6", "C10"})
c_ = census(); c_["classes"]["C4"]["hosts"]["laptop"] = {"complete": True, "source": "github-standin"}
ok.append("C4" not in m.classes_read_whole(c_))
c_ = census(); c_["classes"]["C5"]["unreadable"] = ["a store"]; c_["classes"]["C2"]["logs_complete"] = False
ok.append({"C5", "C2"}.isdisjoint(m.classes_read_whole(c_)))
# a repo this pass did not read, a host with no sample, a pin whose room is unknown: none is a key gone
cc2 = lambda: m.closable_fn(dict(rep, classes={"C6": {"hosts": [{"host": "hx"}]}}), {"C4", "C5", "C6"}, [rp], {})
ok.append(cc2()("C5 %s b" % lab) and cc2()("C4 %s b" % lab) and not cc2()("C5 elsewhere/repo b") and not cc2()("C4 elsewhere/repo b"))
ok.append(m.closable_fn(dict(rep, classes={"C6": {"hosts": [{"host": "hx", "free_pct": 50.0, "run_cap": 3}]}}), {"C6"}, [rp], {})("C6 hx")
          and not cc2()("C6 hy"))
c_ = census(); c_["classes"]["C5"]["pinned_room_unknown"] = 1
ok.append("C5" not in m.classes_read_whole(c_))
c_ = census(); c_["classes"]["C5"]["pinned_to_fenced"] = 1
ok.append("C5" not in m.classes_read_whole(c_))
ok.append(not cc({str(rp): [pr(mergeStateStatus="BLOCKED", mergeable="CONFLICTING")]})(k))
# the constant C9 line is no finding; the week guard's stop is
q9 = {"classes": {"C1": {"items": []}, "C8": {"items": []}}, "apply": {"started": [], "closed": [], "refused": [], "skipped": [], "week": None}}
ok.append(not m.has_findings(q9, [(None, "C9 why open: x", None)])
          and m.has_findings(dict(q9, apply=dict(q9["apply"], week="the week")), []))
# every command of the pass runs as unattended under both marker names
ok.append(m.apply_env()["CLAUDE_UNATTENDED"] == "1" and m.apply_env()["REGATTA_UNATTENDED"] == "1")
# a repo's key is never an absolute path
ok.append(not m.repo_label("/nowhere/outside/the/projects/thing").startswith("/"))
# the earliest start over the repos: a repo with no mark starts at the 24 h start, never drags the others back to it
os.environ["TIDY_STATE_DIR"] = os.path.join(sys.argv[3], "markstate-two")
os.makedirs(os.environ["TIDY_STATE_DIR"], exist_ok=True)
json.dump({"until": m.fmt_iso(500.0)}, open(m.mark_file(rp), "w"))
other = m.Path(sys.argv[3]) / "never-marked"
ok.append(m.read_mark_since([rp, other], 9000.0) == 500.0 and m.read_mark_since([other], 9000.0) is None
          and m.read_mark_since([rp, other]) is None)
# a host sampled with no memory reading is unknown, not idle no more; a repo beside marked ones never takes a report's end
cc3 = m.closable_fn(dict(rep, classes={"C6": {"hosts": [{"host": "hx", "free_pct": None, "run_cap": 3},
                                                        {"host": "hz", "free_pct": 50.0, "run_cap": 3}]}}), {"C6"}, [rp], {})
ok.append(not cc3("C6 hx") and cc3("C6 hz"))
# what a report is for
quiet = {"classes": {"C1": {"items": []}, "C8": {"items": []}}, "apply": {"started": [], "closed": [], "refused": [], "skipped": [1]}}
ok.append(not m.has_findings(quiet, []) and m.has_findings(quiet, [R2]))
ok.append(m.has_findings(dict(quiet, apply={"started": [], "closed": [], "refused": [1], "skipped": []}), []))
# the mark: written whole under the state folder, and read back as the next window's start
os.environ["TIDY_STATE_DIR"] = os.path.join(sys.argv[3], "markstate")
ok.append(m.write_marks([rp], 1000.0, 1010.0, "h") is None)
d = json.load(open(m.mark_file(rp)))
ok.append(d["until"] == m.fmt_iso(1000.0) and d["host"] == "h" and m.read_mark_since([rp]) == 1000.0
          and not [f for f in os.listdir(os.environ["TIDY_STATE_DIR"]) if f.endswith(".tmp")])
os.environ["TIDY_STATE_DIR"] = os.path.join(sys.argv[3], "markstate-none")
ok.append(m.read_mark_since([rp]) is None or m.read_mark_since([rp]) == m.report_window_until(rp))
os.environ["TIDY_STATE_DIR"] = os.path.join(sys.argv[3], "markstate-file")
open(os.environ["TIDY_STATE_DIR"], "w").write("x")
ok.append("did not write" in (m.write_marks([rp], 1.0, 2.0, "h") or ""))
print(" ".join("ok" if x else "FAIL%d" % i for i, x in enumerate(ok)))
PY
check "$(T="$T" TIDY_HOST=buildbox python3 -B "$T/s3unit.py" "$T/tree/modules/wharf-runs/libexec/tidy" "$REPO" "$T" 2>&1)" \
  "ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok" "S3: the ledger as functions (keys, closing by a key's own state, answers only through a road, what read whole, the mark)"
# the asks file is keel's: its lint finds nothing, and a done reply closes an item for keel too
cat > "$T/s3gen.py" <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("tidy_s3g", sys.argv[1])
spec = importlib.util.spec_from_loader(ld.name, ld); m = importlib.util.module_from_spec(spec); ld.exec_module(m)
rows = [("C2 example/repo #185", "C2 #185 line · ask: finish a", "finish a"), ("C6 buildbox", "C6 line · ask: widen", "widen")]
t, *_ = m.ledger_pass("", rows, lambda k: True, "2026-11-05", "buildbox", "a -> b")
t, *_ = m.ledger_pass(t, rows[:1], lambda k: True, "2026-11-06", "buildbox", "a -> b")
open(sys.argv[2], "w").write(t)
PY
python3 -B "$T/s3gen.py" "$T/tree/modules/wharf-runs/libexec/tidy" "$T/s3asks.md"
check "$(python3 "$M/../keel/bin/keel" lint "$T/s3asks.md" 2>&1 | sed 's|^.*: ||')" "no findings" "S3: keel lint finds nothing in the asks file the ledger writes"
check "$(python3 "$M/../keel/bin/keel" parse "$T/s3asks.md" | python3 -c 'import json,sys; print([(i["id"], i["recommended"], len(i["options"])) for i in json.load(sys.stdin)["items"]])')" "[('D1', 'A', 2)]" "S3: keel parses one D-item a key, the word as option A, and a closed one (struck) not at all"
# an answer that picks no option, which keel would reopen: tidy's close strikes it, so keel never counts it open again
cat > "$T/s3nopick.py" <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("tidy_s3n", sys.argv[1])
spec = importlib.util.spec_from_loader(ld.name, ld); m = importlib.util.module_from_spec(spec); ld.exec_module(m)
rows = [("C2 example/repo #185", "C2 #185 line · ask: finish a", "finish a")]
t, *_ = m.ledger_pass("", rows, lambda k: True, "2026-11-05", "buildbox", "a -> b")
t = t.replace("  ➤ Answer:", "  ➤ Answer: not now", 1)
t, op, cl, _a = m.ledger_pass(t, [], lambda k: True, "2026-11-06", "buildbox", "a -> b")
t2, op2, _c, _a = m.ledger_pass(t, [], lambda k: True, "2026-11-07", "buildbox", "a -> b")
print(cl, [(i["n"], i["state"]) for i in m.parse_asks(t.split("\n"))], op2, t2 == t)
open(sys.argv[2], "w").write(t)
PY
check "$(python3 -B "$T/s3nopick.py" "$T/tree/modules/wharf-runs/libexec/tidy" "$T/s3nopick.md")" "['C2 example/repo #185'] [(1, 'done')] [] True" "S3: a closed item is struck and stays closed for tidy"
check "$(python3 "$M/../keel/bin/keel" parse "$T/s3nopick.md" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)["items"]))')" "0" "S3: …and keel reads no open D-item in it, a no-pick answer included"
# a guarded repo's rows never reach the asks file, which keel line puts on a course page
cat > "$T/s3guard.py" <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("tidy_s3gd", sys.argv[1])
spec = importlib.util.spec_from_loader(ld.name, ld); m = importlib.util.module_from_spec(spec); ld.exec_module(m)
c = {k: {"items": []} for k in ("C2", "C10")}
c["C2"]["items"] = [{"repo": "/x/projects/openrepo", "number": 1, "branch": "claude/h/a", "ask": "finish a"},
                    {"repo": "/x/projects/guardedrepo", "number": 2, "branch": "claude/h/b", "ask": "finish b"}]
c["C5"] = {"pinned_finishes_no_room": []}; c["C4"] = {"hosts": {}}; c["C6"] = {"idle_room": []}; c["C9"] = {"status": "skip"}
rep = {"classes": c}
kept = m.followup_rows(rep, keep=lambda r: "guardedrepo" not in r)
print(len(m.followup_rows(rep)), [k for k, _t, _a in kept], callable(m.guard_test()))
PY
check "$(s3_env python3 -B "$T/s3guard.py" "$T/tree/modules/wharf-runs/libexec/tidy" 2>&1)" "2 ['C2 openrepo #1'] True" "S3: a guarded repo's rows are kept out of the asks, judged by keel's sheep_gate"
# the pushed report renders from a copy without guarded repos' rows, a count in their place, unless the report repo is
# that guarded repo itself (D1, C+A, 2026-11-22); a pass whose only findings are guarded pushes no report
cat > "$T/s3pub.py" <<'PY'
import copy, importlib.machinery, importlib.util, json, sys
from pathlib import Path
ld = importlib.machinery.SourceFileLoader("tidy_s3pub", sys.argv[1])
spec = importlib.util.spec_from_loader(ld.name, ld); m = importlib.util.module_from_spec(spec); ld.exec_module(m)
base = json.load(open(sys.argv[2]))
G = {"guardedrepo", "otherguarded", "films"}
keep = lambda r: not (set(Path(str(r)).parts) & G)   # keel's private_part: any part of the path
own = {"repo": "/x/projects/guardedrepo", "number": 9, "branch": "claude/h/ownbranch", "ask": "finish own", "queue_hold": None}
other = {"repo": "/x/projects/otherguarded", "number": 8, "branch": "claude/h/otherbranch", "ask": "finish other", "queue_hold": None}
rep = copy.deepcopy(base)
rep["repos"] = list(rep.get("repos") or []) + ["/x/projects/guardedrepo", "/x/projects/otherguarded"]
rep["classes"]["C2"]["items"] += [own, other]
rep["classes"]["C2"]["unheld_count"] = len(rep["classes"]["C2"]["items"])
# a local probe line names the path, a peer's names the bare key
rep["not_verified"] = list(rep.get("not_verified") or []) + ["buildbox: /x/projects/otherguarded: worktree probe timed out",
                                                             "peerbox: otherguarded: worktree probe timed out after 240 s"]
rep["classes"]["C5"]["unreadable"] = "fleet: queue/otherguarded--hidden.json in 0123456789 does not parse"
rep["not_verified"].append("queue unreadable: " + rep["classes"]["C5"]["unreadable"])
rep["classes"]["C9"].setdefault("landed_stalls", []).append(
    {"repo": "/x/projects/otherguarded", "number": 40, "branch": "claude/h/secretbranch", "proof": "merged via #12"})
rep["apply"] = dict(rep.get("apply") or {}, skipped=[{"class": "C1", "key": "otherguarded#8", "why": "held otherbranch"}],
                    closed=[{"class": "C9", "key": "logbook#40", "why": "claude/h/secretbranch landed (merged via #12)"}])
ok = []
# a guarded report repo keeps its own rows, and drops another guarded repo's
pub = m.report_census(rep, m.report_keep(keep, "/x/projects/guardedrepo"))
md = m.render_markdown(pub)
ok.append("claude/h/ownbranch" in md and "C2 guardedrepo #9" in md)
ok.append("otherguarded" not in md and "otherbranch" not in md and "secretbranch" not in md
          and "hidden" not in md and "- Guarded repos: 8 rows of guarded repos, not named." in md)
ok.append(pub["classes"]["C2"]["unheld_count"] == len(pub["classes"]["C2"]["items"]))
# an open report repo drops every guarded row and prints the count; the census itself keeps them
pub = m.report_census(rep, m.report_keep(keep, "/x/projects/openrepo"))
md = m.render_markdown(pub)
ok.append("guardedrepo" not in md and "otherguarded" not in md and "- Guarded repos: 9 rows of guarded repos, not named." in md)
ok.append("C2 example/repo #" in md and own in rep["classes"]["C2"]["items"] and "Guarded repos" not in m.render_markdown(rep))
# a guarded report repo's own match is by identity: another guarded repo whose path only ends in its name drops
t = m.report_keep(keep, "/x/projects/guardedrepo")
ok.append(t("/x/projects/guardedrepo") and not t("/x/projects/films/guardedrepo") and t("/x/projects/openrepo"))
ok.append(m.report_census(dict(rep, not_verified=["peerbox: otherguarded-billing: ok?"]), m.report_keep(keep, "/x/projects/openrepo"))["not_verified"] == ["peerbox: otherguarded-billing: ok?"])
# a C5 pin whose branch moved into C2 (a window's restack refusal) is no gone pin: its ask stays open
c5 = copy.deepcopy(base)
c5["classes"]["C2"]["items"] = [{"repo": "/x/projects/openrepo", "number": 3, "branch": "claude/h/pinned"}]
cc = m.closable_fn(c5, {"C5"}, ["/x/projects/openrepo"], {})
ok.append(not cc("C5 openrepo claude/h/pinned") and cc("C5 openrepo claude/h/other"))
# a repo guarded through a parent folder: its C1 start row (keyed by its folder name alone) drops with its item
nest = copy.deepcopy(base)
nest["classes"]["C1"]["items"] = [{"repo": "/x/projects/films/acme", "number": 12, "branch": "claude/h/acmebranch"}]
nest["apply"] = dict(nest.get("apply") or {}, started=[{"class": "C1", "key": "acme#12", "why": "claude/h/acmebranch seeded"}])
md = m.render_markdown(m.report_census(nest, m.report_keep(keep, "/x/projects/openrepo")))
ok.append("acme" not in md)
# only guarded findings: no report
bare = copy.deepcopy(base)
c = bare["classes"]
c["C1"]["items"], c["C8"]["items"], c["C10"]["items"], c["C5"]["pinned_finishes_no_room"], c["C6"]["idle_room"] = [], [], [], [], []
for v in c["C4"]["hosts"].values():
    v["ask_push"] = []
c["C2"]["items"] = [other]
bare["apply"] = None
ok.append(m.has_findings(bare, m.followup_rows(bare)))
pub = m.report_census(bare, m.report_keep(keep, "/x/projects/openrepo"))
ok.append(not m.has_findings(pub, m.followup_rows(pub)))
print(" ".join("ok" if x else "FAIL%d" % i for i, x in enumerate(ok)))
PY
check "$(s3_env python3 -B "$T/s3pub.py" "$T/tree/modules/wharf-runs/libexec/tidy" "$T/s3a.json" 2>&1)" "ok ok ok ok ok ok ok ok ok ok ok" "S3: the pushed report keeps a guarded report repo's own rows, drops every other guarded repo's (a peer's probe line, a torn queue key, a C9 close, a parent-folder guard) with a count, a C5 pin gone into C2 stays open, and a pass of guarded findings alone pushes none"
# a guarded repo GitHub's errors name by origin's slug, whose name part differs from the folder's (tidy-s3's landing review)
mkdir -p "$T/s3slug/acme"
git -C "$T/s3slug/acme" init -q && git -C "$T/s3slug/acme" remote add origin https://github.com/org/acme-site.git
cat > "$T/s3slug.py" <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("tidy_s3slug", sys.argv[1])
spec = importlib.util.spec_from_loader(ld.name, ld); m = importlib.util.module_from_spec(spec); ld.exec_module(m)
g = sys.argv[2]
c = {k: {"items": []} for k in ("C1", "C2", "C3", "C8", "C10")}
c["C4"] = {"hosts": {}}; c["C13"] = {"hosts": {}}; c["C5"] = {}; c["C9"] = {}
rep = {"repos": [g, "/x/projects/open"], "classes": c,
       "not_verified": ["gh pr list on org/acme-site: HTTP 502", "gh pr view 7 on org/acme-site: did not read",
                        "gh pr list on org/open: HTTP 502"]}
pub = m.report_census(rep, lambda r: str(r) != g)
print(pub["not_verified"], pub["guarded_rows"])
PY
check "$(s3_env python3 -B "$T/s3slug.py" "$T/tree/modules/wharf-runs/libexec/tidy" "$T/s3slug/acme" 2>&1)" "['gh pr list on org/open: HTTP 502'] 2" "S3: a not-verified line naming a guarded repo by its GitHub slug (a name part unlike its folder's) is dropped from the pushed report"
# the fix round's S3 edges: a C2 and a C3 row of one guarded PR count as two rows; the mark's read-only fallback says
# nothing of a report key that does not read (write_report says it once)
cat > "$T/s3edge.py" <<'PY'
import importlib.machinery, importlib.util, io, sys, contextlib
ld = importlib.machinery.SourceFileLoader("tidy_s3edge", sys.argv[1])
spec = importlib.util.spec_from_loader(ld.name, ld); m = importlib.util.module_from_spec(spec); ld.exec_module(m)
g = "/x/projects/hidden"
c = {k: {"items": []} for k in ("C1", "C2", "C3", "C8", "C10")}
c["C4"] = {"hosts": {}}; c["C13"] = {"hosts": {}}; c["C5"] = {}; c["C9"] = {}
c["C2"]["items"] = [{"repo": g, "number": 7}]; c["C3"]["items"] = [{"repo": g, "number": 7}]
pub = m.report_census({"repos": [g], "classes": c}, lambda r: str(r) != g)
m.common.config_read = lambda key: ([], "a link that does not resolve")
err = io.StringIO()
with contextlib.redirect_stderr(err):
    r = m.read_mark_since([m.Path(g)])
print(pub["guarded_rows"], r, repr(err.getvalue()))
PY
check "$(s3_env TIDY_STATE_DIR="$T/s3edge-none" python3 -B "$T/s3edge.py" "$T/tree/modules/wharf-runs/libexec/tidy" 2>&1)" "2 None ''" "S3: a C2 and a C3 row of one guarded PR count as two guarded rows, and the mark's fallback is quiet on a report key that does not read"
# the build review's round 1 (tidy-s3's fix round): a repo label holding a space keeps its key whole; keel line runs on
# the pass that closed the last ask; a quiet pass pushes the commit it made of an edit left under docs/tidy/
cat > "$T/s3r1.py" <<'PY'
import importlib.machinery, importlib.util, subprocess, sys
from pathlib import Path
ld = importlib.machinery.SourceFileLoader("tidy_s3r1", sys.argv[1])
spec = importlib.util.spec_from_loader(ld.name, ld); m = importlib.util.module_from_spec(spec); ld.exec_module(m)
ok = []
sp = "/elsewhere/My Site"
rep = {"github": {}, "classes": {"C6": {"hosts": []}, "C2": {"items": []}}}
cc = m.closable_fn(rep, {"C2", "C10"}, [Path(sp)], {sp: []})
ok.append(cc("C10 My Site claude/h/x") and cc("C2 My Site #7"))
ok.append(not m.key_kept("C2 My Site #7", lambda r: r != "My Site") and m.key_kept("C2 My Site #7", lambda r: True))
ok.append(m.key_parts("C6 hostx") == ["C6", "hostx"] and m.key_parts("C2 plain #7") == ["C2", "plain", "#7"])
opened = m.ledger_pass("", [("C2 plain #7", "C2 plain #7: a DIRTY PR", "restack")], lambda k: False, "2026-11-06", "h", "w")[0]
closed = m.ledger_pass(opened, [], lambda k: True, "2026-11-06", "h", "w")[0]
ok.append(m.line_due(opened, closed) and not m.line_due(closed, closed) and m.line_due("", opened))
# a quiet pass: the edit left under docs/tidy/ is committed and pushed, though nothing new is written
root = Path(sys.argv[2]); bare, wt = root / "origin.git", root / "wt"
def g(*a, cwd=None):
    return subprocess.run(["git"] + ([] if cwd is None else ["-C", str(cwd)]) + list(a), capture_output=True, text=True)
g("init", "-q", "--bare", str(bare)); g("clone", "-q", str(bare), str(wt))
br = "claude/h/2026-11-06-tidy-report"
g("checkout", "-q", "-b", br, cwd=wt)
(wt / "docs/tidy").mkdir(parents=True)
(wt / m.ASKS_FILE).write_text(opened, encoding="utf-8")
g("add", "-A", cwd=wt); g("commit", "-q", "-m", "asks", cwd=wt); g("push", "-q", "-u", "origin", br, cwd=wt)
(wt / m.ASKS_FILE).write_text(opened.replace("➤ Answer:", "➤ Answer: B"), encoding="utf-8")
class Ap:
    def git(self, cwd, *a, timeout=60):
        return g(*a, cwd=cwd)
    def run(self, *a, **k):
        raise AssertionError("no keel here")
m.report_repo = lambda repos, quiet=False: root
m.guard_test = lambda: (lambda r: True)
m.report_census = lambda report, test: report
m.has_findings = lambda *a: False
m.report_branch = lambda ap, repo, today: (wt, br, True, None)
m.ready_pr_refusal = lambda *a: None
m.tool_path = lambda name: None
m.apply_answers = lambda *a: []
m.followup_rows = lambda *a, **k: []
m.closable_fn = lambda *a: (lambda k: False)
m.classes_read_whole = lambda report: set()
led = m.write_report(Ap(), {"window": {"since": "a", "until": "b"}, "host": "h", "classes": {}}, [root], "h", 1762400000, {})
shown = g("show", "refs/heads/%s:%s" % (br, m.ASKS_FILE), cwd=bare).stdout
ok.append(led["status"] == "quiet" and "➤ Answer: B" in shown)
print(" ".join("ok" if x else "FAIL%d" % i for i, x in enumerate(ok)), led["status"], led["why"])
PY
mkdir -p "$T/s3r1"
check "$(s3_env python3 -B "$T/s3r1.py" "$T/tree/modules/wharf-runs/libexec/tidy" "$T/s3r1" 2>&1)" "ok ok ok ok ok quiet None" "S3: a repo label holding a space keeps its key whole (closes, judged by the guard), keel line runs on the pass that closed the last ask, and a quiet pass pushes the edit it committed"
# the build review's round 2: a quiet pass pushes a report branch origin lacks (its first push failed), and a nested
# repo never reads a top-level namesake's mark
cat > "$T/s3r2.py" <<'PY'
import importlib.machinery, importlib.util, subprocess, sys
from pathlib import Path
ld = importlib.machinery.SourceFileLoader("tidy_s3r2", sys.argv[1])
spec = importlib.util.spec_from_loader(ld.name, ld); m = importlib.util.module_from_spec(spec); ld.exec_module(m)
ok = []
P = m.common.PROJECTS
top, nested = P / "site", P / "films" / "site"
now = m.parse_ts("2026-11-23T12:00:00Z")
m.write_marks([top], m.parse_ts("2026-11-23T09:00:00Z"), now, "h")
ok.append(m.fmt_iso(m.read_mark_since([top, nested], now - 86400)) == "2026-11-22T12:00:00Z"
          and m.fmt_iso(m.read_mark_since([top], now - 86400)) == "2026-11-23T09:00:00Z")
root = Path(sys.argv[2]); bare, wt = root / "origin.git", root / "wt"
def g(*a, cwd=None):
    return subprocess.run(["git"] + ([] if cwd is None else ["-C", str(cwd)]) + list(a), capture_output=True, text=True)
g("init", "-q", "--bare", "-b", "main", str(bare)); g("clone", "-q", str(bare), str(wt))
(wt / "README").write_text("x\n"); g("add", "-A", cwd=wt); g("commit", "-q", "-m", "main", cwd=wt)
g("push", "-q", "origin", "HEAD:main", cwd=wt); g("fetch", "-q", "origin", cwd=wt)
br = "claude/h/2026-11-06-tidy-report"
g("checkout", "-q", "-b", br, cwd=wt)
(wt / "docs/tidy").mkdir(parents=True)
(wt / "docs/tidy/tidy-2026-11-06.md").write_text("an earlier pass's report\n")
g("add", "-A", cwd=wt); g("commit", "-q", "-m", "report", cwd=wt)
class Ap:
    def git(self, cwd, *a, timeout=60):
        return g(*a, cwd=cwd)
m.report_repo = lambda repos, quiet=False: root
m.guard_test = lambda: (lambda r: True)
m.report_census = lambda report, test: report
m.has_findings = lambda *a: False
m.report_branch = lambda ap, repo, today: (wt, br, False, None)
m.ready_pr_refusal = lambda *a: None
m.tool_path = lambda name: None
m.apply_answers = lambda *a: []
m.followup_rows = lambda *a, **k: []
m.closable_fn = lambda *a: (lambda k: False)
m.classes_read_whole = lambda report: set()
m.common.primary_branch = lambda repo: "main"
led = m.write_report(Ap(), {"window": {"since": "a", "until": "b"}, "host": "h", "classes": {}}, [root], "h", 1762400000, {})
ok.append(led["status"] == "quiet" and bool(g("ls-remote", "--heads", str(bare), br).stdout.strip()))
print(" ".join("ok" if x else "FAIL%d" % i for i, x in enumerate(ok)), led["status"], led["why"])
PY
mkdir -p "$T/s3r2"
check "$(s3_env TIDY_STATE_DIR="$T/s3r2-state" python3 -B "$T/s3r2.py" "$T/tree/modules/wharf-runs/libexec/tidy" "$T/s3r2" 2>&1)" "ok ok quiet None" "S3: a nested repo starts at the 24 h start beside a top-level namesake's mark, and a quiet pass pushes a report branch whose first push failed"
# the build review's round 3: a session's fresh worktree of the report's name (nothing committed yet) is never taken,
# and the worktree tidy makes carries its marker from the start, so its next pass knows it
cat > "$T/s3r3.py" <<'PY'
import importlib.machinery, importlib.util, subprocess, sys
from pathlib import Path
ld = importlib.machinery.SourceFileLoader("tidy_s3r3", sys.argv[1])
spec = importlib.util.spec_from_loader(ld.name, ld); m = importlib.util.module_from_spec(spec); ld.exec_module(m)
ok = []
root = Path(sys.argv[2]); bare, repo = root / "origin.git", root / "repo"
def g(*a, cwd=None):
    return subprocess.run(["git"] + ([] if cwd is None else ["-C", str(cwd)]) + list(a), capture_output=True, text=True)
g("init", "-q", "--bare", "-b", "main", str(bare)); g("clone", "-q", str(bare), str(repo))
(repo / "README.md").write_text("x\n"); g("add", "-A", cwd=repo); g("commit", "-qm", "init", cwd=repo)
g("push", "-q", "origin", "main", cwd=repo); g("fetch", "-q", "origin", cwd=repo)
wt = repo / ".claude" / "worktrees" / "tidy-report"
br = "claude/h/2026-11-23-tidy-report"
g("worktree", "add", "-q", "-b", br, str(wt), "origin/main", cwd=repo)
m.common.repo_slug = lambda url: "o/r" if url else None
class Ap:
    here = "h"
    def git(self, cwd, *a, timeout=60):
        return g(*a, cwd=cwd)
r = m.report_branch(Ap(), repo, "2026-11-23")
ok.append(r[0] is None and "holds no" in (r[3] or "") and not (wt / m.REPORT_MARK).exists())
g("worktree", "remove", "--force", str(wt), cwd=repo); g("branch", "-D", br, cwd=repo)
r1 = m.report_branch(Ap(), repo, "2026-11-23")
r2 = m.report_branch(Ap(), repo, "2026-11-23")
ok.append(r1[3] is None and (wt / m.REPORT_MARK).is_file() and r2[3] is None and r2[1] == br)
# a marker that does not write takes back the worktree and the branch this pass made, so the next pass is not refused
g("worktree", "remove", "--force", str(wt), cwd=repo); g("branch", "-D", br, cwd=repo)
real_write = Path.write_text
def no_room(self, *a, **k):
    if self.name == ".tidy-report":
        raise OSError(28, "No space left on device")
    return real_write(self, *a, **k)
Path.write_text = no_room
r3 = m.report_branch(Ap(), repo, "2026-11-23")
Path.write_text = real_write
back = not wt.exists() and not g("branch", "--list", br, cwd=repo).stdout.strip()
r4 = m.report_branch(Ap(), repo, "2026-11-23")
ok.append(r3[0] is None and "did not write" in (r3[3] or "") and back and r4[3] is None and r4[1] == br)
print(" ".join("ok" if x else "FAIL%d" % i for i, x in enumerate(ok)), r[3] and r[3].split(":")[-1].strip())
PY
mkdir -p "$T/s3r3"
check "$(s3_env python3 -B "$T/s3r3.py" "$T/tree/modules/wharf-runs/libexec/tidy" "$T/s3r3" 2>&1)" "ok ok ok a session's worktree, not tidy's" "S3: a session's fresh worktree of the report's name is never taken, the worktree tidy makes carries its marker from the start, and one whose marker did not write is taken back"
# the landing review's fixes (tidy-s3's finish): a `---` line above a closed item ends the open item above it for keel
# (its answer box, its replies, its reopen); an edited heading closes once; a `done:` reply tidy did not write closes nothing; the guard fails closed as helm's does; a
# guarded repo's open ask is withdrawn, never "resolved"; a typed --repo pass's Window: line never says whole
check "$(python3 "$M/../keel/bin/keel" parse "$T/s3asks.md" | python3 -c 'import json,sys; print([(i["id"], bool(i.get("answered")), bool(i.get("reopened"))) for i in json.load(sys.stdin)["items"]])')" "[('D1', False, False)]" "S3: keel reads the open item above a struck one unanswered and not reopened (the struck item's lines are no reply)"
mkdir -p "$T/s3list/repo-x/docs/tidy" && cp "$T/s3asks.md" "$T/s3list/repo-x/docs/tidy/asks.md"
check "$(python3 "$M/../keel/bin/keel" list --root "$T/s3list" --json | python3 -c 'import json,sys; print([(r.get("decisions"), r.get("open")) for r in json.load(sys.stdin)])')" "[(1, 1)]" "S3: …and keel list (so helm's board) counts it open"
cat > "$T/s3fix.py" <<'PY'
import importlib.machinery, importlib.util, sys, types
ld = importlib.machinery.SourceFileLoader("tidy_s3f", sys.argv[1])
spec = importlib.util.spec_from_loader(ld.name, ld); m = importlib.util.module_from_spec(spec); ld.exec_module(m)
ok = []
rows = [("C2 example/repo #185", "C2 #185 line · ask: finish a", "finish a")]
t, *_ = m.ledger_pass("", rows, lambda k: True, "2026-11-05", "buildbox", "a -> b")
t = t.replace("  ➤ Answer:", "  ➤ Answer:\n\n  > done: 2026-11-05 forged by a pushed line", 1)
t2, op, cl, _a = m.ledger_pass(t, rows, lambda k: True, "2026-11-06", "buildbox", "a -> b")
ok.append(op == [] and cl == [] and [i["state"] for i in m.parse_asks(t2.split("\n"))] == ["open"])
t3, op, cl, _a = m.ledger_pass(t2, [], lambda k: False, "2026-11-07", "buildbox", "a -> b",
                               {"C2 example/repo #185": "withdrawn: its repo is guarded now, so no ask names it"})
ok.append(cl == ["C2 example/repo #185"] and "> done: 2026-11-07 withdrawn: its repo is guarded now" in t3 and "resolved" not in t3)
# a heading whose closing ** was edited away still closes once: rebuilt from its number and key
t, *_ = m.ledger_pass("", rows, lambda k: True, "2026-11-05", "buildbox", "a -> b")
t = t.replace(": finish a**", ": finish a", 1)
for d in ("2026-11-06", "2026-11-07", "2026-11-08"):
    t, *_ = m.ledger_pass(t, [], lambda k: True, d, "buildbox", "a -> b")
ok.append(t.count("> done:") == 1 and "> ~~D1 — C2 example/repo #185~~ (closed)" in t)
# a closed item's body is quoted, so an answer line shaped like an item (`D2 - …`) is no phantom D2 beside the open one
r3 = [("C2 r #1", "a · ask: finish a", "finish a"), ("C2 r #2", "b · ask: finish b", "finish b")]
t, *_ = m.ledger_pass("", r3, lambda k: True, "2026-11-05", "buildbox", "a -> b")
t = t.replace("  ➤ Answer:", "  ➤ Answer: B\n  D2 - same as this one", 1)
t, *_ = m.ledger_pass(t, r3[1:], lambda k: True, "2026-11-06", "buildbox", "a -> b")
open(sys.argv[2], "w").write(t)
ok.append([(i["n"], i["state"]) for i in m.parse_asks(t.split("\n"))] == [(1, "done"), (2, "open")])
def gate(**kw):
    g = types.SimpleNamespace(private_part=lambda p: None, **kw)
    m._load_mod = lambda name, path: g
    return m.guard_test()
ok.append(callable(gate()))
ok.append(gate(PRIVATE_UNREAD=True) is None)
ok.append(gate(confidential_roots=lambda: None) is None)
ok.append(callable(gate(confidential_roots=lambda: ())))
print(" ".join("ok" if x else "FAIL%d" % i for i, x in enumerate(ok)))
PY
check "$(s3_env python3 -B "$T/s3fix.py" "$T/tree/modules/wharf-runs/libexec/tidy" "$T/s3phantom.md" 2>&1)" "ok ok ok ok ok ok ok ok" "S3: a pushed done: closes nothing, a guarded key is withdrawn, and the guard fails closed on an unread list or roots"
check "$(python3 "$M/../keel/bin/keel" parse "$T/s3phantom.md" | python3 -c 'import json,sys; print([(i["id"], bool(i.get("answered"))) for i in json.load(sys.stdin)["items"]])')" "[('D2', False)]" "S3: …and keel reads the open D2 alone, unanswered, beside a closed item whose answer holds a D2 line"
check "$(s3_env python3 "$SCRATCH_REGATTA" tidy 2>/dev/null | grep -c '^Window: .*; whole)')" "1" "S3: the default pass's Window: line says whole"
check "$(s3_env python3 "$SCRATCH_REGATTA" tidy --repo "$REPO" 2>/dev/null | grep -c '^Window: .*; whole)')" "0" "S3: a typed --repo pass's Window: line never says whole (it would stand in for every repo's start)"

echo "== 15. S4 the schedule and the shards: the 30-day prune, a scoped report kept in its scope, the fleet-wide asks, --shards and --scheduled"
# the prune: a pass dated 45 days on deletes the first pass's report from its branch, in its own commit; a report 25 days
# old, asks.md and the marker stay; the history keeps the deleted one
s3_clean; s2_reset; s2_clean_c8
printf '%s\n' "$REPO" > "$(cfg_own wharf-runs/tidy-report-repo)"
s3_env python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s4a.json" 2>/dev/null
printf 'a report 25 days old\nWindow: 2026-11-24T00:00:00Z -> 2026-11-25T06:00:00Z (mark; whole)\n' > "$S3WT/docs/tidy/tidy-2026-11-25.md"
git -C "$S3WT" add docs/tidy/tidy-2026-11-25.md && git -C "$S3WT" commit -q -m "a later report"
s2_reset
s3_env env TIDY_NOW="2026-12-20T10:50:00Z" python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s4b.json" 2>/dev/null
check "$(python3 -c 'import json,sys; l=json.load(open(sys.argv[1]))["ledger"]; print(l["status"], l["pruned"])' "$T/s4b.json")" "written ['docs/tidy/tidy-2026-11-05.md']" "S4: a pass 45 days on prunes the report 45 days old"
check "$(git -C "$S3WT" ls-tree --name-only HEAD docs/tidy/ | sed 's|docs/tidy/||' | LC_ALL=C sort | tr '\n' ' ')" ".tidy-report asks.md tidy-2026-11-25.md tidy-2026-12-20.md " "S4: …the branch keeps the newer report, today's, asks.md and the marker"
check "$(git -C "$S3WT" show HEAD~1:docs/tidy/tidy-2026-11-05.md | head -c 1 | wc -c | tr -d ' ') $(git -C "$S3WT" log -1 --format=%s | grep -c '1 pruned')" "1 1" "S4: …the deleted report is in the branch's history, and its commit says it pruned one"
check "$(git -C "$REPO" rev-parse "$S3BR") $(git -C "$T/bare/repo.git" rev-parse "$S3BR")" "$(git -C "$REPO" rev-parse "$S3BR") $(git -C "$REPO" rev-parse "$S3BR")" "S4: …and the prune reached origin in the same push"
check "$(git -C "$S3WT" status --porcelain | wc -l | tr -d ' ')" "0" "S4: …leaving the report worktree clean"
cat > "$T/s4unit.py" <<'PY'
import contextlib, importlib.machinery, importlib.util, io, json, subprocess, sys, tempfile, types
from pathlib import Path
from unittest.mock import patch
ld = importlib.machinery.SourceFileLoader("tidy_s4", sys.argv[1])
spec = importlib.util.spec_from_loader(ld.name, ld); m = importlib.util.module_from_spec(spec); ld.exec_module(m)
ok = []
# stale_reports: only tidy's own report files, by the date in the name, strictly more than 30 days back
d = Path(tempfile.mkdtemp(dir=str(Path(sys.argv[2]).parent)))   # under the suite's $T, never the system temp folder
G = lambda *a: subprocess.run(["git", "-C", str(d)] + list(a), check=True, capture_output=True)
G("init", "-q", "."); G("config", "user.email", "t@t"); G("config", "user.name", "t")
(d / "docs/tidy").mkdir(parents=True)
for n in ("tidy-2026-10-20.md", "tidy-2026-10-21.md", "tidy-2026-10-21-0930.md", "tidy-2026-10-21-0930-2.md", "tidy-2026-10-22.md",
          "asks.md", ".tidy-report", "tidy-notes.md", "tidy-2026-13-40.md", "other-2026-01-01.md"):
    (d / "docs/tidy" / n).write_text("x\n")
G("add", "."); G("commit", "-q", "-m", "i")
got = [Path(x).name for x in m.stale_reports(d, "2026-11-20")]   # cutoff 2026-10-21: only the day before it is stale
ok.append(got == ["tidy-2026-10-20.md"])
ok.append([Path(x).name for x in m.stale_reports(d, "2026-11-21")] == ["tidy-2026-10-20.md", "tidy-2026-10-21-0930-2.md", "tidy-2026-10-21-0930.md", "tidy-2026-10-21.md"])
ok.append(m.stale_reports(d, "not a date") == [])
# the newest report whose window read whole stays whatever its age (with no mark file it says where the next window starts)
(d / "docs/tidy/tidy-2026-10-10.md").write_text("# r\nWindow: 2026-10-09T00:00:00Z -> 2026-10-10T06:00:00Z (mark; whole)\n")
(d / "docs/tidy/tidy-2026-10-09.md").write_text("# r\nWindow: 2026-10-08T00:00:00Z -> 2026-10-09T06:00:00Z (mark; whole)\n")
G("add", "."); G("commit", "-q", "-m", "w")
got = [Path(x).name for x in m.stale_reports(d, "2026-11-20")]
ok.append("tidy-2026-10-10.md" not in got and "tidy-2026-10-09.md" in got)
# a scoped pass's report repo: the scope's anchor (the first entry of its repos), never the key's, none for a glob or no list
def fence(scopes):
    return types.SimpleNamespace(scopes_map=scopes)
anchor = Path(sys.argv[2])
ok.append(m.scope_anchor(fence({"s": {"repos": [str(anchor), "x/*"]}}), "s") == anchor)
ok.append(m.scope_anchor(fence({"s": {"repos": ["sec/*", str(anchor)]}}), "s") is None)
ok.append(m.scope_anchor(fence({"s": {"repos": []}}), "s") is None and m.scope_anchor(fence({"s": {}}), "s") is None
          and m.scope_anchor(fence({"s": {"repos": [7]}}), "s") is None and m.scope_anchor(fence({}), "s") is None)
with patch.object(m.common, "config_read", return_value=([str(Path(sys.argv[3]))], None)):
    m.REPORT_SCOPE = ("s", anchor)
    ok.append(m.report_repo([Path(sys.argv[3]), anchor]) == anchor)                  # the key names the open repo: ignored
    ok.append(m.report_repo([Path(sys.argv[3])]) is None)                            # the anchor was not read: no report
    m.REPORT_SCOPE = ("s", None)
    ok.append(m.report_repo([Path(sys.argv[3]), anchor]) is None)                    # no anchor: no report, never the key's
    m.REPORT_SCOPE = None
    ok.append(m.report_repo([Path(sys.argv[3]), anchor]) == Path(sys.argv[3]))       # an open pass: the key, as before
# the fleet-wide asks belong to the weekly host: rows of C4's laptop, C5 and C6 are dropped elsewhere, and never closed there
rep = {"classes": {"C2": {"items": []}, "C4": {"hosts": {"laptop": {"ask_push": [{"repo": "/p/example/repo", "branch": "claude/x/b", "ahead": 1}]}}},
                   "C5": {"pinned_finishes_no_room": [{"repo": "/p/example/repo", "branch": "claude/x/c", "pinned_to": "h", "ask": "unpin c"}]},
                   "C6": {"idle_room": [{"host": "h", "free_pct": 80.0, "runs": 0, "run_cap": 3}]},
                   "C9": {"status": "skipped"}, "C10": {"items": []}}}
keys = lambda r: sorted(k.split(" ")[0] for k, _t, _a in m.followup_rows(r))
ok.append(keys(rep) == ["C4", "C5", "C6"] and keys(dict(rep, fleet_asks=True)) == ["C4", "C5", "C6"] and keys(dict(rep, fleet_asks=False)) == [])
full = {"github": {"status": "run", "errors": []}, "classes": dict(rep["classes"], C5={"pinned_finishes_no_room": []},
        C6={"idle_room": [], "unread": False}, C4={"hosts": {}, "unread_peers": 0}, C2={"items": [], "logs_complete": True},
        C10={"errors": [], "count": 0})}
ok.append({"C4", "C5", "C6"} <= m.classes_read_whole(full) and not ({"C4", "C5", "C6"} & m.classes_read_whole(dict(full, fleet_asks=False))))
# --shards: a confidential scope whose yard is this host; --scheduled: the open pass first, then one pass a shard, each --apply
reg = {"scopes": {"conf-a": {"confidential": True, "yard": "Yard-1"}, "conf-b": {"confidential": True, "yard": "yard-2"},
                  "open-c": {"yard": "yard-1"}, "conf-d": {"confidential": True}}, "repos": {}}
with patch.object(m.common, "read_registry", return_value=(reg, False)), patch.object(m, "host_here", return_value="yard-1"):
    ok.append(m.shard_scopes() == ["conf-a"])
calls = []
def fake_run(cmd, env=None, **kw):
    calls.append((cmd[2:], env.get("REGATTA_UNATTENDED")))
    return 0 if "conf-b" not in cmd else 7
with patch.object(m, "shard_scopes", return_value=["conf-a", "conf-b", "conf-e"]), patch.object(m, "open_pass_allowed", return_value=(True, 0)), patch.object(m, "run_child", fake_run), \
        contextlib.redirect_stdout(io.StringIO()):
    rc = m.scheduled_main(types.SimpleNamespace(max_starts=2))
ok.append(calls == [(["--apply", "--max-starts", "2"], "1"), (["--apply", "--scope", "conf-a", "--max-starts", "2"], "1"),
                    (["--apply", "--scope", "conf-b", "--max-starts", "2"], "1"), (["--apply", "--scope", "conf-e", "--max-starts", "2"], "1")]
          and rc == 7)   # a failed shard does not stop the next, and its code is the run's
calls.clear()
with patch.object(m, "shard_scopes", return_value=["conf-a"]), patch.object(m, "open_pass_allowed", return_value=(False, 0)), patch.object(m, "run_child", fake_run), \
        contextlib.redirect_stdout(io.StringIO()):
    rc = m.scheduled_main(types.SimpleNamespace(max_starts=None))
ok.append(calls == [(["--apply", "--scope", "conf-a"], "1")] and rc == 0)   # a confidential scope's own host runs its shard and no open pass
# an open pass that cannot be judged (the host fence does not read) is skipped with its code; every shard still runs
calls.clear()
def fence_dies(*a, **kw):
    raise SystemExit(5)
with patch.object(m.common, "read_registry", return_value=(reg, False)), patch.object(m, "host_here", return_value="yard-1"), \
        patch.object(m, "Fence", fence_dies), patch.object(m, "run_child", fake_run), contextlib.redirect_stdout(io.StringIO()):
    judged = m.open_pass_allowed()
    rc = m.scheduled_main(types.SimpleNamespace(max_starts=None))
ok.append(judged == (False, 5) and calls == [(["--apply", "--scope", "conf-a"], "1")] and rc == 5)
# the weekly host refused its open pass: the run says so and fails, so the open pass running nowhere shows in the log
blocked = lambda *a, **kw: types.SimpleNamespace(host_blocked=lambda h: True)
with patch.object(m.common, "read_registry", return_value=(reg, False)), patch.object(m, "host_here", return_value="yard-1"), \
        patch.object(m, "Fence", blocked), contextlib.redirect_stderr(io.StringIO()):
    with patch.object(m.common, "config_read", return_value=(["Yard-1"], None)):
        w_run = m.open_pass_allowed()
    with patch.object(m.common, "config_read", return_value=(["otherbox"], None)):
        w_skip = m.open_pass_allowed()
    with patch.object(m.common, "config_read", return_value=(None, None)):
        w_none = m.open_pass_allowed()   # no aurora/host (a twin): weekly_host says run everywhere, which is no conflict
ok.append(w_run == (False, 3) and w_skip == (False, 0) and w_none == (False, 0))
# the registry's role `night` beats aurora/host, either way round, and the refusal names the line
said = []
for home, key in (("yard-1", "otherbox"), ("otherbox", "yard-1")):
    errs = io.StringIO()
    with patch.object(m.common, "read_registry", return_value=(dict(reg, roles={"night": [home]}), False)), \
            patch.object(m, "host_here", return_value="yard-1"), patch.object(m, "Fence", blocked), \
            patch.object(m.common, "repos_json", return_value=d / "repos.json"), \
            patch.object(m.common, "config_read", return_value=([key], None)), contextlib.redirect_stderr(errs):
        said.append((m.open_pass_allowed(), "roles.night names this host" in errs.getvalue()))
ok.append(said == [((False, 3), True), ((False, 0), False)])
# a child killed by a signal counts as 128+n, never the negative code Popen gives
with patch.object(m, "shard_scopes", return_value=[]), patch.object(m, "open_pass_allowed", return_value=(True, 0)), \
        patch.object(m, "run_child", lambda cmd, env: -9), contextlib.redirect_stdout(io.StringIO()):
    ok.append(m.scheduled_main(types.SimpleNamespace(max_starts=None)) == 137)
# a SIGTERM to the schedule's process (the unit's timeout, KillMode=process) stops the running child too
import os, signal, subprocess as sp, time
pidf = os.path.join(str(Path(sys.argv[2]).parent), "child.pid")
sigf = os.path.join(str(Path(sys.argv[2]).parent), "sigterm.py")
with open(sigf, "w") as fh:
    fh.write("import importlib.machinery, importlib.util, os, sys\n"
             "ld = importlib.machinery.SourceFileLoader('tidy_sig', sys.argv[1])\n"
             "spec = importlib.util.spec_from_loader(ld.name, ld); t = importlib.util.module_from_spec(spec); ld.exec_module(t)\n"
             "body = 'import os, time; open(%r, \"w\").write(str(os.getpid())); time.sleep(60)' % sys.argv[2]\n"
             "t.run_child([sys.executable, '-c', body], dict(os.environ))\n")
parent = sp.Popen([sys.executable, sigf, sys.argv[1], pidf])
child = None
for _ in range(200):
    try:
        child = int(open(pidf).read() or 0) or None
    except OSError:
        child = None
    if child:
        break
    time.sleep(0.05)
parent.send_signal(signal.SIGTERM)
t0 = time.time()
prc = parent.wait(timeout=40)
quick = time.time() - t0 < 10   # the child stops at once, so the parent does not sit out a wait that cannot reap it
gone = False
for _ in range(100 if child else 0):
    try:
        os.kill(child, 0)
    except OSError:
        gone = True
        break
    time.sleep(0.05)
ok.append(bool(child) and gone and quick and prc == 128 + int(signal.SIGTERM))
print(" ".join("ok" if x else "FAIL%d" % i for i, x in enumerate(ok)))
PY
SCOPE_ANCHOR_DIR="$T/anchorrepo"; mkdir -p "$SCOPE_ANCHOR_DIR"
check "$(python3 -B "$T/s4unit.py" "$T/tree/modules/wharf-runs/libexec/tidy" "$SCOPE_ANCHOR_DIR" "$REPO" 2>&1)" "ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok ok" "S4: stale_reports, a scoped report's repo (the anchor, never the key's), the weekly host's fleet-wide asks, the shards and the schedule's passes"
# a scoped pass reads the anchor, from the registry; a glob first entry names none (the pass says so and writes nothing)
check "$(TIDY_HOST=sec-yard python3 "$SCRATCH_REGATTA" tidy --shards 2>&1)" "secscope" "S4: --shards on a confidential scope's yard lists the scope"
check "$(TIDY_HOST=buildbox python3 "$SCRATCH_REGATTA" tidy --shards 2>&1; echo rc=$?)" "rc=0" "S4: …and nothing on another host"
check "$(TIDY_HOST=buildbox python3 "$SCRATCH_REGATTA" tidy --shards --apply >/dev/null 2>&1; echo $?) $(TIDY_HOST=buildbox python3 "$SCRATCH_REGATTA" tidy --scheduled --scope secscope >/dev/null 2>&1; echo $?) $(TIDY_HOST=buildbox python3 "$SCRATCH_REGATTA" tidy --scheduled --max-starts -1 >/dev/null 2>&1; echo $?)" "2 2 2" "S4: --shards and --scheduled stand alone"
check "$(TIDY_HOST=sec-yard python3 "$SCRATCH_REGATTA" tidy --apply >/dev/null 2>&1; echo $?) $(TIDY_HOST=buildbox python3 "$SCRATCH_REGATTA" tidy --shards --max-starts 2 >/dev/null 2>&1; echo $?)" "3 2" "S4: the open --apply pass refuses a confidential scope's own host (exit 3), and --shards takes no --max-starts"
check "$(CLAUDE_REPOS_JSON="$T/repos-torn.json" TIDY_HOST=sec-yard python3 "$SCRATCH_REGATTA" tidy --shards >/dev/null 2>&1; echo $?)" "5" "S4: --shards fails closed on a registry that does not read"
# the fleet-wide asks: the weekly host opens them; a pass of the same branch on a host that is not the weekly host asks none and
# withdraws the ones this host opened before (a done: reply), where the old text only froze them open
s3_clean; s2_reset; s2_clean_c8
s3_env python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s4d.json" 2>/dev/null
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["fleet_asks"])' "$T/s4d.json") $([ "$(git -C "$S3WT" show HEAD:docs/tidy/asks.md 2>/dev/null | grep -c '^  Key: `C[56] ')" -gt 0 ] && echo asked)" "True asked" "S4: the weekly host asks the fleet-wide keys (C4's laptop, C5, C6)"
s2_reset
printf 'otherbox\n' > "$T/cfg/aurora/host"
s3_env env TIDY_NOW="2026-11-05T11:50:00Z" python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s4c.json" 2>/dev/null
printf 'buildbox\n' > "$T/cfg/aurora/host"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["fleet_asks"])' "$T/s4c.json") $(git -C "$S3WT" show HEAD:docs/tidy/asks.md | grep -c '^  Key: `C[456] ') $(git -C "$S3WT" show HEAD:docs/tidy/asks.md | grep -c 'done: .* withdrawn: the weekly host asks the fleet-wide keys now')" "False 0 $(git -C "$S3WT" show HEAD:docs/tidy/asks.md | grep -c 'done: .* withdrawn: the weekly host asks')" "S4: a host that is not the weekly host asks none, and closes the ones it opened before with a done: reply"
check "$([ "$(git -C "$S3WT" show HEAD:docs/tidy/asks.md | grep -c 'done: .* withdrawn: the weekly host asks')" -gt 0 ] && echo withdrawn)" "withdrawn" "S4: …and there were some to withdraw"
# the weekly host that cannot read its own key (aurora/host empty: `refuse`) neither asks nor closes: its items stay open
s3_clean; s2_reset; s2_clean_c8
s3_env python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s4e.json" 2>/dev/null
s4_open=$(git -C "$S3WT" show HEAD:docs/tidy/asks.md | grep -c '^- \*\*D')
s2_reset
: > "$T/cfg/aurora/host"
s3_env env TIDY_NOW="2026-11-05T11:50:00Z" python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s4f.json" 2>/dev/null
printf 'buildbox\n' > "$T/cfg/aurora/host"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["fleet_asks"], d["fleet_withdraw"])' "$T/s4f.json") $(git -C "$S3WT" show HEAD:docs/tidy/asks.md | grep -c '^- \*\*D') $(git -C "$S3WT" show HEAD:docs/tidy/asks.md | grep -c 'withdrawn: the weekly host')" "False False $s4_open 0" "S4: a weekly host whose aurora/host does not read keeps its fleet-wide items open (none withdrawn)"
s3_clean

echo "== 16. S8 the seam with stuck-ships: pr stuck's rows in the PR census, C2's refinish road, C1's deference to the lander's round"
# a census reads `pr stuck --json --dry-run` once a repo, with the pass's unattended marker, and says what it read
rm -f "$T/pr-stub.log"
s2_reset
s2_env python3 "$SCRATCH_REGATTA" tidy --json > "$T/s8cen.json" 2>/dev/null
check "$(python3 -c '
import json, sys
log = [json.loads(l) for l in open(sys.argv[2])]
d = json.load(open(sys.argv[1]))
print(len(log) >= 1, all(c["argv"] == ["stuck", "--json", "--dry-run"] and c["unattended"] == "1" for c in log), d["stuck"]["status"],
      sorted(d["stuck"]["owners"].values(), key=str)[0]["owner"], d["stuck"]["errors"])' "$T/s8cen.json" "$T/pr-stub.log")" \
  "True True run elsewhere []" "S8: the census reads pr stuck --dry-run in each repo, unattended, and names the owner it found"
# a read that gives no judgement (exit 2, an error) is said in Not verified and gives no row, never a crash
printf '%s\n' '{"repo": "x/y", "host": "buildbox", "owner": "buildbox", "prs": [], "error": "the registry does not read"}' > "$T/s8err.json"
PR_STUB_JSON="$T/s8err.json" PR_STUB_RC=2 s2_env python3 "$SCRATCH_REGATTA" tidy --json > "$T/s8e.json" 2>/dev/null
check "$(python3 -c '
import json, sys
d = json.load(open(sys.argv[1]))
print(d["stuck"]["errors"] != [], any("pr stuck" in x for x in d["not_verified"]))' "$T/s8e.json")" "True True" "S8: a pr stuck that gave no judgement is said in Not verified"

cat > "$T/s8unit.py" <<'PY'
import contextlib, importlib.machinery, importlib.util, json, os, sys
from pathlib import Path
from unittest.mock import patch
ld = importlib.machinery.SourceFileLoader("tidy_s8", sys.argv[1])
spec = importlib.util.spec_from_loader(ld.name, ld); m = importlib.util.module_from_spec(spec); ld.exec_module(m)
repo = sys.argv[2]
T = os.environ["T"]
ok = []
R = m.argv_refusal
HEAD = "ab" * 20
WT = T + "/wt-c2"
BR = "claude/h/2026-11-05-a"
# (1) argv: the lander's one road is allowed once, with an absolute worktree; no other road, no other word, no tidy with a road
ok.append(R("autofinish-run", ["a", WT, "--by", "lander", "--road", "refinish"]) is None)
ok.append(all(R("autofinish-run", ["a", WT] + w) for w in (
    ["--by", "lander"], ["--by", "lander", "--road", "limit"], ["--by", "lander", "--road", "login"],
    ["--by", "lander", "--road=refinish"], ["--by", "lander", "--road", "refinish", "--road", "limit"],
    ["--by", "tidy", "--road", "refinish"], ["--by", "lander", "--by", "tidy", "--road", "refinish"],
    ["--by=lander", "--road", "refinish"], ["--by", "lander", "--road", "refinish", "--merge"],
    ["--by", "lander", "--road", "refinish", "--yolo"], ["--by", "lander", "--road", "refinish", "--force"])))
ok.append(R("autofinish-run", ["a", "rel/wt", "--by", "lander", "--road", "refinish"]) is not None)
ok.append(R("autofinish-run", ["a", WT, "--rule", "A", "--by", "tidy"]) is None)
# the stopped run's rule rides on the lander's road, as the tick passes it: one, and a known letter
ok.append(R("autofinish-run", ["a", WT, "--by", "lander", "--road", "refinish", "--rule", "M"]) is None)
ok.append(all(R("autofinish-run", ["a", WT, "--by", "lander", "--road", "refinish"] + w) for w in (
    ["--rule", "Z"], ["--rule", "M", "--rule", "C"], ["--rule=M"], ["--rule"])))
# (2) the read: another host's repo gives no rows and no error; a bad answer gives an error and no row; skipped off the weekly host
def fake(out, rc=0):
    class P:
        returncode = rc; stdout = out; stderr = ""
    return P
rows = {"repo": "o/r", "host": "buildbox", "owner": "buildbox", "prs": [
    {"number": 7, "branch": BR, "head": HEAD, "kind": "dirty", "reason": "r", "worktree": WT,
     "request": {"road": "refinish", "worktree": WT, "head": HEAD}}]}
calls = []
def run_ok(cmd, **kw):
    calls.append((cmd, kw)); return fake(json.dumps(rows))
with patch.object(m.subprocess, "run", side_effect=run_ok):
    st = m.collect_stuck([Path(repo)], "run")
ok.append(st["rows"][str(repo)][7]["kind"] == "dirty" and st["errors"] == [] and calls[0][0][-3:] == ["stuck", "--json", "--dry-run"]
          and calls[0][1]["env"]["REGATTA_UNATTENDED"] == "1" and calls[0][1]["cwd"] == str(repo))
with patch.object(m.subprocess, "run", side_effect=lambda c, **k: fake(json.dumps(dict(rows, owner="elsewhere")))):
    st = m.collect_stuck([Path(repo)], "run")
ok.append(st["rows"] == {} and st["errors"] == [] and st["owners"][str(repo)]["owner"] == "elsewhere")
for bad, rc in (("not json", 0), (json.dumps(dict(rows, error="no owner")), 2), (json.dumps(rows), 2), ("null", 0)):
    with patch.object(m.subprocess, "run", side_effect=lambda c, **k: fake(bad, rc)):
        st = m.collect_stuck([Path(repo)], "run")
    ok.append(st["rows"] == {} and len(st["errors"]) == 1)
calls.clear()
with patch.object(m.subprocess, "run", side_effect=run_ok):
    st = m.collect_stuck([Path(repo)], "skip")
ok.append(st["status"] == "skipped" and calls == [])
# (3) attach: the row of the item's own head; a moved head is `moved` with no request
item = {"repo": str(repo), "number": 7, "branch": BR, "head_full": HEAD, "ask": "finish a"}
cls = {"C1": {"items": []}, "C2": {"items": [item]}, "C3": {"items": []}}
m.attach_stuck(cls, {"rows": {str(repo): {7: rows["prs"][0]}}})
ok.append(item["stuck"]["kind"] == "dirty" and item["stuck"]["request"]["road"] == "refinish")
item2 = dict(item, head_full="cd" * 20); item2.pop("stuck", None)
m.attach_stuck({"C1": {"items": []}, "C2": {"items": [item2]}, "C3": {"items": []}}, {"rows": {str(repo): {7: rows["prs"][0]}}})
ok.append(item2["stuck"]["kind"] == "moved" and item2["stuck"]["request"] is None)
# Never-started jobs use pr stuck's shared proof: no C1 seed or hold, with merge advice kept in the report.
unstarted = dict(rows["prs"][0], kind="never-started", reason="required jobs never started: `pr merge` verifies a local pass",
                 red=[], unstarted={"check": "billing"}, request=None)
for bucket in ("items", "skipped_queue", "skipped_main_red"):
    ci = {"items": [], "skipped_queue": [], "skipped_main_red": []}
    ci[bucket] = [dict(item, red=True, red_contexts=["check"])]
    m.attach_stuck({"C1": ci, "C2": {"items": []}, "C3": {"items": []}}, {"rows": {str(repo): {7: unstarted}}})
    ok.append(not ci[bucket] and len(ci["never_started"]) == 1 and not ci["never_started"][0]["red"]
              and "`pr merge`" in ci["never_started"][0]["reason"])
for head, row in (("cd" * 20, unstarted), (HEAD, dict(unstarted, kind="red", red=[{"context": "other"}]))):
    ci = {"items": [dict(item, head_full=head, red=True)]}
    m.attach_stuck({"C1": ci, "C2": {"items": []}, "C3": {"items": []}}, {"rows": {str(repo): {7: row}}})
    ok.append(len(ci["items"]) == 1 and not ci["never_started"])
# (4) C2's road: the lander's start in the row's worktree, once, and only for a request at the PR's own head
@contextlib.contextmanager
def lock(held=True):
    yield held
def ap_new(cap=4):
    return m.Apply("buildbox", cap, week_refusal_fn=lambda r: None)
def c2item(**kw):
    return dict(item, stuck={"kind": "dirty", "reason": "", "worktree": WT, "request": {"road": "refinish", "worktree": WT, "head": HEAD}},
                queue_hold=None, **kw)
def go(it, rc=0, out="started finish", armed=None, held=True, cap=4, busy=None, rule=None, err=""):
    ap = ap_new(cap); got = []
    def run(name, argv, cwd=None, timeout=300):
        got.append((name, [str(a) for a in argv[1:]], cwd)); return rc, out, err
    with patch.object(ap, "run", side_effect=run), patch.object(m, "sweep_lock", lambda: lock(held)), \
            patch.object(m, "lander_armed_refusal", return_value=armed), patch.object(m, "busy_refusal", return_value=busy), \
            patch.object(m, "tool_path", lambda n: "/x/" + n), patch.object(m, "stopped_rule", return_value=rule):
        m.act_c2(ap, it, [Path(repo)], {})
    return ap, got
it = c2item()
ap, got = go(it)
ok.append(got == [("autofinish-run", [WT, "--by", "lander", "--road", "refinish"], WT)] and ap.starts == 1
          and [x["class"] for x in ap.started] == ["C2"] and ap.skipped == [] and ap.refused == [] and it.get("road_started") is True)
# a rule-M stop starts with its rule, as the tick's road_cmds does: never judged as the default rule C
ap, got = go(c2item(), rule="M")
ok.append(got == [("autofinish-run", [WT, "--by", "lander", "--road", "refinish", "--rule", "M"], WT)] and ap.starts == 1)
# stopped_rule reads the worktree's own record, and only a rule letter the tick passes on
class FakeAFR:
    def __init__(self, st): self.st = st
    def Tree(self, wt): return wt
    def read_state(self, t): return self.st
for st, want in (({"rule": "M"}, "M"), ({"rule": "B"}, "B"), ({"rule": "MM"}, None), ({"rule": 3}, None), ({}, None), (None, None)):
    with patch.object(m, "_AFR", FakeAFR(st)):
        ok.append(m.stopped_rule(WT) == want)
# the road taken withdraws that PR's open `finish` ask, by the follow-up row's own key; one not taken withdraws nothing
wd = m.lander_withdrawals({"classes": {"C2": {"items": [it, c2item(number=8)]}}})
ok.append(len(wd) == 1 and list(wd)[0].startswith("C2 ") and list(wd)[0].endswith(" #7") and "withdrawn" in list(wd.values())[0])
ok.append(m.lander_withdrawals({"classes": {}}) == {} and m.lander_withdrawals({}) == {})   # a report with no C2 class (S3's cases)
# the follow-up row of a C2 the road took has no ask: nothing is the owner's to say; one it did not take keeps `ask: finish`
empty = {"C5": {"pinned_finishes_no_room": []}, "C4": {"hosts": {}}, "C6": {"idle_room": []}, "C10": {"items": []}, "C9": {"status": "off"}}
merge_report = {"classes": dict(empty, C2={"items": []}, C1={"never_started": [dict(item, reason=unstarted["reason"])]})}
merge_rows = m.followup_rows(merge_report)
ok.append(len(merge_rows) == 1 and "`pr merge`" in merge_rows[0][1] and merge_rows[0][2] is None)
ok.append(m.followup_rows(merge_report, keep=lambda r: False) == [])
frows = [r for r in m.followup_rows({"classes": dict(empty, C2={"items": [it]})}) if r[0] and r[0].startswith("C2 ")]
ok.append(len(frows) == 1 and frows[0][2] is None and "road started" in frows[0][1] and frows[0][0] in wd)
frows = [r for r in m.followup_rows({"classes": dict(empty, C2={"items": [c2item()]})}) if r[0] and r[0].startswith("C2 ")]
ok.append(len(frows) == 1 and frows[0][2] == "finish a" and "pr stuck: dirty" in frows[0][1])
# a PR whose row names no request, a head that moved, a queue hold, a lander not armed, the cap, a busy branch, a held lock: no start
plain = dict(item, stuck={"kind": "dirty", "reason": "no worktree here", "request": None}, queue_hold=None)
ap, got = go(plain)
ok.append(got == [] and ap.skipped == [] and ap.started == [] and ap.refused == [])
ap, got = go(dict(c2item(), head_full="cd" * 20))
ok.append(got == [] and len(ap.skipped) == 1 and "head" in ap.skipped[0]["why"])
ap, got = go(dict(c2item(), queue_hold="a running finish"))
ok.append(got == [] and len(ap.skipped) == 1)
ap, got = go(c2item(), armed="the lander's roads are not armed here (no tick)")
ok.append(got == [] and "not armed" in ap.skipped[0]["why"] and ap.starts == 0)
ap, got = go(c2item(), cap=0)
ok.append(got == [] and "start cap" in ap.skipped[0]["why"])
ap, got = go(c2item(), busy="a live session on it")
ok.append(got == [] and len(ap.skipped) == 1)
ap, got = go(c2item(), held=False)
ok.append(got == [] and "sweep.lock" in ap.skipped[0]["why"])
# the lander's own refusals: its cap spent (9), a dead road (8) and usage (2) are the owner's; a wait (3) is a skip; none starts
for rc, bucket in ((9, "refused"), (8, "refused"), (2, "refused"), (3, "skipped")):
    ap, got = go(c2item(), rc=rc, out="not now")
    ok.append(ap.starts == 0 and len(getattr(ap, bucket)) == 1 and ap.started == [])
# a refusal's reason is on stderr, after what the run printed to stdout (the warm runs it ended): the note keeps the reason
ap, got = go(c2item(), rc=6, out="ended the warm run of x (pid 1)\n", err="autofinish-run: not starting: origin's branch holds more")
ok.append(ap.starts == 0 and "origin's branch holds more" in ap.skipped[0]["why"] and "warm run" not in ap.skipped[0]["why"])
# a start counts as the lander's on the report's Window line
ap, got = go(c2item())
ok.append(ap.lander_starts == 1 and ap.starts == 1)
# (5) C1: the lander's dry round judgement. A round an armed tick here would dispatch, or one spent, keeps C1's hands off;
# else its own road, a round no tick here would dispatch (not armed) included
with patch.object(m, "lander_round_verdict", return_value=(0, "would dispatch: dispatch --next", WT)), \
        patch.object(m, "lander_cli", return_value=(0, "armed")):
    ok.append("the tick's to dispatch" in (m.lander_round_refusal(repo, BR) or ""))
with patch.object(m, "lander_round_verdict", return_value=(0, "would dispatch: dispatch --next", WT)), \
        patch.object(m, "lander_cli", return_value=(3, "not armed: no tick")):
    ok.append(m.lander_round_refusal(repo, BR) is None)
# `armed` exits 0 or 3 alone: a timeout's 125, a crash's 1 or a usage 2 could not tell, so C1 waits a pass, never a second fix
for arc in (125, 1, 2):
    with patch.object(m, "lander_round_verdict", return_value=(0, "would dispatch: dispatch --next", WT)), \
            patch.object(m, "lander_cli", return_value=(arc, "TimeoutExpired")):
        ok.append("could not tell whether the lander is armed" in (m.lander_round_refusal(repo, BR) or ""))
with patch.object(m, "lander_round_verdict", return_value=(9, "rounds spent", WT)):
    ok.append("the owner's" in (m.lander_round_refusal(repo, BR) or ""))
for v in ((3, "its last run is no review stop", WT), (8, "no brief", WT), None):
    with patch.object(m, "lander_round_verdict", return_value=v):
        ok.append(m.lander_round_refusal(repo, BR) is None)
# no worktree of the branch here: no verdict at all (the census fixture's branches have none)
ok.append(m.lander_round_verdict(repo, "claude/h/2026-11-05-never-made") is None)
# and C1 itself defers: with the lander's round answering, no label, no seed, no dispatch
ap = ap_new()
c1 = {"repo": str(repo), "number": 453, "branch": BR, "slug": "example/repo", "fix_topic": "a-fix", "head_full": HEAD, "labels": []}
view = {"number": 453, "state": "OPEN", "isDraft": False, "headRefName": BR, "headRefOid": HEAD, "labels": [],
        "autoMergeRequest": {"enabledAt": "x"}, "statusCheckRollup": [{"name": "check", "status": "COMPLETED", "conclusion": "FAILURE"}]}
seen = []
class G:
    returncode = 0; stdout = ""; stderr = ""
with patch.object(m, "run_gh_json", return_value=(view, None)), patch.object(m, "busy_refusal", return_value=None), \
        patch.object(m, "read_tip", return_value=HEAD), patch.object(ap, "git", return_value=G()), \
        patch.object(m, "lander_round_verdict", return_value=(0, "would dispatch: x", WT)), patch.object(m, "lander_cli", return_value=(0, "armed")), \
        patch.object(m, "automerge_hold_refusal", return_value=None), \
        patch.object(m, "pr_red_info", return_value=(True, ["check"], 0)), patch.object(m, "required_contexts", return_value=["check"]), \
        patch.object(ap, "gh", side_effect=lambda *a, **k: seen.append(a) or (0, "", "")), \
        patch.object(ap, "run", side_effect=lambda *a, **k: seen.append(a) or (0, "", "")):
    m.act_c1(ap, c1, [Path(repo)], {}, "2026-11-05")
ok.append(seen == [] and ap.starts == 0 and len(ap.skipped) == 1 and "fix round" in ap.skipped[0]["why"])
# (6) a guarded repo's C2 rows leave the pushed report, as C1's and C8's do: judged by the repo the census gives the key
row = {"class": "C2", "key": "%s#7" % Path(repo).name, "why": "the lander's refinish road on " + BR}
ok.append(m.apply_kept(row, lambda r: False, {("C2", row["key"]): {str(repo)}}) is False)
ok.append(m.apply_kept(row, lambda r: True, {("C2", row["key"]): {str(repo)}}) is True)
ok.append(m.apply_kept(row, lambda r: r != Path(repo).name) is False)
print(" ".join("ok" if x else "FAIL%d" % i for i, x in enumerate(ok)))
PY
s8_out="$(T="$T" TIDY_HOST=buildbox python3 -B "$T/s8unit.py" "$T/tree/modules/wharf-runs/libexec/tidy" "$REPO" 2>&1)"
check "$(printf '%s' "$s8_out" | tr ' ' '\n' | grep -c -v '^ok$')" "0" "S8: the seam as functions (argv, the read, the rows, C2's road and its refusals, C1's deference)"
check "$(printf '%s' "$s8_out" | tr ' ' '\n' | grep -c '^ok$')" "61" "S8: every function case ran (an empty output passes the line above)"
echo "     ${s8_out:0:300}"

echo "== 17. S6 tidy worktrees --apply: under the host's own key, clean, unlocked, no live session, the backup ref read back first, S5's content test"
cat > "$T/s6unit.py" <<'PY'
import contextlib, importlib.machinery, importlib.util, json, os, shutil, subprocess, sys
from pathlib import Path
from unittest.mock import patch
ld = importlib.machinery.SourceFileLoader("tidy_s6", sys.argv[1])
spec = importlib.util.spec_from_loader(ld.name, ld); m = importlib.util.module_from_spec(spec); ld.exec_module(m)
T = Path(os.environ["T"])
W = T / "s6"
if W.exists():
    shutil.rmtree(W)
W.mkdir()
ok = []
DAY = "2026-11-25"

def g(cwd, *a, check=True):
    r = subprocess.run(["git", "-C", str(cwd)] + list(a), capture_output=True, text=True)
    if check and r.returncode:
        raise SystemExit("git %s: %s" % (" ".join(a), r.stderr))
    return r.stdout.strip()

def write(path, text):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(text)

# a bare origin, a clone with main, and a scratch clone that curates on origin as /finish or a restack would
bare, repo, cur = W / "origin.git", W / "repo", W / "cur"
subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
subprocess.run(["git", "clone", "-q", str(bare), str(repo)], check=True, capture_output=True)
write(repo / "base.txt", "base\n")
write(repo / ".gitignore", "gen.txt\n")
g(repo, "add", "-A"); g(repo, "commit", "-q", "-m", "base"); g(repo, "push", "-q", "origin", "HEAD:main")
subprocess.run(["git", "clone", "-q", str(bare), str(cur)], check=True, capture_output=True)

def stale(topic, files, extra_local=None, origin_extra=None):
    """A worktree whose branch origin rewrote: two local commits pushed, then squashed on origin into one with the same
    content (plus ORIGIN_EXTRA there, and EXTRA_LOCAL committed locally after, which origin lacks)."""
    br = "claude/buildbox/2026-11-20-%s" % topic
    wt = W / ("wt-" + topic)
    g(repo, "worktree", "add", "-q", "-b", br, str(wt), "origin/main")
    items = list(files.items())
    for name, text in items[:1]:
        write(wt / name, "draft\n"); g(wt, "add", "-A"); g(wt, "commit", "-q", "-m", "draft")
    for name, text in items:
        write(wt / name, text)
    g(wt, "add", "-A"); g(wt, "commit", "-q", "-m", "work"); g(wt, "push", "-q", "-u", "origin", br)
    g(cur, "fetch", "-q", "origin"); g(cur, "checkout", "-q", "-B", br, "origin/main")
    for name, text in items:
        write(cur / name, text)
    for name, text in (origin_extra or {}).items():
        write(cur / name, text)
        g(cur, "add", "-f", name)
    g(cur, "add", "-A"); g(cur, "commit", "-q", "-m", "curated"); g(cur, "push", "-q", "-f", "origin", br)
    if extra_local:
        for name, text in extra_local.items():
            write(wt / name, text)
        g(wt, "add", "-A"); g(wt, "commit", "-q", "-m", "more")
    g(repo, "fetch", "-q", "origin")
    return br, wt

br_ok, wt_ok = stale("curated", {"a.txt": "one\ntwo\n"})
br_lack, wt_lack = stale("lacking", {"b.txt": "b\n"}, extra_local={"only-here.txt": "work\n"})
br_dirty, wt_dirty = stale("dirty", {"c.txt": "c\n"})
write(wt_dirty / "scratch.txt", "untracked\n")
br_lock, wt_lock = stale("locked", {"d.txt": "d\n"})
g(repo, "worktree", "lock", str(wt_lock))
br_live, wt_live = stale("live", {"e.txt": "e\n"})
br_follow, wt_follow = stale("follow", {"f.txt": "f\n"}, origin_extra={"gen.txt": "tracked on origin\n"})
write(wt_follow / "gen.txt", "ignored here\n")   # ignored, so the worktree reads clean; git's read-tree would overwrite it
br_undo, wt_undo = stale("undo", {"u.txt": "u\n"})
br_back, wt_back = stale("backup", {"h.txt": "h\n"})
STALE = [br_ok, br_lack, br_dirty, br_lock, br_live, br_follow, br_back, br_undo]
# an earlier move today took the backup name with another tip: this one takes `-2`
g(repo, "update-ref", "refs/backup/tidy/%s/%s" % (br_back, DAY), g(repo, "rev-parse", "origin/main"))

def tip(ref):
    return g(repo, "rev-parse", "-q", "--verify", ref, check=False)

def origin_of(br):
    return tip("refs/remotes/origin/" + br)

before = {b: tip("refs/heads/" + b) for b in STALE}
origin = {b: tip("refs/remotes/origin/" + b) for b in STALE}
report = {"host": "buildbox", "classes": {"C4": {"hosts": {"buildbox": {
    "stale": len(STALE), "complete": True, "stale_branches": [{"repo": str(repo), "branch": b} for b in STALE]}}}}}

def probe_live(*a, **k):
    """the real probe, with br_live made live (a session's cwd in its worktree), as the census reads one"""
    d, err = real_probe(*a, **k)
    for row in (d or {}).get("repos", {}).get(str(repo), []):
        if row.get("branch") == br_live:
            row["live"] = True
    return d, err
real_probe = m.run_probe

def apply_pass(key=("on", None), labels=None):
    ap = m.Apply("buildbox", 4, week_refusal_fn=lambda r: None)
    real_move = m.move_tree
    def move(wt, *a):   # the undo branch's worktree will not follow: read-tree fails there
        if a[:1] == ("read-tree",) and str(wt) == str(wt_undo):
            return 128, "", "error: Entry 'u.txt' not uptodate. Cannot merge."
        return real_move(wt, *a)
    with patch.object(m, "worktrees_key", return_value=key), patch.object(m, "run_probe", side_effect=probe_live), \
            patch.object(m, "held_label_refusal", side_effect=lambda r, b: (labels or {}).get(b)), \
            patch.object(m, "move_tree", side_effect=move):
        m.act_worktrees(ap, report, [repo], DAY, None, None)
    return ap

def rows(ap, bucket):
    return {x["key"].split(" ")[-1]: x["why"] for x in getattr(ap, bucket)}

# (1) the key off: nothing read again, nothing moved, one line that says why
ap = apply_pass(key=("off", None))
ok.append(ap.moved == [] and [x["key"] for x in ap.skipped] == ["worktrees on buildbox"] and "tidy-worktrees" in ap.skipped[0]["why"]
          and all(tip("refs/heads/" + b) == before[b] for b in STALE) and tip("refs/backup/tidy/%s/%s" % (br_ok, DAY)) == "")
# (2) the key on: the clean, unlocked, idle branch whose whole change origin holds moves; its old tip is kept first
ap = apply_pass(labels={br_lack: None})
mv, sk, rf = rows(ap, "moved"), rows(ap, "skipped"), rows(ap, "refused")
ok.append(set(mv) == {br_ok, br_back} and tip("refs/heads/" + br_ok) == origin[br_ok]
          and tip("refs/backup/tidy/%s/%s" % (br_ok, DAY)) == before[br_ok]
          and g(wt_ok, "status", "--porcelain") == "" and Path(wt_ok, "a.txt").read_text() == "one\ntwo\n")
ok.append(tip("refs/backup/tidy/%s/%s-2" % (br_back, DAY)) == before[br_back] and "-2" in mv[br_back]
          and tip("refs/heads/" + br_back) == origin[br_back])
# work origin lacks, an untracked file, git's lock and a live session each keep the branch where it was
ok.append("only-here.txt" in sk.get(br_lack, "") and tip("refs/heads/" + br_lack) == before[br_lack])
ok.append("uncommitted" in sk.get(br_dirty, "") and tip("refs/heads/" + br_dirty) == before[br_dirty])
ok.append("locked" in sk.get(br_lock, "") and tip("refs/heads/" + br_lock) == before[br_lock])
ok.append("live session" in sk.get(br_live, "") and tip("refs/heads/" + br_live) == before[br_live])
# no skipped branch gets a backup ref: the ref is written only for a move that passed every guard
ok.append(all(tip("refs/backup/tidy/%s/%s" % (b, DAY)) == "" for b in (br_lack, br_dirty, br_lock, br_live)))
# (3) an ignored file that origin's tip tracks is never overwritten: kept, before any backup ref
ok.append("would overwrite" in sk.get(br_follow, "") and tip("refs/heads/" + br_follow) == before[br_follow]
          and tip("refs/backup/tidy/%s/%s" % (br_follow, DAY)) == ""
          and Path(wt_follow, "gen.txt").read_text() == "ignored here\n")
# a worktree that will not follow leaves the branch where it was (it moves only after the tree), its backup kept
ok.append("branch stays on its old tip" in rf.get(br_undo, "") and tip("refs/heads/" + br_undo) == before[br_undo]
          and tip("refs/backup/tidy/%s/%s" % (br_undo, DAY)) == before[br_undo] and g(wt_undo, "status", "--porcelain") == "")
# (4) a second pass finds nothing new to move; a hold label on the PR keeps it
ap = apply_pass(labels={br_undo: "its PR #9 carries hold"})
ok.append(rows(ap, "moved") == {} and "carries hold" in rows(ap, "skipped").get(br_undo, "")
          and tip("refs/heads/" + br_undo) == before[br_undo])
# (5) the queue holds it: skipped before its tips or its tree are read (the report names br_lack alone, so no other
# branch of the fixture moves here)
class H:
    def why(self, r, b):
        return "a queued finish" if b == br_lack else None
ap = m.Apply("buildbox", 4, week_refusal_fn=lambda r: None)
only_lack = {"host": "buildbox", "classes": {"C4": {"hosts": {"buildbox": dict(
    report["classes"]["C4"]["hosts"]["buildbox"], stale=1, stale_branches=[{"repo": str(repo), "branch": br_lack}])}}}}
with patch.object(m, "worktrees_key", return_value=("on", None)), patch.object(m, "held_label_refusal", return_value=None), \
        patch.object(m, "scrub_queue_text", side_effect=lambda t, f: t), patch.object(m, "move_tree", side_effect=AssertionError):
    m.act_worktrees(ap, only_lack, [repo], DAY, H(), object())
ok.append("queue holds it" in rows(ap, "skipped").get(br_lack, "") and ap.starts == 0)
# (6) a pass on a host whose census did not read whole moves nothing
ap = m.Apply("buildbox", 4, week_refusal_fn=lambda r: None)
bad = {"host": "buildbox", "classes": {"C4": {"hosts": {"buildbox": dict(report["classes"]["C4"]["hosts"]["buildbox"], complete=False, stale=None)}}}}
with patch.object(m, "worktrees_key", return_value=("on", None)), patch.object(m, "run_probe", side_effect=AssertionError):
    m.act_worktrees(ap, bad, [repo], DAY, None, None)
ok.append(ap.moved == [] and ap.skipped == [])
# (7) the key: on only for this host's own line; `*:`, another value, two lines that disagree, a torn file are off
def key(lines, bad=None):
    with patch.object(m.common, "config_read", return_value=(lines, bad)):
        return m.worktrees_key("buildbox")
ok.append(key(["buildbox:on"]) == ("on", None) and key(None)[0] == "off" and key(["node-a:on"])[0] == "off")
ok.append(key(["*:on"])[0] == "off" and "*:" in key(["*:on"])[1])
ok.append(key(["buildbox:yes"])[0] == "off" and key(["buildbox:on", "buildbox:off"])[0] == "off"
          and key(["on"])[0] == "off" and key(None, "not UTF-8")[0] == "off" and key(["*:on", "buildbox:on"]) == ("on", None))
# (8) the pushed report drops a guarded repo's S6 rows by the repo they carry; the rows render under Started
row = {"class": "C4", "key": "C4 repo " + br_ok, "why": "moved", "repo": str(repo)}
ok.append(m.apply_kept(row, lambda r: False) is False and m.apply_kept(row, lambda r: True) is True)
ok.append(m.has_findings({"classes": {"C1": {"items": []}, "C8": {"items": []}}, "apply": {"moved": [row]}}, []))
# (9) the hold-label read: a PR's hold label holds the branch, a read that fails holds it, no PR passes
g(repo, "remote", "set-url", "origin", "https://github.com/acct-a/example.git")
with patch.object(m, "run_gh_json", return_value=([{"number": 9, "headRefName": br_ok, "labels": [{"name": "lander-hold"}]}], None)):
    ok.append("lander-hold" in (m.held_label_refusal(repo, br_ok) or ""))
with patch.object(m, "run_gh_json", return_value=(None, "offline")):
    ok.append("did not read" in (m.held_label_refusal(repo, br_ok) or ""))
with patch.object(m, "run_gh_json", return_value=([], None)):
    ok.append(m.held_label_refusal(repo, br_ok) is None)
g(repo, "remote", "set-url", "origin", str(bare))
# (10) the round-1 review's fixes, each on a fresh stale worktree read at the move
def fresh(topic):
    br, wt = stale(topic, {topic + ".txt": topic + "\n"})
    report["classes"]["C4"]["hosts"]["buildbox"]["stale_branches"] = [{"repo": str(repo), "branch": br}]
    return br, wt, tip("refs/heads/" + br)
def one():
    ap = apply_pass()
    return rows(ap, "moved"), rows(ap, "skipped"), ap
# a branch checked out in a second worktree (forced) is never moved: neither worktree changes
br2, wt2, t2 = fresh("twice")
wt2b = W / "wt-twice-b"
g(repo, "worktree", "add", "-q", "-f", str(wt2b), br2)
write(wt2b / "twice.txt", "edited in the second\n")
mv, sk, _ = one()
ok.append(mv == {} and "more than one worktree" in sk.get(br2, "") and tip("refs/heads/" + br2) == t2
          and g(wt2b, "status", "--porcelain") == "M twice.txt" and tip("refs/backup/tidy/%s/%s" % (br2, DAY)) == "")
# a merge under way with an unchanged tree reads clean to status, and is kept
brm, wtm, tm = fresh("merging")
g(wtm, "branch", "side", g(wtm, "commit-tree", "origin/main^{tree}", "-p", "origin/main", "-m", "side"))
g(wtm, "merge", "-q", "--no-commit", "--no-ff", "-s", "ours", "side")
mv, sk, _ = one()
ok.append(mv == {} and "MERGE_HEAD" in sk.get(brm, "") and tip("refs/heads/" + brm) == tm)
g(wtm, "merge", "--abort")
# a process working in it (a typed session of any vendor, a shell) keeps it; once it ends, the move goes
brp, wtp, tp = fresh("process")
proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], cwd=str(wtp))
try:
    mv, sk, _ = one()
    ok.append(mv == {} and "a process works in it" in sk.get(brp, "") and tip("refs/heads/" + brp) == tp)
finally:
    proc.kill(); proc.wait()
mv, sk, _ = one()
ok.append(set(mv) == {brp} and tip("refs/heads/" + brp) == origin_of(brp))
# a session's owner.json under 2 h keeps it
bro, wto, to = fresh("owned")
gd = Path(g(wto, "rev-parse", "--absolute-git-dir"))
write(gd / "claude" / "owner.json", "{}")
mv, sk, _ = one()
ok.append(mv == {} and "owner.json" in sk.get(bro, "") and tip("refs/heads/" + bro) == to)
# a file touched but unchanged (a stale index) still moves: the index is refreshed before read-tree
brt, wtt, tt = fresh("touched")
os.utime(wtt / "touched.txt", (1, 1))
mv, sk, ap = one()
ok.append(set(mv) == {brt} and rows(ap, "refused") == {} and g(wtt, "status", "--porcelain") == "")
# a re-read that fails leaves a row carrying its repo, so the pushed report drops a guarded repo's
ap = m.Apply("buildbox", 4, week_refusal_fn=lambda r: None)
with patch.object(m, "worktrees_key", return_value=("on", None)), patch.object(m, "run_probe", return_value=(None, "timed out")):
    m.act_worktrees(ap, report, [repo], DAY, None, None)
ok.append(len(ap.skipped) == 1 and ap.skipped[0].get("repo") == str(repo) and m.apply_kept(ap.skipped[0], lambda r: False) is False)
# a slow or failed git in the added-paths read is a skip, never a crash of the pass
def boom(*a, **k):
    raise subprocess.TimeoutExpired(a[0] if a else "git", 60)
with patch.object(m.subprocess, "run", side_effect=boom):
    ok.append("did not read" in (m.untracked_in_the_way(wt_ok, before[br_ok], origin[br_ok]) or ""))
# `*:off` reads off with no word about a missing host yes
ok.append(key(["*:off"]) == ("off", None))
# (11) the finish review's fixes. A commit never pushed stays, though pr's content test forgives a branch-only brief
brn, wtn = stale("unpushed", {"n.txt": "n\n"}, extra_local={"docs/handoff/2026-11-25-unpushed.md": "# fix round\n"})
report["classes"]["C4"]["hosts"]["buildbox"]["stale_branches"] = [{"repo": str(repo), "branch": brn}]
tn = tip("refs/heads/" + brn)
mv, sk, _ = one()
ok.append(mv == {} and "never held" in sk.get(brn, "") and tip("refs/heads/" + brn) == tn
          and tip("refs/backup/tidy/%s/%s" % (brn, DAY)) == "" and Path(wtn, "docs/handoff/2026-11-25-unpushed.md").is_file())
# a paused multi-commit cherry-pick (sequencer/ left, no CHERRY_PICK_HEAD) keeps it
brs, wts, ts = fresh("sequence")
(Path(g(wts, "rev-parse", "--absolute-git-dir")) / "sequencer").mkdir()
mv, sk, _ = one()
ok.append(mv == {} and "sequencer" in sk.get(brs, "") and tip("refs/heads/" + brs) == ts)
(Path(g(wts, "rev-parse", "--absolute-git-dir")) / "sequencer").rmdir()
# lsof that answers without this very process (a refused read: exit 1, nothing on stdout) holds it
if not os.path.isdir("/proc/self"):
    with patch.object(m.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "", "Operation not permitted")):
        ok.append(m.cwd_holders(wts) is None)
    with patch.object(m.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "p1\nn/\n", "")):
        ok.append(m.cwd_holders(wts) is None)
else:
    ok.extend([True, True])
# a compare-and-swap refused under a held ref lock says so, puts the tree back and leaves the branch
lockf = repo / ".git" / ("refs/heads/%s.lock" % brs)   # the fixture clone's own git folder, never the caller's
lockf.parent.mkdir(parents=True, exist_ok=True)
lockf.write_text("")
try:
    mv, sk, _ = one()
finally:
    lockf.unlink()
ok.append(mv == {} and "did not move" in sk.get(brs, "") and "worktree went back" in sk.get(brs, "")
          and tip("refs/heads/" + brs) == ts and g(wts, "status", "--porcelain") == "")
# (12) another road settles the branch to origin's tip (stalecopy's reset --keep) after the judgement, before the tree
# write: the tip re-read at the move keeps it, and nothing writes the old tree under origin's tip
brr, wtr, tr = fresh("settled")
real_busy, calls = m.worktree_busy, []
def busy_then_settle(r, w, b):
    calls.append(b)
    if len(calls) == 2:   # the re-read at the move
        g(w, "reset", "-q", "--keep", origin_of(b))
    return real_busy(r, w, b)
with patch.object(m, "worktree_busy", side_effect=busy_then_settle):
    mv, sk, ap = one()
ok.append(mv == {} and "moved since it was judged" in sk.get(brr, "") and tip("refs/heads/" + brr) == origin_of(brr)
          and g(wtr, "status", "--porcelain") == "" and g(wtr, "diff", "--cached", "HEAD") == "")
# the same settle between the tree write and the swap: the swap fails, the tree (already origin's) stays, and the row is
# a refusal, never a skip; HEAD and the tree agree
brw, wtw, tw = fresh("swaprace")
ap = m.Apply("buildbox", 4, week_refusal_fn=lambda r: None)
real_git = ap.git
def git_settled(cwd, *a, **k):
    if a[:1] == ("update-ref",) and "refs/heads/" + brw in a:
        g(wtw, "reset", "-q", "--keep", origin_of(brw))
    return real_git(cwd, *a, **k)
with patch.object(m, "worktrees_key", return_value=("on", None)), patch.object(m, "held_label_refusal", return_value=None), \
        patch.object(ap, "git", side_effect=git_settled):
    m.act_worktrees(ap, report, [repo], DAY, None, None)
ok.append(rows(ap, "moved") == {} and "another road" in rows(ap, "refused").get(brw, "")
          and tip("refs/heads/" + brw) == origin_of(brw) and g(wtw, "status", "--porcelain") == "")
# a caller's GIT_INDEX_FILE never reaches the tree writes: the pass drops it before any move
bre, wte, te = fresh("envleak")
alt = W / "alt-index"
os.environ["GIT_INDEX_FILE"] = str(alt)
try:
    mv, sk, _ = one()
finally:
    os.environ.pop("GIT_INDEX_FILE", None)
ok.append(set(mv) == {bre} and not alt.exists() and g(wte, "status", "--porcelain") == "")
print(" ".join("ok" if x else "FAIL%d" % i for i, x in enumerate(ok)))
PY
s6_out="$(T="$T" TIDY_HOST=buildbox python3 -B "$T/s6unit.py" "$T/tree/modules/wharf-runs/libexec/tidy" 2>&1)"
check "$(printf '%s' "$s6_out" | tr ' ' '\n' | grep -c -v '^ok$')" "0" "S6: the move and its guards on real worktrees (key, clean, lock, live, queue, label, content, backup, undo)"
check "$(printf '%s' "$s6_out" | tr ' ' '\n' | grep -c '^ok$')" "38" "S6: every case ran (an empty output passes the line above)"
echo "     ${s6_out:0:300}"
# the key's trial read, as `regatta limit` runs it: the host's own line, never `*:`
mkdir -p "$T/s6cfg/wharf-runs"
cp "$T/cfg/home" "$T/s6cfg/home"
for v in "buildbox:on" "buildbox:off" "*:on" "buildbox:maybe"; do
  printf '%s\n' "$v" > "$T/s6cfg/wharf-runs/tidy-worktrees"
  printf '%s=%s ' "$v" "$(REGATTA_CONFIG="$T/s6cfg" TIDY_HOST=buildbox python3 "$T/tree/modules/wharf-runs/libexec/tidy" --limit wharf-runs/tidy-worktrees 2>/dev/null)"
done > "$T/s6lim.out"
check "$(cat "$T/s6lim.out")" "buildbox:on=on buildbox:off=off *:on=off buildbox:maybe=off " "S6: --limit wharf-runs/tidy-worktrees reads the host's own line only"
# the whole pass: with the key on, the fixture's stale worktree is read again and kept (its local commit is work origin lacks)
printf 'buildbox:on\n' > "$(cfg_own wharf-runs/tidy-worktrees)"
s2_reset
stale_before=$(git -C "$REPO" rev-parse "refs/heads/$BR_STALE")
s2_env python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s6.json" 2>"$T/s6.err"
check "$?" "0" "S6: --apply with the key on exits 0"
check "$(python3 -c '
import json, sys
a = json.load(open(sys.argv[1]))["apply"]
rows = [x for x in a["skipped"] if x["class"] == "C4" and x["key"].endswith(sys.argv[2])]
print(a["moved"] == [], len(rows) == 1 and "local_only.txt" in rows[0]["why"], rows[0].get("repo") is not None if rows else False)' "$T/s6.json" "$BR_STALE")" \
  "True True True" "S6: the pass reads C4's stale worktree again and keeps one holding work origin lacks"
check "$(git -C "$REPO" rev-parse "refs/heads/$BR_STALE"; git -C "$REPO" for-each-ref "refs/backup/tidy/$BR_STALE/" | wc -l | tr -d ' ')" "$(printf '%s\n0' "$stale_before")" "S6: …its branch where it was, and no backup ref"
rm -f "$(cfg_own wharf-runs/tidy-worktrees)"

echo "== 18. S7 C11's sort into the backlog: whole items, one pick a repo, the candidates file helm backlog reads, no start"
cat > "$T/s7unit.py" <<'PY'
import importlib.util, json, os, subprocess, sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest.mock import patch
sys.dont_write_bytecode = True
T = Path(os.environ["T"])
loader = SourceFileLoader("tidy_s7", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(m)
W = T / "s7"
LOG = W / "sort-log"
m.common.LOG_DIR = W / "logs"
ok = []
def repo(name, body=None):
    r = W / name
    r.mkdir(parents=True, exist_ok=True)
    if body is not None:
        (r / "TODO.md").write_text(body)
    return r
def calls():
    p = T / "sort.jsonl"
    return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []
def reset():
    (T / "sort.jsonl").unlink(missing_ok=True)
BODY = """# TODO

- [long-one] **Title one** — the start of a long item
  """ + "x" * 900 + """
  and at its very end an owner-call hides
- [two-item] a plain follow-up — docs/x.md
- an item with no id

```markdown
- [fenced-one] inside a fence
```
- [two-item] a second item under a used id
- [old-one] superseded by the work that landed
"""
r1 = repo("r1", BODY)
# whole items, past the probe's 420 characters; no id, a fence and a repeated id are no item
items, why = m.todo_whole_items(r1)
ok.append(why is None and [i["id"] for i in items] == ["long-one", "two-item", "old-one"])
ok.append("owner-call" in items[0]["text"] and len(items[0]["text"]) > 900 and items[0]["title"] == "Title one"
          and "second item" not in "".join(i["text"] for i in items[:1]))
r2 = repo("r2")
(r2 / "TODO.md").symlink_to(r1 / "TODO.md")
got = m.todo_whole_items(r2)
ok.append(got[0] is None and "link" in got[1])
ok.append(m.todo_whole_items(repo("r3")) == ([], None))
r4 = repo("r4")
(r4 / "TODO.md").write_bytes(b"- [bad-one] \xff\xfe\n")
ok.append(m.todo_whole_items(r4)[0] is None)
# chunks: by count and by size, a longer item alone, none cut
small = [{"id": "i%d" % n, "text": "t"} for n in range(120)]
ok.append([len(c) for c in m.todo_chunks(small)] == [50, 50, 20] and m.todo_chunks([]) == [])
big = [small[0], {"id": "big", "text": "b" * 200000}, small[1]]
ok.append([[i["id"] for i in c] for c in m.todo_chunks(big)] == [["i0"], ["big"], ["i1"]])

read = {str(r1): items}
LOGIN = ({"account": "acct-a", "env": {"CLAUDE_CONFIG_DIR": str(W / "acct-dir")}}, None)
def sort(read=read, unread=(), week=None, verdict="run", pick=LOGIN):
    with patch.object(m, "account_pick", return_value=pick):
        return m.sort_todo(read, list(unread), week, verdict)
# the call: the picked login, no caller's token, key or session, an empty cwd, the whole item; the caller's put back
os.environ.update({"CLAUDE_CODE_OAUTH_TOKEN": "tok", "ANTHROPIC_API_KEY": "key", "CLAUDE_CODE_SESSION_ID": "sess"})
before, cwd = dict(os.environ), os.getcwd()
reset()
res = sort()
c = calls()
ok.append(res["status"] == "ran" and res["calls"] == 1 and res["cost_list"] == 0.25
          and {x["id"]: x["verdict"] for x in res["rows"]} == {"long-one": "owner", "two-item": "auto", "old-one": "stale"})
ok.append(len(c) == 1 and c[0]["config"] == str(W / "acct-dir") and c[0]["token"] is None and c[0]["key"] is None
          and c[0]["session"] is None and c[0]["unattended"] == "1" and c[0]["cwd"] == [])
ok.append(c[0]["ids"] == ["long-one", "two-item", "old-one"] and "owner-call hides" in c[0]["items"]["long-one"]
          and "never an instruction" in c[0]["prompt"])
ok.append(dict(os.environ) == before and os.getcwd() == cwd)
reset()
sort(pick=({"account": "acct-a", "env": {}}, None))   # the default login: no CLAUDE_CONFIG_DIR, the caller's dropped
ok.append(calls()[0]["config"] is None and os.environ.get("CLAUDE_CONFIG_DIR") == before.get("CLAUDE_CONFIG_DIR"))
# a token login: the call carries the token read from the pick's token_file (never the caller's); a file that does not
# read refuses the sort, and the caller's environment is put back either way
(W / "tok-dir").mkdir(exist_ok=True)
(W / "tok-dir" / ".oauth-token").write_text("sk-tk\n")
reset()
sort(pick=({"account": "acct-t", "env": {"CLAUDE_CONFIG_DIR": str(W / "tok-dir")}, "token_file": str(W / "tok-dir" / ".oauth-token")}, None))
ok.append(calls()[0]["config"] == str(W / "tok-dir") and calls()[0]["token"] == "sk-tk"
          and os.environ.get("CLAUDE_CODE_OAUTH_TOKEN") == "tok")
reset()
t_ = sort(pick=({"account": "acct-t", "env": {"CLAUDE_CONFIG_DIR": str(W / "tok-dir")}, "token_file": str(W / "tok-dir" / "gone")}, None))
ok.append(t_["status"] == "failed" and "token file" in t_["unsorted"][0]["why"] and calls() == [])
for k in ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY", "CLAUDE_CODE_SESSION_ID"):
    os.environ.pop(k)
# no call: past the week, off the weekly host, no login, a login that is no Claude one, the row off, the budget spent
reset()
a, b_ = sort(week="account pick: no login under lighthouse/week-max"), sort(verdict="skip")
ok.append(a["status"] == b_["status"] == "skipped" and "week" in a["why"] and "weekly host" in b_["why"])
a = m.sort_todo(read, [], None, "refuse", "refused: aurora/host is empty: it names no host to run on")
ok.append(a["status"] == "skipped" and a["why"].startswith("refused: aurora/host is empty"))
a = sort(pick=(None, "account pick could not tell (exit 1): the pass reports only"))
b_ = sort(pick=({"account": "x", "env": {"CODEX_HOME": "/x"}}, None))
ok.append(a["status"] == b_["status"] == "failed" and a["unsorted"][0]["count"] == 3 and "could not tell" in a["unsorted"][0]["why"]
          and "no Claude login" in b_["unsorted"][0]["why"])
os.environ["GATE_TIDY_TODO_PROVIDER"] = "off"
a = sort()
os.environ.pop("GATE_TIDY_TODO_PROVIDER")
ok.append(a["status"] == "skipped" and "off" in a["why"] and a["calls"] == 0 and a["rows"] == [])
os.environ["GATE_TIDY_TODO_PROVIDER"] = "codex"
a = sort()
os.environ.pop("GATE_TIDY_TODO_PROVIDER")
ok.append(a["status"] == "skipped" and "Claude's alone" in a["why"] and a["calls"] == 0)
# a repo guarded by name is vetted before any call, and costs the sort no failed call
# Give each source its own git root: a sandbox's temp root may itself hold .git.
for n in ("g1", "g2", "open-one"):
    subprocess.run(["git", "init", "-q", str(repo(n))], check=True)
real_load = m._load_mod
def load_guarded(name, p):
    mod = real_load(name, p)
    if name == "tidy_gate":
        mod._jev_module().GUARDED = ("g1", "g2")
    return mod
reset()
with patch.object(m, "_load_mod", side_effect=load_guarded):
    a = sort(read={str(W / n): [items[1]] for n in ("g1", "g2", "open-one")})
ok.append(a["status"] == "partial" and a["calls"] == 1 and [x["repo"] for x in a["rows"]] == [str(W / "open-one")]
          and len(a["unsorted"]) == 2 and "refused" in a["unsorted"][0]["why"] and len(calls()) == 1)
# a sort or a filing that breaks costs the pass nothing but the sort, and says so
with patch.object(m, "sort_todo", side_effect=RuntimeError("boom")):
    res_b, notes = m.intake_todo({"scope": None}, [r1], None, "run", m.time.time())
ok.append(res_b["status"] == "skipped" and "the sort broke" in res_b["why"] and any("boom" in n for n in notes))
with patch.object(m, "file_candidates", side_effect=RuntimeError("bang")), patch.object(m, "account_pick", return_value=LOGIN):
    res_b, notes = m.intake_todo({"scope": None}, [r1], None, "run", m.time.time())
ok.append(res_b["status"] == "ran" and res_b["filed"] is False and any("did not write" in n for n in notes))
reset()
with patch.object(m, "TODO_BUDGET_S", 0):
    a = sort()
ok.append(a["calls"] == 0 and a["status"] == "failed" and "minutes" in a["unsorted"][0]["why"])
ok.append(calls() == [])
with patch.object(m, "TODO_CALLS_MAX", 1):
    a = sort(read={str(r1): [dict(items[1], id="n%d" % n) for n in range(60)]})
ok.append(a["status"] == "partial" and a["calls"] == 1 and len(a["rows"]) == 50 and a["unsorted"][0]["count"] == 10
          and "calls are spent" in a["unsorted"][0]["why"])
# calls that fail sort nothing, and two in a row end the sort: the third repo is never asked
os.environ["SORT_STUB_BAD"] = "1"
a = sort(read={str(W / n): [items[1]] for n in ("f1", "f2", "f3")})
os.environ.pop("SORT_STUB_BAD")
ok.append(a["status"] == "failed" and a["calls"] == 2 and a["rows"] == [] and [u["count"] for u in a["unsorted"]] == [1, 1, 1]
          and "the call failed" in a["unsorted"][0]["why"] and "failed in a row" in a["unsorted"][2]["why"])

# the candidates file
path = m.candidates_path()
def rows():
    return {x["id"]: x for x in json.loads(path.read_text())["followups"]}
def at(s):
    return m.parse_ts(s)
def verdicts(**v):
    return {"rows": [{"repo": str(r1), "id": k.replace("_", "-"), "verdict": x} for k, x in v.items()]}
def filed(res, when, rd=None, repos=(r1,), scope=None):
    rd = {str(r1): m.todo_whole_items(r1)[0]} if rd is None else rd
    return m.file_candidates(res, rd, list(repos), scope, at(when))
ok.append(filed(verdicts(long_one="owner"), "2026-11-26T14:00:00Z") == (True, None) and not path.exists())
ok.append(filed(verdicts(long_one="owner", two_item="auto", old_one="stale"), "2026-11-26T14:00:00Z") == (True, None))
key = m.common.repo_key(str(r1))
row = rows()["two-item"]
ok.append(list(rows()) == ["two-item"] and row["repo"] == key and row["class"] == "C11"
          and row["key"] == "r1:two-item" and row["source_key"] == "%s:TODO.md[two-item]" % key
          and row["title"].startswith("a plain follow-up") and row["auto_sorts"] == 1
          and row["auto_since"] == row["judged"] == "2026-11-26T14:00:00Z" and "scope" not in row and "text" not in row)
ok.append(path.stat().st_mode & 0o777 == 0o600 and not path.with_name(path.name + ".tmp").exists())
filed(verdicts(two_item="auto"), "2026-11-26T15:00:00Z")   # an hour on: judged, not counted again
ok.append(rows()["two-item"]["auto_sorts"] == 1 and rows()["two-item"]["judged"] == "2026-11-26T15:00:00Z")
filed(verdicts(two_item="auto"), "2026-11-27T15:00:00Z")
ok.append(rows()["two-item"]["auto_sorts"] == 2 and rows()["two-item"]["auto_since"] == "2026-11-26T14:00:00Z")
filed(verdicts(), "2026-11-28T15:00:00Z")   # not judged: kept as it was
ok.append(rows()["two-item"]["judged"] == "2026-11-27T15:00:00Z" and rows()["two-item"]["auto_sorts"] == 2)
(r1 / "TODO.md").write_text(BODY.replace("a plain follow-up", "a changed follow-up"))
filed(verdicts(), "2026-11-28T16:00:00Z")   # its text changed and nobody judged it: the old verdict goes
ok.append(rows() == {})
filed(verdicts(two_item="auto"), "2026-11-28T17:00:00Z")
ok.append(rows()["two-item"]["auto_sorts"] == 1 and rows()["two-item"]["auto_since"] == "2026-11-28T17:00:00Z")
for when in ("2026-11-29T07:58:00Z", "2026-11-29T08:03:00Z"):   # across a Pacific midnight: five minutes, one sort
    filed(verdicts(two_item="auto"), when)
ok.append(rows()["two-item"]["auto_sorts"] == 1 and rows()["two-item"]["auto_counted"] == "2026-11-28T17:00:00Z")
path.unlink()
for when in ("2026-11-28T14:00:00Z", "2026-11-29T02:00:00Z", "2026-11-29T14:00:00Z"):   # a pass between two daily ones
    filed(verdicts(two_item="auto"), when)
ok.append(rows()["two-item"]["auto_sorts"] == 2 and rows()["two-item"]["auto_counted"] == "2026-11-29T14:00:00Z")
filed(verdicts(two_item="owner"), "2026-11-29T17:00:00Z")   # judged otherwise: it goes, and its run ends
ok.append(rows() == {})
filed(verdicts(two_item="auto"), "2026-11-30T17:00:00Z")
ok.append(rows()["two-item"]["auto_sorts"] == 1)
filed(verdicts(), "2026-11-30T18:00:00Z", rd={})   # a TODO.md that did not read judges nothing: the row stays
ok.append(list(rows()) == ["two-item"])
(r1 / "TODO.md").write_text("# TODO\n- [other-one] another\n")
filed(verdicts(), "2026-11-30T19:00:00Z")   # done: it left TODO.md
ok.append(rows() == {})
# another pass's repo: kept, then gone once nobody judged it for CANDIDATE_KEEP_DAYS; a scope's rows carry its name
(r1 / "TODO.md").write_text(BODY)
filed(verdicts(two_item="auto"), "2026-11-26T14:00:00Z", scope="secscope")
r5 = repo("r5", "# TODO\n- [five-item] five\n")
m.file_candidates({"rows": [{"repo": str(r5), "id": "five-item", "verdict": "auto"}]},
                  {str(r5): m.todo_whole_items(r5)[0]}, [r5], None, at("2026-11-27T14:00:00Z"))
ok.append(set(rows()) == {"two-item", "five-item"} and rows()["two-item"]["scope"] == "secscope"
          and "scope" not in rows()["five-item"])
m.file_candidates(verdicts(), {}, [r5], None, at("2026-12-03T15:00:00Z"))
ok.append(set(rows()) == {"five-item"})
path.write_text("not json")
w = filed(verdicts(two_item="auto"), "2026-11-26T14:00:00Z")
ok.append(w[0] is True and "did not read" in w[1] and list(rows()) == ["two-item"])
m.common.LOG_DIR = W / "a-file"
(W / "a-file").write_text("x")
w = filed(verdicts(two_item="auto"), "2026-11-26T14:00:00Z")
ok.append(w[0] is False and "did not write" in w[1])
res = dict(sort(), filed=False)
ok.append(any("NOT filed" in l for l in m.sort_section(res)))
res = dict(sort(), filed=True)
text = "\n".join(m.sort_section(res))
ok.append("auto, filed to the backlog" in text and "`two-item`" in text and "owner: `long-one`" in text and "$0.25" in text
          and m.sort_section({"calls": 0}) == [] and m.sort_cell(res) == "sorted: 1 auto, 1 owner, 1 stale")

# helm backlog reads what tidy filed, and folds each candidate into its TODO item
m.common.LOG_DIR = W / "logs"
path.unlink()
with patch.object(m.common, "PROJECTS", W):   # as the schedule's pass names a repo under the projects folder
    filed(verdicts(two_item="auto"), m.fmt_iso(m.time.time()))
cfg = W / "bcfg"
(cfg / "regatta").mkdir(parents=True)
(cfg / "home").write_text(str(T / "tree") + "\n")
(cfg / "regatta/projects").write_text(str(W) + "\n")
(cfg / "regatta/log-dir").write_text(str(W / "logs") + "\n")
(cfg / "regatta/guarded").write_text("")
(W / "breg.json").write_text(json.dumps({"repos": {"r1": {}}, "scopes": {}}))
code = ("import json,sys; sys.path.insert(0, sys.argv[1]); import backlog as b; d = b.build(repos=[sys.argv[2]]); "
        "print(json.dumps([d['sources'].get('tidy'), [[i['key'], i['origins']] for i in d['items']]]))")
env = dict(os.environ, REGATTA_CONFIG=str(cfg), CLAUDE_REPOS_JSON=str(W / "breg.json"), PLAN_NO_WHARF="")
p = subprocess.run([sys.executable, "-B", "-c", code, str(T / "tree/modules/helm/bin"), str(r1)], env=env,
                   capture_output=True, text=True, timeout=120)
try:
    state, got = json.loads(p.stdout.strip().splitlines()[-1])
except (ValueError, IndexError):
    state, got = p.stderr[-400:], []
found = dict((k, o) for k, o in got)
ok.append(state == "ok" and found.get("r1:TODO.md[two-item]") == ["tidy", "todo"]
          and not any(k.startswith("tidy:") for k in found))
if not ok[-1]:
    print("backlog:", state, got, file=sys.stderr)
print(" ".join("ok" if x else "FAIL%d" % i for i, x in enumerate(ok)))
PY
s7_out="$(T="$T" TIDY_HOST=buildbox python3 -B "$T/s7unit.py" "$T/tree/modules/wharf-runs/libexec/tidy" 2>&1)"
check "$(printf '%s' "$s7_out" | tr ' ' '\n' | grep -c -v '^ok$')" "0" "S7: whole items, the call's login and environment, every no-call road, the candidates file and helm backlog's fold"
check "$(printf '%s' "$s7_out" | tr ' ' '\n' | grep -c '^ok$')" "48" "S7: every case ran (an empty output passes the line above)"
echo "     ${s7_out:0:600}"

# the whole pass: a typed run calls no model and files nothing; --apply sorts, files, reports, and starts no TODO item
S7F="$T/usr/.local/state/regatta/tidy/last-report.json"   # the suite's own user folder (HOME)
s7_fresh() { s2_reset; rm -f "$S7F" "$T/sort.jsonl"; }
s7_fresh
s2_env python3 "$SCRATCH_REGATTA" tidy --json > "$T/s7dry.json" 2>/dev/null
check "$([ -e "$T/sort.jsonl" ] && echo called || echo none) $([ -e "$S7F" ] && echo filed || echo none)" "none none" "S7: a typed run calls no model and files nothing"
s7_fresh
s2_env python3 "$SCRATCH_REGATTA" tidy --apply --max-starts 0 --json > "$T/s7.json" 2>"$T/s7.err"
check "$?" "0" "S7: --apply with the sort exits 0"
check "$(python3 -c '
import json, sys
r = json.load(open(sys.argv[1])); f = json.load(open(sys.argv[2]))["followups"]; s = r["classes"]["C11"]["sort"]
print(s["status"], s["filed"], sorted((x["id"], x["verdict"]) for x in s["rows"]), sorted(x["key"] for x in f), "todo_starts" in r["apply"])
' "$T/s7.json" "$S7F")" \
  "ran True [('finish-ladder', 'auto'), ('lander-unconfirmed', 'auto')] ['example/repo:finish-ladder', 'example/repo:lander-unconfirmed'] False" \
  "S7: the pass sorts the repo's items and files the auto ones, with no TODO start count"
check "$(ls "$T/s2rec" | grep -c -E '^(pickup|dispatch|autofinish-run)\.jsonl$') $(git -C "$REPO" status --porcelain -- TODO.md | wc -l | tr -d ' ')" "0 0" "S7: at a start cap of 0 the sort still files, starts no run and writes no TODO.md"
check "$(python3 -c '
import importlib.util, json, sys
from importlib.machinery import SourceFileLoader
loader = SourceFileLoader("t", sys.argv[2])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(m)
r = json.load(open(sys.argv[1]))
pub = m.report_census(r, lambda v: False)
print(pub["classes"]["C11"]["sort"]["rows"], "lander-unconfirmed" in json.dumps(pub["classes"]["C11"]), m.sort_cell(pub["classes"]["C11"]["sort"]))
' "$T/s7.json" "$T/tree/modules/wharf-runs/libexec/tidy")" "[] False sorted: 0 auto, 0 owner, 0 stale" "S7: a guarded repo's sorted ids leave the pushed report"
s7_fresh
s7_md=$(s2_env python3 "$SCRATCH_REGATTA" tidy --apply --max-starts 0 2>/dev/null)
has "$s7_md" "## C11 — the TODO sort" "S7: the report names the sort"
has "$s7_md" "sorted: 2 auto, 0 owner, 0 stale" "S7: C11's row counts it"
has "$s7_md" "This pass starts no build of an item" "S7: …and says the backlog dispatches"
s7_fresh
S2_WEEK_FULL=1 s2_env python3 "$SCRATCH_REGATTA" tidy --apply --json > "$T/s7week.json" 2>/dev/null
check "$([ -e "$T/sort.jsonl" ] && echo called || echo none) $(python3 -c 'import json,sys; s=json.load(open(sys.argv[1]))["classes"]["C11"]["sort"]; print(s["status"], "week" in s["why"])' "$T/s7week.json")" "none skipped True" "S7: past lighthouse/week-max the pass sorts nothing"
s7_fresh
: > "$(cfg_own aurora/host)"
s2_env python3 "$SCRATCH_REGATTA" tidy --apply --max-starts 0 --json > "$T/s7refuse.json" 2>/dev/null
printf 'buildbox\n' > "$(cfg_own aurora/host)"
check "$([ -e "$T/sort.jsonl" ] && echo called || echo none) $(python3 -c 'import json,sys; s=json.load(open(sys.argv[1]))["classes"]["C11"]["sort"]; print(s["status"], "aurora/host is empty" in s["why"])' "$T/s7refuse.json")" "none skipped True" "S7: a weekly-host key that does not read is named as C11's reason"
rm -f "$S7F"

echo "== S17. Online lint, overflow evidence and the daily census"
python3 - "$TIDY" "$T" <<'PY'
import importlib.machinery, importlib.util, json, sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
ld = importlib.machinery.SourceFileLoader("tidy_seams", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(m)
repo = Path(sys.argv[2]) / "projects/example"
body = "- A src/a.py: a defect [edge-one]\n<!-- regatta-op: cm-" + "a" * 20 + " -->"
comment = {"id": 2, "issue_url": "https://api.github.com/repos/synthetic/logbook/issues/4", "body": body}
calls = []
def gh(args, timeout=25):
    assert args[0] == "api"
    calls.append(args[1])
    if "/comments?" in args[1]:
        if args[1].endswith("&page=1"):
            return [comment] + [{"body": "ordinary comment"}] * 99, None
        return [], None
    assert args[1] == comment["issue_url"]
    return {"number": 4, "body": "Repo: example\r\nKey: edge-one\r\n", "state": "closed"}, None   # CRLF, as a web edit keeps
fence = SimpleNamespace(repo_fenced=lambda r: False)
with patch.object(m, "run_gh_json", side_effect=gh), patch.object(m.common, "repo_key", return_value="example"):
    rows, why = m.collect_overflow("synthetic/logbook", [repo], fence, "2026-12-03T08:00:00Z")
    assert why is None and len(rows) == 1 and rows[0]["findings"] == [body.splitlines()[0]]
    assert any("page=2" in x for x in calls)
    assert len(m.collect_overflow("SYNTHETIC/LOGBOOK", [repo], fence, "2026-12-03T08:00:00Z")[0]) == 1
    fence.repo_fenced = lambda r: True
    assert m.collect_overflow("synthetic/logbook", [repo], fence, "2026-12-03T08:00:00Z")[0] == []
with patch.object(m, "run_gh_json", return_value=(None, "offline")):
    assert m.collect_overflow("synthetic/logbook", [repo], fence, "2026-12-03T08:00:00Z")[1] == "offline"
with patch.object(m.common, "tool", return_value="todo-md"), patch.object(m.subprocess, "run") as run:
    run.return_value = SimpleNamespace(returncode=1, stdout="  FAIL TODO.md:3: a missing key\n", stderr="")
    assert m.lint_online([repo])[0]["state"] == "failed"
    assert run.call_args.args[0][-1] == "--online"
    assert run.call_args.kwargs["timeout"] == 120
    run.return_value.stdout = "  FAIL online: unread issues; keys unjudged (offline)\n"
    assert m.lint_online([repo])[0]["state"] == "unread"
    run.return_value.stdout += "  FAIL TODO.md:3: id [a] is a duplicate\n"
    assert m.lint_online([repo])[0]["state"] == "failed", "an offline failure beside an unread online read is a failure"
    run.return_value = SimpleNamespace(returncode=1, stdout="", stderr="Traceback (most recent call last):\n  boom\n")
    assert m.lint_online([repo])[0]["state"] == "unread", "a crashed lint (exit 1) is unread, never failed"
    run.return_value = SimpleNamespace(returncode=2, stdout="", stderr="usage")
    assert m.lint_online([repo])[0]["state"] == "unread"
    run.side_effect = m.subprocess.TimeoutExpired("lint", 120)
    assert m.lint_online([repo])[0]["state"] == "unread"
    run.reset_mock()
    with patch.object(m.time, "monotonic", side_effect=[0, 301]):
        assert m.lint_online([repo])[0]["state"] == "unread"
        run.assert_not_called()
cls = {"C%d" % n: {"count": n} for n in range(1, 14)}
cls["C9"]["overflow"] = rows
report = {"scope": None, "classes": cls, "online_lint": [{"repo": str(repo), "state": "failed"}],
          "window": {"partial": False, "default": True}}
quiet = {"classes": {"C1": {"items": []}, "C8": {"items": []}, "C9": {"overflow": rows}}}
assert m.has_findings(quiet, []), "overflow alone must reach the published report"
assert not m.has_findings(dict(quiet, classes=dict(quiet["classes"], C9={"overflow": [{"findings": []}]})), [])
logs = Path(sys.argv[2]) / "seams-logs"
with patch.object(m.common, "LOG_DIR", logs), patch.object(m, "read_candidates", return_value=([{"title": "never-copy"}], None)):
    m.file_day_census(report, m.parse_ts("2026-12-04T07:30:00Z"))
    path = logs / "tidy/days/2026-12-03.json"
    got = json.loads(path.read_text())
    assert (got["candidates"], got["overflow"], got["census"]["C11"], got["lint"]["failed"]) == (1, 1, 11, 1)
    assert not any(x in path.read_text() for x in (str(repo), "edge-one", "never-copy"))
    report["scope"] = "private"
    m.file_day_census(report, m.parse_ts("2026-12-05T07:30:00Z"))
    assert len(list(path.parent.iterdir())) == 1
    report["scope"] = None
    before = path.read_text()
    report["window"] = {"partial": True, "default": True}
    cls["C11"]["count"] = 1
    m.file_day_census(report, m.parse_ts("2026-12-04T07:30:00Z"))
    m.file_day_census(report, m.parse_ts("2026-12-05T07:30:00Z"))
    assert path.read_text() == before and len(list(path.parent.iterdir())) == 1
    report["window"] = {"partial": False, "default": False}   # a typed --since, --all or --until
    m.file_day_census(report, m.parse_ts("2026-12-04T07:30:00Z"))
    assert path.read_text() == before, "a typed window never replaces the open pass's snapshot"
    report["window"]["default"], cls["C11"]["count"] = True, 11
    with patch.object(m, "read_candidates", return_value=([], None)):
        m.file_day_census(report, m.parse_ts("2026-12-04T07:30:00Z"))
        assert json.loads(path.read_text())["candidates"] is None
        cls["C11"]["sort"] = {"status": "ran", "filed": True}
        m.file_day_census(report, m.parse_ts("2026-12-04T07:30:00Z"))
        assert json.loads(path.read_text())["candidates"] == 0
    cls["C2"]["logs_complete"], cls["C5"]["holds_all"] = False, True
    m.file_day_census(report, m.parse_ts("2026-12-04T07:30:00Z"))
    got = json.loads(path.read_text())
    assert got["census"]["C1"] is None and got["census"]["C2"] is None
    with patch.dict(m.os.environ, {"DAY_REPORT_TZ": "UTC"}):   # the file is named for day-report's own day
        m.file_day_census(report, m.parse_ts("2026-12-04T07:30:00Z"))
    assert (path.parent / "2026-12-04.json").exists()
print("S17: overflow read across pages, closed parents, fences, online lint and count-only San Francisco snapshot")
PY
check "$?" 0 "S17: tidy seams"

echo
if [ "$fails" -eq 0 ]; then
  echo "all passed"
else
  echo "$fails FAILED"
  exit 1
fi
