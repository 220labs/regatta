# Sourced by test_checkpoint.sh, after its spawned-worktree cases (scope-host-names): a host named after a
# confidential scope is a stand-in in an open repo's branch, recipe and checkpoint (the core's host_word); in the
# scope's own repo it is itself; under a torn registry no branch is named. Reads the suite's T, R, HOOK, ok, spawn, br.
# shellcheck shell=bash
# shellcheck disable=SC2154 # T, R and HOOK are the sourcing suite's
# Run alone, with R empty, `git -C "$R" config` below would write the config of the repo the shell is in: refuse first.
: "${T:?sourced by test_checkpoint.sh, never run alone}" "${R:?}" "${HOOK:?}"
HWC="$T/hw-config"; cp -R "$REGATTA_CONFIG" "$HWC"; mkdir -p "$HWC/wharf-runs"; echo zeta-agent > "$HWC/wharf-runs/host"
HWD=zeta-agent.test; HWID="t@$HWD"   # built, never one address: the publish gate reads this file
printf '{"repos": {}, "scopes": {"zeta": {"confidential": true, "repos": []}}}\n' > "$T/hw-open.json"
printf '{"repos": {}, "scopes": {"zeta": {"confidential": true, "repos": ["%s"]}}}\n' "$(cd "$R" && pwd -P)" > "$T/hw-in.json"
printf '{"scopes":' > "$T/hw-torn.json"
HWE() { env REGATTA_CONFIG="$HWC" CLAUDE_REPOS_JSON="$T/hw-$1.json" GIT_AUTHOR_EMAIL="$HWID" GIT_COMMITTER_EMAIL="$HWID" python3 "$HOOK"; }
hwrite() { jq -nc --arg c "$1" --arg f "$1/n.md" '{hook_event_name:"PreToolUse",tool_name:"Write",tool_input:{file_path:$f},session_id:"sessC-0000",cwd:$c}'; }
HWT="$R/.claude/worktrees"   # where the suite's spawn() lays them
hw() {  # <registry> <topic>: a spawn's first Write, then its Stop
  local d="$HWT/$2"
  spawn "$2"; hwrite "$d" | HWE "$1"; echo "$2" > "$d/n.md"
  jq -nc --arg c "$d" '{hook_event_name:"Stop",session_id:"sessC-0000",cwd:$c}' | HWE "$1"
}
hwraw() { git -C "$HWT/$1" cat-file commit HEAD; }
hw open hw-1 > "$T/hw1.out" 2>&1
ok "a host named after a confidential scope: a spawn joins as claude/node-x<its mark>/…" 'case "$(br hw-1)" in (claude/node-x*/*-hw-1) true ;; (*) false ;; esac'
ok "  its checkpoint is made" '[ -z "$(git -C "$HWT/hw-1" status --porcelain)" ]'
ok "  and names the scope in no author, committer or line" 'hwraw hw-1 | grep -q "^author node " && ! hwraw hw-1 | grep -qi zeta'
hw in hw-2 > "$T/hw2.out" 2>&1
ok "  in the scope's own repo: claude/zeta-agent/…" 'case "$(br hw-2)" in (claude/zeta-agent/*-hw-2) true ;; (*) false ;; esac'
ok "    with the address git holds" 'hwraw hw-2 | grep -q "$HWID"'
hw torn hw-3 > "$T/hw3.out" 2>&1
ok "  a torn registry: the spawn keeps its name" '[ "$(br hw-3)" = worktree-hw-3 ]'
ok "    and the hook says why" 'grep -q "scope registry does not read" "$T/hw3.out"'
hw open hw-4 > /dev/null 2>&1; echo more > "$HWT/hw-4/more.md"
hwcp() { env REGATTA_CONFIG="$HWC" CLAUDE_REPOS_JSON="$T/hw-$1.json" python3 -B - "$(dirname "$HOOK")" "$HWT/$2" 2>&1 <<'PY'
import os
import sys
sys.path.insert(0, sys.argv[1])
import checkpoint
os.chdir(sys.argv[2])
checkpoint.ROOT = sys.argv[2]
checkpoint.checkpoint(None, [], "wip: torn", claude_made_it=False, session="s")
PY
}
hwcp torn hw-4 > "$T/hw4.out"
ok "  a checkpoint under a torn registry is made, by a name that is no host's" 'hwraw hw-4 | grep -q "^committer checkpoint " && ! hwraw hw-4 | grep -qi zeta'
# a run begun in an open repo wears the stand-in: what it commits in the scope's own repo is by git's own names again
git -C "$R" config user.name "zeta yard node"; git -C "$R" config user.email "$HWID"; echo worn > "$HWT/hw-2/worn.md"
GIT_AUTHOR_NAME=node GIT_COMMITTER_NAME=node GIT_AUTHOR_EMAIL="node@"node GIT_COMMITTER_EMAIL="node@"node hwcp in hw-2 > "$T/hw2w.out"
git -C "$R" config --unset user.name; git -C "$R" config --unset user.email
ok "  a run wearing an open repo's stand-in, in the scope's own repo: git's own names, whole" \
  '[ "$(hwraw hw-2 | grep -c "^[a-z]* zeta yard node <$HWID> ")" = 2 ]'
git -C "$R" update-ref "refs/remotes/origin/$(br hw-1 | sed 's/hw-1$/hw-5/')" HEAD
hw open hw-5 > /dev/null 2>&1
ok "  a name this host has on origin already: the next one is taken" 'case "$(br hw-5)" in (claude/node-x*/*-hw-5-2) true ;; (*) false ;; esac'
hwrecipe() { env REGATTA_CONFIG="$HWC" CLAUDE_REPOS_JSON="$T/hw-open.json" python3 -B -c '
import sys
sys.path.insert(0, sys.argv[1])
import checkpoint
checkpoint.common._host = sys.argv[3]
print(checkpoint.branch_recipe("same", sys.argv[2]))' "$(dirname "$HOOK")" "$R" "$1"; }
ok "  two such hosts' spawns, or typed recipes, of one name on one day: two branches, before either is fetched" \
  '[ "$(hwrecipe zeta-agent)" != "$(hwrecipe zeta-two)" ] && ! hwrecipe zeta-two | grep -qi zeta'
spawn hw-6
hwslow() {   # adopt_spawned where the show-ref of a remote name never answers
  REGATTA_CONFIG="$HWC" CLAUDE_REPOS_JSON="$T/hw-open.json" python3 - "$(dirname "$HOOK")" "$HWT/hw-6" <<'PY'
import subprocess, sys
sys.path.insert(0, sys.argv[1])
import checkpoint
real = checkpoint._git_ok
def slow(top, *a):
    if a[0] == "show-ref" and "refs/remotes/" in a[-1]:
        raise subprocess.TimeoutExpired("git", 10)
    return real(top, *a)
checkpoint._git_ok = slow
print(*checkpoint.adopt_spawned(sys.argv[2], "worktree-hw-6", "main"))
PY
}
hwslow > "$T/hw6.out" 2>&1
ok "  a git too slow to say whether a name is free: not renamed, with a note, and the hook goes on" 'grep -q "^worktree-hw-6 .*could not rename" "$T/hw6.out"'
hwrite "$R" | HWE open > "$T/hwo.out" 2>&1; hwrite "$R" | HWE torn > "$T/hwt.out" 2>&1
ok "  a denied write's recipe names the stand-in with the host's mark, never the host" 'grep -q "claude/node-x[0-9a-f]\{8\}/" "$T/hwo.out" && ! grep -q "zeta" "$T/hwo.out"'
ok "    and under a torn registry names no branch" 'grep -q "no host word" "$T/hwt.out" && ! grep -q "zeta" "$T/hwt.out"'
# sync's session-start checkpoint of a dead session's work, and the line `pr ready` ends a body with
cat > "$T/hw-left.py" <<'PY'
import os
import sys
from pathlib import Path
hooks, wt = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(hooks))
import checkpoint
import sync


def git(*a):
    return sync.subprocess.run(["git", "-C", str(wt), *a], capture_output=True, text=True).stdout.strip()


(wt / "left.md").write_text("left\n")
sync.commit_left(wt.parents[2], "main", wt, git("branch", "--show-current"), Path(git("rev-parse", "--absolute-git-dir")), 0)
print(git("log", "-1", "--format=%s"))
os.chdir(wt)
print("From", checkpoint.common.load_source("hw_pr", str(hooks.parent / "libexec" / "pr")).here_word())
PY
hwleft() { env REGATTA_CONFIG="$HWC" CLAUDE_REPOS_JSON="$T/hw-$1.json" python3 -B "$T/hw-left.py" "$(dirname "$HOOK")" "$HWT/$2" 2>&1; }
hwleft open hw-1 > "$T/hwl1.out"; hwleft in hw-2 > "$T/hwl2.out"
ok "  a dead session's work, committed at a session start: the stand-in in the subject" 'grep -q "committed at session start (node, " "$T/hwl1.out" && ! grep -qi zeta "$T/hwl1.out"'
ok "    and in the line a readied pull request ends with" 'grep -q "^From node$" "$T/hwl1.out"'
ok "    each the host itself in the scope's own repo" 'grep -q "session start (zeta-agent, " "$T/hwl2.out" && grep -q "^From zeta-agent$" "$T/hwl2.out"'
# a core from before the rule (modules install apart): the hook works as it did, by the host's name and git's own identity
mkdir -p "$T/hw-old/modules"; cp -R "$(dirname "$HOOK")/.." "$T/hw-old/modules/wharf"
cp -R "$(dirname "$HOOK")/../../regatta" "$T/hw-old/modules/regatta"
printf '\nfor _n in ("host_word", "own_word", "HostWordError", "is_standin", "commit_names", "commit_identity"):\n    del globals()[_n]\n' \
  >> "$T/hw-old/modules/regatta/hooks/common.py"
hwold() { env GIT_AUTHOR_EMAIL="$HWID" GIT_COMMITTER_EMAIL="$HWID" python3 -B "$T/hw-old/modules/wharf/hooks/checkpoint.py" 2>&1; }
hwrite "$R" | hwold > "$T/hwold1.out"
ok "a core from before the host word: a Write on main is still denied, its recipe whole" \
  'grep -q "\"deny\"" "$T/hwold1.out" && grep -q "worktree add .*-b claude/" "$T/hwold1.out" && ! grep -q "hook failed" "$T/hwold1.out"'
spawn hw-7; hwrite "$HWT/hw-7" | hwold > "$T/hwold2.out"; echo old > "$HWT/hw-7/n.md"
jq -nc --arg c "$HWT/hw-7" '{hook_event_name:"Stop",session_id:"sessC-0000",cwd:$c}' | hwold >> "$T/hwold2.out"
ok "  a spawn is still renamed and its turn committed by git's own identity" \
  'case "$(br hw-7)" in (claude/*-hw-7) true ;; (*) false ;; esac && [ -z "$(git -C "$HWT/hw-7" status --porcelain)" ] && hwraw hw-7 | grep -q "^committer .*$HWID"'
python3 -B "$T/hw-left.py" "$T/hw-old/modules/wharf/hooks" "$HWT/hw-7" > "$T/hwold3.out" 2>&1
ok "  and a readied pull request's last line names the host itself" \
  'grep -q "^From $(python3 -c "import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.host_name())" "$T/hw-old/modules/regatta/hooks")$" "$T/hwold3.out"'
