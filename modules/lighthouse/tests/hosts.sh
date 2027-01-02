#!/usr/bin/env bash
# lighthouse's bin/hosts and wharf-runs' `dispatch-queue hosts` (the Engine room design's S2,
# docs/fleet-page-2026-11-01.md): the row a host builds, the fence it passes, the put that writes it to
# refs/regatta/hosts only when it changed, the reader that merges the rows. A bare repo stands for the queue
# home; stand-ins answer for dispatch and account; a `sleep` is each live run. Scratch HOME and config dir;
# every name made up (hosts `alpha` and `beta`, logins `acct-work` and `acct-spare`).
#   bash modules/lighthouse/tests/hosts.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
for v in $(env | sed -n 's/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(DISPATCH[A-Za-z0-9_]*\)=.*/\1/p; s/^\(HOSTS_[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset REGATTA_HOME REGATTA_UNATTENDED REGATTA_LAPTOP REGATTA_LAPTOPS HEADROOM_HOST HEADROOM_OS HEADROOM_PROC
C="$(cd "$(dirname "$0")/.." && pwd)"; R="$(cd "$C/../.." && pwd -P)"
H="$C/bin/hosts"; Q="$R/modules/wharf-runs/bin/dispatch-queue"
T=$(mktemp -d); trap 'kill $RUNS 2>/dev/null; rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
RUNS=""
export HOME="$T/home" REGATTA_CONFIG="$T/config"
unset MEMO_STATE_DIR   # keel's state: the scratch home's, never a caller's (the row's lookout field reads it)
mkdir -p "$HOME" "$(cfg_own regatta)" "$(cfg_own wharf-runs)" "$T/projects"
echo "$R" > "$(cfg_own home)"
echo "$T/projects" > "$(cfg_own regatta/projects)"
echo laptop > "$(cfg_own regatta/laptop)"
echo beta > "$(cfg_own wharf-runs/dispatch-host)"
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$T/gitconfig"; export GIT_CONFIG_GLOBAL="$T/gitconfig"
git init -q --bare "$T/home.git"; echo "$T/home.git" > "$(cfg_own wharf-runs/queue-repo)"
export ACCOUNTS_FILE="$T/no-accounts.json" HEADROOM_SAMPLE="60 1.5 0" DISPATCH_HOST=alpha HOSTS_SHARE_WAIT=0.05
fails=0
has() { broke has "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  ok   $3";; *) echo "  FAIL $3: [$2] not in [${1:0:300}]"; fails=$((fails+1));; esac; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  FAIL $3: [$2] in [${1:0:300}]"; fails=$((fails+1));; *) echo "  ok   $3";; esac; }
j() { python3 -c "import json,sys; d=json.load(sys.stdin); print(eval(sys.argv[1]))" "$1"; }

# the stand-ins: dispatch (--cap, --slots) and account (limits --cached), as the real ones print
mkdir -p "$T/bin"
# each checks the arguments the real one takes and refuses the rest, as the real one does (AGENTS.md: a stub that
# takes any argument hides the tool's refusal)
printf '#!/bin/sh\ncase "$*" in --cap) echo 3;; --slots) echo "1 3";; *) echo "dispatch: unknown option $1" >&2; exit 2;; esac\n' > "$T/bin/dispatch"
cat > "$T/bin/account" <<PY
import json, sys
if sys.argv[1:] == ["reread"]:   # the sweep's hourly re-read of the logins cooling down (reread_soon)
    open("$T/reread-calls", "a").write("reread\\n")
    print("account reread: no row here is cooling down")
    sys.exit(0)
if sys.argv[1:] != ["limits", "--all", "--parked", "--json", "--cached"]:
    sys.exit("account: the stand-in takes limits --all --parked --json --cached or reread only, not %s" % sys.argv[1:])
print(json.dumps([{"label": "acct-work", "home": "$T/logins/work", "eligible": True, "why": "week 10% < 90% (week ceiling)",
                   "limits": {"seven_day": 10, "five_hour": 3, "email": "someone@example.invalid"}},
                  {"label": "acct-spare", "home": "$T/logins/spare", "eligible": False, "why": "parked; same login as acct-work (someone@example.invalid)", "limits": {}}]))
PY
mkdir -p "$T/logins/work" "$T/logins/spare"
export HOSTS_TOOL_DISPATCH="$T/bin/dispatch" HOSTS_TOOL_ACCOUNT="$T/bin/account"

# two repos under the projects folder, one in a confidential scope; an umbrella scope listed first
for r in open secret; do git init -q -b main "$T/projects/$r"; (cd "$T/projects/$r" && echo x > f && git add f && git commit -qm init); done
printf '{"repos": {"open": {}, "secret": {}}, "scopes": {"wide": {"repos": ["*"]}, "vault": {"confidential": true, "repos": ["secret"]}}}\n' > "$T/repos.json"
export CLAUDE_REPOS_JSON="$T/repos.json"

# live runs: a sleep each, its record as dispatch writes it (pid, proc_start, config_dir or none)
HL="$HOME"/Library   # the scratch HOME's
RR="$HL/Logs/claude-weekly/run-seed-runs"; mkdir -p "$RR/peer"
run_rec() {   # name repo topic [config_dir [login [extra json fields]]]
  # started from a subshell, so no job of this shell: its kill at the end prints no "Terminated" line
  local pid; pid=$(sleep 600 > /dev/null 2>&1 & echo $!); RUNS="$RUNS $pid"
  local ps; ps=$(TZ=UTC LC_ALL=C ps -o lstart= -p "$pid" | tr -s ' ' | sed 's/^ //; s/ $//')
  python3 - "$RR/$1.json" "$pid" "$ps" "$2" "$3" "${4:-}" "${5:-}" "${6:-}" <<'PY'
import json, sys, time
p, pid, ps, repo, topic, cfg, login, extra = sys.argv[1:]
rec = {"mode": "rc", "pid": int(pid), "proc_start": ps, "repo": repo, "topic": topic, "branch": "claude/alpha/2026-11-01-" + topic,
       "session": "0123abcd-ffff-4444-8888-000000000000", "started": int(time.time()) - 60, "prio": "normal",
       "title": "the session's own words", "wt": repo + "/.claude/worktrees/" + topic, "log": "/var/tmp/run.log"}
if cfg:
    rec["config_dir"] = cfg
if login:
    rec["login"] = login
rec.update(json.loads(extra or "{}"))
json.dump(rec, open(p, "w"))
PY
}
run_rec r1 "$T/projects/open" plain "$T/logins/work"
run_rec r2 "$T/projects/open" nologin
run_rec r3 "$T/projects/secret" hidden "$T/logins/work"
run_rec r4 "$T/projects/open" picked "" acct-default
run_rec r5 "$T/projects/open" addressed "" "someone@example.invalid"
run_rec r6 "$T/projects/open" inside "" "" "{\"wt\": \"$T/projects/secret/wt-inside\"}"
run_rec r7 "$T/projects/open" spawned "" "" '{"queue": "local=_spawn:k1", "origin": "vault"}'
run_rec r8 "$T/projects/open" nodeq "" "" '{"queue": "local=vault:k2"}'
printf '{"started": "%s", "topic": "gone", "repo": "%s"}\n' "$(python3 -c 'import datetime; print((datetime.datetime.now().astimezone() - datetime.timedelta(days=3, hours=2)).isoformat())')" "$T/projects/open" > "$RR/peer/p1.json"
printf '{"started": "%s", "ended": "2026-11-01T10:00:00", "topic": "done"}\n' "$(python3 -c 'import datetime; print(datetime.datetime.now().isoformat())')" > "$RR/peer/p2.json"
# S4: two records with no end that one Settle leaves, so the row never counts them stale — one sent two hours ago,
# one whose landing state here (its worktree's git dir) is there but does not read (unknown). One whose landing state
# has no end is stale since finish-as-task: no sweep asks the peer any more (engine-room-s4's fix round)
ago_iso() { python3 -c 'import datetime, sys; print((datetime.datetime.now().astimezone() - datetime.timedelta(hours=float(sys.argv[1]))).isoformat())' "$1"; }
printf '{"started": "%s", "topic": "young", "session": "s-young"}\n' "$(ago_iso 2)" > "$RR/peer/p3.json"
LS="$T/wt4/.git/claude"; mkdir -p "$LS"; echo '{"session": "s-live", "ended": nu' > "$LS/autofinish.json"
LS5="$T/wt5/.git/claude"; mkdir -p "$LS5"; echo '{"session": "s-left", "ended": null}' > "$LS5/autofinish.json"
printf '{"started": "%s", "topic": "left", "session": "s-left", "worktree": "%s"}\n' "$(ago_iso 26)" "$T/wt5" > "$RR/peer/p5.json"
printf '{"started": "%s", "topic": "live", "session": "s-live", "worktree": "%s"}\n' "$(ago_iso 50)" "$T/wt4" > "$RR/peer/p4.json"
# a live process that is no run (a landing's waiter, below), and the hosts' feature lines (S4)
cpid=$(sleep 600 > /dev/null 2>&1 & echo $!); RUNS="$RUNS $cpid"
printf 'alpha: macos, gpu\nbeta: linux\n' > "$(cfg_own wharf-runs/features)"

echo "hosts sample: the row"
row=$(python3 "$H" sample); echo "$row" > "$T/row.json"
# every key the sampler writes is one the schema names (drain-overlay: drain was missing); the schema is a private
# doc, so the twin, which never receives it, skips the case
if [ -f "$R/docs/fleet-page-2026-11-01/host-row.schema.json" ]; then
  check "$(python3 -c "import json,sys; s=json.load(open(sys.argv[1]))['properties']; print(sorted(set(json.load(open(sys.argv[2]))) - set(s)))" "$R/docs/fleet-page-2026-11-01/host-row.schema.json" "$T/row.json")" "[]" "every key of the sampled row is a property of host-row.schema.json"
fi
check "$(echo "$row" | j 'd["host"], d["limits"]["cap"], d["slots"]["busy"], d["mem"]["avail"], d["headroom"]["room"]')" "('alpha', 3, 1, 60.0, True)" "host, cap, slots, memory and headroom read"
check "$(echo "$row" | j 'sorted(r["topic"] for r in d["runs"] if not r.get("confidential"))')" "['addressed', 'nologin', 'picked', 'plain']" "the open repo's four runs are rows"
check "$(echo "$row" | j 'd["fence"]')" "{'confined': 0, 'listed': 4, 'unreadable': False}" "each confidential run is a row, counted apart (the umbrella scope listed first hides nothing): one in its repo, an open repo's worktree inside a confidential folder, a spawn out of a scope and a run from a node's queue"
check "$(echo "$row" | j 'sorted((r["topic"], r["repo"]) for r in d["runs"] if r.get("confidential"))')" "[('hidden', 'secret'), ('inside', 'open'), ('nodeq', 'open'), ('spawned', 'open')]" "  named by its repo and topic (names-open D1-A)"
check "$(echo "$row" | j '[(r["login"], r["session"], sorted(r)) for r in d["runs"] if r["topic"] == "hidden"]')" "[(None, None, ['confidential', 'login', 'prio', 'repo', 'session', 'started', 'state', 'topic'])]" "  and by nothing of its work: no login, no session, no other field"
check "$(echo "$row" | j 'sorted((r["topic"], r["login"]) for r in d["runs"] if r["login"]), sorted(r["topic"] for r in d["runs"] if r["login"] is None and not r.get("confidential"))')" "([('picked', 'acct-default'), ('plain', 'acct-work')], ['addressed', 'nologin'])" "the recorded login first (the default login's too), else config_dir's label; neither, or an address, reads login null"
check "$(echo "$row" | j '[(r["repo"], r["state"], r["session"]) for r in d["runs"]][0]')" "('open', 'busy', '0123abcd')" "a run's repo is its registry key, its session the first 8"
check "$(echo "$row" | j 'd["records"]["stale"], d["records"]["oldest_days"]')" "(2, 3)" "the stale peer records: one with no end, three days old, and one the peer road left whose landing state here has no end; one sent two hours ago and one whose state does not read are not stale (what one Settle ends)"
check "$(echo "$row" | j '"checks" in d')" "False" "no checks field: check takes no slot, so the sampler counts none"
# an odd record never costs the row: a worktree .git that is no UTF-8, a waiter whose start is a number
mkdir -p "$T/wt6"; printf 'gitdir: \377\376\n' > "$T/wt6/.git"
printf '{"started": "%s", "topic": "odd", "session": "s-odd", "worktree": "%s"}\n' "$(ago_iso 50)" "$T/wt6" > "$RR/peer/p6.json"
mkdir -p "$T/wt7/.git/claude"; printf '{"session": "s-w7", "pid": %s, "start": 5}' "$cpid" > "$T/wt7/.git/claude/autofinish-waiter.json"
printf '{"started": "%s", "topic": "w7", "session": "s-w7", "worktree": "%s"}\n' "$(ago_iso 50)" "$T/wt7" > "$RR/peer/p7.json"
check "$(python3 "$H" sample | j 'd["records"]["stale"], d["records"]["oldest_days"]')" "(3, 3)" "an odd record reads (the .git that is no UTF-8 is no state: stale; the waiter alive whatever its start: kept), the row stands"
rm -f "$RR/peer/p6.json" "$RR/peer/p7.json"
check "$(echo "$row" | j 'd["features"]')" "['gpu', 'macos']" "features: this host's line, as the claim reads it"
check "$(echo "$row" | j 'd["protocol"]')" "$(sed -n 's/^QUEUE_PROTOCOL = //p' "$Q")" "protocol: the queue protocol dispatch-queue speaks (queue-no-eat S1; 2 since S2, 3 since S3), from the same features call"
printf 'alpha:avail=10,rate=50,disk=0,segments=75\n' > "$(cfg_own wharf-runs/headroom)"; echo 'alpha:4' > "$(cfg_own wharf-runs/high-slot-below)"
check "$(python3 "$H" sample | j '{k: v for k, v in sorted(d["limits"].items()) if k != "load_max"}')" "{'avail': 10.0, 'cap': 3, 'disk': 0.0, 'high_slot_below': 4, 'rate': 50.0, 'segments': 75.0}" \
  "limits: the headroom line's own words, never a default it left out (battery=30), and this host's own high-slot-below"
printf 'alpha:rate=50\n' > "$(cfg_own wharf-runs/headroom)"
check "$(HEADROOM_SAMPLE='60 1.5 0 10 20' python3 "$H" sample | j '"segments" in d["limits"], d["limits"]["rate"]')" "(False, 50.0)" \
  "the compressor default stays out of the editable headroom line"
rm -f "$(cfg_own wharf-runs/headroom)" "$(cfg_own wharf-runs/high-slot-below)"
check "$(DISPATCH_HOST=gamma python3 "$H" sample --host gamma | j 'd["features"]')" "[]" "a host with no feature line meets no need ([])"
check "$(HOSTS_TOOL_DISPATCH_QUEUE="$T/none" python3 "$H" sample | j 'd["features"]')" "None" "no dispatch-queue to ask: features unknown (null), never none"
check "$(HOSTS_TOOL_DISPATCH_QUEUE="$T/none" python3 "$H" sample | j '"protocol" in d')" "False" "  …and no protocol, never a guessed one"
# vendor-draw-carry: a builder host's row says the repos it may claim (dispatch-queue claims, claim_words), which a
# vendor draw counts on; a host whose features name no vendor need carries none
mkdir -p "$T/projects/built/.git"   # open and secret are checkouts already (above)
printf 'alpha: macos, gpu\nbeta: linux\ndelta: agy\n' > "$(cfg_own wharf-runs/features)"
cp "$T/repos.json" "$T/repos.keep"
printf '{"repos": {"open": {}, "secret": {}, "built": {}}, "scopes": {"wide": {"repos": ["*"]}, "vault": {"confidential": true, "repos": ["secret"]}}}\n' > "$T/repos.json"
DISPATCH_HOST=delta python3 "$H" sample --host delta > "$T/row-delta.json"
check "$(j '"built" in d["claims"], "secret" in d["claims"], d["claims_pinned"]' < "$T/row-delta.json")" "(True, False, [])" \
  "claims: a builder host's row names the checkouts it may claim, never a confidential scope's"
check "$(echo "$row" | j '"claims" in d')" "False" "  a host with no vendor need carries none"
# a builder row whose feature builder-host took off still says them: a row with none reads unknown and holds every repo
printf 'alpha: macos, gpu\nbeta: linux\n' > "$(cfg_own wharf-runs/features)"
check "$(DISPATCH_HOST=delta python3 "$H" sample --host delta | j '"builder" in d, d["features"], "claims" in d')" "(False, [], False)" "  nor does one that is no builder, its registry whole"
echo '{}' > "$(cfg_own wharf-runs/builder-source)"
check "$(DISPATCH_HOST=delta python3 "$H" sample --host delta | j 'd["builder"], d["features"], "built" in d.get("claims", ())')" "(True, [], True)" "  a builder row with its vendor feature off says them too"
rm -f "$(cfg_own wharf-runs/builder-source)"
printf 'alpha: macos, gpu\nbeta: linux\ndelta: agy\n' > "$(cfg_own wharf-runs/features)"
# a run cap of 0 is the owner's pause: the row says cap 0 with the runs still busy, never the null of a cap that did not read
printf '#!/bin/sh\ncase "$*" in --cap) echo 0;; --slots) echo "2 0";; *) exit 2;; esac\n' > "$T/bin/dispatch-paused"
printf '#!/bin/sh\nexit 1\n' > "$T/bin/dispatch-unread"
chmod +x "$T/bin/dispatch-paused" "$T/bin/dispatch-unread"
check "$(HOSTS_TOOL_DISPATCH="$T/bin/dispatch-paused" python3 "$H" sample | j 'd["slots"]["busy"], d["slots"]["cap"], d["limits"]["cap"], "cap" in d["headroom"]["near"]')" "(2, 0, 0, True)" \
  "a paused host's row: cap 0, its two runs still busy, the cap named as met"
check "$(HOSTS_TOOL_DISPATCH="$T/bin/dispatch-unread" python3 "$H" sample | j 'd["slots"]["busy"], d["slots"]["cap"], "cap" in d["headroom"]["near"]')" "(None, None, False)" "  a cap that did not read stays null, no pause"
cat > "$T/loginof.py" <<'PY'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("hosts", sys.argv[1])
h = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(h)
rec = {"mode": "vendor", "agent": "codex", "remedy_account": "acct-a"}
print(h.login_of(dict(rec, remedy="merge"), {}), h.login_of(rec, {}), h.login_of(dict(rec, remedy="merge", login="acct-b"), {}))
PY
check "$(python3 "$T/loginof.py" "$H")" "acct-a None acct-b" "a vendor build's remedy run names the Claude login it was picked; the build itself names none"
BC="$T/builder-cfg"; cp -R "$REGATTA_CONFIG" "$BC"; mkdir -p "$BC/wharf-runs"; echo '{}' > "$BC/wharf-runs/builder-source"
check "$(REGATTA_CONFIG="$BC" HOSTS_TOOL_DISPATCH="$T/bin/dispatch-paused" python3 "$H" sample | j 'd["slots"]["busy"], d["slots"]["cap"], d["limits"]["cap"]')" "(2, None, None)" "  a builder whose owner's cap does not read: null, never its 0"
cat > "$T/claimslast.py" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
h = SourceFileLoader("hosts", sys.argv[1]).load_module()
real, calls = h.run, []
h.run = lambda name, *a, **kw: (calls.append((name, a[:1], kw.get("timeout", h.TIMEOUT))), real(name, *a, **kw))[1]
h.sample("delta", keep_history=False)
print(calls[-1])
PY
cat > "$T/takes.py" <<'PY'
import json, sys
from importlib.machinery import SourceFileLoader
h = SourceFileLoader("hosts", sys.argv[1]).load_module()
real, asked, says = h.run, [], [""]
def run(name, *a, **kw):
    if (name, a[:1]) == ("dispatch-queue", ("takes",)):
        asked.append((*a[1:], kw.get("timeout")))
        return 0, says[0]
    return real(name, *a, **kw)
h.run = run
def row(said):
    says[0] = said if isinstance(said, str) else json.dumps(said)
    r = h.sample("alpha", keep_history=False)
    return [r.get("takes"), r.get("waits")], "slots" in r
two = {"claude": "high", "codex": "low"}
print(row({"takes": two, "waits": "normal"}) == ([two, "normal"], True), row({"takes": {}}) == ([{}, None], True), asked[0])
print(row({"takes": {"claude": 3}, "waits": "high"}) == ([None, None], True))
def words(said):
    says[0] = said if isinstance(said, str) else json.dumps(said)
    return h.host_takes("alpha", 3, {})
print({words(x) for x in ({"host": "alpha"}, {"waits": "high"}, {"takes": {"gemini": "low"}}, {"takes": ["claude"]},
                          {"takes": {"claude": ["low"]}}, "torn {")}, words({"takes": two, "waits": ["low"]}) == (two, None))
n = len(asked)
print(h.host_takes("alpha", None, {}), len(asked) == n)
q = SourceFileLoader("queue", sys.argv[2]).load_module()
base = json.load(open(sys.argv[3]))
for more in ({}, {"takes": two, "waits": "low"}, {"takes": {}}, {"takes": {"claude": 3}}, {"takes": {"gemini": "low"}},
             {"takes": "low"}, {"waits": "soon"}, {"waits": ["low"]}):
    print(q.row_refusal(dict(base, **more), "alpha"))
PY
check "$(python3 "$T/takes.py" "$H" "$Q" "$T/row.json" 2>/dev/null)" "True True ('--host', 'alpha', '--cap', '3', 25)
True
{(None, None)} True
(None, None) True
None
None
None
takes is {cli: priority}, or absent
takes is {cli: priority}, or absent
takes is {cli: priority}, or absent
waits is a priority, or absent
waits is a priority, or absent" "queue-root-cause S34: a row says what its host would start, asked at the cap dispatch's --slots gave; an answer that does not read drops both words, never the row, and the put refuses any other shape"
check "$(DISPATCH_HOST=delta python3 "$T/claimslast.py" "$H" 2>/dev/null)" "('dispatch-queue', ('claims',), 25)" "  asked last and on its own short bound, so a slow one never costs the sweep's sample its row"
if [ -f "$R/docs/fleet-page-2026-11-01/host-row.schema.json" ]; then
  check "$(python3 -c "import json,sys; s=json.load(open(sys.argv[1]))['properties']; print(sorted(set(json.load(open(sys.argv[2]))) - set(s)))" "$R/docs/fleet-page-2026-11-01/host-row.schema.json" "$T/row-delta.json")" "[]" "  every key of a builder's row is one the schema names"
fi
cp "$T/repos.keep" "$T/repos.json"
printf 'alpha: macos, gpu\nbeta: linux\n' > "$(cfg_own wharf-runs/features)"
rm -rf "$T/projects/built"
# lookout-dead-host: whether this host's keel lookout acts, the host rule's read (keel lookout armed)
check "$(echo "$row" | j 'd["lookout"]')" "False" "lookout: keel's own answer on a host never armed (the scratch home): false"
cat > "$T/bin/keel-live" <<'PY'
import sys
if sys.argv[1:] != ["lookout", "armed"]:
    sys.exit("keel: the stand-in takes lookout armed only, not %s" % sys.argv[1:])
print('{"armed": true, "live": true}')
PY
check "$(HOSTS_TOOL_KEEL="$T/bin/keel-live" python3 "$H" sample | j 'd["lookout"]')" "True" "  armed with a pass within the hour: true"
check "$(HOSTS_TOOL_KEEL="$T/none" python3 "$H" sample | j 'd["lookout"]')" "None" "  no keel to ask: null, never false (keel's rule then keeps the old hand-over)"
hasnt "$row" "$T" "the row names no path of this host"
hasnt "$row" "session's own words" "the row carries no session text"
hasnt "$row" "/var/tmp" "a record's log path stays out"
hasnt "$row" "vault" "a scope's own store is named nowhere"
echo "hosts sample: which confidential runs have a name to say"
again() { CLAUDE_REPOS_JSON="${1:-$T/repos.json}" python3 "$H" sample --no-history; }
said() { j 'd["fence"]["confined"], d["fence"]["listed"], sorted("%s:%s" % (r["repo"], r["topic"]) for r in d["runs"] if r.get("confidential")), sum(1 for r in d["runs"] if not r.get("confidential"))'; }
printf '{"repos": {"open": {}, "secret": {}}, "guarded": ["secret"], "scopes": {"vault": {"confidential": true, "repos": ["secret"]}}}\n' > "$T/repos-held.json"
check "$(again "$T/repos-held.json" | said)" "(0, 4, ['open:inside', 'open:nodeq', 'open:spawned', 'secret:hidden'], 4)" "a guard-listed repo's run is listed identically to an unlisted one (names-open S19)"
HK=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import find_core; print(find_core.hooks())' "$C/lib")
check "$(python3 "$C/tests/policy_lost.py" "$HK" "$(cfg_own regatta/guarded)" "$H" sample --no-history | said)" "(0, 4, ['open:inside', 'open:nodeq', 'open:spawned', 'secret:hidden'], 4)" "a guard list lost after the start keeps every known name and row"
rmdir "$(cfg_own regatta/guarded)"
printf '{"repos": ' > "$T/repos-cut.json"
for f in repos-cut no-such-registry; do
  check "$(again "$T/$f.json" | j 'd["fence"], len(d["runs"]), all(r.get("confidential") and r.get("login") is None and r.get("session") is None for r in d["runs"])')" "({'confined': 0, 'listed': 8, 'unreadable': True}, 8, True)" \
    "a registry that is torn or missing while records are in hand: fence.unreadable True, all runs projected confidential with independently known names and no private fields ($f)"
done
mkdir -p "$T/projects/secret/parcel-room"
run_rec r9 "$T/projects/secret/parcel-room" below
run_rec r10 "$T/projects/secret" "a person's own words"
run_rec r11 "$T/projects/secret/parcel-room" "another free text"
printf '{"repos": {"open": {}}, "scopes": {"vault": {"confidential": true, "repos": ["%s", "%s"]}}}\n' "$T/projects/secret" "$T/projects/secret/parcel-room" > "$T/repos-abs.json"
check "$(again "$T/repos-abs.json" | said)" "(1, 6, ['None:below', 'open:inside', 'open:nodeq', 'open:spawned', 'secret:None', 'secret:hidden'], 4)" \
  "a repo root without a registry entry is named; a subfolder with a valid topic shows None:topic; a valid repo with free text shows repo:None; neither known stays a count"
rm -f "$RR/r9.json" "$RR/r10.json" "$RR/r11.json"; rmdir "$T/projects/secret/parcel-room"
check "$(echo "$row" | j 'sorted(d["mem"]), d["os"] in ("macOS", "Linux")')" "(['avail', 'rate', 'swap_gb', 'swap_total_gb'], True)" "memory under the schema's keys (swap_gb)"
check "$(HOSTS_TOOL_DISPATCH_RC="$T/none" python3 "$H" sample | j 'd["runs"], d["fence"].get("runs_unread")')" "(None, True)" "no dispatch-rc to read the records: runs unknown (null), never none"
# a named node's row carries its scope's marker, never its name (hail's message discovery blocks a row whose marker
# is no open scope there); a shared node's carries none; a key that does not read marks it unread (node-hail)
check "$(echo "$row" | j '"scope" in d')" "False" "a host that is no named node puts no scope marker"
mkdir -p "$(cfg_own wharf-runs/node)"; echo vault > "$(cfg_own wharf-runs/node/scope)"
mark=$(python3 "$H" sample | j 'd["scope"]')
check "$mark" "$(python3 -c "import hashlib; print('confidential:' + hashlib.sha256(b'vault').hexdigest()[:8])")" "a named node's row carries its scope's marker"
hasnt "$(python3 "$H" sample)" '"vault"' "  and never the scope's name"
: > "$(cfg_own wharf-runs/node/scope)"
check "$(python3 "$H" sample | j '"scope" in d')" "False" "a shared node (its scope empty) puts none"
printf '\377\376' > "$(cfg_own wharf-runs/node/scope)"
check "$(python3 "$H" sample | j 'd["scope"]')" "confidential:unread" "a scope key that does not read marks the row unread"
rm -f "$(cfg_own wharf-runs/node/scope)"; ln -s "$T/moved-scope" "$(cfg_own wharf-runs/node/scope)"
check "$(python3 "$H" sample | j 'd["scope"]')" "confidential:unread" "  and so does a scope key whose link's target moved (the core's node reader)"
rm -f "$(cfg_own wharf-runs/node/scope)"
# a named node rendered before the scope key: the core's verdict from its clones, as nodes_here gives it
echo "secret main" > "$(cfg_own wharf-runs/node/clones)"
check "$(DISPATCH_HOST=vault-agent python3 "$H" sample --host vault-agent | j 'd["scope"]')" "$mark" "a named node with clones only carries its scope's marker"
check "$(DISPATCH_HOST=alpha python3 "$H" sample | j '"scope" in d')" "False" "  but not under another name (the core tells only <scope>-agent)"
echo "open main" > "$(cfg_own wharf-runs/node/clones)"
check "$(DISPATCH_HOST=open-agent python3 "$H" sample --host open-agent | j '"scope" in d')" "False" "  a node cloning open repos only puts none"
echo "secret main" > "$(cfg_own wharf-runs/node/clones)"
head -c 20 "$T/repos.json" > "$T/repos-torn-reg.json"
check "$(CLAUDE_REPOS_JSON="$T/repos-torn-reg.json" DISPATCH_HOST=vault-agent python3 "$H" sample --host vault-agent | j 'd["scope"]')" "confidential:unread" "  and a torn registry marks it unread"
rm -rf "$(cfg_own wharf-runs/node)"
# a builder user's row (dispatch-rc's builder_state: builder-source present, or only + launchd-domain user/unreadable)
check "$(python3 "$H" sample | j '"builder" in d')" "False" "a host that is no builder user puts no builder mark"
echo alpha-agent > "$(cfg_own wharf-runs/host)"
check "$(python3 "$H" sample | j '"builder" in d')" "False" "a yard node's main user (wharf-runs/host alone) puts no builder mark"
echo codex > "$(cfg_own wharf-runs/only)"
check "$(python3 "$H" sample | j '"builder" in d')" "False" "a builder yard node's main user (wharf-runs/only without launchd-domain user) puts no builder mark"
echo gui > "$(cfg_own wharf-runs/launchd-domain)"
check "$(python3 "$H" sample | j '"builder" in d')" "False" "  nor with launchd-domain gui"
echo user > "$(cfg_own wharf-runs/launchd-domain)"
check "$(python3 "$H" sample | j 'd.get("builder")')" "True" "an owed builder-source with only + launchd-domain user is marked builder"
ln -sf "$T/missing-domain" "$(cfg_own wharf-runs/launchd-domain)"
check "$(python3 "$H" sample | j 'd.get("builder")')" "True" "  and a non-regular launchd-domain under only fails closed as builder"
rm -f "$(cfg_own wharf-runs/only)" "$(cfg_own wharf-runs/launchd-domain)"
printf '{"owner":"acct-a"}\n' > "$(cfg_own wharf-runs/builder-source)"
check "$(python3 "$H" sample | j 'd.get("builder")')" "True" "a builder user's row (wharf-runs/builder-source) is marked builder"
: > "$(cfg_own wharf-runs/builder-source)"
check "$(python3 "$H" sample | j 'd.get("builder")')" "True" "  empty builder-source still marked builder"
printf '\377\376' > "$(cfg_own wharf-runs/builder-source)"
check "$(python3 "$H" sample | j 'd.get("builder")')" "True" "  non-UTF-8 builder-source still marked builder"
ln -sf "$T/missing-source" "$(cfg_own wharf-runs/builder-source)"
check "$(python3 "$H" sample | j 'd.get("builder")')" "True" "  broken-symlink builder-source still marked builder"
rm -f "$(cfg_own wharf-runs/host)" "$(cfg_own wharf-runs/builder-source)"

echo "the fence: a torn registry keeps in-hand runs confidential with fence.unreadable"
printf '{"repos": {"open": {}}, "scopes": {"vault": {"confidential": true, "repos": "secret"}}}\n' > "$T/repos-torn.json"
check "$(CLAUDE_REPOS_JSON="$T/repos-torn.json" python3 "$H" sample | j 'd["fence"]["unreadable"], all(r.get("confidential") and r.get("login") is None for r in d["runs"])')" "(True, True)" "a registry that does not read: fence.unreadable True, runs projected confidential"
head -c 20 "$T/repos.json" > "$T/repos-cut.json"
check "$(CLAUDE_REPOS_JSON="$T/repos-cut.json" python3 "$H" sample | j 'd["fence"]["unreadable"], all(r.get("confidential") and r.get("login") is None for r in d["runs"])')" "(True, True)" "a torn write too"

echo "dispatch-queue hosts put"
out=$(python3 "$Q" hosts put --file "$T/row.json"); rc=$?
check "$rc $(echo "$out" | j 'd["result"]')" "0 pushed" "a new row is pushed"
check "$(git --git-dir="$T/home.git" ls-tree -r --name-only refs/regatta/hosts | tr '\n' ' ')" "hosts/alpha.json retired.json " "hosts/alpha.json and retired.json on refs/regatta/hosts"
check "$(git --git-dir="$T/home.git" cat-file -t refs/regatta/queue)" "commit" "a host's first publication (no row yet) creates the queue ref for retirement's lease"
cat > "$T/hosts-publication.py" <<'PY'
import importlib.machinery, json, sys
q = importlib.machinery.SourceFileLoader("publication_queue", sys.argv[1]).load_module()
store = q.Fleet(sys.argv[2])
base = store.fetch()
initial = store.read(base)
initial_retirements = dict(store.retirements)
assert base and initial == {} and initial_retirements == {}
entries = {"publication": {"id": "publication", "state": "queued", "repo": "open",
                           "branch": "claude/alpha/2026-11-12-publication", "priority": "normal"}}
retired = {"gone": {"retired": True, "at": q.now(), "who": "acct-owner", "from": "alpha", "why": "reclaimed"}}
store.retirements = retired
seed = store.write(entries, "publication fixtures")
assert store.push(seed, base)[0] == "ok"
assert q.Hosts(sys.argv[2]).put("alpha", json.load(open(sys.argv[3])), refresh=True)[0] == "pushed"
after = store.fetch()
assert after == seed and store.read(after) == entries and store.retirements == retired
store.retirements = initial_retirements
assert store.push(store.write(initial, "restore publication fixtures"), after)[0] == "ok"
print("a live host's publication leaves the queue ref, its entries and retirement records untouched")
PY
python3 "$T/hosts-publication.py" "$Q" "$T/home.git" "$T/row.json" > "$T/publication.out" 2>&1
check "$?" "0" "host publication leaves the queue ref untouched and preserves its entries and retirement register"
sha=$(git --git-dir="$T/home.git" rev-parse refs/regatta/hosts)
python3 -c "import json,sys; d=json.load(open(sys.argv[1])); d['at'] += 60; d['history'].append([d['at'], 0, 0, 0]); json.dump(d, open(sys.argv[2], 'w'))" "$T/row.json" "$T/row-later.json"
out=$(python3 "$Q" hosts put --file "$T/row-later.json"); rc=$?
check "$rc $(echo "$out" | j 'd["result"]')" "0 unchanged" "the same row a minute later (only its clocks moved) is not pushed"
check "$(git --git-dir="$T/home.git" rev-parse refs/regatta/hosts)" "$sha" "the ref did not move"
python3 - "$T/row.json" "$T/row-fine.json" <<'PY2'
import json, sys
d = json.load(open(sys.argv[1]))
b = d["load"].get("per_core_5m") or 0
d["load"] = {"l1": 99.0, "l5": 98.0, "l15": 97.0, "per_core_5m": round(b / 0.5) * 0.5 + 0.01 if b % 0.5 < 0.2 else b}
d["mem"]["rate"] = d["mem"].get("rate", 0) + 1; d["headroom"]["reason"] = "room: other words"
d["runs"][0]["started"] += 5
json.dump(d, open(sys.argv[2], "w"))
PY2
check "$(python3 "$Q" hosts put --file "$T/row-fine.json" | j 'd["result"]')" "unchanged" "fine gauges, headroom's words and a start time moved, nothing the page acts on: not pushed"
python3 -c "import json,sys; d=json.load(open(sys.argv[1])); d['checks'] = {'busy': 2, 'cap': 3, 'waiting': 4}; json.dump(d, open(sys.argv[2], 'w'))" "$T/row.json" "$T/row-cks.json"
check "$(python3 "$Q" hosts put --file "$T/row-cks.json" | j 'd["result"]')" "unchanged" "an older sampler's checks count moved alone: a gauge too, not pushed"
python3 -c "import json,sys; d=json.load(open(sys.argv[1])); dv=dict(d.get('drain') or {}, mode=(d.get('drain') or {}).get('mode', 'off')); dv.update(lifts=7, granted=3, granted_by={'acct-a': 3}, granted_last={'acct-a': d['at'] - 30}, starved=[d['at'] - 60]); d['drain'] = dv; json.dump(d, open(sys.argv[2], 'w'))" "$T/row.json" "$T/row-dcount.json"
check "$(python3 "$Q" hosts put --file "$T/row-dcount.json" | j 'd["result"]')" "unchanged" "drain's day counts moved alone (lifts, grants, starved): a gauge, not pushed (drain-overlay)"
python3 -c "import json,sys; d=json.load(open(sys.argv[1])); d['checks'] = None; d['features'] = None; json.dump(d, open(sys.argv[2], 'w'))" "$T/row.json" "$T/row-null.json"
python3 "$Q" hosts put --file "$T/row-null.json" > /dev/null 2>&1; check "$?" 0 "checks and features null (unread) are accepted"
python3 -c "import json,sys; d=json.load(open(sys.argv[1])); d['protocol'] = 'one'; json.dump(d, open(sys.argv[2], 'w'))" "$T/row.json" "$T/row-proto.json"
python3 "$Q" hosts put --file "$T/row-proto.json" > /dev/null 2>&1; check "$?" 2 "a protocol that is no whole number is refused (queue-no-eat S1)"
python3 -c "import json,sys; d=json.load(open(sys.argv[1])); d['runs'][0]['state'] = 'waiting'; json.dump(d, open(sys.argv[2], 'w'))" "$T/row.json" "$T/row-changed.json"
check "$(python3 "$Q" hosts put --file "$T/row-changed.json" | j 'd["result"]')" "pushed" "a changed row (a run now waiting) is pushed"
check "$(DISPATCH_QUEUE_NOW=$(( $(date +%s) + 16 * 60 )) python3 "$Q" hosts put --file "$T/row-changed.json" | j 'd["result"]')" "pushed" "an unchanged row whose copy is a sweep old is put again (it never reads stale)"
check "$(python3 "$Q" hosts put --refresh --file "$T/row-changed.json" | j 'd["result"]')" "pushed" "the sweep's put (--refresh) pushes an unchanged row at once: a claim's push between sweeps never makes the sweep skip"
python3 -c "import json,sys; d=json.load(open(sys.argv[1])); d['runs'][0]['session'] = 'ffff0000'; json.dump(d, open(sys.argv[2], 'w'))" "$T/row-changed.json" "$T/row-session.json"
check "$(python3 "$Q" hosts put --file "$T/row-session.json" | j 'd["result"]')" "pushed" "a run replaced by another of its topic (a new session) is a change"
python3 -c "import json,sys; d=json.load(open(sys.argv[1])); dv=dict(d.get('drain') or {}); dv['mode'] = 'advise' if dv.get('mode') != 'advise' else 'on'; d['drain'] = dv; json.dump(d, open(sys.argv[2], 'w'))" "$T/row-session.json" "$T/row-dmode.json"
check "$(python3 "$Q" hosts put --file "$T/row-dmode.json" | j 'd["result"]')" "pushed" "drain's mode changed: a change the desk acts on, pushed"
python3 -c "import json,sys; d=json.load(open(sys.argv[1])); d['host'] = 'beta'; d['load']['per_core_5m'] = 0.5; json.dump(d, open(sys.argv[2], 'w'))" "$T/row.json" "$T/row-beta.json"
DISPATCH_HOST=beta python3 "$Q" hosts put --file "$T/row-beta.json" > /dev/null
check "$(git --git-dir="$T/home.git" ls-tree -r --name-only refs/regatta/hosts | tr '\n' ' ')" "hosts/alpha.json hosts/beta.json retired.json " "a second host's put keeps the first host's row"
check "$(python3 "$Q" hosts put --file "$T/row-beta.json" 2>&1 >/dev/null; echo "rc=$?")" "dispatch-queue hosts put: the row names host 'beta', and this host is 'alpha': a host puts its own row only
rc=2" "a row naming another host is refused, exit 2"
python3 -c "import json,sys; d=json.load(open(sys.argv[1])); d['headroom']['reason'] = 'unreadable: /etc/whatever'; json.dump(d, open(sys.argv[2], 'w'))" "$T/row.json" "$T/row-path.json"
python3 "$Q" hosts put --file "$T/row-path.json" > /dev/null 2> "$T/err"; check "$?" 2 "a row holding a path is refused"
has "$(cat "$T/err")" "reads as a path" "  and says why"
echo '{"host": "alpha", "at": 1}' | python3 "$Q" hosts put > /dev/null 2> "$T/err"; check "$?" 2 "a row lacking the schema's keys is refused"
python3 -c "import json,sys; d=json.load(open(sys.argv[1])); d['at'] = 'x'; json.dump(d, open(sys.argv[2], 'w'))" "$T/row.json" "$T/row-at.json"
python3 "$Q" hosts put --file "$T/row-at.json" > /dev/null 2>&1; check "$?" 2 "a row whose at is no number is refused"
python3 -c "import json,sys; d=json.load(open(sys.argv[1])); d['headroom']['reason'] = 'vm_stat:/usr/bin/vm_stat failed'; json.dump(d, open(sys.argv[2], 'w'))" "$T/row.json" "$T/row-colon.json"
python3 "$Q" hosts put --file "$T/row-colon.json" > /dev/null 2>&1; check "$?" 2 "a path after a colon is a path too"
python3 "$Q" hosts put --host alpha --file "$T/row.json" > /dev/null 2> "$T/err"; check "$?" 2 "hosts put takes no --host: a host puts its own row"
echo "hosts put: an older sampler's checks, and features"
python3 -c "import json,sys; d=json.load(open(sys.argv[1])); d['checks'] = {'busy': 'x', 'cap': 3, 'waiting': 0}; json.dump(d, open(sys.argv[2], 'w'))" "$T/row.json" "$T/row-ck.json"
python3 "$Q" hosts put --file "$T/row-ck.json" > /dev/null 2> "$T/err"; check "$?" 2 "a check count that is no whole number is refused"
has "$(cat "$T/err")" "checks is {busy, cap, waiting}" "  and says why"
python3 -c "import json,sys; d=json.load(open(sys.argv[1])); d['checks'] = {'busy': 1, 'slots': 2}; json.dump(d, open(sys.argv[2], 'w'))" "$T/row.json" "$T/row-ck2.json"
python3 "$Q" hosts put --file "$T/row-ck2.json" > /dev/null 2>&1; check "$?" 2 "a check key the schema lacks is refused"
python3 -c "import json,sys; d=json.load(open(sys.argv[1])); d['features'] = ['Mac OS']; json.dump(d, open(sys.argv[2], 'w'))" "$T/row.json" "$T/row-ft.json"
python3 "$Q" hosts put --file "$T/row-ft.json" > /dev/null 2> "$T/err"; check "$?" 2 "a feature that is no feature name is refused"
has "$(cat "$T/err")" "features is a list of feature names" "  and says why"
python3 -c "import json,sys; d=json.load(open(sys.argv[1])); d['features'] = 'macos'; json.dump(d, open(sys.argv[2], 'w'))" "$T/row.json" "$T/row-ft2.json"
python3 "$Q" hosts put --file "$T/row-ft2.json" > /dev/null 2>&1; check "$?" 2 "features as a string, not a list, is refused"
echo off > "$(cfg_own wharf-runs/queue-repo)"
check "$(python3 "$Q" hosts put --file "$T/row.json" >/dev/null 2>&1; echo $?)" 6 "no queue home: exit 6, nothing written"
echo "$T/home.git" > "$(cfg_own wharf-runs/queue-repo)"

echo "dispatch-queue hosts get, and a torn row"
got=$(python3 "$Q" hosts get)
check "$(echo "$got" | j 'sorted(d["rows"]), d["torn"], d["unreadable"]')" "(['alpha', 'beta'], [], None)" "get: every row"
# a torn row for a third host, written straight into the home (no put would write one)
blob=$(printf 'not json{' | git --git-dir="$T/home.git" hash-object -w --stdin)
tree=$( { git --git-dir="$T/home.git" ls-tree refs/regatta/hosts:hosts; printf '100644 blob %s\tgamma.json\n' "$blob"; } | git --git-dir="$T/home.git" mktree)
root=$(printf '040000 tree %s\thosts\n' "$tree" | git --git-dir="$T/home.git" mktree)
git --git-dir="$T/home.git" update-ref refs/regatta/hosts "$(git --git-dir="$T/home.git" commit-tree "$root" -m torn)"
got=$(python3 "$Q" hosts get)
check "$(echo "$got" | j 'd["rows"]["gamma"], d["torn"], d["rows"]["beta"]["host"]')" "(None, ['gamma'], 'beta')" "a torn row reads null and is named; the others read"
check "$(python3 "$Q" hosts put --file "$T/row-changed.json" | j 'd["result"]')" "pushed" "a put beside a torn row works"
python3 -c "import json,sys; d=json.load(open(sys.argv[1])); d['slots']['busy'] = 99; json.dump(d, open(sys.argv[2], 'w'))" "$T/row.json" "$T/row-4.json"
python3 "$Q" hosts put --file "$T/row-4.json" > /dev/null
check "$(git --git-dir="$T/home.git" cat-file blob refs/regatta/hosts:hosts/gamma.json)" "not json{" "  and keeps the torn row as it was, never parsed or dropped"
# a file and a folder no put wrote, beside the rows
nb=$(printf 'notes\n' | git --git-dir="$T/home.git" hash-object -w --stdin)
sub=$(printf '100644 blob %s\told.json\n' "$nb" | git --git-dir="$T/home.git" mktree)
# two names git quotes in its plain listing: a non-ASCII one (per the host's core.quotePath) and one with a quote
tree=$( { git --git-dir="$T/home.git" ls-tree -z refs/regatta/hosts:hosts
          # one record an argument: a `\0` before the next mode's digits would read as one octal escape
          printf '%s\0' "100644 blob $nb"$'\t'README "040000 tree $sub"$'\t'legacy "100644 blob $nb"$'\t'$'caf\303\251.md' \
            "100644 blob $nb"$'\t''with"quote'
        } | git --git-dir="$T/home.git" mktree -z)
root=$(printf '100644 blob %s\tREADME.md\n040000 tree %s\thosts\n' "$nb" "$tree" | git --git-dir="$T/home.git" mktree)
git --git-dir="$T/home.git" update-ref refs/regatta/hosts "$(git --git-dir="$T/home.git" commit-tree "$root" -m foreign)"
check "$(python3 "$Q" hosts put --refresh --file "$T/row-4.json" | j 'd["result"]')" "pushed" "a put beside files and a folder it never wrote works"
want=$(printf 'README alpha.json beta.json caf\303\251.md gamma.json legacy with"quote ')
check "$(git --git-dir="$T/home.git" ls-tree -z --name-only refs/regatta/hosts:hosts | tr '\0' ' ')" "$want" "  and keeps each as it was, a name git quotes included"
check "$(git --git-dir="$T/home.git" ls-tree --name-only refs/regatta/hosts | tr '\n' ' ')" "README.md hosts retired.json " "  and what sits beside hosts/ at the ref's top"
check "$(python3 "$Q" hosts get | j 'sorted(d["rows"])')" "['alpha', 'beta', 'gamma']" "  get reads the rows alone"
# a name that is no UTF-8, one holding a CR, and a row blob of stray bytes: read as git wrote them
bad=$(printf 'x\377y' | git --git-dir="$T/home.git" hash-object -w --stdin)
tree=$( { git --git-dir="$T/home.git" ls-tree -z refs/regatta/hosts:hosts
          printf '%s\0' "100644 blob $nb"$'\t'$'caf\351.md' "100644 blob $nb"$'\t'$'cr\rname' "100644 blob $bad"$'\t'delta.json
        } | git --git-dir="$T/home.git" mktree -z)
root=$(printf '040000 tree %s\thosts\n' "$tree" | git --git-dir="$T/home.git" mktree)
git --git-dir="$T/home.git" update-ref refs/regatta/hosts "$(git --git-dir="$T/home.git" commit-tree "$root" -m bytes)"
check "$(python3 "$Q" hosts put --refresh --file "$T/row-4.json" | j 'd["result"]')" "pushed" "a put beside a name that is no UTF-8 and one with a CR works"
check "$(git --git-dir="$T/home.git" ls-tree -z --name-only refs/regatta/hosts:hosts | python3 -c 'import sys; n = sys.stdin.buffer.read().split(b"\0"); print(b"caf\xe9.md" in n, b"cr\rname" in n)')" "True True" "  and keeps both byte for byte"
check "$(python3 "$Q" hosts get | j 'd["rows"]["delta"], "delta" in d["torn"]')" "(None, True)" "a row of stray bytes reads torn, the others still read"

echo "hosts --json: the reader"
d=$(python3 "$H" --json)
check "$(echo "$d" | j 'd["hosts"]["gamma"]["no_sample"]')" "its row does not parse" "a torn ref row reads no sample"
check "$(echo "$d" | j 'd["hosts"]["beta"]["source"], d["hosts"]["alpha"]["source"]')" "('ref', 'here')" "other hosts from the ref, this host sampled here"
check "$(echo "$d" | j '[(l["label"], "home" in l, "email" in l["limits"]) for l in d["logins"]]')" "[('acct-work', False, False), ('acct-spare', False, False)]" "the logins by label, no home folder, no address"
hasnt "$d" "$T" "the page's state names no path of this host"
hasnt "$d" "example.invalid" "  nor a login's address"
hasnt "$d" "@" "  the page JSON holds no @ at all (a login's why quotes its address)"
echo "$T/no-such-home.git" > "$(cfg_own wharf-runs/queue-repo)"
d=$(python3 "$H" --json)
check "$(echo "$d" | j 'd["ref"]["offline"]')" "the queue home did not answer; its last fetch shown" "a home that does not answer: fixed words"
hasnt "$d" "no-such-home" "  never git's line, which quotes the home's address"
echo off > "$(cfg_own wharf-runs/queue-repo)"
check "$(python3 "$H" --json | j 'sorted(d["hosts"]), d["ref"]["unreadable"]')" "(['alpha'], 'no queue home here (wharf-runs/queue-repo)')" "no queue home: this host alone, and the ref said unreadable"
echo "$T/home.git" > "$(cfg_own wharf-runs/queue-repo)"

echo "the queue as the page reads it"
cat > "$T/drive.py" <<'PY'
import importlib.machinery, importlib.util, json, sys
ld = importlib.machinery.SourceFileLoader("hosts", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("hosts", ld)); ld.exec_module(m)
q = {"entries": [
    {"qid": "fleet:open--a", "key": "open--a", "topic": "a", "repo": "open", "state": "queued", "priority": "normal", "ship_at": 1700000100,
     "args": ["--note", "the session's words"], "env": {"DISPATCH_SKIPPER": "x"}, "by": "0123abcd-ffff-4444", "cwd": sys.argv[2],
     "host": "alpha", "pin_kind": "typed", "pin_why": "live key in " + sys.argv[2] + " see https://example.invalid/x",
     "start_hold": "held: below the start floor (high)", "start_hold_on": "alpha",
     "finish_hold": "a finish below normal is held (priority low): no host claims a landing below normal; raise it with `autofinish-run <worktree> --priority high`",
     "wip_hold": "held: open has 23 open PRs, 16 of ships as old (limit 15)",
     "after": [{"branch": "claude/alpha/2026-11-01-b"}], "last_refusal": "no room in " + sys.argv[2]},
    {"qid": "fleet:open--c", "key": "open--c", "topic": "c", "repo": "open", "state": "queued", "ship_at": 1700000100, "confined": True},
    {"qid": "local=vault:secret--d", "key": "secret--d", "topic": "d", "repo": "secret", "state": "queued"},
    {"qid": "local=_spawn:open--e", "key": "open--e", "topic": "e", "repo": "open", "state": "queued"},
    {"qid": "fleet:open--f", "key": "open--f", "topic": "f", "repo": "open", "state": "queued", "kind": "finish"},
    {"qid": "fleet:secret--g", "key": "secret--g", "topic": "g", "repo": "secret", "state": "queued", "kind": "finish", "confined": False,
     "host": "beta", "pin_kind": "typed", "pin_why": "a private reason", "last_refusal": "a private refusal", "by": "89abcdef-1111"},
    {"qid": "local=_land:open--k", "key": "open--k", "topic": "k", "repo": "open", "state": "queued", "kind": "landing"},
    {"qid": "fleet:open--h", "key": "open--h", "topic": "h", "repo": "open", "state": "queued", "host": "beta", "pin_kind": "",
     "args": ["--account", "acct-hidden"],
     "pinned_why": "commits origin lacks in its worktree here (abc1234567)", "by": "someone@example.invalid"},
    {"qid": "fleet:open--i", "key": "open--i", "topic": "i", "repo": "open", "state": "queued", "host": "beta",
     "args": ["--account", "acct-hidden", "--login-prefer"],
     "wip_hold": "held: secret has 16 open PRs (limit 15)",
     "pinned_why": "uncommitted work in " + sys.argv[2] + "/wt on claude/alpha/2026-11-01-i", "pin_kind": "weird"},
    {"qid": "fleet:open--j", "key": "open--j", "topic": "j", "repo": "open", "state": "running", "host": "beta", "uncertain": True, "unseen_s": 1800,
     "pinned_why": "a reason no held_here writes yet"},
    {"qid": "fleet:open--l", "key": "open--l", "topic": "l", "repo": "open", "state": "queued", "kind": "finish", "host": "beta",
     "pin_kind": "typed", "pinned_why": "moved from this host's landing queue (finish-as-task)", "by": "4567cdef-0000-1111",
     "pin_why": "the landing ladder holds it (money in the diff (docs/price.md: 4800/mo)), judged by this host's plans",
     "finish": {"by": "sweep", "rule": "C", "merge": False, "hold": False, "from": "beta"}, "tip": "f" * 40},
    {"qid": "fleet:open--r", "key": "open--r", "topic": "r", "repo": "open", "state": "relayed", "priority": "high", "running_on": None,
     "session": "", "ran_on": "beta", "relayed_at": 1700000000, "args": ["--note", "the asker's words"], "env": {"DISPATCH_SKIPPER": "x"}},
    {"qid": "fleet:open--p", "key": "open--p", "topic": "p", "repo": "open", "state": "parked", "ran_on": "beta", "shown_built": True,
     "park": {"reason": "built; claude/alpha/2026-11-01-p in " + sys.argv[2], "cls": "person", "code": "land", "wake": "landed"}},
    {"qid": "fleet:open--q", "key": "open--q", "topic": "q", "repo": "open", "state": "parked",
     "park": {"reason": "its budget is spent", "cls": "budget", "code": "budget"}},
    {"qid": "fleet:open--d", "key": "open--d", "topic": "d", "repo": "open", "state": "parked", "shown_built": True,
     "park": {"reason": "built; its landing was refused (mode ask)", "cls": "person", "code": "launch-declined", "wake": "landed"}},
    {"qid": "fleet:open--x", "key": "open--x", "topic": "x", "repo": "open", "state": "done"}],
    "unreadable": False}
print(json.dumps(m.queue_view(q), sort_keys=True))
PY
v=$(python3 "$T/drive.py" "$H" "$T/projects/open")
check "$(echo "$v" | j '[e["qid"] for e in d["entries"]][:4], d["dropped"]')" "(['fleet:open--a', 'fleet:open--c', 'fleet:open--f', 'fleet:secret--g'], 4)" "the fleet store kept, a finish among it, a confined entry and a confidential repo's finish named; a scope's, _spawn's, the old local=_land and a done job dropped"
check "$(echo "$v" | j '[e for e in d["entries"] if e.get("confidential")]')" \
  "[{'confidential': True, 'kind': None, 'priority': None, 'qid': 'fleet:open--c', 'repo': 'open', 'state': 'queued', 'topic': 'c'}, {'confidential': True, 'kind': 'finish', 'priority': None, 'qid': 'fleet:secret--g', 'repo': 'secret', 'state': 'queued', 'topic': 'g'}]" \
  "  each by its repo, topic, state and kind alone"
check "$(CLAUDE_REPOS_JSON="$T/repos-held.json" python3 "$T/drive.py" "$H" "$T/projects/open" | j '[e["qid"] for e in d["entries"] if e.get("confidential")], d["dropped"]')" "(['fleet:open--c', 'fleet:secret--g'], 4)" "  a guard-listed repo's entry matches the unlisted control"
check "$(CLAUDE_REPOS_JSON="$T/repos-torn.json" python3 "$T/drive.py" "$H" "$T/projects/open" | j '[e["qid"] for e in d["entries"]][:4], d["dropped"], d["fence_unreadable"], all(e.get("confidential") and "after" not in e and "pin_why" not in e for e in d["entries"])')" "(['fleet:open--a', 'fleet:open--c', 'fleet:open--f', 'fleet:secret--g'], 4, True, True)" "a torn registry keeps local stores out and projects eligible fleet entries confidential with fence_unreadable"
check "$(CLAUDE_REPOS_JSON="$T/no-such-registry.json" python3 "$T/drive.py" "$H" "$T/projects/open" | j '[e["qid"] for e in d["entries"]][:4], d["dropped"], d["fence_unreadable"], all(e.get("confidential") for e in d["entries"])')" "(['fleet:open--a', 'fleet:open--c', 'fleet:open--f', 'fleet:secret--g'], 4, True, True)" "  and so does a missing configured registry"
cat > "$T/typed.py" <<'PY'
import importlib.machinery, importlib.util, os, sys
ld = importlib.machinery.SourceFileLoader("hosts", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("hosts", ld)); ld.exec_module(m)
os.makedirs(os.path.join(str(m.common.PROJECTS), "typed-sub", "plans"), exist_ok=True)
import subprocess
subprocess.run(["git", "init", "-q", os.path.join(str(m.common.PROJECTS), "typed-co")], check=True)
torn = os.path.join(str(m.common.PROJECTS), "typed-torn")
subprocess.run(["git", "init", "-q", torn], check=True)
with open(os.path.join(torn, ".git", "config"), "w") as f:
    f.write("[core\n")
words = ["typed-torn/plan", "clients/kit", "typed-sub/plans", "../kit", "/srv/kit", "~acct-a/kit", "a/.git", "typed-co/gone-plan/a", "typed-sub/new"]
print([e["repo"] for e in m.queue_view({"entries": [{"qid": "fleet:x", "topic": "t", "state": "queued", "repo": w} for w in words]})["entries"]])
PY
check "$(CLAUDE_REPOS_JSON="$T/repos-torn.json" python3 "$T/typed.py" "$H")" "[None, 'clients/kit', None, None, None, None, None, None, 'typed-sub/new']" \
  "  a typed repo key with no clone here keeps its name on a torn registry; a subfolder (gone ones too, and of a checkout git cannot read), a path and a dot folder do not"
cat > "$T/typed-read.py" <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("hosts", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("hosts", ld)); ld.exec_module(m)
reg = {"repos": {"far/repo": {}}, "scopes": {"sec": {"confidential": True, "repos": ["glob-only/*", "far/repo", "node", "node/kit", "Upper", "/srv/x/projects/away", "~a\0b"]}}}
m.common.read_registry = lambda *a, **k: (reg, False)
words = ["glob-only/newrepo", "glob-only/other", "far/repo", "far/repo/gone-plan", "node", "node/drafts"]
q = m.queue_view({"entries": [{"qid": "fleet:x", "topic": "t", "state": "queued", "repo": w, "confined": w == "node/drafts"} for w in words]})
print(q["fence_unreadable"], [(e["qid"], e["repo"], e.get("confidential")) for e in q["entries"]])
print([m.named_repo(w, reg, typed=True) for w in ("upper/drafts", "Upper/drafts", "away/drafts", "node/kit", "nodex", "elsewhere/kit")])
PY
typed_read="$(python3 "$T/typed-read.py" "$H")"
check "$(printf '%s\n' "$typed_read" | tail -1)" "[None, None, None, 'node/kit', 'nodex', 'elsewhere/kit']" \
  "  …nor one below a listed repo in another letter case or by another home's path; a listed repo below another keeps its name, and an entry no path can be stops nothing"
check "$(printf '%s\n' "$typed_read" | sed '$d')" "False [('fleet:glob-only/newrepo--t', 'glob-only/newrepo', True), ('fleet:glob-only/other--t', 'glob-only/other', True), ('fleet:far/repo--t', 'far/repo', True), ('fleet:?--t', None, True), ('fleet:node--t', 'node', True), ('fleet:?--t', None, True)]" \
  "  a registry that reads: a confidential entry only a glob takes, no clone here, keeps its typed key, so no two share a qid; a folder below a repo not cloned here, registered or in a scope's list alone, does not"
cat > "$T/built.py" <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("hosts", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("hosts", ld)); ld.exec_module(m)
e = {"key": "secret--p", "topic": "p", "repo": "secret", "state": "parked", "park": {"reason": "built; docs/plan.md", "cls": "person"}}
q = m.queue_view({"entries": [dict(e, qid="fleet:secret--p", shown_built=True), dict(e, qid="fleet:secret--q", topic="q")]})
print(q["parked"], q["built"], sorted(x["park"] for x in q["entries"]), "plan.md" in str(q))
PY
cat > "$T/topic.py" <<'PY'
import importlib.machinery, importlib.util, sys
sys.dont_write_bytecode = True
l = importlib.machinery.SourceFileLoader("hosts_topic", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("hosts_topic", l)); l.exec_module(m)
print(hasattr(m, "name_guard"), hasattr(m, "spelt"))
print([m.branch_word(t) for t in ("zz-held", "zz-held-import", "2026-12-01-zz-held.fix", "a-retry", "free text", "")])
reg = {"repos": {"app": {}}}
e1 = m.confined_entry({"repo": "app", "topic": "zz-held-import", "state": "queued"}, "fleet", reg)
e2 = m.confined_entry({"repo": None, "topic": "valid-topic", "state": "queued"}, "fleet", reg)
e3 = m.confined_entry({"repo": "app", "topic": "free text", "state": "queued"}, "fleet", reg)
e4 = m.confined_entry({"repo": None, "topic": "free text", "state": "queued"}, "fleet", reg)
print(e1["qid"], e1["repo"], e1["topic"])
print(e2["qid"], e2["repo"], e2["topic"])
print(e3["qid"], e3["repo"], e3["topic"])
print(e4)
# no registry on a host that need have none vs an overlay that requires one: lost policy keeps eligible entries confidential
c = m.common
c.read_registry, c.repos_json = (lambda *a, **k: (None, False)), (lambda: None)
for overlay in (False, True):
    c.overlay_installed = lambda dangling_too=False, there=overlay: there
    q = m.queue_view({"entries": [{"qid": "fleet:app--a", "repo": "app", "topic": "a", "state": "queued"},
                                  {"qid": "local=sec:app--b", "repo": "app", "topic": "b", "state": "queued"}]})
    print(m.fence([{"repo": "app", "topic": "a"}])[0] is None, len(q["entries"]), q["entries"][0].get("confidential"), q["fence_unreadable"], q["dropped"])
PY
check "$(python3 "$T/topic.py" "$H")" "False False
['zz-held', 'zz-held-import', '2026-12-01-zz-held.fix', 'a-retry', None, None]
fleet:app--zz-held-import app zz-held-import
fleet:?--valid-topic None valid-topic
fleet:app--? app None
None
False 1 None False 1
True 1 True True 1" "  guard-listed topics appear in rows and qids; missing repo with valid topic and reverse each show independently; neither known drops; lost overlay registry keeps local stores out and projects fleet entries confidential"
# a repo no key names, under a folder this login may not search (its absolute path, from another login): repo is None, valid topic still shows; free text drops without raising
cat > "$T/shut.py" <<'PY'
import importlib.machinery, importlib.util, sys
sys.dont_write_bytecode = True
l = importlib.machinery.SourceFileLoader("hosts_shut", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("hosts_shut", l)); l.exec_module(m)
q = m.queue_view({"entries": [{"qid": "fleet:x--0", "repo": sys.argv[2], "topic": "a", "state": "queued", "confined": True},
                              {"qid": "fleet:x--1", "repo": sys.argv[2], "topic": "free text", "state": "queued", "confined": True},
                              {"qid": "fleet:x--2", "repo": "n" * 300, "topic": "free text", "state": "queued", "confined": True},
                              {"qid": "fleet:open--b", "repo": "open", "topic": "b", "state": "queued"}]})
print([e["qid"] for e in q["entries"]], q["dropped"])
PY
mkdir -p "$T/shut/kit"; chmod 000 "$T/shut"
check "$(python3 "$T/shut.py" "$H" "$T/shut/kit" 2>&1)" "['fleet:?--a', 'fleet:open--b'] 2" "  a confined entry whose folder does not read keeps a valid topic with repo None, drops one with neither, and ends no read"
chmod 755 "$T/shut"; rmdir "$T/shut/kit" "$T/shut"
# symlink-loop and NUL-bearing paths under a torn registry never crash named_repo, confined_rows or queue_view
cat > "$T/loop_nul.py" <<'PY'
import importlib.machinery, importlib.util, os, sys
sys.dont_write_bytecode = True
l = importlib.machinery.SourceFileLoader("hosts_ln", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("hosts_ln", l)); l.exec_module(m)
loop = sys.argv[2]
c = m.common
c.read_registry = lambda *a, **k: (None, True)
class FakeM:
    def warm(self, st): return False
    def parked(self, st): return False
rows = m.confined_rows(FakeM(), [{"repo": loop, "topic": "loop-ok", "started": 1},
                                 {"repo": "/tmp/a\x00b", "topic": "nul-ok", "started": 2},
                                 {"repo": loop, "topic": "free text", "started": 3},
                                 {"repo": "/tmp/a\x00b", "topic": "free text", "started": 4}], None)
q = m.queue_view({"entries": [{"qid": "fleet:x--0", "repo": loop, "topic": "loop-ok", "state": "queued"},
                              {"qid": "fleet:x--1", "repo": "/tmp/a\x00b", "topic": "nul-ok", "state": "queued"},
                              {"qid": "fleet:x--2", "repo": loop, "topic": "free text", "state": "queued"},
                              {"qid": "fleet:x--3", "repo": "/tmp/a\x00b", "topic": "free text", "state": "queued"}]})
print([(r["repo"], r["topic"]) for r in rows], [e["qid"] for e in q["entries"]], q["dropped"], q["fence_unreadable"])
PY
ln -s "$T/loop-repo" "$T/loop-repo"
check "$(python3 "$T/loop_nul.py" "$H" "$T/loop-repo" 2>&1)" "[(None, 'loop-ok'), (None, 'nul-ok')] ['fleet:?--loop-ok', 'fleet:?--nul-ok'] 2 True" \
  "  symlink-loop and NUL-bearing repo paths under a torn registry keep valid topics without crashing confined_rows or queue_view"
rm -f "$T/loop-repo"
check "$(python3 "$T/built.py" "$H")" "1 1 ['built: its landing takes it', 'parked for a person'] False" "  a confidential built step counts as built, its park in fixed words"
check "$(echo "$v" | j 'd["entries"][0]["after"], sorted(set(d["entries"][0]) & {"args", "env", "cwd"})')" "(['b'], [])" "an entry passes its names and numbers: after by topic, no args, env or cwd"
echo "the queue's S4 fields: the pin's kind, a held pin's why in fixed words, the waiting session"
qe() { echo "$v" | python3 -c "import json,sys; e={x['qid']: x for x in json.load(sys.stdin)['entries']}[sys.argv[1]]; print(eval(sys.argv[2]))" "$1" "$2"; }
check "$(qe fleet:open--a 'e["ship_at"]')" "1700000100" "ship-order S5: the page keeps an open entry's ship_at"
check "$(qe fleet:open--c '"ship_at" in e')" "False" "  a confidential entry strips ship_at"
check "$(qe fleet:open--a 'e["start_hold"], e["start_hold_on"]')" "('held: below the start floor (high)', 'alpha')" "the page keeps the floor hold and the host that judged it"
check "$(qe fleet:open--a 'e["finish_hold"]')" "a finish below normal is held (priority low)" "the page keeps the landing floor's hold, its head only"
check "$(qe fleet:open--a 'e["wip_hold"]')" "held: open has 23 open PRs, 16 of ships as old (limit 15)" "the page keeps the per-repo open-PR hold"
check "$(qe fleet:open--i 'e["wip_hold"]')" "held: open has 16 open PRs (limit 15)" "  a wip_hold under another name (a link's target) is named by the page's own repo word"
check "$(qe fleet:open--a 'e["host"], e["pin_kind"], e["pin_why"], e["by"], e["pin_login"]')" "('alpha', 'typed', 'live key in <path> see <url>', '0123abcd', False)" "a typed pin: its host, its kind, its pin_why scrubbed of paths and URLs, the session's first 8; its run names no login"
check "$(qe fleet:open--h 'e["pin_login"]')" "True" "a run that names a login: pin_login true (repin never moves it), the label never passed"
check "$(qe fleet:open--i 'e["pin_login"]')" "False" "a login it only prefers (--login-prefer, account-drain S3): no login pin"
check "$(python3 - "$H" <<'PY'
import importlib.machinery, importlib.util, sys
from pathlib import Path
p = Path(sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("hosts", importlib.machinery.SourceFileLoader("hosts", str(p))))
importlib.machinery.SourceFileLoader("hosts", str(p)).exec_module(m)
print(m._login_marks(["--account", "acct-a", "--login-prefer", "--size-why", "--login-pin"]),
      m._login_marks(["--account", "acct-a", "--login-pin", "--size-why", "--login-prefer"]),
      m._login_marks(["--note", "--size-why", "--login-prefer"]))
PY
)" "['--login-prefer'] ['--login-pin'] ['--login-prefer']" "a free-text --size-why value equal to --login-pin or --login-prefer never corrupts pin_login"
hasnt "$v" "acct-hidden" "  the login's label is nowhere in the page's queue"
check "$(qe fleet:open--h 'e["pin_kind"], e["pinned_why"], e["by"]')" "('', 'commits origin lacks in its worktree there', None)" "a held pin: no kind, its why in fixed words (no commit), and a by that is no id dropped"
check "$(qe fleet:open--i 'e["pin_kind"], e["pinned_why"]')" "(None, 'uncommitted work in its worktree there')" "a kind the page does not know reads null; a why naming a path and a branch is the fixed words alone"
check "$(qe fleet:open--j 'e["pinned_why"], "pin_kind" in e')" "('its worktree there holds what the step needs', False)" "a reason no list names: the general words; no pin_kind on the entry, none invented"
check "$(qe fleet:open--l 'e["kind"], e["host"], e["pin_kind"], e["pinned_why"], e["by"], e["pin_login"]')" "('finish', 'beta', 'typed', 'its worktree there holds what the step needs', '4567cdef', False)" "a finish entry carries the page's queue fields as a build does: its pin, kind, why in fixed words, by cut to 8"
check "$(qe fleet:open--l 'e["pin_why"]')" "None" "  a finish's pin_why (the ladder's hold text) never reaches the page (pin-why)"
hasnt "$v" '"finish": {' "  a finish's rights stay off the page"
hasnt "$v" "claude/alpha" "no branch text in the page's queue"
hasnt "$v" "abc1234567" "  nor a commit"
hasnt "$v" "@" "  nor an address"
hasnt "$v" "$T" "an entry's refusal text is cut of its path"
check "$(qe fleet:open--r 'e["state"], e["ran_on"], e["relayed_at"], e["priority"], sorted(set(e) & {"args", "env"})')" "('relayed', 'beta', 1700000000, 'high', [])" \
  "ask-resume-road S1: a relayed entry is shown, labelled by its state, the host it ran on and when; no args or env"
check "$(qe fleet:open--j 'e["uncertain"], e["unseen_s"]')" "(True, 1800)" "S10: the queue uncertainty flag and unseen age reach the board"
check "$(echo "$v" | j 'd["relayed"]')" "1" "  counted apart: no host claims it, so no held or waiting step"
hasnt "$v" "the asker's words" "  its note never reaches the page"
check "$(qe fleet:open--p 'e["state"], e["park"], e["ran_on"]')" "('parked', 'built: its landing takes it', 'beta')" \
  "queue-no-eat S3: a parked ledger job is shown with its park in fixed words, never the reason's text"
check "$(qe fleet:open--q 'e["park"]')" "its budget is spent" "  a budget park's fixed words"
check "$(qe fleet:open--d 'e["park"]')" "built: its landing takes it" "  a landing the judge refused is built work too (park-prevention S5)"
check "$(python3 -c 'import importlib.machinery as im, importlib.util as iu, json, sys
l = im.SourceFileLoader("hosts", sys.argv[1]); m = iu.module_from_spec(iu.spec_from_loader("hosts", l)); l.exec_module(m)
print([m.park_word(json.loads(x)) for x in sys.argv[2:]])' "$H" '{"code": "ask", "wake": "answer"}' '{"code": "ask", "cls": "person"}' '{"code": "ci", "cls": "person", "wake": "ci"}' '{"code": "vendor cap ask", "cls": "person", "wake": "answer"}' '{"code": "merge-conflict", "cls": "job", "wake": "merge-conflict"}' '{"code": "merge-conflict", "cls": "job", "wake": null}' '{"code": "land", "cls": "person", "wake": "landed"}')" \
  "['waits for an answer', 'parked for a person', 'waits for its CI', 'waits for an answer', 'conflicts with main', 'cannot run as put', 'parked for a person']" \
  "  park-prevention S2: an ask an answer wakes waits for it; a vendor ask with no wake is a person's; a ci park waits for its CI; S5: a `land` park the queue does not call built is a person's"
check "$(python3 -c 'import importlib.machinery as im, importlib.util as iu, sys
l = im.SourceFileLoader("hosts", sys.argv[1]); m = iu.module_from_spec(iu.spec_from_loader("hosts", l)); l.exec_module(m)
print(m.park_word({"cls": "handback", "code": "stuck-key", "wake": "lander-reset", "reason": "a/b stuck"}))' "$H")" \
  "handed back: waits for its cause" \
  "  park-prevention S4: a hand-back park waits for its cause, in fixed words, never a person's"
check "$(echo "$v" | j 'd["parked"], d["built"], "fleet:open--x" in [e["qid"] for e in d["entries"]]')" "(1, 2, False)" \
  "  parked counted apart, built work apart from parks (park-prevention S5); a done job (proved, cancelled or superseded) is dropped as an ended one is"

echo "the history: one point a step, a missing reading kept null"
cat > "$T/hist.py" <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("hosts", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("hosts", ld)); ld.exec_module(m)
m.history_file().unlink(missing_ok=True)
for t in (1000, 1030, 1060, 1600, 1630, 2200):
    h = m.history({"at": t, "load": {"per_core_5m": 1.0}, "mem": {"avail": None if t == 2200 else 50.0, "rate": 0.0}})
print([p[0] for p in h], h[-1][2])
PY
check "$(python3 "$T/hist.py" "$H")" "[1000, 1600, 2200] None" "claims 30 s apart replace the provisional point: about 8 h in 48; no reading is null, never 0"

echo "the load by process tree (reef-blame-fix): who used the CPU"
cat > "$T/shares.py" <<'PY'
import importlib.machinery, importlib.util, os, sys
ld = importlib.machinery.SourceFileLoader("hosts_shares", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("hosts_shares", ld)); ld.exec_module(m)
me = os.getuid()
other, builder = max(me, m.SYSTEM_UID) + 101, max(me, m.SYSTEM_UID) + 102   # two other logins, past the system accounts
table = {
    1: (0, 0, 0.3, "launchd"),                         # system
    100: (1, me, 0.1, "claude --session-id x"),        # a run's claude: a root
    101: (100, me, 2.0, "bash tests/check.sh"),        # its test, under it
    102: (101, me, 0.4, "python3 case.py"),            # a grandchild
    200: (1, other, 0.1, "/actions-runner/bin/Runner.Listener run"),
    201: (200, other, 1.5, "/actions-runner/bin/Runner.Worker spawnclient"),
    202: (201, other, 3.0, "bash check-line"),         # a CI job's suite: CI's, whoever's login
    203: (201, me, 0.5, "claude -p job"),              # a run root under a runner: the nearest mark, the run's
    204: (100, me, 0.2, "tail -f /x/_diag/Runner.Worker_1.log"),   # a run's child naming a runner as an argument: the run's
    300: (1, builder, 1.0, "codex exec"),              # another login: a builder's run
    400: (1, me, 0.4, "Code Helper"),                  # this login, outside its runs
    500: (1, 89, 0.2, "mds_stores"),                   # a system account
    600: (99999, me, 0.1, "an orphan"),                # a parent ps did not list
    700: (701, me, 0.1, "a loop"), 701: (700, me, 0.1, "its pair"),   # a ppid cycle: bounded, never a hang
}
s = m.load_shares([100, 203, 424242, "x", True], table)
print(s, m.runs_fraction(s), m.runs_fraction(None), m.runs_fraction(dict.fromkeys(m.SHARE_KEYS, 0.0)))
# wharf-runs' `check`, found by its program's path with no root naming it
checks = {
    1: (0, 0, 0.0, "launchd"),
    800: (1, me, 1.0, "bash /srv/r/modules/wharf-runs/bin/check /srv/wt"),      # its shell's first argument
    801: (800, me, 0.5, "python3 suite.py"),                                   # under it
    810: (1, me, 0.7, "/srv/r/modules/wharf-runs/bin/check --local"),          # the first word
    820: (1, other, 2.0, "bash /srv/r/modules/wharf-runs/bin/check /srv/wt"),  # another login's: that login's
    821: (820, other, 0.5, "suite"),
    830: (1, me, 0.3, "/usr/local/bin/check"),                                 # a tool of that name elsewhere
    831: (1, me, 0.2, "bash /srv/tools/bin/check"),
    840: (1, me, 0.1, "tail -f /srv/r/modules/wharf-runs/bin/check"),          # named as a later argument
    850: (1, me, 0.0, "/actions-runner/bin/Runner.Worker spawnclient"),
    851: (850, me, 0.4, "bash /srv/r/modules/wharf-runs/bin/check /srv/wt"),   # a CI job's own check: CI's load
    852: (851, me, 0.6, "suite"),
}
print(m.load_shares([], checks))
print(m.share_roots([{"pid": 7}, "x", {"pid": 9}]))
# the slot share's part: the runs, and all its other users run but CI's; another login outside the share is not its
pool = {1: (0, 0, 0.0, "init"), 10: (1, me, 1.0, "claude"), 11: (1, me, 4.0, "bash left.sh"), 20: (1, other, 2.0, "codex"),
        21: (1, other, 1.0, "bash left.sh"), 30: (1, other + 1, 1.0, "vim"), 40: (1, other, 1.0, "/r/bin/Runner.Listener")}
print([m.pool_fraction([10], t, u) for t, u in ((pool, {other}), (pool, set()), (pool, None), ({}, {other}))])
import pathlib, pwd, tempfile, types
sd = tempfile.mkdtemp(dir=sys.argv[2]); mine = pwd.getpwuid(me).pw_name
for n in (mine, "builder-x", "not-theirs", ".hid"):
    os.mkdir(os.path.join(sd, n))
real = pwd.getpwnam
pwd.getpwnam = lambda n: types.SimpleNamespace(pw_uid={"builder-x": me, "not-theirs": other}[n]) if n in ("builder-x", "not-theirs") else real(n)
m.rc_mod = lambda: types.SimpleNamespace(slot_share=lambda: sd)
os.getuid, uid = (lambda: other + 7), os.getuid   # seen by another of the share's users: the folders are all ME's
print(m.share_uids() == {me})
os.getuid = uid
print(m.share_uids())
from unittest.mock import patch
real_lstat = os.lstat
for error in (PermissionError, OSError, FileNotFoundError):
    def denied(path):
        if path == os.path.join(sd, "builder-x"):
            raise error("entry unreadable")
        return real_lstat(path)
    with patch.object(os, "lstat", side_effect=denied):
        uids = m.share_uids()
    print(uids, m.pool_fraction([], {20: pool[20]}, uids))
m.rc_mod = lambda: types.SimpleNamespace(slot_share=lambda: sd + "/gone"); print(m.share_uids())
m.rc_mod = lambda: types.SimpleNamespace(slot_share=lambda: None); print(m.share_uids())
m.rc_mod = lambda: None; print(m.share_uids())
m.rc_mod = lambda: types.SimpleNamespace(slot_share=lambda: None)
for got in ((None, "not UTF-8"), (["no/path"], None)):
    m.common.config_read = lambda k: got
    print(m.share_uids())
PY
shares=$(python3 "$T/shares.py" "$H" "$T")
check "$(echo "$shares" | sed -n 1p)" "{'runs': 3.2, 'ci': 4.6, 'logins': 1.0, 'mine': 0.7, 'system': 0.5} 0.32 None None" \
  "each tree judged once, by its nearest mark: a run's (a run under a runner too, and a run's child naming a runner), CI's, another login's, this login's other work, the system's; the runs' part of the CPU 0.32"
check "$(echo "$shares" | sed -n 2p)" "{'runs': 2.2, 'ci': 1.0, 'logins': 2.5, 'mine': 0.6, 'system': 0.0}" \
  "this login's wharf-runs check and its tree are the runs', run by its shell or by its path; another login's is that login's; a tool named check elsewhere, or the path as a later argument, is neither; a check under a CI runner is CI's"
check "$(echo "$shares" | sed -n 3p)" "[7, 9]" "share_roots: each live run's pid, nothing else"
check "$(echo "$shares" | sed -n 4p)" "[0.4, 0.1, None, None]" "the slot share's part: this login's runs and all its other users run, never CI's or a login outside it; unread is null"
check "$(echo "$shares" | sed -n '5,6p; 10,14p' | tr '\n' ' ')" "True set() None set() None None None " \
  "share_uids: the share's other users by folders they own; a share or its key that does not read, a key that names no path, or no dispatch-rc, is unread; no share is nobody"
check "$(echo "$shares" | sed -n 7,9p | tr '\n' ' ')" "None None None None None None " \
  "a listed entry whose lookup is denied, fails I/O, or disappears leaves share membership and peer-only load unread"
python3 - "$T/ps.json" <<'PY'
import json, os, sys
me = os.getuid()   # a check of this login, outside any run: the runs' by its path
json.dump([[1, 0, 0, 0.2, "launchd"], [5000, 1, me, 1.5, "bash /srv/r/modules/wharf-runs/bin/check /srv/wt"], [5001, 5000, me, 0.5, "suite"],
           [900, 1, max(me, 1000) + 101, 0.0, "Runner.Listener"], [901, 900, max(me, 1000) + 101, 6.0, "Runner.Worker"]], open(sys.argv[1], "w"))
PY
row=$(HOSTS_PS_FILE="$T/ps.json" python3 "$H" sample --no-history)
check "$(echo "$row" | j 'd["history"][-1][5], [k for k in d if "pool" in k]')" "(0.24, [])" \
  "…and the slot share's as a sixth: on a host with no share, the runs' part. The row has no field for it (each sample would be a push)"
check "$(echo "$row" | j 'd["load_by"], d["history"][-1][4]')" "({'ci': 6.0, 'logins': 0.0, 'mine': 0.0, 'runs': 2.0, 'system': 0.2}, 0.24)" \
  "sample: a running check's tree is the runs', the row says load_by, and its history point carries the runs' part as a fifth number"
check "$(HOSTS_PS_FILE="$T/no-such.json" python3 "$H" sample --no-history | j '"load_by" in d, d["history"][-1][4]')" "(False, None)" \
  "processes that do not read: no load_by, the point's fifth null (reef then judges the whole load)"
cat > "$T/readings.py" <<'PY'
import importlib.machinery, importlib.util, os, subprocess, sys, time
ld = importlib.machinery.SourceFileLoader("hosts_readings", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("hosts_readings", ld)); ld.exec_module(m)
out = []
out.append([m.ps_seconds(v) for v in ("  0:00.05", "123:45.67", "1:02:03", "1-02:03:04")])
# two readings a second apart: (ppid, uid, seconds, command, sums children)
a = {1: (0, 0, 100.0, "init", True), 10: (1, 5, 50.0, "holder", True), 11: (10, 5, 7.0, "bash", True),
     12: (11, 5, 30.0, "python", True), 20: (1, 5, 9.0, "lone", True), 30: (1, 5, 4.0, "nosum", False),
     31: (30, 5, 6.0, "kid", True)}
# 11 and 12 ended in the span (12's 30.4 s reaped into 11, 11's 7.1 + 30.4 into 10); 21 born; 31 ended, 30 sums none
b = {1: (0, 0, 100.0, "init", True), 10: (1, 5, 50.0 + 0.1 + 7.1 + 30.4, "holder", True),
     20: (1, 5, 9.5, "lone", True), 21: (20, 5, 0.3, "born", True), 30: (1, 5, 4.2, "nosum", False)}
t = m.table_from(a, b, 1.0)
out.append({p: round(v[2], 2) for p, v in sorted(t.items())})
# either reading empty is no reading (a first one missing would charge every process its whole life)
seq = iter([{}, b])
m.proc_reading = m.ps_reading = lambda: next(seq)
out.append(m.cpu_table(wait=0))
print(out[0]); print(out[1]); print(out[2])
PY
r=$(python3 "$T/readings.py" "$H")
check "$(echo "$r" | sed -n 1p)" "[0.05, 7425.67, 3723.0, 93784.0]" "ps_seconds reads BSD ps's mm:ss.hh, hh:mm:ss and dd-hh:mm:ss"
check "$(echo "$r" | sed -n 2p)" "{1: 0.0, 10: 0.6, 20: 0.5, 21: 0.3, 30: 0.2}" \
  "table_from: a child and its grandchild ending in the span take their earlier time off the live holder (0.6, not 37.6); one born in it counts whole; a parent that sums no children keeps its own growth"
check "$(echo "$r" | sed -n 3p)" "None" "a first reading that came back empty: no table, never lifetimes as one second"
cat > "$T/realroad.py" <<'PY'
import importlib.machinery, importlib.util, os, subprocess, sys, time
ld = importlib.machinery.SourceFileLoader("hosts_road", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("hosts_road", ld)); ld.exec_module(m)
# a run whose work is short-lived children (a suite's shape): the real reading on this OS must see them. Each loop's
# own tree alone is judged, so another session's check or run on this machine cannot make a case pass
def seen(args, roots):
    loop = subprocess.Popen(args)
    def under(t, p):
        for _ in range(64):
            if p == loop.pid:
                return True
            p = t[p][0] if p in t else 0
        return False
    try:
        time.sleep(0.5)
        best = 0.0
        for _ in range(3):
            t = m.cpu_table(wait=1.0) or {}
            mine = {p: v for p, v in t.items() if under(t, p)}
            best = max(best, (m.load_shares(roots(loop.pid), mine) or {}).get("runs", 0.0))
    finally:
        loop.kill()
    return "seen" if best >= 0.2 else "missed %.2f" % best
print(seen(["bash", "-c", "while :; do python3 -c 't=0\nfor i in range(400000): t+=i'; done"], lambda p: [p]))
print(seen([sys.argv[2]], lambda p: []))
PY
mkdir -p "$T/peer/modules/wharf-runs/bin"; FAKE="$T/peer/modules/wharf-runs/bin/check"   # a looping stand-in under check's path
printf '#!/usr/bin/env bash\nwhile :; do python3 -c "t=0\nfor i in range(400000): t+=i"; done\n' > "$FAKE"; chmod +x "$FAKE"
road=$(env -u HOSTS_PS_FILE python3 "$T/realroad.py" "$H" "$FAKE")
check "$(echo "$road" | sed -n 1p)" "seen" "the real reading on this OS sees a loop of short-lived children as the run's (round 1 and 2 of the build review: they read 0 before)"
check "$(echo "$road" | sed -n 2p)" "seen" "  and a script at wharf-runs/bin/check, started by its path with no root naming it, is the runs' as this OS names its command"
cat > "$T/lbput.py" <<'PY'
import importlib.machinery, importlib.util, json, sys
ld = importlib.machinery.SourceFileLoader("dq_lb", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("dq_lb", ld)); ld.exec_module(m)
row = json.load(open(sys.argv[2]))
ok = m.row_refusal(dict(row, load_by={"runs": 2.0, "ci": 6.0}), row["host"])
bad = [m.row_refusal(dict(row, load_by=v), row["host"]) for v in ({"runs": "2"}, {"Runs!": 1.0}, [1, 2], {"runs": True}, {"runs": -1})]
same = m.row_sig(dict(row, load_by={"runs": 1.0})) == m.row_sig(dict(row, load_by={"runs": 7.0}))
print(ok, all(b and "load_by" in b for b in bad), same)
held = {"fleet:tide--s1": "no login has room (build: acct-a week), lifts by Mon 11:00 UTC"}
lh = [m.row_refusal(dict(row, login_holds=v), row["host"]) for v in (held, {"a": 1}, ["a"], {str(i): "x" for i in range(41)}, {"a": "x" * 201})]
print(lh[0], all(b and "login_holds" in b for b in lh[1:]), m.row_sig(dict(row, login_holds=held)) != m.row_sig(row))
PY
python3 "$T/lbput.py" "$Q" "$T/row.json" > "$T/lbput.out"
check "$(sed -n 1p "$T/lbput.out")" "None True True" "dispatch-queue's put takes load_by as {class: cores}, refuses another shape, and a change of it alone is no push"
check "$(sed -n 2p "$T/lbput.out")" "None True True" "  and login_holds as {entry: words}, another shape refused, a change a push (queue-root-cause S4)"

echo "dispatch-queue's sample_soon: the sweep and the claim start the sampler"
cat > "$T/soon.py" <<'PY'
import importlib.machinery, importlib.util, sys, types
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("dq", ld)); ld.exec_module(m)
p = m.sample_soon()
print("started" if p else "none")
if p:
    p.wait(120)
    print("again:", "started" if m.sample_soon() else "none")
    import subprocess
    ref = lambda: subprocess.run(["git", "--git-dir=" + sys.argv[2], "rev-parse", "refs/regatta/hosts"], capture_output=True, text=True).stdout
    before = ref()
    f = m.sample_soon(refresh=True)
    print("the sweep's:", "started" if f else "none")
    if f:
        f.wait(120)
        # the row says what the claim's said a moment ago: only --refresh, passed on to the put, moves the ref
        print("moved:", ref() != before)
PY
STAMP="$HL/Caches/run-seed/queue/hosts-sample.stamp"   # dispatch-queue's qdir(): the sampler's last start
rm -f "$STAMP"
check "$(python3 "$T/soon.py" "$Q" "$T/home.git")" "started
again: none
the sweep's: started
moved: True" "sample_soon starts the sampler, not twice within SAMPLE_GAP, and the sweep's (refresh) whatever the gap, which puts an unchanged row"
# the sampler's lock: a claim's gives way to one holding it, the sweep's waits for it and then puts
LK="$HL/Caches/lighthouse/hosts-sample.lock"; mkdir -p "$(dirname "$LK")"
python3 -c "import fcntl, sys, time; f = open(sys.argv[1], 'w'); fcntl.flock(f, fcntl.LOCK_EX); open(sys.argv[2], 'w').close(); time.sleep(4)" "$LK" "$T/held" &
holder=$!
for _ in $(seq 1 100); do [ -e "$T/held" ] && break; sleep 0.1; done   # polled: a fixed sleep raced a loaded Mac
has "$(python3 "$H" sample --put 2>&1)" "another sample is putting this host's row" "a claim's sampler gives way to one holding the lock"
check "$(python3 "$H" sample --put --refresh | j 'd["result"]')" "pushed" "the sweep's waits for the lock, then puts"
wait "$holder" 2>/dev/null
check "$(python3 "$Q" hosts get | j 'd["rows"]["alpha"]["limits"]["cap"], d["rows"]["alpha"]["slots"]["busy"]')" "(3, 1)" "  its row reached the ref (the stand-in's slots, not the 99 put by hand)"
# bounded --refresh lock wait (node-sweep-starved): a stuck sampler does not stack a second --refresh for 8 min
rm -f "$T/held2" "$T/held2-go"
python3 - "$LK" "$T/held2" "$T/held2-go" <<'PY' &
import fcntl, os, sys, time
f = open(sys.argv[1], "a")
fcntl.flock(f, fcntl.LOCK_EX)
open(sys.argv[2], "w").close()
end = time.monotonic() + 30
while not os.path.exists(sys.argv[3]) and time.monotonic() < end:
    time.sleep(0.05)
PY
holder2=$!
for _ in $(seq 1 100); do [ -e "$T/held2" ] && break; sleep 0.1; done
t0=$(date +%s)
out=$(HOSTS_LOCK_WAIT=1 python3 "$H" sample --put --refresh 2>&1)
t1=$(date +%s)
: > "$T/held2-go"
wait "$holder2" 2>/dev/null
has "$out" "another sample is putting this host's row" "a --refresh sample stops once HOSTS_LOCK_WAIT passes instead of stacking for 8 min"
check "$([ $((t1 - t0)) -lt 15 ] && echo quick || echo slow)" "quick" "  …returning promptly after HOSTS_LOCK_WAIT"
# hosts.run() kills a timed-out peer cleanly and returns (None, "") without hanging
cat > "$T/run-timeout.py" <<'PY'
import importlib.machinery, importlib.util, os, sys, time
ld = importlib.machinery.SourceFileLoader("hosts_to", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("hosts_to", ld)); ld.exec_module(m)
slow = os.path.join(sys.argv[2], "slow-peer")
open(slow, "w").write("import time\ntime.sleep(60)\n")
os.environ["HOSTS_TOOL_HEADROOM"] = slow
t0 = time.monotonic()
rc, out = m.run("headroom", timeout=1)
dt = time.monotonic() - t0
print(rc is None, out == "", dt < 8.0)
PY
check "$(python3 "$T/run-timeout.py" "$H" "$T")" "True True True" "hosts.run kills a timed-out peer cleanly without hanging"

echo "the sweep's sampler re-reads the logins cooling down, at most hourly (reread_soon; claude-lock-reread)"
RS="$HL/Caches/lighthouse/account-reread.at"; RO="$HL/Caches/lighthouse/account-reread.out"
calls() { local n; for _ in $(seq 1 100); do n=$(cat "$T/reread-calls" 2>/dev/null | wc -l | tr -d ' '); [ "$n" -ge "$1" ] && break; sleep 0.1; done; echo "$n"; }
check "$(calls 1)" 1 "the sweep's two samples above started account reread once (the second within the hour)"
check "$([ -s "$RS" ] && echo stamped):$(grep -c '^== .* account reread$' "$RO"):$(grep -c 'no row here is cooling down' "$RO")" "stamped:1:1" \
  "  stamped, its lines in account-reread.out under a dated head"
python3 "$H" sample --put > /dev/null
python3 -c "import time,sys; open(sys.argv[1], 'w').write(str(time.time() - 3601))" "$RS"
python3 "$H" sample --put > /dev/null
check "$(calls 2)" 1 "a claim's sample (no --refresh) never starts it, the hour past or not (polled 10 s for a second)"
python3 "$H" sample --put --refresh > /dev/null
check "$(calls 2)" 2 "the sweep's sample past the hour starts it again"
echo 99999999999 > "$RS"
python3 "$H" sample --put --refresh > /dev/null
check "$(calls 3)" 3 "a stamp later than now (a clock stepped back) is stale, never an hour that lasts until the clock catches up"
python3 "$H" sample --put --refresh > /dev/null
check "$(calls 4)" 3 "  and the next sweep within the hour starts none (polled 10 s for a fourth)"
rm -f "$STAMP"
echo off > "$(cfg_own wharf-runs/hosts-sample)"
check "$(python3 "$T/soon.py" "$Q" "$T/home.git")" "none" "wharf-runs/hosts-sample off: no sampler"
rm -f "$(cfg_own wharf-runs/hosts-sample)"

cat > "$T/retired-read.py" <<'PY'
import argparse, importlib.machinery, sys
h = importlib.machinery.SourceFileLoader("retired_hosts", sys.argv[1]).load_module()
h.host_here = lambda: "beta"
h.login_rows = lambda: []
h.peer_records = lambda: []
retired = {"beta": {"at": 1, "who": "acct-owner", "from": "alpha", "why": "machine reclaimed"}}
def run_json(name, *args, **kwargs):
    if args == ("hosts", "get"):
        # Even an old cached view still holding the raw row must not bring a retired host back.
        return {"rows": {"alpha": {"host": "alpha"}, "beta": {"host": "beta"}}, "retired": retired}
    if args == ("list", "--all", "--json"):
        return {"entries": []}
    raise AssertionError(args)
h.run_json = run_json
def sample(*a, **k):
    raise AssertionError("a retired local host must not sample")
h.sample = sample
d = h.read()
assert list(d["hosts"]) == ["alpha"] and d["retired"]["beta"]["why"] == "machine reclaimed"
h.cmd_read(argparse.Namespace(json=False))

for response in ({"rows": {}, "unreadable": "retirement register torn", "retired": None},
                 {"rows": {}, "unreadable": "retirement register torn"}, None):
    h.run_json = lambda name, *args, **kwargs: response if args == ("hosts", "get") else {"entries": []}
    d = h.read()
    assert "beta" not in d["hosts"] and d["retired"] is None and d["ref"]["unreadable"]
    h.cmd_read(argparse.Namespace(json=False))
print("unknown retirement status never samples the local host")

sampled = []
h.run_json = lambda name, *args, **kwargs: {"rows": {}, "retired": {}} if args == ("hosts", "get") else {"entries": []}
h.sample = lambda *a, **k: sampled.append(True) or {"host": "beta"}
d = h.read()
assert sampled == [True] and d["hosts"]["beta"]["source"] == "here" and d["retired"] == {}
print("a verified empty register permits local sampling")

# no wharf-runs on this host: no queue and no register, and this host's own row still shows (the landing review)
sampled.clear()
h.run_json = lambda name, *args, **kwargs: None
real_peer = h.peer
h.peer = lambda name: None if name == "dispatch-queue" else real_peer(name)
d = h.read()
assert sampled == [True] and d["hosts"]["beta"]["source"] == "here" and d["retired"] == {}, d
print("without dispatch-queue the local host still samples")

for blind in (True, False):
    row = {"host": "alpha", "runs": [{"topic": "t", "repo": "r", "confidential": True}], "fence": {"unreadable": blind, "confined": 1}}
    h.read = lambda: {"at": 1, "hosts": {"alpha": row}, "queue": {"entries": [], "unreadable": False, "fence_unreadable": blind}}
    h.cmd_read(argparse.Namespace(json=False))
PY
python3 "$T/retired-read.py" "$H" > "$T/retired-read.out" 2>&1
check "$?" "0" "retired host excluded from read(), including this host's own local sample"
has "$(cat "$T/retired-read.out")" "retired · acct-owner · machine reclaimed" "hosts text says who retired it and why"
has "$(cat "$T/retired-read.out")" "unknown retirement status never samples the local host" "torn and missing responses preserve retirement uncertainty"
has "$(cat "$T/retired-read.out")" "a verified empty register permits local sampling" "an empty register still allows local sampling"
has "$(cat "$T/retired-read.out")" "without dispatch-queue the local host still samples" "a lighthouse without wharf-runs still shows this host's row"
check "$(grep -c '1 runs (+1 not named), registry unreadable' "$T/retired-read.out") $(grep -c 'queue: 0 entries, registry unreadable' "$T/retired-read.out")" "1 1" \
  "hosts text says a registry did not read, on the host's line and the queue's, and calls none of its runs confidential"
has "$(cat "$T/retired-read.out")" "1 runs (1 confidential) (+1 confined) ·" "  while a judged confidential run is still counted as one"

# two laptops (docs/two-laptops-2026-11-19.md): every host regatta/laptops names reads as a laptop, not only this Mac's
role_of() { python3 - "$H" "$1" <<'PY'
import importlib.machinery, importlib.util, sys
l = importlib.machinery.SourceFileLoader("hosts_under_test", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("hosts_under_test", l)); l.exec_module(m)
r = m.role(sys.argv[2])
print(r if r in ("laptop", "dispatch host") else "other")
PY
}
check "$(role_of otherbook | tail -1) $(role_of laptop | tail -1)" "other laptop" "role: one laptop key, another host is no laptop"
printf 'laptop\notherbook\n' > "$(cfg_own regatta/laptops)"
check "$(role_of otherbook | tail -1) $(role_of beta | tail -1)" "laptop dispatch host" "  …named in regatta/laptops: a laptop; the dispatch host as before"
rm -f "$(cfg_own regatta/laptops)"

[ "$fails" = 0 ] && echo "hosts: all passed" || { echo "hosts: $fails failed"; exit 1; }
