#!/usr/bin/env bash
# stuck-ships S3: the tick's lander roads (bin/lander_tick.py, stalls.py's judge_launches tags, stalls_tick's wiring),
# against stand-ins for autofinish-run and wharf's pr that check the arguments the real tools validate and exit as
# a case sets. The store reader is the real autofinish-run's (lander_key, lander_read) on a scratch state dir.
# No network, no model, no real repo.
#   bash modules/helm/tests/test_lander_tick.sh
set -u
B="$(cd "$(dirname "$0")/../bin" && pwd)"
TD="$(cd "$(dirname "$0")" && pwd)"
export REGATTA_HOME="$(cd "$B/../../.." && pwd)"
T=$(cd "$(mktemp -d)" && pwd -P); trap 'rm -rf "$T"' EXIT
. "$TD/config_fixture.sh"; fixture_config "$T/config"
# a dispatched run's markers must never reach the cases (AGENTS.md's traps): the person's, the unattended caller's
unset CLAUDE_CODE_SESSION_ID CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS \
      AUTOFINISH_CALLER_UNATTENDED SKIPPER_SCOPE SKIPPER_GEN SKIPPER_ACCOUNT AUTOFINISH_API_STUB
unset $(env | sed -n 's/^\(DISPATCH_[A-Za-z0-9_]*\)=.*/\1/p') $(env | sed -n 's/^\(RUN_SEED_[A-Za-z0-9_]*\)=.*/\1/p')
export HOME="$T/fixhome" PLAN_HOST=testhost AUTOFINISH_HOST=testhost STALLS_STATE_DIR="$T/stalls" STALLS_LOG="$T/stalls.jsonl" \
       AUTOFINISH_STATE_DIR="$T/af" STALLS_PEERS= STALLS_ORCA=0 STALLS_CANARY=0 PLAN_NO_GH=1 CLAUDE_REPOS_JSON="$T/repos.json" \
       PLANS_DIR="$T/plans" PLAN_CACHE_DIR="$T/cache"
mkdir -p "$HOME" "$STALLS_STATE_DIR" "$AUTOFINISH_STATE_DIR"
export GIT_CONFIG_GLOBAL="$T/gitconfig"
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$T/gitconfig"
echo '{"repos": {}, "scopes": {}}' > "$CLAUDE_REPOS_JSON"

# the stand-ins: each call appended to a log as JSON, its exit read from a table keyed by what it was asked
export STUB_LOG="$T/calls.jsonl" STUB_RCS="$T/rcs.json" STUB_PR_DIR="$T/prs"
mkdir -p "$STUB_PR_DIR"; echo '{}' > "$STUB_RCS"
cat > "$T/autofinish-run" <<'PY'
#!/usr/bin/env python3
# autofinish-run's stand-in: the shapes the tick may call, each argument as the real parser takes it; else exit 2
import json, os, sys
a = sys.argv[1:]
def bad(why):
    print("autofinish-run (stand-in): %s: %r" % (why, a), file=sys.stderr)
    sys.exit(2)
def worktree(p):
    if not (os.path.isabs(p) and os.path.isdir(p)):
        bad("not a worktree")
if a[:1] == ["lander"]:
    verb = a[1] if len(a) > 1 else ""
    if verb in ("stand", "round", "stuck", "settle"):
        dry = verb in ("stand", "round") and a[4:] == ["--dry"]
        if len(a) != 4 + dry or a[2] != "--worktree":
            bad("%s takes --worktree W%s" % (verb, " [--dry]" if verb in ("stand", "round") else ""))
        worktree(a[3])
        key = verb + ("-dry" if dry else "")
    elif verb == "reset":
        if len(a) != 6 or a[2] != "--repo" or a[4] != "--branch" or not a[5].startswith("claude/"):
            bad("reset takes --repo R --branch B")
        key = "reset"
    else:
        bad("no such lander verb")
else:
    if not a:
        bad("no worktree")
    worktree(a[0])
    rest = a[1:]
    if rest[:2] == ["--by", "lander"]:
        if len(rest) < 4 or rest[2] != "--road" or rest[3] not in ("refinish", "login", "limit", "stand", "main-red", "done",
                                                                   "unblocked"):
            bad("a lander start names its road")
        tail = rest[4:]
        key = "road:" + rest[3]
    elif rest[:2] == ["--by", "chain"]:
        tail = rest[2:]
        key = "chain"
    else:
        bad("the tick starts --by lander or --by chain only")
    if tail and (len(tail) != 2 or tail[0] != "--rule" or tail[1] not in tuple("ABCDELM")):
        bad("--rule takes one of ABCDELM")
with open(os.environ["STUB_LOG"], "a") as f:
    f.write(json.dumps({"tool": "autofinish-run", "argv": a, "key": key}) + "\n")
t = json.load(open(os.environ["STUB_RCS"]))
# a dry judgement answers as its verb does unless a case sets it apart (`round-dry`)
r = t.get(key) or t.get(key[:-4] if key.endswith("-dry") else "") or {"rc": 0, "out": "started: finish-x (stand-in)"}
if r.get("sleep"):
    import time
    time.sleep(r["sleep"])
sys.stdout.write(r.get("out", "") + "\n")
sys.stderr.write(r.get("err", "") + ("\n" if r.get("err") else ""))
sys.exit(r["rc"])
PY
cat > "$T/pr" <<'PY'
#!/usr/bin/env python3
# wharf's pr's stand-in: `stuck --json [--dry-run] [--skip N[,M]]` only, in a git checkout; its answer from STUB_PR_DIR/<repo>.json
import json, os, subprocess, sys
a = sys.argv[1:]
if a[:2] != ["stuck", "--json"]:
    print("pr (stand-in): pr stuck: [--json] [--dry-run] [--skip N], got %r" % a, file=sys.stderr)
    sys.exit(2)
i = 2
while i < len(a):
    if a[i] == "--dry-run":
        i += 1
    elif a[i] == "--skip" or a[i].startswith("--skip="):
        raw = a[i].split("=", 1)[1] if "=" in a[i] else (a[i + 1] if i + 1 < len(a) else "")
        i += 1 if "=" in a[i] else 2
        if not raw or any(not p.strip().lstrip("#").isdigit() or int(p.strip().lstrip("#")) <= 0 for p in raw.split(",")):
            print("pr (stand-in): bad --skip in %r" % a, file=sys.stderr)
            sys.exit(2)
    else:
        print("pr (stand-in): pr stuck: [--json] [--dry-run] [--skip N], got %r" % a, file=sys.stderr)
        sys.exit(2)
top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip()
if not top:
    print("pr (stand-in): not in a checkout", file=sys.stderr)
    sys.exit(2)
name = os.path.basename(top)
with open(os.environ["STUB_LOG"], "a") as f:
    f.write(json.dumps({"tool": "pr", "argv": a, "repo": name}) + "\n")
p = os.path.join(os.environ["STUB_PR_DIR"], name + ".json")
d = json.load(open(p)) if os.path.exists(p) else {"repo": "o/" + name, "host": "testhost", "owner": "laptop", "prs": []}
print(json.dumps(d))
PY
chmod +x "$T/autofinish-run" "$T/pr"
export STALLS_AUTOFINISH_RUN="$T/autofinish-run" STALLS_PR="$T/pr" \
       STALLS_AUTOFINISH_RUN_MODULE="$REGATTA_HOME/modules/wharf-runs/bin/autofinish-run"

python3 "$TD/lander_tick_cases.py" "$B" "$T"
