#!/usr/bin/env bash
# Tests for the queue's S2 first half (docs/dispatch-queue-2026-10-25.md): what starts a queued entry with
# nobody retrying — the watcher's claim (dispatch-rc), the queue-sweep job and the pending poll
# (dispatch-queue jobs, poll), G3's event_at — and the S1 landing reviews' items carried to S2, one case
# each. S1's own cases stay in test_dispatch.sh; this suite is apart so the two halves of S2 and S3 never
# edit one file's tail. Scratch HOME, a bare repo as the queue's home, a stand-in launchctl; no launchd
# job, session or network is touched. Every name is synthetic.
#   bash modules/wharf-runs/tests/test_queue.sh
set -u
. "$(cd "$(dirname "$0")" && pwd)/cached_start.sh"   # the Python tools below start from the bytecode cache
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
unset WEEKLY_RUN REGATTA_UNATTENDED CLAUDE_UNATTENDED AUTOFINISH_CALLER_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CLAUDE_CODE_SESSION_ID CLAUDE_CONFIG_DIR XPC_SERVICE_NAME SKIPPER_SCOPE
unset $(compgen -v | grep '^DISPATCH_')   # every DISPATCH_* a run carries (AGENTS.md: a fixed list goes stale)
export BUILDERCOIN_PUBLISH=off   # a coin row's detached put onto the hosts ref (buildercoin's publish): none in a suite
# Parts (ci-shard-split, 2026-12-22), as test_dispatch's: whole, this suite was 1,559 s of a Linux runner's time in one
# process. TEST_QUEUE_PART=k/n (n 1 or 2; unset: the whole suite, as before) runs part k; check.sh's shards queue-1 and
# queue-3 run the two as jobs of their own. Every case sits in one section, `if part_on N; then` to `fi   # part N`,
# balanced on a Linux run's seconds: part 1 has the first scripts and this file's own narrative (772 s), part 2 the other
# scripts, the test_queue_*.py files the narrative ends with and the launcher guard (787 s). The fixture between them runs
# in both. The cut is where the state is rebuilt: the narrative ends at a qreset, every config key it wrote and variable
# it exported taken back. One thing stays: dangling.py's `laptop` row on refs/regatta/hosts, which a qreset does not
# touch. It names no `protocol`, so the ledger switch reads not ready with it, as with no row, and what follows reads as
# the fixture alone. test_shards holds the file to this form, so a case outside a section, or a section no part runs,
# fails there.
PART_K=0; PART_N=1
case "${TEST_QUEUE_PART:-}" in
  "") ;;
  1/1|[12]/2) PART_K=${TEST_QUEUE_PART%/*}; PART_N=${TEST_QUEUE_PART#*/} ;;
  *) echo "FAIL TEST_QUEUE_PART must be k/n with n 1 or 2 and k no more than n, got [$TEST_QUEUE_PART]"; exit 2 ;;
esac
part_on() { [ "$PART_K" = 0 ] || [ $(( ($1 - 1) % PART_N + 1 )) = "$PART_K" ]; }   # section N runs in this part
if part_on 1; then
# each file has a scratch HOME and config dir of its own, so a few run at once (beside.py); all run, then a failure ends the suite
python3 "$(dirname "$0")/beside.py" \
  "the claim floor (wharf-runs/claim-floor): tests/test_claim_floor.py" "$(dirname "$0")/test_claim_floor.py" \
  "the claim's battery, swap and disk limits and the slot a small cap keeps for high work: tests/test_high_slot.py" "$(dirname "$0")/test_high_slot.py" \
  "a confidential scope's shared queue (scope-queue): tests/test_scope_queue.sh" "$(dirname "$0")/test_scope_queue.sh" \
  "a --pin of another host on the queue, no ssh road (handback-host-queue): tests/test_pin_queue.sh" "$(dirname "$0")/test_pin_queue.sh" \
  "the answer store and the resume put (ask-resume-road S2): tests/test_resume_queue.sh" "$(dirname "$0")/test_resume_queue.sh" \
  "what this host could claim now (dispatch-queue claimable, reef's run demand): tests/test_claimable_here.py" "$(dirname "$0")/test_claimable_here.py" \
  "the claim asks for login room first (queue-root-cause S4): tests/test_claim_admission.py" "$(dirname "$0")/test_claim_admission.py" \
  "the commit a put or a wake found its branch at (queue-root-cause S16): tests/test_queue_tips.py" "$(dirname "$0")/test_queue_tips.py" \
  "the third blind reader's rounds counted over the fleet (third-reader-redo S2): tests/test_queue_trial.py" "$(dirname "$0")/test_queue_trial.py" \
  "a parked job or queued dead-dependency wait told to its scope's own skipper, over Talk alone, the pass that reserves that ask and overdue cards (park-wakes-redo S6, S7, S18, S23, S24, S25, S27, S28): tests/test_redrive_ask.py" "$(dirname "$0")/test_redrive_ask.py" \
  "a build parked with no brief: origin's late one wakes it, 14 days with nothing to restore end it (park-wakes-redo S11): tests/test_redrive_brief.py" "$(dirname "$0")/test_redrive_brief.py" \
  "kind-4 vendor policy and scope-word Claude fallback and writes-only pass (park-wakes-redo S12): tests/test_redrive_policy.py" "$(dirname "$0")/test_redrive_policy.py" \
  "source reply approval for built parks when landings are off and recovery is on (park-wakes-redo S16): tests/test_land_approval.py" "$(dirname "$0")/test_land_approval.py" \
  "transfer proved built landings once to an eligible peer (park-wakes-redo S17): tests/test_land_transfer.py" "$(dirname "$0")/test_land_transfer.py" \
  "the ship's doc step on every line of the moves log (queue-root-cause S25): tests/test_queue_cohort.py" "$(dirname "$0")/test_queue_cohort.py" \
  "the receipts of each try to start a build or a landing (queue-root-cause S18, S33): tests/test_attempts.py" "$(dirname "$0")/test_attempts.py" \
  "the builder kick road (kicklib.kick_builders, ssh_target): tests/test_builder_kick.py" "$(dirname "$0")/test_builder_kick.py" || exit 1
fi   # part 1
if part_on 2; then
# each file has a scratch HOME and config dir of its own, so a few run at once (beside.py); all run, then a failure ends the suite
python3 "$(dirname "$0")/beside.py" \
  "shared CI, clean-base and hand-back wakes (park-wakes-redo S9): tests/test_redrive_existing.py" "$(dirname "$0")/test_redrive_existing.py" \
  "proved finish stops and reserved landing puts (park-wakes-redo S14): tests/test_park_starts.py" "$(dirname "$0")/test_park_starts.py" \
  "prepared G4 stand starts and stand-wait refunds (park-wakes-redo S15): tests/test_park_stand.py" "$(dirname "$0")/test_park_stand.py" \
  "prove kind-3 transient service recovery before requeue (park-wakes-redo S10): tests/test_redrive_transient.py" "$(dirname "$0")/test_redrive_transient.py" \
  "each host's lanes on or off in real time (dispatch host, fleet-switch): tests/test_fleet_switch.py" "$(dirname "$0")/test_fleet_switch.py" \
  "the queue's own logbook cards closed on proof, a dead entry put again once (issue loop S12): tests/test_queue_closers.py" "$(dirname "$0")/test_queue_closers.py" \
  "a retirement's tailnet step: offline machines named HOST or HOST-<n> deleted (retire-tailnet): tests/test_retire_tailnet.py" "$(dirname "$0")/test_retire_tailnet.py" \
  "a vendor run's salvage from a worktree whose hooks or git config changed (salvage-vendor-trust): tests/test_salvage_trust.py" "$(dirname "$0")/test_salvage_trust.py" \
  "row-first bounded hosts sample and no-stacking sweep locks (node-sweep-starved): tests/test_sweep_starved.py" "$(dirname "$0")/test_sweep_starved.py" || exit 1
fi   # part 2
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; fixture_config "$T/config"
# this suite's host `laptop` stands for any host: the laptop rule (shared-queue S3: an untyped preference for itself sent to
# the dispatch host) has its own cases (test_finish_queue, test_dispatch, test_scope_queue); one here names it (REGATTA_LAPTOP)
echo travelbook > "$(cfg_own regatta/laptop)"
fails=0
has()   { broke has "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); fi; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: unexpected [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); else echo "  ok   $3"; fi; }
export PYTHONUSERBASE="${PYTHONUSERBASE:-$(python3 -m site --user-base)}"
# every home path through $HL, one definition (S2a's landing review, item 2: the publish gate)
export HOME="$T/home"; HL="$HOME/Library"; mkdir -p "$HL/LaunchAgents"
# a recursive delete under HOME goes through rm_own: only under this suite's own $T, so a block of the
# suite run outside it (its HOME the real one; F2, 2026-10-25) deletes nothing (the core's check, home_rm)
export ACCOUNTS_FILE="$T/no-accounts.json"
# a moved HOME drops the global git identity (AGENTS.md: a suite that moves HOME and commits)
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$T/gitconfig"; export GIT_CONFIG_GLOBAL="$T/gitconfig"
git init -q -b main "$T/repo"; (cd "$T/repo" && echo x > f && git add f && git commit -qm init)
cat > "$T/launchctl" <<EOF
#!/bin/sh
echo "\$*" >> "$T/calls"
case "\$1" in
  print) [ -f "$T/running.\${2##*/}" ] && printf '\tstate = running\n';;
  bootout) rm -f "$T/running.\${2##*/}";;
esac
exit 0
EOF
chmod +x "$T/launchctl"
export DISPATCH_LAUNCHCTL="$T/launchctl" DISPATCH_DEFAULT_ON= DISPATCH_HOST=laptop
export DISPATCH_QUEUE_START_PAUSE=0   # a start word's retry after a lost swap waits no pause here (queue-claim-dead)
# the builder relay's sudo (kicklib.kick_builders, Linux): a stand-in that records and answers "no host row here",
# so a receiver case run on a node never reaches its real builder accounts
printf '#!/bin/sh\necho "$*" >> "%s/sudo.calls"\nexit 3\n' "$T" > "$T/sudo"; chmod +x "$T/sudo"; export DISPATCH_SUDO="$T/sudo"
# Off macOS the queue's jobs load only where a systemd user manager answers (dispatch-queue's launcher_here asks
# systemd-launchctl's `manager`); the self-hosted Linux runners have none, a node does, so the job cases judged the
# host (29 failed in the PR's check-linux, mac-share-speed, 2026-11-06). A systemctl that answers that one question
# makes every host read as one with a manager; the cases load through $T/launchctl as before, and the road without a
# manager is test_systemd's.
printf '%s\n' '#!/bin/sh' '[ "$1 $2" = "--user is-system-running" ] && [ "$#" = 2 ] || exit 1' 'echo running' > "$T/systemctl"
chmod +x "$T/systemctl"; export SYSTEMD_LAUNCHCTL_SYSTEMCTL="$T/systemctl"
git init -q --bare "$T/queue.git"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
QB="$B/dispatch-queue"; LA="$HL/LaunchAgents"; JD="$HOME"/.local/state/wharf-runs/jobs; QL="$HL/Logs/claude-weekly/queue.jsonl"
QC=(--cap 3 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch")
QGIT=(git --git-dir="$T/queue.git")
cat > "$T/qget.py" <<'PY'
import json, sys
d = json.load(sys.stdin)
print(" ".join(",".join(sorted(d[k])) if isinstance(d.get(k), dict) else str(d.get(k)) for k in sys.argv[1:]))
PY
qget() { local k=$1; shift; "${QGIT[@]}" show "refs/regatta/queue:queue/$k.json" 2>/dev/null | python3 "$T/qget.py" "$@" 2>/dev/null; }
qplists() { ls "$JD"/org.example.claude.dispatch.*.q[0-9]*.plist 2>/dev/null; }
qreset() {
  "${QGIT[@]}" update-ref -d refs/regatta/queue 2>/dev/null
  rm_own "$HL/Caches/run-seed/queue" "$HL/Logs/claude-weekly/run-seed-runs"
  rm_own "$LA"/*.plist "$JD"/*.plist "$T/calls" "$QL"
}
enq() { python3 "$QB" enqueue --repo "$T/repo" --branch "claude/laptop/2026-10-27-$1" "${QC[@]}" "${@:2}" > /dev/null; }
pkey() { python3 -c 'import plistlib, sys; d = plistlib.load(open(sys.argv[1], "rb")); v = d
for k in sys.argv[2:]:
    v = v.get(k) if isinstance(v, dict) else None
print(" ".join(v) if isinstance(v, list) else v)' "$@"; }
# the module loaded, a ctx as dispatch passes it: for the cases that stand a function in
cat > "$T/q.py" <<'PY'
import argparse, importlib.machinery, json, os, sys, time
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
launchctl, jobbin, case = sys.argv[2], sys.argv[3], sys.argv[4]
ctx = argparse.Namespace(host=None, cap=3, launchctl=launchctl, prefix="org.example.claude", jobbin=jobbin, rch="", event_at=None)
url = sys.argv[5] if len(sys.argv) > 5 else ""
if case == "git-count":
    # Entry I/O stays batched; recovery-ref bookkeeping varies with the cached refs and git version.
    calls, batches = [], []
    real = q.Fleet.git
    real_run = q._clone_run
    def git(self, *a, **k):
        calls.append(a)
        return real(self, *a, **k)
    def clone_run(argv, **kw):
        if argv[-1] == "--batch":
            entries = [x for x in kw.get("input", b"").splitlines() if b":queue/" in x]
            if entries:
                batches.append(entries)
        return real_run(argv, **kw)
    q.Fleet.git = git
    q._clone_run = clone_run
    f = q.Fleet(url)
    f.ensure()
    del calls[:]
    entries = {"k%d" % i: {"state": "queued", "n": i} for i in range(5)}
    c = f.write(entries, "five")
    w = len(calls)
    del calls[:]
    back = f.read(c)
    batched = (sum(a[0] == "ls-tree" and "queue/" in a for a in calls) == 1
               and not any(a[0] == "show" and any(":queue/" in str(x) for x in a) for a in calls)
               and batches == [[("%s:queue/k%d.json" % (c, i)).encode() for i in range(5)]])
    print(w, batched, back == entries)
elif case == "contended":
    # every push loses the lease (another host writing) for N rounds, then lands
    n = [int(sys.argv[6])]
    real = q.Fleet.push
    def push(self, commit, base):
        if n[0] > 0:
            n[0] -= 1
            return "lost", "! [rejected] refs/regatta/queue (stale info)"
        return real(self, commit, base)
    q.Fleet.push = push
    q.time.sleep = lambda s: None
    sys.argv = ["dispatch-queue", "enqueue", "--repo", sys.argv[7], "--branch", sys.argv[8], "--cap", "3",
                "--launchctl", launchctl, "--prefix", "org.example.claude", "--jobbin", jobbin]
    sys.exit(q.main(sys.argv[1:]))
elif case == "stale-retry":
    # S2a's landing review, item 5: the lease lost thrice, and before the retry's flush another host's branch
    # of the same key lands; the flush drops the put as stale, and enqueue must not say "queued"
    repo, branch = sys.argv[6], sys.argv[7]
    n, fired = [3], []
    real = q.Fleet.push
    def push(self, commit, base):
        if n[0] > 0:
            n[0] -= 1
            return "lost", "! [rejected] refs/regatta/queue (stale info)"
        return real(self, commit, base)
    q.Fleet.push = push
    real_add = q.outbox_add
    def outbox_add(op):
        # the other host writes once the put waits in the outbox, before enqueue's retry (earlier, this
        # process's cache clone would show it the clash). Keyed on the outbox, never on a count of sleeps:
        # the clone lock's 0.2 s waits are sleeps too, and a detached kicker or sampler an earlier case left
        # holding it moved the count (regatta#388's attempt 1 on a loaded runner; docs/runner-interference-2026-11-02.md)
        p = real_add(op)
        if not fired:
            fired.append(1)
            other = "claude/studio/" + branch.rsplit("/", 1)[1]
            k = q.key_of(str(q.Path(repo).resolve()), branch)
            e = {"id": "other", "key": k, "repo": q.repo_word(str(q.Path(repo).resolve())), "branch": other,
                 "topic": q.topic_of(other), "state": "queued", "queued_at": q.now(), "priority": "normal", "host": ""}
            q.Fleet(url).do([{"op": "put", "key": k, "entry": e}], "another host")
        return p
    q.outbox_add = outbox_add
    asked = os.environ.get("STALE_ASKED")
    if asked:  # the lock-held case's holder lets go only once enqueue has waited on the lock (never a clock race)
        real_locked = q.Fleet.locked
        def locked(self, *a, **k):
            open(asked, "a").close()
            return real_locked(self, *a, **k)
        q.Fleet.locked = locked
    real_sleep = q.time.sleep
    q.time.sleep = lambda s: real_sleep(min(s, 0.01))  # short, never a busy spin while a lock is held
    sys.argv = ["dispatch-queue", "enqueue", "--repo", repo, "--branch", branch, "--cap", "3",
                "--launchctl", launchctl, "--prefix", "org.example.claude", "--jobbin", jobbin]
    sys.exit(q.main(sys.argv[1:]))
elif case == "spent":
    # a reservation whose job's plist is gone, SPENT after its claim: given back; with its plist, kept
    q.claims_dir().mkdir(parents=True, exist_ok=True)
    t = q.now() - q.SPENT - 5
    q._reswrite("fleet:x", "a", {"qid": "fleet:x", "at": t, "label": "org.example.claude.dispatch.x.gone"})
    q._reswrite("fleet:y", "a", {"qid": "fleet:y", "at": t, "label": "org.example.claude.dispatch.y.kept"})
    q._reswrite("fleet:z", "a", {"qid": "fleet:z", "at": q.now(), "label": "org.example.claude.dispatch.z.young"})
    # S2a's finish review: a claim still in its CAS round (its claimer alive, no plist yet) is held past SPENT
    q._reswrite("fleet:w", "a", {"qid": "fleet:w", "at": t, "label": "org.example.claude.dispatch.w.inflight", "pid": os.getpid()})
    # one in the run jobs' folder (where start_job writes it), one in LaunchAgents (a claim made before quiet-dispatch)
    q._reswrite("fleet:v", "a", {"qid": "fleet:v", "at": t, "label": "org.example.claude.dispatch.v.legacy"})
    q.run_jobs().mkdir(parents=True, exist_ok=True)
    (q.run_jobs() / "org.example.claude.dispatch.y.kept.plist").write_text("x")
    q.agents().mkdir(parents=True, exist_ok=True)
    (q.agents() / "org.example.claude.dispatch.v.legacy.plist").write_text("x")
    print(" ".join(sorted(r["qid"] for r in q.reservations(launchctl).values())))
elif case == "raise":
    # the caller's own run: a record of its session on that branch, at the mode dispatch judged (argv 6,
    # which is also the env's DISPATCH_MODE, the caller's own word)
    os.environ.update(CLAUDE_UNATTENDED="dispatch", DISPATCH_MODE=sys.argv[6], CLAUDE_CODE_SESSION_ID="s-r12")
    d = q.logdir() / "run-seed-runs"
    d.mkdir(parents=True, exist_ok=True)
    (d / "r12.json").write_text(json.dumps({"session": "s-r12", "branch": "claude/laptop/2026-10-27-r12", "repo": url,
                                            "topic": "r12", "task_mode": sys.argv[6]}))
    print(q.raise_refusal([], {"DISPATCH_MODE": sys.argv[7]}, "normal", url, "claude/laptop/2026-10-27-r12") or "none")
elif case == "lowered":
    # S2a's landing review, item 4: the owner lowered the target to default (helm stood in), and a dnd caller's
    # inherited hint is dnd. Onto the caller's own branch (its record, by its session id): no raise (the fourth
    # review's item 12). Onto a sibling: judged, and refused, as main did
    import types
    rank = {"ask": 0, "default": 1, "dnd": 2, "yolo": 3}
    h = types.ModuleType("helmlib")
    h.branch_mode = lambda b, r: ("default", "a helm mode --branch")
    h.run_mode = lambda: ("dnd", "the run")
    h.raise_refusal = lambda old, new: "mode %s over %s is a raise" % (new, old) if rank[new] > rank[old] else ""
    sys.modules["helmlib"] = h
    os.environ.update(CLAUDE_UNATTENDED="dispatch", DISPATCH_MODE="dnd", CLAUDE_CODE_SESSION_ID="s-own")
    own, sib = "claude/laptop/2026-10-27-own", "claude/laptop/2026-10-27-sib"
    d = q.logdir() / "run-seed-runs"
    d.mkdir(parents=True, exist_ok=True)
    (d / "own.json").write_text(json.dumps({"session": "s-own", "branch": own, "repo": url, "topic": "own", "task_mode": "dnd"}))
    say = lambda b: q.raise_refusal([], {"DISPATCH_MODE": "dnd"}, "normal", url, b) or "none"
    if sys.argv[6:7] == ["forged"]:
        # the caller's run was started at default; it set DISPATCH_MODE=dnd itself
        (d / "own.json").write_text(json.dumps({"session": "s-own", "branch": own, "repo": url, "topic": "own", "task_mode": "default"}))
        print(say(own))
    else:
        print(say(own) + " | " + say(sib))
elif case == "reached":
    print(q.reached("laptop"))
elif case == "noreap":
    # S2a's review, item 1: claim() asks unfinished() without reaping (a reap ends the orphan, and its end
    # claimed: a nested claim waiting 150 s on the start lock its parent holds), and dispatch-rc loaded in
    # this process never starts dispatch --claim from finish()
    m = q.rc_mod()
    reaps, spawned = [], []
    real = m.live
    def live(a=None, b=None, reap=True):
        reaps.append(reap)
        return real(a, b, False)
    m.live = live
    run = m.subprocess.run   # one subprocess module for both: stood in only for the claim from finish()
    m.subprocess.run = lambda *a, **k: spawned.append(a)
    m.queue_claim("a test", 1)
    m.subprocess.run = run
    branch = "claude/laptop/2026-10-27-n1"
    sys.argv = ["dispatch-queue", "enqueue", "--repo", url, "--branch", branch, "--cap", "3", "--launchctl", launchctl,
                "--prefix", "org.example.claude", "--jobbin", jobbin]
    q.main(sys.argv[1:])
    d = q.logdir() / "run-seed-runs"
    d.mkdir(parents=True, exist_ok=True)
    (d / "n1.json").write_text(json.dumps({"topic": q.topic_of(branch), "repo": url, "session": "s-n1"}))
    q.claim(ctx)
    print(m.CLAIM_AT_END, len(spawned), True in reaps)
elif case == "reached-of":
    print(q.reached(sys.argv[5]))
elif case == "hold":
    # S8's hold-back: the berths' order stood in (alpha, beta above this host), the kicks' full sets as given;
    # the sleep recorded, never slept
    q.berth_candidates = lambda repo, h: (sys.argv[5].split(","), {"berths": sys.argv[5].split(",")})
    q.eligibility = lambda e, h, feats=None, *, placing=False: "barred" if h in os.environ.get("HOLD_INELIG", "").split(",") else None
    slept = []
    # the hold's own sleeps only (whole seconds): a clone lock a detached kicker holds adds its backoff's steps
    q.time.sleep = lambda s: slept.append(s) if s >= 1 else None
    q.kicks_dir().mkdir(parents=True, exist_ok=True)
    for i, full in enumerate(sys.argv[6:]):
        (q.kicks_dir() / ("%d-k%d.json" % (q.now(), i))).write_text(json.dumps({"at": q.now(), "from": "x", "full": [f for f in full.split(",") if f]}))
    print(q.kick_hold(ctx, "laptop"), slept, len(list(q.kicks_dir().glob("*.json"))))
elif case in ("midpass", "midpass-audit"):
    # the S8 review: a kick heard while the sweep ran (its kickstart started nothing) gets one more hold and claim
    calls, held = [], []
    def claim(c, out=None):
        calls.append(1)
        if len(calls) == 1:
            q.kicks_dir().mkdir(parents=True, exist_ok=True)
            (q.kicks_dir() / ("%d-late.json" % q.now())).write_text(json.dumps({"at": q.now(), "from": "x", "full": ["x"]}))
        return []
    q.claim = claim
    def hold(c, h):
        held.append(h)
        for p in q.kicks_dir().glob("*.json"):
            p.unlink()   # as the real kick_hold: a kick it read is spent
        return 0
    q.kick_hold = hold
    q.poll_tend = lambda *a, **k: None
    if case == "midpass-audit":
        # S6's build review, round 3: a kick heard while the hourly audit ran gets its own hold and claim
        def audit_pass():
            q.kicks_dir().mkdir(parents=True, exist_ok=True)
            (q.kicks_dir() / ("%d-audit.json" % q.now())).write_text(json.dumps({"at": q.now(), "from": "x", "full": ["x"]}))
            return []
    else:
        def audit_pass():
            return None
    q.audit_pass = audit_pass
    q.cmd_sweep(ctx, ctx)
    print(len(calls), len(held))
elif case == "midpass-torn":
    # the S8 review, pass 2: a torn ref at the mid-pass flush skips that flush, never the claim or poll_tend
    calls, tended = [], []
    def claim(c, out=None):
        calls.append(1)
        if len(calls) == 1:
            q.kicks_dir().mkdir(parents=True, exist_ok=True)
            (q.kicks_dir() / ("%d-late.json" % q.now())).write_text(json.dumps({"at": q.now(), "from": "x", "full": ["x"]}))
            def torn(*a, **k):
                raise q.Torn("a torn ref (a test)")
            q.flush = torn
        return []
    q.claim = claim
    q.kick_hold = lambda c, h: 0
    q.poll_tend = lambda *a, **k: tended.append(1)
    q.audit_pass = lambda *a, **k: None   # the hour's audit not due: its own mid-pass is midpass-audit's
    print(q.cmd_sweep(ctx, ctx), len(calls), len(tended))
elif case == "hold-fresh":
    # the S8 review, pass 2: the hold never reads the 5 s cached view, which may predate the kicked entry
    q.berth_candidates = lambda repo, h: (["alpha", "laptop"], {"berths": ["alpha", "laptop"]})
    q.eligibility = lambda e, h, feats=None, *, placing=False: None
    q.time.sleep = lambda s: None
    q._FRESH[q.home()] = (q.time.monotonic(), json.dumps({}), json.dumps({}))
    q.kicks_dir().mkdir(parents=True, exist_ok=True)
    (q.kicks_dir() / ("%d-k.json" % q.now())).write_text(json.dumps({"at": q.now(), "from": "x", "full": []}))
    print(q.kick_hold(ctx, "laptop"))
elif case == "hold-open":
    # scope-hosts-readers: an unordered fleet (no berths list) waits for the dispatch host alone, which berth's
    # fleet_hosts sorts first; every other candidate is this host's equal
    q.berth_candidates = lambda repo, h: (sys.argv[5].split(","), {"berths": None})
    q.eligibility = lambda e, h, feats=None, *, placing=False: None
    slept = []
    q.time.sleep = lambda s: slept.append(s) if s >= 1 else None
    q.kicks_dir().mkdir(parents=True, exist_ok=True)
    (q.kicks_dir() / ("%d-k.json" % q.now())).write_text(json.dumps({"at": q.now(), "from": "x", "full": []}))
    print(q.kick_hold(ctx, "laptop"), slept)
elif case == "rch-retry":
    # the S8 review, pass 2: an rc-hosts that timed out is asked again, never cached as no launcher
    ctx.rch = sys.argv[5]
    real = q.subprocess.run
    n = []
    def run(cmd, *a, **k):
        if cmd and cmd[0] == ctx.rch and not n:
            n.append(1)
            raise q.subprocess.TimeoutExpired(cmd, 20)
        return real(cmd, *a, **k)
    q.subprocess.run = run
    print(q.program(ctx, "x")[0] == ctx.jobbin, q.program(ctx, "x")[0])
elif case == "sweep-busy":
    # S2a review, item 7.3: a clone lock held past its wait skips the flush and the collection, never the claim
    def locked(self, wait=75):
        raise q.Unreachable("this host's queue clone is busy (a test)")
    q.Fleet.locked = locked
    claimed = []
    q.claim = lambda c, out=None: claimed.append(1) or []
    q.poll_tend = lambda *a, **k: None
    print(q.cmd_sweep(ctx, ctx), len(claimed))
elif case == "rch-once":
    # S2a review, item 7.9: rc-hosts asked once per process, not at every plist compare
    ctx.rch = sys.argv[5]
    q.job_plist(ctx, "a", "sweep", 600); q.job_plist(ctx, "b", "poll", 60)
    print(open(sys.argv[6]).read().count("x"))
elif case == "tend-noref":
    # poll-always: a claiming host's poll_tend judges its room and config, never the fleet ref
    reads = []
    q.Fleet.cached = lambda self: reads.append(1) or ""
    q.Fleet.read = lambda self, *a, **k: reads.append(1) or {}
    print(q.poll_tend(ctx) or "unchanged", len(reads))
elif case == "tend-nopublish":
    # poll-always D1-A: the poll's minute room check counts the slot share's peers without republishing this user's runs
    # (publish_slots, which would rewrite runs.json each idle minute); a claim's count still publishes
    m, pubs, reads = q.rc_mod(), [], []
    share = os.path.join(os.environ["T"], "nopub-share")
    m.slot_share = lambda: share
    m.publish_slots = lambda *a, **k: pubs.append(1)
    m.peer_runs = lambda d, name: reads.append(name) or 1
    os.makedirs(os.path.join(share, "peer-u"))
    print(q.poll_tend(ctx) or "unchanged", len(pubs), len(reads), end=" ")
    q.busy(ctx.launchctl)
    print(len(pubs), len(reads))
elif case == "tend-quiet":
    # S2a's finish review, item 8: a host a road reaches, no poll loaded: poll_tend reads no ref
    reads = []
    q.Fleet.cached = lambda self: reads.append(1) or ""
    print(q.poll_tend(ctx), len(reads))
PY
qpy() { python3 "$T/q.py" "$QB" "$T/launchctl" "$B/dispatch" "$@"; }
# dispatch-rc loaded, for the watcher's cases
cat > "$T/rc.py" <<'PY'
import importlib.machinery, json, os, sys, time
rc = importlib.machinery.SourceFileLoader("drc", sys.argv[1]).load_module()
case = sys.argv[2]
if case == "claim":
    rc.queue_claim("a test", int(sys.argv[3]))
elif case == "home":
    print(rc.queue_home_set())
elif case == "loop":
    # watch_loop driven by a script of the session's status: busy, then idle (parked), busy, idle; a claim
    # per parked stretch. Stand-ins for everything that reads a real session
    seq = sys.argv[3].split(",")
    st = dict(json.loads(sys.argv[4]), session="s1", pid=1)
    i = [0]
    claims = []
    rc.POLL = 0
    def same(s):   # once at the top of each pass: the pass's status is seq's next
        i[0] += 1
        return i[0] <= len(seq)
    rc.same = same
    rc.session_record = lambda s: {"status": seq[min(i[0], len(seq)) - 1], "sessionId": "s1"}
    rc.parked = lambda s: seq[min(i[0], len(seq)) - 1] in ("idle", "waiting")
    rc.RC.idle_hours = lambda r: 0.0
    rc.replied = lambda sid: True
    rc.last_prompt = lambda sid: "x"
    rc.hold_awake = lambda want: None
    rc.nudge_api_error = lambda *a: False
    rc.finish = lambda *a, **k: None
    rc.load = lambda p: {}
    rc.save = lambda p, s: None
    rc.queue_claim = lambda why, t=None: claims.append(why)
    rc.watch_loop("/nonexistent", st, time.time(), False, time.time())
    print(len(claims))
elif case == "finish":
    # an orphan's end (its watcher gone) claims; a watched run's end leaves it to its fire path
    calls = []
    rc.queue_claim = lambda why, t=None: calls.append(why)
    rc.close_window = lambda st: None
    rc.free_lock = lambda st: None
    rc.ask_guard = lambda st: None
    rc.watcher_gone = lambda st: sys.argv[3] == "gone"
    p = os.path.join(os.environ["HOME"], "rec.json")
    st = {"session": "s9", "pid": 1, "watcher": 2}
    rc.save(p, st)
    rc.finish(p, st, "a test")
    print(len(calls))
elif case == "alive":
    # a live pid whose start time is not the record's: someone else's process (a reused pid)
    q = importlib.machinery.SourceFileLoader("dq", sys.argv[3]).load_module()
    pid = os.getpid()
    # The pid is real; its start reading is a fixture. A sandbox may refuse ps, whose blank answer
    # production deliberately keeps alive, so a real ps cannot establish the mismatch this case tests.
    start = "Wed Nov 4 12:00:00 2026"
    q.rc_mod().proc_start = lambda *a, **k: start
    print(q.rec_alive({"pid": pid, "proc_start": "Thu Jan  1 00:00:00 1970"}), q.rec_alive({"pid": pid, "proc_start": start}))
PY
rcpy() { python3 "$T/rc.py" "$B/dispatch-rc" "$@"; }

if part_on 1; then
echo "the queue-sweep job (S2): on every host with a home, none without"
qreset
python3 "$QB" jobs "${QC[@]}" > "$T/out"
SW="$LA/org.example.claude.queue-sweep.plist"
check "$([ -f "$SW" ] && echo yes)" "yes" "a home: the queue-sweep job is installed"
check "$(pkey "$SW" StartInterval)" "600" "  every 10 min"
check "$(pkey "$SW" ProcessType)" "Standard" "  at normal priority: the background class made a pass take an hour on a loaded Mac"
check "$(pkey "$SW" ProgramArguments)" "$B/dispatch --sweep" "  running dispatch --sweep (dispatch holds the queue's context)"
has "$T/calls" "bootstrap gui/$(id -u) $SW" "  loaded"
: > "$T/calls"; python3 "$QB" jobs "${QC[@]}" > /dev/null
check "$(grep -c bootstrap "$T/calls")" "0" "  a second pass with the plist unchanged loads nothing"
check "$([ -f "$LA/org.example.claude.queue-poll.plist" ] && echo yes || echo no)" "no" "  and the poll is not loaded by it"
# S2a's landing review, item 3: a load that fails leaves no plist, so the next pass retries; an unchanged
# plist launchd does not hold is loaded again
cat > "$T/lc-fail" <<EOF
#!/bin/sh
echo "\$*" >> "$T/calls"
case "\$1" in bootstrap) exit 5;; print) exit 113;; esac
exit 0
EOF
chmod +x "$T/lc-fail"
rm -f "$SW"; : > "$T/calls"
python3 "$QB" jobs --cap 3 --launchctl "$T/lc-fail" --prefix org.example.claude --jobbin "$B/dispatch" > "$T/out"
check "$(grep -c bootstrap "$T/calls") $([ -f "$SW" ] && echo kept || echo gone)" "2 gone" "a bootstrap that fails twice: its plist removed"
has "$T/out" "did not load (launchctl bootstrap failed twice); the next dispatch here tries again" "  said so"
has "$QL" '"event": "job-unloaded"' "  and carded"
: > "$T/calls"; python3 "$QB" jobs "${QC[@]}" > /dev/null
check "$([ -f "$SW" ] && echo yes) $(grep -c bootstrap "$T/calls")" "yes 1" "  the next pass loads it"
sed 's/print) exit 113;;/print) exit 113;; bootstrap) exit 0;;/; s/bootstrap) exit 5;;//' "$T/lc-fail" > "$T/lc-gone"; chmod +x "$T/lc-gone"
: > "$T/calls"; python3 "$QB" jobs --cap 3 --launchctl "$T/lc-gone" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null
check "$(grep -c bootstrap "$T/calls")" "1" "  its plist unchanged but launchd not holding it: loaded again"
# S2a's finish review: a bootstrap refused because a racing pass loaded the job keeps its plist; a launchctl
# print past its timeout is "could not tell", never a reload of a running sweep
sed 's/print) exit 113;;/print) exit 0;;/' "$T/lc-fail" > "$T/lc-raced"; chmod +x "$T/lc-raced"
rm -f "$SW"; : > "$T/calls"
python3 "$QB" jobs --cap 3 --launchctl "$T/lc-raced" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null
check "$([ -f "$SW" ] && echo kept || echo gone)" "kept" "a bootstrap refused while launchd holds the job (another pass loaded it): its plist kept"
sed 's/print) exit 113;;/print) sleep 11; exit 113;;/' "$T/lc-fail" > "$T/lc-slow"; chmod +x "$T/lc-slow"
: > "$T/calls"
python3 "$QB" jobs --cap 3 --launchctl "$T/lc-slow" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null
check "$(grep -c 'bootout\|bootstrap' "$T/calls")" "0" "  a launchctl print past its timeout: the unchanged job is left alone"
echo off > "$(cfg_own wharf-runs/queue-repo)"
touch "$LA/org.example.claude.queue-poll.plist"
python3 "$QB" jobs "${QC[@]}" > "$T/out"
check "$(ls "$LA" | grep -c queue-)" "0" "a home set off: both jobs removed"
has "$T/out" "no queue home here — removed" "  said"
: > "$T/calls"; python3 "$QB" jobs "${QC[@]}" > /dev/null
has "$T/calls" "bootout gui/$(id -u)/org.example.claude.queue-poll" "  a job with no plist is booted out still (S2a's finish review: a raced load left one running)"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
check "$(sed -n '/^queue_jobs() {/,/^}/p' "$B/dispatch" | grep -c 'python3 "$Q" jobs')" "1" "dispatch runs it (queue_jobs)…"
check "$(grep -c '\[ "$dry" = 1 \] || queue_jobs' "$B/dispatch") $(sed -n '/^queue_dispatch() {/,/^}/p' "$B/dispatch" | grep -c 'queue_jobs')" "1 1" \
  "  …as each run starts, beside the tidier's refresh, and at each enqueue here"
check "$(sed -n '/^queue_jobs() {/,/^}/p' "$B/dispatch" | grep -c 'qkeys')" "1" "  and starts no python where no key and no job is"
# node-reef: the jobs alone, for a new node's clone unit (its sweep, and reef with it, before its first dispatch)
rm -f "$SW"; : > "$T/calls"
"$B/dispatch" --queue-jobs > "$T/out" 2>&1; check "$?" "0" "dispatch --queue-jobs: exit 0"
check "$([ -f "$SW" ] && echo yes)" "yes" "  the queue-sweep job installed, no run started"
has "$T/calls" "bootstrap gui/$(id -u) $SW" "  and loaded"
echo off > "$(cfg_own wharf-runs/queue-repo)"
"$B/dispatch" --queue-jobs > "$T/out" 2>&1
check "$(ls "$LA" | grep -c queue-)" "0" "  a home set off: --queue-jobs removes the jobs, as each start does"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
echo "a label move (wharf-runs/label-prefix-previous): the previous prefix's sweep and poll go once the new sweep loads"
OSW="$LA/org.old.jobs.queue-sweep.plist"; OPO="$LA/org.old.jobs.queue-poll.plist"
python3 "$QB" jobs "${QC[@]}" > /dev/null
: > "$OSW"; : > "$OPO"; : > "$T/calls"
python3 "$QB" jobs "${QC[@]}" > "$T/out"
check "$([ -f "$OSW" ] && [ -f "$OPO" ] && echo kept)" "kept" "  no --prefix-previous: another prefix's jobs are not the queue's (today's behaviour)"
python3 "$QB" jobs "${QC[@]}" --prefix-previous org.old.jobs > "$T/out"
check "$(ls "$OSW" "$OPO" 2>/dev/null | wc -l | tr -d ' ') $([ -f "$SW" ] && echo new)" "0 new" "  with it: both removed, the new sweep in place"
has "$T/out" "removed org.old.jobs.queue-sweep, org.old.jobs.queue-poll, org.old.jobs.gh-share (the previous label prefix; org.example.claude.queue-sweep sweeps)" "  said"
has "$T/calls" "bootout gui/$(id -u)/org.old.jobs.queue-sweep" "  and booted out"
: > "$OSW"
touch "$T/running.org.old.jobs.queue-sweep"
python3 "$QB" jobs "${QC[@]}" --prefix-previous org.old.jobs > /dev/null
check "$([ -f "$OSW" ] && echo kept)" "kept" "  never while it runs: this pass may be that job (its bootout would end it)"
rm -f "$T/running.org.old.jobs.queue-sweep"
python3 "$QB" jobs "${QC[@]}" --prefix-previous org.example.claude > /dev/null
check "$([ -f "$OSW" ] && [ -f "$SW" ] && echo kept)" "kept" "  a previous prefix equal to the current one is none"
rm -f "$SW"; : > "$T/calls"
python3 "$QB" jobs --cap 3 --launchctl "$T/lc-fail" --prefix org.example.claude --prefix-previous org.old.jobs --jobbin "$B/dispatch" > /dev/null
check "$([ -f "$OSW" ] && echo kept)" "kept" "  a new sweep that did not load: the old one keeps sweeping"
python3 "$QB" jobs "${QC[@]}" --prefix-previous org.old.jobs > /dev/null
check "$([ -f "$OSW" ] && echo kept || echo gone) $([ -f "$SW" ] && echo new)" "gone new" "  the next pass that loads the new one drops it"
echo off > "$(cfg_own wharf-runs/queue-repo)"; : > "$OSW"
python3 "$QB" jobs "${QC[@]}" --prefix-previous org.old.jobs > "$T/out"
check "$(ls "$LA" | grep -c queue-)" "0" "  a home set off: the previous prefix's jobs removed too"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
check "$(grep -c 'qctx+=(--prefix-previous "$lprev")' "$B/dispatch")" "1" "  dispatch hands the queue the previous prefix (wharf-runs/label-prefix-previous)"

echo "own-cap holds queue claims while machine room remains"
qreset
printf 'laptop:4\n' > "$(cfg_own wharf-runs/own-cap)"
python3 - "$QB" <<'PY'
import importlib.machinery, json, sys, time
q = importlib.machinery.SourceFileLoader('own_cap_queue', sys.argv[1]).load_module()
d = q.claims_dir(); d.mkdir(parents=True, exist_ok=True)
for i in range(4):
    (d / ('own-%d.json' % i)).write_text(json.dumps({'at': int(time.time()), 'qid': 'fleet:own-%d' % i}))
PY
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-owncap --claim "${QC[@]}" --cap 7 > "$T/out"
has "$T/out" 'the own run cap (4 of 4 own runs busy)' "four own reservations hold a claim with three machine slots free"
has "$T/out" 'the next step waits for a run to end' "the own cap gives the queue the waiting words"
check "$(qget repo--owncap state)" queued "the entry stays queued"
python3 - "$QB" <<'PY'
import importlib.machinery, sys
q = importlib.machinery.SourceFileLoader('own_cap_queue', sys.argv[1]).load_module()
(q.claims_dir() / 'own-3.json').unlink()
PY
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-owntotal --claim "${QC[@]}" > "$T/out"
has "$T/out" 'the run cap (3 of 3 busy on laptop)' "a total lowered below own-cap still binds the owner"
check "$(qget repo--owntotal state)" queued "the reduced total leaves the entry queued"
rm -f "$(cfg_own wharf-runs/own-cap)"
qreset

echo "the sweep claims what nothing else would (the third review's item 17, the fourth's item 9)"
qreset
HEADROOM_SAMPLE="3 15 200" python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-mem --claim "${QC[@]}" > "$T/out"
has "$T/out" '"no_room": "memory: ' "memory refuses the claim, no run live here: left queued"
check "$(qget repo--mem state)" "queued" "  queued"
has "$QL" '"branch": "claude/laptop/2026-10-27-mem"' "  enqueue evidence names the branch lifecycle"
check "$(python3 -c 'import json,sys; rows=[json.loads(l) for l in open(sys.argv[1])]; print(next(r for r in reversed(rows) if r["event"]=="enqueued")["entry_id"]==sys.argv[2])' "$QL" "$(qget repo--mem id)")" "True" "  enqueue evidence carries its stored entry id"
"$B/dispatch" --sweep > "$T/out" 2>&1
check "$(qget repo--mem state claimed_by)" "claimed laptop" "  memory back: the sweep job's pass (dispatch --sweep) claims it"

echo "the pending poll: loaded on a host that claims from the fleet, no road reaches, with room, entries pending or not (poll-always)"
qreset
PO="$LA/org.example.claude.queue-poll.plist"
enq pin1 --pin buildbox
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$([ -f "$PO" ] && echo yes || echo no)" "yes" "an entry pinned to another host, nothing this host may take: the poll loaded all the same (poll-always)"
DISPATCH_QUEUE_NOW=$(date +%s) python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-p1 --refused "the run cap (3 of 3 busy on laptop)" "${QC[@]}" > /dev/null
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(qget repo--p1 state)" "queued" "an entry refused here within the hour: not claimed…"
check "$([ -f "$PO" ] && echo yes || echo no)" "yes" "  …and the poll stays: room here"
check "$(pkey "$PO" StartInterval) $(pkey "$PO" ProgramArguments)" "60 $B/dispatch --poll" "  every 60 s, dispatch --poll"
check "$(pkey "$PO" ProcessType)" "Background" "  still in the background class"
has "$QL" '"event": "poll-loaded"' "  logged"
SWHAD=$([ -f "$SW" ] && echo 1); rm -f "$PO"; : > "$LA/org.old.jobs.queue-poll.plist"
python3 "$QB" jobs "${QC[@]}" --prefix-previous org.old.jobs > /dev/null
check "$([ -f "$LA/org.old.jobs.queue-poll.plist" ] && echo old) $([ -f "$PO" ] && echo new)" " new" \
  "a label move drops the old poll while an entry pends: the new poll loaded at once, not at the sweep's next pass"
[ -n "$SWHAD" ] || rm -f "$SW"
echo "laptop:sheep" > "$(cfg_own wharf-runs/kick-roads)"
check "$(qpy reached)" "True" "a kick-roads line naming this host with a road: reached"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$([ -f "$PO" ] && echo yes || echo no)" "no" "  a host a road reaches: the poll booted out (the kick claims)"
echo "laptop:none" > "$(cfg_own wharf-runs/kick-roads)"
check "$(qpy reached)" "False" "  laptop:none: not reached"
rm -f "$(cfg_own wharf-runs/kick-roads)"
python3 "$QB" claim "${QC[@]}" > /dev/null
python3 "$QB" claim --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null
check "$([ -f "$PO" ] && echo yes || echo no)" "no" "  a full host: booted out (its runs' ends claim)"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$([ -f "$PO" ] && echo yes || echo no)" "yes" "  room again: loaded again"
python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-10-27-p1 "${QC[@]}" > /dev/null
python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-10-27-pin1 "${QC[@]}" > /dev/null
python3 "$QB" claim "${QC[@]}" > /dev/null; : > "$T/calls"
"$B/dispatch" --poll > "$T/out" 2>&1
check "$([ -f "$PO" ] && echo yes || echo no)" "yes" "an idle host, the queue empty: the poll's own pass keeps it (poll-always)"
check "$(grep -c 'bootstrap\|bootout' "$T/calls")" "0" "  …and neither rebuilds nor reloads its own job (a bootout there would end the pass)"
: > "$QL"
python3 "$QB" poll --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null
has "$QL" '"event": "poll-out"' "a full host's own poll pass: poll-out logged before the bootout (the bootout ends it)"
check "$([ -f "$PO" ] && echo yes || echo no)" "no" "  booted out"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$([ -f "$PO" ] && echo yes || echo no)" "yes" "  room again, the queue still empty: loaded again"

echo "  a host that stops claiming from the fleet: the poll goes (fleet_closed)"
: > "$(cfg_own wharf-runs/queue-repos)"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$([ -f "$PO" ] && echo yes || echo no)" "no" "queue-repos naming no repo: booted out"
printf 'pinned\n' > "$(cfg_own wharf-runs/queue-repos)"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$([ -f "$PO" ] && echo yes || echo no)" "no" "  a lone \`pinned\` line is a repo key no checkout here has: still fenced, the poll stays out"
printf 'none\n' > "$(cfg_own wharf-runs/queue-repos)"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$([ -f "$PO" ] && echo yes || echo no)" "no" "  a fence written as a word (\`none\`): no repo cloned here, the poll stays out"
printf '%s\npinned\n' "$T/repo" > "$(cfg_own wharf-runs/queue-repos)"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$([ -f "$PO" ] && echo yes || echo no)" "yes" "  a repo named, pinned only: it still claims (its pins), the poll stays"
rm -f "$(cfg_own wharf-runs/queue-repos)"
printf 'finish-queue\n' > "$(cfg_own wharf-runs/only)"; echo "laptop:-finish-queue" > "$(cfg_own wharf-runs/features)"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$([ -f "$PO" ] && echo yes || echo no)" "no" "only finish-queue, and -finish-queue here: booted out"
echo "laptop:feat-a" > "$(cfg_own wharf-runs/features)"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$([ -f "$PO" ] && echo yes || echo no)" "no" "  only finish-queue, which the features line does not grant (no built-in need on an only host): out"
echo "laptop:finish-queue" > "$(cfg_own wharf-runs/features)"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$([ -f "$PO" ] && echo yes || echo no)" "yes" "  granted: it may take a build that needs finish-queue, loaded"
printf 'finish-queue\nfeat-a\n' > "$(cfg_own wharf-runs/only)"; echo "laptop:-finish-queue,feat-a" > "$(cfg_own wharf-runs/features)"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$([ -f "$PO" ] && echo yes || echo no)" "yes" "  -finish-queue beside another only feature: it still claims, the poll stays"
printf 'agy\n' > "$(cfg_own wharf-runs/only)"; rm -f "$(cfg_own wharf-runs/features)"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$([ -f "$PO" ] && echo yes || echo no)" "no" "a builder's only agy, its features line taken off (its check fails): out"
echo "laptop:agy" > "$(cfg_own wharf-runs/features)"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$([ -f "$PO" ] && echo yes || echo no)" "yes" "  agy granted again: loaded"
printf 'not a feature!\n' > "$(cfg_own wharf-runs/only)"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$([ -f "$PO" ] && echo yes || echo no)" "no" "an only line naming no feature (claims nothing): booted out"
rm -f "$(cfg_own wharf-runs/only)" "$(cfg_own wharf-runs/features)"
echo "laptop:writes" > "$(cfg_own wharf-runs/queue-mode)"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$([ -f "$PO" ] && echo yes || echo no)" "no" "a writes-only host (queue-mode writes): booted out"
rm -f "$(cfg_own wharf-runs/queue-mode)"
python3 "$QB" claim "${QC[@]}" > /dev/null
echo "laptop:writes" > "$(cfg_own wharf-runs/queue-mode)"
"$B/dispatch" --sweep > /dev/null 2>&1
check "$([ -f "$PO" ] && echo yes || echo no)" "no" "  a writes-only host's sweep boots out a loaded poll"
rm -f "$(cfg_own wharf-runs/queue-mode)"
python3 "$QB" claim "${QC[@]}" > /dev/null
echo "laptop:writes" > "$(cfg_own wharf-runs/queue-mode)"
echo "$T/no-such.git" > "$(cfg_own wharf-runs/queue-repo)"
"$B/dispatch" --poll > "$T/out" 2>&1
check "$([ -f "$PO" ] && echo yes || echo no):$(wc -c < "$T/out" | tr -d ' ')" "no:0" "  a writes-only host's poll pass boots it out without touching the ref"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
rm -f "$(cfg_own wharf-runs/queue-mode)"
check "$(qpy tend-noref)" "loaded 0" "poll_tend on a claiming host reads no ref (the poll's pass does, once)"
rm -f "$PO"
check "$(T="$T" qpy tend-nopublish)" "loaded 0 1 1 2" "  …and counts a slot share's peers without publishing its own runs; a claim's busy() still publishes (D1-A)"

echo "  a put another host makes is claimed within one POLL, the poll loaded on an idle host"
qreset
echo "laptop:feat-a" > "$(cfg_own wharf-runs/features)"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$([ -f "$PO" ] && echo yes || echo no) $(pkey "$PO" StartInterval)" "yes 60" "the queue empty, the idle host's poll loaded, every 60 s"
t0=$(date +%s); mkdir -p "$T/home-b"
HOME="$T/home-b" DISPATCH_QUEUE_NOW=$t0 python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-fc --host buildbox --needs feat-a "${QC[@]}" > /dev/null
check "$(qget repo--fc state)" "queued" "another host's put at t0, needing a feature this host has: queued"
DISPATCH_QUEUE_NOW=$(( t0 + 60 )) "$B/dispatch" --poll > "$T/out" 2>&1
check "$(qget repo--fc state claimed_by)" "claimed laptop" "  the poll's pass at t0 + POLL claims it here, no sweep"
check "$([ -f "$PO" ] && echo yes || echo no)" "yes" "  the poll stays: room left"
rm -f "$(cfg_own wharf-runs/features)"

echo "  a builder host with a stale owner publication keeps the poll, claims once it refreshes, and unloads at its shared cap"
qreset
me_u=$(id -un)
mkdir -p "$T/bshare/$me_u" "$T/bshare/builder-agy" "$(cfg_own wharf)"
echo '{}' > "$(cfg_own wharf/repos.json)"
echo "$T/bshare" > "$(cfg_own wharf-runs/slot-share)"
printf 'agy\n' > "$(cfg_own wharf-runs/only)"; echo "laptop:agy" > "$(cfg_own wharf-runs/features)"
rsha=$(python3 -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$REGATTA_CONFIG/wharf/repos.json")
printf '{"owner": "%s", "registry_sha256": "%s", "copy_sha256": "%s"}\n' "$me_u" "$rsha" "$rsha" > "$(cfg_own wharf-runs/builder-source)"
printf '{"at": 1, "cap": 1, "registry_sha256": "%s", "runs": [], "slots": 0}\n' "$rsha" > "$T/bshare/$me_u/runs.json"
HOME="$T/home-b" DISPATCH_QUEUE_NOW=$t0 python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-bagy --host buildbox --needs agy "${QC[@]}" > /dev/null
DISPATCH_RC_ME=builder-agy "$B/dispatch" --sweep > /dev/null 2>&1
check "$(qget repo--bagy state) $([ -f "$PO" ] && echo yes || echo no)" "queued yes" "owner publication stale (shared-cap 0): the sweep refuses the claim and loads the poll"
DISPATCH_RC_ME=builder-agy DISPATCH_QUEUE_NOW=$(( t0 + 60 )) "$B/dispatch" --poll > /dev/null 2>&1
check "$(qget repo--bagy state) $([ -f "$PO" ] && echo yes || echo no)" "queued yes" "  still stale at t0 + POLL: the poll's pass keeps the poll loaded"
# with its Antigravity block: an owner whose registry holds no agy row publishes none, and its builder claims no agy step
# (the case below)
now=$(date +%s)
printf '{"at": %s, "cap": 1, "registry_sha256": "%s", "runs": [], "slots": 0, "antigravity": {"at": %s, "eligible": true, "why": "allowed", "repos": {}, "fence": {"at": %s, "repos": {}}}}\n' \
  "$now" "$rsha" "$now" "$now" > "$T/bshare/$me_u/runs.json"
DISPATCH_RC_ME=builder-agy DISPATCH_QUEUE_NOW=$(( t0 + 120 )) "$B/dispatch" --poll > "$T/out" 2>&1
check "$(qget repo--bagy state claimed_by)" "claimed laptop" "  owner publication fresh at t0 + 2*POLL: the poll's pass claims the builder's entry"
check "$([ -f "$PO" ] && echo yes || echo no)" "no" "  and unloads the poll once the builder reaches its shared cap (1 of 1)"
rm_own "$T/bshare"

echo "  a builder whose owner publishes no Antigravity block claims no agy step: its sweep says why, another agy host takes it"
# agy-owner-publish (2026-12-06): agybuild's fence gate holds every agy build and review on such a builder, so a claim
# there parked the step for a person's word (ships-default S2 on a yard node's builder, whose owner's registry lacked
# an antigravity row); _ag_publisher publishes a block only where one stands
qreset
mkdir -p "$T/bshare/$me_u" "$T/bshare/builder-agy" "$T/bshare2/$me_u" "$T/bshare2/builder-agy"
printf 'laptop:agy\nbuildbox:agy\n' > "$(cfg_own wharf-runs/features)"
now=$(date +%s)
printf '{"at": %s, "cap": 2, "registry_sha256": "%s", "runs": [], "slots": 0}\n' "$now" "$rsha" > "$T/bshare/$me_u/runs.json"
HOME="$T/home-b" python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-12-06-nag --host buildbox --needs agy "${QC[@]}" > /dev/null
DISPATCH_RC_ME=builder-agy DISPATCH_QUEUE_NOW=$now python3 "$QB" sweep "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--nag state inelig_laptop)" "queued $now" "a fresh owner publication with no Antigravity block: the builder's sweep claims nothing and writes its word"
check "$(qget repo--nag inelig_why_laptop)" "laptop's owner publishes no Antigravity block in the slot share, so agy's pre-flight would hold the build" \
  "  and its reason beside it, which only that host can read (agy-lanes-idle)"
DISPATCH_RC_ME=builder-agy python3 "$QB" list --all "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "not here: laptop's owner publishes no Antigravity block in the slot share" "  the queue line names why"
printf '{"at": %s, "cap": 2, "registry_sha256": "%s", "runs": [], "slots": 0, "antigravity": {"at": %s, "probed_at": %s, "eligible": false, "why": "no enabled antigravity row in owner accounts.json", "repos": {}}}\n' \
  "$now" "$rsha" "$now" "$now" > "$T/bshare/$me_u/runs.json"
DISPATCH_RC_ME=builder-agy python3 "$QB" list --all "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "not here: laptop's owner's Antigravity publication says no enabled antigravity row" "  nor one whose block says the owner's agy rows are all disabled"
printf '{"at": %s, "cap": 2, "registry_sha256": "%s", "runs": [], "slots": 0, "antigravity": {"at": %s, "probed_at": %s, "eligible": false, "why": "limits unknown (owner accounts.json unreadable)", "repos": {}}}\n' \
  "$now" "$rsha" "$now" "$now" > "$T/bshare/$me_u/runs.json"
DISPATCH_RC_ME=builder-agy python3 "$QB" list --all "${QC[@]}" > "$T/out" 2>&1
check "$(grep -c "laptop's owner" "$T/out")" "0" "  a block that holds for another reason (a torn registry) is the pre-flight's, as before: no claim refusal"
printf '{"at": %s, "cap": 2, "registry_sha256": "%s", "runs": [], "slots": 0}\n' "$now" "$rsha" > "$T/bshare/$me_u/runs.json"
DISPATCH_RC_ME=builder-agy python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1
DISPATCH_RC_ME=builder-agy python3 "$QB" list --all "${QC[@]}" > "$T/out" 2>&1
check "$(qget repo--nag state):$(grep -c "not here: laptop's owner publishes no Antigravity block" "$T/out")" "queued:1" "  its claim pass refuses it too, for that reason"
# agy-lanes-idle (2026-12-07): every other agy lane wrote no word and claimed nothing for hours, its slots full with its
# Mac's owner's runs (until builder-room a builder counted the whole Mac against its cap): the queue line names each lane
# that may take it, and which bound holds a full one
abrow() {   # buildbox's row on the hosts ref, a builder's: BUSY of CAP slots, none of its runs its own
  printf '{"host": "buildbox", "at": %s, "builder": true, "load": {}, "mem": {}, "limits": {}, "headroom": {"room": true}, "slots": {"busy": %s, "cap": %s}, "runs": []}\n' \
    "$(date +%s)" "$1" "$2" > "$T/brow.json"
  DISPATCH_HOST=buildbox python3 "$QB" hosts put --file "$T/brow.json" --refresh > /dev/null 2>&1; }
abrow 2 2
DISPATCH_HOST=deskhost python3 "$QB" list --all "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "takers: buildbox full: 2 of 2 slots busy (0 its own; its Mac's total holds it); laptop refuses: laptop's owner publishes no Antigravity block" \
  "  a host that may not take it lists each agy lane: one full at its Mac's total (none its own), one refusing with its own reason"
python3 - "$QB" > "$T/out" 2>&1 <<'PY'   # a run with no name to say is counted in fence.confined, never a row
import importlib.machinery, importlib.util, sys, time
ld = importlib.machinery.SourceFileLoader("dq_confined", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader("dq_confined", ld)); sys.modules["dq_confined"] = q; ld.exec_module(q)
t = time.time()
row = {"at": t, "builder": True, "slots": {"busy": 2, "cap": 2}, "runs": [{"repo": "app"}]}
for fence in ({"confined": 1, "listed": 0}, {"confined": 0, "listed": 1}, {"confined": 1}, None):
    print(q.taker_word({}, "buildbox", dict(row, fence=fence), t))
PY
check "$(cat "$T/out")" "full: 2 of 2 slots busy (2 its own; its own runs hold it)
full: 2 of 2 slots busy (1 its own; its Mac's total holds it)
full: 2 of 2 slots busy (2 its own; its own runs hold it)
full: 2 of 2 slots busy (1 its own; its Mac's total holds it)" "  a full builder's unnamed run counts as its own, an older sampler's row included"
abrow 0 2
DISPATCH_HOST=deskhost python3 "$QB" list --all "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "takers: buildbox has room: its next sweep or claim judges it; laptop refuses" "  the lane's slots free: the line says so, and leaves the claim to its pass"
cat > "$T/takers.py" <<'PY2'
import importlib.machinery, sys, time
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
t = int(time.time())
row = {"at": t, "builder": True, "slots": {"busy": 0, "cap": 2}, "runs": []}
e = {"state": "queued", "needs": ["agy"], "repo": "repo"}
sw = {"rows": {}, "bad": set(), "unreadable": None, "offline": None}
print(q.taker_word(dict(e, refused_by={"buildbox": t - 60}, last_refusal="its pre-flight failed"), "buildbox", row, t, sw))
print(q.taker_word(e, "buildbox", row, t, dict(sw, unreadable="never fetched here")))
print(q.taker_word(e, "buildbox", row, t, dict(sw, bad={"buildbox"})))
print(q.taker_word(e, "buildbox", dict(row, slots={"busy": 2, "cap": 2, "reserved": 1}, runs=None), t, sw))
class St:
    name = "fleet"
q.fleet_hosts = lambda e, local=False, scope=None: ["laptop"]
q.eligibility = lambda e, x, feats=None, *, placing=False: None
print(q.takers_line(e, St(), "laptop", {}, {}, sw, t))
print(q.takers_line(dict(e, not_before=t + 3600), St(), "laptop", {}, {}, sw, t).split(" (")[0])
PY2
python3 "$T/takers.py" "$QB" > "$T/out" 2>&1
check "$(sed -n 1p "$T/out")" "refused it at its start within the hour (last: its pre-flight failed)" "  a lane that refused the step at its start says so, never room (round 1's finding)"
check "$(sed -n 2p "$T/out")" "has room: its next sweep or claim judges it" "  a switch copy that does not read here says nothing of the lane's switch"
check "$(sed -n 3p "$T/out")" "its lane switch does not read: its claims held" "  a lane's own switch entry that does not read: held, said as such"
check "$(sed -n 4p "$T/out")" "full: 2 of 2 slots busy (its own runs unread, 1 reserved; its own runs or its Mac's total hold it)" \
  "  a builder whose runs are unread is never said to hold none"
check "$(sed -n 5p "$T/out")" "takers: none but this host" "  the reading host the only lane: never 'none the config names'"
check "$(sed -n 6p "$T/out")" "takers: each held: not before its retry time" "  a hold every lane meets is said once"
# buildbox, another builder whose owner publishes the block (its own slot share)
echo "$T/bshare2" > "$(cfg_own wharf-runs/slot-share)"
printf '{"at": %s, "cap": 2, "registry_sha256": "%s", "runs": [], "slots": 0, "antigravity": {"at": %s, "eligible": true, "why": "allowed", "repos": {}, "fence": {"at": %s, "repos": {}}}}\n' \
  "$now" "$rsha" "$now" "$now" > "$T/bshare2/$me_u/runs.json"
DISPATCH_HOST=buildbox DISPATCH_RC_ME=builder-agy python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--nag state claimed_by inelig_laptop)" "claimed buildbox $now" "  another agy host, whose owner publishes the block, claims it"
"${QGIT[@]}" update-ref -d refs/regatta/hosts 2>/dev/null
rm_own "$T/bshare" "$T/bshare2"
rm -f "$(cfg_own wharf/repos.json)" "$(cfg_own wharf-runs/slot-share)" "$(cfg_own wharf-runs/only)" "$(cfg_own wharf-runs/features)" "$(cfg_own wharf-runs/builder-source)"

echo "  agy-claim-stall: the owner keeps a slot for a slot-share peer's entry ranked ahead; a stale peer or a lapsed grace keeps none"
# the peer is this suite's own user (read_peer wants a real one), its row laptop-<user>; the owner a stand-in name
PH="$HL/Caches/run-seed/peer-holds.json"; QC1=(--cap 1 "${QC[@]:2}")
qreset; rm_own "$PH"
me_u=$(id -un); mkdir -p "$T/pshare/$me_u" "$(cfg_own wharf)"
python3 -c 'import json, os, sys; from pathlib import Path
keys = list({str(Path(sys.argv[1]).resolve()), os.path.abspath(sys.argv[1])})
Path(sys.argv[2]).write_text(json.dumps({"repos": {k: {"github": "example/repo"} for k in keys}, "scopes": {"open": {"repos": ["*"]}}}))' "$T/repo" "$(cfg_own wharf/repos.json)"
echo "$T/pshare" > "$(cfg_own wharf-runs/slot-share)"
echo "laptop-$me_u:agy" > "$(cfg_own wharf-runs/features)"
pub() { printf '{"at": %s, "cap": %s, "runs": [], "slots": %s}\n' "$1" "${3:-3}" "${2:-0}" > "$T/pshare/$me_u/runs.json"; }
ownclaim() { DISPATCH_RC_ME=owner-x DISPATCH_QUEUE_NOW=$1 python3 "$QB" claim "${QC1[@]}" > /dev/null 2>&1; }
pub "$(date +%s)"; t0=$(date +%s)
DISPATCH_QUEUE_NOW=$t0 enq pk-agy --needs agy
DISPATCH_QUEUE_NOW=$(( t0 + 1 )) enq pk-own
ownclaim $(( t0 + 2 ))
check "$(qget repo--pk-own state) $(qget repo--pk-agy state)" "queued queued" "an agy entry ranked ahead, the peer live: the owner leaves its one free slot (main took pk-own)"
has "$QL" "\"event\": \"peer-slot-kept\"" "  queue.jsonl says the slot was kept"
has "$QL" "a slot kept for laptop-$me_u: fleet:repo--pk-agy ranks ahead" "  and the no-room line names the peer and the entry"
pub 1
ownclaim $(( t0 + 3 ))
check "$(qget repo--pk-own state)" "claimed" "  the peer's publication stale: no slot kept, the owner claims its own"
qreset; rm_own "$PH"; pub "$(date +%s)"
DISPATCH_QUEUE_NOW=$t0 enq pk-own2
DISPATCH_QUEUE_NOW=$(( t0 + 1 )) enq pk-agy2 --needs agy
ownclaim $(( t0 + 2 ))
check "$(qget repo--pk-own2 state)" "claimed" "the owner's own entry ranked ahead of the peer's: claimed, no slot kept"
# shared-queue S3's landing review: a peer's entry ranks in the peer's own order, so one preferring the peer's row is
# its tier 2, as the owner's younger entry preferring this host is the owner's; ranked in the owner's tiers it was tier 3
qreset; rm_own "$PH"; pub "$(date +%s)"
DISPATCH_QUEUE_NOW=$t0 enq pk-agyp --needs agy --prefer "laptop-$me_u"
DISPATCH_QUEUE_NOW=$(( t0 + 1 )) enq pk-ownp --prefer laptop --typed
ownclaim $(( t0 + 2 ))
check "$(qget repo--pk-ownp state) $(qget repo--pk-agyp state)" "queued queued" \
  "an older peer entry preferring the peer's row beside the owner's younger one preferring this host: the slot is kept for the peer"
qreset; rm_own "$PH"; pub "$(date +%s)"
DISPATCH_QUEUE_NOW=$t0 enq pk-agyh --needs agy --prefer laptop --typed
DISPATCH_QUEUE_NOW=$(( t0 + 1 )) enq pk-ownh --prefer laptop --typed
ownclaim $(( t0 + 2 ))
check "$(qget repo--pk-ownh state) $(qget repo--pk-agyh state)" "queued queued" \
  "  and an older agy entry preferring this host (a --next that drew a vendor arm): ranked in the best of the Mac's orders, its slot is kept too"
qreset; rm_own "$PH"; pub "$(date +%s)" 1 1
DISPATCH_QUEUE_NOW=$t0 enq pk-agy3 --needs agy
DISPATCH_QUEUE_NOW=$(( t0 + 1 )) enq pk-own3
DISPATCH_RC_ME=owner-x DISPATCH_QUEUE_NOW=$(( t0 + 2 )) python3 "$QB" claim --cap 2 "${QC[@]:2}" > /dev/null 2>&1
check "$(qget repo--pk-own3 state)" "claimed" "the peer at its own cap (1 of 1, the owner's 2): no slot kept for it, the owner claims its own"
qreset; rm_own "$PH"; pub "$(date +%s)" 0 2
DISPATCH_QUEUE_NOW=$t0 enq pk-o1; DISPATCH_QUEUE_NOW=$(( t0 + 1 )) enq pk-o2
DISPATCH_RC_ME=owner-x DISPATCH_QUEUE_NOW=$(( t0 + 2 )) python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1
DISPATCH_QUEUE_NOW=$(( t0 + 3 )) enq pk-agy5 --needs agy; DISPATCH_QUEUE_NOW=$(( t0 + 4 )) enq pk-o3
DISPATCH_RC_ME=owner-x DISPATCH_QUEUE_NOW=$(( t0 + 5 )) python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--pk-o1 state) $(qget repo--pk-o2 state) $(qget repo--pk-o3 state)" "claimed claimed queued" \
  "the Mac at 2 of the owner's 3, the peer at 0 of its own cap 2: it could claim, so the last slot is kept (builder-room; main counted the whole Mac against the peer's 2)"
qreset; rm_own "$PH"; pub "$(date +%s)" 0 2
DISPATCH_QUEUE_NOW=$t0 enq pk-agy6 --needs agy; DISPATCH_QUEUE_NOW=$(( t0 + 1 )) enq pk-o4; DISPATCH_QUEUE_NOW=$(( t0 + 2 )) enq pk-o5
DISPATCH_RC_ME=owner-x DISPATCH_QUEUE_NOW=$(( t0 + 3 )) python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--pk-o4 state) $(qget repo--pk-o5 state)" "claimed claimed" \
  "the peer's published cap 2 under the owner's 3: the owner stops at 2, its cap less the one slot kept (builder-room: the peer's cap bounds its own runs, never the Mac's)"
phigh() {   # KEY: its priority made high in the scratch queue ref by plumbing (the put's own flag is refused unattended)
  local tip blob tree
  tip=$("${QGIT[@]}" rev-parse refs/regatta/queue)
  blob=$("${QGIT[@]}" show "$tip:queue/$1.json" | python3 -c 'import json,sys; d=json.load(sys.stdin); d["priority"]="high"; print(json.dumps(d))' | "${QGIT[@]}" hash-object -w --stdin)
  GIT_INDEX_FILE="$T/pidx" "${QGIT[@]}" read-tree "$tip"
  GIT_INDEX_FILE="$T/pidx" "${QGIT[@]}" update-index --cacheinfo 100644,"$blob","queue/$1.json"
  tree=$(GIT_INDEX_FILE="$T/pidx" "${QGIT[@]}" write-tree)
  "${QGIT[@]}" update-ref refs/regatta/queue "$(echo high | "${QGIT[@]}" commit-tree "$tree")"
}
pland() {   # the owner's state of its landing, whatever key the put gave it
  local k; for k in $("${QGIT[@]}" ls-tree --name-only refs/regatta/queue queue/ 2>/dev/null); do
    case "$k" in *pk-fin*) "${QGIT[@]}" show "refs/regatta/queue:$k" | python3 "$T/qget.py" state;; esac; done
}
( fixture_finish_ready )   # this host reads as one prepared to land (its stand-ins, named on the calls below alone)
FR=(WHARF_RUNS_LAUNCHCTL="$(cfg_own finish-ready)/launchctl" HELLOWORLD_WORDLIST="$(cfg_own finish-ready)/wordlist.txt")
qreset; rm_own "$PH"; pub "$(date +%s)"
DISPATCH_QUEUE_NOW=$t0 enq pk-o6
DISPATCH_RC_ME=owner-x DISPATCH_QUEUE_NOW=$(( t0 + 1 )) python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1
DISPATCH_QUEUE_NOW=$(( t0 + 2 )) enq pk-agy7 --needs agy; phigh repo--pk-agy7
DISPATCH_QUEUE_NOW=$(( t0 + 3 )) enq pk-b7; phigh repo--pk-b7
env "${FR[@]}" DISPATCH_QUEUE_NOW=$(( t0 + 4 )) python3 "$QB" enqueue --kind finish --repo "$T/repo" \
  --branch claude/laptop/2026-10-27-pk-fin --tip "$(git -C "$T/repo" rev-parse HEAD)" \
  --finish '{"by": "sweep", "rule": "A", "from": "laptop"}' "${QC[@]}" > /dev/null
env "${FR[@]}" DISPATCH_RC_ME=owner-x DISPATCH_QUEUE_NOW=$(( t0 + 5 )) python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--pk-agy7 state) $(qget repo--pk-b7 state) $(pland)" "queued queued claimed" \
  "a high build behind the peer's high entry waits on the landing's slot; the landing behind it still takes its own"
qreset; rm_own "$PH"; pub "$(date +%s)"
DISPATCH_QUEUE_NOW=$t0 enq pk-agy4 --needs agy
DISPATCH_QUEUE_NOW=$(( t0 + 1 )) enq pk-own4
ownclaim $(( t0 + 2 ))
check "$(qget repo--pk-own4 state)" "queued" "a grace's first pass: the slot kept"
ownclaim $(( t0 + 2 + 600 ))
check "$(qget repo--pk-own4 state)" "queued" "  ten minutes on, the peer's sweep not yet come: still kept"
ownclaim $(( t0 + 2 + 1201 ))
check "$(qget repo--pk-own4 state) $(qget repo--pk-agy4 state)" "claimed queued" "  past PEER_GRACE with no claim by the peer: it lapses, the owner claims its own"
cat > "$T/peerset.py" <<'PY'
import importlib.machinery, importlib.util, json, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
ld.exec_module(q)
E, P = json.load(open(sys.argv[2])), sys.argv[3]   # a queued agy entry as the put made it; the peer's row
t, g, s, gap = 10000, q.PEER_GRACE, q.SKIP, q.PEER_GAP
B = {"p": "fleet:k"}
r = q.peer_holds_settle({}, B, {"p"}, {}, t)
r2 = q.peer_holds_settle(r, B, {"p"}, {}, t + 600)
r3 = q.peer_holds_settle(r2, {}, {"p"}, {}, t + g)
print(r == {"p": {"since": t, "kept_at": t}},
      q.peer_holds_settle(r, {}, {"p"}, {"p": t + 5}, t + 9) == {},                     # it started a run since: forgotten
      q.peer_holds_settle(r, {}, set(), {}, t + 9) == {},                               # nothing here to take: forgotten
      q.peer_holds_settle(r, B, {"p"}, {}, t + gap + 1)["p"]["since"] == t + gap + 1,   # kept again after a gap: a new grace
      q.peer_lapsed(r2, "p", t + g), not q.peer_lapsed(r2, "p", t + g - 1),
      not q.peer_lapsed(r, "p", t + g),                                                 # kept long ago: no grace runs, none lapses
      r3 == {"p": {"since": t, "kept_at": t + 600, "lapsed": t + g}},
      q.peer_lapsed(r3, "p", t + g + s - 1), q.peer_holds_settle(r3, {}, {"p"}, {}, t + g + s) == {},
      q.peer_holds_settle({"p": {"since": t + 100, "kept_at": t + 100}}, B, {"p"}, {}, t) == {"p": {"since": t, "kept_at": t}},
      [q.peer_taker(dict(E, **x), "laptop", {P: {}}, agy_refused=r) for x, r in (
          ({}, False), ({"running_on": P}, False), ({}, True), ({"kind": q.FINISH}, False),
          ({"needs": ["agy", P + q.STORE_SUFFIX]}, False), ({"needs": ["keep"]}, False))] == [P] + [None] * 5,
      q.peer_started({"state": "running"}) and not q.peer_started({"state": "claimed", "vendor_started": True}),
      bool(q.rc_mod().agy_block_refusal({"cap": 2})) and q.rc_mod().agy_block_refusal({"antigravity": {"eligible": True}}) is None)
PY
qreset; DISPATCH_QUEUE_NOW=$t0 enq pk-ut --needs agy
"${QGIT[@]}" show refs/regatta/queue:queue/repo--pk-ut.json > "$T/pk-ut.json"
check "$(python3 "$T/peerset.py" "$QB" "$T/pk-ut.json" "laptop-$me_u" 2>/dev/null)" "True True True True True True True True True True True True True True" \
  "peer_holds_settle: kept passes in a row run the grace; a started run or nothing to take forgets it; it lapses at PEER_GRACE for SKIP; the peer takes it unless a --next, the owner's own Antigravity refusal, a finish, its own -store or no granted need; only a run counts as started"
qreset; rm_own "$PH" "$T/pshare"
rm -f "$(cfg_own wharf/repos.json)" "$(cfg_own wharf-runs/slot-share)" "$(cfg_own wharf-runs/features)"

echo "  a sweep's reason rides beside its stamp: written once, kept while it holds, cleared with it (agy-lanes-idle)"
qreset
echo "buildbox:feat-r" > "$(cfg_own wharf-runs/features)"
now=$(date +%s)
HOME="$T/home-b" python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-12-07-rw --host buildbox --needs feat-r "${QC[@]}" > /dev/null
DISPATCH_QUEUE_NOW=$now python3 "$QB" sweep "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--rw state inelig_laptop):$(qget repo--rw inelig_why_laptop)" "queued $now:laptop has no feature line, so lacks feat-r" \
  "a host without the entry's feature writes its stamp and its reason"
DISPATCH_HOST=deskhost python3 "$QB" list --all "${QC[@]}" > "$T/out" 2>&1
check "$(grep -E '^rw +queue' "$T/out" | grep -oE 'takers: [a-z]+ ' ):$(grep -E '^rw +queue' "$T/out" | grep -c 'laptop refuses')" "takers: buildbox :0" \
  "  the line names the one host the config lets take it, never the one its config says lacks the feature"
sha1=$("${QGIT[@]}" rev-parse -q --verify refs/regatta/queue)
DISPATCH_QUEUE_NOW=$(( now + 600 )) python3 "$QB" sweep "${QC[@]}" > /dev/null 2>&1
check "$("${QGIT[@]}" rev-parse -q --verify refs/regatta/queue)" "$sha1" "  the next sweep, the same verdict: nothing written"
"${QGIT[@]}" show refs/regatta/queue:queue/repo--rw.json | python3 -c 'import json,sys; d=json.load(sys.stdin); d.pop("inelig_why_laptop"); print(json.dumps(d))' > "$T/rw.json"
python3 - "$T/queue.git" "$T/rw.json" <<'PY2'
import subprocess, sys
g = ["git", "--git-dir=" + sys.argv[1]]
blob = subprocess.run(g + ["hash-object", "-w", sys.argv[2]], capture_output=True, text=True, check=True).stdout.strip()
idx = {"GIT_INDEX_FILE": sys.argv[2] + ".idx"}
import os
env = dict(os.environ, **idx)
subprocess.run(g + ["read-tree", "refs/regatta/queue"], env=env, check=True)
subprocess.run(g + ["update-index", "--cacheinfo", "100644,%s,queue/repo--rw.json" % blob], env=env, check=True)
tree = subprocess.run(g + ["write-tree"], env=env, capture_output=True, text=True, check=True).stdout.strip()
c = subprocess.run(g + ["commit-tree", tree, "-p", "refs/regatta/queue", "-m", "an older host's stamp"], capture_output=True, text=True, check=True).stdout.strip()
subprocess.run(g + ["update-ref", "refs/regatta/queue", c], check=True)
PY2
DISPATCH_QUEUE_NOW=$(( now + 1200 )) python3 "$QB" sweep "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--rw inelig_laptop):$(qget repo--rw inelig_why_laptop)" "$now:laptop has no feature line, so lacks feat-r" \
  "  a stamp an older host wrote alone gets its reason at the next sweep, the stamp kept"
printf 'buildbox:feat-r\nlaptop:feat-r\n' > "$(cfg_own wharf-runs/features)"
DISPATCH_QUEUE_NOW=$(( now + 1800 )) python3 "$QB" sweep --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null 2>&1
check "$(qget repo--rw state inelig_laptop inelig_why_laptop)" "queued None None" "  its line came back (a full host claims nothing): the stamp and its reason both go"
rm -f "$(cfg_own wharf-runs/features)"

echo "  the poll's pass: one ls-remote; a claim only when the ref moved or an entry is claimable here"
qreset
DISPATCH_QUEUE_NOW=$(date +%s) python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-p2 --refused "the cap" "${QC[@]}" > /dev/null
python3 "$QB" claim "${QC[@]}" > /dev/null
before=$(grep -c '"event": "no-room"\|"event": "claimed"' "$QL")
"$B/dispatch" --poll > "$T/out" 2>&1
check "$(grep -c '"event": "no-room"\|"event": "claimed"' "$QL")" "$before" "the ref unmoved, nothing claimable here: no claim pass"
mkdir -p "$T/home-b"
HOME="$T/home-b" python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-new --host buildbox "${QC[@]}" > /dev/null
"$B/dispatch" --poll > "$T/out" 2>&1
check "$(qget repo--new state claimed_by)" "claimed laptop" "another host's put moved the ref: the pass claims it here"
has "$T/out" "claimed fleet:repo--new" "  said"
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 3700 )) "$B/dispatch" --poll > "$T/out" 2>&1
check "$(qget repo--p2 state)" "claimed" "the hour's skip over, the ref unmoved: the pass claims it"
echo "$T/no-such.git" > "$(cfg_own wharf-runs/queue-repo)"
"$B/dispatch" --poll > "$T/out" 2>&1; check "$?" "0" "a home that does not answer: the pass exits 0…"
has "$T/out" "queue unreachable" "  …saying so (the sweep is the bound)"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
echo off > "$(cfg_own wharf-runs/queue-repo)"
"$B/dispatch" --claim > "$T/out" 2>&1; check "$?:$(wc -c < "$T/out" | tr -d ' ')" "0:0" "dispatch --claim with no home: exit 0, nothing said"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
"$B/dispatch" --claim --event-at soon > /dev/null 2>&1; check "$?" "2" "--event-at takes an epoch"

echo "the watcher's claim (dispatch-rc): when its run turns parked, once a stretch; an orphan's end"
qreset
check "$(rcpy home)" "True" "a queue home: the watcher claims"
echo off > "$(cfg_own wharf-runs/queue-repo)"; check "$(rcpy home)" "False" "  off: it never starts dispatch"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
EV=$(( $(date +%s) - 30 ))
DISPATCH_QUEUE_NOW=$(( EV - 60 )) enq w1   # queued before the slot freed: the freeing is its event
DISPATCH_MAX_RUNS=3 rcpy claim "$EV" > "$T/out"
has "$T/out" "queue: claimed as a test: claimed fleet:repo--w1" "rc's queue_claim runs dispatch --claim and logs what it took"
check "$(qget repo--w1 state event_at)" "claimed $EV" "  the entry's event_at is the watcher's word (when the slot freed)"
check "$(grep '"event": "claimed"' "$QL" | tail -1 | python3 -c 'import json, sys; d = json.loads(sys.stdin.read()); print(d["event_at"], d["claim_s"] >= 30)')" \
  "$EV True" "  queue.jsonl's claimed line carries it, and the seconds to the claim"
check "$(rcpy loop busy,idle,idle,busy,waiting,busy '{}' | tail -1)" "2" "watch_loop: one claim per parked stretch (idle, then waiting)"
check "$(rcpy loop busy,idle,idle '{"yolo": 1}' | tail -1)" "0" "  never for a yolo run: its end hands the slot to its landing"
check "$(rcpy loop busy,idle '{"task_mode": "dnd"}' | tail -1)" "0" "  nor a dnd run"
check "$(rcpy loop busy,idle '{"probe": 1}' | tail -1)" "0" "  nor a probe"
check "$(rcpy finish gone | tail -1)" "1" "an orphan's end (its watcher gone): claimed, nothing else would"
check "$(rcpy finish here | tail -1)" "0" "  a watched run's end: its fire path claims, after its launch"

echo "G3's event_at: the claim stamps it, the run's started line carries it"
qreset
EV=$(( $(date +%s) - 12 ))
DISPATCH_QUEUE_NOW=$(( EV - 60 )) enq g3
python3 "$QB" claim --event-at "$EV" "${QC[@]}" > /dev/null
P=$(qplists | head -1)
check "$(pkey "$P" EnvironmentVariables DISPATCH_EVENT_AT)" "$EV" "the claimed job carries DISPATCH_EVENT_AT"
check "$(pkey "$P" EnvironmentVariables DISPATCH_YEAR)" "None" "  and no DISPATCH_YEAR: a claim in a year's last seconds is no stale job (the first review's item 6)"
check "$(pkey "$P" EnvironmentVariables DISPATCH_PUT_AT)" "$(( EV - 60 ))" \
  "  and DISPATCH_PUT_AT, the entry's put_at, for the run's record (overhead-roi S1): the put, not the claim"
DISPATCH_EVENT_AT=$EV python3 "$QB" started fleet:repo--g3 --session s-g3 --label "$(basename "$P" .plist)" "${QC[@]}" > /dev/null
check "$(grep '"event": "started"' "$QL" | tail -1 | python3 -c 'import json, sys; d = json.loads(sys.stdin.read()); print(d["event_at"], d["wait_s"] >= 12)')" \
  "$EV True" "  the started line: event_at and wait_s, G3 in one line"
EV2=$(( $(date +%s) + 5 ))
DISPATCH_QUEUE_NOW=$EV2 enq g3b
python3 "$QB" claim --event-at "$EV" "${QC[@]}" > /dev/null
check "$(qget repo--g3b event_at)" "$EV2" "  an entry queued after the slot freed: its own queueing is the event"
grep -q -- '-u DISPATCH_LOADED_AT -u DISPATCH_EVENT_AT' "$B/dispatch"; check "$?" "0" "  the session never sees DISPATCH_EVENT_AT (the env -u lists)"
check "$(grep -E -- '-u DISPATCH_LOADED_AT|unset DISPATCH_LABEL ' "$B/dispatch" | grep -vc DISPATCH_EVENT_AT)" "0" \
  "    in every list that drops DISPATCH_LOADED_AT"
check "$(grep -E -- '-u DISPATCH_LOADED_AT|unset DISPATCH_LABEL ' "$B/dispatch" | grep -vc DISPATCH_PUT_AT)" "0" \
  "  nor DISPATCH_PUT_AT, in every such list"
check "$(python3 -c 'import sys; from importlib.machinery import SourceFileLoader; m = SourceFileLoader("rc_put", sys.argv[1]).load_module(); print("DISPATCH_PUT_AT" in m.JOB_ENV, "put_at" in m.INTS)' "$B/dispatch-rc" 2>/dev/null)" "True True" \
  "  dispatch-rc drops it from a claim inside a run (JOB_ENV), and reads a record's put_at as a number"

echo "the S1 reviews' items carried to S2 (docs/dispatch-queue-s1-review-*.md)"
qreset
check "$(qpy noreap "$T/repo" | tail -1)" "False 0 False" "S2a review item 1: the queue's claim reaps nothing, and its process never claims from finish()"
qreset
check "$(rcpy alive "$QB")" "False True" "first review's item 2: a live pid with another start time is not the run (a reused pid)"
check "$(qpy git-count "$T/queue.git")" "5 True True" "five entries: 5 write calls and one batched entry read, independent of recovery-ref bookkeeping"
qreset
qpy contended "$T/queue.git" 9 "$T/repo" claude/laptop/2026-10-27-c5 > "$T/out" 2>/dev/null
has "$T/out" '"offline": "the lease lost 3 times' "fourth review's item 11: a put that lost the lease thrice says so (the outbox), never 'online'"
check "$(ls "$HL/Caches/run-seed/queue/outbox" | wc -l | tr -d ' ')" "1" "  it waits in the outbox"
"$B/dispatch" --sweep > /dev/null 2>&1
check "$(qget repo--c5 state) $(ls "$HL/Caches/run-seed/queue/outbox" | wc -l | tr -d ' ')" "claimed 0" "first review's item 5: the sweep job's pass lands it (and claims it: room here)"
qreset
qpy contended "$T/queue.git" 3 "$T/repo" claude/laptop/2026-10-27-c6 > "$T/out" 2>/dev/null
check "$(qget repo--c6 state) $(ls "$HL/Caches/run-seed/queue/outbox" 2>/dev/null | wc -l | tr -d ' ')" "queued 0" \
  "  a lease lost thrice, then free: enqueue flushes once more at once, and the put lands"
has "$T/out" '"offline": null' "  and nothing waits"
qreset
qpy stale-retry "$T/queue.git" "$T/repo" claude/laptop/2026-10-27-c7 > "$T/out" 2> "$T/err"
check "$?:$(grep -c '"result": "queued"' "$T/out")" "1:0" "S2a review item 5: the retry's flush finds the key another branch's: exit 1 (a one-shot), never 'queued'"
has "$T/err" "is another branch's" "  said why"
# queue-no-eat S3 (R15): the put refused at its replay is kept beside the outbox (kept/), never deleted, and never waits
check "$(qget repo--c7 branch) $(ls "$HL/Caches/run-seed/queue/outbox"/*.json 2>/dev/null | wc -l | tr -d ' ') $(ls "$HL/Caches/run-seed/queue/outbox/kept"/*.json 2>/dev/null | wc -l | tr -d ' ')" "claude/studio/2026-10-27-c7 0 1" "  the other host's entry stands, nothing waits, and the refused put is kept aside (S3)"
check "$(grep -c 'waits in this Mac.s outbox (\$q_off)' "$B/dispatch")" "1" "  dispatch says why it waits there, not 'did not answer' alone"
qreset
# the same with the clone's lock held a second by another process, as a detached kicker or sampler an earlier
# case left running holds it on a loaded runner: the stand-in keyed on a count of sleeps read the lock's waits
# as the rounds' and failed this case alone (regatta#388; docs/runner-interference-2026-11-02.md)
mkdir -p "$HL/Caches/run-seed/queue"; rm -f "$T/held"
rm -f "$T/asked"
# held until enqueue has asked for the lock and waited a little, not for a fixed second: python's start on a
# loaded runner took longer than that, and the case then met a free lock (the landing review)
python3 -c 'import fcntl, os, sys, time
f = open(sys.argv[1], "w"); fcntl.flock(f, fcntl.LOCK_EX); open(sys.argv[2], "w").close()
end = time.monotonic() + 60
while not os.path.exists(sys.argv[3]) and time.monotonic() < end: time.sleep(0.02)
time.sleep(0.5)' "$HL/Caches/run-seed/queue/clone.lock" "$T/held" "$T/asked" &
holder=$!
n=0; while [ ! -f "$T/held" ] && kill -0 "$holder" 2>/dev/null && [ "$n" -lt 400 ]; do sleep 0.05; n=$((n+1)); done
STALE_ASKED="$T/asked" qpy stale-retry "$T/queue.git" "$T/repo" claude/laptop/2026-10-27-c7 > "$T/out" 2> "$T/err"
check "$?:$(grep -c '"result": "queued"' "$T/out")" "1:0" "  the clone's lock held a second meanwhile: still exit 1, never 'queued'"
check "$(qget repo--c7 branch) $(ls "$HL/Caches/run-seed/queue/outbox"/*.json 2>/dev/null | wc -l | tr -d ' ') $(ls "$HL/Caches/run-seed/queue/outbox/kept"/*.json 2>/dev/null | wc -l | tr -d ' ')" "claude/studio/2026-10-27-c7 0 1" "    the other host's entry stands, nothing waits, and the refused put is kept aside (S3)"
wait "$holder"
qreset
check "$(qpy spent)" "fleet:v fleet:w fleet:y fleet:z" "first review's item 10: a reservation whose job exited (its plist gone) is spent; its plist kept (in either folder), young or its claimer alive, held"
rm_own "$HL/Caches/run-seed/queue/claims"; mkdir -p "$HL/Caches/run-seed/queue/claims"
printf '{"qid": "fleet:u", "at": %s, "label": "L1"}' "$(date +%s)" > "$HL/Caches/run-seed/queue/claims/fleet_u.a.json"
printf '{"qid": "fleet:u", "at": %s, "label": "L2"}' "$(date +%s)" > "$HL/Caches/run-seed/queue/claims/fleet_u.b.json"
python3 "$QB" unreserve fleet:u --label L1 "${QC[@]}"
check "$(ls "$HL/Caches/run-seed/queue/claims" | tr '\n' ' ')" "fleet_u.b.json " "  a stale job gives its own reservation back at once (unreserve, by its label)"
python3 "$QB" unreserve fleet:u "${QC[@]}" 2>/dev/null; check "$?" "2" "  never without a label (a newer claim's slot)"
check "$(grep -c 'queue_unreserve; exit 0' "$B/dispatch")" "3" "  dispatch's three stale exits call it (after(), the fire's, a start merge run's)"
# wharf's runs_busy counts the reservations beside the runs (the first review's item 10)
printf '#!/bin/sh\necho 1\n' > "$T/rc-stub"; printf '#!/bin/sh\necho 2\n' > "$T/q-stub"; chmod +x "$T/rc-stub" "$T/q-stub"
check "$(WHARF_DISPATCH_RC="$T/rc-stub" WHARF_DISPATCH_QUEUE="$T/q-stub" DISPATCH_MAX_RUNS=5 python3 -c '
import importlib.machinery, sys
w = importlib.machinery.SourceFileLoader("w", sys.argv[1]).load_module()
s = w.Ship.__new__(w.Ship); s.repo = sys.argv[2]
print(s.runs_busy(sys.argv[2] + "/2026-10-27-x"))' "$B/wharf" "$T/repo")" "(3, 5)" "  wharf's runs_busy: 1 run and 2 reservations, against the cap"
rm_own "$HL/Caches/run-seed/queue/claims"
check "$(WHARF_DISPATCH_RC="$T/rc-stub" WHARF_DISPATCH_QUEUE="$T/q-stub" DISPATCH_MAX_RUNS=5 python3 -c '
import importlib.machinery, sys
w = importlib.machinery.SourceFileLoader("w", sys.argv[1]).load_module()
s = w.Ship.__new__(w.Ship); s.repo = sys.argv[2]
print(s.runs_busy(sys.argv[2] + "/2026-10-27-x"))' "$B/wharf" "$T/repo")" "(1, 5)" "    no claims folder: no queue call"
check "$(qpy raise "$T/repo" dnd dnd)" "none" "fourth review's item 12: an unattended caller's own mode, inherited as the hint, is no raise"
check "$(qpy lowered "$T/repo" | tail -1)" "none | mode dnd over default is a raise" \
  "S2a review item 4: a dnd caller's own mode onto its own branch is no raise; onto a sibling the owner lowered, refused (main's refusal)"
qpy raise "$T/repo" default yolo > "$T/out"; grep -q "raise" "$T/out"; check "$?" "0" "  a yolo hint is judged (never inherited)"
check "$(qpy lowered "$T/repo" forged | tail -1)" "mode dnd over default is a raise" \
  "S2a finish review S1: a run started at default that sets DISPATCH_MODE=dnd itself is judged on its own branch (its record's mode, never its word)"
env -u DISPATCH_LABEL CLAUDE_UNATTENDED=dispatch DISPATCH_MODE=default python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-r12 --env DISPATCH_MODE=yolo "${QC[@]}" > /dev/null 2> "$T/err"
check "$?" "2" "  refused, exit 2…"
has "$T/err" "the next step waits for a run to end" "  …with the cap's waiting words (AGENTS.md: a new refusal reuses them)"
check "$(sed -n '/^queue_args() {/,/^}/p' "$B/dispatch" | grep -c '\[ "\$mode_given" = 1 \] && \[ -n "\$mode" \]')" "1" "  dispatch passes --mode only when one was given"
check "$(sed -n '/^qreserved() {/,/^}/p' "$B/dispatch" | grep -c 'queue_on')" "0" "fourth review's item 14: qreserved starts one python, not queue_on's too"
check "$(sed -n '/^queue_dispatch() {/,/^}/p' "$B/dispatch" | grep -cE 'python3( -[A-Za-z]+)* -c')" "0" "  and queue_dispatch reads the enqueue's answer in qparse's one start"
qreset

echo "S2a's landing review, item 6: the new verbs meet the old guards"
for v in "--claim" "--poll" "--event-at 1" "--kick fleet:x" "--claim --full laptop --from laptop" "--claim --from-stream"; do
  WEEKLY_RUN=t "$B/dispatch" claude/laptop/2026-10-27-wk --repo "$T/repo" --at reset --if-room $v > /dev/null 2> "$T/err"
  check "$?:$(grep -c 'under WEEKLY_RUN=t only' "$T/err")" "2:1" "WEEKLY_RUN refuses the one shape with $v"
done
for r in 'dispatch --claim' 'dispatch --poll' 'dispatch-queue poll' 'dispatch-queue jobs' 'dispatch --queue-jobs' 'dispatch-queue unreserve' 'dispatch --kick' 'dispatch-queue kick' 'dispatch-rc kick-listen'; do
  check "$(grep '^denied=(' "$B/dispatch" | grep -cF "\"Bash(*$r*)\"")" "1" "  a run's deny list names $r"
done


echo "S5: eligibility — a host claims by its feature line, the pin and the scope's berths (docs/dispatch-queue-contract-2026-10-25.md)"
qreset
FEAT="$(cfg_own wharf-runs/features)"
printf 'laptop:feat-a\nbuildbox:feat-b,Feat-C\n' > "$FEAT"
RK="$(cd "$T/repo" && pwd -P)"
Q5=(python3 "$QB" enqueue --repo "$T/repo" "${QC[@]}")
claim_as() { DISPATCH_HOST=$1 python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1; }
"${Q5[@]}" --branch claude/laptop/2026-10-29-n5a --needs feat-b > "$T/out" 2>&1; check "$?" "0" "an entry with a need only the other host meets is queued"
check "$(qget repo--n5a state needs)" "queued ['feat-b']" "  carrying its needs"
claim_as laptop
check "$(qget repo--n5a state claimed_by)" "queued None" "  the host without the feature skips it…"
DISPATCH_HOST=laptop python3 "$QB" list --all "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "not here: laptop lacks feat-b" "  …and says why in the listing"
has "$T/out" "needs feat-b" "  …with the need named"
claim_as buildbox
check "$(qget repo--n5a state claimed_by)" "claimed buildbox" "  the host whose line names it claims it"
qreset
echo "  a need is met by every name on the line, and names are case-folded"
"${Q5[@]}" --branch claude/laptop/2026-10-29-n5b --needs feat-b,feat-c > /dev/null 2>&1; claim_as buildbox
check "$(qget repo--n5b state claimed_by)" "claimed buildbox" "  two needs, both on the line (the line's Feat-C folds)"
qreset
"${Q5[@]}" --branch claude/laptop/2026-10-29-n5c --needs feat-b,feat-a > "$T/out" 2>&1
check "$?" "3" "needs no single host meets together (feat-a is laptop's, feat-b buildbox's): exit 3"
qreset
echo "  at enqueue: a need no host meets is exit 3, and never queued"
"${Q5[@]}" --branch claude/laptop/2026-10-29-n5d --needs feat-z > "$T/out" 2> "$T/err"; check "$?" "3" "a need nobody meets: exit 3"
has "$T/err" "no host meets this run" "  …naming it"
has "$T/err" "laptop lacks feat-z" "  …and each host's reason"
check "$(qget repo--n5d state)" "" "  nothing reached the queue"
check "$(wc -c < "$T/out" | tr -d ' ')" "0" "  and stdout is empty, so dispatch reads no entry"
"${Q5[@]}" --branch claude/laptop/2026-10-29-n5d --needs 'Feat Z' > /dev/null 2>&1; check "$?" "2" "a malformed name is a usage error, exit 2"
"${Q5[@]}" --branch claude/laptop/2026-10-29-n5e --needs feat-b --pin laptop > "$T/out" 2> "$T/err"; check "$?" "3" "a need met only off the pin: exit 3 too"
has "$T/err" "buildbox: pinned to laptop" "  the pin is a reason like any"
printf 'buildbox:feat-b\n' > "$FEAT"
"${Q5[@]}" --branch claude/laptop/2026-10-29-n5f --needs feat-a > /dev/null 2>&1; check "$?" "3" "a host with no line meets no need (laptop's line is gone)"
rm -f "$FEAT"
"${Q5[@]}" --branch claude/laptop/2026-10-29-n5g --needs feat-a > /dev/null 2>&1; check "$?" "3" "no features file at all: no host meets a need"
"${Q5[@]}" --branch claude/laptop/2026-10-29-n5h > /dev/null 2>&1; check "$?" "0" "an entry with no needs asks for no line"
qreset
echo "  the pin"
printf 'laptop:feat-a\nbuildbox:feat-b\n' > "$FEAT"
"${Q5[@]}" --branch claude/laptop/2026-10-29-n5i --pin buildbox > /dev/null 2>&1
claim_as laptop
check "$(qget repo--n5i state claimed_by)" "queued None" "a pinned entry is not claimed off its pin"
claim_as buildbox
check "$(qget repo--n5i state claimed_by)" "claimed buildbox" "  and is claimed on it"
qreset
echo "  the scope's berths and the repo's clone hosts (berth's filters)"
printf '{"repos": {"%s": {"hosts": ["buildbox"]}}}\n' "$RK" > "$T/repos.json"
export CLAUDE_REPOS_JSON="$T/repos.json"
"${Q5[@]}" --branch claude/laptop/2026-10-29-n5j > /dev/null 2>&1; check "$?" "0" "a repo cloned on one host only: queued"
claim_as laptop
check "$(qget repo--n5j state claimed_by)" "queued None" "  the other host, left out by the clone hosts, skips it"
claim_as buildbox
check "$(qget repo--n5j state claimed_by)" "claimed buildbox" "  the named host claims it"
qreset
printf '{"repos": {"%s": {"hosts": ["elsewhere"]}}}\n' "$RK" > "$T/repos.json"
"${Q5[@]}" --branch claude/laptop/2026-10-29-n5k > "$T/out" 2> "$T/err"; check "$?" "3" "berths and clone hosts that share none with the fleet: exit 3, never queued"
printf '{"repos": {"%s": {"hosts": ["laptop", "buildbox"]}}, "scopes": {"s": {"repos": ["%s"], "berths": ["buildbox"]}}}\n' "$RK" "$RK" > "$T/repos.json"
"${Q5[@]}" --branch claude/laptop/2026-10-29-n5l > /dev/null 2>&1; claim_as laptop
check "$(qget repo--n5l state claimed_by)" "queued None" "a scope whose berths leave a host out: that host skips the entry"
claim_as buildbox
check "$(qget repo--n5l state claimed_by)" "claimed buildbox" "  the berth claims it"
qreset
printf '{"repos": {' > "$T/repos.json"
"${Q5[@]}" --branch claude/laptop/2026-10-29-n5m > /dev/null 2>&1; check "$?" "2" "a torn registry refuses the enqueue (the fence's rule)"
unset CLAUDE_REPOS_JSON; qreset
echo "  the sweep cards an entry no host may claim, naming each host's reason — each host's own word, never a peer's file"
printf 'laptop:feat-a\nbuildbox:feat-b\n' > "$FEAT"
"${Q5[@]}" --branch claude/laptop/2026-10-29-n5n --needs feat-b > /dev/null 2>&1
printf 'laptop:feat-a\n' > "$FEAT"
LATE=$(( $(date +%s) + 1500 ))
DISPATCH_QUEUE_NOW=$LATE python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
check "$(grep -c 'queue-unclaimed' "$T/out")" "0" "one host's sweep alone: no card (its config says the peer lacks it, but the peer's own word is the proof)"
check "$(qget repo--n5n inelig_laptop)" "$LATE" "  …it writes its own word on the entry"
DISPATCH_HOST=buildbox DISPATCH_QUEUE_NOW=$LATE python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "card queue-unclaimed: fleet:repo--n5n — no host may claim it (" "the other host's sweep, past two sweeps: a card…"
has "$T/out" "laptop lacks feat-b" "  …with the reasons"
DISPATCH_HOST=buildbox DISPATCH_QUEUE_NOW=$LATE python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
check "$(grep -c 'queue-unclaimed' "$T/out")" "0" "  once per entry"
printf 'laptop:feat-a\nbuildbox:feat-b\n' > "$FEAT"
DISPATCH_HOST=buildbox DISPATCH_QUEUE_NOW=$LATE python3 "$QB" sweep "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--n5n state claimed_by)" "claimed buildbox" "a host whose line is back claims it (the entry was never stuck)"
qreset
echo "  a named host that never sweeps blocks no card: past six sweeps it counts by this host's config (S5's landing review)"
printf 'laptop:feat-a\nbuildbox:feat-b\n' > "$FEAT"
"${Q5[@]}" --branch claude/laptop/2026-10-29-n5v --needs feat-b > /dev/null 2>&1
printf 'laptop:feat-a\n' > "$FEAT"
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 3900 )) python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "card queue-unclaimed: fleet:repo--n5v — no host may claim it (" "one host's sweep, the peer silent an hour: a card…"
has "$T/out" "buildbox: no word from its sweep in 65 min (by laptop's config:" "  …naming the silence and whose config judged it"
qreset
echo "  a torn registry writes no word on the entries for that sweep"
"${Q5[@]}" --branch claude/laptop/2026-10-29-n5w --needs feat-a > /dev/null 2>&1
printf '{"repos": {' > "$T/repos-torn.json"
CLAUDE_REPOS_JSON="$T/repos-torn.json" DISPATCH_QUEUE_NOW=$(( $(date +%s) + 3900 )) python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
check "$(qget repo--n5w inelig_laptop):$(grep -c 'queue-unclaimed' "$T/out")" "None:0" "  …and fires no card"
qreset
echo "  two cards of one entry fire once each (the review: one mark per entry overwrote the other)"
printf 'laptop:feat-a\nbuildbox:feat-b\n' > "$FEAT"
"${Q5[@]}" --branch claude/laptop/2026-10-29-n5o --needs feat-b > /dev/null 2>&1
cat > "$T/cards.py" <<'PY2'
import contextlib, importlib.machinery, io, os
q = importlib.machinery.SourceFileLoader("dq", os.environ["QB"]).load_module()
q.card("queue-unclaimed", "fleet:k", {"id": "1"}, "a", mark="1", say=False)
q.card("queue-stuck", "fleet:k", {"claimed_at": 1, "attempts": 4}, "b", say=False)
b = io.StringIO()
with contextlib.redirect_stdout(b):
    q.card("queue-unclaimed", "fleet:k", {"id": "1"}, "a", mark="1")
    q.card("queue-stuck", "fleet:k", {"claimed_at": 1, "attempts": 4}, "b")
print("refired" if b.getvalue() else "once each")
PY2
check "$(QB="$QB" python3 "$T/cards.py")" "once each" "an unclaimed card and a stuck card of one entry, written again: neither fires twice"
qreset
echo "  a node-local queue is claimed by this host alone: the peers' lines cannot help it (the review's WRONG 1)"
printf '{"repos": {}, "scopes": {"vault": {"confidential": true, "repos": ["%s"]}}}' "$RK" > "$T/repos.json"
export CLAUDE_REPOS_JSON="$T/repos.json"
printf 'buildbox:feat-b\n' > "$FEAT"
"${Q5[@]}" --branch claude/laptop/2026-10-29-n5p --needs feat-b > "$T/out" 2> "$T/err"; check "$?" "3" "a need only a peer meets, for a run that never leaves this host: exit 3"
has "$T/err" "laptop has no feature line, so lacks feat-b" "  naming this host alone"
unset CLAUDE_REPOS_JSON; qreset
echo "  a host with a feature line and no ssh alias here is a host (a VM): its need is met"
printf 'laptop:feat-a\nvm1:feat-v\n' > "$FEAT"
"${Q5[@]}" --branch claude/laptop/2026-10-29-n5q --needs feat-v > /dev/null 2>&1; check "$?" "0" "enqueue judges every host the config names, not only this Mac's ssh peers"
qreset
echo "  a feature line split one word per line (the overlay's bootstrap) keeps its host (S5's landing review)"
printf 'laptop:feat-a,\nfeat-b\nbuildbox:feat-c\n' > "$FEAT"
cat > "$T/featsplit.py" <<'PY2'
import importlib.machinery, os
q = importlib.machinery.SourceFileLoader("dq", os.environ["QB"]).load_module()
print(sorted((h, sorted(v)) for h, v in q.features().items()))
PY2
check "$(QB="$QB" python3 "$T/featsplit.py")" "[('buildbox', ['feat-c']), ('laptop', ['feat-a', 'feat-b'])]" "  …a line with no colon continues the host before it, never a host of its own"
echo "  an entry is data: a needs that is no list of names is skipped, and breaks neither the claim nor the listing"
"${Q5[@]}" --branch claude/laptop/2026-10-29-n5r > /dev/null 2>&1
cat > "$T/badneeds.py" <<'PY2'
import importlib.machinery, os
q = importlib.machinery.SourceFileLoader("dq", os.environ["QB"]).load_module()
print(q.Fleet(q.home()).do([{"op": "set", "key": "repo--n5r", "fields": {"needs": True}, "cond": {"state": "queued"}}], "t")[0])
PY2
QB="$QB" python3 "$T/badneeds.py" > /dev/null
claim_as laptop; DISPATCH_HOST=laptop python3 "$QB" list --all "${QC[@]}" > "$T/out" 2>&1; check "$?" "0" "a needs of true: the claim and the listing survive"
has "$T/out" "needs is not a list of feature names" "  …the listing says why it is not claimed"
qreset
echo "  a mixed-version fleet: the entry carries --needs as a flag too, which a host that predates S5 does not know"
printf 'laptop:feat-a\nbuildbox:feat-b\n' > "$FEAT"
"${Q5[@]}" --branch claude/laptop/2026-10-29-n5s --needs feat-b > /dev/null 2>&1
check "$("${QGIT[@]}" show refs/regatta/queue:queue/repo--n5s.json | python3 -c 'import json, sys; print(json.load(sys.stdin)["args"])')" "['--needs', 'feat-b']" "the entry's args hold it"
printf 'laptop:feat-a,feat-b\nbuildbox:feat-b\n' > "$FEAT"
"${Q5[@]}" --branch claude/laptop/2026-10-29-n5t --needs feat-b,feat-a --arg=--needs --arg=feat-b,feat-a > "$T/out" 2>&1
check "$?" "0" "a carried --needs in another order than the entry's sorted needs is the same set: queued (S5's landing review)"
"${Q5[@]}" --branch claude/laptop/2026-10-29-n5u --needs feat-a --arg=--needs --arg=feat-b > "$T/out" 2>&1
check "$?:$(grep -c "needs differ" "$T/out")" "1:1" "  a carried --needs naming other features is still refused"
echo "  claimable stays one function: the claim, the listing and the poll ask it, and it asks eligibility"
check "$(sed -n '/^def claimable(/,/^def bad_args(/p' "$B/dispatch-queue" | grep -c 'eligibility(e, h)')" "1" "claimable calls eligibility once"
echo "S12: pins only where required — --prefer is the preferred host's first, any eligible host's after the grace or once it finds no room"
qreset
printf 'laptop:feat-a\nbuildbox:feat-b\n' > "$FEAT"
GR=$(python3 -c 'import importlib.machinery, sys; print(importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module().PREFER_GRACE)' "$QB")
check "$GR" "600" "the grace is one sweep (PREFER_GRACE = SWEEP)"
"${Q5[@]}" --branch claude/laptop/2026-10-31-p1 --prefer laptop > /dev/null 2>&1
check "$(qget repo--p1 state host prefer)" "queued  laptop" "an entry that prefers a host is unpinned: host empty, prefer named"
claim_as buildbox
check "$(qget repo--p1 state claimed_by)" "queued None" "  another host with room leaves it to the preferred one within the grace"
DISPATCH_HOST=buildbox python3 "$QB" list --all "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "not here: prefers laptop: left to it 10 min more, or until it finds no room" "  …and says why in the listing"
has "$T/out" "prefers laptop" "  the listing names the preference beside where a pin would be"
claim_as laptop
check "$(qget repo--p1 state claimed_by)" "claimed laptop" "the preferred host with room claims it first"
qreset
"${Q5[@]}" --branch claude/laptop/2026-10-31-p2 --prefer laptop > /dev/null 2>&1
DISPATCH_HOST=buildbox DISPATCH_QUEUE_NOW=$(( $(date +%s) + GR - 30 )) python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--p2 state claimed_by)" "queued None" "  just inside the grace: still the preferred host's"
DISPATCH_HOST=buildbox DISPATCH_QUEUE_NOW=$(( $(date +%s) + GR + 5 )) python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--p2 state claimed_by)" "claimed buildbox" "past the grace (the preferred host asleep or silent): another eligible host claims it"
qreset
echo "  the preferred host full: it lets go at once (prefer_off), and another host claims it with no grace"
"${Q5[@]}" --branch claude/laptop/2026-10-31-p3 --prefer laptop > /dev/null 2>&1
DISPATCH_HOST=laptop python3 "$QB" claim --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null 2>&1
check "$(qget repo--p3 state claimed_by)" "queued None" "the preferred host at its cap claims nothing…"
check "$([ "$(qget repo--p3 prefer_off)" != None ] && echo set)" "set" "  …and marks the entry prefer_off"
has "$QL" '"event": "prefer-released"' "  said in queue.jsonl"
DISPATCH_HOST=laptop python3 "$QB" list --all "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "prefers laptop (released: the run cap (0 of 0 busy on laptop; the run cap is 0: starts" "  the listing says it is anyone's now, and why"
P3OFF=$(qget repo--p3 prefer_off)
DISPATCH_HOST=laptop python3 "$QB" claim --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null 2>&1
check "$(qget repo--p3 prefer_off) $(grep -c '"event": "prefer-released"' "$QL")" "$P3OFF 1" "  once: the full host's next pass writes nothing again"
claim_as buildbox
check "$(qget repo--p3 state claimed_by)" "claimed buildbox" "another host claims it at once, well inside the grace"
qreset
echo "  memory as full as the cap: released too"
"${Q5[@]}" --branch claude/laptop/2026-10-31-p4 --prefer laptop > /dev/null 2>&1
HEADROOM_SAMPLE="3 15 200" DISPATCH_HOST=laptop python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--p4 state claimed_by)" "queued None" "the preferred host past its memory line claims nothing…"
claim_as buildbox
check "$(qget repo--p4 state claimed_by)" "claimed buildbox" "  …and another host claims it at once"
qreset
echo "  the enqueue's own claim on a full preferred host releases it as it puts it (what dispatch --on here does)"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-31-p5 --prefer laptop --claim --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > "$T/out" 2>&1
has "$T/out" '"claimed": []' "enqueue --prefer here --claim with no room: queued"
check "$([ "$(qget repo--p5 prefer_off)" != None ] && echo set)" "set" "  and released in the same call"
claim_as buildbox
check "$(qget repo--p5 state claimed_by)" "claimed buildbox" "  the peer's claim (its kick, its sweep) takes it at once"
qreset
echo "  a fire-time refusal by the preferred host releases it (prefer_off), and that host retries at its next claim"
"${Q5[@]}" --branch claude/laptop/2026-10-31-p6 --prefer laptop --refused "the run cap (a test)" > /dev/null 2>&1
check "$(qget repo--p6 refused_by)" "None" "a refused put from the preferred host: no hour's skip there (the S12 finish review)…"
check "$([ "$(qget repo--p6 prefer_off)" != None ] && echo set)" "set" "  …released instead"
claim_as buildbox
check "$(qget repo--p6 state claimed_by)" "claimed buildbox" "  and another host claims it at once"
qreset
echo "  the refused verb (a claimed run's fire-time no) on the preferred host: released, no hour's skip"
"${Q5[@]}" --branch claude/laptop/2026-10-31-p6b --prefer laptop > /dev/null 2>&1
claim_as laptop
check "$(qget repo--p6b state claimed_by)" "claimed laptop" "the preferred host claims its entry…"
DISPATCH_HOST=laptop python3 "$QB" refused fleet:repo--p6b --why "the run cap (a test)" "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--p6b state refused_by)" "queued " "  …refuses it at fire time: queued, no hour's skip there (the S12 finish review)…"
check "$([ "$(qget repo--p6b prefer_off)" != None ] && echo set)" "set" "  …released instead"
claim_as buildbox
check "$(qget repo--p6b state claimed_by)" "claimed buildbox" "  and another host claims it at once"
qreset
echo "  a preferred host the config would never let take it holds nothing"
"${Q5[@]}" --branch claude/laptop/2026-10-31-p7 --prefer laptop --needs feat-b > /dev/null 2>&1
claim_as buildbox
check "$(qget repo--p7 state claimed_by)" "claimed buildbox" "a need the preferred host lacks: the host that meets it claims at once"
qreset
echo "  a host's own feature, built in (host-store): its preference lapses at its cap, and the entry waits for that host"
"${Q5[@]}" --branch claude/laptop/2026-11-30-pst --prefer buildbox --needs buildbox-store > "$T/out" 2>&1
check "$?" "0" "buildbox-store, which no features line names: queued, buildbox meets it built in"
DISPATCH_HOST=buildbox python3 "$QB" claim --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null 2>&1
check "$(qget repo--pst state claimed_by)" "queued None" "the preferred host at its cap claims nothing…"
check "$([ "$(qget repo--pst prefer_off)" != None ] && echo set)" "set" "  …and lets its preference go, as for any entry"
DISPATCH_HOST=laptop DISPATCH_QUEUE_NOW=$(( $(date +%s) + GR + 5 )) python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--pst state claimed_by)" "queued None" "  yet the other host, with room and past the grace, never claims it: buildbox-store is buildbox's alone"
DISPATCH_HOST=laptop python3 "$QB" list --all "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "laptop lacks buildbox-store" "  …and says so in the listing"
claim_as buildbox
check "$(qget repo--pst state claimed_by)" "claimed buildbox" "  the host it names claims it once it has room"
qreset
"${Q5[@]}" --branch claude/laptop/2026-11-30-pst2 --needs ghost-store > "$T/out" 2>&1
check "$?" "3" "a store need of a host this copy names nowhere (no line, berth or clone host): refused at enqueue, never queued"
has "$T/out" "no host meets this run" "  saying so"
echo "  --pin keeps today's hard pin; a pin outranks a preference"
"${Q5[@]}" --branch claude/laptop/2026-10-31-p8 --pin laptop > /dev/null 2>&1
DISPATCH_HOST=buildbox DISPATCH_QUEUE_NOW=$(( $(date +%s) + 7200 )) python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--p8 state claimed_by)" "queued None" "a pinned entry: never claimed off its pin, two hours on"
DISPATCH_HOST=laptop python3 "$QB" claim --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null 2>&1
check "$(qget repo--p8 prefer_off)" "None" "  its full host releases nothing: a pin is no preference"
qreset
"${Q5[@]}" --branch claude/laptop/2026-10-31-p9 --pin laptop --prefer buildbox > /dev/null 2>&1
check "$(qget repo--p9 host prefer)" "laptop " "--pin with --prefer: the pin, and no preference"
qreset
"${Q5[@]}" --branch claude/laptop/2026-10-31-pa --prefer buildbox --arg=--account --arg=acct-x > /dev/null 2>&1
check "$(qget repo--pa host prefer account)" " buildbox acct-x" "a named login keeps its independent host preference"
qreset
echo "berth-first-claims: the default put (--prefer-berth) prefers the scope's first berth up with room, a peer before this host"
# buildbox is the scope's first berth, laptop (this host) the second; buildbox's row on refs/regatta/hosts says up or not
printf '{"repos": {"%s": {"hosts": ["laptop", "buildbox"]}}, "scopes": {"s": {"repos": ["%s"], "berths": ["buildbox", "laptop"]}}}\n' "$RK" "$RK" > "$T/repos-bf.json"
export CLAUDE_REPOS_JSON="$T/repos-bf.json"
brow() {   # HOST's row: AT, slots BUSY and CAP, headroom ROOM (true by default)
  printf '{"host": "%s", "at": %s, "load": {}, "mem": {}, "limits": {}, "headroom": {"room": %s}, "slots": {"busy": %s, "cap": %s}, "runs": []}\n' \
    "$1" "$2" "${5:-true}" "$3" "$4" > "$T/brow.json"
  DISPATCH_HOST=$1 python3 "$QB" hosts put --file "$T/brow.json" --refresh > /dev/null 2>&1; }
hreset() { "${QGIT[@]}" update-ref -d refs/regatta/hosts 2>/dev/null; qreset; }
BFQ=(python3 "$QB" enqueue --repo "$T/repo" --claim "${QC[@]}")
brow buildbox "$(date +%s)" 0 3
"${BFQ[@]}" --branch claude/laptop/2026-11-16-b1 --prefer-berth > "$T/out" 2>&1
check "$(qget repo--b1 state host prefer claimed_by)" "queued  buildbox None" "a peer first in the berths, up with room: the put prefers it, unpinned, and this host's own claim leaves it"
has "$T/out" '"berth_prefer": "buildbox"' "  the JSON line names the berth (dispatch's closing line reads it)"
has "$QL" '"event": "berth-preferred"' "  said in queue.jsonl"
DISPATCH_HOST=laptop python3 "$QB" list --all "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "prefers buildbox: left to it 10 min more, or until it finds no room" "  the listing here says why it waits"
claim_as buildbox
check "$(qget repo--b1 state claimed_by)" "claimed buildbox" "the preferred berth claims it (its kick's claim, its sweep)"
hreset; brow buildbox "$(date +%s)" 0 3
"${BFQ[@]}" --branch claude/laptop/2026-11-16-b2 --prefer-berth > /dev/null 2>&1
DISPATCH_HOST=laptop DISPATCH_QUEUE_NOW=$(( $(date +%s) + GR + 5 )) python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--b2 state claimed_by)" "claimed laptop" "the berth silent past the grace: this Mac claims it at its next pass"
hreset; brow buildbox "$(date +%s)" 0 3
"${BFQ[@]}" --branch claude/laptop/2026-11-16-b3 --prefer-berth > /dev/null 2>&1
DISPATCH_HOST=buildbox python3 "$QB" claim --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null 2>&1
check "$([ "$(qget repo--b3 prefer_off)" != None ] && echo released)" "released" "the berth full at its claim: it lets go (prefer_off)…"
claim_as laptop
check "$(qget repo--b3 state claimed_by)" "claimed laptop" "  …and this Mac claims it at once, well inside the grace"
hreset; brow buildbox "$(date +%s)" 3 3
"${BFQ[@]}" --branch claude/laptop/2026-11-16-b4 --prefer-berth > "$T/out" 2>&1
check "$(qget repo--b4 prefer claimed_by)" " laptop" "the berth's row says full (busy at its cap): no preference, this host claims it at once"
has "$T/out" '"berth_prefer": null' "  the JSON line names none"
hreset; brow buildbox "$(date +%s)" 0 3 false
"${BFQ[@]}" --branch claude/laptop/2026-11-16-b5 --prefer-berth > /dev/null 2>&1
check "$(qget repo--b5 prefer claimed_by)" " laptop" "the berth's row says no memory headroom: no preference"
hreset; brow buildbox "$(( $(date +%s) - 2 * GR - 60 ))" 0 3
"${BFQ[@]}" --branch claude/laptop/2026-11-16-b6 --prefer-berth > /dev/null 2>&1
check "$(qget repo--b6 prefer claimed_by)" " laptop" "the berth's row older than two sweeps (asleep, gone): no preference"
hreset
"${BFQ[@]}" --branch claude/laptop/2026-11-16-b7 --prefer-berth > /dev/null 2>&1
check "$(qget repo--b7 prefer claimed_by)" " laptop" "no row for the berth on the hosts ref: no preference"
hreset; brow buildbox "$(date +%s)" 0 3
"${BFQ[@]}" --branch claude/laptop/2026-11-16-b8 > /dev/null 2>&1
check "$(qget repo--b8 prefer claimed_by)" " laptop" "no --prefer-berth (a fired one-shot, autofinish's put): as before, this host claims its own put"
qreset
"${BFQ[@]}" --branch claude/laptop/2026-11-16-b9 --prefer-berth --needs feat-a > /dev/null 2>&1
check "$(qget repo--b9 prefer claimed_by)" " laptop" "a need the first berth lacks: it is passed over, and this host, next in order, claims"
qreset
printf 'laptop:feat-a\nbuildbox:feat-b\nbuildbox-arm:feat-c\n' > "$FEAT"
printf '{"repos": {"%s": {"hosts": ["laptop", "buildbox", "buildbox-arm"]}}, "scopes": {"s": {"repos": ["%s"], "berths": ["buildbox", "laptop", "buildbox-arm"]}}}\n' "$RK" "$RK" > "$T/repos-bf.json"
brow buildbox-arm "$(date +%s)" 0 3
"${BFQ[@]}" --branch claude/laptop/2026-11-16-bi --prefer-berth --needs feat-c > /dev/null 2>&1
check "$(qget repo--bi prefer)" "" "a put this host could never claim (a need only a lower berth meets): no preference, its kicked peers claim as before"
has "$QL" 'this host may not take it' "  said in queue.jsonl"
printf 'laptop:feat-a\nbuildbox:feat-b\n' > "$FEAT"
printf '{"repos": {"%s": {"hosts": ["laptop", "buildbox"]}}, "scopes": {"s": {"repos": ["%s"], "berths": ["buildbox", "laptop"]}}}\n' "$RK" "$RK" > "$T/repos-bf.json"
qreset
"${BFQ[@]}" --branch claude/laptop/2026-11-16-bj --prefer-berth --arg=--account --arg=acct-x > /dev/null 2>&1
check "$(qget repo--bj prefer)" "" "a named login: no preference (no row says the berth holds it)"
"${BFQ[@]}" --branch claude/laptop/2026-11-16-bk --prefer-berth --arg=--mode --arg=dnd > /dev/null 2>&1
check "$(qget repo--bk prefer)" "" "a dnd mode: no preference (no row says the berth is armed)"
qreset
"${Q5[@]}" --branch claude/laptop/2026-11-16-bl --prefer-berth > /dev/null 2>&1
BL0=$(qget repo--bl put_at)
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 60 )) "${BFQ[@]}" --branch claude/laptop/2026-11-16-bl --prefer-berth > /dev/null 2>&1
check "$(qget repo--bl prefer prefer_berth claimed_by)" "buildbox True None" "a re-put within the grace keeps the berth's preference: this host's claim still leaves it"
check "$(qget repo--bl put_at)" "$BL0" "  its grace still counted from the first put"
qreset
"${Q5[@]}" --branch claude/laptop/2026-11-16-bm --prefer-berth > /dev/null 2>&1
DISPATCH_QUEUE_NOW=$(( $(date +%s) + GR + 5 )) "${BFQ[@]}" --branch claude/laptop/2026-11-16-bm --prefer-berth > "$T/out" 2>&1
check "$(qget repo--bm claimed_by)" "laptop" "a re-put past the grace keeps no preference: this host claims it"
has "$T/out" '"berth_prefer": null' "  and its JSON line names no berth"
qreset
"${Q5[@]}" --branch claude/laptop/2026-11-16-bn --prefer-berth > /dev/null 2>&1
"${BFQ[@]}" --branch claude/laptop/2026-11-16-bn --prefer-berth --after claude/laptop/2026-11-16-bz > /dev/null 2>&1
check "$(qget repo--bn prefer)" "" "a re-put with --after drops the kept preference, as a fresh put gives none"
qreset
"${Q5[@]}" --branch claude/laptop/2026-11-16-bo --prefer-berth > /dev/null 2>&1
git -C "$T/repo" worktree add -q -b claude/laptop/2026-11-16-bo "$T/wt-bo" 2>/dev/null
echo dirty >> "$T/wt-bo/f"
"${BFQ[@]}" --branch claude/laptop/2026-11-16-bo --prefer-berth > /dev/null 2>&1
check "$(qget repo--bo prefer claimed_by)" " laptop" "a re-put once this host's worktree holds work origin lacks: the kept preference is dropped, this host runs it"
git -C "$T/repo" worktree remove --force "$T/wt-bo"; git -C "$T/repo" branch -q -D claude/laptop/2026-11-16-bo
check "$(grep -c 'not prefer and fin is None and open_fleet(store)' "$QB")" "1" "the berth preference is the open fleet's: a confidential scope's store gives none"
qreset
"${BFQ[@]}" --branch claude/laptop/2026-11-16-ba --prefer-berth --prefer laptop > /dev/null 2>&1
check "$(qget repo--ba prefer claimed_by)" "laptop laptop" "a typed preference outranks the berths' (dispatch passes neither with it)"
qreset
"${BFQ[@]}" --branch claude/laptop/2026-11-16-bb --prefer-berth --pin laptop --why "a test" > /dev/null 2>&1
check "$(qget repo--bb host prefer)" "laptop " "a pin outranks the berths' preference"
qreset
"${Q5[@]}" --branch claude/laptop/2026-11-16-bc --pin laptop --why "a test" > /dev/null 2>&1
"${BFQ[@]}" --branch claude/laptop/2026-11-16-bc --prefer-berth > /dev/null 2>&1
check "$(qget repo--bc prefer)" "" "an entry of the branch queued already: the put adds no berth preference over it (the merge's rules stand)"
qreset
printf '{"repos": {"%s": {"hosts": ["laptop", "buildbox"]}}, "scopes": {"s": {"repos": ["%s"], "berths": ["laptop", "buildbox"]}}}\n' "$RK" "$RK" > "$T/repos-bf.json"
"${BFQ[@]}" --branch claude/laptop/2026-11-16-bd --prefer-berth > /dev/null 2>&1
check "$(qget repo--bd prefer claimed_by)" " laptop" "this host first in the berths: no preference, its own claim takes it"
qreset; rm -f "$(cfg_own wharf-runs/dispatch-host)"   # the fixture's buildbox, put back below
printf '{"repos": {"%s": {"hosts": ["laptop", "buildbox"]}}}\n' "$RK" > "$T/repos-bf.json"
"${BFQ[@]}" --branch claude/laptop/2026-11-16-be --prefer-berth > /dev/null 2>&1
check "$(qget repo--be prefer claimed_by)" " laptop" "a scope with no berths and no dispatch host: no order to keep, no preference"
echo buildbox > "$(cfg_own wharf-runs/dispatch-host)"
qreset
"${BFQ[@]}" --branch claude/laptop/2026-11-16-bw --prefer-berth > /dev/null 2>&1
check "$(qget repo--bw prefer claimed_by)" "buildbox None" "no berths, an unordered fleet: the dispatch host leads it, as berth's fleet_hosts sorts it (scope-hosts-readers)"
echo laptop > "$(cfg_own wharf-runs/dispatch-host)"
qreset
"${BFQ[@]}" --branch claude/laptop/2026-11-16-bx --prefer-berth > /dev/null 2>&1
check "$(qget repo--bx prefer claimed_by)" " laptop" "  this host the dispatch host: no preference, its own claim takes it"
echo buildbox > "$(cfg_own wharf-runs/dispatch-host)"   # the fixture's
qreset
printf '{"repos": {"%s": {"hosts": ["laptop", "buildbox"]}}, "scopes": {"s": {"repos": ["%s"], "berths": ["buildbox", "laptop"]}}}\n' "$RK" "$RK" > "$T/repos-bf.json"
git -C "$T/repo" worktree add -q -b claude/laptop/2026-11-16-bf "$T/wt-bf" 2>/dev/null
echo dirty >> "$T/wt-bf/f"
"${BFQ[@]}" --branch claude/laptop/2026-11-16-bf --prefer-berth > /dev/null 2>&1
check "$(qget repo--bf prefer claimed_by)" " laptop" "uncommitted work in this host's worktree of the branch (held_here): no preference, this host runs it"
has "$QL" '"why": "held here: uncommitted work in its worktree here' "  said in queue.jsonl (an origin that did not answer marks it unread)"
git -C "$T/repo" worktree remove --force "$T/wt-bf"; git -C "$T/repo" branch -q -D claude/laptop/2026-11-16-bf
qreset; brow buildbox "$(date +%s)" 0 3
echo "buildbox:writes" > "$(cfg_own wharf-runs/queue-mode)"
"${BFQ[@]}" --branch claude/laptop/2026-11-16-bg --prefer-berth > /dev/null 2>&1
check "$(qget repo--bg prefer claimed_by)" " laptop" "a berth this host's queue-mode calls writes-only (it never claims, so never releases): no preference"
has "$QL" 'buildbox: writes only' "  queue.jsonl's berth-not-preferred says why"
rm -f "$(cfg_own wharf-runs/queue-mode)"
qreset
"${BFQ[@]}" --branch claude/laptop/2026-11-16-bh --prefer-berth --after claude/laptop/2026-11-16-bz > /dev/null 2>&1
check "$(qget repo--bh prefer)" "" "--after: no preference (its grace counts from the put, and would lapse before the predecessor lands)"
brow buildbox "$(date +%s)" 0 3   # its put fetches the hosts ref into this host's clone: the cached copy the case reads
cat > "$T/bfdown.py" <<'PY'
import importlib.machinery, os
q = importlib.machinery.SourceFileLoader("dq", os.environ["QB"]).load_module()
url = q.home()
def down(self, timeout=30):
    q._DOWN[self.url] = (0, "a test")
    raise q.Unreachable("a test")
q.Hosts.fetch = down
pick, why = q.berth_preference({"repo": q.repo_word(os.environ["REPO"]), "host": "", "needs": []}, "laptop")
print(pick, url in q._DOWN)
PY
check "$(QB="$QB" REPO="$T/repo" DISPATCH_HOST=laptop python3 "$T/bfdown.py" 2>/dev/null)" "buildbox False" \
  "the hosts ref's fetch failing: the cached rows judge, and the queue's home is not marked down for the put that follows"
cat > "$T/bfdown2.py" <<'PY'
import importlib.machinery, os
q = importlib.machinery.SourceFileLoader("dq", os.environ["QB"]).load_module()
url = q.home()
q._DOWN[url] = (0, "an expired stamp")
def down(self, timeout=30):
    q._DOWN[self.url] = (99, "a test")
    raise q.Unreachable("a test")
q.Hosts.fetch = down
pick, why = q.berth_preference({"repo": q.repo_word(os.environ["REPO"]), "host": "", "needs": []}, "laptop")
print(pick, q._DOWN.get(url))
PY
check "$(QB="$QB" REPO="$T/repo" DISPATCH_HOST=laptop python3 "$T/bfdown2.py" 2>/dev/null)" "buildbox (0, 'an expired stamp')" \
  "  an expired stamp the home already held: left as it was, never refreshed by the hosts ref's failure (the landing review's S3)"
echo "  the landing review's S3s: a re-put judged again, the berth's slots counted with the puts that prefer it, a release kept"
hreset; brow buildbox "$(date +%s)" 0 3
"${Q5[@]}" --branch claude/laptop/2026-11-16-bq --prefer-berth > /dev/null 2>&1
check "$(qget repo--bq prefer)" "buildbox" "a first put prefers the berth…"
brow buildbox "$(date +%s)" 3 3
"${BFQ[@]}" --branch claude/laptop/2026-11-16-bq --prefer-berth > /dev/null 2>&1
check "$(qget repo--bq prefer claimed_by)" " laptop" "  …its re-put within the grace judges the berth again: full now, so this host claims it"
hreset; brow buildbox "$(date +%s)" 0 1
"${Q5[@]}" --branch claude/laptop/2026-11-16-br --prefer-berth > /dev/null 2>&1
"${BFQ[@]}" --branch claude/laptop/2026-11-16-bs --prefer-berth > "$T/out" 2>&1
check "$(qget repo--br prefer) / $(qget repo--bs prefer claimed_by)" "buildbox /  laptop" \
  "a berth with one free slot and one put preferring it already: the next put prefers it no more, this host claims it"
has "$QL" '1 preferred to it' "  queue.jsonl says why"
cat > "$T/bfmerge.py" <<'PY'
import importlib.machinery, os
q = importlib.machinery.SourceFileLoader("dq", os.environ["QB"]).load_module()
cur = {"id": "a1", "key": "repo--bt", "repo": "repo", "branch": "claude/laptop/2026-11-16-bt", "state": "queued",
       "queued_at": 1, "put_at": 1, "prefer": "buildbox", "prefer_berth": True, "prefer_off": 5, "prefer_why": "no room"}
out = []
for berth in (True, False):
    new = {"id": "a2", "key": "repo--bt", "repo": "repo", "branch": cur["branch"], "state": "queued", "queued_at": 2,
           "put_at": 1, "prefer": "buildbox"}
    if berth:
        new["prefer_berth"] = True
    ents = {"repo--bt": dict(cur)}
    q.apply_op(ents, {"op": "put", "key": "repo--bt", "entry": new})
    out.append(str(ents["repo--bt"].get("prefer_off")))
print(" ".join(out))
PY
check "$(QB="$QB" python3 "$T/bfmerge.py" 2>&1)" "5 None" \
  "a berth's release landing after a re-put's view stands through the queued merge; a typed --on's re-put starts afresh"
cat > "$T/bfoutbox.py" <<'PY'
import importlib.machinery, json, os
q = importlib.machinery.SourceFileLoader("dq", os.environ["QB"]).load_module()
e = {"id": "o1", "key": "repo--bu", "event_at": 500, "put_at": 100, "prefer": "buildbox", "prefer_berth": True}
q.outbox_add({"op": "put", "key": "repo--bu", "entry": dict(e)})
q.unberth_outbox_put("repo--bu", e)
o = [x for x in q.outbox_ops() if x.get("key") == "repo--bu"][0]["entry"]
print(repr(o.get("prefer")), o.get("prefer_berth"), o.get("put_at"), repr(e.get("prefer")), e.get("prefer_berth"), e.get("put_at"))
for p in q.outbox_files():
    if json.loads(p.read_text()).get("key") == "repo--bu":
        p.unlink()
PY
check "$(QB="$QB" DISPATCH_HOST=laptop python3 "$T/bfoutbox.py" 2>&1)" "'' None 500 '' None 500" \
  "a berth put that went to the outbox: its copy there and the entry lose the preference and take the put's own time"
check "$(grep -c 'if berth_pick and store.offline:' "$QB")" "1" "  enqueue strips it whenever the put went to the outbox"
echo "  D1-B: the Mac that put an entry left to a berth hears the berth's release within the poll's 60 s, though a kick road reaches it"
hreset; brow buildbox "$(date +%s)" 0 3
printf 'laptop:sheep\nbuildbox:none\n' > "$(cfg_own wharf-runs/kick-roads)"
DISPATCH_KICK_SYNC=1 "${BFQ[@]}" --branch claude/laptop/2026-11-16-bv --prefer-berth > /dev/null 2>&1
check "$(qget repo--bv prefer claimed_by)" "buildbox None" "the put prefers the berth, and this Mac's own claim leaves it…"
check "$([ -f "$PO" ] && echo yes || echo no) $(pkey "$PO" StartInterval 2>/dev/null)" "yes 60" "  …and its pending poll is loaded, every 60 s, though a kick road reaches it"
# the berth's own calls under a prefix of its own: one HOME holds both hosts' jobs, and the berth's poll_tend would
# otherwise boot out the Mac's poll, so the bootout below could pass whatever the Mac's pass did (the build review)
BQC=(--launchctl "$T/launchctl" --prefix org.example.berth --jobbin "$B/dispatch")
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 60 )) python3 "$QB" poll "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--bv state) $([ -f "$PO" ] && echo yes || echo no)" "queued yes" "  a poll pass inside the grace leaves it to the berth and keeps the poll"
rm -f "$(cfg_own wharf-runs/kick-roads)"   # the berth, a node: no kick-roads, so its release kicks nobody
DISPATCH_HOST=buildbox python3 "$QB" claim --cap 0 "${BQC[@]}" > /dev/null 2>&1
check "$([ "$(qget repo--bv prefer_off)" != None ] && echo released) $(qget repo--bv claimed_by)" "released None" "  the berth's claim finds no room: released, and no kick reaches the Mac"
printf 'laptop:sheep\nbuildbox:none\n' > "$(cfg_own wharf-runs/kick-roads)"
check "$([ -f "$PO" ] && echo yes || echo no)" "yes" "  the Mac's poll still loaded"
python3 "$QB" poll "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--bv state claimed_by)" "claimed laptop" "  the Mac's poll's next pass claims it: within 60 s of the release, not at its sweep"
check "$([ -f "$PO" ] && echo yes || echo no)" "no" "  nothing left that a peer holds for it: the poll booted out (the kick claims as before)"
hreset; brow buildbox "$(date +%s)" 0 3
DISPATCH_KICK_SYNC=1 "${BFQ[@]}" --branch claude/laptop/2026-11-16-by --prefer-berth > /dev/null 2>&1
rm -f "$(cfg_own wharf-runs/kick-roads)"
DISPATCH_HOST=buildbox python3 "$QB" claim --cap 3 "${BQC[@]}" > /dev/null 2>&1
printf 'laptop:sheep\nbuildbox:none\n' > "$(cfg_own wharf-runs/kick-roads)"
check "$(qget repo--by state claimed_by)" "claimed buildbox" "the berth claims the Mac's put…"
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 60 )) python3 "$QB" poll "${QC[@]}" > /dev/null 2>&1
check "$([ -f "$PO" ] && echo yes || echo no)" "yes" "  …and the Mac's poll stays loaded while that claim has not started its run"
rm -f "$(cfg_own wharf-runs/kick-roads)"
DISPATCH_HOST=buildbox python3 "$QB" refused fleet:repo--by --why "a login past its limits (a test)" --cap 3 "${BQC[@]}" > /dev/null 2>&1
printf 'laptop:sheep\nbuildbox:none\n' > "$(cfg_own wharf-runs/kick-roads)"
check "$(qget repo--by state) $([ "$(qget repo--by prefer_off)" != None ] && echo released)" "queued released" "  the berth's job refuses it at fire time: handed back, no kick"
python3 "$QB" poll "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--by state claimed_by)" "claimed laptop" "  the Mac's next poll pass claims it, not its sweep"
hreset; brow buildbox "$(date +%s)" 0 3
DISPATCH_KICK_SYNC=1 "${BFQ[@]}" --branch claude/laptop/2026-11-16-bw --prefer-berth > /dev/null 2>&1
check "$([ -f "$PO" ] && echo yes || echo no)" "yes" "a berth that stays silent: the poll stays loaded through the grace…"
DISPATCH_QUEUE_NOW=$(( $(date +%s) + GR + 5 )) python3 "$QB" poll "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--bw state claimed_by) $([ -f "$PO" ] && echo yes || echo no)" "claimed laptop no" "  …and its first pass past the grace claims it, then boots out"
hreset; brow buildbox "$(date +%s)" 0 3
rm -f "$(cfg_own wharf-runs/kick-roads)"   # no detached kick from the put: the laptop is reached for its own claim below
DISPATCH_HOST=buildbox "${Q5[@]}" --branch claude/laptop/2026-11-16-bx --prefer buildbox > /dev/null 2>&1
printf 'laptop:sheep\nbuildbox:none\n' > "$(cfg_own wharf-runs/kick-roads)"
mkdir -p "$HL/Caches/run-seed/queue"
echo "{\"until\": $(( $(date +%s) + 600 ))}" > "$HL/Caches/run-seed/queue/prefer-watch.json"
python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1
check "$([ -f "$PO" ] && echo yes || echo no)" "no" "an entry another host put that prefers a peer: no poll here, the marker alone loads nothing"
rm -f "$(cfg_own wharf-runs/kick-roads)"
echo "  the review's round 1: a put this Mac could not claim now keeps the kick road; a switched-off berth and a berth's fresh claims pass"
hreset; brow buildbox "$(date +%s)" 0 3
"${BFQ[@]}" --branch claude/laptop/2026-11-16-bz --prefer-berth --cap 0 > /dev/null 2>&1
check "$(qget repo--bz state prefer claimed_by)" "queued  None" "a full Mac (no room under its cap): no preference, so the peers it kicks claim at once, as before"
has "$QL" "could not claim it now (no room: 0 of 0 busy; the run cap is 0: starts are paused here)" "  said in queue.jsonl"
hreset; brow buildbox "$(date +%s)" 0 3
DISPATCH_HOST=buildbox python3 "$QB" switch off buildbox --lane builds "${QC[@]}" > /dev/null 2>&1
"${BFQ[@]}" --branch claude/laptop/2026-11-16-ca --prefer-berth > /dev/null 2>&1
check "$(qget repo--ca prefer claimed_by)" " laptop" "a berth whose builds lane is switched off: passed over, and this Mac claims its own put"
has "$QL" "its builds lane is switched off" "  said in queue.jsonl"
hreset; brow buildbox "$(( $(date +%s) - 5 ))" 0 2
"${BFQ[@]}" --branch claude/laptop/2026-11-16-cb --prefer-berth > /dev/null 2>&1
"${BFQ[@]}" --branch claude/laptop/2026-11-16-cc --prefer-berth > /dev/null 2>&1
check "$(qget repo--cb prefer) $(qget repo--cc prefer)" "buildbox buildbox" "two puts fill a berth of two free slots…"
claim_as buildbox
check "$(qget repo--cb claimed_by) $(qget repo--cc claimed_by)" "buildbox buildbox" "  …which claims both before its next sample"
"${BFQ[@]}" --branch claude/laptop/2026-11-16-cd --prefer-berth > /dev/null 2>&1
check "$(qget repo--cd prefer claimed_by)" " laptop" "  a third put counts those claims against its row's slots: full, so this Mac claims it"
echo "  the review's round 2: the claim's own floor and memory keep the kick road; a berth that refused it is passed over"
hreset; brow buildbox "$(date +%s)" 0 3
printf 'laptop:high\n' > "$(cfg_own wharf-runs/claim-floor)"
"${BFQ[@]}" --branch claude/laptop/2026-11-16-ce --prefer-berth > /dev/null 2>&1
check "$(qget repo--ce prefer claimed_by)" " None" "a Mac whose claim floor refuses a normal put: no preference, so its kicked peers claim it, as before"
rm -f "$(cfg_own wharf-runs/claim-floor)"
hreset; brow buildbox "$(date +%s)" 0 3
HEADROOM_SAMPLE="3 15 200" "${BFQ[@]}" --branch claude/laptop/2026-11-16-cf --prefer-berth > /dev/null 2>&1
check "$(qget repo--cf prefer claimed_by)" " None" "a Mac short of memory: no preference either"
printf 'laptop:feat-a\nbuildbox:feat-b\nstudio:feat-s\n' > "$FEAT"
printf '{"repos": {"%s": {"hosts": ["laptop", "buildbox", "studio"]}}, "scopes": {"s": {"repos": ["%s"], "berths": ["buildbox", "studio", "laptop"]}}}\n' "$RK" "$RK" > "$T/repos-bf.json"
hreset; brow buildbox "$(date +%s)" 0 3; brow studio "$(date +%s)" 0 3
"${Q5[@]}" --branch claude/laptop/2026-11-16-cg --prefer-berth > /dev/null 2>&1
DISPATCH_HOST=buildbox python3 "$QB" claim --cap 3 "${BQC[@]}" > /dev/null 2>&1
DISPATCH_HOST=buildbox python3 "$QB" refused fleet:repo--cg --why "a login past its limits (a test)" --skip-hour --cap 3 "${BQC[@]}" > /dev/null 2>&1
check "$(qget repo--cg state prefer)" "queued buildbox" "a berth claims the put, then refuses it with its hour's skip…"
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 30 )) "${Q5[@]}" --branch claude/laptop/2026-11-16-cg --prefer-berth > "$T/out" 2>&1
check "$(qget repo--cg prefer)" "studio" "  …a re-put within the grace passes it over for the next berth up"
has "$T/out" '"berth_prefer": "studio"' "  the JSON line names that berth"
printf 'laptop:feat-a\nbuildbox:feat-b\n' > "$FEAT"
printf '{"repos": {"%s": {"hosts": ["laptop", "buildbox"]}}, "scopes": {"s": {"repos": ["%s"], "berths": ["buildbox", "laptop"]}}}\n' "$RK" "$RK" > "$T/repos-bf.json"
echo "  dispatch passes --prefer-berth on its default put alone"
check "$(grep -c '\[ "\$qauto" = 1 \] && \[ -z "\$pin\$pref" \] && pflags+=(--prefer-berth)' "$B/dispatch")" "1" "queue_dispatch: under qauto, with no pin and no preference"
check "$(grep -v '^[[:space:]]*#' "$B/dispatch" | grep -c -- '--prefer-berth')" "1" "  and nowhere else (a fired one-shot's put, --on, --pin, an unattended --next keep their own; an attended --next with an inherited login gives none: enqueue's login rule)"
unset CLAUDE_REPOS_JSON; hreset
echo "  independent login and host pins (2026-11-11)"
cat > "$T/account-login" <<'PY'
#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
state = os.environ.get("LOGIN_STATE", "ready")
marker = Path(__file__).with_suffix(".recovered")
if sys.argv[1:] == ["logged-out", "--label", "acct-x", "--probe", "--json"]:
    if state == "recovered":
        marker.touch()
    print("[]")
    sys.exit()
assert sys.argv[1:] == ["limits", "acct-x", "--json", "--cached"]
row = {"label": "acct-x", "provider": "claude", "enabled": True, "here": True,
       "login_off": None, "logged_out": False}
if state == "unsigned":
    row["login_off"] = "not signed in"
if state == "logged-out":
    row["logged_out"] = True
if state == "recovered":
    row["logged_out"] = not marker.exists()
if state == "duplicate":
    row["same_as"] = "acct-main"
if state == "absent":
    row["here"] = False
print(json.dumps([] if state == "missing" else [row]))
PY
chmod +x "$T/account-login"
export DISPATCH_ACCOUNT="$T/account-login"
for state in absent unsigned logged-out missing duplicate; do
  "${Q5[@]}" --branch claude/laptop/2026-11-11-login --arg=--account --arg=acct-x > /dev/null 2>&1
  check "$(qget repo--login args | grep -c -- --login-pin)" "1" "the stored named-login entry carries the older-reader rejection flag"
  LOGIN_STATE=$state claim_as laptop
  check "$(qget repo--login state host account attempts host_fails)" "queued  acct-x 0 None" \
    "login $state here: skipped before claiming, no attempt or host failure"
  claim_as buildbox
  check "$(qget repo--login state claimed_by account)" "claimed buildbox acct-x" "  another signed-in host claims the same login"
  check "$(pkey "$(qplists | head -1)" ProgramArguments | grep -c -- '--account acct-x')" "1" "  its job runs the exact named login"
  qreset
done
"${Q5[@]}" --branch claude/laptop/2026-11-11-login --arg=--account --arg=acct-x > /dev/null 2>&1
LOGIN_STATE=recovered claim_as laptop
check "$(qget repo--login state claimed_by)" "claimed laptop" "a stale logout marker is recovered by local auth, then the cached named row is read again"
qreset
"${Q5[@]}" --branch claude/laptop/2026-11-11-bad-login --arg=--account --arg=acct-x > /dev/null 2>&1
"${Q5[@]}" --branch claude/laptop/2026-11-11-good-login > /dev/null 2>&1
python3 - "$QB" "$T/queue.git" <<'PY'
import importlib.machinery, sys
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
# A legacy entry has no account field; its carried value is untrusted queue data.
q.Fleet(sys.argv[2]).do([{"op": "set", "key": "repo--bad-login", "fields": {
    "account": None, "args": ["--account", {"label": "acct-x"}]}}], "malformed legacy fixture")
PY
claim_as laptop
check "$?:$(qget repo--bad-login state):$(qget repo--good-login state claimed_by)" "0:queued:claimed laptop" \
  "a malformed legacy account is skipped and the same claim pass reaches the next healthy entry"
qreset
"${Q5[@]}" --branch claude/laptop/2026-11-11-note-login --arg=--account --arg=acct-x --arg=--note --arg=--login-pin > /dev/null 2>&1
check "$(qget repo--note-login args)" "['--account', 'acct-x', '--note', '--login-pin', '--login-pin']" \
  "a note equal to the compatibility marker keeps its value and receives a separate flag"
claim_as laptop
check "$(qget repo--note-login state claimed_by)" "claimed laptop" "the current reader accepts the note and its separate marker"
qreset
"${Q5[@]}" --branch claude/laptop/2026-11-11-login --pin laptop --arg=--account --arg=acct-x > /dev/null 2>&1
claim_as buildbox
LOGIN_STATE=unsigned claim_as laptop
check "$(qget repo--login state host account)" "queued laptop acct-x" "a host pin and login pin must both be met"
claim_as laptop
check "$(qget repo--login state claimed_by)" "claimed laptop" "  the pinned host with the login can claim it"
qreset
"${Q5[@]}" --branch claude/laptop/2026-11-11-login --prefer laptop --arg=--account --arg=acct-x > /dev/null 2>&1
LOGIN_STATE=missing claim_as laptop
claim_as buildbox
check "$(qget repo--login state host prefer claimed_by account)" "claimed  laptop buildbox acct-x" \
  "a preferred host missing the login releases the preference; another signed-in host claims it"
qreset
# built-park-landing's fix round (item G): a put that forces its login (--account L --force) records whether its caller was
# attended, and the claim tells the fired dispatch (DISPATCH_FORCE_ATTENDED, never an entry's env), so only an attended
# put's pin carries to the landing
for who in attended unattended; do
  "${Q5[@]}" --branch claude/laptop/2026-11-11-login --"$who" --arg=--account --arg=acct-x --arg=--login-pin --arg=--force \
    > /dev/null 2>&1
  want=True; [ "$who" = attended ] || want=None
  check "$(qget repo--login force_attended)" "$want" "a forced put by an $who caller: force_attended $want"
  claim_as laptop
  wantenv=1; [ "$who" = attended ] || wantenv=None
  check "$(pkey "$(qplists | head -1)" EnvironmentVariables DISPATCH_FORCE_ATTENDED)" "$wantenv" \
    "  its claimed job carries DISPATCH_FORCE_ATTENDED=$wantenv (the claim's word: no entry's env may carry it, ENV_OK)"
  qreset
done
"${Q5[@]}" --branch claude/laptop/2026-11-11-login --attended --arg=--account --arg=acct-x --arg=--login-pin > /dev/null 2>&1
check "$(qget repo--login force_attended)" "None" "an attended put naming a login without --force: no force_attended"
qreset
echo "  a known cooldown ends the skip at its deadline"
CD_AT=$(python3 -c 'import time; print(int(time.time()) // 60 * 60)')
CD_END=$(( CD_AT + 1020 ))
CD_DUE=$(( CD_END + 60 ))   # the printed minute is a floor of the real end: the retry is the minute after
CD_WHY=$(python3 -c 'import datetime, sys; print("acct-x: cooling down until " + datetime.datetime.fromtimestamp(int(sys.argv[1])).strftime("%a %H:%M"))' "$CD_END")
DISPATCH_QUEUE_NOW=$CD_AT "${Q5[@]}" --branch claude/laptop/2026-11-11-login --arg=--account --arg=acct-x > /dev/null 2>&1
DISPATCH_QUEUE_NOW=$CD_AT claim_as laptop
DISPATCH_QUEUE_NOW=$CD_AT python3 "$QB" refused fleet:repo--login --why "$CD_WHY" --refused-at "$CD_AT" --skip-hour "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--login refused_until)" "laptop" "a claimed refusal stores its cooldown deadline"
DISPATCH_QUEUE_NOW=$(( CD_DUE - 1 )) claim_as laptop
check "$(qget repo--login state)" "queued" "  one second before the end it is skipped"
DISPATCH_QUEUE_NOW=$CD_DUE claim_as laptop
check "$(qget repo--login state claimed_by)" "claimed laptop" "  at the end it can be claimed, before an hour passed"
qreset
DISPATCH_QUEUE_NOW=$CD_AT "${Q5[@]}" --branch claude/laptop/2026-11-11-login --pin laptop --arg=--account --arg=acct-x --refused "$CD_WHY" --refused-at "$CD_AT" --skip-hour > /dev/null 2>&1
DISPATCH_QUEUE_NOW=$(( CD_DUE - 1 )) claim_as laptop
check "$(qget repo--login state)" "queued" "a one-shot refusal on a pinned host also waits for its known cooldown"
DISPATCH_QUEUE_NOW=$CD_DUE claim_as laptop
check "$(qget repo--login state claimed_by)" "claimed laptop" "  then retries at that end"
qreset
DISPATCH_QUEUE_NOW=$(( CD_END + 60 )) "${Q5[@]}" --branch claude/laptop/2026-11-11-login --pin laptop --arg=--account --arg=acct-x --refused "$CD_WHY" --refused-at "$CD_AT" --skip-hour > /dev/null 2>&1
DISPATCH_QUEUE_NOW=$(( CD_END + 60 )) claim_as laptop
check "$(qget repo--login state claimed_by)" "claimed laptop" "a delayed one-shot refusal already past its sampled cooldown end is claimable immediately"
DISPATCH_QUEUE_NOW=$(( CD_END + 61 )) python3 "$QB" refused fleet:repo--login --why "$CD_WHY" --refused-at "$CD_AT" --skip-hour "${QC[@]}" > /dev/null 2>&1
DISPATCH_QUEUE_NOW=$(( CD_END + 61 )) claim_as laptop
check "$(qget repo--login state claimed_by)" "claimed laptop" "a claimed refusal processed after expiration also stays expired"
qreset
unset DISPATCH_ACCOUNT
echo "  queue-root-cause S4: the claim asks for login room first (the cached pick), and says a capacity cause once"
cat > "$T/account-room" <<'PY'
#!/usr/bin/env python3
import json, os, sys
with open(os.environ["ROOM_CALLS"], "a") as f:
    f.write(" ".join(sys.argv[1:3]) + "\n")
if os.environ.get("ROOM_STATE") == "full" and not ("--cached" not in sys.argv and os.environ.get("ROOM_LIVE")):
    print(json.dumps({"account": None, "skipped": [["acct-a", "week 91% \u2265 75% (build ceiling); resets Mon 11:00"],
                                                   ["acct-b", "cooling down until Sun 09:30"]]}))
    sys.exit(3)
print(json.dumps({"account": "acct-a", "env": {}, "reason": "room", "skipped": []}))
PY
chmod +x "$T/account-room"
export DISPATCH_ACCOUNT="$T/account-room" ROOM_CALLS="$T/room.calls"
"${Q5[@]}" --branch claude/laptop/2026-12-22-room > /dev/null 2>&1
ROOM_STATE=full DISPATCH_HOST=laptop python3 "$QB" claim "${QC[@]}" > /dev/null 2> "$T/err"
check "$(qget repo--room state claimed_by attempts)" "queued None 0" "no login here has room: no claim, no attempt"
check "$(grep -c '"event": "capacity-wait"' "$QL")" "1" "  its cause said once in queue.jsonl…"
has "$T/err" "no login here has room for a build now (acct-a: week 91%" "  …and once on the claim's stderr"
has "$T/err" "1 queued entry waits unclaimed" "  naming the entries it holds"
ROOM_STATE=full claim_as laptop
check "$(grep -c '"event": "capacity-wait"' "$QL")" "1" "  a second pass that day says nothing more"
check "$(grep -c -E '"event": "(claimed|refused|start-failed)"' "$QL")" "0" "  and neither pass took or handed back a claim"
check "$(grep -c '^pick --cached' "$T/room.calls")" "2" "  each pass read the cached pick once"
ROOM_STATE=full DISPATCH_HOST=laptop python3 "$QB" claim --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null 2>&1
check "$(grep -c '^pick --cached' "$T/room.calls")" "2" "  a full host asks nothing: its count stops the pass"
RT=$(date +%s); for n in 1 2 3 4 5; do ROOM_STATE=full DISPATCH_QUEUE_NOW=$(( RT + n * 3700 )) claim_as laptop; done
check "$(grep -c '^pick --json' "$T/room.calls")" "6" "  at the cause's first hold, then once an hour, the claim reads its logins live, itself"
check "$(qget repo--room state claimed_by attempts)" "queued None 0" "  and five such hours spend no attempt (the fourth was carded)"
check "$(grep -c -E '"event": "(claimed|refused|start-failed)"' "$QL")" "0" "  nor take or hand back a claim"
check "$(DISPATCH_HOST=laptop DISPATCH_QUEUE_NOW=$(( RT + 5 * 3700 + 60 )) python3 "$QB" features | python3 -c 'import json, sys; print(json.load(sys.stdin)["login_holds"].get("fleet:repo--room", "")[:54])')" \
  "no login has room (build: acct-a week, acct-b cooling)" "  this host's row says why it waits (features' login_holds)"
DISPATCH_HOST=laptop DISPATCH_QUEUE_NOW=$(( RT + 5 * 3700 + 60 )) python3 "$QB" list > "$T/out" 2>/dev/null
has "$T/out" "not here: no login has room (build: acct-a week, acct-b cooling)" "  and so does the listing"
check "$(DISPATCH_HOST=laptop DISPATCH_QUEUE_NOW=$(( RT + 5 * 3700 + 60 )) python3 "$QB" list --json 2>/dev/null | python3 -c 'import json, sys; print([str(x["login_hold"])[:17] for x in json.load(sys.stdin)["entries"]])')" \
  "['no login has room']" "  its JSON row too"
ROOM_STATE=full ROOM_LIVE=room DISPATCH_QUEUE_NOW=$(( RT + 6 * 3700 )) claim_as laptop
check "$(qget repo--room state claimed_by attempts)" "claimed laptop 1" "a live read that finds room: that pass claims it"
qreset
"${Q5[@]}" --branch claude/laptop/2026-12-22-room > /dev/null 2>&1
claim_as laptop
check "$(qget repo--room state claimed_by attempts)" "claimed laptop 1" "cached room: claimed at once"
qreset
# a live run's own --next passes the cap (its slot is the run's), so a full host asks for it too (round 1's verified finding)
mkdir -p "$HL/Logs/claude-weekly/run-seed-runs"; sleep 300 & ROOMP=$!
printf '{"session": "s-f1", "branch": "claude/laptop/2026-10-31-f1", "repo": "%s", "topic": "f1", "mode": "headless", "pid": %s, "started": %s}' \
  "$(cd "$T/repo" && pwd -P)" "$ROOMP" "$(date +%s)" > "$HL/Logs/claude-weekly/run-seed-runs/f1.json"
ROOM_STATE=full DISPATCH_HOST=laptop "${Q5[@]:0:5}" --branch claude/laptop/2026-10-31-f1 --prefer laptop --by s-f1 --claim --cap 1 "${QC[@]:2}" > "$T/out" 2>/dev/null
check "$(qget repo--f1 state claimed_by attempts)" "queued None 0" "a live run's own --next on a full host, no login with room: not claimed"
has "$T/out" '"no_room": "capacity: no login here has room for a build now' "  and enqueue --claim says why"
kill "$ROOMP" 2>/dev/null; wait "$ROOMP" 2>/dev/null
qreset
rm_own "$HL/Caches/run-seed/capacity-said" "$HL/Caches/run-seed/capacity-refresh" "$HL/Caches/run-seed/capacity-held.json" "$T/room.calls"
unset DISPATCH_ACCOUNT ROOM_CALLS
cat > "$T/cooldown.py" <<'PY'
import datetime as dt, importlib.machinery, os, sys, time
os.environ["TZ"] = "UTC"
time.tzset()
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
t = int(dt.datetime(2026, 11, 11, 23, 50).timestamp())
assert q.cooldown_end("cooling down until Thu 00:07", t, t) == t + 1080  # the minute after the printed one
assert q.cooldown_end("cooling down until Wed 23:50", t + 5, t) == t + 60  # a re-refusal inside the minute still skips
assert q.cooldown_end("cooling down until Wed 23:49", t, t) == t + 7 * 86400
year_end = int(dt.datetime(2026, 12, 31, 23, 50).timestamp())
assert q.cooldown_end("cooling down until Jan 1 00:07", year_end, year_end) == int(dt.datetime(2027, 1, 1, 0, 7).timestamp()) + 60
assert q.cooldown_end("cooling down until ?", t, t) is None
assert q.cooldown_end("cooling down until Wed 99:99", t, t) is None
why = "a: cooling down until Thu 00:20; b: cooling down until Thu 00:07"
assert q.cooldown_end(why, t, t) == t + 1080
assert q.cooldown_end(why, t + 1140, t) == t + 1080  # delayed until a minute after the first cooldown ended
assert q.cooldown_end(why, t + 1080) is None  # no sample time: never invent next week's end
sample = int(dt.datetime(2026, 11, 11, 9, 55).timestamp())
cool = "acct-x: cooling down until Wed 14:00 (a window locked)"
mixed = "no account may run this now — acct-a: 5h 95% over its ceiling; resets Wed 10:00; " + cool
assert q.cooldown_end(mixed, sample, sample) == sample + 300
e_mixed = {"refused_by": {"laptop": sample}, "refused_until": {"laptop": q.cooldown_end(mixed, sample, sample)}}
assert not q.refusal_active(e_mixed, "laptop", sample + 3600)
assert q.cooldown_end("acct-a: week 99%; resets ?; " + cool, sample, sample) == sample + q.SKIP
assert q.cooldown_end("acct-a: limits unknown; " + cool, sample, sample) == sample + q.SKIP
assert q.cooldown_end("acct-a: locked by another session; resets Wed 10:00; " + cool, sample, sample) == sample + 300
assert q.cooldown_end(cool, sample, sample) == sample + 4 * 3600 + 360  # all known cooldowns keep their actual end
# a soft row's reset is no end (week pace lifts it sooner): it retries within the hour, as main did
assert q.cooldown_end("acct-a: week 99%; resets Wed 16:00; " + cool, sample, sample) == sample + q.SKIP
assert q.cooldown_end("cooling down until Wed 14:00; acct-a: week 99%; resets Wed 16:00", sample, sample) == sample + q.SKIP
assert q.cooldown_end("acct-a: week 72% ≥ 70% (soft ceiling); resets Mon 09:00", sample, sample) is None  # no cooldown: the hour
# a malformed entry is skipped, never a crash of the pass (its args a map, its deadlines a list)
assert q.entry_account({"args": {"--account": "acct-x"}}) == ""
assert q._as_dict(["x"]) == {} and q._as_dict({"a": 1}) == {"a": 1}
bad = {"k": {"id": "b", "host": "laptop", "state": "claimed", "refused_until": ["x"]}}
q.apply_op(bad, {"op": "refuse", "key": "k", "host": "laptop", "at": t, "why": "x", "skip": True, "skip_until": t + 60})
assert q.refusal_active(bad["k"], "laptop", t + 59)
e = {"id": "test", "host": "laptop", "state": "claimed"}
d = {"k": e}
op = {"op": "refuse", "key": "k", "host": "laptop", "at": t, "why": why, "skip": True, "skip_until": t + 1020}
q.apply_op(d, op)
assert q.refusal_active(e, "laptop", t + 1019)
assert not q.refusal_active(e, "laptop", t + 1020)
op.update(at=t + 1021, skip=False, skip_until=None)
q.apply_op(d, op)
assert not q.refusal_active(e, "laptop", t + 1021)  # memory refusal on a pin revives no old timestamp
e.update(host="", prefer="laptop", refused_by={"laptop": t}, refused_until={"laptop": t + 1020})
q.apply_op(d, op)
assert not q.refusal_active(e, "laptop", t + 1021)  # nor a non-skipping refusal on the preferred host
e["host"] = "laptop"
op.update(at=t + 1100, skip=True, skip_until=None)
q.apply_op(d, op)
assert q.refusal_active(e, "laptop", t + 4699)
assert not q.refusal_active(e, "laptop", t + 4700)
op.update(at=t + 1200, skip_until=t + 1300, start_hold=True)
q.apply_op(d, op)
assert not q.refusal_active(e, "laptop", t + 1201)
old = {"id": "old", "state": "queued", "queued_at": t, "host": "",
       "refused_by": {"laptop": t}, "refused_until": {"laptop": t + 1020}}
for sender, fresh in [("buildbox", False), ("laptop", False), ("buildbox", True)]:
    d = {"k": dict(old)}
    new = {"id": "new", "state": "queued", "host": "", "queued_at": t, "from": sender}
    if fresh:
        new["refused_by"] = {"laptop": t + 1100}
    q.apply_op(d, {"op": "put", "key": "k", "entry": new})
    if fresh:
        assert q.refusal_active(d["k"], "laptop", t + 4500)  # a new ordinary refusal drops the old deadline
    else:
        assert q.refusal_active(d["k"], "laptop", t + 1000) == (sender == "buildbox")
        assert not q.refusal_active(d["k"], "laptop", t + 1020)
assert q.bad_args({"account": "acct-x", "args": ["--account", "acct-y"]}) == "account and --account differ"
assert not q.refusal_active({"refused_by": True, "refused_until": []}, "laptop", t)
args = q.login_pin_args(["--account", "acct-x"])
assert args.count("--login-pin") == 1 and q.login_pin_args(args) == args
assert q.bad_args({"account": "acct-x", "args": args}) is None
new_flag = q.FLAGS.pop("--login-pin")
assert "not one a queued run may carry" in q.bad_args({"account": "acct-x", "args": args})
q.FLAGS["--login-pin"] = new_flag
for original in (["--note", "--login-pin", "--account", "acct-x"],
                 ["--account", "acct-x", "--note", "--login-pin"]):
    marked = q.login_pin_args(original)
    assert marked == original + ["--login-pin"]  # the note value is preserved, and a real flag is added
    assert q.login_pin_args(marked) == marked
    assert q.bad_args({"account": "acct-x", "args": marked}) is None
    q.FLAGS.pop("--login-pin")
    try:
        assert "not one a queued run may carry" in q.bad_args({"account": "acct-x", "args": marked})
    finally:
        q.FLAGS["--login-pin"] = new_flag
original = ["--login-pin", "--note", "--login-pin", "--account", "acct-x"]
assert q.login_pin_args(original) == original  # an existing flag is recognized independently of a note value
real_berths, real_host, real_login = q.berth_candidates, q.host_name, q.login_here
try:
    q.berth_candidates = lambda *a: (["laptop"], {})
    q.host_name = lambda: "laptop"
    def no_probe(label):
        raise AssertionError("a malformed legacy account reached cached login_here")
    q.login_here = no_probe
    for value in ({"label": "acct-x"}, ["acct-x"], None, False, 123, "bad login", "x" * 61):
        assert q.eligibility({"repo": "fixture", "args": ["--account", value]}, "laptop") == "account is not a login label"
finally:
    q.berth_candidates, q.host_name, q.login_here = real_berths, real_host, real_login
for word in ("argon-high:2:2026-12-01:0", "gpt-mid:4:2026-12-01:0", "neon-high:6:2026-12-01:0", "hydrogen-high:7:2026-12-01:0",
             "neon-xhigh:10:2026-12-01:0", "hydrogen-xhigh:8:2026-12-01:0"):
    assert q.vendor_login_refusal(["--account", "acct-x"], {"DISPATCH_ARM": word})
    assert q.vendor_login_refusal(["--account", "auto"], {"DISPATCH_ARM": word}) is None
    assert q.vendor_login_refusal(["--account", "bound"], {"DISPATCH_ARM": word}) is None
# opus-xhigh is Claude's own arm: a Claude login constraint rides with it (opus-xhigh)
assert q.vendor_login_refusal(["--account", "acct-x"], {"DISPATCH_ARM": "opus-xhigh:9:2026-12-01:0"}) is None
assert not q.vendor_road({"env": {"DISPATCH_ARM": "opus-xhigh:9:2026-12-01:0"}})
for cli in ("codex", "agy"):
    assert q.vendor_login_refusal(["--account", "acct-x", "--harness", cli], {})
assert q.vendor_login_refusal(["--account", "acct-x", "--model", "gpt-6.1-sol"], {})
assert q.vendor_login_refusal(["--account", "acct-x", "--needs", "codex"], {}) is None
import contextlib, io, tempfile
from pathlib import Path
from unittest import mock
real_route = q.route
try:
    def never_route(*a, **kw):
        raise AssertionError("an incompatible vendor/login entry reached its store")
    q.route = never_route
    for word in ("argon-high:2:2026-12-01:0", "gpt-mid:4:2026-12-01:0"):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = q.main(["enqueue", "--repo", str(q.Path.cwd()), "--branch", "claude/laptop/2026-11-11-vendor-login",
                         "--arg=--account", "--arg=acct-x", "--env", "DISPATCH_ARM=" + word])
        assert rc == 3 and "Claude --account constraint" in err.getvalue()
finally:
    q.route = real_route
# The marker-recovery road is auth-only, bounded across all subprocesses, and remembered for this pass.
real_run = q.subprocess.run
os.environ["DISPATCH_ACCOUNT"] = "account-stand-in"
try:
    for state in ("recovered", "still-out", "timeout"):
        calls, recovered = [], [False]
        def run(cmd, **kw):
            calls.append(cmd[1:])
            assert 0 < kw["timeout"] <= 15
            if cmd[1:] == ["logged-out", "--label", "acct-x", "--probe", "--json"]:
                if state == "timeout":
                    raise q.subprocess.TimeoutExpired(cmd, kw["timeout"])
                recovered[0] = state == "recovered"
                return q.subprocess.CompletedProcess(cmd, 0, "[]", "")
            assert cmd[1:] == ["limits", "acct-x", "--json", "--cached"]
            row = {"label": "acct-x", "provider": "claude", "here": True, "logged_out": not recovered[0]}
            return q.subprocess.CompletedProcess(cmd, 0, q.json.dumps([row]), "")
        q.subprocess.run = run
        q.login_here.cache_clear()
        assert (q.login_here("acct-x") is None) == (state == "recovered")
        n = len(calls)
        q.login_here("acct-x")
        assert len(calls) == n and calls.count(["logged-out", "--label", "acct-x", "--probe", "--json"]) == 1
    # node-up's pending handover is no fault of the login; an unexplained exit 3 is unread, so both wait.
    for skipped, waits in ((["tenancy", "node-up tenancy is pending, so x"], True), (["acct-x", "week 99%"], True)):
        q.subprocess.run = lambda cmd, **kw: q.subprocess.CompletedProcess(
            cmd, 3, q.json.dumps({"account": None, "skipped": [skipped]}), "")
        q.login_here.cache_clear()
        assert q.login_here("acct-x") and (q.forced_login_fault("acct-x") is None) is waits, skipped
    # node-up's hold: a put from the held node ranks no berth above itself, whichever of the two markers stands
    with tempfile.TemporaryDirectory() as held, mock.patch.object(q.common, "CONFIG", Path(held)):
        walk = Path(held) / "lighthouse" / "accounts.json"
        walk.parent.mkdir()
        for path, text in ((walk.with_name(".accounts.json.pending-tenancy"), "pending\n"),
                           (walk, '{"accounts": [], "node_up_pending_tenancy": true}')):
            path.write_text(text)
            assert q.claim_hold_here({}, q.host_name(), None) == q.HELD_NODE == q.claimable({}, q.host_name()), path
            path.unlink()
        assert not q.common.node_tenancy_pending()
        for text in ("not json", "[]", '{"accounts": []}'):
            walk.write_text(text)
            assert not q.common.node_tenancy_pending(), text
    # a login whose sign-in here ends within login_min_left (lighthouse's login end): this host does not claim it
    def run_end(cmd, **kw):
        row = {"label": "acct-x", "provider": "claude", "here": True, "login_end_off": "login ends in 3 h"}
        return q.subprocess.CompletedProcess(cmd, 0, q.json.dumps([row]), "")
    q.subprocess.run = run_end
    q.login_here.cache_clear()
    assert "ends within login_min_left" in (q.login_here("acct-x") or "")
    # a renewal moves the date and never the seat: the cached refusal is read again once (`expiring --label`), and a
    # renewed end claims; a re-read past the deadline keeps the refusal (round 2's review)
    seen = []
    def run_renewed(cmd, **kw):
        seen.append(cmd[1:])
        row = {"label": "acct-x", "provider": "claude", "here": True}
        if not any(c[0] == "expiring" for c in seen):
            row["login_end_off"] = "login ends in 3 h"
        return q.subprocess.CompletedProcess(cmd, 0, q.json.dumps([row]), "")
    q.subprocess.run = run_renewed
    q.login_here.cache_clear()
    assert q.login_here("acct-x") is None, seen
    assert seen.count(["expiring", "--label", "acct-x", "--json"]) == 1, seen
    def run_slow(cmd, **kw):
        if cmd[1] == "expiring":
            raise q.subprocess.TimeoutExpired(cmd, 1)
        row = {"label": "acct-x", "provider": "claude", "here": True, "login_end_off": "login ends in 3 h"}
        return q.subprocess.CompletedProcess(cmd, 0, q.json.dumps([row]), "")
    q.subprocess.run = run_slow
    q.login_here.cache_clear()
    assert "ends within login_min_left" in (q.login_here("acct-x") or "")
finally:
    q.subprocess.run = real_run
print("passed")
PY
check "$(python3 "$T/cooldown.py" "$QB")" "passed" "cooldown parsing covers midnight, week/year rollover, multiple rows and ordinary/floor refusals"
echo "  an entry pinned before S12 (a host field, no prefer) is honoured as a pin"
python3 - "$QB" "$T/queue.git" "$T/repo" <<'PY' > /dev/null
import importlib.machinery, sys
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
repo = str(q.Path(sys.argv[3]).resolve()); b = "claude/laptop/2026-10-31-old"
k = q.key_of(repo, b)
e = {"id": "old1", "key": k, "repo": q.repo_word(repo), "branch": b, "topic": q.topic_of(b), "priority": "normal", "needs": [],
     "host": "laptop", "state": "queued", "queued_at": q.now() - 7200, "put_at": q.now() - 7200, "by": "", "from": "laptop",
     "attempts": 0, "session": "", "args": [], "env": {}, "mode": ""}
print(q.Fleet(sys.argv[2]).do([{"op": "put", "key": k, "entry": e}], "an old entry"))
PY
claim_as buildbox
check "$(qget repo--old state claimed_by)" "queued None" "an old pinned entry: another host never claims it"
claim_as laptop
check "$(qget repo--old state claimed_by)" "claimed laptop" "  its host does"
qreset
echo "  the review's fixes: a put beside a live run here, the run's end, a pinned chain, a host that will not take it"
RECS="$HL/Logs/claude-weekly/run-seed-runs"; mkdir -p "$RECS"
printf '{"session": "s-f1", "branch": "claude/laptop/2026-10-31-f1", "repo": "%s", "topic": "f1", "pid": %s}' "$(cd "$T/repo" && pwd -P)" "$$" > "$RECS/f1.json"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-31-f1 --prefer laptop --by s-f1 --claim --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null 2>&1
check "$(qget repo--f1 state host prefer running_on)" "queued  laptop laptop" "a --next of a run with no entry, live here: held here while it lives (running_on), unpinned"
DISPATCH_HOST=buildbox DISPATCH_QUEUE_NOW=$(( $(date +%s) + 7200 )) python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--f1 state):$(qget repo--f1 prefer_off)" "queued:None" "  the full host does not release it while its run lives, and no other host takes it"
echo "buildbox:none" > "$(cfg_own wharf-runs/kick-roads)"
python3 "$QB" kick fleet:repo--f1 "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "waits for its run on laptop; nothing to kick for" "  a kick for it kicks nobody: no peer may take it yet"
rm -f "$(cfg_own wharf-runs/kick-roads)" "$RECS/f1.json"
qreset
echo "  the run's end restarts the grace (freed_at): a step queued behind a long run is still its host's first"
DISPATCH_QUEUE_NOW=$(( $(date +%s) - 3600 )) "${Q5[@]}" --branch claude/laptop/2026-10-31-fr --prefer laptop > /dev/null 2>&1
python3 "$QB" started --repo "$T/repo" --branch claude/laptop/2026-10-31-fr --session s-fr "${QC[@]}" > /dev/null 2>&1
python3 "$QB" ended --repo "$T/repo" --branch claude/laptop/2026-10-31-fr --session s-other "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--fr running_on host)" "None " "the run behind which it waited ends: the branch free, no pin (no worktree of it here)"
claim_as buildbox
check "$(qget repo--fr state)" "queued" "  put an hour ago, freed now: another host waits the grace from the run's end"
qreset
echo "  a pinned run's --next keeps the pin (its session cannot pass --pin on)"
"${Q5[@]}" --branch claude/laptop/2026-10-31-c1 --pin laptop --why "live system on laptop" > /dev/null 2>&1
claim_as laptop
python3 "$QB" started fleet:repo--c1 --session s-c1 "${QC[@]}" > /dev/null 2>&1
# on the laptop itself, untyped, as an unattended run's --next puts it: the reroute yields to the run's typed pin (shared-queue S3, R15)
REGATTA_LAPTOP=laptop "${Q5[@]}" --branch claude/laptop/2026-10-31-c1 --prefer laptop --by s-c1 > /dev/null 2>&1
check "$(qget repo--c1 state host prefer pin_why)" "queued laptop laptop live system on laptop" "a --pin run's --next replaces its entry and keeps its pin and pin_why"
hasnt "$QL" '"prefer-rerouted"' "  and queue.jsonl names no reroute: the put's was voided by the kept pin (logged only once a write holds it)"
"${Q5[@]}" --branch claude/laptop/2026-10-31-c1 --pin laptop --why "second reason" --by s-c1 > /dev/null 2>&1
check "$(qget repo--c1 host pin_why)" "laptop second reason" "  a re-put with a new --pin --why replaces pin_why"
REGATTA_LAPTOP=laptop "${Q5[@]}" --branch claude/laptop/2026-10-31-c1 --prefer laptop --by s-c1 > /dev/null 2>&1
check "$(qget repo--c1 state host prefer pin_why)" "queued laptop  second reason" \
  "  a queued one's untyped --next keeps the typed pin too: the laptop's reroute yields to it (shared-queue S3, R15)"
qreset
echo "  the preferred host that will not take it for its own state lets go at once"
cat > "$T/s12ref.py" <<'PY2'
import argparse, importlib.machinery, os
q = importlib.machinery.SourceFileLoader("dq", os.environ["QB"]).load_module()
real = q.claimable
q.claimable = lambda e, h, t=None, fleet=False, **kw: "no clone of the repo here (a test)" if h == "laptop" else real(e, h, t, fleet, **kw)
ctx = argparse.Namespace(host=None, cap=3, launchctl=os.environ["LCTL"], prefix="org.example.claude", jobbin=os.environ["JB"], rch="", event_at=None)
print(q.claim(ctx))
PY2
"${Q5[@]}" --branch claude/laptop/2026-10-31-rf --prefer laptop > /dev/null 2>&1
QB="$QB" LCTL="$T/launchctl" JB="$B/dispatch" DISPATCH_HOST=laptop python3 "$T/s12ref.py" > /dev/null 2>&1
check "$([ "$(qget repo--rf prefer_off)" != None ] && echo released):$(qget repo--rf prefer_why)" "released:not taken on laptop: no clone of the repo here (a test)" \
  "the preferred host refusing it (no clone, autofinish disarmed, the fence): released, saying why"
claim_as buildbox
check "$(qget repo--rf state claimed_by)" "claimed buildbox" "  another host claims it at once"
qreset
echo "  held_here: a step whose worktree here holds what origin lacks is pinned here — at its put, or at the run's end"
git init -q --bare "$T/horigin.git"; git init -q -b main "$T/hrepo"
(cd "$T/hrepo" && echo x > f && git add f && git commit -qm init && git remote add origin "$T/horigin.git" && git push -q origin main)
HB2=claude/laptop/2026-10-31-held
HW="$T/hrepo-held"   # any folder: held_here finds the worktree through git, not by its path
git -C "$T/hrepo" worktree add -q -b $HB2 "$HW" main
git -C "$HW" push -q origin $HB2
QH=(python3 "$QB" enqueue --repo "$T/hrepo" "${QC[@]}")
HPEND="$(git -C "$HW" rev-parse --absolute-git-dir)/claude/pending-answers.jsonl"
hcase() {   # the step queued (clean) behind a live run here; then "$@" (what that run leaves); then the run's end
  "${QH[@]}" --branch $HB2 --prefer laptop > /dev/null 2>&1
  python3 "$QB" started --repo "$T/hrepo" --branch $HB2 --session s-h "${QC[@]}" > /dev/null 2>&1
  "$@"
  python3 "$QB" ended --repo "$T/hrepo" --branch $HB2 --session s-other "${QC[@]}" > /dev/null 2>&1
}
hcase true
check "$(qget hrepo--held running_on host prefer pinned_why)" "None  laptop None" "every commit on origin, nothing waiting: put and end leave it unpinned, preferring this host"
qreset
hunpushed() { (cd "$HW" && echo "$1" > "$1" && git add "$1" && git commit -qm "unpushed $1"); }
hcase hunpushed g
check "$(qget hrepo--held host prefer)" "laptop " "a commit the run left unpushed: its end pins the step here…"
has "$QL" '"event": "pinned-at-end"' "  …said in queue.jsonl"
check "$(qget hrepo--held pinned_why | cut -c1-31)" "commits origin lacks in its wor" "  …naming why"
qreset
"${QH[@]}" --branch $HB2 --prefer laptop > /dev/null 2>&1
check "$(qget hrepo--held host prefer pinned_why | cut -c1-40)" "laptop  commits origin lacks in its work" "a put preferring this host while its worktree holds that commit: pinned at the put (helm's stall retry keeps --on)"
has "$QL" '"event": "pinned-at-put"' "  …said in queue.jsonl"
qreset
"${QH[@]}" --branch $HB2 --prefer buildbox > /dev/null 2>&1
check "$(qget hrepo--held host prefer)" " buildbox" "  a put preferring another host is not judged here: that host's put would be"
qreset
HREC="$(git -C "$HW" rev-parse --absolute-git-dir)/claude/landing-ready.json"; mkdir -p "$(dirname "$HREC")"
printf '{"branch": "%s", "tip": "%s", "phase": "published"}\n' "$HB2" "$(git -C "$HW" rev-parse HEAD)" > "$HREC"
"${QH[@]}" --branch $HB2 > /dev/null 2>&1
check "$(qget hrepo--held host prefer)" "laptop " "a put preferring no host (helm's limit road) whose brief only this worktree's preparation receipt restores: pinned here (overhead-s7)"
check "$(qget hrepo--held pinned_why | cut -c1-33)" "its brief is restorable only here" "  …naming why"
qreset
rm -f "$HREC"
"${QH[@]}" --branch $HB2 > /dev/null 2>&1
check "$(qget hrepo--held host prefer)" " " "  with no receipt, a put preferring no host is not pinned, unpushed work or not (the stall retry's --on is that road)"
qreset
git -C "$HW" push -q origin $HB2
hcase sh -c "mkdir -p '$(dirname "$HPEND")' && echo '{\"item\": \"D1\"}' > '$HPEND'"
check "$(qget hrepo--held host pinned_why)" "laptop answers wait in its worktree here (pending-answers)" "answers waiting for the run's next start in the worktree: pinned at its end"
qreset
rm -f "$HPEND"
hcase sh -c "echo dirt >> '$HW/f'"
check "$(qget hrepo--held host pinned_why)" "laptop uncommitted work in its worktree here" "uncommitted work in the worktree: pinned at its end"
qreset
git -C "$HW" checkout -q -- f
hcase git -C "$T/hrepo" remote set-url origin "$T/no-such-origin.git"
check "$(qget hrepo--held host pinned_why)" "laptop origin did not answer, so this host's commits are not proved there" "origin silent: a cached tracking ref cannot prove the current branch still holds the tip; keep the hold"
qreset
hsilent() { hunpushed o; }
hcase hsilent
check "$(qget hrepo--held host pinned_why)" "laptop origin did not answer, so this host's commits are not proved there" "origin silent, a commit past the last fetch: unproved is held, pinned here"
DISPATCH_HOST=laptop python3 "$QB" list --all "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "pinned laptop (origin did not answer" "  the listing names why it was pinned"
git -C "$T/hrepo" remote set-url origin "$T/horigin.git"
python3 "$QB" sweep --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null 2>&1
check "$(qget hrepo--held host pinned_why | cut -c1-38)" "laptop commits origin lacks in its wor" "  its host's sweep judges it again: the commit still unpushed, kept, its reason brought up to date"
git -C "$HW" push -q origin $HB2
python3 "$QB" sweep --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null 2>&1
check "$(qget hrepo--held state host prefer)" "queued  laptop" "  pushed since: the next sweep releases the held pin to a preference…"
has "$QL" '"event": "held-released"' "  …said in queue.jsonl"
qreset
cat > "$T/typeddiv.py" <<'PY2'
import importlib.machinery, os
q = importlib.machinery.SourceFileLoader("dq", os.environ["QB"]).load_module()
q.Fleet(q.home()).do([{"op": "set", "key": "hrepo--held", "fields": {"host": "laptop", "pin_kind": "typed", "pin_why": "a live system only there",
                       "pinned_why": "diverged work: local a, origin b; fixture"}, "cond": {}}], "t")
PY2
"${QH[@]}" --branch $HB2 > /dev/null 2>&1
QB="$QB" python3 "$T/typeddiv.py"
python3 "$QB" sweep --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null 2>&1
check "$(qget hrepo--held state host pin_kind pinned_why)" "queued laptop typed None" \
  "a typed pin's diverged hold, the branch reconciled since: the sweep clears the hold and keeps the typed host (the landing review)"
qreset
cat > "$T/divhold.py" <<'PY2'
import importlib.machinery, os
q = importlib.machinery.SourceFileLoader("dq", os.environ["QB"]).load_module()
f = {"host": "laptop", "pinned_why": "diverged work: local a, origin b; fixture"}
if os.environ.get("TYPED"):
    f.update(pin_kind="typed", pin_why="a live system only there")
q.Fleet(q.home()).do([{"op": "set", "key": "hrepo--held", "fields": f, "cond": {}}], "t")
PY2
for dirt in "" 1; do
for typed in "" 1; do
  "${QH[@]}" --branch $HB2 > /dev/null 2>&1
  TYPED="$typed" QB="$QB" python3 "$T/divhold.py"
  [ -z "$dirt" ] || echo dirt >> "$HW/f"
  git -C "$T/hrepo" remote set-url origin "$T/no-such-origin.git"
  python3 "$QB" sweep --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null 2>&1
  git -C "$T/hrepo" remote set-url origin "$T/horigin.git"
  [ -z "$dirt" ] || git -C "$HW" checkout -q -- f
  check "$(qget hrepo--held host pinned_why | cut -c1-21)" "laptop diverged work:" \
    "a ${typed:+typed }diverged hold whose origin did not answer at the sweep${dirt:+, its worktree dirty}: the hold stands (the fourth landing's review)"
  qreset
done
done
"${QH[@]}" --branch $HB2 > /dev/null 2>&1
TYPED=1 QB="$QB" python3 "$T/divhold.py"
"${QH[@]}" --branch $HB2 > /dev/null 2>&1
check "$(qget hrepo--held host pin_kind pinned_why | cut -c1-27)" "laptop typed diverged work:" \
  "a typed pin's diverged hold met by another session's plain put: the hold and its host stay (the fourth landing's review)"
python3 "$QB" repin fleet:hrepo--held any "${QC[@]}" > "$T/out" 2>&1; check "$?" 2 "  repin of a diverged hold: refused, nothing would judge it again"
has "$T/out" "diverged from origin" "  …naming the reconciliation"
qreset
"${QH[@]}" --branch $HB2 > /dev/null 2>&1
TYPED=1 QB="$QB" python3 "$T/divhold.py"
echo dirt >> "$HW/f"
python3 "$QB" sweep --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null 2>&1
git -C "$HW" checkout -q -- f
check "$(qget hrepo--held host pin_kind pinned_why)" "laptop typed None" \
  "a typed pin's diverged hold reconciled with an edit left: no other local reason rides on the person's pin (the fourth landing's review)"
qreset
"${QH[@]}" --branch $HB2 --prefer laptop > /dev/null 2>&1
hunpushed q
python3 "$QB" ended --repo "$T/hrepo" --branch $HB2 --session s-x "${QC[@]}" > /dev/null 2>&1
python3 "$QB" started --repo "$T/hrepo" --branch $HB2 --session s-q "${QC[@]}" > /dev/null 2>&1
python3 "$QB" ended --repo "$T/hrepo" --branch $HB2 --session s-other "${QC[@]}" > /dev/null 2>&1
check "$(qget hrepo--held host)" "laptop" "a step held at a run's end…"
DISPATCH_HOST=buildbox python3 "$QB" enqueue --repo "$T/hrepo" --branch $HB2 --prefer laptop "${QC[@]}" > /dev/null 2>&1
check "$(qget hrepo--held host prefer)" "laptop " "  …re-dispatched from another host: still held where its work is (the final review)"
qreset
git -C "$HW" push -q origin $HB2
echo "  …and the pin is that step's only: its run's --next is unpinned again (the second landing review)"
claim_as laptop
python3 "$QB" started fleet:hrepo--held --session s-h2 "${QC[@]}" > /dev/null 2>&1
"${QH[@]}" --branch $HB2 --prefer laptop --by s-h2 > /dev/null 2>&1
check "$(qget hrepo--held state host prefer)" "queued  laptop" "a held_here pin is never inherited by the chain"
qreset
echo "  no put-time judge beside a live run of the branch here: that run's end judges, fresher"
hunpushed live
mkdir -p "$RECS"   # qreset took the records' folder
printf '{"session": "s-live", "branch": "%s", "repo": "%s", "topic": "held", "pid": %s}' "$HB2" "$(cd "$T/hrepo" && pwd -P)" "$$" > "$RECS/hlive.json"
"${QH[@]}" --branch $HB2 --prefer laptop > /dev/null 2>&1
check "$(qget hrepo--held host prefer running_on):$(cat "$QL" 2>/dev/null | grep -c '"event": "pinned-at-put"')" " laptop laptop:0" \
  "a put beside the live run, its worktree holding unpushed work: unpinned, held by running_on, no pinned-at-put"
rm -f "$RECS/hlive.json"
qreset
git -C "$HW" push -q origin $HB2
echo "  the sweep's free of a branch whose run died with no end word judges it the same"
"${QH[@]}" --branch $HB2 --prefer laptop > /dev/null 2>&1
python3 "$QB" started --repo "$T/hrepo" --branch $HB2 --session s-dead "${QC[@]}" > /dev/null 2>&1
check "$(qget hrepo--held running_on host)" "laptop " "a step queued, unpinned, behind a run here (running_on)…"
hunpushed h
python3 "$QB" sweep "${QC[@]}" > /dev/null 2>&1
check "$(qget hrepo--held host pinned_why | cut -c1-38)" "laptop commits origin lacks in its wor" "  …that run gone with no end word, its commit unpushed: the sweep frees it pinned here"
qreset
git -C "$HW" push -q origin $HB2
echo "  a release: one kick per new set of peers, none for the enqueue's own entry; once by its condition; never on a torn read"
printf 'laptop:feat-a\nbuildbox:feat-b\nvm1:feat-v\n' > "$FEAT"
"${Q5[@]}" --branch claude/laptop/2026-10-31-ka --prefer laptop > /dev/null 2>&1
"${Q5[@]}" --branch claude/laptop/2026-10-31-kb --prefer laptop --needs feat-b > /dev/null 2>&1
"${Q5[@]}" --branch claude/laptop/2026-10-31-kc --prefer laptop --needs feat-v > /dev/null 2>&1
"${Q5[@]}" --branch claude/laptop/2026-10-31-kd --prefer laptop --needs feat-b > /dev/null 2>&1
cat > "$T/s12kick.py" <<'PY2'
import argparse, importlib.machinery, os
q = importlib.machinery.SourceFileLoader("dq", os.environ["QB"]).load_module()
kicks = []
q.kick_soon = lambda qid, cwd, ctx, full=(): kicks.append(qid)
f = q.Fleet(q.home())
ks = ["repo--ka", "repo--kb", "repo--kc", "repo--kd"]
f.do([{"op": "set", "key": "repo--kb", "fields": {"refused_by": {"buildbox": q.now()}}, "cond": {}}], "buildbox refused kb")
es = f.view()[0]
q.prefer_release(f, [(k, es[k]) for k in ks], "laptop", "a test", argparse.Namespace(own="fleet:repo--ka"))
es = f.view()[0]
print(kicks, [bool(es[k].get("prefer_off")) for k in ks],
      q.apply_op(es, {"op": "set", "key": "repo--ka", "fields": {"prefer_off": 1}, "cond": {"id": es["repo--ka"]["id"], "state": "queued", "prefer_off": None}})[1])
real = q.claimable
q.claimable = lambda e, h, t=None, fleet=False, **kw: q.UNREAD_WHY if h == "laptop" else real(e, h, t, fleet, **kw)
q.Fleet(q.home()).do([{"op": "set", "key": "repo--kc", "fields": {"prefer_off": None}, "cond": {}}], "unrelease kc")
q.claim(argparse.Namespace(host=None, cap=3, launchctl=os.environ["LCTL"], prefix="org.example.claude", jobbin=os.environ["JB"], rch="", event_at=None))
print(q.Fleet(q.home()).view()[0]["repo--kc"].get("prefer_off"))
PY2
check "$(QB="$QB" LCTL="$T/launchctl" JB="$B/dispatch" DISPATCH_HOST=laptop python3 "$T/s12kick.py" 2>/dev/null)" "['fleet:repo--kc', 'fleet:repo--kd'] [True, True, True, True] moved
None" "four released: a kick for each new set of peers (vm1, then buildbox: kb's refused it within the hour), none for the enqueue's own; a second write is a no-op; a torn read releases nothing"
printf 'laptop:feat-a\nbuildbox:feat-b\n' > "$FEAT"
qreset
echo "  an --after entry the room filter keeps on a host at its cap, its predecessor unjudged: not released (queue-rank's claim)"
"${Q5[@]}" --branch claude/laptop/2026-10-31-af --prefer laptop --after claude/laptop/2026-10-31-never > /dev/null 2>&1
DISPATCH_HOST=laptop python3 "$QB" claim --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null 2>&1
check "$(qget repo--af prefer_off)" "None" \
  "the preferred host at its cap: an --after entry still waiting on its predecessor keeps its preference (the S12 finish review)"
qreset
echo "  two entries refused here for different reasons: each released under its own"
cat > "$T/s12two.py" <<'PY2'
import argparse, importlib.machinery, os
q = importlib.machinery.SourceFileLoader("dq", os.environ["QB"]).load_module()
real = q.claimable
def fake(e, h, t=None, fleet=False, **kw):
    if h == "laptop" and e.get("branch", "").endswith("-r1"):
        return "no clone of the repo here (a test)"
    if h == "laptop" and e.get("branch", "").endswith("-r2"):
        return "a yolo run's launch cannot run here (autofinish disarmed here)"
    return real(e, h, t, fleet, **kw)
q.claimable = fake
q.claim(argparse.Namespace(host=None, cap=3, launchctl=os.environ["LCTL"], prefix="org.example.claude", jobbin=os.environ["JB"], rch="", event_at=None))
PY2
"${Q5[@]}" --branch claude/laptop/2026-10-31-r1 --prefer laptop > /dev/null 2>&1
"${Q5[@]}" --branch claude/laptop/2026-10-31-r2 --prefer laptop > /dev/null 2>&1
QB="$QB" LCTL="$T/launchctl" JB="$B/dispatch" DISPATCH_HOST=laptop python3 "$T/s12two.py" > /dev/null 2>&1
check "$(qget repo--r1 prefer_why) | $(qget repo--r2 prefer_why)" "not taken on laptop: no clone of the repo here (a test) | not taken on laptop: a yolo run's launch cannot run here (autofinish disarmed here)" \
  "each entry's release names its own reason"
qreset
echo "  a --pin run's re-issued --next (the queued road, same session) keeps the pin its first --next took"
"${Q5[@]}" --branch claude/laptop/2026-10-31-c2 --pin laptop --why "hardware key" > /dev/null 2>&1
claim_as laptop
python3 "$QB" started fleet:repo--c2 --session s-c2 "${QC[@]}" > /dev/null 2>&1
"${Q5[@]}" --branch claude/laptop/2026-10-31-c2 --prefer laptop --by s-c2 > /dev/null 2>&1
"${Q5[@]}" --branch claude/laptop/2026-10-31-c2 --prefer laptop --by s-c2 > /dev/null 2>&1
check "$(qget repo--c2 state host pin_kind pin_why)" "queued laptop typed hardware key" "the second --next of the run: still pinned, typed, keeping pin_why"
"${Q5[@]}" --branch claude/laptop/2026-10-31-c2 --prefer laptop --by s-someone > /dev/null 2>&1
check "$(qget repo--c2 host pin_why)" " None" "  another session's put is its own word: unpinned, pin_why dropped"
qreset
echo "  a held pin of the put's own never stands against its run's typed pin (the fourth review)"
cat > "$T/s12held.py" <<'PY2'
import importlib.machinery, os
q = importlib.machinery.SourceFileLoader("dq", os.environ["QB"]).load_module()
out = []
for state in ("running", "queued"):   # the mine road (a --next beside the run) and the queued road (a re-issued one)
    cur = {"id": "c", "branch": "claude/x/2026-10-31-t", "repo": "r", "state": state, "host": "laptop", "pin_kind": "typed",
           "running_on": "laptop", "session": "s-t" if state == "running" else "", "by": "s-t", "from": "laptop", "queued_at": 1}
    new = {"id": "n", "branch": "claude/x/2026-10-31-t", "repo": "r", "state": "queued", "host": "laptop", "pin_kind": "",
           "pinned_why": "answers wait in its worktree here (pending-answers)", "by": "s-t", "from": "laptop", "queued_at": 2}
    es = {"k": cur}
    q.apply_op(es, {"op": "put", "key": "k", "entry": new, "guard": "s-t"})
    out.append("%s/%s/%s" % (es["k"].get("host"), es["k"].get("pin_kind"), es["k"].get("pinned_why")))
e = {"id": "x", "host": "laptop", "pin_kind": "", "pinned_why": "commits origin lacks", "branch": "claude/x/2026-10-31-t"}
q.held_here = lambda repo, branch, **kw: None
f = q.free_fields(e, "/nonexistent", "laptop", 5, "fleet:k")
out.append("%s/%s/%s" % (f.get("host") or "-", f.get("prefer") or "-", "pinned_why" in f and f["pinned_why"] is None))
q.held_here = lambda repo, branch, **kw: "uncommitted work in its worktree here"
f = q.free_fields(e, "/nonexistent", "laptop", 5, "fleet:k")
out.append("%s/%s" % (f.get("host"), f.get("pinned_why")))
f = q.free_fields(e, "/nonexistent", "buildbox", 5, "fleet:k")
out.append("%s" % ("host" in f))
def broke(repo, branch, **kw):
    raise ValueError("a test")
q.held_here = broke
f = q.free_fields(dict(e, prefer="laptop"), "/nonexistent", "laptop", 5, "fleet:k")
out.append("%s/%s/%s" % ("host" in f, f.get("prefer_off", "x"), f.get("prefer_why", "x")))
f = q.free_fields({"id": "y", "prefer": "laptop", "prefer_off": 3, "branch": "claude/x/2026-10-31-t"}, "/nonexistent", "buildbox", 5, "fleet:k")
out.append("%s" % ("prefer_off" in f))
q.prefer_wait({"prefer": "laptop", "refused_by": {"laptop": "abc"}, "put_at": "x", "freed_at": "1.5"}, "buildbox", 5); print("no-raise")
rows = []
base = {"id": "c", "branch": "claude/x/2026-10-31-t", "repo": "r", "host": "laptop", "pin_kind": "typed", "by": "s-t", "from": "laptop", "queued_at": 1}
for label, cur, new in (
        ("next-elsewhere", dict(base, state="running", running_on="laptop", session="s-t"), {"prefer": "buildbox", "host": ""}),
        ("requeue-elsewhere", dict(base, state="queued", running_on="laptop", session=""), {"prefer": "buildbox", "host": ""}),
        ("replace-same", dict(base, state="running", running_on="laptop", session="s-t"), {"prefer": "laptop", "host": "", "by": "s-r"}),
        ("replace-elsewhere", dict(base, state="running", running_on="laptop", session="s-t"), {"prefer": "buildbox", "host": "", "by": "s-r"})):
    n = dict({"id": "n", "branch": base["branch"], "repo": "r", "state": "queued", "by": "s-t", "from": "laptop", "queued_at": 2}, **new)
    es = {"k": cur}
    q.apply_op(es, {"op": "put", "key": "k", "entry": n, "guard": n["by"], "replace": label.startswith("replace")})
    rows.append("%s=%s" % (label, es["k"].get("host") or "-"))
es = {"k": dict(base, state="claimed", running_on="laptop", session="")}
q.apply_op(es, {"op": "put", "key": "k", "replace": True, "entry": dict(base, id="n", state="queued", by="s-r", prefer="", queued_at=2,
                                                                    pin_kind="", pinned_why="uncommitted work")})
rows.append("replace-held=%s/%s/%s" % (es["k"].get("host"), es["k"].get("pin_kind"), es["k"].get("pinned_why")))
es = {"k": dict(base, host="buildbox", state="running", running_on="buildbox", session="s-b")}
q.apply_op(es, {"op": "put", "key": "k", "replace": True, "entry": dict(base, id="n", state="queued", by="s-r", prefer="", queued_at=2,
                                                                    host="laptop", pin_kind="", pinned_why="uncommitted work")})
rows.append("replace-held-elsewhere=%s/%s/%s" % (es["k"].get("host"), es["k"].get("pin_kind") or "-", es["k"].get("pinned_why")))
import tempfile
d = tempfile.mkdtemp(dir=os.environ.get("TMPDIR_T"))
os.mkdir(os.path.join(d, ".git"))
def git_in(wt, *a, timeout=60):
    if a[:2] == ("worktree", "list"):
        return 0, "worktree %s\nbranch refs/heads/claude/x/2026-10-31-t" % d
    if a[0] == "rev-parse" and a[1] == "--absolute-git-dir":
        return 0, os.path.join(d, ".git")
    if "status" in a:
        return 124, ""
    if a[0] == "rev-parse":
        return 0, "abc123"
    if a[0] == "ls-remote":
        return 0, "abc123\trefs/heads/claude/x/2026-10-31-t"
    if a[0] == "merge-base":
        return 0, ""   # origin holds the tip: no reason found, but status never answered
    return 0, ""
q2 = importlib.machinery.SourceFileLoader("dq2", os.environ["QB"]).load_module()   # the real held_here (q's is stubbed)
q2.git_in = git_in
try:
    q2.held_here(d, "claude/x/2026-10-31-t")
    rows.append("git-timeout=verdict")
except RuntimeError:
    rows.append("git-timeout=raised")
rows.append("no-clone=%s" % q2.held_here(os.path.join(d, "absent"), "claude/x/2026-10-31-t"))
q.prefer_wait({"prefer": "laptop", "put_at": float("nan"), "freed_at": float("inf")}, "buildbox", 5)
rows.append("nan=no-raise")
print(" ".join(rows))
print(" ".join(out))
PY2
check "$(QB="$QB" TMPDIR_T="$T" python3 "$T/s12held.py" 2>/dev/null | tr '\n' ' ')" "no-raise next-elsewhere=- requeue-elsewhere=- replace-same=laptop replace-elsewhere=- replace-held=laptop/typed/None replace-held-elsewhere=laptop/-/uncommitted work git-timeout=raised no-clone=None nan=no-raise laptop/typed/None laptop/typed/None -/laptop/True laptop/uncommitted work in its worktree here False False/None/None False " \
  "a malformed refused_by time stops no claim; a --next held at its put beside a --pin run: still typed, its held why dropped; a held pin at the end: no longer needed, a preference; still needed, kept; another host's, untouched; a broken judge keeps it; freed on its preferred host a release clears, freed elsewhere it stands"
qreset
echo "  the requeue (S10) keeps the pin and the preference; the preferred host handing it back releases it"
cat > "$T/s12rq.py" <<'PY2'
import importlib.machinery, os
q = importlib.machinery.SourceFileLoader("dq", os.environ["QB"]).load_module()
out = []
for e in ({"prefer": "laptop", "host": ""}, {"prefer": "buildbox", "host": ""}, {"prefer": "", "host": "laptop"}):
    es = {"k": dict(e, id="1", state="running", running_on="laptop", claimed_at=1, session="s")}
    q.apply_op(es, {"op": "requeue", "key": "k", "host": "laptop", "at": 5, "cond": {"id": "1"}})
    x = es["k"]
    out.append("%s/%s/%s" % (x.get("host") or "-", x.get("prefer") or "-", x.get("prefer_off") or "-"))
print(" ".join(out))
PY2
check "$(QB="$QB" python3 "$T/s12rq.py")" "-/laptop/5 -/buildbox/- laptop/-/-" \
  "requeued by its preferred host: released; preferring another: kept; pinned: still pinned"
qreset
rm -f "$FEAT"

echo "S5: dispatch — --needs, the berth pick retired, no home"
check "$(sed -n '/^queue_dispatch() {/,/^}/p' "$B/dispatch" | grep -c 'needs:+--needs')" "1" "queue_dispatch passes --needs to the enqueue"
check "$(grep -c 'needs:+--needs "$needs"} ${arm_need:+--arm-need' "$B/dispatch")" "3" "  as do the fire-time enqueues (a one-shot's, a refusal's), each with the builder coin's --arm-need"
check "$(grep -c 'needs:+--needs' "$B/dispatch")" "6" "  and the builder coin's draw, its fresh check judging the run's own needs, and the resume road's two (resume-record, enqueue --resume; ask-resume-road S2)"
check "$(grep -c '<string>--needs</string>' "$B/dispatch")" "1" "  and a one-shot's plist carries it to its fire time"
BRN=claude/laptop/2026-10-29-dn
"$B/dispatch" $BRN --repo "$T/repo" --needs 'Feat Z' --dry-run > /dev/null 2> "$T/err"; check "$?" "2" "dispatch refuses a malformed need"
has "$T/err" "--needs takes lower-case feature names" "  saying how"
rm -f "$(cfg_own wharf-runs/queue-repo)"
"$B/dispatch" $BRN --repo "$T/repo" --needs feat-a --dry-run > /dev/null 2> "$T/err"
has "$T/err" "--needs ignored — no queue home here" "no queue home: the need is said and dropped"
# host-store: a brief's own `needs:` line joins --needs on a plain dispatch, not only pickup seed's road
nbrief() {   # TOPIC NEEDS-LINE: a branch in $T/repo whose brief opens with a `---` block holding that needs: line
  git -C "$T/repo" checkout -q -b "claude/laptop/2026-11-30-$1" main
  mkdir -p "$T/repo/docs/handoff"; printf -- '---\nneeds: %s\n---\n# %s brief\n' "$2" "$1" > "$T/repo/docs/handoff/2026-11-30-$1.md"
  git -C "$T/repo" add docs; git -C "$T/repo" commit -qm "seed: $1"; git -C "$T/repo" checkout -q main
}
nbrief bn 'Feat-B, feat-a'; nbrief bnbad 'feat-b, Bad Name!'
"$B/dispatch" claude/laptop/2026-11-30-bn --repo "$T/repo" --dry-run > /dev/null 2> "$T/err"
has "$T/err" "--needs ignored — no queue home here" "a brief's needs: line with no typed --needs: it reaches --needs (said and dropped here, with no queue home)"
"$B/dispatch" claude/laptop/2026-11-30-bnbad --repo "$T/repo" --dry-run > /dev/null 2> "$T/err"; check "$?" "2" "a brief whose needs: line is not names: refused, never routed to any host"
has "$T/err" "its needs: line (feat-b, bad name!) is not lower-case feature names" "  saying which line"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
"$B/dispatch" claude/laptop/2026-11-30-bnbad --repo "$T/repo" --dry-run > /dev/null 2>&1; check "$?" "2" "  with a queue home too"
# a fired one-shot reads the brief before the cleanup trap: its refusal removes its own plist (codex_refuse's road)
FL=org.example.claude.dispatch.bnbad.t1; mkdir -p "$JD"; : > "$JD/$FL.plist"
DISPATCH_LABEL=$FL "$B/dispatch" claude/laptop/2026-11-30-bnbad --repo "$T/repo" > /dev/null 2> "$T/err"; check "$?" "2" "a fired one-shot whose brief's needs: line is not names: refused…"
has "$T/err" "its needs: line (feat-b, bad name!)" "  …on that line"
check "$([ -e "$JD/$FL.plist" ] && echo kept || echo gone)" "gone" "  …and its plist removed, so no job fires it again"
# check-inline-isolated: a brief that is not valid UTF-8 lost its needs: line without a word where the locale decodes
# strictly; it is refused by that cause, on every locale
git -C "$T/repo" checkout -q -b claude/laptop/2026-11-30-bnlatin main; mkdir -p "$T/repo/docs/handoff"
printf -- '---\nneeds: feat-a\n---\n# A caf\351 brief\n' > "$T/repo/docs/handoff/2026-11-30-bnlatin.md"
git -C "$T/repo" add docs; git -C "$T/repo" commit -qm "seed: bnlatin"; git -C "$T/repo" checkout -q main
for loc in en_US.UTF-8 C; do
  LC_ALL=$loc "$B/dispatch" claude/laptop/2026-11-30-bnlatin --repo "$T/repo" --dry-run > /dev/null 2> "$T/err"; check "$?" "2" "a brief that is not valid UTF-8, under $loc: refused, its needs: line never dropped"
  has "$T/err" "brief docs/handoff/2026-11-30-bnlatin.md is not valid UTF-8" "  by that cause"
done
FL=org.example.claude.dispatch.bnlatin.t1; : > "$JD/$FL.plist"
DISPATCH_LABEL=$FL "$B/dispatch" claude/laptop/2026-11-30-bnlatin --repo "$T/repo" > "$T/out" 2> "$T/err"; check "$?" "2" "  a fired one-shot too"
has "$T/out" "FAILED: refused for good, its brief docs/handoff/2026-11-30-bnlatin.md is not valid UTF-8" "  …its log says so, for good"
check "$([ -e "$JD/$FL.plist" ] && echo kept || echo gone)" "gone" "  …and its plist removed"
# a needs: line that is not names, holding a character the locale cannot print: refused still, never lost at the print
nbrief bndash "$(printf 'feat\342\200\223a')"
for loc in en_US.ISO8859-1 en_US.UTF-8; do   # a host without the first runs it under C
  LC_ALL=$loc "$B/dispatch" claude/laptop/2026-11-30-bndash --repo "$T/repo" --dry-run > /dev/null 2> "$T/err"; check "$?" "2" "a needs: line with an en dash, under $loc: refused"
  has "$T/err" 'its needs: line (feat\u2013a) is not lower-case feature names' "  the character escaped"
done
# queue-stability P9: a claimed run whose brief names needs its entry lacks (a brief written after the put) has the
# queue write them and judge this host by them; not met, the claim goes back, a wait. A stand-in queue says the verdict
cat > "$T/bnq" <<'PY'
import os, sys
with open(os.environ["BNQ_CALLS"], "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\n")
if sys.argv[1:2] == ["brief-needs"]:
    print("queue %s: laptop lacks feat-b" % sys.argv[2])
    sys.exit(3)
if sys.argv[1:2] == ["refused"]:
    print("queue %s: %s" % (sys.argv[2], os.environ.get("BNQ_SAID", "queued")))
if sys.argv[1:2] == ["home"]:
    print("a stand-in home")
PY
export BNQ_CALLS="$T/bnq.calls"; : > "$T/bnq.calls"
FL=org.example.claude.dispatch.bnlatin.q1; : > "$JD/$FL.plist"
DISPATCH_QUEUE_BIN="$T/bnq" DISPATCH_LABEL=$FL "$B/dispatch" claude/laptop/2026-11-30-bnlatin --repo "$T/repo" --from-queue fleet:repo--bnlatin > "$T/out" 2> "$T/err"
check "$?" "2" "a claimed run whose brief is not valid UTF-8: refused…"
has "$T/bnq.calls" "failed fleet:repo--bnlatin --label $FL --why FAILED: refused for good, its brief docs/handoff/2026-11-30-bnlatin.md is not valid UTF-8 --cls job --code refused-for-good" "  …and its entry ended here, the job's fault: no other host tries it"
check "$([ -e "$JD/$FL.plist" ] && echo kept || echo gone)" "gone" "  …its plist removed"
: > "$T/bnq.calls"
# this host's copy is the bad one and origin's next commit mends it: a claimed run reads origin's, never ends the entry
# on the old copy; what only origin can tell (silent, no such branch) is the launch's to say
BLB=claude/laptop/2026-11-30-bnmend; BLF=docs/handoff/2026-11-30-bnmend.md
git init -q --bare "$T/borigin.git"; git clone -q "$T/repo" "$T/brepo" 2>/dev/null; git -C "$T/brepo" remote set-url origin "$T/borigin.git"
git -C "$T/brepo" checkout -q -b $BLB; mkdir -p "$T/brepo/docs/handoff"
printf -- '---\nneeds: feat-a\n---\n# A caf\351 brief\n' > "$T/brepo/$BLF"
git -C "$T/brepo" add docs; git -C "$T/brepo" -c user.email=t@t -c user.name=t commit -qm "seed: bnmend"; BLBAD=$(git -C "$T/brepo" rev-parse HEAD)
printf -- '---\nneeds: feat-a, feat-b\n---\n# A cafe brief\n' > "$T/brepo/$BLF"
git -C "$T/brepo" -c user.email=t@t -c user.name=t commit -qam "the brief as UTF-8"
git --git-dir="$T/brepo/.git" send-pack "$T/borigin.git" "HEAD:refs/heads/$BLB" >/dev/null 2>&1
git -C "$T/brepo" checkout -q --detach; git -C "$T/brepo" update-ref "refs/heads/$BLB" "$BLBAD"
FL=org.example.claude.dispatch.bnmend.q1; : > "$JD/$FL.plist"
DISPATCH_QUEUE_BIN="$T/bnq" DISPATCH_LABEL=$FL "$B/dispatch" $BLB --repo "$T/brepo" --from-queue fleet:brepo--bnmend > "$T/out" 2> "$T/err"
has "$T/bnq.calls" "brief-needs fleet:brepo--bnmend --label $FL --needs feat-a,feat-b" "a claimed run on a host whose copy of the brief is the bad one: the needs are read from origin's mended copy…"
hasnt "$T/bnq.calls" "failed fleet:brepo--bnmend" "  …and the entry is not ended on the old one"
# bnclaim [<checkout>]: the claimed run again (in $T/brepo unless named), its queue words and logs fresh
bnclaim() {
  : > "$T/bnq.calls"; : > "$JD/$FL.plist"
  DISPATCH_QUEUE_BIN="$T/bnq" DISPATCH_LABEL=$FL "$B/dispatch" $BLB --repo "$T/${1:-brepo}" --from-queue fleet:brepo--bnmend > "$T/out" 2> "$T/err"
}
BLREF=refs/remotes/origin/$BLB; BLGOOD=$(git -C "$T/brepo" rev-parse "$BLREF")
# origin's copy was amended, not added to: this host's has diverged from it, and the launch settles that
BLAMEND=$(git -C "$T/brepo" -c user.email=t@t -c user.name=t commit-tree -p "$BLBAD^" -m "seed: bnmend, amended" "$BLGOOD^{tree}")
git -C "$T/brepo" push -q -f origin "$BLAMEND:refs/heads/$BLB" >/dev/null 2>&1; bnclaim
has "$T/bnq.calls" "brief-needs fleet:brepo--bnmend --label $FL --needs feat-a,feat-b" "  origin's copy amended, so this host's diverged: origin's is judged still"
# no local branch, and a tracking ref from before the mend
git -C "$T/brepo" update-ref -d "refs/heads/$BLB"; git -C "$T/brepo" update-ref "$BLREF" "$BLBAD"; bnclaim
has "$T/bnq.calls" "brief-needs fleet:brepo--bnmend --label $FL --needs feat-a,feat-b" "  no local branch and an old tracking ref: fetched, then judged"
# a local copy ahead of origin's is the newest there is: judged itself
git -C "$T/brepo" push -q -f origin "$BLBAD^:refs/heads/$BLB" >/dev/null 2>&1; git -C "$T/brepo" update-ref "refs/heads/$BLB" "$BLBAD"; bnclaim
check "$?:$(grep -c -- '--cls job --code refused-for-good' "$T/bnq.calls")" "2:1" "  a bad copy ahead of origin's: refused for good"
# a typed dispatch from a checkout that has not fetched the mend
BLAT=$(python3 -I -B -c 'import datetime as d; print((d.datetime.now() + d.timedelta(days=30)).strftime("%Y-%m-%d 04:10"))')   # launchd takes no year ahead
git -C "$T/brepo" push -q -f origin "$BLGOOD:refs/heads/$BLB" >/dev/null 2>&1; git -C "$T/brepo" update-ref "$BLREF" "$BLBAD"
DISPATCH_QUEUE_BIN="$T/bnq" "$B/dispatch" $BLB --repo "$T/brepo" --dry-run > "$T/out" 2> "$T/err"; check "$?" "2" "  a typed dry run fetches nothing: refused…"
has "$T/err" "where its copy is mended already, git fetch first" "    saying that origin's copy may be newer"
check "$(git -C "$T/brepo" rev-parse "$BLREF")" "$BLBAD" "    …the tracking ref as it was"
DISPATCH_QUEUE_BIN="$T/bnq" "$B/dispatch" $BLB --repo "$T/brepo" --at "$BLAT" > "$T/out" 2> "$T/err"
check "$?:$(git -C "$T/brepo" rev-parse "$BLREF")" "0:$BLGOOD" "  a typed dispatch fetches the mend and is taken"
hasnt "$T/err" "not valid UTF-8" "    …with no word of the old copy"
rm_own "$JD"/*bnmend*.plist
# bnclone <name> [<tip>]: a checkout of its own whose copy of the brief is the bad one, and its own origin, which holds the
# branch at <tip>, or lacks it
bnclone() {
  git init -q --bare "$T/$1.git"; git clone -q "$T/brepo" "$T/$1" 2>/dev/null; git -C "$T/$1" remote set-url origin "$T/$1.git"
  git -C "$T/$1" update-ref "refs/heads/$BLB" "$BLBAD"; git -C "$T/$1" update-ref "$BLREF" "$BLBAD"
  git -C "$T/$1" push -q origin "refs/remotes/origin/main:refs/heads/main" ${2:+"$2:refs/heads/$BLB"} >/dev/null 2>&1
}
# origin answers that it lacks the branch: a typed refusal says nothing of a copy there that may be newer
bnclone bnlack
"$B/dispatch" $BLB --repo "$T/bnlack" --at "$BLAT" > "$T/out" 2> "$T/err"
check "$?:$(grep -c 'not valid UTF-8' "$T/err"):$(grep -c 'origin was not read' "$T/err")" "2:1:0" "  a typed dispatch of a bad brief on a branch origin lacks: refused, with no hint to fetch"
# origin fails the fetch at the brief read alone and answers the launch's: the launch judges the brief it brought
BLGIT=$(command -v git); mkdir -p "$T/flakygit"
printf '#!/bin/bash\ncase " $* " in *" fetch -q origin +refs/heads/%s:"*) echo "fatal: unable to access origin" >&2; exit 128;; esac\nexec "%s" "$@"\n' \
  "$BLB" "$BLGIT" > "$T/flakygit/git"; chmod +x "$T/flakygit/git"
bnclone bnback "$BLGOOD"; bnpath=$PATH; PATH="$T/flakygit:$PATH"; bnclaim bnback; PATH=$bnpath
has "$T/bnq.calls" "brief-needs fleet:brepo--bnmend --label $FL --needs feat-a,feat-b" "  origin back by the launch's fetch: the mended brief's needs are judged there…"
has "$T/bnq.calls" "--cls wait --code brief-needs" "    …and the claim handed back as one read in time is, a wait"
bnclone bnbad "$BLBAD"; PATH="$T/flakygit:$PATH"; bnclaim bnbad; PATH=$bnpath
has "$T/bnq.calls" "is not valid UTF-8; not running --cls job --code refused-for-good" "  …and where the tip is as bad as this host's copy, ended by that cause"
# a clone whose only remote is not named origin was never asked: the launch's fetch says so, this host's failure
bnclone bnup "$BLGOOD"; git -C "$T/bnup" remote rename origin upstream; bnclaim bnup
check "$(grep -c -- '--cls host --code fetch' "$T/bnq.calls"):$(grep -c 'refused-for-good' "$T/bnq.calls")" "1:0" "  no remote named origin: this host's failure, never the job's end"
# late_needs for a one-shot, its own calls stood in: names it cannot judge end it where a queue home did not take it, and
# are ignored with no home, as typed ones are; no claim, so the queue is never asked
printf 'print("met")\n' > "$T/bnmet"
bnlate() {   # <commit> <queue_on's exit> [<the claim's entry>]
  (eval "$(sed -n '/^needs_read() {/,/^}/p; /^read_afters() {/,/^}/p; /^needs_chrome() {/,/^}/p; /^late_needs() {/,/^}/p' "$B/dispatch")"
   bnhome=$2; queue_on() { return "$bnhome"; }; set_fail_class() { printf '%s/%s ' "$1" "$2"; }
   git -C "$T/bnlack" checkout -q --detach "$1"; wt="$T/bnlack"; brief_re='bnmend[.]md$'; brief_unread=1; fromq=${3:-}; Q="$T/bnmet"
   here="$(cd "$B/.." && pwd)"; repo=$wt; branch=$BLB; needs=feat-z; afters=(); brief_afters=(); brief_named=(); tools=(t); chrome=()
   chain=(A=1 DISPATCH_NEEDS=feat-z); qctx=(--x)
   late_needs; echo "runs"; [ -z "$fromq" ] || echo "$needs|${brief_afters[*]}|${chrome[*]}|${#tools[@]} tools|${chain[*]}")
}
check "$(bnlate "$BLGOOD" 1)" "== its brief's needs: line (feat-a,feat-b) ignored: no queue home here (wharf-runs/queue-repo)
runs" "  a one-shot, origin back, no queue home: the mended brief runs"
check "$(bnlate "$BLGOOD" 0 | cut -c1-24)" "host/queue-unread FAILED" "    …a queue home that did not take it: needs that cannot be judged end it"
check "$(bnlate "$BLBAD" 1 | cut -c1-32)" "job/refused-for-good FAILED: ref" "    …a bad brief on the tip: refused for good"
git -C "$T/bnlack" checkout -q --detach "$BLGOOD"
printf -- '---\nneeds: chrome\n---\n# A cafe brief\nAfter: claude/laptop/2026-11-29-first\n' > "$T/bnlack/$BLF"
git -C "$T/bnlack" -c user.email=t@t -c user.name=t commit -qam "the brief asks for more"; BLMORE=$(git -C "$T/bnlack" rev-parse HEAD)
check "$(bnlate "$BLMORE" 0 fleet:x)" "runs
chrome,feat-z|claude/laptop/2026-11-29-first|--chrome|2 tools|A=1 DISPATCH_NEEDS=chrome,feat-z" "  a claim whose needs are met: they are the run's (its Chrome flag too), and the After: line is read"
# origin lacks the branch, or is silent: nothing is judged here, and the launch's own words end the run or hand it back
git -C "$T/brepo" push -q origin ":refs/heads/$BLB" >/dev/null 2>&1; git -C "$T/brepo" update-ref "refs/heads/$BLB" "$BLBAD"; bnclaim
has "$T/bnq.calls" "failed fleet:brepo--bnmend --label $FL --why FAILED: $BLB is not on origin --cls job --code no-branch" "  a branch origin says it lacks: ended by that cause, the job's"
git -C "$T/brepo" remote set-url origin "$T/no-such-borigin.git"; git -C "$T/brepo" update-ref "$BLREF" "$BLBAD"; bnclaim
has "$T/bnq.calls" "--cls host --code fetch" "  origin silent: the failure is this host's…"
hasnt "$T/bnq.calls" "refused-for-good" "  …never the job's end on a copy that may be old"
# a one-shot met by a silent origin enters the queue, as one with a good brief does: any host may take it
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"; : > "$T/bnq.calls"; : > "$JD/$FL.plist"
DISPATCH_QUEUE_BIN="$T/bnq" DISPATCH_LABEL=$FL "$B/dispatch" $BLB --repo "$T/brepo" > "$T/out" 2> "$T/err"
has "$T/bnq.calls" "enqueue --repo $T/brepo --branch $BLB" "  a one-shot met by a silent origin is put in the queue, not lost"
check "$(cat "$T/out" "$T/err" | grep -c 'its needs: line was not read')" "1" "    …and says that the brief's needs: line was not read"
rm -f "$(cfg_own wharf-runs/queue-repo)"
# forge none on main beside an origin: nothing is fetched and the local brief is the run's, so the bad one ends it
BLMAIN=$(git -C "$T/brepo" rev-parse refs/heads/main)
git -C "$T/brepo" checkout -q main; mkdir -p "$T/brepo/.claude"; echo '{"forge": "none"}' > "$T/brepo/.claude/workflow.json"
git -C "$T/brepo" add -f .claude/workflow.json; git -C "$T/brepo" -c user.email=t@t -c user.name=t commit -qm "forge none"
git -C "$T/brepo" update-ref refs/remotes/origin/main refs/heads/main
bnclaim; check "$?:$(grep -c -- '--cls job --code refused-for-good' "$T/bnq.calls")" "2:1" "  forge none beside a silent origin: refused for good, by the local brief alone"
git -C "$T/brepo" checkout -q --detach; git -C "$T/brepo" update-ref refs/heads/main "$BLMAIN"
: > "$T/bnq.calls"
FL=org.example.claude.dispatch.bn.q1; : > "$JD/$FL.plist"
DISPATCH_QUEUE_BIN="$T/bnq" DISPATCH_LABEL=$FL "$B/dispatch" claude/laptop/2026-11-30-bn --repo "$T/repo" --from-queue fleet:repo--bn > "$T/out" 2> "$T/err"
check "$?" "1" "P9: a claimed run whose brief's needs this host does not meet: not run…"
has "$T/bnq.calls" "brief-needs fleet:repo--bn --label $FL --needs feat-a,feat-b" "  …the brief's names given to the queue for its entry, judged there"
has "$T/bnq.calls" "refused fleet:repo--bn --label $FL --why its brief's needs: line (feat-a,feat-b) is not met here: laptop lacks feat-b --cls wait --code brief-needs" "  …and the claim handed back, a wait"
has "$T/out" "queued again: its brief's needs: line (feat-a,feat-b) is not met here" "  …said"
check "$(python3 -c '
import json, sys
print([(r["event"], r["store"], r.get("outcome"), r.get("gate")) for r in map(json.loads, open(sys.argv[1])) if r["branch"].endswith("-bn")])' "$HOME"/Library/Logs/claude-weekly/attempts.jsonl)" \
  "[('attempt', 'fleet', None, None), ('failed', 'fleet', 'refused', 'brief-needs')]" "  …and its try's receipts, a refusal before its log opened (queue-root-cause S18)"
check "$([ -e "$JD/$FL.plist" ] && echo kept || echo gone)" "gone" "  …its plist removed"
BNQ_SAID=moved DISPATCH_QUEUE_BIN="$T/bnq" DISPATCH_LABEL=$FL "$B/dispatch" claude/laptop/2026-11-30-bn --repo "$T/repo" --from-queue fleet:repo--bn > "$T/out" 2> "$T/err"
hasnt "$T/out" "queued again" "  a hand-back the queue answers \`moved\`: never said queued again…"
has "$T/out" "the queue did not take it back (queue fleet:repo--bn: moved)" "  …but what the queue said"
: > "$T/bnq.calls"
DISPATCH_QUEUE_BIN="$T/bnq" "$B/dispatch" claude/laptop/2026-11-30-bn --repo "$T/repo" --dry-run > /dev/null 2>&1
hasnt "$T/bnq.calls" "brief-needs" "  a put reads no such verdict: its enqueue judges the needs"
WEEKLY_RUN=t "$B/dispatch" claude/laptop/2026-10-27-wk --repo "$T/repo" --at reset --if-room --needs feat-a > /dev/null 2> "$T/err"
check "$?:$(grep -c 'under WEEKLY_RUN=t only' "$T/err")" "2:1" "WEEKLY_RUN refuses the one shape with --needs"
rm -f "$FEAT"

# ---- S10(c): the watcher's sleep notice — powerlib's stand-in (DISPATCH_POWER_FAKE) for the OS ----------------
# Two watchers of one Mac: each loads dispatch-rc and runs watch() with its loop stood in; the loop says it is
# ready, then "its run ends" once its watcher has acknowledged the sleep. The requeue is a stand-in that notes its
# words and environment and takes 2 s, past the 0.5 s hold, so a watcher that returned at its run's end would
# return before it.
qreset
mkdir -p "$T/pw"; rm -f "$T/pw"/*
cat > "$T/rqstub" <<EOF
#!/bin/sh
echo "\$* locked=\${DISPATCH_REQUEUE_LOCKED:-} unattended=\${REGATTA_UNATTENDED:-\${CLAUDE_UNATTENDED:-none}}" >> "$T/pw/calls"
sleep 2
echo done >> "$T/pw/done"
EOF
chmod +x "$T/rqstub"
cat > "$T/pw.py" <<'PYPW'
import importlib.machinery as m, importlib.util as u, os, sys, time
l = m.SourceFileLoader("rc", sys.argv[1]); rc = u.module_from_spec(u.spec_from_loader("rc", l)); l.exec_module(rc)
d = sys.argv[2]
rc.load = lambda p: {"session": "s-pw"}
rc.save = lambda p, st: None
rc.hold_awake = lambda want: None
def loop(path, st, start, busy, started):
    open(os.path.join(d, "ready.%d" % os.getpid()), "w").close()
    while not os.path.exists(os.path.join(d, "ack.%d" % os.getpid())):
        time.sleep(0.1)
    return 0   # its run ended: the requeue ended it
rc.watch_loop = loop
rc.watch(d + ".run")   # never a bare name: watch() locks <path>.finish.lock, which would land in the caller's folder
print("returned done=%s" % os.path.exists(os.path.join(d, "done")))
PYPW
pw() { DISPATCH_POWER_FAKE="$T/pw" DISPATCH_REQUEUE_BIN="$T/rqstub" DISPATCH_REQUEUE_ACK_S=0.5 CLAUDE_UNATTENDED=dispatch REGATTA_UNATTENDED=dispatch \
       python3 "$T/pw.py" "$B/dispatch-rc" "$T/pw" > "$T/pw/out.$1" 2>&1; }
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
pw a & pa=$!; pw b & pb=$!
for _ in $(seq 1 100); do [ "$(ls "$T/pw"/ready.* 2>/dev/null | wc -l | tr -d ' ')" = 2 ] && break; sleep 0.1; done
touch "$T/pw/willsleep.1"
wait $pa $pb
check "$(wc -l < "$T/pw/calls" | tr -d ' ')" "1" "S10(c) a sleep notice: one watcher of the Mac runs the requeue…"
check "$(cat "$T/pw/calls")" "--requeue --all --why lid locked=1 unattended=none" "  …--requeue --all --why lid, the lock its own, no unattended mark carried"
check "$(ls "$T/pw"/ack.* | wc -l | tr -d ' ')" "2" "  …both watchers acknowledge the sleep (the other at once)"
check "$(grep -l 'going to sleep: --requeue' "$T/pw"/out.a "$T/pw"/out.b | xargs grep -h '^returned')" "returned done=True" \
  "  …and the one that runs it does not return before it ends, though its own run ended at the acknowledgement"
grep -q 'still going after 0 s: acknowledging the sleep' "$T/pw"/out.a "$T/pw"/out.b && r=ok || r="$(cat "$T/pw"/out.a "$T/pw"/out.b)"
check "$r" ok "  …a requeue past the hold: the sleep is acknowledged, the requeue goes on"
rm -f "$(cfg_own wharf-runs/queue-repo)"; rm -f "$T/pw"/*; pw c & pc=$!
for _ in $(seq 1 50); do ls "$T/pw"/ready.* > /dev/null 2>&1 && break; sleep 0.1; done
touch "$T/pw/willsleep.2"; sleep 1
for r in "$T/pw"/ready.*; do touch "$T/pw/ack.${r##*.}"; done   # the watcher's own pid (its ready file's): no notice acknowledged it
wait $pc
check "$([ -f "$T/pw/calls" ] && echo ran || echo none)" "none" "  with no queue home, no sleep notice is taken: nothing to hand a run to"

# the Linux road (linux-power-noise, 2026-11-01): no IOKit off macOS, so no exception's name in the run log, and one
# plain line each for the sleep notice and for caffeinate; DISPATCH_POWER_OS stands in for sys.platform.
# powerlib._iokit is a recorder that fails as IOKit did on the node, so a road that falls through to it shows, and a
# Mac under test never registers for real; caffeinate's absence is a stand-in of shutil.which, never an emptied PATH
cat > "$T/pwos.py" <<'PYOS'
import importlib.machinery as m, importlib.util as u, os, sys
sys.path.insert(0, os.path.dirname(sys.argv[1]))
import powerlib
iokit = []
def fake_iokit(cb, say):
    iokit.append(1)
    raise AttributeError("python3: undefined symbol: IORegisterForSystemPower")
powerlib._iokit = fake_iokit
l = m.SourceFileLoader("rc", sys.argv[1]); rc = u.module_from_spec(u.spec_from_loader("rc", l)); l.exec_module(rc)
rc.queue_home_set = lambda: True
# off macOS a caffeinate is on PATH (Ubuntu's caffeine package has one) and must not be run; on a Mac there is none
have = os.environ.get("DISPATCH_TEST_HAVE_CAFFEINATE")   # a Mac that has one: it is started once, and stopped when the run idles
rc.shutil.which = lambda n: "/usr/bin/caffeinate" if have or not os.environ["DISPATCH_POWER_OS"].lower().startswith("darwin") else None
popen, ended = [], []
class Held:   # a caffeinate that is running: poll() None until terminate()
    def __init__(self, argv, **k): popen.append(argv); self.up = True
    def poll(self): return None if self.up else 0
    def terminate(self): self.up = False; ended.append(1)
rc.subprocess.Popen = Held
print("stop=%s iokit=%d" % (rc.power_start(), len(iokit)))
rc.hold_awake(True); rc.hold_awake(True)
rc.hold_awake(False); rc.hold_awake(True)
print("popen=%d ended=%d" % (len(popen), len(ended)), popen[0] if popen else "")
PYOS
PY3="$(command -v python3)"
DISPATCH_POWER_OS=Linux "$PY3" "$T/pwos.py" "$B/dispatch-rc" > "$T/lx" 2>&1
check "$(grep -c 'power: no sleep notice off macOS' "$T/lx"):$(grep -c 'stop=None iokit=0' "$T/lx")" "1:1" "Linux: the sleep notice says plainly it is not taken, never reaches IOKit, and returns no listener"
check "$(grep -c 'caffeinate: not used off macOS' "$T/lx"):$(grep -c 'popen=0 ended=0' "$T/lx")" "1:1" "  …caffeinate says so once, though asked three times (idle between), and a caffeinate of another make on PATH is never run"
check "$(grep -ciE 'Error|undefined symbol|IORegister' "$T/lx")" "0" "  …and no exception's name or IOKit symbol reaches the log"
DISPATCH_POWER_OS=Darwin "$PY3" "$T/pwos.py" "$B/dispatch-rc" > "$T/mac" 2>&1
check "$(grep -c 'stop=None iokit=1' "$T/mac")" "1" "macOS: the sleep notice still goes to IOKit"
check "$(grep -c 'power: no sleep notice here (AttributeError: python3: undefined symbol' "$T/mac")" "1" "  …and its failure keeps the old line"
check "$(grep -c 'caffeinate: none on this host; nothing holds sleep off (a host that sleeps may pause the run)' "$T/mac"):$(grep -c 'popen=0 ended=0' "$T/mac")" "1:1" "  …and a Mac without caffeinate keeps its old line"
DISPATCH_TEST_HAVE_CAFFEINATE=1 DISPATCH_POWER_OS=Darwin "$PY3" "$T/pwos.py" "$B/dispatch-rc" > "$T/mac3" 2>&1
check "$(grep -c "popen=2 ended=1 \['caffeinate', '-i', '-w'" "$T/mac3")" "1" "  …a Mac with caffeinate starts it with -i -w, ends it at idle and starts it again at busy"
DISPATCH_POWER_OS=DARWIN "$PY3" "$T/pwos.py" "$B/dispatch-rc" > "$T/mac2" 2>&1
check "$(grep -c 'stop=None iokit=1' "$T/mac2")" "1" "  …the OS name is read case-blind (a stand-in copied from OSTYPE or typed in capitals)"

# a powerlib that will not load (a fast-forward rewriting it under a live watcher): power_start says so once and
# returns no listener, never an exception out of the watcher
mkdir -p "$T/badlib"; printf 'def listen(:\n' > "$T/badlib/powerlib.py"
cat > "$T/pwbad.py" <<'PYBAD'
import importlib.machinery as m, importlib.util as u, os, sys
l = m.SourceFileLoader("rc", sys.argv[1]); rc = u.module_from_spec(u.spec_from_loader("rc", l)); l.exec_module(rc)
rc.HERE = sys.argv[2]; rc.queue_home_set = lambda: True
sys.modules.pop("powerlib", None)
print("stop=%s" % rc.power_start())
PYBAD
"$PY3" "$T/pwbad.py" "$B/dispatch-rc" "$T/badlib" > "$T/bad" 2>&1
check "$(grep -c 'power: powerlib does not load (SyntaxError' "$T/bad"):$(grep -c 'stop=None' "$T/bad"):$(grep -c Traceback "$T/bad")" "1:1:0" "a powerlib that will not parse: one line, no listener, no traceback out of the watcher"

# ---- S10(g): a writes-only queue home, and no claim in a DarkWake ----------------------------------------------
qreset
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
printf 'studio:claim\nlaptop:writes\n' > "$(cfg_own wharf-runs/queue-mode)"
DISPATCH_HOST=laptop python3 "$QB" home > /dev/null; check "$?" "1" "S10(g) queue-mode writes: \`home\` says none, so dispatch enqueues nothing of this host's own"
DISPATCH_HOST=studio python3 "$QB" home > /dev/null; check "$?" "0" "  …another host's line keeps its home"
DISPATCH_HOST=laptop python3 "$QB" claim "${QC[@]}" > "$T/out" 2>&1
check "$(grep -c '"claim-skipped".*writes' "$QL")" "1" "  …it claims nothing"
DISPATCH_HOST=laptop python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "(queue-mode writes): 0 op(s) from the outbox written" "  …its sweep replays its outbox and judges no entry"
DISPATCH_HOST=laptop python3 "$QB" jobs "${QC[@]}" > /dev/null 2>&1
check "$([ -f "$LA/org.example.claude.queue-sweep.plist" ] && echo yes)" "yes" "  …and it still gets the sweep job, which replays a requeue owed since the sleep"
rm -f "$(cfg_own wharf-runs/queue-mode)"
printf '#!/bin/sh\necho "Current System Capabilities are: CPU Network "\necho "Current Power State: 4"\n' > "$T/pmset-dark"
printf '#!/bin/sh\necho "Current System Capabilities are: CPU Graphics Audio Network "\n' > "$T/pmset-awake"
chmod +x "$T/pmset-dark" "$T/pmset-awake"
: > "$QL"; DISPATCH_PMSET="$T/pmset-dark" python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1
check "$(grep -c '"claim-skipped".*DarkWake' "$QL")" "1" "  no host claims in a DarkWake (pmset's capabilities lack Graphics)"
: > "$QL"; DISPATCH_PMSET="$T/pmset-awake" python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1
check "$(grep -c '"claim-skipped"' "$QL")" "0" "  …and claims as before once fully awake"
echo "confidential-reach S6: the claim judges a spawn again, on the claiming host"
qreset; rm_own "$HL/Caches/run-seed/queue-local"
# the projects folder as the core reads it under this suite's HOME (common.PROJECTS): scope node's checkout
PJ=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import core_path; core_path.require(); import common; print(common.PROJECTS)' "$B/../lib")
git init -q "$PJ/k"
printf '{"repos": {"k": {}}, "scopes": {"node": {"repos": ["k"], "confidential": true}}}\n' > "$T/reg-node.json"
printf '{"repos": ' > "$T/reg-torn.json"
NM="confidential:$(printf node | shasum -a 256 | cut -c1-8)"
spawnbr() {   # TOPIC JUDGE: a seed branch in $T/repo whose .review, origin node's marker, says JUDGE of its brief
  local b="claude/laptop/2026-10-28-$1" f="docs/handoff/2026-10-28-$1"
  git -C "$T/repo" checkout -q -b "$b" main
  mkdir -p "$T/repo/docs/handoff"; echo "# $1 brief" > "$T/repo/$f.md"
  printf '{"origin": "%s", "sha256": "%s", "scan": "clean", "judge": "%s"}\n' "$NM" "$(shasum -a 256 "$T/repo/$f.md" | cut -d' ' -f1)" "$2" > "$T/repo/$f.review"
  git -C "$T/repo" add docs; git -C "$T/repo" commit -qm "seed: $1"; git -C "$T/repo" checkout -q main
}
spawnbr s6ok clean; spawnbr s6leak leak
git -C "$T/repo" branch -q claude/laptop/2026-10-28-s6cwd main
git -C "$T/repo" branch -q claude/laptop/2026-10-28-s6open main
lget() { local f="$HL/Caches/run-seed/queue-local/$1/$(basename "$T/repo")--$2.json"; [ -f "$f" ] && python3 "$T/qget.py" "${@:3}" < "$f" 2>/dev/null; }
s6enq() { CLAUDE_REPOS_JSON="$T/reg-node.json" python3 "$QB" enqueue --repo "$T/repo" --branch "claude/laptop/2026-10-28-$1" "${QC[@]}" "${@:2}" > /dev/null; }
s6enq s6ok; s6enq s6leak; s6enq s6cwd --cwd "$PJ/k"
check "$(lget _spawn s6ok confined) $(lget _spawn s6leak confined) $(lget node s6cwd confined)" "True True True" "spawns queue node-local, confined: two with a .review, one asked from inside the node"
CLAUDE_REPOS_JSON="$T/reg-node.json" python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(lget _spawn s6ok state)" "claimed" "a spawn whose review vouches for its brief: claimed and started"
check "$(qplists | grep -c '\.s6ok\.')" "1" "  its job loaded"
check "$(lget _spawn s6leak state)" "" "a review that judged a leak: dropped, never left claimed nor handed back for an hourly retry (the landing review)"
check "$(qplists | grep -c '\.s6leak\.')" "0" "  no job"
check "$(grep -c '"card": "queue-failed".*s6leak' "$QL")" "1" "  a card says so, once"
check "$(lget node s6cwd state)" "" "an entry from inside the node whose branch carries no review: dropped too (no wait fixes it)"
has "$QL" "confidential-reach S6: " "  the queue's log says why (start-failed)"
check "$(grep 'confidential-reach S6' "$QL" | grep -ciE 'the next step waits for|nothing to do')" "0" "  never in the cap's waiting words"
qreset; rm_own "$HL/Caches/run-seed/queue-local"
# a torn registry at the claim: nothing is claimed — dispatch-queue S5's eligibility reads the berths from it
# (main since 2026-10-29) — so a spawn is never started, and waits as queued
s6enq s6open; s6enq s6ok
CLAUDE_REPOS_JSON="$T/reg-torn.json" python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(qget repo--s6open state)" "queued" "a torn registry at claim: an open entry waits too (S5's eligibility fails closed)"
check "$(lget _spawn s6ok state claimed_by)" "queued None" "  a spawn is never claimed nor started (fails closed)"
qreset; rm_own "$HL/Caches/run-seed/queue-local"
# the claiming host's own registry decides: one where the marker names no confidential scope refuses. The
# `_spawn` queue is this host's alone, so no other host's registry will read it back: dropped with a card,
# once, never handed back for an hourly retry for ever (S6's fourth landing review)
printf '{"repos": {"k": {}}, "scopes": {"node": {"repos": ["k"]}}}\n' > "$T/reg-open.json"
s6enq s6ok
CLAUDE_REPOS_JSON="$T/reg-open.json" python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(lget _spawn s6ok state)" "" "a claimer whose registry cannot read the origin back, in a host-local queue: dropped, never the enqueuer's word"
check "$(grep -c '"card": "queue-failed".*s6ok' "$QL")" "1" "  a card says so, once"
qreset; rm_own "$HL/Caches/run-seed/queue-local"
# a confidential scope whose `repos` is no list: route() refuses it as torn, before any entry is written, and a
# claim of an entry queued before it never crashes after its CAS (S6's fourth landing review)
printf '{"repos": {"k": {}}, "scopes": {"node": {"repos": 5, "confidential": true}}}\n' > "$T/reg-bad.json"
CLAUDE_REPOS_JSON="$T/reg-bad.json" python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-28-s6ok "${QC[@]}" > "$T/out" 2>&1; check "$?" "2" "a bad repos type at enqueue: refused, exit 2"
has "$T/out" "the scope registry (repos.json) is unreadable" "  as a torn registry"
check "$(ls "$HL/Caches/run-seed/queue-local" 2>/dev/null | tr '\n' ' '):$(qget repo--s6ok state)" ":" "  nothing queued"
s6enq s6ok
CLAUDE_REPOS_JSON="$T/reg-bad.json" python3 "$QB" claim "${QC[@]}" > "$T/out" 2>&1; check "$?" "0" "  a claim under it: no crash"
check "$(grep -c Traceback "$T/out")" "0" "  no traceback"
check "$(lget _spawn s6ok state claimed_by)" "queued None" "  the entry never claimed: the berths read the registry as unreadable first, before any claim is written"
qreset; rm_own "$HL/Caches/run-seed/queue-local"
# S6's fifth landing review, item 2: a caller in two scopes asking for a repo of only one sends a run out of the
# other — route() refuses it, as main's confined_refusal did, where `cs & rs` had queued it as the repo's own
git init -q "$PJ/sh"; git init -q "$PJ/k2"
printf '{"repos": {"k": {}, "k2": {}, "sh": {}}, "scopes": {"node": {"repos": ["k", "sh"], "confidential": true}, "node2": {"repos": ["k2", "sh"], "confidential": true}}}\n' > "$T/reg-two.json"
CLAUDE_REPOS_JSON="$T/reg-two.json" python3 "$QB" enqueue --repo "$PJ/k" --branch claude/laptop/2026-10-30-two --cwd "$PJ/sh" "${QC[@]}" > "$T/out" 2>&1
check "$?" "2" "item 2: a caller in a repo node and node2 share, for a repo of node alone: refused, exit 2"
has "$T/out" "a run asked from inside one confidential scope for a repo of another" "  saying why"
check "$(ls "$HL/Caches/run-seed/queue-local" 2>/dev/null | tr '\n' ' ')" "" "  nothing queued"
CLAUDE_REPOS_JSON="$T/reg-two.json" python3 "$QB" enqueue --repo "$PJ/sh" --branch claude/laptop/2026-10-30-shown --cwd "$PJ/sh" "${QC[@]}" > "$T/out" 2>&1
check "$?:$(ls "$HL/Caches/run-seed/queue-local/node" 2>/dev/null | grep -c '^sh--shown')" "0:1" "  the shared repo's own run from inside it: its node's queue, as before"
qreset; rm_own "$HL/Caches/run-seed/queue-local"
# the sixth review's first pass: the same caller for an OPEN repo — queued in node alone, its claim judged it as node's
# and never saw node2. Refused at enqueue, as dispatch's gate refuses it
CLAUDE_REPOS_JSON="$T/reg-two.json" python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-30-twoopen --cwd "$PJ/sh" "${QC[@]}" > "$T/out" 2>&1
check "$?" "2" "sixth review: a caller in two scopes, for an open repo: refused, exit 2"
has "$T/out" "from inside more than one confidential scope" "  saying why"
check "$(ls "$HL/Caches/run-seed/queue-local" 2>/dev/null | tr '\n' ' ')" "" "  nothing queued"
qreset; rm_own "$HL/Caches/run-seed/queue-local"
# the small list: a typed `dispatch-queue enqueue` reads the caller's session folder too, as dispatch does — a node
# session's `cd <open repo> && dispatch-queue enqueue` is still inside the node
QSD=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import core_path; core_path.require(); import common; print(common.Path.home() / ".claude" / "sessions")' "$B/../lib")
mkdir -p "$QSD"; printf '{"pid": 99995, "sessionId": "q-node-sess", "cwd": "%s", "updatedAt": 9}\n' "$PJ/k" > "$QSD/99995.json"
CLAUDE_CODE_SESSION_ID=q-node-sess CLAUDE_REPOS_JSON="$T/reg-node.json" python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-28-s6open --cwd "$T/repo" "${QC[@]}" > /dev/null 2>&1
check "$(lget node s6open confined)" "True" "a node session's typed enqueue from an open repo: queued in the node, confined (its session's folder read)"
rm -f "$QSD/99995.json"
qreset; rm_own "$HL/Caches/run-seed/queue-local"

echo "confidential-reach S6's landing review: the claim judges what an entry says, not what it was stored as"
lset() {   # SCOPE TOPIC FIELD VALUE: an entry as one queued before S6 stored it
  python3 -c 'import json, sys; p = sys.argv[1]; d = json.load(open(p)); d[sys.argv[2]] = json.loads(sys.argv[3]); json.dump(d, open(p, "w"))' \
    "$HL/Caches/run-seed/queue-local/$1/$(basename "$T/repo")--$2.json" "$3" "$4"
}
# an entry from inside the node for an open repo, queued before S6 (confined false): judged all the same
s6enq s6cwd --cwd "$PJ/k"; lset node s6cwd confined false
CLAUDE_REPOS_JSON="$T/reg-node.json" python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(lget node s6cwd state)" "" "S2: a node's entry for an open repo stored confined false (before S6), no review: judged and dropped"
check "$(qplists | grep -c '\.s6cwd\.')" "0" "  no job"
qreset; rm_own "$HL/Caches/run-seed/queue-local"
# a spawn's entry stored confined false whose branch carries a review that judged a leak: judged by its review
s6enq s6leak; lset _spawn s6leak confined false
CLAUDE_REPOS_JSON="$T/reg-node.json" python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(lget _spawn s6leak state)" "" "S2: an entry whose branch carries a .review is judged whatever its stored confined value"
qreset; rm_own "$HL/Caches/run-seed/queue-local"
# a --note from inside the node rides with the run unreviewed
s6enq s6ok --cwd "$PJ/k" --arg=--note --arg=from-the-node
CLAUDE_REPOS_JSON="$T/reg-node.json" python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(lget node s6ok state)" "" "S2: a node's entry to a reviewed spawn with a --note: dropped (the note was never reviewed)"
grep 'confidential-reach S6' "$QL" | tail -1 > "$T/last"; has "$T/last" "a --note from inside a confidential scope" "  saying why"
qreset; rm_own "$HL/Caches/run-seed/queue-local"
# the same reviewed spawn from inside the node, no note: its newest brief is the reviewed one — and, since S6's
# fifth landing review (item 5), the claim judges what a push would carry beyond the seed's files, which needs
# origin's refs: with none the claim cannot tell and hands the entry back; with them (as a clone has) it claims
s6enq s6ok --cwd "$PJ/k"
CLAUDE_REPOS_JSON="$T/reg-node.json" python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(lget node s6ok state)" "queued" "  without one, from inside the node, no origin refs to judge a push by: handed back, never claimed (item 5)"
git -C "$T/repo" update-ref refs/remotes/origin/main main
qreset; rm_own "$HL/Caches/run-seed/queue-local"   # a handed-back entry waits its hour: queued afresh
s6enq s6ok --cwd "$PJ/k"
CLAUDE_REPOS_JSON="$T/reg-node.json" python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(lget node s6ok state)" "claimed" "  with origin's refs: nothing beyond its seed's brief and review unpushed, claimed"
git -C "$T/repo" update-ref -d refs/remotes/origin/main
qreset; rm_own "$HL/Caches/run-seed/queue-local"
# S1: route() and the gate share the core's resolver: a caller in an unregistered repo a confidential glob takes
printf '{"repos": {"k": {}}, "scopes": {"node": {"repos": ["k", "gl*"], "confidential": true}}}\n' > "$T/reg-glob.json"
git init -q "$PJ/glq"
CLAUDE_REPOS_JSON="$T/reg-glob.json" python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-28-s6open --cwd "$PJ/glq" "${QC[@]}" > "$T/out"
has "$T/out" '"store": "local=node"' "S1: an enqueue from an unregistered repo a confidential glob takes queues in that node"
has "$T/out" '"confined": true' "  confined: a spawn, judged at claim"
check "$(qget repo--s6open state)" "" "  never the fleet ref"
qreset; rm_own "$HL/Caches/run-seed/queue-local"

echo "confidential-reach S6's third landing review: route() reads the caller first and the repo by its checkout; the drop is checked"
git init -q "$PJ/k2"
printf '{"repos": {"k": {}, "k2": {}}, "scopes": {"node": {"repos": ["k"], "confidential": true}, "node2": {"repos": ["k2"], "confidential": true}}}\n' > "$T/reg-two.json"
CLAUDE_REPOS_JSON="$T/reg-two.json" python3 "$QB" enqueue --repo "$PJ/k" --branch claude/laptop/2026-10-28-own --cwd "$PJ/k2" "${QC[@]}" > "$T/out" 2>&1; check "$?" "2" "from inside node2 for node's repo: refused, exit 2"
has "$T/out" "a run asked from inside one confidential scope for a repo of another" "  saying why"
check "$(ls "$HL/Caches/run-seed/queue-local" 2>/dev/null | tr '\n' ' ')" "" "  never queued in node's queue as if it were node's own run"
printf '{"repos": {"k": {}, "k2": {}}, "scopes": {"node": {"repos": ["k"], "confidential": true}, "node2": {"repos": ["k2", "k"], "confidential": true}}}\n' > "$T/reg-both.json"
CLAUDE_REPOS_JSON="$T/reg-both.json" python3 "$QB" enqueue --repo "$PJ/k" --branch claude/laptop/2026-10-28-own --cwd "$PJ/k2" "${QC[@]}" > "$T/out" 2>&1
has "$T/out" '"store": "local=node2"' "a repo in two scopes, asked from its second: that scope's own run, in its queue"
qreset; rm_own "$HL/Caches/run-seed/queue-local"
git clone -q "$T/repo" "$PJ/k/sub"
CLAUDE_REPOS_JSON="$T/reg-node.json" python3 "$QB" enqueue --repo "$PJ/k/sub" --branch claude/laptop/2026-10-28-s6open --cwd "$PJ/k" "${QC[@]}" > "$T/out" 2>&1; check "$?" "2" "a clone of an open repo nested in the node's folder: refused, never queued as the node's own"
has "$T/out" "its folder and its git checkout are not in the same confidential scopes" "  naming the split"
check "$(ls "$HL/Caches/run-seed/queue-local" 2>/dev/null | tr '\n' ' ')" "" "  nothing queued"
rm_own "$PJ/k/sub"
# item 6: a final refusal's drop checks its remove, catches a store that does not answer, and cards the
# entry as this claim holds it
cat > "$T/drop.py" <<'PY'
import argparse, importlib.machinery, sys
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
ctx = argparse.Namespace(host=None, cap=3, launchctl=sys.argv[2], prefix="org.example.claude", jobbin=sys.argv[3], rch="", event_at=None)
mode = sys.argv[4]
q.claim_refusal = lambda e, store=None: ("a stand-in refusal no wait fixes", True)
real = q.Local.do
def do(self, ops, why, defer=True):
    if why.startswith("drop ") and mode == "raise":
        raise q.Unreachable("the store did not answer")
    if why.startswith("drop ") and mode == "moved":
        return ["moved"]
    return real(self, ops, why, defer)
q.Local.do = do
print(len(q.claim(ctx)))
PY
for m in raise moved; do
  s6enq s6ok
  python3 "$T/drop.py" "$QB" "$T/launchctl" "$B/dispatch" "$m" > "$T/out" 2>&1; check "$?:$(cat "$T/out")" "0:0" "a drop whose remove is $m: the claim goes on, nothing started"
  check "$(lget _spawn s6ok state claimed_by)" "claimed laptop" "  the claim stands, for the claimer's sweep to return past its lease"
  check "$(grep -c '"drop-failed"' "$QL"):$(grep -c '"card": "queue-failed"' "$QL")" "1:0" "  said in the log, no card of a drop that never happened"
  qreset; rm_own "$HL/Caches/run-seed/queue-local"
done
s6enq s6ok
python3 "$T/drop.py" "$QB" "$T/launchctl" "$B/dispatch" ok > /dev/null 2>&1
check "$(lget _spawn s6ok state)" "" "a drop whose remove lands: the entry is gone"
check "$(python3 -c 'import json, re, sys; d = json.load(open(sys.argv[1])); print(any(k.endswith("#queue-failed") and re.fullmatch(r"queue-failed [0-9]+ .*", v) for k, v in d.items()))' "$HL/Caches/run-seed/queue/cards.json")" "True" \
  "  carded once, its mark this claim's (claimed_at), never the entry's before the claim"
qreset; rm_own "$HL/Caches/run-seed/queue-local"
# overhead-s7 D4-A: a build prepared for its landing has its brief and .review curated off the tip, and the intent ref
# (D2-C) names the source commit that holds them: its re-dispatch still queues as a spawn, and its claim keeps it
spawnbr s6prep clean
pb=claude/laptop/2026-10-28-s6prep
psrc=$(git -C "$T/repo" rev-parse "$pb")
git -C "$T/repo" checkout -q "$pb"
git -C "$T/repo" rm -q docs/handoff/2026-10-28-s6prep.md docs/handoff/2026-10-28-s6prep.review
git -C "$T/repo" commit -qm "Docs: remove the completed build brief"; git -C "$T/repo" checkout -q main
printf '{"receipt": {"branch": "%s", "tip": "%s", "raw": "%s", "brief_tip": "%s"}, "bundle": {}}\n' \
  "$pb" "$(git -C "$T/repo" rev-parse "$pb")" "$psrc" "$psrc" > "$T/intent.json"
pblob=$(git -C "$T/repo" hash-object -w "$T/intent.json")
ptree=$(printf '100644 blob %s\tintent.json\n' "$pblob" | git -C "$T/repo" mktree)
git -C "$T/repo" update-ref "refs/build-intent/$pb" "$(echo intent | git -C "$T/repo" commit-tree "$ptree")"
s6enq s6prep
check "$(lget _spawn s6prep confined)" "True" "overhead-s7 D4-A: a prepared spawn's re-dispatch, its .review curated off the tip: queued in local=_spawn"
check "$(qget repo--s6prep state)" "" "  never in the fleet queue"
CLAUDE_REPOS_JSON="$T/reg-node.json" python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(lget _spawn s6prep state)" "claimed" "  its claim judges the preparation's source commit: claimed, never dropped for want of a review"
qreset; rm_own "$HL/Caches/run-seed/queue-local"
# its next step's brief, written after the preparation took the .review away: on the bare tip it read as open (round 1's
# review), so it is a spawn still, never a fleet entry; its open claim judges the source the intent ref names, which
# holds the seed's .review, as main judged the seed whatever later briefs say (the D4-A round's build review)
git -C "$T/repo" checkout -q "$pb"; mkdir -p "$T/repo/docs/handoff"; echo "# next" > "$T/repo/docs/handoff/2026-10-29-s6prep.md"
git -C "$T/repo" add docs; git -C "$T/repo" commit -qm "next brief"; git -C "$T/repo" checkout -q main
s6enq s6prep
check "$(lget _spawn s6prep confined)$(qget repo--s6prep state)" "True" "  a next step's brief after preparation: still queued as a spawn, never in the fleet queue"
CLAUDE_REPOS_JSON="$T/reg-node.json" python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(lget _spawn s6prep state)" "claimed" "  …claimed on the preparation's source, never dropped for good"
check "$(grep -c '"card": "queue-failed".*s6prep' "$QL")" "0" "  …with no card"
git -C "$T/repo" update-ref -d "refs/build-intent/$pb"
qreset; rm_own "$HL/Caches/run-seed/queue-local"
s6enq s6prep
check "$(lget _spawn s6prep confined)$(qget repo--s6prep state)" "queued" "  with no preparation to read, the bare tip: the fleet queue, as before D4"
qreset; rm_own "$HL/Caches/run-seed/queue-local"
# the landing review's pick B: a worktree here whose preparation receipt will not read, its brief and .review curated
# off the tip and no intent ref: a spawn or an open run cannot be told, so the route waits, never the fleet ref
spawnbr s6bad clean
bb=claude/laptop/2026-10-28-s6bad
git -C "$T/repo" worktree add -q "$T/wt-s6bad" "$bb"
git -C "$T/wt-s6bad" rm -q docs/handoff/2026-10-28-s6bad.md docs/handoff/2026-10-28-s6bad.review
git -C "$T/wt-s6bad" commit -qm "Docs: remove the completed build brief"
brec="$(git -C "$T/wt-s6bad" rev-parse --absolute-git-dir)/claude/landing-ready.json"; mkdir -p "$(dirname "$brec")"
echo '{not json' > "$brec"
brc=0; s6enq s6bad 2> "$T/s6bad.err" || brc=$?
check "$brc $(lget _spawn s6bad state)$(qget repo--s6bad state)" "2 " "pick B: a prepared branch whose receipt here will not read: refused for now, in neither queue"
has "$T/s6bad.err" "the next step waits for a run to end" "  …in the cap's waiting words"
rm -f "$brec"
s6enq s6bad
check "$(qget repo--s6bad state)" "queued" "  with no receipt, the bare tip: the fleet queue, as before D4"
qreset; rm_own "$HL/Caches/run-seed/queue-local"

rm -f "$(cfg_own wharf-runs/queue-repo)"
# ---- S8: the kick roads (docs/dispatch-queue-kick-2026-10-25.md) -------------------------------------------------
# Every road is a stand-in: ssh, orca and the spacesheep press record their words and touch no host. The kick runs
# in this process (DISPATCH_KICK_SYNC) so its verdicts are read at once; kicks.jsonl is the record.
qreset
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
KJ="$HL/Logs/claude-weekly/kicks.jsonl"; KR="$(cfg_own wharf-runs/kick-roads)"; KD="$HL/Caches/run-seed/queue/kicks"
cat > "$T/ssh" <<EOF
#!/bin/sh
printf '%s\n' "\$*" >> "$T/ssh.calls"
exit 0
EOF
CN="$(basename "$(head -1 "$REGATTA_CONFIG/home")")"
cat > "$T/orca" <<EOF
#!/bin/sh
printf '%s\n' "\$*" >> "$T/orca.calls"
case "\$1 \$2" in
  "repo list") printf '{"ok":true,"result":{"repos":[{"path":"/peer/$CN"}]}}\n';;
  "terminal create") printf '{"ok":true,"result":{"terminal":{"handle":"term-1"}}}\n';;
  "terminal wait") printf '{"ok":true,"result":{"wait":{"satisfied":true,"exitCode":%s}}}\n' "\${ORCA_EXIT:-0}";;
  *) printf '{"ok":true,"result":{}}\n';;
esac
EOF
cat > "$T/press" <<EOF
#!/bin/sh
printf '%s\n' "\$*" >> "$T/press.calls"
exit \${PRESS_RC:-0}
EOF
chmod +x "$T/ssh" "$T/orca" "$T/press"
export DISPATCH_SSH="$T/ssh" DISPATCH_ORCA="$T/orca" DISPATCH_SHEEP_PRESS="$T/press" DISPATCH_KICK_SYNC=1
kreset() { rm -f "$T/ssh.calls" "$T/orca.calls" "$T/press.calls" "$KJ" "$(cfg_own wharf-runs/orca-pairs)"; }

kreset; rm -f "$KR"
DISPATCH_HOST=laptop python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-30-k0 "${QC[@]}" > /dev/null 2>&1
check "$([ -f "$T/ssh.calls" ] && echo kicked || echo none)" "none" "S8: no kick-roads file, no kick (the switch, as queue-repo is the queue's)"
check "$(qpy reached-of buildbox)" "False" "  …and no host reads as reached"
python3 "$QB" kick fleet:repo--k0 "${QC[@]}" > "$T/out" 2>&1; has "$T/out" "kick: off" "  dispatch-queue kick says the kick is off"

echo "buildbox:ssh" > "$KR"; kreset
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-30-k1 "${QC[@]}" > "$T/out" 2>&1
check "$(wc -l < "$T/ssh.calls" | tr -d ' ')" "1" "an enqueue this host did not take kicks the peer once, over the road its line names"
has "$T/ssh.calls" "BatchMode=yes -o ConnectTimeout=10 buildbox-ssh" "  ssh through the peer's wharf-runs/ssh alias, batch mode"
has "$T/ssh.calls" '/modules/wharf-runs/bin/dispatch" --claim --full laptop --from laptop' "  the peer's core from its own home file; the receiver's --claim --full --from"
check "$(sed 's/.*bin\/dispatch"//' "$T/ssh.calls" | grep -c '[/]')" "0" "  the payload names hosts only: no path, branch, repo or scope after the receiver's own path"
check "$(grep -c 'claude/\|k1\|repo' "$T/ssh.calls")" "0" "  …nor the entry's branch, topic or repo anywhere on the line"
has "$KJ" '"ok": true, "road": "ssh"' "  the verdict in kicks.jsonl"
check "$(qget repo--k1 state)" "queued" "  the entry stays queued: a kick carries nothing, the peer's sweep claims"

echo "buildbox:sheep,ssh" > "$KR"; kreset
PRESS_RC=1 python3 "$QB" kick fleet:repo--k1 "${QC[@]}" > "$T/out" 2>&1
check "$(grep -c '"road": "sheep"' "$KJ") $(grep -c '"ok": true, "road": "ssh"' "$KJ")" "1 1" "a road that fails passes the kick to the next its line names (sheep, then ssh)"
has "$T/press.calls" 'kick/buildbox kick {"from": "laptop", "full": ["laptop"], "kick": 1}' "  the press: kick on kick/buildbox, its data {from, full} and nothing else"
kreset; python3 "$QB" kick fleet:repo--k1 "${QC[@]}" > "$T/out" 2>&1
check "$([ -f "$T/ssh.calls" ] && echo ssh || echo first)" "first" "  the first road that takes it ends the kick"
printf 'buildbox:kick/shared-one\n' > "$(cfg_own wharf-runs/kick-stream)"; kreset
python3 "$QB" kick fleet:repo--k1 "${QC[@]}" > /dev/null 2>&1
has "$T/press.calls" "kick/shared-one kick" "  a shared listener's stream, as wharf-runs/kick-stream names it"
rm -f "$(cfg_own wharf-runs/kick-stream)"

echo "buildbox:none" > "$KR"; kreset
python3 "$QB" kick fleet:repo--k1 "${QC[@]}" > /dev/null 2>&1
check "$([ -f "$T/ssh.calls" ] && echo kicked || echo none)" "none" "buildbox:none: no road is tried"
has "$KJ" '"why": "no road (kick-roads)"' "  said in kicks.jsonl"
check "$(qpy reached-of buildbox)" "False" "  …and the host is not reached (the poll is its way)"

echo "elsewhere:none" > "$KR"; kreset
python3 "$QB" kick fleet:repo--k1 "${QC[@]}" > /dev/null 2>&1
has "$KJ" '"source": "derived"' "no line for the peer: its roads derived from what exists (S2a review, item 12)"
check "$(wc -l < "$T/ssh.calls" | tr -d ' ')" "1" "  ssh, where wharf-runs/ssh has its alias"
check "$(qpy reached-of buildbox)" "True" "  …and reached() reads the same: an alias for it, the kick on"
check "$(qpy reached-of nohost)" "False" "  a host nothing reaches is not"

# wharf-runs/kick-ssh: the kick's own alias, for a host wharf-runs/ssh must not name (a scope's node)
# …which a kick reaches through the scope's berths, the only way such a host is a peer: berth's no-berths road reads
# wharf-runs/ssh alone
mv "$(cfg_own wharf-runs/ssh)" "$T/ssh.kept"; echo "other:other-alias" > "$(cfg_own wharf-runs/ssh)"
printf '{"repos": {}, "scopes": {"k": {"repos": ["*"], "berths": ["buildbox", "laptop"]}}}\n' > "$T/reg-ks.json"
echo "buildbox:ssh" > "$KR"; kreset
CLAUDE_REPOS_JSON="$T/reg-ks.json" python3 "$QB" kick fleet:repo--k1 "${QC[@]}" > /dev/null 2>&1
has "$KJ" 'no ssh alias for buildbox (wharf-runs/ssh, wharf-runs/kick-ssh)' "kick-ssh: no alias in either key says both"
echo "buildbox:buildbox-kick" > "$(cfg_own wharf-runs/kick-ssh)"; kreset
CLAUDE_REPOS_JSON="$T/reg-ks.json" python3 "$QB" kick fleet:repo--k1 "${QC[@]}" > /dev/null 2>&1
has "$T/ssh.calls" "buildbox-kick" "  the ssh road reaches a host kick-ssh alone names"
: > "$KR"
check "$(qpy reached-of buildbox)" "True" "  …and with no line it counts as what exists, for reached()"
rm -f "$(cfg_own wharf-runs/kick-ssh)"; mv "$T/ssh.kept" "$(cfg_own wharf-runs/ssh)"

kl_line() { python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import kicklib; print(kicklib.line_of(sys.argv[2]))' "$B" "$1"; }
printf 'buildbox:\nsheep,\nssh\n' > "$KR"
check "$(kl_line buildbox)" "['sheep', 'ssh']" "the S8 review: a value the overlay wrote one word per line reads as one line"
printf 'buildbox:orca,ssh   (derived from laptop)\n' > "$KR"
check "$(kl_line buildbox)" "['orca', 'ssh']" "  a note after the roads swallows none of them"
printf '# derived from laptop\nbuildbox:ssh\nbuildbox:sheep\n' > "$KR"
check "$(kl_line buildbox)" "['ssh']" "  a # line is no road; a host's first line wins"
printf 'buildbox: sheep, ssh\n' > "$KR"
check "$(kl_line buildbox)" "['sheep', 'ssh']" "  spaces after the colon and commas"
printf 'laptop:buildbox\n' > "$(cfg_own wharf-runs/orca-pairs)"; echo "elsewhere:none" > "$KR"
python3 "$QB" roads "${QC[@]}" > "$T/roads"; grep -v '^#' "$T/roads" > "$KR"
check "$(kl_line buildbox)" "['orca', 'ssh']" "  dispatch --roads' output, written as it is, reads back as printed"
check "$(grep -c '^laptop:sheep' "$T/roads")" "1" "  this host's listener loaded: its own line, laptop:sheep"
printf '#!/bin/sh\ncase "$1" in print) exit 1;; esac\n' > "$T/launchctl-none"; chmod +x "$T/launchctl-none"
python3 "$QB" roads --cap 3 --launchctl "$T/launchctl-none" --prefix org.example.claude --jobbin "$B/dispatch" > "$T/roads2"
check "$(grep -c '^laptop:' "$T/roads2"):$(grep -c "^# this host's listener on kick/laptop: not loaded" "$T/roads2")" "0:1" "  pass 2: not loaded, no laptop: line at all, only its note (a laptop:none written first would switch off the peers' roads here)"
echo "buildbox:orca" > "$KR"; kreset; echo "laptop:buildbox" > "$(cfg_own wharf-runs/orca-pairs)"
python3 "$QB" kick fleet:repo--k1 "${QC[@]}" > /dev/null 2>&1
check "$(grep -c '^terminal create --environment buildbox --worktree path:/peer/'"$CN"' --command ' "$T/orca.calls")" "1" "the orca road: one terminal on the peer's serve, at its core's checkout"
has "$T/orca.calls" '/modules/wharf-runs/bin/dispatch" --claim --full laptop --from laptop; exit --json' "  its command ends in ; exit (a login shell would outlive it)"
has "$T/orca.calls" "terminal wait --environment buildbox --terminal term-1 --for exit --timeout-ms 10000" "  waited for, with --environment (a handle is its server's)"
check "$(grep -c '^terminal create' "$T/orca.calls") $(grep -c '^terminal close --environment buildbox --terminal term-1 --tab' "$T/orca.calls")" "1 1" "  …and closed with --tab: no tab is left on the peer"
has "$KJ" '"ok": true, "road": "orca"' "  the verdict"
echo "buildbox:orca,ssh" > "$KR"; kreset; echo "laptop:buildbox" > "$(cfg_own wharf-runs/orca-pairs)"
ORCA_EXIT=127 python3 "$QB" kick fleet:repo--k1 "${QC[@]}" > /dev/null 2>&1
has "$KJ" '"ok": false, "road": "orca"' "the S8 review: a receiver that exited 127 on the peer (no home file) is no kick taken"
has "$KJ" 'the receiver on buildbox exited 127' "  its exit said"
check "$(wc -l < "$T/ssh.calls" | tr -d ' ')" "1" "  and the next road is tried"
echo "buildbox:orca" > "$KR"
rm -f "$(cfg_own wharf-runs/orca-pairs)"; kreset
python3 "$QB" kick fleet:repo--k1 "${QC[@]}" > /dev/null 2>&1
check "$([ -f "$T/orca.calls" ] && echo ran || echo none)" "ran" "  a named road is tried as named, whatever exists (the overlay's word wins)"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import kicklib; print(kicklib.derived("buildbox", "laptop"))' "$B")" "['ssh']" "  derived: no orca where orca-pairs names no pair this way"

echo "  the refusals: a node-local entry, a confidential checkout, a torn registry"
echo "buildbox:ssh" > "$KR"; kreset
python3 "$QB" kick local=vault:repo--k9 "${QC[@]}" > /dev/null 2> "$T/err"; check "$?" "2" "--kick refuses a node-local entry: a node's queue never kicks out"
has "$T/err" "node-local entry" "  saying why"
mkdir -p "$T/vaultrepo"; git init -q "$T/vaultrepo"
printf '{"repos": {}, "scopes": {"vault": {"confidential": true, "repos": ["%s"]}}}' "$(cd "$T/vaultrepo" && pwd -P)" > "$T/reg-k.json"
CLAUDE_REPOS_JSON="$T/reg-k.json" python3 "$QB" kick fleet:repo--k1 --cwd "$T/vaultrepo" "${QC[@]}" > /dev/null 2> "$T/err"; check "$?" "2" "--kick refuses a caller in a confidential scope's checkout"
check "$([ -f "$T/ssh.calls" ] && echo kicked || echo none)" "none" "  and kicks nobody"
printf '{"repos": {}, "scopes": {"all": {"repos": ["*"]}, "vault": {"confidential": true, "repos": ["%s"]}}}' "$(cd "$T/vaultrepo" && pwd -P)" > "$T/reg-um.json"
CLAUDE_REPOS_JSON="$T/reg-um.json" python3 "$QB" kick fleet:repo--k1 --cwd "$T/vaultrepo" "${QC[@]}" > /dev/null 2> "$T/err"; check "$?" "2" "  an umbrella scope listed before the confidential one hides nothing: every scope walked (the S8 review)"
echo '{"repos": ' > "$T/reg-torn.json"
CLAUDE_REPOS_JSON="$T/reg-torn.json" python3 "$QB" kick fleet:repo--k1 "${QC[@]}" > /dev/null 2> "$T/err"; check "$?" "2" "  a registry that will not read: refused (fails closed)"
(cd "$T/vaultrepo" && CLAUDE_REPOS_JSON="$T/reg-k.json" "$B/dispatch" --kick fleet:repo--k1 > /dev/null 2> "$T/err"); check "$?" "2" "  dispatch --kick from that checkout: the same refusal"
# S6's sixth review, first pass: the caller as the spawn gate judges it — a node session whose shell `cd`s to an open
# folder is still inside (its record; the transcript's start folder too), for --kick and for --requeue --why, whose
# text is committed into an open run's brief and pushed
mkdir -p "$QSD" "$T/openk"
printf '{"sessionId": "kick-node", "cwd": "%s", "updatedAt": 1}\n' "$(cd "$T/vaultrepo" && pwd -P)" > "$QSD/kick-node.json"
RQENV=(env -u CLAUDE_CONFIG_DIR -u CLAUDE_UNATTENDED -u REGATTA_UNATTENDED)
(cd "$T/openk" && "${RQENV[@]}" CLAUDE_CODE_SESSION_ID=kick-node CLAUDE_REPOS_JSON="$T/reg-k.json" python3 "$QB" kick fleet:repo--k1 --cwd "$T/openk" "${QC[@]}" > /dev/null 2> "$T/err")
check "$?" "2" "sixth review: --kick from an open folder by a session whose record is in the node: refused"
check "$([ -f "$T/ssh.calls" ] && echo kicked || echo none)" "none" "  and kicks nobody"
(cd "$T/vaultrepo" && "${RQENV[@]}" CLAUDE_REPOS_JSON="$T/reg-k.json" python3 "$QB" requeue --all --why "a reason from the node" "${QC[@]}" > /dev/null 2> "$T/err")
check "$?" "2" "  --requeue --why from inside the node: refused before anything ends"
has "$T/err" "requeue without --why" "  saying so"
(cd "$T/openk" && "${RQENV[@]}" CLAUDE_CODE_SESSION_ID=kick-node CLAUDE_REPOS_JSON="$T/reg-k.json" python3 "$QB" requeue --all --why "a reason" "${QC[@]}" > /dev/null 2> "$T/err")
check "$?" "2" "  and from an open folder by that node session"
has "$T/err" "requeue without --why" "  by the same refusal (never a missing queue home)"
rm -f "$QSD/kick-node.json"

echo "  the receiver: noted, the sweep kickstarted, nothing claimed in the caller's process"
rm -f "$T/calls"; rm_own "$KD"
python3 "$QB" kicked --from buildbox --full buildbox "${QC[@]}" > "$T/out" 2>&1; check "$?" "0" "kicked: exit 0"
check "$(ls "$KD" | wc -l | tr -d ' ')" "1" "  the kick noted in queue/kicks/"
has "$T/calls" "kickstart gui/$(id -u)/org.example.claude.queue-sweep" "  and this host's own queue-sweep job kickstarted"
check "$(grep -c '^bootstrap\|^bootout' "$T/calls")" "0" "  no job loaded or booted out by the receiver"
has "$KJ" '"event": "heard"' "  heard, in kicks.jsonl"
check "$(qget repo--k1 state)" "queued" "  nothing claimed by the receiver itself"
if [ "$(uname)" = Linux ]; then
  : > "$T/sudo.calls"; python3 "$QB" kicked --from buildbox --full buildbox "${QC[@]}" > /dev/null 2>&1
  for v in antigravity codex; do
    if getent passwd "$v" > /dev/null && [ "$(id -un)" != "$v" ]; then has "$T/sudo.calls" "-n -u $v -H /usr/bin/env -i" "  Linux: the builder $v relayed through DISPATCH_SUDO's stand-in"
    else check "$(grep -c -- "-u $v " "$T/sudo.calls" 2>/dev/null || true)" "0" "  Linux: no $v user here (or the suite runs as $v), no relay to it"; fi
  done
  rm_own "$KD"
fi
printf '#!/bin/sh\necho "$*" >> "%s/calls"\ncase "$1 $2" in "kickstart gui/"*/org.example.claude.queue-sweep) exit 1;; esac\nexit 0\n' "$T" > "$T/launchctl-moved"; chmod +x "$T/launchctl-moved"
rm -f "$T/calls"; python3 "$QB" kicked --from buildbox --full buildbox --cap 3 --launchctl "$T/launchctl-moved" --prefix org.example.claude --prefix-previous org.old.jobs --jobbin "$B/dispatch" > "$T/out" 2>&1
has "$T/calls" "kickstart gui/$(id -u)/org.old.jobs.queue-sweep" "  pass 2: mid label move, the new sweep not loaded: the previous prefix's sweep is kickstarted"
has "$T/out" "the sweep started" "    and said started"
python3 "$QB" kicked --from 'a/b' --full laptop "${QC[@]}" > /dev/null 2>&1; check "$?" "2" "a payload naming more than a host: refused"
SS_STREAM_DATA='{"from":"buildbox","full":["buildbox"],"kick":1,"repo":"x"}' python3 "$QB" kicked --from-stream "${QC[@]}" > /dev/null 2>&1; check "$?" "2" "  a press whose data holds more than kick, from and full: refused"
rm_own "$KD"; SS_STREAM_DATA='{"from":"buildbox","full":["buildbox"],"kick":1}' python3 "$QB" kicked --from-stream "${QC[@]}" > "$T/out" 2>&1
check "$?" "0" "  a good press (--from-stream): heard"; has "$T/out" "(sheep)" "  …by the sheep road"
if [ "$(uname)" = Linux ]; then
  rm_own "$KD"; : > "$T/sudo.calls"; SS_STREAM_DATA='{"from":"buildbox","full":[],"kick":1}' python3 "$QB" kicked --from-stream "${QC[@]}" > /dev/null 2>&1
  check "$?" "0" "  a press with an empty full: heard"
  check "$(grep -c -- '--full  \|--full $\|--full --from' "$T/sudo.calls" 2>/dev/null || true)" "0" "  …and never relayed to a builder as an empty --full"
  for v in antigravity codex; do
    if getent passwd "$v" > /dev/null && [ "$(id -un)" != "$v" ]; then has "$T/sudo.calls" "--full buildbox --from buildbox" "  …the builder $v hears the sender as its full"; fi
  done
fi
rm_own "$KD"; "$B/dispatch" --claim --full buildbox --from buildbox > "$T/out" 2>&1; check "$?" "0" "dispatch --claim --full --from: the receiver"
check "$(ls "$KD" | wc -l | tr -d ' ')" "1" "  noted"
"$B/dispatch" --full buildbox > /dev/null 2>&1; check "$?" "2" "  --full without --claim: refused"
rm_own "$KD"

echo "  the hold-back in the sweep: 3 s per higher-ranked berth of unknown room, 9 s at most"
qreset; enq kh
check "$(qpy hold alpha,beta,laptop alpha)" "3 [3] 0" "S8: a kick naming alpha full; beta ranks above this host, room unknown: 3 s"
check "$(qpy hold alpha,beta,laptop alpha,beta)" "0 [] 0" "  every higher berth known full: no hold"
check "$(qpy hold alpha,beta,laptop '')" "6 [6] 0" "  two unknown: 6 s"
check "$(qpy hold a,b,c,d,e,laptop '')" "9 [9] 0" "  five unknown: the 9 s cap"
check "$(qpy hold laptop,alpha '')" "0 [] 0" "  this host first in the berths: no hold"
check "$(HOLD_INELIG=beta qpy hold alpha,beta,laptop alpha)" "0 [] 0" "  a higher berth the entry's needs or pin bar is not waited for (the S8 review)"
qreset; mkdir -p "$T/hA"; HOME="$T/hA" enq kh2
check "$(qpy hold alpha,beta,laptop alpha)" "3 [3] 0" "  the entry put on another host a second ago: the hold fetches, and sees it (the S8 review: 0 from the cached view)"
check "$(qpy midpass)" "2 2" "a kick heard while the sweep ran: one more hold and claim before the pass ends"
check "$(qpy midpass-audit)" "3 3" "  a kick heard while the hourly audit ran: its own hold and claim after the audit"
echo off > "$(cfg_own wharf-runs/redrive)"   # the park pass ends in a look for kicks of its own, a third claim here
check "$(qpy midpass-torn)" "0 2 1" "  pass 2: a torn ref at that flush skips it, never the second claim or poll_tend"
rm -f "$(cfg_own wharf-runs/redrive)"
qreset; enq kh3
check "$(qpy hold-fresh)" "3" "  pass 2: the hold fetches past a cached view a CAS round left 5 s fresh"
qreset; enq kh4; echo alpha > "$(cfg_own wharf-runs/dispatch-host)"
check "$(qpy hold-open alpha,beta,gamma,laptop)" "3 [3]" "no berths (an unordered fleet): the dispatch host alone ranks above this host, 3 s (scope-hosts-readers)"
qreset; enq kh5; echo laptop > "$(cfg_own wharf-runs/dispatch-host)"
check "$(qpy hold-open alpha,beta,laptop)" "0 []" "  this host the dispatch host: no hold"
qreset; enq kh6; rm -f "$(cfg_own wharf-runs/dispatch-host)"
check "$(qpy hold-open alpha,beta,laptop)" "0 []" "  no dispatch host: no order, no hold, as before"
echo buildbox > "$(cfg_own wharf-runs/dispatch-host)"   # the fixture's
echo "laptop:ssh" > "$KR"
check "$(qpy tend-quiet)" "None 0" "S2a's finish review, item 8: a host a road reaches, no poll loaded: poll_tend reads no ref"
rm -f "$KR"

echo "  the sheep listener: kick-listen, its proving run, the watchdog"
LD="$T/kick-listen"; export DISPATCH_KICK_LISTEN_DIR="$LD" DISPATCH_KICK_PROVE_S=1
cat > "$T/spacesheep" <<EOF
#!/bin/sh
printf '%s|%s\n' "\$*" "\$SPACESHEEP_CONFIG_DIR" >> "$T/sheep.calls"
case "\$*" in *--service*|*--remove-service*) exit 0;; esac
[ -n "\$SHEEP_REFUSE" ] && { echo "  ✗ the server refused the key (HTTP 401)"; exit 3; }
echo "  listening for kick"; sleep 5
EOF
chmod +x "$T/spacesheep"; export DISPATCH_SPACESHEEP="$T/spacesheep"
rm -f "$T/sheep.calls"
python3 "$B/dispatch-rc" kick-listen install > "$T/out" 2>&1; check "$?" "3" "kick-listen install with no streams-only key saved: exit 3"
has "$T/out" "keys create --scope stream --name laptop | SPACESHEEP_CONFIG_DIR=$LD spacesheep keys save" "  naming the owner's step, a local pipe (minted signed in, never here)"
check "$([ -f "$T/sheep.calls" ] && echo ran || echo none)" "none" "  and nothing run"
mkdir -p "$LD"; echo '{}' > "$LD/config.json"; echo old > "$LD/stream-kick-laptop.log"
CLAUDE_UNATTENDED=dispatch python3 "$B/dispatch-rc" kick-listen install > "$T/out" 2>&1; check "$?" "2" "  refused under CLAUDE_UNATTENDED: an unattended run installs no service"
SHEEP_REFUSE=1 python3 "$B/dispatch-rc" kick-listen install > "$T/out" 2>&1; check "$?" "3" "  a proving run the server refuses: exit 3"
check "$(grep -c -- '--service' "$T/sheep.calls")" "0" "  …and no service installed"
rm -f "$T/sheep.calls"; python3 "$B/dispatch-rc" kick-listen install > "$T/out" 2>&1; check "$?" "0" "  a proving run that listens: the CLI's own --service"
has "$T/sheep.calls" "stream kick/laptop --on-dir $LD/buttons --service|$LD" "  on this host's kick stream, its on-dir, in the listener's own SPACESHEEP_CONFIG_DIR"
check "$(grep -c "stream kick/laptop --on-dir $LD/buttons|$LD" "$T/sheep.calls")" "1" "  one bounded proving run before it"
check "$([ -x "$LD/buttons/kick" ] && grep -c -- '--claim --from-stream' "$LD/buttons/kick")" "1" "  the kick button: the receiver, reading the press's own data"
check "$([ -f "$LD/stream-kick-laptop.log" ] && echo kept || echo fresh)" "fresh" "  a fresh service log: refusals from before the install never count (the S8 review)"
CLAUDE_UNATTENDED=dispatch python3 "$B/dispatch-rc" kick-listen remove > /dev/null 2>&1; check "$?" "2" "  remove refused under an unattended caller (the S8 review)"
REGATTA_UNATTENDED=1 python3 "$B/dispatch-rc" kick-listen remove > /dev/null 2>&1; check "$?" "2" "  and under REGATTA_UNATTENDED, the rename's new mark (pass 2)"
DISPATCH_LABEL=org.example.x python3 "$B/dispatch-rc" kick-listen install --shared "$T" > /dev/null 2>&1; check "$?" "2" "  --shared refused in a fired job too: no button in a live listener"
printf 'laptop:nav/laptop\n' > "$(cfg_own wharf-runs/kick-stream)"; rm -f "$T/sheep.calls"
python3 "$B/dispatch-rc" kick-listen remove > "$T/out" 2>&1; check "$?" "2" "the S8 review, pass 2: kick-stream names this host a shared listener's stream, plain remove refused"
has "$T/out" "use --shared DIR" "  naming --shared"
python3 "$B/dispatch-rc" kick-listen install > /dev/null 2>&1; check "$?" "2" "  plain install refused too (the CLI finds the other listener's service by its label)"
check "$([ -f "$T/sheep.calls" ] && echo ran || echo none)" "none" "  and the CLI never called"
rm -f "$(cfg_own wharf-runs/kick-stream)"
python3 "$B/dispatch-rc" kick-listen remove > /dev/null 2>&1; check "$?" "0" "kick-listen remove"
has "$T/sheep.calls" "stream kick/laptop --remove-service|$LD" "  through the CLI's --remove-service"
mkdir -p "$T/shared-on"; python3 "$B/dispatch-rc" kick-listen install --shared "$T/shared-on" > "$T/out" 2>&1
check "$? $([ -x "$T/shared-on/kick" ] && echo button)" "0 button" "  --shared: the button in a running listener's on-dir, no process added"
printf 'x\n  ✗ the server refused the key (HTTP 401)\n  ✗ the server refused the key (HTTP 401)\n' > "$LD/stream-kick-laptop.log"
rm -f "$T/calls"; python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
has "$T/calls" "bootout gui/$(id -u)/dev.spacesheep.stream.kick-laptop" "the watchdog: a listener its log shows refused twice is booted out by the sweep"
has "$KJ" '"event": "listener-refused"' "  said in kicks.jsonl"
printf 'streaming to\n  ✗ invalid key\nstreaming to\n  ✗ invalid key\nstreaming to\n  listening for kick\n' > "$LD/stream-kick-laptop.log"; rm -f "$T/calls"
python3 "$QB" sweep "${QC[@]}" > /dev/null 2>&1
check "$(grep -c 'bootout gui/[0-9]*/dev.spacesheep' "$T/calls")" "0" "the S8 review: refusals followed by a healthy start are no loop (the reinstalled listener stays)"
touch "$LA/dev.spacesheep.stream.kick-laptop.plist"
printf 'streaming to\n  listening for kick\nstreaming to\n  ✗ invalid key\nstreaming to\n  ✗ invalid key\n' > "$LD/stream-kick-laptop.log"; rm -f "$T/calls"
python3 "$QB" sweep "${QC[@]}" > /dev/null 2>&1
has "$T/calls" "bootout gui/$(id -u)/dev.spacesheep.stream.kick-laptop" "  two refused starts since it listened, whatever the server's error text: booted out"
check "$([ -f "$LD/dev.spacesheep.stream.kick-laptop.plist.refused" ] && [ -z "$(ls "$LA" | grep kick-laptop)" ] && echo aside)" "aside" "  its plist moved out of LaunchAgents, so the next login loads no loop (pass 2: not renamed in place)"
rm_own "$LA"/dev.spacesheep.stream.* "$LD"/dev.spacesheep.stream.*
printf 'x\n  ✗ the server refused the key (HTTP 401)\n' > "$LD/stream-kick-laptop.log"; rm -f "$T/calls"
python3 "$QB" sweep "${QC[@]}" > /dev/null 2>&1
check "$(grep -c 'dev.spacesheep.stream' "$T/calls")" "0" "  one refusal is no loop: nothing booted out"
printf 'x\n  ✗ the server refused the key (HTTP 401)\n  ✗ the server refused the key (HTTP 401)\n' > "$LD/stream-nav-laptop.log"
printf 'laptop:nav/laptop\n' > "$(cfg_own wharf-runs/kick-stream)"; rm -f "$T/calls"
python3 "$QB" sweep "${QC[@]}" > /dev/null 2>&1
check "$(grep -c 'bootout' "$T/calls")" "0" "  pass 2: a host on a shared listener: the watchdog never boots out that listener's service"
rm -f "$(cfg_own wharf-runs/kick-stream)"
unset DISPATCH_KICK_LISTEN_DIR DISPATCH_KICK_PROVE_S DISPATCH_SPACESHEEP

echo "  the S2a review's item 7, carried"
check "$(qpy sweep-busy | tail -1)" "0 1" "item 7.3: a clone lock held past its wait skips the flush, never the sweep's claim"
printf '#!/bin/sh\nprintf x >> "%s"\necho\n' "$T/rch.count" > "$T/rch"; chmod +x "$T/rch"; rm -f "$T/rch.count"
check "$(qpy rch-once "$T/rch" "$T/rch.count")" "1" "item 7.9: rc-hosts asked once per process, not at every plist compare"
printf '#!/bin/sh\necho /opt/stand-in/launcher\n' > "$T/rch2"; chmod +x "$T/rch2"
check "$(qpy rch-retry "$T/rch2")" "True /opt/stand-in/launcher" "  pass 2: an ask that timed out is not cached; the next start asks again and gets its launcher"
printf '*.json filter=up\n' > "$T/attrs"
check "$(GIT_CONFIG_COUNT=2 GIT_CONFIG_KEY_0=core.attributesFile GIT_CONFIG_VALUE_0="$T/attrs" GIT_CONFIG_KEY_1=filter.up.clean GIT_CONFIG_VALUE_1='tr a-z A-Z' qpy git-count "$T/queue.git" | cut -d' ' -f3)" "True" "item 7.5: an entry written with a host's clean filter set reads back as written (--no-filters)"
echo "Engine room S4 (docs/engine-room-2026-11-02.md): repin, cancel by its id, features, dispatch-rc settle --stale"
qreset
printf 'laptop:feat-a\nbuildbox:feat-b\n' > "$(cfg_own wharf-runs/features)"
Q4=(python3 "$QB" enqueue --repo "$T/repo" "${QC[@]}")
RP() { python3 "$QB" repin "$@" "${QC[@]}"; }
"${Q4[@]}" --branch claude/laptop/2026-11-02-r4a > /dev/null 2>&1
RP fleet:repo--r4a laptop > "$T/out" 2>&1; check "$?" "0" "repin: a queued fleet entry pinned to a host"
check "$(qget repo--r4a host pin_kind prefer pin_why)" "laptop typed  repinned by hand (dispatch-queue repin)" "  a typed pin with its by-hand why (never the board's, which the board's verb passes itself), as --pin writes it (only that host claims it)"
has "$T/out" "pinned the queue entry fleet:repo--r4a to laptop" "  and says so"
claim_as buildbox
check "$(qget repo--r4a state claimed_by)" "queued None" "  another host never claims it"
RP fleet:repo--r4a laptop > "$T/out" 2>&1; check "$?" "0" "repin to the host it is pinned to: exit 0"
has "$T/out" "pinned to laptop already" "  nothing written, said"
RP fleet:repo--r4a laptop --why "board note" > "$T/out" 2>&1; check "$?:$(qget repo--r4a pin_why)" "0:board note" "repin with a new --why updates pin_why in place"
(cd "$T/vaultrepo" && CLAUDE_REPOS_JSON="$T/reg-k.json" RP fleet:repo--r4a laptop --why "secret note" > "$T/out" 2>&1); check "$?:$(qget repo--r4a pin_why)" "2:board note" "repin with free-text --why from inside a confidential scope: refused, pin_why kept"
has "$T/out" "repin without --why" "  saying to repin without --why"
printf 'buildbox:writes\n' > "$(cfg_own wharf-runs/queue-mode)"
RP fleet:repo--r4a buildbox > "$T/out" 2>&1; check "$?:$(qget repo--r4a host)" "2:laptop" "repin to a host whose queue-mode is writes: refused (it claims nothing)"
has "$T/out" "its queue-mode is writes" "  saying why"
printf 'writes\n' > "$(cfg_own wharf-runs/queue-mode)"
RP fleet:repo--r4a buildbox --dry-run > "$T/out" 2>&1; check "$?:$(qget repo--r4a host)" "0:laptop" "repin under a bare writes line: no verdict on the target (the line is this host's own mode)"
has "$T/out" "would have pinned" "  the dry run says it would pin"
DISPATCH_HOST=buildbox RP fleet:repo--r4a buildbox --dry-run > "$T/out" 2>&1; check "$?:$(qget repo--r4a host)" "2:laptop" "repin to this host under its own bare writes line: refused (its claim reads the bare line)"
has "$T/out" "its queue-mode is writes" "  saying why"
rm -f "$(cfg_own wharf-runs/queue-mode)"
printf 'agy\n' > "$(cfg_own wharf-runs/only)"
DISPATCH_HOST=buildbox RP fleet:repo--r4a buildbox --dry-run > "$T/out" 2>&1; check "$?:$(qget repo--r4a host)" "2:laptop" "repin to this host whose wharf-runs/only the entry fails: refused (its claim would never take it)"
has "$T/out" "takes only entries that need" "  saying why"
DISPATCH_HOST=laptop RP fleet:repo--r4a buildbox --dry-run > "$T/out" 2>&1; check "$?" "0" "  run elsewhere, another host's only file is not this host's to read: no verdict"
rm -f "$(cfg_own wharf-runs/only)"
RP fleet:repo--r4a any --dry-run > "$T/out" 2>&1; check "$?:$(qget repo--r4a host)" "0:laptop" "repin --dry-run: nothing written"
has "$T/out" "would have unpinned" "  says what it would do"
RP fleet:repo--r4a any > /dev/null 2>&1; check "$?" "0" "repin any: unpinned"
check "$(qget repo--r4a host pin_kind prefer pin_why)" "   None" "  no pin, no kind, no preference, no pin_why"
claim_as buildbox
check "$(qget repo--r4a state claimed_by)" "claimed buildbox" "  any eligible host claims it then"
RP fleet:repo--r4a laptop > "$T/out" 2>&1; check "$?" "2" "a claimed entry is no entry to repin: refused"
has "$T/out" "a pin moves a queued entry only" "  saying why"
qreset
"${Q4[@]}" --branch claude/laptop/2026-11-02-r4b --prefer buildbox > /dev/null 2>&1
for v in CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED; do
  env "$v=1" python3 "$QB" repin fleet:repo--r4b laptop "${QC[@]}" > "$T/out" 2>&1
  check "$?:$(qget repo--r4b host)" "2:" "repin refuses an unattended caller ($v): a pin moved is the owner's word"
done
has "$T/out" "an unattended caller is refused it" "  saying why"
has "$T/out" "the next step waits for a run to end" "  in the cap's waiting words (a skippered run that ends on it is not held at Stop)"
RP fleet:repo--r4b nowhere > "$T/out" 2>&1; check "$?:$(qget repo--r4b host)" "2:" "a host the config never lets take it: refused"
has "$T/out" "nowhere may not take it" "  naming the host"
"${Q4[@]}" --branch claude/laptop/2026-11-02-r4n --needs feat-b > /dev/null 2>&1
RP fleet:repo--r4n laptop > "$T/out" 2>&1; check "$?" "2" "a host whose feature line lacks the entry's need: refused"
has "$T/out" "laptop lacks feat-b" "  saying which need"
RP fleet:repo--r4b 'Bad Host!' > /dev/null 2>&1; check "$?" "2" "a HOST that is no host name: refused"
RP fleet:repo--nothing laptop > "$T/out" 2>&1; check "$?" "3" "an id with no entry: exit 3"
RP local=_land:repo--r4b laptop > "$T/out" 2>&1; check "$?" "2" "the old landing store (local=_land, drained since finish-as-task): refused, a fleet entry only"
RP local=vault:repo--r4b laptop > /dev/null 2>&1; check "$?" "2" "a scope's queue: refused"
cat > "$T/s4put.py" <<'PY'
import importlib.machinery, json, sys
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
def val(v):
    try:
        return json.loads(v)
    except ValueError:
        return v
url, repo, b = sys.argv[2], str(q.Path(sys.argv[3]).resolve()), sys.argv[4]
extra = {k: val(v) for k, v in (a.split("=", 1) for a in sys.argv[5:])}
k = q.key_of(repo, b)
e = {"id": "s4-" + k, "key": k, "repo": q.repo_word(repo), "branch": b, "topic": q.topic_of(b), "priority": "normal", "needs": [],
     "host": "", "state": "queued", "queued_at": q.now(), "put_at": q.now(), "by": "", "from": "laptop", "attempts": 0,
     "session": "", "args": [], "env": {}, "mode": ""}
if extra.get("kind") == "finish":
    # a finish as autofinish-run's put writes it (finish_bad reads): its tip, its rights, the need every finish has
    e.update(tip="f" * 40, finish={"by": "sweep", "rule": "C", "merge": False, "hold": False, "from": "laptop"}, needs=[q.FINISH_NEED])
where = extra.pop("store", "")
e.update(extra)
# store=NAME: a node-local queue (a scope's, queue-local/NAME), the local stores dispatch's peer leg judges
store = q.Local(where) if where else q.Fleet(url)
print(store.do([{"op": "put", "key": k, "entry": e}], "a test entry"))
PY
s4put() { python3 "$T/s4put.py" "$QB" "$T/queue.git" "$T/repo" "claude/laptop/2026-11-02-$1" "${@:2}" > /dev/null; }
s4put r4m host=laptop pin_kind=login 'args=["--account", "acct-x"]' "refused_by={\"laptop\": $(date +%s)}"
RP fleet:repo--r4m laptop > "$T/out" 2>&1; check "$?:$(qget repo--r4m pin_kind refused_by)" "0:login laptop" "pinned to the host its login pins it to already: nothing written (its kind and its login's hour's skip kept)"
has "$T/out" "pinned to laptop already (its login's pin)" "  said"
s4put r4z host=node9 pin_kind=typed
RP fleet:repo--r4z node9 > "$T/out" 2>&1; check "$?" "0" "pinned already to a host no config here names: the no-op, never a refusal"
s4put r4i host=laptop pin_kind=typed inelig_buildbox=1000 inelig_laptop=1000
RP fleet:repo--r4i buildbox > /dev/null 2>&1; check "$?:$(qget repo--r4i host inelig_buildbox inelig_laptop)" "0:buildbox None None" "a sweep's stamps under the old pin (inelig_<host>) go with it"
s4put r4v host=laptop pin_kind=login 'args=["--account", "auto", "--account", "acct-x"]'
RP fleet:repo--r4v any > /dev/null 2>&1; check "$?:$(qget repo--r4v host)" "0:" "a legacy login pin can be dropped independently of its carried login"
s4put r4h host=laptop "pinned_why=uncommitted work in its worktree here"
RP fleet:repo--r4h any > "$T/out" 2>&1; check "$?:$(qget repo--r4h host)" "2:laptop" "a held pin (pinned_why, no kind): refused, the pin kept"
has "$T/out" "a held pin" "  saying it is held, and lifts at its run's end"
s4put r4o host=laptop
RP fleet:repo--r4o buildbox > "$T/out" 2>&1; check "$?:$(qget repo--r4o host)" "2:laptop" "a pin of no known kind (before S12): refused"
s4put r4l host=laptop pin_kind=login 'args=["--account", "acct-x"]'
RP fleet:repo--r4l any > "$T/out" 2>&1; check "$?:$(qget repo--r4l host pin_kind)" "0: " "a legacy login pin can be unpinned"
check "$(qget repo--r4l args | grep -c -- --login-pin)" "1" "  unpinning a legacy named-login entry also protects it from older readers"
has "$T/out" "any eligible host claims it" "  saying the login may run on any eligible host"
RP fleet:repo--r4l buildbox > /dev/null 2>&1; check "$?:$(qget repo--r4l host)" "0:buildbox" "  or pinned to another host, keeping the login"
s4put r4t host=laptop pin_kind=typed 'args=["--account", "acct-x"]'
RP fleet:repo--r4t buildbox > /dev/null 2>&1; check "$?:$(qget repo--r4t host)" "0:buildbox" "  a typed host pin moves independently of its login"
s4put r4u host=laptop pin_kind=login 'args=["--account", "auto"]'
RP fleet:repo--r4u any > /dev/null 2>&1; check "$?:$(qget repo--r4u host pin_kind)" "0: " "  --account auto names no login: unpinned"
s4put r4r "refused_by={\"laptop\": $(date +%s), \"buildbox\": $(date +%s)}"
RP fleet:repo--r4r laptop > /dev/null 2>&1; check "$?:$(qget repo--r4r host refused_by)" "0:laptop buildbox" "pinned to a host that refused it within the hour: its skip goes, another host's stays"
DISPATCH_HOST=laptop python3 "$QB" list --all "${QC[@]}" 2>&1 | grep '^r4r ' > "$T/out"
check "$(grep -c 'refused here' "$T/out"):$(grep -c 'rank' "$T/out")" "0:1" "  so the one host it may run on may claim it now (no hour's skip in its listing)"
echo "  redraw (queue-redraw, the owner 2026-12-08): a queued build's drawn arm moved in place to the arm named"
RD() { python3 "$QB" redraw "$@" "${QC[@]}"; }
printf 'laptop:feat-a\nbuildbox:feat-b,codex\n' > "$(cfg_own wharf-runs/features)"
qarm() { "${QGIT[@]}" show "refs/regatta/queue:queue/$1.json" 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["env"].get("DISPATCH_ARM"))'; }
s4put r5a priority=high 'env={"DISPATCH_ARM": "neon-high:6:2026-12-31:0", "DISPATCH_SKIPPER": "s-1"}' 'needs=["agy", "keep"]' \
  'args=["--needs", "agy", "--priority", "high"]' arm_need=agy inelig_laptop=1000 job_id=j-r5a
RD fleet:repo--r5a gpt-big --why "owner's pick" --dry-run > "$T/out" 2>&1; check "$?:$(qarm repo--r5a)" "0:neon-high:6:2026-12-31:0" "redraw --dry-run: nothing written"
has "$T/out" "would re-draw fleet:repo--r5a: neon-high → gpt-big (needs keep,codex)" "  says what it would write"
RD fleet:repo--r5a gpt-big --why "owner's pick" > "$T/out" 2>&1; check "$?:$(qarm repo--r5a)" "0:gpt-big:3:2026-12-31:1" "redraw: the arm named, under the old window's end, marked forced (never counted as a draw)"
check "$(qget repo--r5a needs args arm_need redrawn_from redraw_why inelig_laptop priority state)" \
  "['keep', 'codex'] ['--needs', 'codex', '--priority', 'high'] codex neon-high:6:2026-12-31:0 owner's pick None high queued" \
  "  the old vendor need out (typed or the arm's), the new arm's in (the queue's own keep in no flag), the sweep's stamps gone, rank and state kept"
check "$(qget repo--r5a env)" "DISPATCH_ARM,DISPATCH_SKIPPER" "  the rest of its env kept"
RD fleet:repo--r5a gpt-big --why "again" > "$T/out" 2>&1; check "$?" "0" "redraw to the arm it is on: exit 0"
has "$T/out" "is on gpt-big already" "  nothing written, said"
s4put r5w 'env={"DISPATCH_ARM": "gpt-big:3:2026-12-31:0"}' 'needs=["codex", "keep"]' arm_need=codex \
  redraw_owed=gpt-big:3:2026-12-31:0 redraw_owed_at=1000 owed_rounds=2 job_id=j-r5w
RD fleet:repo--r5w gpt-big --why "the builder's copy is fixed" > "$T/out" 2>&1
check "$?:$(qarm repo--r5w):$(qget repo--r5w redraw_owed owed_rounds)" "0:gpt-big:3:2026-12-31:1:None None" \
  "an owed entry re-drawn to the arm it is on: the mark settled, the word forced (never \"already\")"
RD fleet:repo--r5a opus-high --why "back" > /dev/null 2>&1; check "$?:$(qarm repo--r5a):$(qget repo--r5a needs arm_need)" "0:opus-high:0:2026-12-31:1:['keep'] None" "redraw to a Claude arm: every vendor need dropped, no arm need"
RD fleet:repo--r5a argon-high --why "x" > "$T/out" 2>&1; check "$?:$(qarm repo--r5a)" "2:opus-high:0:2026-12-31:1" "an arm the live odds weigh 0: refused (its fire would drop it)"
RD fleet:repo--r5a gpt-huge --why "x" > /dev/null 2>&1; check "$?" "2" "an arm the coin lacks: refused"
# fix-odds S1: a bug fix's entry (its branch's topic `bl-bug-`) is weighed by wharf-runs/builder-odds-fix where it is set
printf 'opus-high=1\n' > "$(cfg_own wharf-runs/builder-odds)"; printf 'gpt-big=1,neon-high=1\n' > "$(cfg_own wharf-runs/builder-odds-fix)"
s4put bl-bug-7-crash 'env={"DISPATCH_ARM": "opus-high:0:2026-12-31:0"}'
RD fleet:repo--bl-bug-7-crash gpt-big --why "x" > "$T/out" 2>&1; check "$?:$(qarm repo--bl-bug-7-crash)" "0:gpt-big:3:2026-12-31:1" \
  "a fix's entry: an arm only the fix odds weigh may be picked, though builder-odds weighs it 0"
s4put r5x 'env={"DISPATCH_ARM": "opus-high:0:2026-12-31:0"}'
RD fleet:repo--r5x gpt-big --why "x" > "$T/out" 2>&1; check "$?:$(qarm repo--r5x)" "2:opus-high:0:2026-12-31:0" "  another build's: refused, by builder-odds"
RD fleet:repo--bl-bug-7-crash opus-high --why "x" > "$T/out" 2>&1; check "$?" "2" "  and a fix's to an arm its odds weigh 0: refused"
has "$T/out" "set wharf-runs/builder-odds-fix first" "  naming the fix key"
printf 'opus-high=x\n' > "$(cfg_own wharf-runs/builder-odds)"
RD fleet:repo--bl-bug-7-crash gpt-big --why "x" > "$T/out" 2>&1; check "$?" "2" "  builder-odds that do not read: a fix's redraw refused too"
has "$T/out" "set wharf-runs/builder-odds first" "  naming builder-odds, the key to repair"
rm -f "$(cfg_own wharf-runs/builder-odds)" "$(cfg_own wharf-runs/builder-odds-fix)"
RD fleet:repo--r5a gpt-big > "$T/out" 2>&1; check "$?" "2" "no --why: refused (the owner's reason rides on the entry)"
s4put r5b 'env={"DISPATCH_ARM": "neon-high:6:2026-12-31:0", "DISPATCH_ARM_STEP": "kept:abc"}'
RD fleet:repo--r5b gpt-big --why "x" > "$T/out" 2>&1; check "$?:$(qarm repo--r5b)" "2:neon-high:6:2026-12-31:0" "a kept step: refused, one arm per step"
s4put r5c 'env={"DISPATCH_ARM": "neon-high:6:2026-12-31:0"}' requeued_from=laptop
RD fleet:repo--r5c gpt-big --why "x" > /dev/null 2>&1; check "$?" "2" "  a requeued run's step too"
s4put r5d 'args=["--model", "claude-opus-5-5"]' "model_why=the owner's pin"
RD fleet:repo--r5d gpt-big --why "x" > "$T/out" 2>&1; check "$?" "2" "an entry not on the coin (a typed --model): refused"
has "$T/out" "not on the builder coin" "  saying why"
s4put r5e 'env={"DISPATCH_ARM": "neon-high:6:2026-12-31:0"}' confined=true
RD fleet:repo--r5e gpt-big --why "x" > /dev/null 2>&1; check "$?" "2" "a confidential scope's entry: refused (its vendor arms weigh 0)"
s4put r5f 'env={"DISPATCH_ARM": "neon-high:6:2026-12-31:0"}' host=laptop pin_kind=typed
RD fleet:repo--r5f gpt-big --why "x" > "$T/out" 2>&1; check "$?" "2" "a pinned entry: refused"
has "$T/out" "repin fleet:repo--r5f any" "  naming the unpin first"
echo "opus-high=1" > "$(cfg_own wharf-runs/builder-odds)"
RD fleet:repo--r5f gpt-big --why "x" > "$T/out" 2>&1; check "$?" "2" "  and at odds that weigh the arm 0 too"
has "$T/out" "repin fleet:repo--r5f any" "  the entry's own state is said first, never a limit to change in vain"
rm -f "$(cfg_own wharf-runs/builder-odds)"
RD fleet:repo--none gpt-big --why "x" > /dev/null 2>&1; check "$?" "3" "an id with no entry: exit 3"
for v in CLAUDE_UNATTENDED REGATTA_UNATTENDED; do
  env "$v=1" python3 "$QB" redraw fleet:repo--r5f gpt-big --why x "${QC[@]}" > "$T/out" 2>&1
  check "$?" "2" "redraw refuses an unattended caller ($v): a draw moved is the owner's word"
done
has "$T/out" "the next step waits for a run to end" "  in the cap's waiting words"
echo "  redraw to a vendor arm as dispatch's put makes one (the landing review, 2026-12-08)"
s4put r5g 'env={"DISPATCH_ARM": "opus-high:0:2026-12-31:0", "DISPATCH_MODE": "dnd"}' mode=dnd \
  'args=["--login-prefer", "--account", "acct-x", "--account-why", "the chain"]' account=acct-x
RD fleet:repo--r5g gpt-big --why "x" > "$T/out" 2>&1
check "$?:$(qarm repo--r5g):$(qget repo--r5g mode account args)" "0:gpt-big:3:2026-12-31:1:default  ['--needs', 'codex']" \
  "an inherited dnd mode lowered and the login preference dropped (a disarmed builder with no Claude login claims it)"
has "$T/out" "; mode dnd → default" "  said, as the dropped login is"
s4put r5l 'env={"DISPATCH_ARM": "opus-high:0:2026-12-31:0", "DISPATCH_MODE": "dnd"}' mode=dnd 'args=["--mode", "dnd"]'
RD fleet:repo--r5l gpt-big --why "x" > /dev/null 2>&1; check "$?:$(qget repo--r5l mode args)" "0:dnd ['--needs', 'codex', '--mode', 'dnd']" "a typed --mode stays, as dispatch's put keeps it"
s4put r5n 'env={"DISPATCH_ARM": "neon-high:6:2026-12-31:0"}' 'needs=["agy", "landings"]' 'args=["--needs", "agy,landings", "--priority", "high"]' arm_need=agy
RD fleet:repo--r5n gpt-mid --why "x" > /dev/null 2>&1
check "$?:$(qget repo--r5n needs args)" "0:['landings', 'codex'] ['--needs', 'landings,codex', '--priority', 'high']" "a landings need rides on in the flag (bad_args compares the two), so a host still claims it"
s4put r5h 'env={"DISPATCH_ARM": "opus-high:0:2026-12-31:0"}' 'args=["--if-room"]'
RD fleet:repo--r5h gpt-big --why "x" > "$T/out" 2>&1; check "$?:$(qarm repo--r5h)" "2:opus-high:0:2026-12-31:0" "an --if-room run to a vendor arm: refused (its fire would refuse it for good)"
s4put r5i 'env={"DISPATCH_ARM": "opus-high:0:2026-12-31:0"}' 'args=["--login-pin", "--account", "acct-x"]' account=acct-x
RD fleet:repo--r5i gpt-big --why "x" > "$T/out" 2>&1; check "$?:$(qarm repo--r5i)" "2:opus-high:0:2026-12-31:0" "a bound Claude login to a vendor arm: refused"
has "$T/out" "cannot carry a Claude --account constraint" "  saying why"
s4put r5j 'env={"DISPATCH_ARM": "gpt-big:3:2026-12-31:0"}' 'history=[{"i": 0, "arm": "gpt-big:3:2026-12-31:0", "cls": "unfinished", "code": "failed"}]'
RD fleet:repo--r5j gpt-mid --why "x" > /dev/null 2>&1; check "$?:$(qarm repo--r5j)" "2:gpt-big:3:2026-12-31:0" "a ledger step settled back to queued after its arm ran: refused, one arm per step"
s4put r5o 'env={"DISPATCH_ARM": "gpt-big:3:2026-12-31:0"}' continue=true
RD fleet:repo--r5o gpt-mid --why "x" > /dev/null 2>&1; check "$?" "2" "  a cut run to continue too"
s4put r5m 'env={"DISPATCH_ARM": "gpt-big:3:2026-12-31:0"}' 'history=[{"i": 0, "arm": "gpt-big:3:2026-12-31:0", "cls": "wait", "code": "vendor-preflight"}]'
RD fleet:repo--r5m gpt-mid --why "x" > /dev/null 2>&1; check "$?:$(qarm repo--r5m)" "0:gpt-mid:4:2026-12-31:1" "  a vendor pre-flight's hand-back is no arm that ran: re-drawn"
s4put r5k 'env={"DISPATCH_ARM": "gpt-big:3:2026-12-31:0"}' 'needs=["chrome"]' 'args=["--needs", "chrome"]'
RD fleet:repo--r5k gpt-mid --why "x" > "$T/out" 2>&1; check "$?:$(qarm repo--r5k)" "2:gpt-big:3:2026-12-31:0" "no host meets the new needs (chrome and codex): refused, never stranded"
has "$T/out" "no host meets it on gpt-mid" "  said"
echo "  redraw judges a principal-worker entry by its own key, as its fire does (the landing review)"
echo "opus-high=1,sonnet-high=1,argon-high=0,gpt-big=1,gpt-mid=1,carbon-high=1,neon-high=1,hydrogen-high=1,hydrogen-xhigh=1,opus-xhigh=0,neon-xhigh=1" > "$(cfg_own wharf-runs/builder-odds)"
s4put r5p brief_class=principal-worker 'env={"DISPATCH_ARM": "neon-xhigh:10:2026-12-31:0"}' 'needs=["agy"]' 'args=["--needs", "agy"]' arm_need=agy
RD fleet:repo--r5p neon-high --why x > "$T/out" 2>&1; check "$?:$(qarm repo--r5p)" "2:neon-xhigh:10:2026-12-31:0" "a principal entry to an arm its class never takes: refused, though builder-odds weighs it"
has "$T/out" "takes only opus-xhigh or neon-xhigh (wharf-runs/builder-odds-principal-worker)" "  naming its two arms and its own key"
RD fleet:repo--r5p opus-xhigh --why x > /dev/null 2>&1; check "$?:$(qarm repo--r5p)" "0:opus-xhigh:9:2026-12-31:1" "  and to opus-xhigh, which builder-odds weighs 0 here: re-drawn"
s4put r5q brief_class=gpt-big redraw_brief=principal-worker redraw_owed=neon-xhigh:10:2026-12-31:0 redraw_owed_at=1 'env={"DISPATCH_ARM": "neon-xhigh:10:2026-12-31:0"}' 'needs=["agy"]' 'args=["--needs", "agy"]' arm_need=agy
RD fleet:repo--r5q opus-xhigh --why x > /dev/null 2>&1; check "$?:$(qarm repo--r5q)" "0:opus-xhigh:9:2026-12-31:1" "  an owed entry by the class its fire read, not the put's (the fix round)"
rm -f "$(cfg_own wharf-runs/builder-odds)"
cat > "$T/redrawn.py" <<'PY'
import importlib.machinery, sys
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
c = q.coin_mod()
c.claude_override = lambda: True
e = {"id": "x", "state": "queued", "repo": "repo", "branch": "b", "needs": ["codex"], "args": ["--needs", "codex"],
     "env": {"DISPATCH_ARM": "gpt-big:3:2026-12-31:1"}, "arm_need": "codex", "put_at": 1000, "redrawn_at": 1000 + 10 * q.REDRAW_AGE}
print(q.redraw_op("q:k", "k", e, 1000 + 10 * q.REDRAW_AGE + 60), bool(q.redraw_op("q:k", "k", e, 1000 + 11 * q.REDRAW_AGE)))
PY
check "$(python3 "$T/redrawn.py" "$QB" 2>&1)" "None True" "the draw-override's sweep counts a redrawn entry's age from the owner's redraw, never undoing it at once"
printf 'laptop:feat-a\nbuildbox:feat-b\n' > "$(cfg_own wharf-runs/features)"
echo "  repin a finish (finish-as-task): every pin of a finish is held; an unpinned one moves as a build"
s4put r4k kind=finish host=laptop pin_kind=typed
RP fleet:repo--r4k buildbox > "$T/out" 2>&1; check "$?:$(qget repo--r4k host pin_kind)" "2:laptop typed" "a finish pinned by its put (--on here, the landing ladder: a typed pin_kind): refused, the pin kept"
has "$T/out" "a finish pinned to laptop — only that host can judge or run it" "  saying why"
RP fleet:repo--r4k any > /dev/null 2>&1; check "$?:$(qget repo--r4k host)" "2:laptop" "  nor unpinned"
check "$(grep -c 'the next step waits for a run to end' "$T/out")" "0" "  never in the cap's waiting words: no wait frees it"
s4put r4d kind=finish host=laptop pin_kind=typed "pinned_why=moved from this host's landing queue (finish-as-task)"
RP fleet:repo--r4d any > "$T/out" 2>&1; check "$?:$(qget repo--r4d host)" "2:laptop" "a finish drain_land moved here (a typed kind and a why): refused"
has "$T/out" "moved from this host's landing queue" "  naming its why"
s4put r4e kind=finish host=laptop "pinned_why=commits origin lacks in its worktree here (abc1234)"
RP fleet:repo--r4e buildbox > /dev/null 2>&1; check "$?:$(qget repo--r4e host)" "2:laptop" "a finish held_here pinned (no kind): refused"
s4put r4p kind=finish prefer=buildbox
RP fleet:repo--r4p buildbox > "$T/out" 2>&1; check "$?:$(qget repo--r4p host prefer)" "2: buildbox" "an unpinned finish is never pinned from here: refused (a pin of it would read held, and a Linux berth never claims one)"
has "$T/out" "a finish is never pinned from here" "  saying why"
RP fleet:repo--r4p laptop > /dev/null 2>&1; check "$?:$(qget repo--r4p host)" "2:" "  nor to this host"
RP fleet:repo--r4p any > "$T/out" 2>&1; check "$?:$(qget repo--r4p host pin_kind prefer kind)" "0:   finish" "  any: its preference dropped, any eligible host claims it"
s4put r4x kind=finish state=ended ran_on=buildbox outcome=launched
RP fleet:repo--r4x laptop > "$T/out" 2>&1; check "$?:$(qget repo--r4x state host)" "2:ended " "a finish's tombstone: no entry to repin"
has "$T/out" "it is ended — a pin moves a queued entry only" "  saying why"
s4put r4f host=buildbox pin_kind=typed running_on=buildbox
RP fleet:repo--r4f laptop > "$T/out" 2>&1; check "$?:$(qget repo--r4f host)" "2:buildbox" "an entry held for a run of its branch live on a host: refused"
has "$T/out" "its end frees it" "  saying what frees it"

echo "  cancel QID: one entry by its id, the owner's word"
"${Q4[@]}" --branch claude/laptop/2026-11-02-c4a > /dev/null 2>&1
CLAUDE_UNATTENDED=1 python3 "$QB" cancel fleet:repo--c4a "${QC[@]}" > "$T/out" 2>&1
check "$?:$(qget repo--c4a state)" "2:queued" "cancel by id refuses an unattended caller; the entry stays"
has "$T/out" "the next step waits for a run to end" "  saying why, in the cap's waiting words"
python3 "$QB" cancel fleet:repo--c4a "${QC[@]}" > "$T/out" 2>&1; check "$?:$(qget repo--c4a state)" "0:" "cancel by id: the queued fleet entry gone"
has "$T/out" "cancelled the queue entry fleet:repo--c4a" "  and says so"
python3 "$QB" cancel fleet:repo--c4a "${QC[@]}" > "$T/out" 2>&1; check "$?" "3" "cancel of an id with no entry: exit 3, as repin's"
s4put c4r state=running running_on=buildbox session=s-c4r
python3 "$QB" cancel fleet:repo--c4r "${QC[@]}" > "$T/out" 2>&1; check "$?:$(qget repo--c4r state)" "3:running" "cancel by id of an entry running on another host: exit 3, nothing cancelled"
has "$T/out" "a run is ended, not unqueued" "  saying what ends it"
python3 "$QB" cancel local=vault:repo--c4a "${QC[@]}" > /dev/null 2>&1; check "$?" "2" "cancel by id in a scope's queue: refused (its branch, on its host)"
python3 "$QB" cancel fleet:repo--c4a --repo "$T/repo" --branch claude/laptop/2026-11-02-c4a "${QC[@]}" > /dev/null 2>&1; check "$?" "2" "an id and a branch at once: refused"
python3 "$QB" cancel "${QC[@]}" > /dev/null 2>&1; check "$?" "2" "neither: refused"
python3 "$QB" cancel local=_land:repo--c4a "${QC[@]}" > "$T/out" 2>&1; check "$?" "2" "cancel by id in the old landing store (drained since finish-as-task): refused, the fleet's only"
echo "  cancel QID on a finish (finish-as-task): its tombstone left"
s4put c4l kind=finish
python3 "$QB" cancel fleet:repo--c4l "${QC[@]}" > "$T/out" 2>&1
check "$?:$(qget repo--c4l state outcome ran_on)" "0:ended cancelled None" "a queued finish cancelled by id: its tombstone, outcome cancelled (no sweep queues that tip again)"
has "$T/out" "cancelled the queue entry fleet:repo--c4l" "  said"
python3 "$QB" cancel fleet:repo--c4l "${QC[@]}" > "$T/out" 2>&1; check "$?:$(qget repo--c4l state)" "3:ended" "a finish's tombstone cancelled again: nothing to cancel (3), the tombstone kept"
has "$T/out" "is a finish that ended (cancelled): nothing to cancel" "  said"
s4put c4s kind=finish state=claimed running_on=laptop claimed_by=laptop job=org.example.claude.dispatch.repo.c4s.q1 claimed_at=$(date +%s)
: > "$T/running.org.example.claude.dispatch.repo.c4s.q1"; rm -f "$T/calls"
python3 "$QB" cancel fleet:repo--c4s "${QC[@]}" > "$T/out" 2>&1
check "$?:$(qget repo--c4s state):$(grep -c bootout "$T/calls")" "3:claimed:0" "a finish claimed here whose job runs is starting its run: never cancelled by id, its job left"
has "$T/out" "is starting its run — dispatch --end finish-c4s once it runs" "  naming the finish's topic for --end"
rm -f "$T/running.org.example.claude.dispatch.repo.c4s.q1"
python3 "$QB" cancel fleet:repo--c4s "${QC[@]}" > "$T/out" 2>&1
check "$?:$(qget repo--c4s state outcome ran_on):$(grep -c bootout "$T/calls")" "0:ended cancelled laptop:1" "  its job gone and no run behind it: cancelled, its tombstone naming the host, the job booted out"
s4put c4q kind=finish state=running running_on=laptop session=s-c4q job=org.example.claude.dispatch.repo.c4q.q1
: > "$T/running.org.example.claude.dispatch.repo.c4q.q1"
python3 "$QB" cancel fleet:repo--c4q "${QC[@]}" > "$T/out" 2>&1; check "$?:$(qget repo--c4q state)" "3:running" "a finish running here: a run is ended, not unqueued"
has "$T/out" "dispatch --end finish-c4q" "  the --end hint names the finish's run"
rm -f "$T/running.org.example.claude.dispatch.repo.c4q.q1"
"${Q4[@]}" --branch claude/laptop/2026-11-02-c4b --by s-other > /dev/null 2>&1
CLAUDE_UNATTENDED=1 python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-11-02-c4b "${QC[@]}" > "$T/out" 2>&1
check "$?:$(qget repo--c4b state)" "2:queued" "the branch road refuses an unattended caller another session's queued entry"
s4put c4w state=waiting running_on=laptop by=s-other job=org.example.claude.dispatch.repo.c4w.q1
rm -f "$T/calls"
CLAUDE_UNATTENDED=1 python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-11-02-c4w "${QC[@]}" > "$T/out" 2>&1
check "$?:$(qget repo--c4w state):$(grep -c bootout "$T/calls" 2>/dev/null || echo 0)" "2:waiting:0" "  and another session's entry waiting here, its job never booted out"
has "$T/out" "the next step waits for a run to end" "  in the cap's waiting words"
# The caller's own run: this suite's shell is the known ancestor. Inject just
# that observation; the real CLI parser, record reader and cancellation guard
# still judge the call, including the live-pid check. No production seam.
cat > "$T/cancel-own.py" <<'PY'
import importlib.machinery, sys
q = importlib.machinery.SourceFileLoader("own_queue", sys.argv[1]).load_module()
q._ANC.append([(int(sys.argv[2]), "fixture-shell")])
q.rc_mod().proc_start = lambda pid: "Thu Jan 1 00:00:00 2026"
sys.exit(q.main(sys.argv[3:]))
PY
RECS4="$HL/Logs/claude-weekly/run-seed-runs"; mkdir -p "$RECS4"
printf '{"session": "s-mine", "pid": %s, "proc_start": "%s", "started": %s, "topic": "c4b", "repo": "%s"}' "$$" \
  "Thu Jan 1 00:00:00 2026" "$(date +%s)" "$T/repo" > "$RECS4/mine.json"
"${Q4[@]}" --branch claude/laptop/2026-11-02-c4b --by s-mine --replace > /dev/null 2>&1
check "$(qget repo--c4b by)" "s-mine" "  (the entry now its own run's step)"
CLAUDE_UNATTENDED=1 python3 "$T/cancel-own.py" "$QB" "$$" cancel --repo "$T/repo" --branch claude/laptop/2026-11-02-c4b "${QC[@]}" > /dev/null 2>&1
check "$?:$(qget repo--c4b state)" "0:" "  its own run's step (by its record, found by ancestry): cancelled"
s4put c4y state=running running_on=laptop session=s-mine by=s-parent job=org.example.claude.dispatch.repo.c4y.q1
CLAUDE_UNATTENDED=1 python3 "$T/cancel-own.py" "$QB" "$$" cancel --repo "$T/repo" --branch claude/laptop/2026-11-02-c4y "${QC[@]}" > "$T/out" 2>&1
check "$?:$(qget repo--c4y state)" "0:running" "  its own running entry (its session, though another put it): no refusal, the --end hint, as on main"
has "$T/out" "a run is ended, not unqueued: dispatch --end c4y" "    said"
rm -f "$RECS4/mine.json"
"${Q4[@]}" --branch claude/laptop/2026-11-02-c4d > /dev/null 2>&1
python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-11-02-c4d "${QC[@]}" > /dev/null 2>&1
check "$?:$(qget repo--c4d state)" "0:" "  an attended caller: the branch road as before"
"${Q4[@]}" --branch claude/laptop/2026-11-02-c4x > /dev/null 2>&1
mv "$T/queue.git" "$T/queue.git.away"
python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-11-02-c4x "${QC[@]}" > "$T/out" 2>&1; rc=$?
mv "$T/queue.git.away" "$T/queue.git"
check "$rc" "4" "the branch road's cancel with the home unreachable: in the outbox, exit 4 (no receipt reads it as done)"
has "$T/out" "in the outbox: the home is unreachable" "  said"
rm_own "$HL/Caches/run-seed/queue/outbox"
# D4 (answered A): --no-fleet, the pre-review form's peer leg (never landed; the leg now carries DISPATCH_CANCEL_BY,
# read as --for-session, below); dispatch's --on leg judges the fleet here first with --fleet-only
"${Q4[@]}" --branch claude/laptop/2026-11-02-c4n --by s-other > /dev/null 2>&1
CLAUDE_UNATTENDED=1 python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-11-02-c4n --no-fleet "${QC[@]}" > "$T/out" 2>&1
check "$?:$(qget repo--c4n state)" "1:queued" "D4: --no-fleet (the peer leg of an unattended --cancel) judges no fleet entry: kept"
check "$(grep -c 'waits for a run to end' "$T/out")" "0" "  nor refused: the sender's side judged it"
python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-11-02-c4n --no-fleet "${QC[@]}" > /dev/null 2>&1
check "$?:$(qget repo--c4n state)" "1:queued" "  an attended caller's --no-fleet too: it only narrows"
CLAUDE_UNATTENDED=1 python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-11-02-c4n --fleet-only "${QC[@]}" > /dev/null 2>&1
check "$?:$(qget repo--c4n state)" "2:queued" "  --fleet-only (the --on leg's judgement here): another session's fleet entry still refused"
python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-11-02-c4n --no-fleet --fleet-only "${QC[@]}" > /dev/null 2>&1
check "$?:$(qget repo--c4n state)" "2:queued" "  both flags: refused"
python3 "$QB" cancel fleet:repo--c4n --no-fleet "${QC[@]}" > /dev/null 2>&1
check "$?:$(qget repo--c4n state)" "2:queued" "  a QID with either: refused (the page's road is never narrowed)"
python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-11-02-c4n --fleet-only "${QC[@]}" > /dev/null 2>&1
check "$?:$(qget repo--c4n state)" "0:" "  an attended --fleet-only cancels the fleet entry"
VAULTQ="$HL/Caches/run-seed/queue-local/vault"
s4put c4o store=vault
check "$(ls "$VAULTQ" | grep -c c4o)" "1" "  (an entry in a scope's node-local queue here)"
python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-11-02-c4o --fleet-only "${QC[@]}" > /dev/null 2>&1
check "$?:$(ls "$VAULTQ" | grep -c c4o)" "1:1" "  --fleet-only leaves this host's local stores to the far side's leg"
python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-11-02-c4o --no-fleet "${QC[@]}" > /dev/null 2>&1
check "$?:$(ls "$VAULTQ" | grep -c c4o)" "0:0" "  --no-fleet still judges this host's local stores"
# the finish review: the peer leg judges as the caller (--for-session SID, carried as DISPATCH_CANCEL_BY), every store
"${Q4[@]}" --branch claude/laptop/2026-11-02-c4f --by s-other > /dev/null 2>&1
python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-11-02-c4f --for-session - "${QC[@]}" > "$T/out" 2>&1
check "$?:$(qget repo--c4f state)" "2:queued" "--for-session -: an attended process judges as an unattended caller with no run: another session's entry refused"
has "$T/out" "the next step waits for a run to end" "  in the cap's waiting words"
s4put c4g store=vault by=s-other
python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-11-02-c4g --for-session s-mine "${QC[@]}" > /dev/null 2>&1
check "$?:$(ls "$VAULTQ" | grep -c c4g)" "2:1" "  …and this host's local stores alike: another session's entry there kept"
s4put c4e kind=finish by=s-other
python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-11-02-c4e --for-session s-mine "${QC[@]}" > /dev/null 2>&1
check "$?:$(qget repo--c4e state)" "2:queued" "  another session's finish: refused, no tombstone"
python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-11-02-c4e --for-session s-other "${QC[@]}" > /dev/null 2>&1
check "$?:$(qget repo--c4e state outcome)" "0:ended cancelled" "  the session's own finish: cancelled, its tombstone left"
CLAUDE_UNATTENDED=1 python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-11-02-c4e "${QC[@]}" > "$T/out" 2>&1
check "$?:$(qget repo--c4e state)" "0:ended" "  its tombstone on the branch road, even for an unattended caller: said, nothing refused or cancelled"
has "$T/out" "is a finish that ended (cancelled)" "  said"
s4put c4h state=waiting running_on=laptop by=s-mine job=org.example.claude.dispatch.repo.c4h.q1
rm -f "$T/calls"
python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-11-02-c4h --for-session s-mine "${QC[@]}" > /dev/null 2>&1
check "$?:$(qget repo--c4h state):$(grep -c bootout "$T/calls" 2>/dev/null)" "0::1" "  the caller's own step waiting here: cancelled, its job booted out (a run's own step, from any host)"
python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-11-02-c4f --for-session s-other "${QC[@]}" > /dev/null 2>&1
check "$?:$(qget repo--c4f state)" "0:" "  the session's own queued entry: cancelled"
python3 "$QB" cancel fleet:repo--c4f --for-session s-x "${QC[@]}" > /dev/null 2>&1
check "$?" "2" "  a QID with --for-session: refused"
# the re-landing's finish review: an unattended caller is judged by its own record, never by a session it names
"${Q4[@]}" --branch claude/laptop/2026-11-02-c4u --by s-other > /dev/null 2>&1
CLAUDE_UNATTENDED=1 python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-11-02-c4u --for-session s-other "${QC[@]}" > "$T/out" 2>&1
check "$?:$(qget repo--c4u state)" "2:queued" "an unattended caller's --for-session naming another session: refused, the entry kept"
has "$T/out" "the next step waits for a run to end" "  in the cap's waiting words"
python3 "$QB" cancel fleet:repo--c4u "${QC[@]}" > /dev/null 2>&1
s4put c4m store=vault
"${Q4[@]}" --branch claude/laptop/2026-11-02-c4m --by s-other > /dev/null 2>&1
python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-11-02-c4m --for-session s-other "${QC[@]}" > /dev/null 2>&1
check "$?:$(qget repo--c4m state):$(ls "$VAULTQ" | grep -c c4m)" "2::1" "  one entry cancelled and one refused: exit 2, never read as done"
python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-11-02-c4m "${QC[@]}" > /dev/null 2>&1; check "$?:$(ls "$VAULTQ" | grep -c c4m)" "0:0" "  (the scope's entry then cancelled by its branch, attended)"
python3 "$QB" cancel 'local=vault:../x' "${QC[@]}" > "$T/out" 2>&1; check "$?" "2" "cancel by an id whose key names a path out of a store: refused (no local store by id)"
check "$(python3 "$QB" caller-session "${QC[@]}")" "-" "caller-session: no run record of the caller here: -"

echo "  features: what hosts sample puts in the row"
check "$(python3 "$QB" features --host laptop "${QC[@]}")" '{"features": ["feat-a"], "high_slot_below": 0, "host": "laptop", "line": true, "protocol": 6}' "a host's feature names, as the claim reads them"
check "$(python3 "$QB" features --host elsewhere "${QC[@]}")" '{"features": [], "high_slot_below": 0, "host": "elsewhere", "line": false, "protocol": 6}' "a host no line names: none, and said"
check "$(DISPATCH_HOST=buildbox python3 "$QB" features)" '{"features": ["feat-b"], "high_slot_below": 0, "host": "buildbox", "line": true, "protocol": 6}' "with no --host, this host's"
rm -f "$(cfg_own wharf-runs/features)"
qreset

echo "  dispatch-rc settle --stale: the peer records no run is behind"
PR="$HL/Logs/claude-weekly/run-seed-runs/peer"; mkdir -p "$PR"
hago() { python3 -c 'import datetime, sys; print((datetime.datetime.now().astimezone() - datetime.timedelta(hours=float(sys.argv[1]))).isoformat())' "$1"; }
prec() {   # name hours-ago session [worktree] [extra json]
  python3 -c 'import json, sys; d = {"host": "buildbox", "topic": sys.argv[2], "session": sys.argv[4], "started": sys.argv[3], "ended": None, "outcome": None, "pr": None, "gate": None}
if sys.argv[5]: d["worktree"] = sys.argv[5]
d.update(json.loads(sys.argv[6] or "{}"))
json.dump(d, open(sys.argv[1], "w"))' "$PR/$1.json" "$1" "$(hago "$2")" "$3" "${4:-}" "${5:-}"
}
lstate() {   # worktree session ended(json) [outcome] [pr]: a landing state in the worktree's git dir, as autofinish-run keeps it
  mkdir -p "$1/.git/claude"
  python3 -c 'import json, sys; json.dump({"session": sys.argv[2], "ended": json.loads(sys.argv[3]), "outcome": sys.argv[4] or None, "pr": int(sys.argv[5]) if sys.argv[5] else None, "gate": None}, open(sys.argv[1], "w"))' \
    "$1/.git/claude/autofinish.json" "$2" "$3" "${4:-}" "${5:-}"
}
prec old 50 s-old
prec gated 50 s-gated "" '{"gate": "held"}'
prec young 2 s-young
prec answered 50 s-ans "" "{\"answered\": \"$(hago 1)\"}"
lstate "$T/wt-live" s-live null; prec live 50 s-live "$T/wt-live"
lstate "$T/wt-done" s-done '"2026-11-01T10:00:00"' launched 42; prec done 50 s-done "$T/wt-done"
mkdir -p "$T/wt-wait/.git/claude"; printf '{"session": "s-wait", "pid": %s}' "$$" > "$T/wt-wait/.git/claude/autofinish-waiter.json"; prec wait 50 s-wait "$T/wt-wait"
lstate "$T/wt-other" s-newer null; prec other 50 s-other "$T/wt-other"
printf 'gitdir: %s\n' "$T/wt-done/.git" > "$T/wt-file.git"; mkdir -p "$T/wt-file"; mv "$T/wt-file.git" "$T/wt-file/.git"
prec gitfile 50 s-done "$T/wt-file"
prec ended 60 s-ended "" '{"ended": "2026-11-01T09:00:00", "outcome": "launched"}'
mkdir -p "$T/wt-torn/.git/claude"; printf '{' > "$T/wt-torn/.git/claude/autofinish.json"; prec torn 50 s-torn "$T/wt-torn"
mkdir -p "$T/wt-ptr"; : > "$T/wt-ptr/.git"; prec ptr 50 s-ptr "$T/wt-ptr"
cp "$PR/ended.json" "$T/ended.before"
RC=(python3 "$B/dispatch-rc")
"${RC[@]}" settle --stale --dry-run > "$T/out" 2>&1; check "$?" "0" "settle --dry-run"
check "$(grep -c 'would end' "$T/out"):$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["ended"])' "$PR/old.json")" "6:None" "  lists what it would end, writes nothing"
"${RC[@]}" settle --stale --older-than 5 > "$T/out" 2>&1; check "$?" "2" "an age under the peer's wait (9 h): refused"
"${RC[@]}" settle --stale --older-than nan > "$T/out" 2>&1; check "$?" "2" "an age that is no number (nan) is no age past the floor: refused"
"${RC[@]}" settle --stale --older-than x > /dev/null 2>&1; check "$?" "1" "an age that does not read: the usage"
CLAUDE_UNATTENDED=1 "${RC[@]}" settle --stale > "$T/out" 2>&1; check "$?" "0" "settle ends no work: any caller may (the Engine room's one kind)"
pend() { python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(bool(d.get("ended")), d.get("outcome"), d.get("pr"))' "$PR/$1.json"; }
check "$(pend old)" "True settled None" "a record days old, no state or waiter here: ended, settled"
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["gate"])' "$PR/gated.json")" "held" "  its own gate kept: an end never blanks what it held"
check "$(pend other)" "True settled None" "  one whose worktree's state is another session's: this run's state is gone, settled"
check "$(pend done)" "True launched 42" "a record whose landing state here ended: its end copied (outcome, PR)"
check "$(pend gitfile)" "True launched 42" "  a worktree whose .git is a file naming its git dir: read through it"
check "$(pend young)" "False None None" "a record younger than the age: kept (the peer may run it)"
check "$(pend answered)" "False None None" "a record the peer answered within the age: kept"
check "$(pend live)" "True settled None" "a landing state here with no end of that session: ended, settled (finish-as-task: no sweep asks the peer, and no run here ends a state the peer road left)"
check "$(pend wait)" "False None None" "its waiter here alive: kept"
check "$(cmp -s "$PR/ended.json" "$T/ended.before" && echo same)" "same" "a record that has its end is never rewritten"
check "$(pend torn)" "False None None" "a landing state that is there but does not read: unknown, kept"
check "$(pend ptr)" "False None None" "a worktree's .git pointer that is there but empty: unknown, kept"
has "$T/out" "6 stale peer record(s) ended, 5 kept" "the count said"
has "$T/out" "kept     finish-torn on buildbox — this host's landing state of it is there but does not read" "  each kept one with why"
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["settled"][:6])' "$PR/old.json")" "stale:" "  the end says it was settled as stale"
"${RC[@]}" settle --stale > "$T/out" 2>&1
has "$T/out" "0 stale peer record(s) ended" "a second settle finds none"
prec ro 50 s-ro; chmod a-w "$PR"
"${RC[@]}" settle --stale > "$T/out" 2>&1; rc=$?; chmod u+w "$PR"
if [ "$(id -u)" = 0 ]; then echo "  --   skipped: root writes a read-only folder"; else
check "$rc:$(pend ro)" "3:False None None" "a record that will not write: exit 3, never read as done"; has "$T/out" "1 not written" "  said"; fi
"${RC[@]}" settle > /dev/null 2>&1; check "$?" "1" "settle without --stale: the usage, nothing done"
"${RC[@]}" status > "$T/out" 2>&1
has "$T/out" "finish-old" "status lists a settled record…"
check "$(grep -A0 'finish-old' "$T/out" | grep -c 'no end here yet')" "0" "  …as ended, no longer sent with no end"
rm_own "$PR" "$T"/wt-* "$HL/Caches/run-seed/queue-local/vault"

unset DISPATCH_SSH DISPATCH_ORCA DISPATCH_SHEEP_PRESS DISPATCH_KICK_SYNC

echo "ask-resume-road S1 (docs/ask-resume-road-2026-11-06.md): the relayed state — a RELAYED end keeps the build's entry"
qreset
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
git -C "$HW" push -q origin $HB2 2>/dev/null
RB=claude/laptop/2026-11-09-relay
# rlrun BRANCH SESSION [REPO]: a running entry of BRANCH on laptop, its args, env and needs set, as a claim and a
# `started` word leave it (written directly: the claim's own roads are the cases above)
cat > "$T/rl.py" <<'PY2'
import importlib.machinery, json, os, sys
q = importlib.machinery.SourceFileLoader("dq", os.environ["QB"]).load_module()
case = sys.argv[1]
if case == "run":
    branch, sid, repo = sys.argv[2], sys.argv[3], str(q.Path(sys.argv[4]).resolve())
    k = q.key_of(repo, branch)
    e = {"id": "rl-" + sid, "key": k, "repo": q.repo_word(repo), "branch": branch, "topic": q.topic_of(branch),
         "state": "running", "kind": "build", "priority": "high", "queued_at": q.now() - 600, "claimed_at": q.now() - 300,
         "claimed_by": "laptop", "running_on": "laptop", "session": sid, "by": "s-asker", "prefer": "laptop", "host": "",
         "args": ["--model", "opus", "--needs", "feat-a", "--note", "build S1"], "env": {"DISPATCH_MODE": "dnd", "DISPATCH_SKIPPER": "sk-1"},
         "needs": ["feat-a"], "mode": "dnd", "job": "org.example.claude.dispatch.x.q1"}
    print(q.Fleet(q.home()).do([{"op": "put", "key": k, "entry": e}], "a running entry")[0])
elif case == "set":
    k, fields = sys.argv[2], json.loads(sys.argv[3])
    print(q.Fleet(q.home()).do([{"op": "set", "key": k, "fields": fields, "cond": {}}], "a test's set")[0])
elif case == "pure":
    out = []
    rel = {"id": "r", "branch": "claude/x/2026-11-09-t", "repo": "r", "state": "relayed", "kind": "build", "running_on": None,
           "session": "", "by": "s-asker", "args": ["--note", "x"], "relayed_at": 1, "ran_on": "laptop"}
    out.append("claimable=%s" % q.claimable(dict(rel), "laptop"))
    es = {"k": dict(rel)}
    out.append("same=%s/%s" % q.apply_op(es, {"op": "put", "key": "k", "entry": {"id": "n", "branch": rel["branch"], "repo": "r",
                                                                                   "state": "queued", "by": "s-p", "queued_at": 2}}))
    out.append("state=%s,id=%s" % (es["k"]["state"], es["k"]["id"]))
    es = {"k": dict(rel)}
    out.append("other=%s/%s" % q.apply_op(es, {"op": "put", "key": "k", "entry": {"id": "o", "branch": "claude/y/2026-11-09-t", "repo": "r",
                                                                                    "state": "queued", "by": "s-p", "queued_at": 2}}))
    out.append("now=%s" % es["k"]["branch"])
    es = {"k": dict(rel)}
    out.append("finish=%s/%s" % q.apply_op(es, {"op": "put", "key": "k", "entry": {"id": "f", "branch": rel["branch"], "repo": "r",
                                                                                     "state": "queued", "kind": "finish", "tip": "a" * 40,
                                                                                     "finish": {"by": "sweep"}, "queued_at": 2}}))
    # end_op: RELAYED only for a build, never past an outcome; any other word removes as before
    run = dict(rel, state="running", running_on="laptop", session="s-1")
    out.append("end=%s/%s/%s/%s" % (q.end_op("k", run, {"session": "s-1"}, closing="relayed")["op"],
                                    q.end_op("k", run, {"session": "s-1"}, closing="done")["op"],
                                    q.end_op("k", run, {"session": "s-1"}, outcome="died", closing="relayed")["op"],
                                    q.end_op("k", dict(run, kind="finish"), {"session": "s-1"}, closing="relayed")["fields"]["state"]))
    op = q.end_op("k", run, {"session": "s-1"}, closing="relayed", at=7)
    # a same-arm put over a relayed entry is fresh (main removed the entry at the end), never marked vendor_started,
    # which would bar its re-draw for good; over a running entry of that arm it still is (round 2's finding)
    arm = {"DISPATCH_ARM": "argon-high:2:2026-12-31:0"}
    vs = []
    for st, sess in (("relayed", ""), ("running", "s-run")):
        es = {"k": dict(rel, state=st, session=sess, started=5, env=arm, running_on="laptop" if st == "running" else None)}
        q.apply_op(es, {"op": "put", "key": "k", "replace": st == "running", "entry": {"id": "v", "branch": rel["branch"], "repo": "r",
                                                                                   "state": "queued", "by": "s-p", "queued_at": 2, "env": dict(arm)}})
        vs.append(str(bool(es["k"].get("vendor_started"))))
    out.append("arm=%s" % "/".join(vs))
    out.append("fields=%s" % ",".join("%s:%s" % (f, op["fields"][f]) for f in ("state", "relayed_at", "ran_on", "running_on", "session", "job", "prefer_off")))
    print(" ".join(out))
elif case == "main":
    # main's apply_op, from the last commit before S1, against a relayed entry: the mixed-version answer a host
    # predating S1 gives a plain put (the design's Risks: "busy relayed on ?"; sync.py bounds the window to hours)
    old = importlib.machinery.SourceFileLoader("dq_old", sys.argv[2]).load_module()
    assert not hasattr(old, "RELAYED")
    es = {"k": {"id": "r", "branch": "claude/x/2026-11-09-t", "repo": "r", "state": "relayed", "kind": "build", "running_on": None,
                "session": "", "by": "s-asker"}}
    print(old.apply_op(es, {"op": "put", "key": "k", "entry": {"id": "n", "branch": "claude/x/2026-11-09-t", "repo": "r",
                                                                "state": "queued", "by": "s-p", "queued_at": 2}}),
          old.claimable(es["k"], "laptop"))
PY2
rl() { QB="$QB" DISPATCH_HOST=laptop python3 "$T/rl.py" "$@"; }
rlend() { python3 "$QB" ended --repo "$T/repo" --branch "$1" --session "$2" ${3:+--closing "$3"} "${QC[@]}" > /dev/null 2>&1; }
check "$(rl pure)" "claimable=it is relayed same=True/queued state=queued,id=n other=True/queued now=claude/y/2026-11-09-t finish=True/queued end=set/remove/remove/ended arm=False/True fields=state:relayed,relayed_at:7,ran_on:laptop,running_on:None,session:,job:None,prefer_off:None" \
  "apply_op and end_op: no host claims it; a put of the branch, another branch's of the key, and a finish all replace it; only a build's RELAYED end with no outcome keeps it, a finish keeps its tombstone"

rl run $RB s-rl "$T/repo" > /dev/null
rlend $RB s-rl relayed; check "$?" "0" "dispatch-queue ended --closing relayed: exit 0"
check "$(qget repo--relay state running_on session ran_on job priority)" "relayed None  laptop None high" "a RELAYED end keeps the build's entry: state relayed, freed, its session cleared, the host it ran on"
check "$(qget repo--relay args)" "['--model', 'opus', '--needs', 'feat-a', '--note', 'build S1']" "  its args intact"
check "$(qget repo--relay env needs mode by)" "DISPATCH_MODE,DISPATCH_SKIPPER ['feat-a'] dnd s-asker" "  its env, needs, mode and waiter intact"
check "$(qget repo--relay relayed_at | grep -c '^[0-9][0-9]*$')" "1" "  relayed_at stamped"
check "$(grep '"event": "ended"' "$QL" | tail -1 | python3 -c 'import json, sys; d = json.loads(sys.stdin.read()); print(d["result"], d["closing"])')" "set relayed" "  queue.jsonl's ended line says the closing word"
rlend $RB s-rl; check "$(qget repo--relay state)" "relayed" "  a replayed end of that run (no closing) moves nothing: its session is gone from the entry"
python3 "$QB" has --repo "$T/repo" --branch $RB "${QC[@]}" > /dev/null 2>&1; check "$?" "0" "  has: no entry of the branch (the readers' held question; relayed is no step)"
python3 "$QB" list "${QC[@]}" > "$T/out" 2>&1
has "$T/out" "relayed high · ran on laptop, relayed 0 min ago: waits for an answer" "dispatch --queue lists it, waiting for an answer"
python3 "$QB" list --json "${QC[@]}" > "$T/out" 2>&1
check "$(python3 -c 'import json, sys; print([e["state"] for e in json.load(open(sys.argv[1]))["entries"]])' "$T/out")" "['relayed']" "  and --json carries it, for the readers that skip it"
claim_as laptop
check "$(qget repo--relay state claimed_by)" "relayed None" "no host claims it (the claim)"
python3 "$QB" watch fleet:repo--relay --for 0 "${QC[@]}" > "$T/out" 2>&1; check "$?" "3" "watch exits 3 on a relayed entry: its run ended, only an answer starts the branch again"
"${Q5[@]}" --branch $RB > /dev/null 2>&1; check "$?" "0" "a plain put of the branch over it: exit 0…"
check "$(qget repo--relay state args)" "queued []" "  …the put's own entry replaces it (today's --note road; S2 copies the entry)"
qreset

rl run $RB s-rl "$T/repo" > /dev/null; rlend $RB s-rl relayed
python3 "$QB" enqueue --repo "$T/repo" --branch claude/studio/2026-11-09-relay "${QC[@]}" > /dev/null 2>&1; check "$?" "0" "another branch's put of the same key: exit 0…"
check "$(qget repo--relay state branch)" "queued claude/studio/2026-11-09-relay" "  …it replaces the relayed entry, as it replaces a tombstone"
qreset

rl run $RB s-rl "$T/repo" > /dev/null; rlend $RB s-rl done
check "$(qget repo--relay state)" "" "any other closing word (done) removes the entry, as before"
qreset
rl run $RB s-rl "$T/repo" > /dev/null; rlend $RB s-rl
check "$(qget repo--relay state)" "" "  and so does no word at all"
qreset

echo "  cancel: a relayed entry goes as a queued one; an unattended caller is refused another session's"
rl run $RB s-rl "$T/repo" > /dev/null; rlend $RB s-rl relayed
CLAUDE_UNATTENDED=1 python3 "$QB" cancel --repo "$T/repo" --branch $RB "${QC[@]}" > "$T/out" 2>&1; check "$?" "2" "an unattended caller, another session's relayed entry: refused, exit 2"
has "$T/out" "cancelling another session's queue entry" "  said with the owner's words"
check "$(qget repo--relay state)" "relayed" "  and the entry stays"
python3 "$QB" cancel --repo "$T/repo" --branch $RB "${QC[@]}" > "$T/out" 2>&1; check "$?" "0" "the owner's cancel: exit 0…"
has "$T/out" "cancelled the queue entry fleet:repo--relay" "  …said…"
check "$(qget repo--relay state)" "" "  …and the entry is gone (no tombstone: a build)"
qreset

echo "  the sweep: the record's closing word, the TTL, origin's branch gone, a held pin released once pushed"
RECS="$HL/Logs/claude-weekly/run-seed-runs"
rl run $RB s-sw "$T/repo" > /dev/null
mkdir -p "$RECS"
printf '{"session": "s-sw", "branch": "%s", "repo": "%s", "topic": "relay", "ended": %s, "end_reason": "orphaned: its watcher was gone; idle 2 min", "closing": "relayed"}' \
  "$RB" "$(cd "$T/repo" && pwd -P)" "$(date +%s)" > "$RECS/sw.json"
python3 "$QB" sweep --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null 2>&1
check "$(qget repo--relay state running_on ran_on)" "relayed None laptop" "a running entry whose record ended with closing relayed (a reaped run, its dispatch gone): the sweep keeps it relayed"
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 7 * 86400 + 60 )) python3 "$QB" sweep --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null 2>&1
check "$(qget repo--relay state)" "" "past RELAYED_TTL (7 days) any host's sweep removes it…"
has "$QL" '"event": "relayed-gone"' "  …said in queue.jsonl"
qreset
rl run $RB s-sw2 "$T/repo" > /dev/null
mkdir -p "$RECS"
printf '{"session": "s-sw2", "branch": "%s", "repo": "%s", "topic": "relay", "ended": %s, "end_reason": "idle 1 min", "closing": "done"}' \
  "$RB" "$(cd "$T/repo" && pwd -P)" "$(date +%s)" > "$RECS/sw2.json"
python3 "$QB" sweep --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null 2>&1
check "$(qget repo--relay state)" "" "  a record ended on another closing word: the sweep removes the entry, as before"
qreset

rl run $HB2 s-h "$T/hrepo" > /dev/null
hunpushed relay1
python3 "$QB" ended --repo "$T/hrepo" --branch $HB2 --session s-h --closing relayed "${QC[@]}" > /dev/null 2>&1
check "$(qget hrepo--held state host prefer pinned_why | cut -c1-48)" "relayed laptop  commits origin lacks in its work" "a RELAYED end with a commit origin lacks: kept relayed, held here (free_fields)"
python3 "$QB" sweep --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null 2>&1
check "$(qget hrepo--held state host | cut -c1-14)" "relayed laptop" "  its host's sweep keeps the pin while the commit is unpushed"
git -C "$HW" push -q origin $HB2
python3 "$QB" sweep --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null 2>&1
check "$(qget hrepo--held state host prefer pinned_why)" "relayed  laptop None" "  pushed since: the sweep releases the held pin to a preference, the entry still relayed"
git --git-dir="$T/horigin.git" update-ref -d refs/heads/$HB2
DISPATCH_HOST=buildbox python3 "$QB" sweep --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null 2>&1
check "$(qget hrepo--held state)" "relayed" "origin's branch gone: another host's sweep leaves it (the host it ran on reads origin)…"
python3 "$QB" sweep --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null 2>&1
check "$(qget hrepo--held state)" "" "  …and the host it ran on removes it"
git -C "$HW" push -q origin $HB2
qreset

echo "  the mixed-version answer: main's apply_op from before S1 against a relayed entry"
OLDQ=""
# beside a link to the module's lib/ (it imports core_path from there, by its own folder)
mkdir -p "$T/olddq/bin"; ln -sfn "$B/../lib" "$T/olddq/lib"
# the parent of the commit that added RELAYED: main's code from just before S1, however far main moves on
c=$(git -C "$B/.." log --format=%H --reverse -S'RELAYED = "relayed"' -- bin/dispatch-queue 2>/dev/null | head -1)
if [ -n "$c" ] && git -C "$B/.." show "$c^:./bin/dispatch-queue" > "$T/olddq/bin/dispatch-queue" 2>/dev/null \
    && ! grep -q '^RELAYED = ' "$T/olddq/bin/dispatch-queue"; then
  OLDQ="$T/olddq/bin/dispatch-queue"
fi
if [ -n "$OLDQ" ]; then
  check "$(rl main "$OLDQ")" "(False, 'busy relayed on ?') it is relayed" "a host predating S1 answers a plain put over a relayed entry 'busy relayed on ?' and never claims it (the design's Risks)"
else
  echo "  --   skipped: a shallow clone holds no commit before S1's (CI's fetch-depth); a full clone runs it"
fi

echo "  dispatch's queue_ended: the screen road passes the closing word; the vendor road its record, and relayed on a RELAYED last reply (S7)"
check "$(grep -c '\[ -n "\$qback" \] || queue_ended rc$' "$B/dispatch")" "1" "the screen road's end calls queue_ended rc"
check "$(grep -c 'run_headless; queue_ended; stored_end; attempt_close; yolo_launch' "$B/dispatch") $(grep -c '^  queue_ended vendor$' "$B/dispatch")" "1 1" "  the headless road calls it bare (then S7's store end); the vendor road passes its record"
sed -n '/^requeued_end() {/,/^}/p;/^_head_origin_tip() {/,/^}/p;/^_judge_build_proof() {/,/^}/p;/^_classify_build_end() {/,/^}/p;/^queue_ended() {/,/^}/p' "$B/dispatch" > "$T/qended.sh"
cat > "$T/qended-run.sh" <<'SH'
. "$1"
Q="$2"; repo="$3"; branch="$4"; sid="$5"; state="$6"; start=0 probe=0 fromq=fleet:x; core="${10:-}"
wt="$repo"; here="${8%/bin/dispatch}"; rc=0; p_review=""; p_keel=""; dforge=none; yolo=0; mode=default; handed=0
qctx=(--cap 3 --launchctl "$7" --prefix org.example.claude --jobbin "$8")
queue_on() { return 0; }
yolo_judge() { return 1; }   # this legacy relay fixture supplies no completion spec
declined() { :; }
queue_ended ${9:-}
SH
qe_road() {   # ROAD(rc|vendor|"") CLOSING [LAST_ANSWER]: a running entry ended by queue_ended on that road
  qreset; rl run $RB s-qe "$T/repo" > /dev/null
  python3 -c 'import json, sys
print(json.dumps({"session": "s-qe", "closing": sys.argv[1], "repo": sys.argv[2], "branch": sys.argv[3], "mode": "vendor", "outcome": "held",
                  "end_reason": "pending decision", "turns": 1, "exit": 1, "last_answer": sys.argv[4]}))' "$2" "$T/repo" "$RB" "${3:-}" > "$T/qe-state.json"
  bash "$T/qended-run.sh" "$T/qended.sh" "$QB" "$T/repo" $RB s-qe "$T/qe-state.json" "$T/launchctl" "$B/dispatch" "$1" "$B/../../regatta/hooks" > "$T/qe-output" 2>&1 || {
    echo "queue_ended fixture failed"; cat "$T/qe-output"; return 1;
  }
  qget repo--relay state
}
check "$(qe_road rc relayed)" "relayed" "queue_ended rc, the record's closing relayed: the entry kept relayed"
check "$(qe_road '' relayed)" "" "  queue_ended bare (the headless road), the same record: removed, as before"
check "$(qe_road vendor relayed)" "ended" "  queue_ended vendor, no RELAYED last reply (the record's closing key is the screen road's): the held end retained from the vendor record"
check "$(qe_road vendor '' "$(printf 'Built half; D2 asked.\n\nRELAYED TO sk-1 — docs/x.md D2: which road')")" "relayed" \
  "  queue_ended vendor, the builder's last reply on its RELAYED line: kept relayed for the skipper's answer (S7)"
check "$(qe_road '' '' "$(printf 'RELAYED TO sk-1 — docs/x.md D2: which road')")" "" "  the headless road, the same reply: removed, as before (it reads no closing line)"
check "$(qe_road rc done)" "" "  queue_ended rc, closing done: removed"
check "$(qe_road rc 'relayed x')" "" "  a closing word that is no plain word is not passed on: removed"
# unproved-reason (2026-12-15): a clean vendor end whose hand-over spec is refused sends `ended` the settle that names
# its failed proof. This fixture's entry is pre-ledger, which any vendor end removes whatever its words, so the cases
# read the words dispatch sends, through a recording stand-in before the real queue; test_queue_keeps.py settles the
# same words on a ledger job (parked unproved; parked built, woken by the answer, and vendor_said)
cat > "$T/qrec.py" <<'PY'
import os, sys
with open(os.environ["QREC_LOG"], "a") as f:
    f.write("\x1f".join(sys.argv[1:]) + "\n")
os.execv(sys.executable, [sys.executable, os.environ["QREC_Q"]] + sys.argv[1:])
PY
cat > "$T/qsent.py" <<'PY'
import sys
words = [ln.rstrip("\n").split("\x1f") for ln in open(sys.argv[1]) if ln.startswith("ended\x1f")]
a = words[-1] if words else []
val = lambda flag: a[a.index(flag) + 1] if flag in a else "-"
print("\x1f".join((val("--outcome"), val("--code"), "park" if "--park" in a else "-", val("--why"))))
PY
qe_sent() {   # REPO: queue_ended vendor on a clean record of REPO's entry; prints OUTCOME CODE PARK WHY as sent to `ended`
  : > "$T/qrec.log"
  QREC_LOG="$T/qrec.log" QREC_Q="$QB" bash "$T/qended-run.sh" "$T/qended.sh" "$T/qrec.py" "$1" $RB s-qe "$T/qe-state.json" \
    "$T/launchctl" "$B/dispatch" vendor "$B/../../regatta/hooks" > "$T/qe-output" 2>&1 \
    || { echo "queue_ended fixture failed"; cat "$T/qe-output"; }
  python3 "$T/qsent.py" "$T/qrec.log"
}
# here its worktree moved past the record's tip
qreset; rl run $RB s-qe "$T/repo" > /dev/null
python3 -c 'import json, sys
print(json.dumps({"session": "s-qe", "repo": sys.argv[1], "branch": sys.argv[2], "mode": "vendor", "outcome": "clean",
                  "tip": "0" * 40, "turns": 1, "exit": 0, "last_answer": "Built."}))' "$T/repo" "$RB" > "$T/qe-state.json"
IFS=$'\x1f' read -r QEO QEC QEP QEWHY <<<"$(qe_sent "$T/repo")"
[ "$QEWHY" != "its build completion could not be proved: the worktree moved past its vendor build tip" ] || QEWHY=named
check "$QEO $QEC $QEP $QEWHY" "failed unproved park named" \
  "  queue_ended vendor, a clean end its proof refused: parked unproved, naming which proof failed (unproved-reason)"
# the landing review: a clean pushed tip whose only refusal is the owner's D-item settles built with code ask (woken by
# the answer), never unproved
VQ="$T/vqrepo"; git init -q -b main "$VQ"
(cd "$VQ" && echo x > f && git add f && git commit -qm init && git checkout -qb "$RB" && mkdir docs &&
  printf '# Export — design\n\nWritten by `architect`\n\n- **D1 — Where the export job runs.**\n  - A — rent a cloud VM\n  - B — a cron job on the node\n\n  Reversible: no\n\n  ➤ Recommended: B\n\n  ➤ Answer:\n' > docs/qe-asked.md &&
  git add docs && git commit -qm asked)
qreset; rl run $RB s-qe "$VQ" > /dev/null
python3 -c 'import json, subprocess, sys
tip = subprocess.run(["git", "-C", sys.argv[1], "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
print(json.dumps({"session": "s-qe", "repo": sys.argv[1], "branch": sys.argv[2], "mode": "vendor", "outcome": "clean",
                  "tip": tip, "turns": 1, "exit": 0, "last_answer": "Built."}))' "$VQ" "$RB" > "$T/qe-state.json"
IFS=$'\x1f' read -r QEO QEC QEP QEWHY <<<"$(qe_sent "$VQ")"
case "$QEWHY" in "open for the owner: docs/qe-asked.md D1"*) QEWHY=asks;; esac
check "$QEO $QEC $QEP $QEWHY" "built ask - asks" \
  "  queue_ended vendor, a clean pushed end that asks the owner a D-item: settled built with code ask, naming the D-item (unproved-reason)"
rm_own "$VQ"
qreset

echo "  dispatch-rc: the closing word written to the record's own key, end_reason untouched; the watcher and the reaper read it first"
cat > "$T/rlrc.py" <<'PY2'
import importlib.machinery, json, os, sys
rc = importlib.machinery.SourceFileLoader("drc", sys.argv[1]).load_module()
case, p = sys.argv[2], sys.argv[3]   # the record: under the suite's own folder, never under HOME
rc.queue_claim = lambda why, t=None: None
rc.close_window = lambda st: None
rc.free_lock = lambda st: None
rc.ask_guard = lambda st: None
rc.watcher_gone = lambda st: True
rc.say = lambda *a, **k: None
st = {"session": "s-rl", "pid": 1, "watcher": 2}
rc.save(p, st)
if case == "finish":
    rc.finish(p, st, "idle 1 min", closing="relayed")
elif case == "plain":
    rc.finish(p, st, "idle 1 min")
elif case == "reap":
    # the reaper: idle past its limit, its watcher gone; the closing line's kind read while the registry record
    # still says idle, before end_session (which takes the record with the process)
    order = []
    rc.session_record = lambda s: {"status": "idle", "sessionId": "s-rl"}
    rc.RC.idle_hours = lambda r: 2.0
    rc.idle_limit = lambda path, s: 60
    def last_kind(s, r):
        order.append("kind")
        return "relayed"
    def end_session(s):
        order.append("end")
        return True
    rc.last_kind, rc.end_session = last_kind, end_session
    print(rc.reap_orphan(p, st), ",".join(order))
r = json.load(open(p))
print(r.get("end_reason"), r.get("closing"))
PY2
mkdir -p "$T/rlrec"
check "$(python3 "$T/rlrc.py" "$B/dispatch-rc" finish "$T/rlrec/rec.json")" "idle 1 min relayed" "finish(closing=relayed): the record's closing key written, end_reason as given (its prefix readers unchanged)"
check "$(python3 "$T/rlrc.py" "$B/dispatch-rc" plain "$T/rlrec/rec.json")" "idle 1 min None" "  no closing word: no key"
check "$(python3 "$T/rlrc.py" "$B/dispatch-rc" reap "$T/rlrec/rec.json" | tr '\n' ' ')" "True kind,end orphaned: its watcher was gone; idle 120 min relayed " "a RELAYED run ended by the reaper: the kind read before end_session, written as closing (the sweep then keeps it relayed, above)"
check "$(sed -n '/^def watch_loop/,/^def /p' "$B/dispatch-rc" | grep -c 'kind = last_kind(st, rec)')" "1" "the watcher's idle end reads last_kind before end_session too"
check "$(sed -n '/^def watch_loop/,/^def /p' "$B/dispatch-rc" | grep -A6 'kind = last_kind(st, rec)' | grep -c 'closing=kind')" "1" "  and hands it to finish"
rm_own "$T/rlrec"
qreset
echo "host retirement: one owner declaration, no host impersonation"
cat > "$T/retire.py" <<'PY'
import argparse, copy, importlib.machinery, json, os, subprocess, sys
q = importlib.machinery.SourceFileLoader("retire_queue", sys.argv[1]).load_module()
url, repo, lc = sys.argv[2:]
# the suite's stub and the fixture's prefix on every verb that may load a job: a bare `claim` once tended the poll
# through the real launchctl, and launchd ran this temp HOME's org.regatta.claude.queue-poll with the owner's real
# HOME against the live queue for hours (launchd-home-guard, 2026-11-14)
STUB = ("--launchctl", lc, "--prefix", "org.example.claude")
store = q.Fleet(url)
t = q.now()
old = t - q.RETIRE_FLOOR - 60
branch = "claude/laptop/2026-11-11-"

def cli(*args, **extra):
    r = subprocess.run([sys.executable, sys.argv[1], *args], capture_output=True, text=True,
                       env=dict(os.environ, **extra))
    return r.returncode, r.stdout + r.stderr

def ok(truth, why):
    assert truth, why
    print("  ok  ", why)

def row(at):
    return {"host": "buildbox", "at": at, "load": {}, "mem": {}, "limits": {}, "headroom": {}, "slots": {}, "runs": []}

def put(k, state, **extra):
    e = dict(id=k, key=k, branch=branch+k, repo=repo, topic=k, state=state, running_on="buildbox",
             claimed_by="buildbox", claimed_at=old, seen_at=old, session="s-"+k, queued_at=old,
             host="", priority="normal", args=[], env={}, needs=[], attempts=1)
    e.update(extra)
    store.do([{"op": "put", "key": k, "entry": e}], "fixture")

for k, st in (("build", "running"), ("finish", "running"), ("claimed", "claimed"),
              ("waiting", "waiting"), ("next", "queued"), ("other", "running")):
    extra = dict(kind="finish", tip="f"*40, finish={"by": "sweep"}) if k == "finish" else {}
    if k == "other":
        extra.update(running_on="laptop", claimed_by="laptop")
    put(k, st, **extra)
put("pinned", "claimed", host="buildbox", pin_kind="login", args=["--account", "acct-work"])
retire = ("retire", "buildbox", "--why", "machine reclaimed")
rc, out = cli(*retire)
ok(rc == 2 and "no readable hosts row" in out, "missing hosts row refuses retirement")
q.Hosts(url).put("buildbox", row(t), refresh=True)
before = store.fetch()
rc, out = cli(*retire)
ok(rc == 2 and "less than 6 hours" in out and store.fetch() == before, "recent host refuses retirement without writes")
q.Hosts(url).put("buildbox", row(old), refresh=True)
silent = store.entries()["build"]
why, mark = q.silent_word(silent, t, old, {"buildbox": row(t - 3600)})
ok("dispatch-queue retire" not in why, "silent entry on a recently seen host gets no retirement invitation")
q.card("queue-silent", "fleet:build", silent, why, mark=mark)
why, mark = q.silent_word(silent, t, old, {"buildbox": row(old)})
q.card("queue-silent", "fleet:build", silent, why, mark=mark)
ok("dispatch-queue retire buildbox --why TEXT" in why and mark and "refs/wip/" in why,
   "six-hour silent card names the owner verb, host and WIP ref with a new card mark")
why, mark = q.silent_word(silent, t, old, {})
ok("dispatch-queue retire" not in why, "missing hosts row is no retirement evidence")
for marker in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED"):
    rc, out = cli(*retire, **{marker: "1"})
    ok(rc == 2 and "unattended caller" in out, marker + " refuses retirement")
rc, out = cli("retire", "Bad Host!", "--why", "gone")
ok(rc == 2, "invalid host name refused")
rc, out = cli("retire", "buildbox", "--why", "  ")
ok(rc == 2, "empty reason refused")
before = store.fetch()
rc, out = cli(*retire, "--dry-run")
ok(rc == 0 and "6 entries" in out and store.fetch() == before, "dry run describes every change and writes no ref")
rc, out = cli(*retire)
ok(rc == 0, "owner retires a gone host from laptop")
es = store.entries()
ok("build" not in es and es["other"]["state"] == "running", "running build freed; another host's run kept")
f = es["finish"]
ok((f["state"], f["outcome"], f["died_n"], f["ran_on"]) == ("ended", "died", 1, "buildbox"),
   "running finish leaves its died tombstone")
ok(q.tomb_holds({"finish": {"by": "sweep"}}, f) is None and
   q.tomb_holds({"finish": {"by": "sweep"}}, dict(f, died_n=2)) is not None, "finish may retry its tip once")
for k in ("claimed", "waiting", "next", "pinned"):
    ok(es[k]["state"] == "queued" and not es[k].get("running_on") and not es[k].get("session"), k + " returned to queued")
    ok(bool(es[k].get("retired_back_at")) == (k != "next"),
       k + (" held, never claimed: no retired_back_at" if k == "next" else " stamps retired_back_at, the claim it ended (helm's _claimed_since)"))
ok(es["pinned"]["host"] == "buildbox" and es["pinned"]["args"] == ["--account", "acct-work"], "host-local login pin kept for recovery")
reg = store.retirements["buildbox"]
ok(reg["retired"] and reg["who"] and reg["from"] == "laptop" and reg["why"] == "machine reclaimed", "who, when, where and why stored with the queue")
rc, out = cli("hosts", "get")
view = json.loads(out)
ok(rc == 0 and "buildbox" not in view["rows"] and "buildbox" in view["retired"], "hosts get hides the retired host")
rc, out = cli("hosts", "get", "--cached")
ok("buildbox" in json.loads(out)["retired"], "cached fleet views read retirement too")
rf = q.qdir() / "retire-row.json"
rf.write_text(json.dumps(row(t)))
rc, out = cli("hosts", "put", "--file", str(rf), DISPATCH_HOST="buildbox")
ok(rc == 2 and "is retired" in out, "a returning host's valid sample is refused")
rc, out = cli("claim", *STUB, DISPATCH_HOST="buildbox")
ok(rc == 0 and "is retired" in out and store.entries()["claimed"]["state"] == "queued", "returning host's later claim starts nothing")
rc, out = cli("sweep", *STUB, DISPATCH_HOST="buildbox")
ok(rc == 0 and "retired;" in out, "a retired host's sweep neither samples nor claims")
op = {"op": "claim", "key": "claimed", "host": "buildbox", "at": t}
ok(store.do([op], "stale claimer", defer=False) == ["retired host buildbox"], "claim CAS refuses even a stale caller's claim")
q.outbox_add(dict(op, job="stale-job", cond={"id": "claimed"}))
rc, out = cli("mine", "fleet:claimed", "--label", "stale-job", DISPATCH_HOST="buildbox")
ok(rc == 3 and "is retired" in out, "an old job's outbox claim grants no right to start after retirement")
ok(store.view()[0]["claimed"]["state"] == "queued", "outbox view does not resurrect a retired host's claim")
for p in q.outbox_files():
    p.unlink()
ok(store.do([{"op": "set", "key": "claimed", "fields": {"running_on": "buildbox"}}], "late started word", defer=False)
   == ["retired host holds its branch"], "a late started word cannot hold a branch on a retired host again")
before = store.fetch()
cli(*retire)
ok(store.fetch() == before, "repeat retirement is idempotent, no second died count")
log = (q.logdir() / "queue.jsonl").read_text()
ok("refs/wip/" + branch + "build" in log and '"card": "queue-retired"' in log, "build card names WIP recovery before re-dispatch")
for marker in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED"):
    rc, _ = cli("unretire", "buildbox", "--why", "restored", **{marker: "1"})
    ok(rc == 2, marker + " refuses unretire")
before = store.fetch()
rc, out = cli("unretire", "buildbox", "--why", "restored", "--dry-run")
ok(rc == 0 and store.fetch() == before, "unretire dry run changes nothing")
rc, out = cli("unretire", "buildbox", "--why", "restored")
store.entries()
ok(rc == 0 and not store.retirements["buildbox"]["retired"] and store.retirements["buildbox"]["previous"] == reg,
   "unretire preserves the retirement audit")
ok(store.do([op], "returned claimer", defer=False) == ["claimed"], "unretired host may claim again")
q.Hosts(url).put("buildbox", row(t), refresh=True)
rc, out = cli("hosts", "put", "--file", str(rf), DISPATCH_HOST="buildbox")
ok(rc == 0, "unretired host may sample again")
# Revalidate inside the CAS too, after the command's initial read: a recent claim forbids retirement.
q.Hosts(url).put("buildbox", row(old), refresh=True)
try:
    store.do([{"op": "retire", "host": "buildbox", "record": reg}], "racing retirement", defer=False)
except q.Refused:
    pass
else:
    raise AssertionError("a racing recent claim must refuse retirement")
ok(not store.retirements["buildbox"]["retired"], "recent claim refuses retirement inside the lease")
# A lease lost to a different writer must keep the register and refuse the next claim in its retry.
q.time.sleep = lambda s: None
real_push = store.push
once = [True]
def push(commit, base):
    if once.pop() if once else False:
        other = q.Fleet(url)
        put_old = dict(reg, at=q.now())
        # The claimed entry is old again for this simulation of a long-gone host.
        other.do([{"op": "set", "key": "claimed", "fields": {"claimed_at": old, "seen_at": old}}], "old claim")
        other.do([{"op": "retire", "host": "buildbox", "record": put_old}], "concurrent retirement", defer=False)
        return "lost", "stale info"
    return real_push(commit, base)
put("race", "queued", running_on="", claimed_by="")
store.push = push
ok(store.do([dict(op, key="race")], "claim racing retirement", defer=False) == ["retired host buildbox"],
   "lease retry observes retirement instead of reclaiming its entry")

# Confirmed review defects: next-step activity, enqueue/outbox refusals, and a torn fleet beside a local queue.
import contextlib, io
from unittest.mock import patch, Mock
run = dict(id="live", key="next-live", branch=branch+"next-live", topic="next-live", repo=q.repo_word(repo),
           state="running", running_on="buildbox", claimed_by="buildbox", claimed_at=old, seen_at=t-1,
           session="live-session", queued_at=old, args=[], env={}, host="", needs=[], priority="normal")
es = {"next-live": run}
next_step = dict(run, id="next", state="queued", session="", by="live-session", running_on="")
next_step.update({"from": "buildbox", "put_at": t})
next_step.pop("seen_at")
next_step.pop("claimed_at")
ok(q.apply_op(es, {"op": "put", "key": "next-live", "entry": next_step}) == (True, "replaced")
   and es["next-live"]["seen_at"] == t, "a running entry's next step keeps and refreshes its host activity")
try:
    q.fleet_changes(es, [{"op": "retire", "host": "buildbox", "record": reg}], {})
except q.Refused:
    pass
else:
    raise AssertionError("a queued next step still held by a live run must refuse retirement")
ok(es["next-live"]["running_on"] == "buildbox"
   and q.apply_op(es, {"op": "claim", "key": "next-live", "host": "laptop", "at": t})[0] is False,
   "retirement leaves a recently active queued next step held against a peer claim")
peer_put = dict(next_step, id="peer", put_at=t+10, **{"from": "laptop"})
q.apply_op(es, {"op": "put", "key": "next-live", "entry": peer_put, "replace": True})
ok(es["next-live"]["seen_at"] == t, "a peer replacement preserves activity without inventing a host sighting")
own_put = dict(next_step, id="own", put_at=t+20)
q.apply_op(es, {"op": "put", "key": "next-live", "entry": own_put})
ok(es["next-live"]["seen_at"] == t+20, "a later put from the held host refreshes a queued step's sighting")

refused_branch = branch + "retired-put"
with patch.object(q, "host_name", return_value="buildbox"), patch.object(q, "route", return_value=(store, False)), \
     patch.object(q, "records", return_value=[{"branch": refused_branch}]), patch.object(q, "branch_live_here", return_value=True), \
     patch.object(q, "raise_refusal", return_value=None), patch.object(q, "fleet_hosts", return_value=["buildbox"]), \
     patch.object(q, "berth_candidates", return_value=(["buildbox"], {})), patch.object(q, "eligibility", return_value=None), \
     patch.object(q, "event") as events, contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
    rc = q.main(["enqueue", "--repo", repo, "--branch", refused_branch, "--prefer", "buildbox", *STUB])
ok(rc == 2 and not out.getvalue() and not any(c.args[0] == "enqueued" for c in events.call_args_list)
   and not q.outbox_files(), "cmd_enqueue propagates a retired-host refusal as exit 2 without reporting queued")
rejected = dict(next_step, id="rejected", running_on="buildbox")
q.outbox_add({"op": "put", "key": "rejected", "entry": rejected})
with patch.object(q, "event") as events, patch.object(q, "card") as cards:
    replay = q.flush(store)
ok(replay[0][1] == "retired host holds its branch" and not q.outbox_files()
   and any(c.args[0] == "outbox-stale" for c in events.call_args_list)
   and [c.args[0] for c in cards.call_args_list] == ["queue-dropped", "queue-kept"],
   "outbox retirement refusal logs the rejection, cards the dropped put, and keeps it aside with its card (queue-no-eat S3)")

local = q.Local("retire-review")
held = dict(run, id="held", state="queued", session="", running_on="laptop", claimed_by="laptop", seen_at=old)
ended = dict(run, id="ended-local", running_on="laptop", session="ended-session")
local.do([{"op": "put", "key": "held", "entry": held}, {"op": "put", "key": "ended", "entry": ended}], "local fixtures")
ctx = argparse.Namespace(cap=3, launchctl="false", prefix="org.example.claude", jobbin=str(q.HERE / "dispatch"), rch="")
records = [{"branch": run["branch"], "repo": repo, "session": "still-live"}, {"session": "ended-session", "ended": t}]
with patch.object(q, "stores", return_value=[store, local]), patch.object(q, "retirement_view", side_effect=q.Torn("bad retired.json")), \
     patch.object(q, "kick_hold"), patch.object(q, "drain_land", return_value=[]), patch.object(q, "kl", return_value=Mock(watchdog=lambda *a: None)), \
     patch.object(q, "records", return_value=records), patch.object(q, "rec_alive", return_value=True), \
     patch.object(q, "eligibility", return_value=None), patch.object(q, "claim") as claim, patch.object(q, "sample_soon"), \
     patch.object(q, "poll_tend"), patch.object(q, "now", return_value=t+30):
    claim.return_value = []
    rc = q._sweep(ctx, ctx)
back = local.entries()
ok(rc == 0 and "ended" not in back and claim.called, "a torn retirement register still reconciles a healthy local queue and reaches claims")
ok(back["held"]["running_on"] == "laptop" and back["held"]["seen_at"] == t+30,
   "the host's sweep refreshes activity while a queued next step's run is alive")
with patch.object(q, "stores", return_value=[store, local]), patch.object(store, "view", side_effect=AssertionError("fleet must stay blocked")), \
     patch.object(q, "records", return_value=[]), patch.object(q, "dark_wake", return_value=False), \
     patch.object(q, "rc_mod", return_value=Mock(shared_cap=lambda cap: cap, builder_total=lambda: None)), patch.object(q, "start_floors", return_value={}), \
     patch.object(q, "claimable", return_value="fixture holds its local entry") as judged:
    q._claim(ctx)
ok(judged.called and all(c.args[0]["id"] == "held" for c in judged.call_args_list),
   "the same sweep's claim pass blocks the unreadable fleet and still judges local entries")

# A host may return while the owner is contending for the queue lease. Its new sample must
# invalidate the earlier six-hour proof, even if it has not claimed any queue entry yet.
store.push = real_push
rc, _ = cli("unretire", "buildbox", "--why", "restored")
assert rc == 0
q.Hosts(url).put("buildbox", row(old), refresh=True)
push_method = q.Fleet.push
raced = []
def sample_during_retry(self, commit, base, guard=None):
    if self.ref == q.REF and not raced:
        raced.append(True)
        q.Hosts(url).put("buildbox", row(q.now()), refresh=True)
        return "lost", "stale info"
    return push_method(self, commit, base, guard=guard)
with patch.object(q.Fleet, "push", sample_during_retry), contextlib.redirect_stdout(io.StringIO()), \
     contextlib.redirect_stderr(io.StringIO()):
    rc = q.main(list(retire))
ok(raced and rc == 2 and "buildbox" not in q.retirement_view(),
   "a host sample arriving during lease contention refuses retirement")

# The first retirement push must lose its real lease if activity arrives during write(),
# without a stand-in returning a lost lease on its behalf.
q.Hosts(url).put("buildbox", row(old), refresh=True)
put("publication", "running")
write_method = q.Fleet.write
published = []
def publish_before_push(self, entries, why):
    commit = write_method(self, entries, why)
    if self.ref == q.REF and why.startswith("retire ") and not published:
        published.append(q.Hosts(url).put("buildbox", row(q.now()), refresh=True)[0])
    return commit
with patch.object(q.Fleet, "write", publish_before_push), contextlib.redirect_stdout(io.StringIO()), \
     contextlib.redirect_stderr(io.StringIO()):
    rc = q.main(list(retire))
ok(published == ["pushed"] and rc == 2 and "buildbox" not in q.retirement_view()
   and store.entries()["publication"]["state"] == "running",
   "publication before the first retirement push preserves the running build")

# The opposite ordering: retirement wins while a sampler prepares its atomic publication.
q.Hosts(url).put("buildbox", row(old), refresh=True)
retirement_won = []
def retire_before_sample_push(self, commit, base, guard=None):
    if self.ref == q.HOSTS_REF and not retirement_won:
        retirement_won.append(store.do([{"op": "retire", "host": "buildbox", "record": reg}],
                                       "retire during publication", defer=False))
    return push_method(self, commit, base, guard=guard)
with patch.object(q.Fleet, "push", retire_before_sample_push):
    st, why = q.Hosts(url).put("buildbox", row(q.now()), refresh=True)
hs = q.Hosts(url)
ok(retirement_won == [["retired"]] and st == "refused" and "retired" in why
   and hs.rows(hs.fetch())["buildbox"]["at"] == old,
   "retirement winning the shared lease refuses the complete sample publication")

# Peer-held next steps need the same recovery notice, but only running entries read tips.
peer = dict(run, id="peer-held", state="queued", seen_at=old, claimed_at=old)
for state in ("queued", "running", "claimed", "waiting"):
    entry = dict(peer, state=state)
    with patch.object(q, "stores", return_value=[store]), patch.object(store, "entries", return_value={"peer": entry}), \
         patch.object(store, "do", side_effect=lambda ops, *a, **kw: ["set"] * len(ops)), patch.object(q, "flush"), patch.object(q, "retirement_view", return_value={}), \
         patch.object(q, "kick_hold"), patch.object(q, "drain_land", return_value=[]), patch.object(q, "rc_mod", return_value=Mock()), \
         patch.object(q, "kl", return_value=Mock(watchdog=lambda *a: None)), patch.object(q, "records", return_value=[]), \
         patch.object(q, "claim", return_value=[]), patch.object(q, "sample_soon"), patch.object(q, "poll_tend"), \
         patch.object(q, "eligibility", return_value=None), patch.object(q, "tip_word", return_value=None) as tips, \
         patch.object(q, "card") as cards:
        q._sweep(ctx, ctx)
    ok(any(c.args[0] == "queue-host-silent" and "dispatch-queue retire buildbox --why TEXT" in c.args[3]
           for c in cards.call_args_list), state + " peer entry receives its host-level retirement recovery notice")
    ok(tips.called == (state == "running"), state + " peer entry keeps running-only tip recovery")

# The queue response must distinguish unknown retirement status from a known empty register.
with patch.object(q, "retirement_view", side_effect=q.Torn("bad retired.json")), \
     contextlib.redirect_stdout(io.StringIO()) as output:
    assert q.main(["hosts", "get"]) == 0
unknown = json.loads(output.getvalue())
ok(unknown["retired"] is None and unknown["rows"] == {} and unknown["unreadable"],
   "a torn retirement register stays explicitly unknown in hosts get")

# Existing lightweight sweep callers use no context on their early-return paths.
with patch.object(q, "claims_here", return_value=False), patch.object(q, "home", return_value=None), \
     patch.object(q, "retirement_view", return_value={}), patch.object(q, "words_tend") as words, \
     patch.object(q, "watch_tend") as watch:
    ok(q.cmd_sweep(None, None) == 0 and words.called and watch.called, "a writes-only context-free sweep still tends words and watch")
with patch.object(q, "_sweep", return_value="fixture"), patch.object(q, "words_tend") as words, \
     patch.object(q, "watch_tend") as watch:
    ok(q.cmd_sweep(None, None) == "fixture" and words.called and watch.called, "the context-free sweep wrapper still refreshes and cleans up")

# poll-always's review: a retired host's sweep and the poll's own claim pass boot the pending poll out, and the
# poll's claim pass samples this host's row (whose --slots publishes) only when it claimed
with patch.object(q, "host_name", return_value="buildbox"), patch.object(q, "retirement_view", return_value={"buildbox": {"why": "gone"}}), \
     patch.object(q, "reconcile_retired_scopes"), patch.object(q, "poll_tend") as tend, contextlib.redirect_stdout(io.StringIO()):
    rc = q._sweep(ctx, ctx)
ok(rc == 0 and tend.call_args.kwargs.get("closed") is True, "a retired host's sweep boots its pending poll out")
def poll_pass(claimed, skipped=None):
    fleet = Mock(git=lambda *a, **k: Mock(returncode=0, stdout="newtip\tref\n", stderr=""), fetched_tip=lambda: "oldtip")
    def fake_claim(c, out=None, sample=True):
        q._SKIPPED[0] = skipped
        return claimed
    with patch.object(q, "home", return_value="file:///fixture"), patch.object(q, "claims_here", return_value=True), \
         patch.object(q, "host_name", return_value="buildbox"), patch.object(q, "Fleet", return_value=fleet), \
         patch.object(q, "apply_all", return_value={}), patch.object(q, "start_floors", return_value={}), \
         patch.object(q, "outbox_files", return_value=[]), patch.object(q, "flush"), patch.object(q, "flush_canaries") as replay, \
         patch.object(q, "claim", side_effect=fake_claim) as cl, \
         patch.object(q, "sample_soon") as samp, patch.object(q, "poll_tend") as tend, contextlib.redirect_stdout(io.StringIO()):
        rc = q.cmd_poll(None, ctx)
    assert replay.call_count == 1, "the poll replays the kept canary verdicts once, as no command's flush does"
    q._SKIPPED[0] = None
    return rc, cl.call_args.kwargs.get("sample"), samp.call_count, tend.call_args.kwargs
rc, sample, sampled, tended = poll_pass([])
ok(rc == 0 and sample is False and sampled == 0 and tended == {"own": True},
   "an idle poll pass that claims nothing starts no sampler (no publication), and keeps its poll: %r" % ((rc, sample, sampled, tended),))
rc, sample, sampled, tended = poll_pass([("fleet:x", "job", "log")])
ok(sampled == 1 and tended == {"own": True}, "a poll pass that claimed samples the row once")
rc, sample, sampled, tended = poll_pass([], skipped="host buildbox is retired; the owner must unretire it")
ok(sampled == 0 and tended == {"own": True, "closed": True}, "a retired host's poll pass boots its poll out: %r" % (tended,))
def watcher_claim(skipped):
    def fake_claim(c, out=None, sample=True):
        q._SKIPPED[0] = skipped
        return []
    with patch.object(q, "host_name", return_value="buildbox"), patch.object(q, "stores", return_value=[]), \
         patch.object(q, "claim", side_effect=fake_claim), patch.object(q, "poll_tend") as tend, \
         contextlib.redirect_stdout(io.StringIO()):
        rc = q.cmd_claim(None, ctx)
    q._SKIPPED[0] = None
    return rc, tend.call_args.kwargs
ok(watcher_claim("host buildbox is retired; the owner must unretire it") == (0, {"closed": True}),
   "a retired host's watcher claim boots its poll out, never reloads it at a run's end")
ok(watcher_claim(None) == (0, {"closed": False}), "a watcher claim on a host that is not retired tends the poll as before")

# A returning host's cache may predate its retirement, even when only its outbox knows the task.
stale = q.Fleet(url)
stale.retirements = {}
stale_sha = stale.write({}, "cache before retirement")
offline_entry = dict(run, id="offline-only", state="queued", running_on="", claimed_by=None)
q.outbox_add({"op": "put", "key": "offline-only", "entry": offline_entry})
offline_claim = {"op": "claim", "key": "offline-only", "host": "buildbox", "at": t, "job": "old-job"}
before = q.outbox_files()
with patch.object(stale, "fetch", side_effect=q.Unreachable("home unavailable")), patch.object(stale, "cached", return_value=stale_sha):
    try:
        stale.do([offline_claim], "offline claim", defer=True)
    except q.Unreachable:
        pass
    else:
        raise AssertionError("an offline outbox-only claim must wait for the retirement register")
    ok(q.outbox_files() == before, "offline claim does not add a deferred claim to its stale outbox")
    q.outbox_add(offline_claim)   # an old job may already have a claim from the earlier protocol
    with patch.object(q, "split_qid", return_value=(stale, "offline-only")), patch.object(q, "host_name", return_value="buildbox"), \
         patch.object(q, "records", return_value=[]), contextlib.redirect_stdout(io.StringIO()) as output:
        rc = q.cmd_mine(argparse.Namespace(qid="fleet:offline-only", label="old-job", json=False), ctx)
    # this host read the register before (the retirement above): its memory restores the record the stale cache
    # lacks, so the job hears "retired"; a host that never read it hears "unreadable" (both refuse the start)
    ok((rc == 3 and "is retired" in output.getvalue()) or (rc == 4 and "unreadable" in output.getvalue()),
       "an old outbox-only job cannot start from a pre-retirement offline cache: " + output.getvalue().strip())
    with patch.object(q, "stores", return_value=[stale]), patch.object(q, "host_name", return_value="buildbox"), \
         patch.object(q, "records", return_value=[]), patch.object(q, "dark_wake", return_value=False), \
         patch.object(q, "rc_mod", return_value=Mock(shared_cap=lambda cap: cap, builder_total=lambda: None)), patch.object(q, "start_floors", return_value={}), \
         patch.object(q, "claimable", side_effect=AssertionError("offline fleet must not reach claim filters")), \
         patch.object(q, "start_job") as start:
        claimed = q._claim(ctx)
    ok(claimed == [] and not start.called, "the claim pass holds all offline fleet entries, including outbox-only work")
for p in q.outbox_files():
    p.unlink()

# Every watch shortcut must replay through the retirement-aware view.
watch_entry = dict(offline_entry, id="watch")
q.outbox_add(dict(offline_claim, key="watch", cond={"id": "watch"}))
q.outbox_add({"op": "set", "key": "watch", "fields": {"state": "waiting"},
              "cond": {"id": "watch", "state": "claimed", "claimed_by": "buildbox"}})
watch_store = q.Fleet(url)
def watch_snapshot(sha, cached=False, timeout=30):
    watch_store.retirements = {"buildbox": reg}
    return {"watch": dict(watch_entry)}
for mode, reply in (("unchanged", subprocess.CompletedProcess([], 0, "a"*40+" refs/regatta/queue\n", "")),
                    ("offline", subprocess.CompletedProcess([], 1, "", "home unavailable")),
                    ("exception", OSError("home unavailable"))):
    with patch.object(watch_store, "ensure"), patch.object(watch_store, "cached", return_value="a"*40), \
         patch.object(watch_store, "read", side_effect=watch_snapshot), \
         patch.object(watch_store, "git", **({"side_effect": reply} if isinstance(reply, OSError) else {"return_value": reply})), \
         patch.object(q, "split_qid", return_value=(watch_store, "watch")), patch.object(q, "reservations", return_value={}), \
         contextlib.redirect_stdout(io.StringIO()) as output:
        entries, off = q.watch_read(watch_store, 1)
        rc = q.cmd_watch(argparse.Namespace(qid="fleet:watch", until="waiting", for_min=0), ctx)
    ok(entries["watch"]["state"] == "queued" and rc == 1 and "waiting on buildbox" not in output.getvalue(),
       mode + " watch replay cannot confirm a retired host's pending waiting word")
for p in q.outbox_files():
    p.unlink()

with patch.object(q.Fleet, "fetch", side_effect=q.Unreachable("home unavailable")), \
     patch.object(q.Fleet, "cached", return_value=""), contextlib.redirect_stdout(io.StringIO()) as output:
    assert q.main(["hosts", "get"]) == 0
missing_cache = json.loads(output.getvalue())
ok(missing_cache["retired"] is None and missing_cache["unreadable"],
   "an offline retirement read without a cached SHA stays unknown")
with patch.object(q.Fleet, "fetch", return_value=""), contextlib.redirect_stdout(io.StringIO()) as output:
    assert q.main(["hosts", "get"]) == 0
verified_absent = json.loads(output.getvalue())
ok(verified_absent["retired"] == {} and not verified_absent["unreadable"],
   "a freshly verified absent queue ref is a known empty retirement register")

# Owner-only reasons are still unrestricted text leaving the caller's scope on the fleet ref.
for verb in ("retire", "unretire"):
    for label, scope in (("confidential", (frozenset({"hidden"}), None)),
                         ("unreadable", (None, "the registry will not read"))):
        for dry in ([], ["--dry-run"]):
            with patch.object(q, "caller_scopes", return_value=scope) as fence, \
                 patch.object(q.Fleet, "entries", side_effect=AssertionError("fence before fleet access")), \
                 patch.object(q.Fleet, "do") as write, contextlib.redirect_stdout(io.StringIO()) as output, \
                 contextlib.redirect_stderr(io.StringIO()):
                rc = q.main([verb, "buildbox", "--why", "private-reason", *dry])
            ok(rc == 2 and fence.called and not write.called and "private-reason" not in output.getvalue(),
               verb + " refuses " + label + " caller text before publication" + (" in dry run" if dry else ""))

def start_permission(key, as_json=False):
    with patch.object(q, "split_qid", return_value=(store, key)), patch.object(q, "host_name", return_value="buildbox"), \
         patch.object(q, "records", return_value=[]), contextlib.redirect_stdout(io.StringIO()) as output:
        rc = q.cmd_mine(argparse.Namespace(qid="fleet:"+key, label="returning-job", json=as_json), ctx)
    return rc, output.getvalue()

for state in ("claimed", "waiting"):
    assert cli("unretire", "buildbox", "--why", "restored")[0] == 0
    q.Hosts(url).put("buildbox", row(old), refresh=True)
    key = "mine-" + state
    put(key, state, job="returning-job")
    rc, output = start_permission(key, as_json=True)
    saved = store.entries()[key]
    ok(rc == 0 and saved["seen_at"] >= t and json.loads(output)["seen_at"] == saved["seen_at"],
       state + " start permission publishes current activity before returning its entry")
    try:
        store.do([{"op": "retire", "host": "buildbox", "record": reg}], "retire after permission", defer=False)
    except q.Refused:
        pass
    else:
        raise AssertionError("a granted start permission must hold retirement")
    ok(store.entries()[key]["state"] == state, state + " start permission prevents retirement and a second claim")

    # The opposite ordering: retirement and a peer claim win between mine's read and permission write.
    store.do([{"op": "set", "key": key, "fields": {"seen_at": old, "claimed_at": old}}], "old permission fixture")
    real_do = store.do
    raced = []
    def retire_before_permission(ops, why, defer=True):
        if why.startswith("start permission") and not raced:
            raced.append(real_do([{"op": "retire", "host": "buildbox", "record": reg}], "retire first", defer=False))
            assert real_do([{"op": "claim", "key": key, "host": "laptop", "at": q.now(), "job": "peer-job"}],
                           "peer claim", defer=False) == ["claimed"]
        return real_do(ops, why, defer=defer)
    with patch.object(store, "do", side_effect=retire_before_permission):
        rc, output = start_permission(key)
    ok(raced == [["retired"]] and rc == 3 and "permission refused" in output
       and store.entries()[key]["claimed_by"] == "laptop",
       state + " start permission refuses ownership moved by retirement and a peer claim")

assert cli("unretire", "buildbox", "--why", "restored")[0] == 0
put("mine-failed", "claimed", job="returning-job")
for failure in (q.Unreachable("home unavailable"), q.Torn("torn queue")):
    with patch.object(store, "do", side_effect=failure) as write:
        rc, output = start_permission("mine-failed")
    ok(rc == 4 and "unreadable" in output and write.call_args.kwargs["defer"] is False and not q.outbox_files(),
       type(failure).__name__ + " permission publication refuses the start without deferral")

# A `waiting` word a home blip deferred to the outbox: mine flushes it before judging its claim, or the cond it reads
# from the outbox-laid view never matches the home (the landing review: mine refused its own claim, exit 3).
put("mine-deferred", "claimed", job="returning-job")
q.outbox_add({"op": "set", "key": "mine-deferred", "fields": {"state": "waiting", "seen_at": q.now()},
              "cond": {"running_on": "buildbox", "claimed_by": "buildbox", "job": "returning-job"}})
rc, output = start_permission("mine-deferred")
ok(rc == 0 and not q.outbox_files() and store.entries()["mine-deferred"]["state"] == "waiting",
   "mine flushes a deferred waiting word before its start permission: " + output.strip())

# A host on code older than the register rebuilds the queue ref's root with queue/ alone, erasing retired.json.
store.do([{"op": "set", "key": "mine-deferred", "fields": {"seen_at": old, "claimed_at": old}}], "aged fixture", defer=False)
assert store.do([{"op": "retire", "host": "buildbox", "record": dict(reg, at=q.now())}], "retire again",
                defer=False) == ["retired"]
hs = q.Hosts(url)
ok(hs.register_at(hs.fetch())["buildbox"]["retired"], "retirement writes the register's copy on the hosts ref in its push")

def older_write():
    base = store.fetch()
    sub = store.git("rev-parse", base + ":queue").stdout.strip()
    root = store.git("mktree", input="040000 tree %s\tqueue\n" % sub).stdout.strip()
    older = store.git("commit-tree", root, "-m", "an older writer").stdout.strip()
    assert store.push(older, base)[0] == "ok" and not store.git("ls-tree", older, "--", "retired.json").stdout.strip()

older_write()
reader = q.Fleet(url)
reader.entries()
ok("buildbox" in q.active_retirements(reader.retirements), "a register an older writer erased is read from its copy on the hosts ref")
ok(reader.do([{"op": "claim", "key": "mine-failed", "host": "buildbox", "at": q.now(), "job": "erased"}], "erased claim",
             defer=False) == ["retired host buildbox"], "the erased retirement still refuses the gone host's claim")
reader.do([{"op": "set", "key": "mine-failed", "fields": {"note": "after the erase"}}], "any write", defer=False)
ok(reader.git("ls-tree", reader.fetch(), "--", "retired.json").stdout.strip(), "the next queue write of this code puts the register back on the ref")

# Unretire during an erased window sees the copy, and an erase after an unretire keeps the owner's newest word.
older_write()
ok(q.Fleet(url).do([{"op": "unretire", "host": "buildbox", "record": dict(reg, at=q.now())}], "unretire after the erase",
                   defer=False) == ["unretired"], "unretire in an erased window sees the record through its copy")
# A fresh read whose copy cannot be fetched raises: a stale cached copy written back would undo the newer word
# for good (the narrow round). The claim's do() reads nothing, writes nothing.
older_write()
tip = store.fetch()
stale_reader = q.Fleet(url)
real_fetch = q.Fleet.fetch
def hosts_down(self, *a, **k):
    if self.ref == q.HOSTS_REF:
        raise q.Unreachable("the clone lock is busy")
    return real_fetch(self, *a, **k)
with patch.object(q.Fleet, "fetch", hosts_down):
    try:
        stale_reader.do([{"op": "claim", "key": "mine-failed", "host": "buildbox", "at": q.now(), "job": "stale"}],
                        "claim with no copy", defer=False)
    except q.Unreachable:
        raised = True
    else:
        raised = False
ok(raised and store.fetch() == tip, "a fresh read whose register copy cannot be fetched refuses, and writes nothing")
fresh_reader = q.Fleet(url)
fresh_reader.entries()
ok("buildbox" not in q.active_retirements(fresh_reader.retirements) and not hs.register_at(hs.fetch())["buildbox"]["retired"],
   "an erase after an unretire never brings the retirement back")
fresh_reader.do([{"op": "set", "key": "mine-failed", "fields": {"note": "after the second erase"}}], "any write", defer=False)

# One torn queue entry never stops another host's sample: the sample's queue commit copies the tree, unread.
base = store.fetch()
blob = store.git("hash-object", "-w", "--stdin", input="{not json\n").stdout.strip()
sub = store.git("mktree", input=store.git("ls-tree", base + ":queue").stdout + "100644 blob %s\ttorn.json\n" % blob).stdout.strip()
top = [l for l in store.git("ls-tree", base).stdout.splitlines() if not l.endswith("\tqueue")]
root = store.git("mktree", input="\n".join(top + ["040000 tree %s\tqueue" % sub]) + "\n").stdout.strip()
torn = store.git("commit-tree", root, "-m", "a torn entry").stdout.strip()
assert store.push(torn, base)[0] == "ok"
st, why = q.Hosts(url).put("laptop", dict(row(q.now()), host="laptop"), refresh=True)
cur = store.fetch()
ok(st == "pushed" and store.git("rev-parse", cur + "^{tree}").stdout == store.git("rev-parse", torn + "^{tree}").stdout,
   "a torn queue entry leaves another host's sample publishing, the queue's tree kept byte for byte: %s %s" % (st, why))
good = store.git("commit-tree", store.git("rev-parse", base + "^{tree}").stdout.strip(), "-m", "repair").stdout.strip()
assert store.push(good, cur)[0] == "ok"
PY
python3 "$T/retire.py" "$QB" "$T/queue.git" "$T/repo" "$T/launchctl" > "$T/retire.out" 2>&1
check "$?" "0" "host retirement cases"
cat "$T/retire.out"
qreset; "${QGIT[@]}" update-ref -d refs/regatta/hosts 2>/dev/null
echo "a cache clone whose ref names an object it lacks: the next fresh read refetches it (queue-cache-heal)"
cat > "$T/heal.py" <<'PY'
import importlib.machinery, json, subprocess, sys
from unittest.mock import patch
q = importlib.machinery.SourceFileLoader("heal_queue", sys.argv[1]).load_module()
url, gone = sys.argv[2], sys.argv[3]

def ok(truth, why):
    assert truth, why
    print("  ok  ", why)

store, hs = q.Fleet(url), q.Hosts(url)
rec = {"retired": True, "at": q.now(), "who": "owner", "why": "reclaimed", "from": "laptop"}
# the home: two entries on a queue ref an older writer left without retired.json, so every read takes the register
# from its copy on the hosts ref (register_copy), which says buildbox is retired
entries = {"k1": {"state": "queued", "n": 1}, "k2": {"state": "queued", "n": 2}}
base = store.fetch()
sub = store.git("rev-parse", store.write(entries, "fixture") + ":queue").stdout.strip()
older = store.git("commit-tree", store.git("mktree", input="040000 tree %s\tqueue\n" % sub).stdout.strip(), "-m", "older").stdout.strip()
assert store.push(older, base)[0] == "ok"
hbase = hs.fetch()
assert hs.push(hs.register_commit(hbase, {"buildbox": rec}), hbase)[0] == "ok"
objs = store.clone / "objects"

def drop(sha):
    """SHA's object gone from the cache clone, as a lost fsync leaves it: every pack unpacked to loose objects first."""
    for p in list((objs / "pack").glob("*.pack")):
        data = p.read_bytes()
        for x in p.parent.glob(p.stem + ".*"):
            x.unlink()
        subprocess.run(["git", "--git-dir=%s" % store.clone, "unpack-objects", "-q"], input=data, check=True, env=q._env())
    (objs / sha[:2] / sha[2:]).unlink()
    assert store.git("cat-file", "-e", sha).returncode != 0

# no heal: the clone as it stood before (heal() drops nothing, mend() refetches nothing, settle() has nothing to put back)
no_heal = patch.multiple(q.Fleet, heal=lambda self, timeout=30: [], mend=lambda self, timeout=30: None)

def fresh():
    r = q.Fleet(url)
    return r.entries(), q.active_retirements(r.retirements)

def fails(fn):
    q._DOWN.clear(); q._FRESH.clear()
    try:
        fn()
        return ""
    except (q.Torn, q.Unreachable) as x:
        return "%s: %s" % (type(x).__name__, x)
    finally:
        q._DOWN.clear(); q._FRESH.clear()

def events(kind):
    return [json.loads(l) for l in open(q.logdir() / "queue.jsonl") if '"%s"' % kind in l]

whole = (entries, {"buildbox": rec})
htip, qtip = hs.cached(), store.cached()
drop(htip)
with no_heal:
    why = fails(lambda: q.Fleet(url).view())
ok(why == "Torn: the retirement register's copy does not list", "the hosts ref's commit lost, no heal: the reading the brief reports, %r" % why)
with no_heal:
    why = fails(fresh)
ok(why.startswith("Unreachable"), "  the queue ref's own fetch fails on it (git's connectivity check walks every ref): %r" % why)
got = fresh()
ok(got == whole and hs.cached() == htip and hs.whole(htip) and [e["sha"] for e in events("clone-ref-dropped")] == [htip],
   "the hosts ref's commit lost: the fresh read drops it, fetches it again and reads the queue, the register from the home's copy")

blob = hs.git("rev-parse", htip + ":retired.json").stdout.strip()
drop(blob)
with no_heal:
    why = fails(fresh)
ok(why.startswith("Torn"), "the copy's blob lost, its commit kept, no heal: git's own fetch mends nothing, %r" % why)
ok(fresh() == whole and hs.whole(htip) and [(e["ref"], e["sha"]) for e in events("clone-ref-refetched")] == [(q.HOSTS_REF, htip)],
   "  and with the heal, the fresh read refetches the copy whole (mend)")

# the queue ref's own lost commit: git 2.43 mends it in that ref's own fetch (probed), so no baseline here; a git that
# refuses every fetch while a ref dangles (TODO.md [queue-clone-dangling], git 2.54) needs heal()'s drop
drop(qtip)
got = fresh()
ok(got == whole and store.cached() == qtip and events("clone-ref-dropped")[-1]["sha"] == qtip,
   "  and with the heal, the fresh read fetches the queue ref again and reads it")

drop(store.git("rev-parse", qtip + ":queue/k2.json").stdout.strip())
with no_heal:
    why = fails(fresh)
ok(why.startswith("Torn"), "an entry's blob lost, no heal: torn, %r" % why)
ok(fresh() == whole and events("clone-ref-refetched")[-1]["ref"] == q.REF, "  and with the heal, every entry reads (mend)")

# a cached read on a broken ref reads Torn, never empty; a home that does not answer leaves the broken tip as it was
drop(htip)
why = fails(lambda: q.Fleet(gone).view())
ok(why == "Torn: the retirement register's copy does not list" and hs.cached() == htip,
   "the hosts ref broken and the home down: the cached view reads Torn, the broken tip kept, %r" % why)
why = fails(lambda: q.Fleet(gone).do([{"op": "set", "key": "k1", "fields": {"note": "x"}}], "offline"))
ok(why.startswith("Torn") and not q.outbox_files(), "  and a deferred write reads Torn too, nothing in the outbox: %r" % why)
ok(hs.git("rev-parse", "-q", "--verify", q.HOSTS_REF).stdout.strip() == "" and store.notes() == {q.HOSTS_REF: htip},
   "  nothing dangling is written back: the ref stays dropped, its sha in the clone's note: %s" % store.notes())
r = subprocess.run(["git", "--git-dir=%s" % store.clone, "-c", "gc.autoDetach=false", "gc", "-q"], capture_output=True, text=True)
ok(r.returncode == 0, "  so the sweep's gc still runs on it: %r" % r.stderr.strip()[-120:])
q._DOWN.clear()
n = len(events("clone-ref-dropped"))
fails(lambda: q.Fleet(gone).view())
ok(len(events("clone-ref-dropped")) == n, "  and the next offline process drops nothing again")
drop(qtip)
why = fails(lambda: q.Fleet(gone).view())
ok(why.startswith("Torn: the tree of %s does not list" % qtip[:10]), "the queue ref broken and the home down: the cached view reads Torn, never empty, %r" % why)
ok(store.cached() == qtip and store.notes() == {q.REF: qtip, q.HOSTS_REF: htip}, "  its cached tip read from the note: %s" % store.notes())
# a dangling queue ref again, with no note written: heal()'s drop alone, as main had it
(store.clone / q.REF).write_text(qtip + "\n")
note = store.clone.parent / "clone.dropped.json"
note.unlink()
q._DOWN.clear()
with patch.object(q.Fleet, "note", lambda self, ref, sha: None):
    view, why = q.Fleet(gone).view()
q._DOWN.clear()
ok(view == {} and why and store.cached() == "", "  without the note, the drop alone leaves the offline view empty: %r" % (view,))
# both refs dangling once more, as a lost fsync leaves them
(store.clone / q.REF).write_text(qtip + "\n")
(store.clone / q.HOSTS_REF).write_text(htip + "\n")
ok(store.git("rev-parse", "-q", "--verify", q.REF).stdout.strip() == qtip and hs.cached() == htip, "both refs dangling, the home back:")

# both refs broken, the home back: the write's register is the home's copy, never a stale one (register_copy)
w = q.Fleet(url)
assert w.do([{"op": "set", "key": "k1", "fields": {"note": "healed"}}], "after the heal", defer=False) == ["set"], "set"
tip = store.fetch()
ok(json.loads(store.git("show", tip + ":retired.json").stdout) == {"buildbox": rec}
   and json.loads(store.git("show", tip + ":queue/k1.json").stdout)["note"] == "healed",
   "  the next write's register is the home's copy, buildbox still retired")
ok(store.notes() == {} and not note.exists(), "  and once the home gave both tips back, no note is left")

# a broken ref the home no longer has is dropped, as fetch() drops it, and the queue reads again
drop(hs.cached())
subprocess.run(["git", "--git-dir=%s" % url, "update-ref", "-d", q.HOSTS_REF], check=True)
r = q.Fleet(url)
got = r.read(r.fetch())
ok(sorted(got) == sorted(entries) and r.retirements == {"buildbox": rec} and hs.cached() == "",
   "a broken hosts ref the home lacks: dropped, the queue reads (its register is on the queue ref since the write)")

# a walk that times out (git()'s 124) is no lost object: mend refetches nothing and logs nothing (the build review)
real_git = q.Fleet.git
def slow_walk(self, *args, **kw):
    if args and args[0] == "rev-list":
        return subprocess.CompletedProcess(args, 124, "", "timed out after 30 s")
    return real_git(self, *args, **kw)
n = len(events("clone-ref-refetched")) + len(events("clone-ref-short"))
with patch.object(q.Fleet, "git", slow_walk):
    tip = q.Fleet(url).fetch()
ok(tip == store.cached() and store.whole(tip) and len(events("clone-ref-refetched")) + len(events("clone-ref-short")) == n,
   "a whole tip whose walk times out: no refetch, no clone-ref-short event")

# a ref dropped while the home was down, the home back at the same tip: the watch and the poll fetch it, never
# reading the note's sha as already fetched (the build review: watch_read read Torn on every pass)
qtip = store.cached()
drop(qtip)
why = fails(lambda: q.Fleet(gone).view())
ok(why.startswith("Torn") and store.notes() == {q.REF: qtip} and store.fetched_tip() == "",
   "the queue ref dropped, the home down: its note stands, nothing fetched: %r" % why)
q._DOWN.clear(); q._FRESH.clear()
view, why = q.watch_read(q.Fleet(url), 30)
ok(why is None and sorted(view) == sorted(entries) and store.fetched_tip() == qtip and store.notes() == {},
   "  the home back at that tip: the watch fetches it and reads the queue, the note cleared")
PY
python3 "$T/heal.py" "$QB" "$T/queue.git" "$T/gone.git" > "$T/heal.out" 2>&1
check "$?" "0" "cache clone heal cases"
cat "$T/heal.out"
qreset
echo "a clone ref naming a missing object heals (TODO.md [queue-clone-dangling])"
cat > "$T/dangling.py" <<'PY'
import importlib.machinery, json, sys
q = importlib.machinery.SourceFileLoader("dangling_queue", sys.argv[1]).load_module()
url = sys.argv[2]
def ok(truth, why):
    assert truth, why
    print("  ok  ", why)
store, hosts = q.Fleet(url), q.Hosts(url)
store.do([{"op": "put", "key": "d1", "entry": dict(id="d1", key="d1", branch="claude/laptop/2026-11-14-d1", state="queued",
          queued_at=q.now(), priority="normal", args=[], env={}, needs=[])}], "fixture")
st, why = hosts.put("laptop", {"host": "laptop", "at": q.now(), "load": {}, "mem": {}, "limits": {}, "headroom": {},
                               "slots": {}, "runs": []}, refresh=True)
assert st == "pushed", (st, why)
good = hosts.fetch()
gone = "3d88e695a05bc702d534d808b31d47a2b5899462"   # a build host's, 2026-11-14: in no object store here
ok(store.git("cat-file", "-e", gone).returncode != 0, "the fixture sha is absent from the clone")
# the ref file as that host's stood: a loose ref naming an object the clone lacks
(store.clone / q.HOSTS_REF).write_text(gone + "\n")
ok(store.git("rev-parse", "-q", "--verify", q.HOSTS_REF).stdout.strip() == gone, "  git still resolves it (why nothing caught it)")
q._DOWN.clear(); q._FRESH.clear()
entries = store.entries()
ok("d1" in entries, "the queue reads past the dangling hosts ref")
ev = [json.loads(l) for l in open(q.logdir() / "queue.jsonl") if '"clone-ref-dropped"' in l]
ok([(e["ref"], e["sha"], e["store"]) for e in ev] == [(q.HOSTS_REF, gone, "hosts")],
   "  one clone-ref-dropped event names the ref, its sha and the store whose ref it is, not the fetching one: %s" % ev)
ok(store.git("rev-parse", "-q", "--verify", q.HOSTS_REF).stdout.strip() in ("", good), "  the dangling sha is gone from the clone")
ok(hosts.fetch() == good, "  the hosts store fetches the home's tip again")
ok("laptop" in hosts.rows(good), "  and its rows read")
# the queue's own ref dangling, a hosts fetch meets it too: one clone holds both
(store.clone / q.REF).write_text(gone + "\n")
q._DOWN.clear(); q._FRESH.clear()
ok(hosts.fetch() == good and store.git("rev-parse", "-q", "--verify", q.REF).stdout.strip() != gone,
   "a hosts fetch drops the queue ref's dangling sha as well")
ev = [json.loads(l) for l in open(q.logdir() / "queue.jsonl") if '"clone-ref-dropped"' in l]
ok((ev[-1]["ref"], ev[-1]["store"]) == (q.REF, "fleet"), "  its event names the queue's store: %s" % ev[-1])
ok("d1" in store.entries(), "  and the queue reads again")
# packed, as the sweep's gc packs both refs, with a packed-refs.lock a killed writer left: `update-ref -d` alone
# fails over that lock (the landing review's probe), so the heal removes it first
(store.clone / q.HOSTS_REF).unlink()
(store.clone / "packed-refs").write_text("# pack-refs with: peeled fully-peeled sorted \n%s %s\n" % (gone, q.HOSTS_REF))
(store.clone / "packed-refs.lock").write_text("")
ok(store.git("rev-parse", "-q", "--verify", q.HOSTS_REF).stdout.strip() == gone, "a packed dangling hosts ref resolves too")
q._DOWN.clear(); q._FRESH.clear()
ok(hosts.fetch() == good, "  a fetch past it and a stale packed-refs.lock reads the home's tip")
stuck = [l for l in open(q.logdir() / "queue.jsonl") if '"clone-ref-stuck"' in l]
ok(not stuck and not (store.clone / "packed-refs.lock").exists(), "  the lock is gone and nothing reads as stuck: %s" % stuck)
n = sum(1 for l in open(q.logdir() / "queue.jsonl") if '"clone-ref-dropped"' in l)
store.entries(); hosts.fetch()
ok(sum(1 for l in open(q.logdir() / "queue.jsonl") if '"clone-ref-dropped"' in l) == n, "a healthy clone drops nothing")
PY
python3 "$T/dangling.py" "$QB" "$T/queue.git" > "$T/dangling.out" 2>&1
check "$?" "0" "dangling clone ref cases"
cat "$T/dangling.out"
qreset
echo "the queue clone's repacks run under its lock alone (TODO.md [queue-clone-dangling])"
cat > "$T/repack.py" <<'PY'
import argparse, atexit, contextlib, importlib.machinery, io, json, os, re, shutil, subprocess, sys, time, types
from unittest.mock import patch
q = importlib.machinery.SourceFileLoader("repack_queue", sys.argv[1]).load_module()
url, tmp = sys.argv[2], sys.argv[3]
def ok(truth, why):
    assert truth, why
    print("  ok  ", why)
# keep normal-disk cases deterministic on any runner filesystem; the low-disk block overrides this explicitly
_real_du = q.shutil.disk_usage
_normal_du = lambda _p: types.SimpleNamespace(total=500 << 30, used=480 << 30, free=20 << 30)
q.shutil.disk_usage = _normal_du
atexit.register(setattr, q.shutil, "disk_usage", _real_du)
store = q.Fleet(url)
store.do([{"op": "put", "key": "r1", "entry": dict(id="r1", key="r1", branch="claude/laptop/2026-11-14-r1", state="queued",
          queued_at=q.now(), priority="normal", args=[], env={}, needs=[])}], "fixture")
ok([store.git("config", k).stdout.strip() for k, _ in q.CLONE_CONFIG] == ["false"] * len(q.CLONE_CONFIG),
   "every clone call runs with no background maintenance and no detached gc")
ok(q.Hosts(url).gitb("config", "maintenance.auto").stdout.strip() == b"false", "  the bytes road too")
# a stale multi-pack-index, as a laptop clone's stood: written over two packs, then a repack replaced them
git_ver = store.git("--version").stdout.strip()
pk = store.clone / "objects" / "pack"
assert store.git("repack", "-q", "-d").returncode == 0
store.do([{"op": "set", "key": "r1", "fields": {"note": "a second pack"}}], "fixture")
assert store.git("repack", "-q", "-d").returncode == 0
before = sorted(p.name for p in pk.glob("*.pack"))
assert len(before) >= 2, (git_ver, before)
assert store.git("multi-pack-index", "write").returncode == 0
old = (pk / "multi-pack-index").read_bytes()
assert store.git("repack", "-q", "-a", "-d").returncode == 0
after = sorted(p.name for p in pk.glob("*.pack"))
assert after and (set(before) - set(after)), (git_ver, before, after)
for p in store.midx_files():
    if p.is_dir():
        shutil.rmtree(p)
    else:
        p.unlink(missing_ok=True)
(pk / "multi-pack-index").write_bytes(old)
# `multi-pack-index write` and `verify` need git 2.20+ (below this repo's 2.31 floor and macOS 12's Apple git 2.37) and
# fail on a stale MIDX naming deleted packs on probed git 2.43.0; `fsck --connectivity-only` exits 32
# (ERROR_MULTI_PACK_INDEX) on probed git 2.43.0 and failed on Mac CI git 2.50 through 2026-11-22, but passed on the
# Linux CI runner from 2026-11-28 (runner git version and cause unread until CI prints `git_ver` and `fsck_before.returncode`).
midx_before = store.git("multi-pack-index", "verify")
fsck_before = store.git("fsck", "--connectivity-only")
ok(midx_before.returncode != 0 and (pk / "multi-pack-index").exists(),
   "the fixture's stale multi-pack-index fails multi-pack-index verify (%s; fsck --connectivity-only rc=%d)"
   % (git_ver, fsck_before.returncode))
# what killed writers leave: an old .keep, an old maintenance.lock, a gc.log; and a fresh .keep a writer still holds
packs = sorted(pk.glob("*.pack"))
stale, fresh = packs[0].with_suffix(".keep"), pk / "pack-fresh.keep"
mlock = store.clone / "objects" / "maintenance.lock"
for p in (stale, fresh, mlock):
    p.write_text("fixture\n")
# a fresh maintenance lock is a repacker still running (older code's): held, never a second repack beside it
with store.locked():
    ok(store.collect(timeout=60) is None and (pk / "multi-pack-index").exists(), "a live maintenance run holds the collection")
held = [json.loads(l) for l in open(q.logdir() / "queue.jsonl") if '"sweep-gc-held"' in l]
ok(len(held) == 1 and "maintenance.lock" in held[0]["why"], "  said: %s" % held)
then = time.time() - q.KEEP_STALE_S - 60
for p in (stale, mlock):
    os.utime(p, (then, then))
with store.locked():
    r = store.collect(timeout=60)
ok(r.returncode == 0, "the collection runs: %s" % r.stderr.strip()[-200:])
ok(not (pk / "multi-pack-index").exists(), "  the multi-pack-index is dropped")
ok(not stale.exists() and not (store.clone / "objects" / "maintenance.lock").exists(), "  an old .keep and maintenance.lock go")
ok(fresh.exists(), "  a .keep younger than KEEP_STALE_S stays")
ok([store.git("config", "--local", "--get", k).stdout.strip() for k, _ in q.CLONE_CONFIG] == ["false"] * len(q.CLONE_CONFIG),
   "  and the clone's own config says it too, for older code or a hand-run git there")
ok(store.git("fsck", "--connectivity-only").returncode == 0, "  fsck passes after")
ev = [json.loads(l) for l in open(q.logdir() / "queue.jsonl") if '"clone-midx-dropped"' in l or '"clone-stale-dropped"' in l]
ok([e["event"] for e in ev] == ["clone-stale-dropped", "clone-midx-dropped"] and ev[0]["files"] == 2,
   "  each drop is an event: %s" % ev)
ok("r1" in store.entries(), "  and the queue reads")
fresh.unlink()
n = len(ev)
with store.locked():
    store.collect(timeout=60)
ok(sum(1 for l in open(q.logdir() / "queue.jsonl") if '"clone-midx-dropped"' in l or '"clone-stale-dropped"' in l) == n,
   "a clean clone's collection drops nothing")
# a collection that fails holds the next ones, so a gc that cannot finish never takes the lock every sweep
real = store.git
store.git = lambda *a, **k: subprocess.CompletedProcess(a, 124, "", "timed out after 60 s") if "gc" in a else real(*a, **k)
with store.locked():
    ok(store.collect().returncode == 124, "a timed-out collection says so")
    ok(store.collect() is None, "  the next one is held")
store.git = real
hold = store.clone.parent / "clone.gc-failed"
then = time.time() - q.GC_HOLD_S - 60
os.utime(hold, (then, then))
with store.locked():
    ok(store.collect().returncode == 0 and not hold.exists(), "  and runs again once the hold is past, clearing it")
# a gc killed while it wrote the commit graph leaves its lock, which fails every later gc (exit 128): it goes when old
cg = store.clone / "objects" / "info" / "commit-graph.lock"
cg.parent.mkdir(parents=True, exist_ok=True)
cg.write_text("")
then = time.time() - q.KEEP_STALE_S - 60
os.utime(cg, (then, then))
with store.locked():
    r = store.collect()
ok(r is not None and r.returncode == 0 and not cg.exists(), "an old commit-graph.lock goes, and the collection runs: %s" % (r and r.stderr))
# a file dated ahead of the clock (a clock stepped back since) is stale, never a hold until the clock passes it
ahead = time.time() + 3600
hold.write_text("rc 124\n"); os.utime(hold, (ahead, ahead))
with store.locked():
    ok(store.collect() is not None, "a hold stamp dated ahead of the clock holds nothing")
# stale tmp_pack_*, tmp_idx_* and tmp_obj_* (pack and loose) older than KEEP_STALE_S go beside .keep even when
# gc --auto does nothing, while fresh ones younger than KEEP_STALE_S stay (issue [queue-clone-gc-prune])
fanout = store.clone / "objects" / "ab"
fanout.mkdir(parents=True, exist_ok=True)
stale_tmps = [pk / "tmp_pack_old", pk / "tmp_idx_old", pk / "tmp_obj_old", fanout / "tmp_obj_loose_old",
              pk / (".tmp-1-pack-%s.pack" % ("a" * 40)), pk / ("pack-%s.pack" % ("b" * 40))]
fresh_tmps = [pk / "tmp_pack_fresh", pk / "tmp_idx_fresh", pk / "tmp_obj_fresh", fanout / "tmp_obj_loose_fresh",
              pk / (".tmp-2-pack-%s.pack" % ("c" * 40))]
then = time.time() - q.KEEP_STALE_S - 60
for p in stale_tmps:
    p.write_text("stale\n"); os.utime(p, (then, then))
for p in fresh_tmps:
    p.write_text("fresh\n")
stale_before = sum(1 for l in open(q.logdir() / "queue.jsonl") if '"clone-stale-dropped"' in l)
with store.locked():
    r = store.collect()
ok(r is not None and r.returncode == 0, "collect drops stale temp files on a quiet clone: %s" % (r and r.stderr.strip()))
ok(all(not p.exists() for p in stale_tmps), "  stale tmp_pack_*, tmp_idx_*, tmp_obj_* (pack and loose), staged .tmp-* and an index-less pack go")
ok(all(p.exists() for p in fresh_tmps), "  fresh temp files younger than KEEP_STALE_S stay")
ev_stale = [json.loads(l) for l in open(q.logdir() / "queue.jsonl") if '"clone-stale-dropped"' in l][stale_before:]
ok(len(ev_stale) == 1 and ev_stale[0]["files"] == len(stale_tmps), "  dropped temp files logged in clone-stale-dropped: %s" % ev_stale)
# write() makes tmp_obj_* without the clone's lock: one made after collect() read its clock is live, never stale
live_tmp, real_time, reads = fanout / "tmp_obj_live", time.time, []
def early_clock():
    reads.append(1)
    return real_time() - (5 if len(reads) == 1 else 0)
live_tmp.write_text("live\n")
with store.locked(), patch.object(q.time, "time", early_clock):
    r = store.collect()
ok(r is not None and r.returncode == 0 and live_tmp.exists(), "a temp object made after the collection's clock was read stays")
live_tmp.unlink()
# a repack killed between staging and install leaves `.tmp-<pid>-pack-<hash>.{pack,idx}`, which git already reads:
# prune-packed then drops the loose originals and the staged pack is the clone's only copy. collect installs it,
# whatever its age, never drops it (the fix round's item 1: dropping it by age lost the queue ref)
def staged_only_copy(pid):
    ids = "".join(l.split()[0] + "\n" for l in store.git("rev-list", "--objects", "--all").stdout.splitlines())
    h = store.git("pack-objects", "-q", str(pk / (".tmp-%d-pack" % pid)), input=ids).stdout.strip()
    assert re.fullmatch(r"[0-9a-f]{40,64}", h), h
    for p in list(pk.glob("pack-*")) + [pk / "multi-pack-index"]:   # every other copy goes: the staged pack stands alone
        p.unlink(missing_ok=True)
    assert store.git("prune-packed").returncode == 0
    assert store.git("rev-list", "--objects", store.ref).returncode == 0   # git reads the staged pack
    return h, pk / (".tmp-%d-pack-%s" % (pid, h))
def staged_whole(h, why):
    ok(not list(pk.glob(".tmp-*-pack-%s.*" % h)) and (pk / ("pack-%s.pack" % h)).exists() and (pk / ("pack-%s.idx" % h)).exists(),
       why + ": %s" % sorted(p.name for p in pk.iterdir()))
    ok(store.git("rev-list", "--objects", store.ref).returncode == 0 and "r1" in store.entries(),
       "  the queue ref stands whole and the queue reads")
h, staged = staged_only_copy(9)
for ext in (".pack", ".idx"):
    os.utime(staged.with_name(staged.name + ext), (then, then))
with store.locked():
    r = store.collect()
ok(r is not None and r.returncode == 0, "a whole staged pack past KEEP_STALE_S: collect runs: %s" % (r and r.stderr))
staged_whole(h, "  it is installed as pack-<hash>, never dropped by age")
# a fresh .pack beside an aged .idx, during a failure hold: installed all the same, and the hold still holds the repack
h, staged = staged_only_copy(10)
os.utime(staged.with_name(staged.name + ".idx"), (then, then))
hold.write_text("rc 124: timed out after 60 s\n")
with store.locked():
    ok(store.collect() is None, "a staged pack with a fresh .pack and an aged .idx, the repack held")
staged_whole(h, "  it is installed during the hold")
hold.unlink()
# a staged copy of a pack that already stands whole goes, and the standing pack stays
for ext in (".pack", ".idx"):
    shutil.copyfile(pk / ("pack-%s%s" % (h, ext)), pk / (".tmp-11-pack-%s%s" % (h, ext)))
with store.locked():
    r = store.collect()
staged_whole(h, "a staged copy of a whole pack-<hash> goes")
# an install a crash cut after its .pack moved: the staged .idx still goes in, so the moved pack is no torn leftover
os.rename(pk / ("pack-%s.idx" % h), pk / (".tmp-12-pack-%s.idx" % h))
os.utime(pk / ("pack-%s.pack" % h), (then, then))
with store.locked():
    r = store.collect()
staged_whole(h, "a half-done install is finished, never its moved .pack dropped as index-less")
ok(any(json.loads(l)["event"] == "clone-staged-installed" for l in open(q.logdir() / "queue.jsonl")),
   "  each install is an event")
# an install whose rename fails leaves the aged staged pack for the next collection, never to the stale loop's age
h, staged = staged_only_copy(13)
for ext in (".pack", ".idx"):
    os.utime(staged.with_name(staged.name + ext), (then, then))
with store.locked(), patch.object(q.os, "rename", side_effect=OSError(28, "No space left on device")):
    r = store.collect()
ok(all(staged.with_name(staged.name + ext).exists() for ext in (".pack", ".idx"))
   and store.git("rev-list", "--objects", store.ref).returncode == 0,
   "an install that fails keeps the aged staged pack, and the queue ref stands whole")
with store.locked():
    r = store.collect()
staged_whole(h, "  the next collection installs it")
# a rename failing after the first moved half the pack: it goes back to its staged name, readable at once, and this
# collection stops before heal (which would read the ref's objects as missing and drop it) and before any gc
h, staged = staged_only_copy(14)
for ext in (".pack", ".idx"):
    os.utime(staged.with_name(staged.name + ext), (then, then))
real_rename, renames = os.rename, []
def second_rename_fails(a, b):
    renames.append(a)
    if len(renames) == 2:
        raise OSError(28, "No space left on device")
    return real_rename(a, b)
with store.locked(), patch.object(q.os, "rename", side_effect=second_rename_fails):
    r = store.collect()
ok(r is None and not hold.exists() and len(renames) >= 3
   and all(staged.with_name(staged.name + ext).exists() for ext in (".pack", ".idx"))
   and not (pk / ("pack-%s.pack" % h)).exists()
   and store.git("rev-list", "--objects", store.ref).returncode == 0,
   "a half-done install goes back to its staged name, the ref whole right after, no hold (renames=%d)" % len(renames))
with store.locked():
    r = store.collect()
staged_whole(h, "  the next collection installs it")
# a gc that fails under the lock leaves its own partial tmp_pack_*: it goes at once, an older one waits for its age
before_tmp, gc_own = pk / "tmp_pack_before", [pk / "tmp_pack_gcown", pk / "tmp_idx_gcown"]
before_tmp.write_text("older\n")
os.utime(before_tmp, (time.time() - 30, time.time() - 30))
plain_git = store.git
def gc_fails(*a, **k):
    if "gc" in a:
        for p in gc_own:
            p.write_text("partial\n")
        return subprocess.CompletedProcess(a, 128, "", "fatal: write error: No space left on device")
    return plain_git(*a, **k)
with patch.object(store, "git", side_effect=gc_fails), store.locked():
    r = store.collect()
ok(r is not None and r.returncode == 128 and hold.exists() and not any(p.exists() for p in gc_own)
   and before_tmp.exists(), "a failed gc's own temp packs go with it, an older fresh one stays")
hold.unlink()
before_tmp.unlink()
# a failed gc holds only the repack: its stale scratch files must still release disk space during GC_HOLD_S
hold.write_text("rc 124: timed out after 60 s\n")
held_keep = pk / "pack-held.keep"
for p in stale_tmps + [held_keep, cg]:
    p.write_text("stale\n"); os.utime(p, (then, then))
for p in fresh_tmps:
    p.write_text("fresh\n")
with store.locked(), patch.object(store, "git", side_effect=AssertionError("held gc must not run git")):
    r = store.collect()
ok(r is None and hold.exists(), "a failed gc still holds repacking for GC_HOLD_S")
ok(all(not p.exists() for p in stale_tmps + [held_keep, cg]),
   "  stale temp files, .keep and commit-graph.lock go even while repacking is held")
ok(all(p.exists() for p in fresh_tmps), "  fresh temp files survive a held collection")
hold.unlink()
for p in fresh_tmps:
    p.unlink()
# many packs of young unreachable orphans (past KEEP_STALE_S, far younger than git's 2-week default) collect
# within GC_TIMEOUT to one pack of the reachable objects while fresh temp files and in-flight loose objects stay
def count_objects():
    out = {}
    for line in store.git("count-objects", "-v").stdout.splitlines():
        k, _, v = line.partition(":")
        if v.strip().isdigit():
            out[k.strip()] = int(v.strip())
    return out
def reachable_count():
    return len(store.git("rev-list", "--all", "--objects").stdout.splitlines())
def has_obj(sha):
    return store.git("cat-file", "-e", sha).returncode == 0
def drop_fresh_unreachable(*loose):
    # fixture cleanup: a fresh unreachable object survives a collect loose or in a cruft pack (.mtimes); drop both
    for m in list(pk.glob("*.mtimes")):
        for ext in (".pack", ".idx", ".rev", ".mtimes", ".bitmap"):
            m.with_suffix(ext).unlink(missing_ok=True)
    for lp in loose:
        lp.unlink(missing_ok=True)
blob_dir = os.path.join(tmp, "orphan-blobs")
os.makedirs(blob_dir, exist_ok=True)
blob_paths = []
for i in range(55):
    bp = os.path.join(blob_dir, "o%d" % i)
    with open(bp, "w") as bf:
        bf.write(("orphan-%d-" % i) * 120)
    blob_paths.append(bp)
orphan_shas = store.git("hash-object", "-w", "--stdin-paths", input="\n".join(blob_paths) + "\n").stdout.split()
assert len(orphan_shas) == 55
for sha in orphan_shas:
    assert store.git("pack-objects", "-q", str(pk / "pack"), input=sha + "\n").returncode == 0
assert store.git("prune-packed", "-q").returncode == 0
for p in pk.glob("pack-*"):
    os.utime(p, (then, then))
ok(len(list(pk.glob("*.pack"))) >= 55, "fixture holds many packs of young unreachable orphans (%d)" % len(list(pk.glob("*.pack"))))
old_loose = store.git("hash-object", "-w", "--stdin", input="expired-loose-orphan\n").stdout.strip()
old_loose_p = store.clone / "objects" / old_loose[:2] / old_loose[2:]
os.utime(old_loose_p, (then, then))
fresh_loose = store.git("hash-object", "-w", "--stdin", input="inflight-loose-object\n").stdout.strip()
fresh_loose_p = store.clone / "objects" / fresh_loose[:2] / fresh_loose[2:]
stale_tp = pk / "tmp_pack_orphan_old"
stale_tp.write_text("stale\n"); os.utime(stale_tp, (then, then))
for p in fresh_tmps:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("fresh\n")
t0 = time.monotonic()
with store.locked():
    r = store.collect()
elapsed = time.monotonic() - t0
ok(r is not None and r.returncode == 0 and elapsed < q.GC_TIMEOUT,
   "young orphan packs collect within GC_TIMEOUT (%.2f s): %s" % (elapsed, (r and r.stderr.strip()[-160:])))
ok(not stale_tp.exists(), "  stale temp pack dropped alongside orphan collection")
ok(all(p.exists() for p in fresh_tmps), "  fresh temp files younger than KEEP_STALE_S survive active gc")
ok(not has_obj(old_loose) and has_obj(fresh_loose),
   "  expired loose orphan pruned while fresh in-flight loose object survives active gc")
ok(not any(has_obj(sha) for sha in orphan_shas), "  all expired packed orphans go before fixture cleanup")
for p in fresh_tmps:
    p.unlink()
drop_fresh_unreachable(fresh_loose_p)
co = count_objects()
reach = reachable_count()
ok(len(list(pk.glob("*.pack"))) == 1 and not list(pk.glob("*.mtimes")),
   "  one pack remains with no cruft pack: %s" % [p.name for p in pk.glob("*")])
ok(co.get("count") == 0 and co.get("packs") == 1 and co.get("in-pack") == reach,
   "  only the %d reachable objects remain (count-objects=%s)" % (reach, co))
ok(store.git("fsck", "--connectivity-only").returncode == 0 and "r1" in store.entries(),
   "  fsck passes and the queue reads after pruning young orphans")
# force a repack of fresh cruft too: gc --auto with only two packs does nothing, hiding a cruftPacks=false
# regression. A writer rewriting an expired cruft object leaves a fresh loose copy; neither separate prune step
# may remove it before gc reads its age, regardless of the cruft pack file's age.
def seed_cruft():
    shas = store.git("hash-object", "-w", "--stdin-paths", input="\n".join(blob_paths[:20]) + "\n").stdout.split()
    for sha in shas:
        os.utime(store.clone / "objects" / sha[:2] / sha[2:], (then, then))
    return store.git("repack", "-q", "-d", "--cruft").returncode == 0 and bool(list(pk.glob("*.mtimes")))
if seed_cruft():
    for aged in (False, True):
        if aged:
            assert seed_cruft()
            for p in pk.glob("pack-*"):
                os.utime(p, (then, then))
        extra_sha = store.git("hash-object", "-w", "--stdin", input="force-cruft-gc-%s\n" % aged).stdout.strip()
        assert store.git("pack-objects", "-q", str(pk / "pack"), input=extra_sha + "\n").returncode == 0
        rewritten = store.git("hash-object", "-w", "--stdin-paths", input=blob_paths[0] + "\n").stdout.strip()
        rewritten_p = store.clone / "objects" / rewritten[:2] / rewritten[2:]
        ok(rewritten == orphan_shas[0] and rewritten_p.exists(), "fixture rewrites expired cruft as fresh loose data")
        seen_cruft = []
        cruft_git_real = store.git
        def cruft_git(*a, **k):
            if any(verb in a for verb in ("prune-packed", "prune", "gc")):
                seen_cruft.append(a)
            return cruft_git_real(*a, **k)
        with patch.object(q.shutil, "disk_usage", lambda _p: types.SimpleNamespace(total=77 << 30, free=4096)), \
                patch.object(store, "git", side_effect=cruft_git), store.locked():
            r = store.collect()
        co2 = count_objects()
        ok(r is not None and r.returncode == 0 and len(seen_cruft) == 1 and "gc" in seen_cruft[0]
           and "--auto" not in seen_cruft[0],
           "low-disk cruft collection forces gc without either prune step (aged=%s, seen=%s)" % (aged, seen_cruft))
        ok(co2.get("count") == 0, "forced cruft gc loosens none of its orphans (aged=%s, count-objects=%s)" % (aged, co2))
        ok(has_obj(rewritten) and has_obj(extra_sha) and not any(has_obj(sha) for sha in orphan_shas[1:20]),
           "  fresh rewritten and packed objects survive while expired cruft goes before fixture cleanup")
        drop_fresh_unreachable(rewritten_p, store.clone / "objects" / extra_sha[:2] / extra_sha[2:])
    # on a normal disk, aged cruft still collects at once without waiting for gc.autoPackLimit
    assert seed_cruft()
    for p in pk.glob("pack-*"):
        os.utime(p, (then, then))
    with store.locked():
        r = store.collect()
    co2 = count_objects()
    ok(r is not None and r.returncode == 0 and len(list(pk.glob("*.pack"))) == 1 and not list(pk.glob("*.mtimes"))
       and co2.get("count") == 0 and co2.get("in-pack") == reachable_count(),
       "a cruft pack older than the window collects at once to one reachable pack (count-objects=%s)" % co2)
else:
    store.git("prune", "--expire=%s" % q.GC_PRUNE_EXPIRE)
# nearly-full disk: _disk_low thresholds, prune-before-repack ordering, and fresh object/temp survival
try:
    for total, free, want, label in [
        (77 << 30, 0, True, "0 free is low"),
        (77 << 30, 500 << 20, True, "500 MiB of 77 GiB is low"),
        (500 << 30, 20 << 30, False, "20 GiB of 500 GiB is not low"),
        (512 << 20, 400 << 20, False, "400 MiB of 512 MiB tmpfs is not low"),
        (512 << 20, 40 << 20, True, "40 MiB of 512 MiB tmpfs is low"),
    ]:
        q.shutil.disk_usage = lambda _p, _t=total, _f=free: types.SimpleNamespace(total=_t, used=_t - _f, free=_f)
        ok(q._disk_low(store.clone) is want, "_disk_low: %s" % label)
    # create expired loose orphan + fresh in-flight loose orphan + fresh temp files + a second aged orphan pack;
    # fail gc if expired loose objects were not pruned before repacking
    old_low_sha = store.git("hash-object", "-w", "--stdin", input="expired-loose-low-disk\n").stdout.strip()
    old_low_p = store.clone / "objects" / old_low_sha[:2] / old_low_sha[2:]
    os.utime(old_low_p, (then, then))
    fresh_low_sha = store.git("hash-object", "-w", "--stdin", input="inflight-loose-low-disk\n").stdout.strip()
    fresh_low_p = store.clone / "objects" / fresh_low_sha[:2] / fresh_low_sha[2:]
    for p in fresh_tmps:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("fresh\n")
    pack_sha = store.git("hash-object", "-w", "--stdin", input="packed-orphan-low-disk\n").stdout.strip()
    assert store.git("pack-objects", "-q", str(pk / "pack"), input=pack_sha + "\n").returncode == 0
    for p in pk.glob("pack-*"):
        os.utime(p, (then, then))
    ok(old_low_p.exists() and fresh_low_p.exists() and len(list(pk.glob("pack-*.pack"))) == 2,
       "low-disk fixture holds expired and fresh loose objects and >1 pack")
    q.shutil.disk_usage = lambda _p: types.SimpleNamespace(total=77 << 30, used=(77 << 30) - 4096, free=4096)
    seen = []
    real_git = store.git
    def low_git(*a, **k):
        if "prune-packed" in a:
            seen.append("prune-packed")
        elif "prune" in a:
            seen.append("prune")
        elif "gc" in a:
            seen.append("gc")
            # emulate a full disk: gc fails if expired loose objects were not unlinked before repacking
            if old_low_p.exists():
                return subprocess.CompletedProcess(a, 128, "", "fatal: Out of diskspace")
        return real_git(*a, **k)
    store.git = low_git
    try:
        with store.locked():
            r = store.collect()
    finally:
        store.git = real_git
    ok(r is not None and r.returncode == 0 and seen == ["prune-packed", "prune", "gc"],
       "on a nearly-full disk prune-packed and prune run before gc (seen=%s, err=%s)" % (seen, r and r.stderr.strip()))
    ok(not has_obj(old_low_sha) and has_obj(fresh_low_sha) and all(p.exists() for p in fresh_tmps),
       "  expired loose orphan pruned before gc while fresh loose object and fresh temp files survive")
    ok(not has_obj(pack_sha), "  expired packed orphan goes before low-disk fixture cleanup")
    for p in fresh_tmps:
        p.unlink()
    drop_fresh_unreachable(fresh_low_p)
    co3 = count_objects()
    ok(co3.get("count") == 0 and len(list(pk.glob("*.pack"))) == 1 and co3.get("in-pack") == reachable_count(),
       "  and the clone ends at one reachable pack with no loose objects")
    ok(store.git("fsck", "--connectivity-only").returncode == 0, "  fsck passes after low-disk collect")
    # if low-disk prune times out, gc does not run and the hold stamp is written
    seen2 = []
    def prune_timeout(*a, **k):
        if "prune" in a and "prune-packed" not in a:
            seen2.append("prune")
            return subprocess.CompletedProcess(a, 124, "", "timed out after 60 s")
        if "gc" in a:
            seen2.append("gc")
        return real_git(*a, **k)
    store.git = prune_timeout
    try:
        with store.locked():
            r = store.collect()
    finally:
        store.git = real_git
    ok(r is not None and r.returncode == 124 and seen2 == ["prune"] and hold.exists(),
       "a timed-out low-disk prune skips gc and writes the hold stamp (seen=%s)" % seen2)
    hold.unlink(missing_ok=True)
    # on a normal disk, collect does not run separate prune-packed/prune steps ahead of gc
    q.shutil.disk_usage = _normal_du
    seen_ok = []
    def normal_git(*a, **k):
        for verb in ("prune-packed", "prune", "gc"):
            if verb in a:
                seen_ok.append(verb)
                break
        return real_git(*a, **k)
    store.git = normal_git
    try:
        with store.locked():
            r = store.collect()
    finally:
        store.git = real_git
    ok(r is not None and r.returncode == 0 and seen_ok == ["gc"],
       "on a normal disk collect runs gc directly without pre-pruning (seen=%s)" % seen_ok)
    # what a killed repack left, still too fresh to drop, is no second plain pack: no full gc each low-disk sweep
    q.shutil.disk_usage = lambda _p: types.SimpleNamespace(total=77 << 30, used=(77 << 30) - 4096, free=4096)
    left = [pk / (".tmp-3-pack-%s.pack" % ("d" * 40)), pk / ("pack-%s.pack" % ("e" * 40))]
    for p in left:
        p.write_text("fresh\n")
    seen_gc = []
    def left_git(*a, **k):
        if "gc" in a:
            seen_gc.append("--auto" in a)
        return real_git(*a, **k)
    with patch.object(store, "git", side_effect=left_git), store.locked():
        r = store.collect()
    ok(r is not None and r.returncode == 0 and seen_gc == [True] and all(p.exists() for p in left),
       "a staged or index-less pack forces no full gc on a low disk (auto=%s)" % seen_gc)
    for p in left:
        p.unlink()
    q.shutil.disk_usage = _normal_du
    # A scope clone is not repaired by the fleet retirement read. Heal its dangling ref under the same lock
    # before early low-disk collection, or prune fails and writes a six-hour hold that survives the later fetch.
    scope = q.Scope("gc-repair", url)
    scope_tip = scope.fetch()
    scope_orphan = scope.git("hash-object", "-w", "--stdin", input="expired-scope-orphan\n").stdout.strip()
    scope_orphan_p = scope.clone / "objects" / scope_orphan[:2] / scope_orphan[2:]
    os.utime(scope_orphan_p, (then, then))
    (scope.clone / scope.ref).write_text("f" * 40 + "\n")
    q.shutil.disk_usage = lambda _p: types.SimpleNamespace(total=77 << 30, free=500 << 20)
    scope_trace, scope_git_real = [], scope.git
    def scope_git(*a, **k):
        if a[:3] == ("update-ref", "--no-deref", "-d"):
            scope_trace.append("heal")
        elif a[0] in ("prune-packed", "prune", "fetch") or "gc" in a:
            scope_trace.append("gc" if "gc" in a else a[0])
        return scope_git_real(*a, **k)
    with patch.object(scope, "git", side_effect=scope_git):
        collected_scope = q._sweep_collect(scope)
        scope_entries = scope.entries()
    ok(collected_scope and "r1" in scope_entries and scope.cached() == scope_tip
       and scope_trace == ["heal", "prune-packed", "prune", "gc", "fetch"],
       "a low-disk scope clone heals before collection, then fetches successfully (trace=%s)" % scope_trace)
    ok(not scope_orphan_p.exists() and not (scope.clone.parent / "clone.gc-failed").exists(),
       "  expired scope garbage goes without a failure hold surviving ref repair")
    # the same with the ref packed and the disk full: its delete fails ENOSPC until collect's stale-file cleanup
    # frees room, so collect heals after that cleanup and before pruning, never a hold the later fetch outlives
    full = q.Scope("gc-enospc", url)
    full_tip = full.fetch()
    full.git("pack-refs", "--all")
    packed = full.clone / "packed-refs"
    packed.write_text(packed.read_text().replace("%s %s\n" % (full_tip, full.ref), "%s %s\n" % ("f" * 40, full.ref)))
    ok(full.git("rev-parse", "-q", "--verify", full.ref).stdout.strip() == "f" * 40, "a packed dangling scope ref resolves")
    full_stale = full.clone / "objects" / "pack" / "tmp_pack_enospc"
    full_stale.write_text("stale\n"); os.utime(full_stale, (then, then))
    q.shutil.disk_usage = lambda _p: types.SimpleNamespace(total=77 << 30, free=0 if full_stale.exists() else 10 << 20)
    full_trace, full_git_real = [], full.git
    def full_git(*a, **k):
        if a[:3] == ("update-ref", "--no-deref", "-d"):
            if full_stale.exists():
                full_trace.append("heal-enospc")
                return subprocess.CompletedProcess(a, 1, "", "error: No space left on device")
            full_trace.append("heal")
        elif a[0] in ("prune-packed", "prune", "fetch") or "gc" in a:
            full_trace.append("gc" if "gc" in a else a[0])
        return full_git_real(*a, **k)
    with patch.object(full, "git", side_effect=full_git):
        collected_full = q._sweep_collect(full)
        full_entries = full.entries()
    ok(collected_full and "r1" in full_entries and full.cached() == full_tip
       and full_trace == ["heal", "prune-packed", "prune", "gc", "fetch"],
       "a full-disk packed dangling ref heals once the stale files go, then collection runs (trace=%s)" % full_trace)
    ok(not full_stale.exists() and not (full.clone.parent / "clone.gc-failed").exists(),
       "  the stale temp pack goes and no failure hold stands")
    q.shutil.disk_usage = _normal_du
    # a gc killed while it deletes a cruft pack leaves an .mtimes with no pack (or no .idx) beside it, which no later
    # gc removes: it is no cruft pack, so it neither forces a full gc nor stops the low-disk pruning
    torn = [pk / ("pack-%s.mtimes" % (c * 40)) for c in "ab"] + [pk / ("pack-%s.pack" % ("b" * 40))]
    for low_disk in (True, False):
        for p in torn:
            p.write_text("torn\n")
        if low_disk:   # fresh, so the stale-file cleanup leaves them standing while collect judges them
            q.shutil.disk_usage = lambda _p: types.SimpleNamespace(total=77 << 30, free=500 << 20)
        else:
            q.shutil.disk_usage = _normal_du
            for p in torn:
                os.utime(p, (then, then))
        torn_cmds = []
        def torn_git(*a, **k):
            torn_cmds.append(a)
            return real_git(*a, **k)
        with patch.object(store, "git", side_effect=torn_git), store.locked():
            r = store.collect()
        verbs = [a[0] if a[0] in ("prune-packed", "prune") else "gc" for a in torn_cmds
                 if a[0] in ("prune-packed", "prune") or "gc" in a]
        if low_disk:
            ok(r.returncode == 0 and verbs == ["prune-packed", "prune", "gc"] and all(p.exists() for p in torn),
               "a fresh torn cruft pack stays, and a low disk still prunes before gc (verbs=%s, err=%s)" % (verbs, r.stderr))
        else:
            ok(r.returncode == 0 and verbs == ["gc"] and "--auto" in torn_cmds[-1] and not any(p.exists() for p in torn),
               "an aged torn cruft pack goes, and forces no full gc (last=%s, err=%s)" % (torn_cmds[-1], r.stderr))
    # collect drops a stale multi-pack-index before heal() asks git which refs dangle
    order = []
    with patch.object(store, "drop_midx", lambda why: order.append("midx")), \
         patch.object(store, "heal", lambda timeout=30: order.append("heal")), store.locked():
        store.collect()
    ok(order == ["midx", "heal"], "collect drops the multi-pack-index before it heals: %s" % order)
    # _sweep() recovers a 0-free-space clone even when retirement_view()'s fetch fails ENOSPC and caches _DOWN
    sweep_ctx = argparse.Namespace(host="laptop", cap=3, launchctl="/bin/true",
                                   prefix="org.example.claude", jobbin="/bin/true", rch="", event_at=None)
    def run_sweep(one, retire, **fleet):
        """q._sweep over store ONE alone, its other roads stubbed and Fleet's methods replaced by FLEET's."""
        nothing = lambda *a, **k: None
        with contextlib.ExitStack() as st, contextlib.redirect_stdout(io.StringIO()):
            for name, stub in dict(
                    rc_mod=lambda: argparse.Namespace(refresh_soon=nothing, builder_refresh=nothing),
                    retirement_view=retire, reconcile_retired_scopes=nothing, sample_soon=nothing,
                    claims_here=lambda: True, kick_hold=nothing, drain_land=lambda *a: [], migrate_local=lambda *a: [],
                    records=lambda: {}, stores=lambda reg=None: [one], reconcile_reservations=nothing,
                    sweep_reconcile_lost_leases=nothing, prefetch_prs=nothing, close_cards=lambda: [],
                    sweep_canaries=nothing, claim=lambda c: [], answers_sweep=nothing,
                    kicks_mid_pass=lambda c, h: False, audit_pass=lambda h, t: False, poll_tend=nothing).items():
                st.enter_context(patch.object(q, name, stub))
            for name, stub in fleet.items():
                st.enter_context(patch.object(q.Fleet, name, stub))
            return q._sweep(argparse.Namespace(), sweep_ctx)
    stale_sw = pk / "tmp_pack_sweep_enospc"
    stale_sw.write_text("stale\n"); os.utime(stale_sw, (then, then))
    q._DOWN.clear(); q._FRESH.clear()
    trace = []
    real_fetch = q.Fleet.fetch
    real_collect = q.Fleet.collect
    def sweep_fetch(self_s, timeout=30):
        if stale_sw.exists():
            trace.append("fetch-enospc")
            q._DOWN[self_s.down_key()] = (time.monotonic(), "No space left on device")
            raise q.Unreachable("No space left on device")
        trace.append("fetch-ok")
        return real_fetch(self_s, timeout=timeout)
    def sweep_collect(self_s, timeout=q.GC_TIMEOUT):
        trace.append("collect")
        return real_collect(self_s, timeout=timeout)
    def sweep_retire(cached=False):
        if not cached:
            store.fetch()
        return {}
    q.shutil.disk_usage = lambda _p: (types.SimpleNamespace(total=77 << 30, used=77 << 30, free=0)
                                      if stale_sw.exists() else _normal_du(_p))
    sw_rc = run_sweep(store, sweep_retire, fetch=sweep_fetch, collect=sweep_collect)
    ok(sw_rc == 0 and not stale_sw.exists() and url not in q._DOWN,
       "_sweep reclaims a 0-free clone before entries() and clears _DOWN (trace=%s)" % trace)
    ok(trace[:2] == ["fetch-enospc", "collect"] and "fetch-ok" in trace[2:],
       "  after ENOSPC in retirement_view, _sweep collects and then fetches in the same pass: %s" % trace)
    # and if the disk only hits low space during fetch() itself, except (Unreachable, Torn) still runs collect()
    stale_mid = pk / "tmp_pack_sweep_mid_enospc"
    stale_mid.write_text("stale\n"); os.utime(stale_mid, (then, then))
    q._DOWN.clear(); q._FRESH.clear()
    mid_low = [False]
    trace2 = []
    def mid_fetch(self_s, timeout=30):
        mid_low[0] = True
        trace2.append("fetch-enospc")
        q._DOWN[self_s.down_key()] = (time.monotonic(), "No space left on device")
        raise q.Unreachable("No space left on device")
    def mid_collect(self_s, timeout=q.GC_TIMEOUT):
        trace2.append("collect")
        return real_collect(self_s, timeout=timeout)
    q.shutil.disk_usage = lambda _p: (types.SimpleNamespace(total=77 << 30, used=77 << 30, free=0)
                                      if (mid_low[0] and stale_mid.exists()) else _normal_du(_p))
    mid_rc = run_sweep(store, lambda cached=False: {}, fetch=mid_fetch, collect=mid_collect)
    ok(mid_rc == 0 and not stale_mid.exists() and url not in q._DOWN and trace2 == ["fetch-enospc", "collect"],
       "a mid-fetch ENOSPC still triggers low-disk collect in except (Unreachable, Torn) and clears _DOWN (trace=%s)" % trace2)
    # a tip short of a tree fails the early collection's prune; the same pass's fetch mends it, so the sweep lifts the
    # hold that failure wrote and collects again. A hold from an earlier pass, or a timeout, is no such failure
    short = q.Scope("gc-short-tip", url)
    short_tip = short.fetch()
    short_tree = short.git("rev-parse", short_tip + "^{tree}").stdout.strip()
    short_p = short.clone / "objects" / short_tree[:2] / short_tree[2:]
    short_hold = short.clone.parent / "clone.gc-failed"
    ok(short_p.exists(), "the fetched tip's tree is loose")
    short_p.unlink()
    q._DOWN.clear(); q._FRESH.clear()
    rcs = []
    def short_collect(self_s, timeout=q.GC_TIMEOUT):
        r = real_collect(self_s, timeout=timeout)
        rcs.append(r if r is None else r.returncode)
        return r
    q.shutil.disk_usage = lambda _p: types.SimpleNamespace(total=77 << 30, free=500 << 20)
    short_rc = run_sweep(short, lambda cached=False: {}, collect=short_collect)
    ok(short_rc == 0 and len(rcs) == 2 and rcs[0] not in (None, 0, 124) and rcs[1] == 0
       and short.whole(short.cached()) and not short_hold.exists(),
       "a low-disk clone whose tip lacks a tree collects once the pass's fetch mends it (rcs=%s)" % rcs)
    short_hold.write_text("rc 124: timed out\n")
    del rcs[:]
    run_sweep(short, lambda cached=False: {}, collect=short_collect)
    ok(rcs == [None] and short_hold.exists(), "  an earlier pass's hold stands (rcs=%s)" % rcs)
    short_hold.unlink()
    with patch.object(q.Fleet, "collect", lambda self_s: subprocess.CompletedProcess((), 124, "", "timed out")):
        ok(q._sweep_collect(short) is None, "  and a timed-out collection asks for no second one")
    # the early collection lifts a down mark once it ran, failed included (its cleanup freed room); a hung home's stands
    for why, early, stays in (("fatal: index-pack failed", False, False), ("No space left on device", True, False),
                              ("timed out after 30 s", True, True), ("No space left on device", None, True)):
        q._DOWN.clear()
        q._DOWN[short.down_key()] = (time.monotonic(), why)
        q._lift_down(short, early)
        ok((short.down_key() in q._DOWN) == stays, "  a down mark [%s] after an early run %s: %s"
           % (why, early, "stands" if stays else "lifted"))
    # so a failed early collection whose pass met a full disk's mark still collects again once the fetch answers
    q._DOWN.clear(); q._FRESH.clear()
    del rcs[:]
    def fail_first(self_s, timeout=q.GC_TIMEOUT):
        if not rcs:
            rcs.append(128)
            return subprocess.CompletedProcess((), 128, "", "fatal: unable to read tree")
        return short_collect(self_s, timeout=timeout)
    def mark_full(cached=False):
        q._DOWN[short.down_key()] = (time.monotonic(), "fatal: index-pack failed")
        return {}
    run_sweep(short, mark_full, collect=fail_first)
    ok(rcs == [128, 0] and short.down_key() not in q._DOWN and not short_hold.exists(),
       "  a failed early collection behind a full disk's down mark is collected again in its pass (rcs=%s)" % rcs)
finally:
    q.shutil.disk_usage = _real_du
# a timeout ends the call's whole process group: a child of git (gc's repack) never outlives the lock
def gone(pid):
    for _ in range(100):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        if subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip().startswith("Z"):
            return True
        time.sleep(0.1)
    try:
        os.kill(pid, 9)
    except OSError:
        pass
    return False
def pid_of(f):
    for _ in range(100):   # the child writes it once sh has started, which a loaded runner takes its time over
        try:
            return int(open(f).read())
        except (OSError, ValueError):
            time.sleep(0.1)
    raise AssertionError("no pid in %s" % f)
pidf = os.path.join(tmp, "child.pid")
try:
    q._clone_run(["sh", "-c", 'sleep 30 & echo $! > "$1"; wait', "_", pidf], timeout=3)
    ok(False, "the call should have timed out")
except subprocess.TimeoutExpired:
    pass
ok(gone(pid_of(pidf)), "a timed-out call leaves no child running")
# and git stays in its caller's process group: a group kill aimed at the caller reaches git's own children
pidf2 = os.path.join(tmp, "child2.pid")
caller = subprocess.Popen([sys.executable, "-c", "import importlib.machinery, sys; "
                           "q = importlib.machinery.SourceFileLoader('c', sys.argv[1]).load_module(); "
                           "q._clone_run(['sh', '-c', 'sleep 30 & echo $! > \"$1\"; wait', '_', sys.argv[2]], timeout=60)",
                           sys.argv[1], pidf2], start_new_session=True)
child = pid_of(pidf2)
os.killpg(caller.pid, 9)
caller.wait()
ok(gone(child), "a group kill of the caller leaves no child running")
PY
echo off > "$(cfg_own wharf-runs/redrive)"   # its sweeps count each fetch, and the park pass reads the store once more
python3 "$T/repack.py" "$QB" "$T/queue.git" "$T" > "$T/repack.out" 2>&1
check "$?" "0" "queue clone repack cases"
rm -f "$(cfg_own wharf-runs/redrive)"
cat "$T/repack.out"
qreset
fi   # part 1
if part_on 2; then
# These files share one queue, config dir and HOME, each from a clean queue (qreset). Three lanes run them on a copy of the
# fixture each (lanes.sh): one chain, they were half of this part.
. "$(dirname "$0")/lanes.sh"
lane_copy 1; ( lane_in 1
echo "S14, the queue keeps what it is given: a refused put said not queued, a stalled claim handed back, the removal log;"
echo "queue-no-eat S3, every caller settles: each road leaves a ledger job there, an old removal refused, the outbox keeps"
python3 "$(dirname "$0")/test_queue_keeps.py" "$QB" "$T" > "$T/keeps.out" 2>&1
check "$?" "0" "S14's and S3's cases (tests/test_queue_keeps.py)"
cat "$T/keeps.out"
qreset
echo "account-drain S4: the desk's drain plan, drain.json at the hosts ref's root, kept by every writer of that ref"
python3 "$(dirname "$0")/test_queue_drain.py" "$QB" "$T" > "$T/drain.out" 2>&1
check "$?" "0" "S4's cases (tests/test_queue_drain.py)"
cat "$T/drain.out"
qreset
echo "evolve-any-node-build S7: dispatch-queue records put (refs/regatta/records/<host>, day-first root, two hosts)"
python3 "$(dirname "$0")/test_records_ref.py" "$QB" "$T" > "$T/records-ref.out" 2>&1
check "$?" "0" "S7's cases (tests/test_records_ref.py)"
cat "$T/records-ref.out"
qreset
echo "ship-at S3: the ships scheduled ahead, scheduled-ships.json at the hosts ref's root: put, drop, get and list --all"
python3 "$(dirname "$0")/test_queue_ships.py" "$QB" "$T" > "$T/ships.out" 2>&1
check "$?" "0" "S3's cases (tests/test_queue_ships.py)"
cat "$T/ships.out"
qreset
echo "queue-no-eat S1, the moves log: a line per move in its write's commit, two writers on one host, an older writer, a lost race"
python3 "$(dirname "$0")/test_queue_moves.py" "$QB" "$T" > "$T/moves.out" 2>&1
check "$?" "0" "S1's cases (tests/test_queue_moves.py)"
cat "$T/moves.out"
lane_out ) > "$T/lane1.out" 2>&1 & lane_on 1
lane_copy 2; ( lane_in 2
echo "queue-claim-dead: a start word that loses the queue ref's swap asks once more, else its claim is handed back"
python3 "$(dirname "$0")/test_queue_start_retry.py" "$QB" "$T" > "$T/start-retry.out" 2>&1
check "$?" "0" "queue-claim-dead's cases (tests/test_queue_start_retry.py)"
cat "$T/start-retry.out"
qreset
echo "queue-no-eat S2, the reducer: settle, parked, landing and done, the step budget, the put rules, no removal but from done"
python3 "$(dirname "$0")/test_queue_ledger.py" "$QB" "$T" > "$T/ledger.out" 2>&1
check "$?" "0" "S2's cases (tests/test_queue_ledger.py)"
cat "$T/ledger.out"
qreset
echo "park-wakes-redo S2, one table for every park: each producer's own park read by holdcode's describe"
python3 "$(dirname "$0")/test_park_rows.py" "$QB" "$T" > "$T/rows.out" 2>&1
check "$?" "0" "S2's cases (tests/test_park_rows.py)"
cat "$T/rows.out"
qreset
echo "park-wakes-redo S3 to S5, every park listed by hand (lift --cleared), the ledger's conditional operation and the pass"
python3 "$(dirname "$0")/test_redrive.py" "$QB" "$T" > "$T/redrive.out" 2>&1
check "$?" "0" "S3's to S5's cases (tests/test_redrive.py)"
cat "$T/redrive.out"
lane_out ) > "$T/lane2.out" 2>&1 & lane_on 2
lane_copy 3; ( lane_in 3
echo "queue-no-eat S5, the reservation and the returning host: R7-R10, fixture races, reserve-ttl, uncertain, shadow, salvage"
python3 "$(dirname "$0")/test_queue_s5.py" "$QB" "$T" > "$T/s5.out" 2>&1
check "$?" "0" "S5's cases (tests/test_queue_s5.py)"
cat "$T/s5.out"
qreset
echo "queue-no-eat S6, the audit: audit --no-eat's rules, the sweep's hourly verdict and card, the transfer's proof"
python3 "$(dirname "$0")/test_queue_audit.py" "$QB" "$T" > "$T/audit.out" 2>&1
check "$?" "0" "S6's cases (tests/test_queue_audit.py)"
cat "$T/audit.out"
qreset
echo "issue-loop S38, the judge ref's store: one leased question and its answer (lib/judge_store.py)"
python3 "$(dirname "$0")/test_judge_store.py" "$QB" "$T" > "$T/judge.out" 2>&1
check "$?" "0" "S38's cases (tests/test_judge_store.py)"
cat "$T/judge.out"
qreset
echo "evolve-any-node-build S2, the cycle store: one entry a pass and week, its claims, its end, its three homes (lib/cycles.py)"
python3 "$(dirname "$0")/test_cycles.py" "$QB" "$T" > "$T/cycles.out" 2>&1
check "$?" "0" "S2's cases (tests/test_cycles.py)"
cat "$T/cycles.out"
qreset
echo "queue-no-eat S7, blame and bounds: sim.py's 19 scenarios + 20th arm-eater, breakers, canary, trial, poison, fleet-code, limits, health"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
python3 "$(dirname "$0")/test_queue_blame.py" "$QB" "$T" > "$T/blame.out" 2>&1
check "$?" "0" "S7's cases (tests/test_queue_blame.py)"
cat "$T/blame.out"
qreset
echo "queue-root-cause S29, a verdict's publication: the receipt on the queue ref, the key's lock, the fleet's read-back"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"   # a queue home: S7's cases took it away
python3 "$(dirname "$0")/test_tug_publish.py" "$QB" "$T" > "$T/tug.out" 2>&1
check "$?" "0" "S29's cases (tests/test_tug_publish.py)"
cat "$T/tug.out"
# work-sizing S2: the hosts copy lacks a work key and a hosts row lands in every try's window; only the first push pairs
cat > "$T/tugrace.py" <<'PY'
import json, subprocess, sys
from pathlib import Path
from unittest.mock import patch
qb, box = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, str(Path(qb).resolve().parents[2] / "regatta/hooks"))
import common
q = common.load_source("dq_tugrace", qb)
url, h, now = str(box / "queue.git"), "%024x" % 1, q.now()
subprocess.run(["git", "init", "-q", "--bare", url], check=True)
work = dict(version=1, original_id=h, bundle_id=h, kind="task", members=["task:" + h], first_put_at=10,
            planned=dict(code=5, tests=5, source="handoff", doc_lines=None), shared_work="single task")
entry = dict(id="a", branch="claude/laptop/2026-12-24-a", repo=str(box / "shop"), state="queued", put_at=now, work=work)
entry["from"] = "laptop"
real, raced = q.Hosts.work_commit, []


def race(hs, base, rows):
    made = real(hs, base, rows)
    other = q.Hosts(url)
    tip = other.fetch()
    raced.append(other.push(other.register_commit(tip, {}), tip)[0])
    return made


with patch.object(q.Hosts, "work_commit", race), patch.object(q.time, "sleep"):
    fleet = q.Fleet(url)
    fleet.do([dict(op="put", key="shop--a", entry=entry)], "put")
    raced.clear()
    doc = q.tug_change(fleet, lambda d: q.tugpublish().lock(d, "wharf-runs/tug-s1", "p1", "laptop", now), "tug")
kept = "shop--a" in fleet.read(fleet.fetch()) and q.tug_doc(fleet) == doc and len(fleet.work_history) == 1
print(json.dumps([raced, kept]))
PY
mkdir -p "$T/tugrace"
check "$(python3 "$T/tugrace.py" "$QB" "$T/tugrace" 2>&1 | tail -1)" '[["ok"], true]' "a hosts row in every window never holds the tug's receipts: the work copy rides on the first try alone"
echo "ship-priority S1, ships.json rides on every write of a store: a put, a claim, a sweep, a tug change, a retirement"
python3 "$(dirname "$0")/test_ships_file.py" "$QB" "$T" > "$T/ships-file.out" 2>&1
check "$?" "0" "ship-priority S1's cases (tests/test_ships_file.py)"
cat "$T/ships-file.out"
echo "idea-start S6, the rules of an idea's admission receipt, and ungranted puts refused"
python3 "$(dirname "$0")/test_idea_receipts.py" "$QB" "$T" > "$T/idea-receipts.out" 2>&1
check "$?" "0" "idea-start S6's cases (tests/test_idea_receipts.py)"
cat "$T/idea-receipts.out"
echo "idea-start S33, one admitted job per attempt: tests/test_idea_admission.py"
python3 "$(dirname "$0")/test_idea_admission.py" "$QB" "$T" || exit 1
echo "queue-root-cause S2, the dry tug's two reads: a scope's pass lease with its entries, and its own store's moves log"
python3 "$(dirname "$0")/test_tug_pass.py" "$QB" "$T" > "$T/tug-pass.out" 2>&1
check "$?" "0" "S2's cases (tests/test_tug_pass.py)"
cat "$T/tug-pass.out"
echo "queue-root-cause S44, the acting tug's fence: a landing's move and its receipt in one revision, or nothing"
python3 "$(dirname "$0")/test_tug_land.py" "$QB" "$T" > "$T/tug-land.out" 2>&1
check "$?" "0" "S44's cases (tests/test_tug_land.py)"
cat "$T/tug-land.out"
echo "queue-root-cause S45, one mover per PR: Pass lease, sweep cond race, S5 put preservation, and incumbent CAS exclusion"
python3 "$(dirname "$0")/test_tug_claim.py" "$QB" "$T" > "$T/tug-claim.out" 2>&1
check "$?" "0" "S45's cases (tests/test_tug_claim.py)"
cat "$T/tug-claim.out"
echo "queue-root-cause S46 to S48, prove the merge: Hub protection, not_ours, checks, merge proof, unarmed green and card retry; a canary's ten places; a finish's hand-over"
python3 "$(dirname "$0")/test_tug_prove.py" "$QB" "$T" > "$T/tug-prove.out" 2>&1
check "$?" "0" "S46's to S48's cases (tests/test_tug_prove.py)"
cat "$T/tug-prove.out"
lane_out ) > "$T/lane3.out" 2>&1 & lane_on 3
lanes_end
qreset; rm -f "$(cfg_own wharf-runs/queue-repo)"

echo "the real-launcher guard (launchd-home-guard): the job install and the sweep and poll refuse a temp HOME's plist"
# A recording `launchctl` first on PATH stands in for the real one: the bare word is judged real (jobguard.py), so each
# road refuses before it runs a bootstrap, and nothing ever reaches launchd. A path to a stub is the suite's other road.
RH=$(python3 -c 'import os, pwd; print(pwd.getpwuid(os.getuid()).pw_dir)')
mkdir -p "$T/reallc"
printf '#!/bin/sh\necho "$*" >> "%s"\nexit 0\n' "$T/reallc.calls" > "$T/reallc/launchctl"; chmod +x "$T/reallc/launchctl"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"   # a queue home: the cases before took it away
qreset; : > "$T/reallc.calls"
PATH="$T/reallc:$PATH" python3 "$QB" jobs --cap 3 --launchctl launchctl --prefix org.example.claude --jobbin "$B/dispatch" > "$T/out" 2>&1
check "$?" 0 "jobs with the real launchctl and a temp HOME: exit 0"
has "$T/out" "refused: launchctl bootstrap of $LA/org.example.claude.queue-sweep.plist — not under $RH/Library/LaunchAgents" "  the sweep's ensure refused, one line naming the plist and the real home"
check "$(grep -c bootstrap "$T/reallc.calls")" 0 "  …no bootstrap run"
check "$(wc -c < "$T/reallc.calls" | tr -d ' ')" 0 "  …nor a bootout (the guard comes first: the real word's bootout would end this host's own job)"
hasnt "$T/out" "did not load" "  …never said as a failed bootstrap"
check "$([ -e "$LA/org.example.claude.queue-sweep.plist" ] && echo written || echo none)" none "  …and no plist written"
has "$QL" '"event": "job-refused"' "  …logged as job-refused"
qreset; python3 "$QB" jobs "${QC[@]}" > /dev/null 2>&1
has "$T/calls" "bootstrap gui/$(id -u) $LA/org.example.claude.queue-sweep.plist" "  a stub launchctl: the same sweep loads (the guard does not apply)"
cat > "$T/startjob.py" <<'PY'
import argparse, importlib.machinery, importlib.util, os, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); sys.modules[ld.name] = q; ld.exec_module(q)
ctx = argparse.Namespace(cap=3, launchctl=sys.argv[2], prefix="org.example.claude", jobbin=sys.argv[3], rch="")
e = {"repo": sys.argv[4], "branch": "claude/laptop/2026-11-14-guard", "args": [], "env": {}}
store = argparse.Namespace(name="fleet")
label = "org.example.claude.dispatch.repo.guard.q20261114120000"
try:
    print("started", q.start_job(ctx, store, "repo--guard", e, label)[0])
except q.Refused as x:
    print("refused-exc", x.code, str(x).split(" — ")[0])
print("plist", any(x.exists() for x in q.run_plists(label)))
PY
: > "$T/reallc.calls"
PATH="$T/reallc:$PATH" python3 "$T/startjob.py" "$QB" launchctl "$B/dispatch" "$T/repo" > "$T/out" 2> "$T/err"
check "$(tr '\n' '|' < "$T/out")" "refused-exc 1 refused: launchctl bootstrap of $JD/org.example.claude.dispatch.repo.guard.q20261114120000.plist|plist False|" \
  "a claim's job install with the real launchctl: refused (the start-failed road), no plist written"
has "$T/err" "not under $RH/Library/LaunchAgents" "  …its one line naming the real home"
check "$(wc -c < "$T/reallc.calls" | tr -d ' ')" 0 "  …and launchctl never run"
: > "$T/calls"; python3 "$T/startjob.py" "$QB" "$T/launchctl" "$B/dispatch" "$T/repo" > "$T/out" 2>&1
check "$(sed -n 1p "$T/out")" "started org.example.claude.dispatch.repo.guard.q20261114120000" "  a stub launchctl: the job starts"
has "$T/calls" "bootstrap gui/$(id -u) $JD/org.example.claude.dispatch.repo.guard.q20261114120000.plist" "  …through the stub"
rm_own "$JD/org.example.claude.dispatch.repo.guard.q20261114120000.plist"

echo "the sweep drops a job of ours that launchd loaded from a temp folder (launchd-home-guard)"
# A stub launchctl answering `print <domain>` with a services list and `print <domain>/<label>` with each job's path;
# only the jobs under this host's prefixes (current and previous) whose plist sits in a temp folder are booted out.
cat > "$T/leaklc" <<EOF2
#!/bin/sh
echo "\$*" >> "$T/leak.calls"
case "\$1 \$2" in "bootout "*.refuses) echo "Boot-out failed: 5: Input/output error" >&2; exit 5;; esac
[ "\$1" = print ] || exit 0
case "\$2" in
  */*/*) l="\${2##*/}"; p=\$(sed -n "s|^\$l ||p" "$T/leak.paths"); [ -n "\$p" ] || exit 113
         printf '%s = {\n\tactive count = 0\n\tpath = %s\n\tstate = not running\n}\n' "\$2" "\$p" ;;
  *) printf '%s = {\n\ttype = login\n\tservices = {\n' "\$2"
     sed 's/ .*//; s/^/\t\t       0      -     /' "$T/leak.paths"
     printf '\t}\n\tother = {\n\t\tnot.a.service\n\t}\n}\n' ;;
esac
EOF2
chmod +x "$T/leaklc"
cat > "$T/leak.paths" <<EOF2
org.example.claude.queue-poll /var/folders/ab/T/tmp.leak1/hl/LaunchAgents/org.example.claude.queue-poll.plist
org.example.claude.queue-sweep $RH/Library/LaunchAgents/org.example.claude.queue-sweep.plist
org.old.jobs.queue-poll /private/tmp/tmp.leak2/hl/LaunchAgents/org.old.jobs.queue-poll.plist
org.example.claudex.queue-poll /tmp/tmp.leak3/org.example.claudex.queue-poll.plist
com.example.other /tmp/tmp.leak4/com.example.other.plist
org.example.claude.dispatch.repo.x.refuses /tmp/tmp.leak5/org.example.claude.dispatch.repo.x.refuses.plist
org.example.claude.builder-probe /tmp/tmp.leak7/org.example.claude.builder-probe.plist
EOF2
qreset; : > "$T/leak.calls"
python3 "$QB" sweep --cap 0 --launchctl "$T/leaklc" --prefix org.example.claude --prefix-previous org.old.jobs --jobbin "$B/dispatch" > "$T/out" 2>&1
U=$(id -u)
has "$T/leak.calls" "bootout gui/$U/org.example.claude.queue-poll" "a sweep pass boots out our poll loaded from a temp folder"
has "$T/leak.calls" "bootout gui/$U/org.old.jobs.queue-poll" "  …and the previous prefix's"
hasnt "$T/leak.calls" "bootout gui/$U/org.example.claude.queue-sweep" "  …never a job loaded from the real LaunchAgents"
hasnt "$T/leak.calls" "bootout gui/$U/org.example.claudex.queue-poll" "  …nor a label that only starts with the prefix's letters"
hasnt "$T/leak.calls" "bootout gui/$U/com.example.other" "  …nor another prefix's job"
has "$T/out" "org.example.claude.queue-poll booted out — loaded from /var/folders/ab/T/tmp.leak1/hl/LaunchAgents/org.example.claude.queue-poll.plist" "  …said in the pass's log"
check "$(python3 -c 'import json, sys; print(sorted((d["label"], d["path"].split("/")[-1]) for d in map(json.loads, open(sys.argv[1])) if d.get("event") == "job-leak-dropped"))' "$QL")" \
  "[('org.example.claude.queue-poll', 'org.example.claude.queue-poll.plist'), ('org.old.jobs.queue-poll', 'org.old.jobs.queue-poll.plist')]" "  …a job-leak-dropped event each in queue.jsonl, label and path"
hasnt "$T/leak.calls" "bootout gui/$U/not.a.service" "  …only the services block is read"
has "$T/leak.calls" "bootout gui/$U/org.example.claude.dispatch.repo.x.refuses" "a leak whose bootout fails: tried"
check "$(python3 -c 'import json, sys; print([d["label"] for d in map(json.loads, open(sys.argv[1])) if d.get("event") == "job-leak-failed"])' "$QL")" \
  "['org.example.claude.dispatch.repo.x.refuses']" "  …a job-leak-failed event, never job-leak-dropped (checked above: only the two)"
hasnt "$T/leak.calls" "bootout gui/$U/org.example.claude.builder-probe" "  …never builder-host's probe, whose plist is in \$TMPDIR by design"
has "$T/out" "org.example.claude.dispatch.repo.x.refuses, loaded from /tmp/tmp.leak5/org.example.claude.dispatch.repo.x.refuses.plist (a temp folder), not booted out: bootout exit 5" "  …said so"
echo "a leaked sweep label goes last, its intent said before the bootout and its outcome once (launchd-home-guard's review)"
cat > "$T/leak.paths" <<EOF2
org.old.jobs.queue-sweep /tmp/tmp.leak8/org.old.jobs.queue-sweep.plist
org.example.claude.queue-poll /tmp/tmp.leak9/org.example.claude.queue-poll.plist
EOF2
qreset; : > "$T/leak.calls"
XPC_SERVICE_NAME=0 python3 "$QB" sweep --cap 0 --launchctl "$T/leaklc" --prefix org.example.claude --prefix-previous org.old.jobs --jobbin "$B/dispatch" > "$T/out" 2>&1
check "$(grep '^bootout' "$T/leak.calls" | sed 's|.*/||' | tr '\n' ' ')" "org.example.claude.queue-poll org.old.jobs.queue-sweep " "  the sweep label's bootout comes last, whatever XPC_SERVICE_NAME reads"
has "$T/out" "org.old.jobs.queue-sweep booting out — loaded from /tmp/tmp.leak8/org.old.jobs.queue-sweep.plist" "  …its intent said first"
check "$(python3 -c 'import json, sys; print([(d["event"], d["label"]) for d in map(json.loads, open(sys.argv[1])) if d.get("event", "").startswith("job-leak") and "sweep" in d.get("label", "")])' "$QL")" \
  "[('job-leak-dropping', 'org.old.jobs.queue-sweep'), ('job-leak-dropped', 'org.old.jobs.queue-sweep')]" "  …one intent and, as this process lived, one outcome: never two drops"
echo "the code's default prefix is walked too, whatever this host's own (launchd-home-guard's review: the 2026-11-14 label)"
printf 'org.regatta.claude.queue-poll /tmp/tmp.leak10/org.regatta.claude.queue-poll.plist\n' > "$T/leak.paths"
qreset; : > "$T/leak.calls"
python3 "$QB" sweep --cap 0 --launchctl "$T/leaklc" --prefix org.example.claude --prefix-previous org.old.jobs --jobbin "$B/dispatch" > "$T/out" 2>&1
has "$T/leak.calls" "bootout gui/$U/org.regatta.claude.queue-poll" "  a default-prefix poll loaded from a temp folder is booted out by a host on another prefix"
echo "the next jobs reloads a sweep launchd holds from another path (launchd-home-guard: a leak under the sweep's label)"
qreset; printf 'org.example.claude.queue-sweep /var/folders/ab/T/tmp.leak6/hl/LaunchAgents/org.example.claude.queue-sweep.plist\n' > "$T/leak.paths"
JL=(jobs --cap 3 --launchctl "$T/leaklc" --prefix org.example.claude --jobbin "$B/dispatch")
python3 "$QB" "${JL[@]}" > /dev/null 2>&1; : > "$T/leak.calls"
python3 "$QB" "${JL[@]}" > "$T/out" 2>&1
has "$T/leak.calls" "bootstrap gui/$U $LA/org.example.claude.queue-sweep.plist" "its plist unchanged, but launchd's job came from a temp folder: loaded again from the real one"
printf 'org.example.claude.queue-sweep %s\n' "$LA/org.example.claude.queue-sweep.plist" > "$T/leak.paths"; : > "$T/leak.calls"
python3 "$QB" "${JL[@]}" > "$T/out" 2>&1
hasnt "$T/leak.calls" "bootstrap" "  …one launchd holds from its own plist is left as it is"
qreset; rm -f "$(cfg_own wharf-runs/queue-repo)"
echo "== primary checkout upkeep: one detached health pass on every scheduled sweep"
check "$(python3 "$B/../tests/primary_ff_test.py" "$QB" "$T")" ok "scheduled sweeps start health; sessions and disabled fixtures do not"
fi   # part 2

[ "$fails" = 0 ] && echo "all ok" || { echo "$fails FAILED"; exit 1; }
