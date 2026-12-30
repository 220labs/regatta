#!/usr/bin/env bash
# The answer store and the resume put (ask-resume-road S2, docs/ask-resume-road-2026-11-06.md): a skipper's answer to a
# run that ended on its RELAYED line waits in `refs/regatta/answers` on the queue's home, one file per branch
# (`dispatch-queue answers add|get|drop|took`, the sweep's store pass), and the branch's entry is resumed from the queue's
# own copy of it (`enqueue --resume`: a relayed or live entry copied, a queued build kept, the absent case rebuilt from
# this host's record), its attributes the asker's, never a line's. Run by test_queue.sh. Scratch HOME, a bare repo as the
# queue's home and as each origin, a stand-in launchctl; every name is synthetic.
#   bash modules/wharf-runs/tests/test_resume_queue.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
unset WEEKLY_RUN REGATTA_UNATTENDED CLAUDE_UNATTENDED AUTOFINISH_CALLER_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CLAUDE_CODE_SESSION_ID CLAUDE_CONFIG_DIR XPC_SERVICE_NAME
unset $(compgen -v | grep '^DISPATCH_')
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
T=$(cd "$T" && pwd -P)
. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; fixture_config "$T/config"
export PYTHONUSERBASE="${PYTHONUSERBASE:-$(python3 -m site --user-base)}"
export HOME="$T/hm"; HL="$T/hm/Library"; mkdir -p "$HL/LaunchAgents"
export ACCOUNTS_FILE="$T/no-accounts.json"
fixture_gitconfig "$T/gitconfig"
printf '#!/bin/sh\necho "$*" >> "%s/calls"\nexit 0\n' "$T" > "$T/launchctl"; chmod +x "$T/launchctl"
printf '%s\n' '#!/bin/sh' '[ "$1 $2" = "--user is-system-running" ] && [ "$#" = 2 ] || exit 1' 'echo running' > "$T/systemctl"
chmod +x "$T/systemctl"; export SYSTEMD_LAUNCHCTL_SYSTEMCTL="$T/systemctl"
export DISPATCH_LAUNCHCTL="$T/launchctl" DISPATCH_DEFAULT_ON= DISPATCH_HOST=laptop DISPATCH_QUEUE_PUT_PAUSE=0
git init -q --bare "$T/queue.git"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
export CLAUDE_REPOS_JSON="$T/repos.json"
echo '{"repos": {}}' > "$T/repos.json"
# laptop is here; buildbox a peer with macos and codex: every need a case's entry names is met somewhere, bar the ones a
# refusal case asks of laptop alone
printf 'laptop: feat-a\nbuildbox: feat-a, macos, codex\n' > "$(cfg_own wharf-runs/features)"
# every repo has a bare origin: the sweep reads a gone branch there, and a guarded put's worktree holds a pending row
mkrepo() {   # NAME: $T/NAME with origin $T/NAME.git, main pushed
  git init -q --bare "$T/$1.git"
  git init -q -b main "$T/$1"; (cd "$T/$1" && echo x > f && git add f && git commit -qm init && git remote add origin "$T/$1.git" && git push -q origin main)
}
mkrepo tide; mkrepo vault; mkrepo crew
# helm's mode verb (a branch set to ask since its relay) and the queue's own module, by their checkout paths
export QB="$B/dispatch-queue" HM="$B/../../helm/libexec/helm" T
QREPO_CFG="$(cfg_own wharf-runs/queue-repo)"; export QREPO_CFG   # the "home away" case rewrites it, inside $T alone
export QC="--cap 3 --launchctl $T/launchctl --prefix org.example.claude --jobbin $B/dispatch"
cat > "$T/rs.py" <<'PY'
# The cases, in one process each group (a group re-reads the module): each prints `  ok   <label>` or
# `  FAIL <label>: …`; the shell counts the FAIL lines. Verbs run as the real tool runs, in a child.
import copy, importlib.machinery, json, os, shlex, subprocess, sys, time
q = importlib.machinery.SourceFileLoader("dq", os.environ["QB"]).load_module()
T, QB = os.environ["T"], os.environ["QB"]
QC = shlex.split(os.environ["QC"])
QGIT = ["git", "--git-dir=%s/queue.git" % T]
R = str(q.Path(T, "tide").resolve())
BR = "claude/laptop/2026-11-23-rs"
fails = [0]


def check(got, want, label):
    if got == want:
        print("  ok   %s" % label)
    else:
        print("  FAIL %s: expected [%s] got [%s]" % (label, want, got))
        fails[0] += 1


def run(*args, env=None, cwd=None):
    e = dict(os.environ)
    e.update(env or {})
    p = subprocess.run([sys.executable, QB] + list(args) + QC, capture_output=True, text=True, env=e, cwd=cwd)
    return p.returncode, p.stdout, p.stderr


def row(item="D1", text="A — yes", rel="docs/x.md"):
    return {"rel": rel, "item": item, "line": "Relayed from sk-1 (skipper, 2026-11-23): %s" % text, "from": "sk-1"}


def add(rows, branch=BR, repo=R, env=None, cwd=None):
    return run("answers", "add", "--repo", repo, "--branch", branch, "--answer", json.dumps(rows), env=env, cwd=cwd)


def rows_of(branch=BR, repo=R, env=None):
    rc, out, err = run("answers", "get", "--repo", repo, "--branch", branch, "--json", env=env)
    return rc, (json.loads(out) if rc == 0 else None)


def ref(name):
    p = subprocess.run(QGIT + ["rev-parse", "-q", "--verify", name], capture_output=True, text=True)
    return p.stdout.strip()


def store_tree():
    p = subprocess.run(QGIT + ["ls-tree", "-r", "--name-only", q.ANSWERS_REF], capture_output=True, text=True)
    return p.stdout.split()


def reset():
    for r in (q.REF, q.ANSWERS_REF):
        subprocess.run(QGIT + ["update-ref", "-d", r], capture_output=True)
    subprocess.run(["rm", "-rf", "%s/hm/Library/Caches/run-seed/queue" % T, "%s/hm/Library/Logs/claude-weekly" % T,
                    "%s/hm/Library/Logs/claude-weekly/plans" % T])
    with open(os.environ["CLAUDE_REPOS_JSON"], "w") as f:
        f.write('{"repos": {}}\n')
    q._DOWN.clear()
    q._FRESH.clear()


def plant(name, text):
    """The store's file NAME written as TEXT, by git alone (a torn file no verb would write)."""
    blob = subprocess.run(QGIT + ["hash-object", "-w", "--stdin"], input=text, capture_output=True, text=True).stdout.strip()
    base = ref(q.ANSWERS_REF)
    have = {}
    if base:
        for ln in subprocess.run(QGIT + ["ls-tree", base, "answers/"], capture_output=True, text=True).stdout.splitlines():
            meta, path = ln.split("\t")
            have[path.split("/", 1)[1]] = meta
    have[name + ".json"] = "100644 blob %s" % blob
    sub = subprocess.run(QGIT + ["mktree"], input="".join("%s\t%s\n" % (m, n) for n, m in sorted(have.items())),
                         capture_output=True, text=True).stdout.strip()
    root = subprocess.run(QGIT + ["mktree"], input="040000 tree %s\tanswers\n" % sub, capture_output=True, text=True).stdout.strip()
    c = subprocess.run(QGIT + ["commit-tree", root, "-m", "plant"], capture_output=True, text=True).stdout.strip()
    subprocess.run(QGIT + ["update-ref", q.ANSWERS_REF, c], check=True)
    return blob


def entry(state="relayed", **kw):
    repo = R
    e = {"id": "rel-1", "key": q.key_of(repo, BR), "repo": q.repo_word(repo), "branch": BR, "topic": q.topic_of(BR),
         "state": state, "priority": "normal", "queued_at": 1, "event_at": 1, "put_at": 1,
         "running_on": None, "ran_on": "laptop", "relayed_at": q.now(), "session": "", "by": "s-asker", "from": "laptop",
         "prefer": "laptop", "host": "", "pin_kind": "", "confined": False, "account": "", "attempts": 0,
         "args": ["--model", "claude-opus-5-5", "--effort", "high", "--needs", "feat-a", "--note", "build S1"],
         "env": {"DISPATCH_MODE": "default", "DISPATCH_SKIPPER": "sk-1", "DISPATCH_SHIP": "ship-1"}, "needs": ["feat-a"],
         "mode": "default"}
    if state != "relayed":
        e.pop("relayed_at")
        e.pop("ran_on")
    e.update(kw)
    return e


def put(e, store=None):
    s = store or q.Fleet(q.home())
    return s.do([{"op": "put", "key": e["key"], "entry": e}], "a case's put")[0]


def cur(store=None, key=None):
    s = store or q.Fleet(q.home())
    q._FRESH.clear()
    return s.entries().get(key or q.key_of(R, BR))


def resume(*flags, env=None, cwd=None, branch=BR, repo=R):
    return run("enqueue", "--resume", "--repo", repo, "--branch", branch, *flags, env=env, cwd=cwd)


def carriers(e):
    a = e.get("args") or []
    return "%s/%s/%s/%s" % (e.get("mode"), (e.get("env") or {}).get("DISPATCH_MODE"), (q.flag_values(a, "--mode") or ["-"])[0],
                            "yolo" if "--yolo" in a else "-")


def record(**kw):
    d = "%s/hm/Library/Logs/claude-weekly/run-seed-runs" % T
    os.makedirs(d, exist_ok=True)
    r = {"session": "s-rec", "branch": BR, "repo": R, "topic": "rs", "started": q.now() - 600, "ended": q.now() - 60,
         "brief": "docs/handoff/2026-11-23-rs.md", "prio": "normal"}
    r.update(kw)
    with open("%s/%s.json" % (d, r["session"]), "w") as f:
        json.dump(r, f)


def worktree_row():
    """A worktree of BR here holding one pending row: what the guarded road's put judges (held_here)."""
    wt = "%s/wt-rs" % T
    if not os.path.isdir(wt):
        subprocess.run(["git", "-C", R, "branch", "-q", BR, "main"], capture_output=True)
        subprocess.run(["git", "-C", R, "push", "-q", "origin", BR], capture_output=True)
        subprocess.run(["git", "-C", R, "worktree", "add", "-q", wt, BR], capture_output=True, check=True)
    gd = subprocess.run(["git", "-C", wt, "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()
    os.makedirs(gd + "/claude", exist_ok=True)
    with open(gd + "/claude/pending-answers.jsonl", "w") as f:
        f.write(json.dumps(dict(row(), t=1)) + "\n")
    return wt


def mode_branch(m):
    env = {k: v for k, v in os.environ.items() if k != "DISPATCH_REPO"}
    p = subprocess.run([os.environ["HM"], "mode", "--branch", BR, "--repo", R, m], capture_output=True, text=True, env=env)
    if p.returncode:
        print("  FAIL helm mode --branch %s: %s" % (m, (p.stderr or p.stdout).strip()[-200:]))


reset()
PY
fails=0
grp() {   # GROUP TITLE: one group's cases, its FAIL lines counted
  echo "$2"
  python3 "$T/rs.py.$1" > "$T/grp.out" 2>&1; rc=$?
  cat "$T/grp.out"
  [ "$rc" = 0 ] || { echo "  FAIL the group $1 exited $rc"; fails=$((fails+1)); }
  fails=$((fails + $(grep -c '^  FAIL' "$T/grp.out")))
}
part() {   # GROUP: rs.py's head, then the group's body from stdin
  { cat "$T/rs.py"; cat; printf '\nsys.exit(0)\n'; } > "$T/rs.py.$1"
}

part store <<'PY'
rc, out, err = add([row()])
check((rc, json.loads(out)["result"] if rc == 0 else err), (0, "added"), "answers add: a row stored, exit 0")
rc, out, err = add([row()])
check((rc, json.loads(out)["result"] if rc == 0 else err), (0, "kept"), "the same row twice: kept, one row")
rc, got = rows_of()
check((rc, [r["item"] for r in got]), (0, ["D1"]), "answers get --json: the rows, exit 0")
check(sorted(got[0]), ["from", "item", "k", "line", "rel", "t"], "  a row is {t, rel, item, line, from, k}, no unattended stamp for an attended caller")
check(got[0]["k"], q.row_key("docs/x.md", "D1", row()["line"]), "  k: 16 hex of the sha256 of rel, item and line")
rc, out, err = add([row("D2", "B")], env={"REGATTA_UNATTENDED": "1"})
check(rc, 0, "an unattended caller's add: exit 0")
check([r.get("unattended") for r in rows_of()[1]], [None, True], "  …its row stored stamped unattended, the attended one not (48)")
BT = "claude/laptop/2026-11-26-own-t"   # a branch of its own: the later cases count this branch's rows
rc, out, err = add([dict(row("D5", "C"), t=1000)], branch=BT)
check((rc, [r["t"] for r in rows_of(BT)[1] if r["item"] == "D5"]), (0, [1000]),
      "a caller's own t, no later than now, is kept (helm's outbox retry: when the answer was given)")
rc, out, err = add([dict(row("D6", "E"), t=4102444800)], branch=BT)
got = [r["t"] for r in rows_of(BT)[1] if r["item"] == "D6"]
check((rc, len(got) == 1 and got[0] < 4102444800), (0, True), "  …a t later than now is stamped now")
rc, out, err = add([dict(row("D7", "F"), t="soon")], branch=BT)
got = [r["t"] for r in rows_of(BT)[1] if r["item"] == "D7"]
check((rc, len(got) == 1 and isinstance(got[0], int) and got[0] > 1000), (0, True), "  …and a t that is no number is stamped now")
# two hosts, two branches, each from its own clone
B2 = "claude/buildbox/2026-11-23-other"
rc, out, err = add([row("D4")], branch=B2, env={"HOME": T + "/h2", "DISPATCH_HOST": "buildbox"})
check(rc, 0, "a second host's add of another branch, from its own clone: exit 0")
check(([r["item"] for r in rows_of()[1]], [r["item"] for r in rows_of(B2, env={"HOME": T + "/h2"})[1]]), (["D1", "D2"], ["D4"]),
      "  both files kept: each host reads both branches' rows")
# a twin: two repos of one folder name share the queue's key, never the store's
check((q.key_of("/a/x/tide", BR) == q.key_of("/b/y/tide", BR), q.akey_word("x/tide", BR) != q.akey_word("y/tide", BR)), (True, True),
      "a twin repo: the queue's key shared, the store's file another (akey hashes the repo word and the branch)")
check(q.akey(R, BR).startswith(q.key_of(R, BR) + "--") and len(q.akey(R, BR)) == len(q.key_of(R, BR)) + 14, True,
      "  akey is the queue's key, --, and 12 hex")
# a torn sibling file stops no add or read of another branch, and is never written over
blob = plant(q.akey(R, B2), "not json {")
rc, _ = rows_of(B2)
check(rc, 4, "a torn file: get exits 4")
rc, out, err = add([row("D9")], branch=B2)
check(rc, 4, "  an add to it: exit 4, refused for now…")
check(subprocess.run(QGIT + ["rev-parse", "%s:answers/%s.json" % (q.ANSWERS_REF, q.akey(R, B2))], capture_output=True, text=True).stdout.strip(),
      blob, "  …the file as it was, never written over")
rc, out, err = add([row("D3", "C")])
check((rc, [r["item"] for r in rows_of()[1]]), (0, ["D1", "D2", "D3"]), "  an add of another branch beside it lands, and reads")
B3 = "claude/laptop/2026-11-23-named"
plant(q.akey(R, B3), json.dumps({"repo": q.repo_word(R), "branch": "claude/laptop/2026-11-23-elsewhere", "rows": []}))
check(rows_of(B3)[0], 4, "a file that parses and names another branch reads torn: exit 4")
plant(q.akey(R, B3), json.dumps({"repo": q.repo_word(R), "branch": B3, "rows": [{"rel": "docs/x.md", "item": "D1"}]}))
check(rows_of(B3)[0], 4, "  a file whose rows are not each {rel, item, line, k}: torn too")
# refusals for good, nothing written
tip = ref(q.ANSWERS_REF)
for label, rows in (("an item that is no D<n>", [dict(row(), item="X1")]), ("a line that is no answer line", [dict(row(), line="yes")]),
                    ("a doc outside the repo", [dict(row(), rel="../x.md")]), ("an absolute doc", [dict(row(), rel="/x.md")]),
                    ("a line past 3800 characters", [dict(row(), line=row()["line"] + "x" * 3800)]), ("no list", {"rel": "x"})):
    rc, out, err = add(rows)
    check((rc, ref(q.ANSWERS_REF) == tip), (7, True), "a bad row (%s): exit 7, nothing written" % label)
rc, out, err = run("answers", "add", "--repo", R, "--branch", "main", "--answer", json.dumps([row()]))
check(rc, 7, "a branch that is no claude/*: exit 7")
B4 = "claude/laptop/2026-11-23-full"
rc, out, err = add([row("D%d" % i) for i in range(1, 25)], branch=B4)
check(rc, 0, "24 waiting rows: stored")
tip = ref(q.ANSWERS_REF)
rc, out, err = add([row("D25")], branch=B4)
check((rc, ref(q.ANSWERS_REF) == tip, "24 waiting" in err), (7, True, True), "the 25th waiting row: exit 7, nothing written, said")
# the fences, on one registry read: guarded, confidential behind an umbrella scope, a caller inside a scope
V = str(q.Path(T, "vault").resolve())
regs = (("a guarded repo", {"repos": {R: {}}, "guarded": ["tide"]}, None),
        ("a confidential repo behind an umbrella scope listed first",
         {"repos": {R: {}}, "scopes": {"all": {"repos": ["*"]}, "sec": {"confidential": True, "repos": [R]}}}, None),
        ("a caller inside a confidential scope, for an open repo", {"repos": {R: {}, V: {}}, "scopes": {"sec": {"confidential": True, "repos": [V]}}}, V))
for label, reg, cwd in regs:
    with open(os.environ["CLAUDE_REPOS_JSON"], "w") as f:
        json.dump(reg, f)
    tip = ref(q.ANSWERS_REF)
    rc, out, err = run("answers", "add", "--repo", R, "--branch", BR, "--answer", json.dumps([row("D7")]), *(["--cwd", cwd] if cwd else []))
    check((rc, ref(q.ANSWERS_REF) == tip), (7, True), "%s: exit 7, nothing written" % label)
with open(os.environ["CLAUDE_REPOS_JSON"], "w") as f:
    f.write("{")
rc, out, err = add([row("D7")])
check((rc, "refused for now" in err), (4, True), "a torn registry: exit 4, refused for now")
with open(os.environ["CLAUDE_REPOS_JSON"], "w") as f:
    f.write('{"repos": {}}\n')
cfg = os.environ["QREPO_CFG"]
good = open(cfg).read()
with open(cfg, "w") as f:
    f.write(T + "/no-such-home.git\n")
rc, out, err = add([row("D7")])
ob = q.outbox_files()
with open(cfg, "w") as f:
    f.write(good)
check((rc, ob), (4, []), "a home away: exit 4, and nothing in the queue's outbox (the store has none)")
# drop and took: a file goes with its last row; the ref still reads, fsck is clean, and the next add lands
reset()
add([row(), row("D2")])
ks = [r["k"] for r in rows_of()[1]]
rc, out, err = run("answers", "took", "--repo", R, "--branch", BR, "--entry", "e-1", "--key", ks[0])
check((rc, [(r.get("taken") or {}).get("entry") for r in rows_of()[1]]), (0, ["e-1", None]), "answers took: the row marked taken by its entry")
check(sorted(rows_of()[1][0]["taken"]), ["at", "entry", "host"], "  taken is {entry, host, at}")
rc, out, err = run("answers", "drop", "--repo", R, "--branch", BR, "--key", ks[0], "--key", ks[1])
check((rc, rows_of(), store_tree()), (0, (0, []), []), "the last rows dropped: the file goes, get reads none (exit 0)")
check((bool(ref(q.ANSWERS_REF)), subprocess.run(QGIT + ["fsck", "--no-dangling"], capture_output=True).returncode), (True, 0),
      "  the ref stays, an empty tree that fsck passes")
check(json.loads(add([row()])[1])["result"], "added", "  and takes the next add")
PY
grp store "the answer store: one file per branch on refs/regatta/answers (P6's cases, the door's checks and fences)"

part many <<'PY'
# eight adds at once, each from its own HOME (its own clone): every row kept. A contended add is the store's 4, which
# helm's outbox retries: each child retries as that outbox would, a few calls at most
add([row("D1")])
procs = []
for i in range(8):
    env = dict(os.environ, HOME="%s/w%d" % (T, i))
    os.makedirs(env["HOME"], exist_ok=True)
    cmd = ("for n in 1 2 3 4 5 6; do python3 %s answers add --repo %s --branch %s --answer '%s' %s >/dev/null 2>&1 && "
           "{ echo $n; exit 0; }; sleep 0.$n; done; echo never; exit 1") % (QB, R, BR, json.dumps([row("D%d" % (10 + i))]), " ".join(QC))
    procs.append(subprocess.Popen(["bash", "-c", cmd], stdout=subprocess.PIPE, text=True, env=env))
outs = [p.communicate()[0].strip() for p in procs]
check([p.returncode for p in procs], [0] * 8, "eight adds at once from eight clones: every one lands (calls: %s)" % " ".join(outs))
check(sorted(r["item"] for r in rows_of()[1]), sorted(["D1"] + ["D%d" % (10 + i) for i in range(8)]), "  the file holds all nine rows")
PY
grp many "the answer store: eight adds at once"

part unread <<'PY'
# a file whose cat-file fails is unreadable now: get, add and the sweep alike, and the sweep leaves it
add([row()])
before = store_tree()
real = q.Answers.gitb


def slow(self, *a, **k):
    return subprocess.CompletedProcess(a, 124, b"", b"timed out") if a[:2] == ("cat-file", "blob") else real(self, *a, **k)
q.Answers.gitb = slow
sys.argv = ["dispatch-queue"]
rc = q.main(["answers", "get", "--repo", R, "--branch", BR, "--json"] + QC)
check(rc, 4, "a file whose cat-file fails: get exits 4 (unreadable now, never torn)")
rc = q.main(["answers", "add", "--repo", R, "--branch", BR, "--answer", json.dumps([row("D2")])] + QC)
check(rc, 4, "  add exits 4")
q.answers_sweep("laptop", q.now() + 30 * 86400)
q.Answers.gitb = real
check(store_tree(), before, "  and the sweep, even past every TTL, leaves the file as it was")
check([r["item"] for r in rows_of()[1]], ["D1"], "  which reads again once cat-file answers")
# a store fetch that times out marks the store's own key down, never the queue's url
real_run = q._clone_run


def stall(cmd, *a, **k):
    if "fetch" in cmd and any(q.ANSWERS_REF in x for x in cmd):
        raise subprocess.TimeoutExpired(cmd, 1)
    return real_run(cmd, *a, **k)
q._clone_run = stall
q._DOWN.clear()
try:
    q.Answers(q.home()).fetch()
    got = "fetched"
except q.Unreachable:
    got = "unreachable"
q._clone_run = real_run
check((got, (q.home(), q.ANSWERS_REF) in q._DOWN, q.home() in q._DOWN), ("unreachable", True, False),
      "a store fetch that times out: down under (url, ref), never the queue's url")
try:
    q.Fleet(q.home()).fetch()
    got = "fetched"
except q.Unreachable:
    got = "unreachable"
check(got, "fetched", "  the queue's next fetch in that process is tried (not _DOWN)")
# the shared clone's answers ref naming an object the clone lacks: a fetch of the queue's ref heals it, as it heals the
# hosts ref, and goes on (heal() walks every ref the one clone holds)
q._DOWN.clear()
clone = str(q.Fleet(q.home()).clone)
with open(clone + "/" + q.ANSWERS_REF, "w") as f:
    f.write("1" * 40 + "\n")
try:
    q.Fleet(q.home()).fetch()
    got = "fetched"
except q.Unreachable as x:
    got = "unreachable: %s" % x
check(got, "fetched", "a dangling answers ref in the shared clone: the queue's fetch heals it and goes on")
check([r["item"] for r in rows_of()[1]], ["D1"], "  and the store reads again after it")
PY
grp unread "the answer store: a file that does not read, a fetch that times out"

part sweep <<'PY'
# the sweep's three removals, each with its card: an old row (its file's newest row young), a branch gone from origin,
# a torn file
QL = "%s/hm/Library/Logs/claude-weekly/queue.jsonl" % T
old = str(q.now() - 8 * 86400)
add([row("D1", "old")], env={"DISPATCH_QUEUE_NOW": old})
add([row("D2", "young")])
BG = "claude/laptop/2026-11-23-gone"
add([row("D5")], branch=BG)   # never pushed to origin: gone there
BT = "claude/laptop/2026-11-23-torn"
plant(q.akey(R, BT), "{torn")
subprocess.run(["git", "-C", R, "branch", "-q", BR, "main"], capture_output=True)
subprocess.run(["git", "-C", R, "push", "-q", "origin", BR], capture_output=True)
p = subprocess.run([sys.executable, QB, "sweep"] + QC[:1] + ["0"] + QC[2:], capture_output=True, text=True)
check(p.returncode, 0, "the sweep: exit 0")
check([r["item"] for r in rows_of()[1]], ["D2"], "an old row removed by its own age, its file's young row kept")
check(store_tree(), ["answers/%s.json" % q.akey(R, BR)], "  the gone branch's file and the torn file removed")
cards = [json.loads(x) for x in open(QL) if '"card": "queue-failed"' in x]
whys = " | ".join(c.get("why") or "" for c in cards)
check(len(cards), 3, "  three queue-failed cards")
check(("D1 of docs/x.md" in whys, BR in [c.get("branch") for c in cards], "older than 7 days" in whys), (True, True, True),
      "  the old row's card names its branch, doc and item")
check(("D5 of docs/x.md" in whys and "gone from origin" in whys), True, "  the gone branch's card names its doc and item")
check(q.akey(R, BT) in whys, True, "  the torn file's card names its akey (its rows do not parse)")
check(any(r in whys for r in ("Relayed from", ": old", ": young")), False, "  no card carries a row's line")
p = subprocess.run([sys.executable, QB, "sweep"] + QC[:1] + ["0"] + QC[2:], capture_output=True, text=True)
check(len([x for x in open(QL) if '"card": "queue-failed"' in x]), 3, "  a second sweep removes nothing and cards nothing")
PY
grp sweep "the answer store: the sweep's pass"

part history <<'PY'
# main's Fleet.read and Hosts.put from before the store, beside an answers ref: unmoved by it, and it by them
add([row()])
tip = ref(q.ANSWERS_REF)
old = os.environ.get("OLDQ")
if not old:
    print("  --   skipped: no commit before the store in this clone (a shallow one); a full clone runs it")
else:
    o = importlib.machinery.SourceFileLoader("dq_old", old).load_module()
    check(hasattr(o, "ANSWERS_REF"), False, "the module from before the store")
    f = o.Fleet(o.home())
    e = entry(state="queued")
    r = f.do([{"op": "put", "key": e["key"], "entry": e}], "an old host's put")[0]
    o._FRESH.clear()
    check((r, o.Fleet(o.home()).entries()[e["key"]]["id"]), ("queued", "rel-1"), "  its put and read of the queue")
    h = o.Hosts(o.home()).put("oldhost", {"host": "oldhost", "at": o.now()})[0]
    check(h, "pushed", "  its hosts put")
    check(ref(q.ANSWERS_REF), tip, "  the answers ref unmoved by both")
    check([r["item"] for r in rows_of()[1]], ["D1"], "  and the store still reads")
    e2 = dict(entry(state="queued"), args=["--resumed"])
    check(bool(o.bad_args(e2)), True, "main's bad_args from before S2 refuses a resumed entry (no older host claims one)")
PY
c=$(git -C "$B/.." log --format=%H --reverse -S'ANSWERS_REF = ' -- bin/dispatch-queue 2>/dev/null | head -1)
OLDQ=""
mkdir -p "$T/olddq/bin"; ln -sfn "$B/../lib" "$T/olddq/lib"
if [ -n "$c" ] && git -C "$B/.." show "$c^:./bin/dispatch-queue" > "$T/olddq/bin/dispatch-queue" 2>/dev/null \
    && ! grep -q '^ANSWERS_REF = ' "$T/olddq/bin/dispatch-queue"; then
  OLDQ="$T/olddq/bin/dispatch-queue"
fi
export OLDQ; grp history "the answer store beside main's code from before it"

part put <<'PY'
QL = "%s/hm/Library/Logs/claude-weekly/queue.jsonl" % T
# G2: a relayed entry resumed: a queued copy, its attributes the asker's
rel = entry(account="", pin_why="", pinned_why="", arm_need="feat-a", priority="normal")
put(rel)
rc, out, err = resume()
new = cur()
check((rc, json.loads(out)["result"]), (0, "queued"), "a relayed entry resumed: exit 0, queued")
keep = ("args", "env", "needs", "mode", "host", "pin_kind", "priority", "account", "arm_need", "confined", "repo", "branch", "key")
check({f: new.get(f) for f in keep if f != "args"}, {f: rel.get(f) for f in keep if f != "args"},
      "G2: env, needs, mode, host, pin kind, priority, account, arm need and confinement are the relayed entry's")
check(new["args"], rel["args"] + ["--resumed"], "  its args too, --resumed added once (model, effort, needs, note)")
check((new["state"], new["id"] != rel["id"], new["resumed_from"], new["by"], new["prefer"], "after" in new),
      ("queued", True, "rel-1", "s-asker", "laptop", False), "  a queued copy: a new id, resumed from the relayed one, its waiter the putter, preferring the host it ran on, no after")
reset()
put(rel)
rc, out, err = resume(env={"REGATTA_QUEUE_ACTOR": "tick"})
evs = [x for x in map(json.loads, open(QL)) if x["event"] == "resumed"]
check((rc, cur().get("actor"), evs[-1].get("by")), (0, "tick", "tick"), "  who resumed it, on the entry and its event (queue-root-cause S14)")
check((q.bad_args(new), q.claimable(new, "laptop")), (None, None), "  claimable: --resumed is a flag the queue knows since S7, whose fire reads the store")
check(q.claimable(dict(new, args=new["args"] + ["--resumed-x"]), "laptop"), "flag '--resumed-x' is not one a queued run may carry",
      "  a flag the queue does not know still bars its claim")
# G3: no answer in any entry, op or arg
add([row("D1", "the secret answer text")])
reset()
put(rel)
add([row("D1", "the secret answer text")])
resume()
qtree = subprocess.run(QGIT + ["log", "-p", q.REF], capture_output=True, text=True).stdout
ob = "".join(open(p).read() for p in q.outbox_files())
check(("secret answer" in qtree, "secret answer" in ob, "secret answer" in open(QL).read()), (False, False, False),
      "G3: the answer's text in no entry, op, outbox or queue log line — the store alone holds it")
# the replay: a resume op applied twice, one entry, its id the op's
es = {rel["key"]: dict(rel)}
op = {"op": "resume", "key": rel["key"], "repo": rel["repo"], "branch": BR, "copy_id": "c-1", "ceiling": "default", "cap": "high",
      "from": "laptop", "at": 5, "fallback": None}
first = q.apply_op(es, op)
second = q.apply_op(es, op)
check((first, second, list(es), es[rel["key"]]["id"]), ((True, "queued"), (False, "queued"), [rel["key"]], "c-1"),
      "the resume op replayed (the outbox, a view): one entry, its id the op's, nothing changed the second time")
# cur changed between find() and the round: the copy is built from the entry the round reads
es = {rel["key"]: dict(rel, args=["--model", "claude-sonnet-5-5"], needs=[])}
q.apply_op(es, dict(op, copy_id="c-2"))
check(es[rel["key"]]["args"], ["--model", "claude-sonnet-5-5", "--resumed"], "an entry changed since find(): the copy is the round's entry's")
# the run ended between the store read and the round: in_hand names a live id, the round finds it relayed → the copy
es = {rel["key"]: dict(rel, id="live-1")}
check(q.apply_op(es, dict(op, copy_id="c-3", in_hand="live-1"))[1], "queued", "in_hand naming an entry that ended since: the copy, never in hand")
# live → the copy behind it, running_on kept
reset()
live = entry(state="running", running_on="laptop", claimed_by="laptop", session="s-run", id="live-1", prefer="")
put(live)
rc, out, err = resume()
new = cur()
check((rc, new["state"], new["running_on"], new["by"], new["prefer"], new["id"] != "live-1"), (0, "queued", "laptop", "s-run", "laptop", True),
      "a live entry resumed: the copy queued behind it, running_on kept, its waiter the run's session")
# in hand: every stored row taken by the live entry → nothing queued
reset()
put(live)
add([row()])
k = rows_of()[1][0]["k"]
run("answers", "took", "--repo", R, "--branch", BR, "--entry", "live-1", "--key", k)
rc, out, err = resume()
check((rc, json.loads(out)["result"], cur()["id"], cur()["state"]), (0, "in hand", "live-1", "running"),
      "every row taken by the live entry: in hand, exit 0, nothing queued")
run("answers", "took", "--repo", R, "--branch", BR, "--entry", "other-9", "--left")
check("left" in rows_of()[1][0]["taken"], False, "  took --left by another entry: the mark stands as it was")
run("answers", "took", "--repo", R, "--branch", BR, "--entry", "live-1", "--left", "--applied", "%s %s" % (row()["item"], row()["rel"]))
check("left" in rows_of()[1][0]["taken"], False, "  nor on a row its fire did apply")
rc, out, err = run("answers", "took", "--repo", R, "--branch", BR, "--entry", "live-1", "--left")
check((rc, rows_of()[1][0]["taken"]["entry"], rows_of()[1][0]["taken"].get("left")), (0, "live-1", True), "  its own: marked left, the entry kept for its end's notice")
rc, out, err = resume()
check((rc, json.loads(out)["result"], cur()["state"]), (0, "queued", "queued"), "  a row its fire went on without is not in hand: the copy queued behind")
reset()
put(live)
add([row()])
run("answers", "took", "--repo", R, "--branch", BR, "--entry", "live-1", "--key", rows_of()[1][0]["k"])
add([row("D2")])
rc, out, err = resume()
check((rc, json.loads(out)["result"], cur()["state"]), (0, "queued", "queued"), "  one row not taken: the copy queued behind")
reset()
put(live)
add([row()])
run("answers", "took", "--repo", R, "--branch", BR, "--entry", "other-9", "--key", rows_of()[1][0]["k"])
rc, out, err = resume()
check(json.loads(out)["result"], "queued", "  rows taken under another entry's id: the copy behind")
# a queued build: kept, its id, --resumed once; replayed, nothing changes
reset()
qd = entry(state="queued", id="q-1")
put(qd)
resume()
k1 = cur()
rc, out, err = resume()
check((k1["id"], k1["args"].count("--resumed"), rc, json.loads(out)["result"], cur() == k1), ("q-1", 1, 0, "kept", True),
      "a queued build: kept, its id kept, --resumed added once; a second resume changes nothing")
# a later plain put over a resumed queued entry replaces it as main does; the row stays in the store
add([row()])
p = subprocess.run([sys.executable, QB, "enqueue", "--repo", R, "--branch", BR] + QC, capture_output=True, text=True)
check((p.returncode, "--resumed" in cur()["args"], [r["item"] for r in rows_of()[1]]), (0, False, ["D1"]),
      "a plain put over a resumed entry replaces it, as main's does; the answer stays in the store")
# finishes: queued or live refused for now, an ended one's tombstone the absent case
for st in ("queued", "running"):
    reset()
    fin = dict(entry(state=st, id="f-1", running_on="laptop" if st == "running" else None), kind="finish", tip="a" * 40,
               finish={"by": "sweep"}, args=[], env={}, needs=["finish-queue"], mode="")
    es = {fin["key"]: fin}
    r = q.apply_op(es, dict(op, copy_id="c-f"))
    check(r, (False, "busy %s (a finish)" % st), "a %s finish of the branch: refused (busy … a finish)" % st)
reset()
put(dict(entry(state="queued", id="f-1"), kind="finish", tip="a" * 40, finish={"by": "sweep"}, args=[], env={}, needs=["finish-queue"], mode=""))
rc, out, err = resume()
check((rc, "a finish" in err), (4, True), "  through the verb: exit 4, refused for now")
reset()
tomb = dict(entry(state="ended", id="f-2"), kind="finish", tip="a" * 40, finish={"by": "sweep"}, args=[], env={}, needs=["finish-queue"],
            mode="", ended_at=1)
put(tomb)
rc, out, err = resume()
check((rc, cur().get("kind"), cur()["state"], cur()["id"] != "f-2"), (0, None, "queued", True), "an ended finish's tombstone: the absent case, a build queued in its place")
reset()
put(entry(state="ended", id="vend-1", outcome="held", ended_at=1))
rc, out, err = resume()
check((rc, cur()["state"], cur()["id"] != "vend-1"), (0, "queued", True), "an ended build (a vendor run's held tombstone): the absent case, queued in its place")
check(bool(json.loads(out).get("fallback")), True, "  and the reply says which fallback it queued")
# absent: a plain entry; this host's record rebuilt (its rank, force included); a --start record skipped
reset()
rc, out, err = resume()
e = cur()
check((rc, e["args"], e["priority"], json.loads(out)["fallback"].startswith("a plain entry")), (0, ["--resumed"], "normal", True),
      "no entry and no record: a plain entry, said")
reset()
record(task_mode="dnd", prio="force", yolo=0, model="claude-opus-5-5", effort="high", manager="sk-2", plan="ship-2", note="the step")
rc, out, err = resume()
e = cur()
check((rc, e["priority"], e["env"].get("DISPATCH_SKIPPER"), e["env"].get("DISPATCH_SHIP"), e["mode"], q.flag_values(e["args"], "--note")),
      (0, "force", "sk-2", "ship-2", "dnd", ["the step"]), "no entry, this host's record: rebuilt from it, force kept, its skipper, ship, mode and note")
reset()
record(task_mode="yolo", brief="", session="s-start")
rc, out, err = resume()
check((cur()["args"], json.loads(out)["fallback"][:13]), (["--resumed"], "a plain entry"), "a --start landing's record (no brief) is skipped: the plain entry")
reset()
record(task_mode="default", prio="normal")
rc, out, err = resume("--needs", "macos")
e = cur()
check((e["needs"], q.flag_values(e["args"], "--needs")), (["macos"], ["macos"]), "the absent case's --needs merged into field and args alike")
# the home down: the op waits in the queue's own outbox (exit 4); its replay lands one entry, its id the op's, and a
# second replay changes nothing
reset()
put(rel)
add([row("D1", "the outbox answer")])
good = open(os.environ["QREPO_CFG"]).read()
with open(os.environ["QREPO_CFG"], "w") as f:
    f.write(T + "/no-such-home.git\n")
rc, out, err = resume()
ops = q.outbox_ops()
with open(os.environ["QREPO_CFG"], "w") as f:
    f.write(good)
q._DOWN.clear()
check((rc, [o.get("op") for o in ops], "the outbox answer" in json.dumps(ops)), (4, ["resume"], False), "the home down: exit 4, the resume op in the queue's outbox, no answer in it")
got = q.flush(q.Fleet(q.home()))
check(([r for _, r in got], cur()["id"] == ops[0]["copy_id"], cur()["resumed_from"]), (["queued"], True, "rel-1"),
      "  its replay lands one entry, its id the op's")
check((q.flush(q.Fleet(q.home())), q.apply_op({rel["key"]: cur()}, ops[0])), ([], (False, "queued")), "  and replayed again changes nothing")
# an unattended caller may resume; a torn registry refuses for now
reset()
put(rel)
rc, out, err = resume(env={"REGATTA_UNATTENDED": "1", "CLAUDE_UNATTENDED": "1"})
check(rc, 0, "an unattended caller's resume: allowed, exit 0 (no --replace)")
with open(os.environ["CLAUDE_REPOS_JSON"], "w") as f:
    f.write("{")
rc, out, err = resume()
check((rc, "unreadable" in err, "WAITING" in err), (4, True, True), "a torn registry: exit 4, with the cap's waiting words")
PY
grp put "the resume put: each state, G2, G3, in hand, the absent case"

part mode <<'PY'
# the mode judged again once at the put: a raise since dropped; none readable → dnd and yolo to default; force kept (priority-carry)
yolo = entry(args=["--yolo", "--mode", "yolo", "--priority", "force"], env={"DISPATCH_MODE": "yolo"}, mode="yolo", priority="force")
put(yolo)
rc, out, err = resume()
e = cur()
check((rc, carriers(e)), (0, "default/default/default/-"), "a yolo entry where no mode reads: default in all four carriers")
check((e["priority"], q.flag_values(e["args"], "--priority")), ("force", ["force"]), "  a force entry resumed at force, in field and args")
reset()
dnd = entry(env={"DISPATCH_MODE": "dnd"}, mode="dnd")
put(dnd)
record(task_mode="dnd")
mode_branch("ask")
rc, out, err = resume(env={"REGATTA_UNATTENDED": "1"})
check((rc, carriers(cur())), (0, "ask/ask/-/-"), "relayed at dnd, the branch set to ask since, an unattended resume: ask")
reset()
put(dnd)
record(task_mode="dnd")
rc, out, err = resume()
check(carriers(cur()), "dnd/dnd/-/-", "  the branch still at dnd: dnd kept (a ceiling, never a raise)")
reset()
put(entry(env={"DISPATCH_SKIPPER": "sk-1"}, mode=""))
record(task_mode="default")
mode_branch("ask")
rc, out, err = resume()
check((rc, carriers(cur())), (0, "ask/ask/-/-"), "a carrier-less entry (a plain put's), the branch set to ask since: ask in field and env")
reset()
e0 = entry(args=["--note", "--yolo", "--model", "claude-opus-5-5"], env={"DISPATCH_MODE": "yolo"}, mode="yolo")
put(e0)
rc, out, err = resume()
check((rc, cur()["args"][:4], q.bad_args(dict(cur(), args=[x for x in cur()["args"] if x != "--resumed"]))), (0, ["--note", "--yolo", "--model", "claude-opus-5-5"], None),
      "a note whose text is a flag's word (--yolo): kept as the note's value, never dropped as the flag")
reset()
record(task_mode="yolo", yolo=1)
mode_branch("ask")
rc, out, err = resume()
check((rc, carriers(cur())), (0, "ask/ask/-/-"), "a yolo record rebuilt on the absent road, the branch since set to ask: ask")
PY
grp mode "the resume put: the mode ceiling and the rank cap"

part guarded <<'PY'
# the guarded road (--on-here): this host's held pin over the copy, the fallback and a kept queued build; default at
# most; a vendor-road entry turned to Claude; this host judged first
wt = worktree_row()
yolo = entry(args=["--yolo"], env={"DISPATCH_MODE": "yolo"}, mode="yolo", prefer="buildbox", ran_on="buildbox")
put(yolo)
rc, out, err = resume("--on-here")
e = cur()
check((rc, carriers(e)), (0, "default/default/-/-"), "a guarded resume of a yolo entry: default in all four carriers")
check((e["host"], e["prefer"], e["pinned_why"], e["pin_kind"]), ("laptop", "", "answers wait in its worktree here (pending-answers)", ""),
      "  pinned here by a held pin, its preference for the host it ran on dropped")
reset()
worktree_row()
put(entry(state="queued", id="q-1", prefer="buildbox"))
rc, out, err = resume("--on-here")
e = cur()
check((rc, e["id"], e["host"], e["prefer"], carriers(e)), (0, "q-1", "laptop", "", "default/default/-/-"),
      "a guarded resume over a queued build that prefers another host: kept, pinned here, at default")
check((q.eligibility(e, "laptop"), q.claimable(e, "laptop")), (None, None),
      "  eligible and claimable here, preferring no other host, now that --resumed is known (S7)")
reset()
worktree_row()
put(entry(state="running", id="live-1", running_on="laptop", claimed_by="laptop", session="s-run", prefer=""))
rc, out, err = resume("--on-here")
e = cur()
check((rc, e["state"], e["running_on"], e["host"]), (0, "queued", "laptop", "laptop"), "a guarded resume beside a live run here: queued behind it, pinned here")
# a vendor entry, relayed or queued: turned to the Claude road at the put, pinned here
vend = dict(args=["--harness", "codex", "--needs", "codex", "--model", "gpt-6.1-sol", "--effort", "xhigh"], needs=["codex"], arm_need="codex",
            env={"DISPATCH_MODE": "default", "DISPATCH_ARM": "gpt-big:3:2026-11-23:0"})
for st in ("relayed", "queued"):
    reset()
    worktree_row()
    put(entry(state=st, id="v-1", **vend))
    rc, out, err = resume("--on-here")
    e = cur()
    check((rc, "--harness" in e["args"], e.get("arm_need"), e["needs"], e["host"]), (0, False, None, [], "laptop"),
          "a guarded resume of a %s vendor entry: on the Claude road (no harness, arm need or codex need), pinned here" % st)
    check((q.eligibility(e, "laptop"), q.claimable(e, "laptop")), (None, None),
          "  on the Claude road, eligible and claimable here (S7: --resumed known)")
reset()
worktree_row()
put(entry(state="running", id="v-2", running_on="laptop", claimed_by="laptop", session="s-v", prefer="", **vend))
resume("--on-here")
e = cur()
check((e["running_on"], "--harness" in e["args"]), ("laptop", False), "a guarded resume of a vendor entry live here: the turned copy keeps its running_on")
# the open road keeps every vendor field
reset()
put(entry(**vend))
resume()
e = cur()
check((e["args"][:8], e["needs"], e["arm_need"], e["env"]["DISPATCH_ARM"]), (vend["args"], ["codex"], "codex", "gpt-big:3:2026-11-23:0"),
      "an open-road resume of a vendor entry keeps every vendor field (its fire applies the answer and builds: answer-road-redo S3)")
# a Claude entry keeps its model, effort and arm word on the guarded road (G2)
for label, kw in (("a sonnet-high arm", dict(env={"DISPATCH_ARM": "sonnet-high:1:2026-11-23:0"}, args=["--model", "claude-sonnet-5-5", "--effort", "high"])),
                  ("a typed --model claude-sonnet-5-5", dict(args=["--model", "claude-sonnet-5-5"])),
                  ("--effort xhigh", dict(args=["--effort", "xhigh"]))):
    reset()
    worktree_row()
    e0 = entry(needs=[], **kw)
    put(e0)
    resume("--on-here")
    e = cur()
    check((e["args"][:-1], e["env"].get("DISPATCH_ARM")), (e0["args"], e0["env"].get("DISPATCH_ARM")),
          "a guarded resume of %s: model, effort and arm word kept" % label)
# refusals: a host outside the berths, a need it lacks, a pin elsewhere (typed or login: for good; held: for now)
reset()
worktree_row()
with open(os.environ["CLAUDE_REPOS_JSON"], "w") as f:
    json.dump({"repos": {R: {}}, "scopes": {"crew": {"repos": [R], "berths": ["buildbox"]}}}, f)
put(entry())
tip = ref(q.REF)
rc, out, err = resume("--on-here")
check((rc, ref(q.REF) == tip, "berths" in err), (7, True, True), "a guarded resume from a host outside the repo's berths: exit 7, nothing queued")
reset()
worktree_row()
# a feature the host's line lacks: `macos` is the platform's word since red-main-card, met on a Mac whatever the line says
put(entry(needs=["feat-b"], args=["--needs", "feat-b"]))
tip = ref(q.REF)
rc, out, err = resume("--on-here")
check((rc, ref(q.REF) == tip), (7, True), "a guarded resume from a host lacking the entry's feat-b need: exit 7, nothing queued")
for kind, code in (("typed", 7), ("login", 7)):
    reset()
    worktree_row()
    put(entry(host="buildbox", pin_kind=kind, prefer=""))
    rc, out, err = resume("--on-here")
    check((rc, "pinned elsewhere" in err), (code, True), "a guarded resume of an entry %s-pinned to another host: exit %d" % (kind, code))
reset()
worktree_row()
put(entry(host="buildbox", pin_kind="", pinned_why="commits origin lacks", prefer=""))
rc, out, err = resume("--on-here")
check((rc, "held elsewhere" in err), (4, True), "a guarded resume of an entry held on another host for unpushed work: exit 4")
# the round's entry needing more than this host was judged against: refused for now
es = {"k": entry(needs=["feat-x"], args=["--needs", "feat-x"])}
r = q.apply_op(es, {"op": "resume", "key": "k", "repo": es["k"]["repo"], "branch": BR, "copy_id": "c-9", "ceiling": "default",
                    "cap": "high", "from": "laptop", "at": 5, "held": {"host": "laptop", "why": "w"}, "judged_needs": []})
check(r, (False, "needs more than this host was judged against: feat-x"), "an entry that gained a need since this host was judged: refused for now")
# no pending row in the worktree: refused for now
reset()
put(entry())
gd = subprocess.run(["git", "-C", wt, "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()
os.remove(gd + "/claude/pending-answers.jsonl")
rc, out, err = resume("--on-here")
check(rc, 4, "a guarded resume with nothing waiting in its worktree here: exit 4")
PY
grp guarded "the resume put: the guarded road (--on here)"

part feedback <<'PY'
wt = worktree_row()
gd = subprocess.check_output(["git", "-C", wt, "rev-parse", "--absolute-git-dir"], text=True).strip()
pending = q.Path(gd) / "claude/pending-answers.jsonl"
check(q.Path(q.tree_git_dir(wt)).resolve(), q.Path(gd).resolve(), "a worktree's git dir reads from its .git file, no git spawned")
batch = pending.with_name("pending-answers.batch-123")
pending.rename(batch)
reason = "answers wait in its worktree here (pending-answers)"
check(q.held_here(R, BR, prepared_only=True), reason, "a rotated legacy answer batch keeps the fleet pin")
batch.write_text(json.dumps({"kind": "feedback", "branch": BR, "rel": "docs/x.md", "line": "Doc feedback", "event": "feedback-held"}) + "\n")
e = entry(state="queued", host="laptop", prefer="", pinned_why=reason, pin_kind="")
fields = q.free_fields(e, R, "laptop", q.now(), "feedback-held")
check((fields.get("host"), fields.get("pinned_why")), ("laptop", reason), "free_fields keeps an existing automatic pin for rotated feedback")
other = "claude/test/other"
subprocess.run(["git", "-C", wt, "checkout", "-q", "-b", other], check=True)
check(q.held_here(R, BR, prepared_only=True), reason, "feedback's recorded branch stays pinned after the worktree switches branches")
check(q.held_here(R, other, prepared_only=True), None, "the other branch never inherits the feedback pin")
fields = q.free_fields(e, R, "laptop", q.now(), "feedback-held")
check(fields.get("host"), "laptop", "freeing the original branch still retains the host after that checkout switch")
subprocess.run(["git", "-C", wt, "checkout", "-q", BR], check=True)
batch.unlink()
fields = q.free_fields(e, R, "laptop", q.now(), "feedback-held")
check((fields.get("host"), fields.get("prefer")), ("", "buildbox"), "consuming the retained batch releases the automatic pin (on the laptop, the dispatch host's: shared-queue S3)")
check(fields.get("prefer_asked"), "laptop", "  and keeps the laptop it was taken off as prefer_asked (the refuse op's exemption reads it)")
lf = q.free_fields(e, R, "laptop", q.now(), "local=laptop:feedback-held")
check((lf.get("prefer"), lf.get("prefer_asked")), ("", "laptop"), "a node-local release on the laptop prefers none, its host kept as prefer_asked")
ents = {"k": dict(e, state="claimed", running_on="laptop", **{f: v for f, v in lf.items() if v is not None})}
ents["k"].pop("refused_by", None)
q.apply_op(ents, {"op": "refuse", "key": "k", "host": "laptop", "at": 9, "why": "memory"})
check(sorted(ents["k"].get("refused_by") or {}), [], "  and a fire-time refusal there skips no hour: its only claimer retries at its next claim (S3's landing, round 2)")
# a registered sibling with no .git (git lists it prunable) and a torn line in a sibling on another branch: no
# verdict lost for any branch (the landing review: three such trees on a Mac left every branch with none)
broken = q.Path(T, "broken-tree")
subprocess.run(["git", "-C", R, "worktree", "add", "-q", "-b", "claude/test/broken", str(broken)], check=True)
(broken / ".git").unlink()
check(q.held_here(R, BR, prepared_only=True), None, "a sibling tree with no .git leaves the branch a verdict")
check(q.held_here(R, "claude/test/other", prepared_only=True), None, "and leaves every other branch one too")
torn_wt = q.Path(T, "torn-tree")
subprocess.run(["git", "-C", R, "worktree", "add", "-q", "-b", "claude/test/torn", str(torn_wt)], check=True)
torn_gd = subprocess.check_output(["git", "-C", str(torn_wt), "rev-parse", "--absolute-git-dir"], text=True).strip()
q.Path(torn_gd, "claude").mkdir(exist_ok=True)
q.Path(torn_gd, "claude/pending-answers.jsonl").write_text('{"kind": "feedb\n')
check(q.held_here(R, BR, prepared_only=True), None, "a torn line in a sibling on another branch is skipped")
check(q.held_here(R, "claude/test/torn", prepared_only=True), reason, "the torn line still holds its own tree's branch")
q.Path(torn_gd, "claude/pending-answers.jsonl").write_bytes(b'{"line": "caf\xc3\n')
check(q.held_here(R, BR, prepared_only=True), None, "a cut UTF-8 byte in a sibling's intake leaves the branch a verdict")
PY
grp feedback "feedback intake: rotated batches and branch ownership protect the fleet pin"

part local <<'PY'
# an entry in a node-local store (a confidential scope with no shared store): found and resumed there
V = str(q.Path(T, "vault").resolve())
with open(os.environ["CLAUDE_REPOS_JSON"], "w") as f:
    json.dump({"repos": {V: {}}, "scopes": {"sec": {"confidential": True, "repos": [V]}}}, f)
BV = "claude/laptop/2026-11-23-vrs"
loc = q.Local("sec")
e = dict(entry(), key=q.key_of(V, BV), repo=q.repo_word(V), branch=BV, topic=q.topic_of(BV))
put(e, loc)
rc, out, err = run("enqueue", "--resume", "--repo", V, "--branch", BV, cwd=V)
d = json.loads(out) if rc == 0 else {}
check((rc, d.get("store"), loc.entries()[e["key"]]["state"]), (0, "local=sec", "queued"), "a confidential repo's entry in its node-local store: resumed there")
check(q.Fleet(q.home()).entries().get(e["key"]), None, "  and nothing reaches the fleet's ref")
PY
grp local "the resume put: a node-local store"

part scopes <<'PY'
# the resume's scope compare by name: a scope's local folder and its shared store are one scope, two scopes' folders two
sc = q.Scope("acme", T + "/queue.git")
sp = q.Scope("acme", T + "/queue.git")
sp.spawn = True
check((q.store_scope(q.Local("_spawn")) == q.store_scope(sp), q.store_scope(sc, {"spawn": True}) == q.store_scope(q.Local("_spawn"))), (True, True),
      "store_scope: a spawn's `_spawn` folder and its scope's shared store are one home")
check((q.store_scope(q.Local("acme")) == q.store_scope(sc), q.store_scope(q.Local("acme")) == q.store_scope(q.Local("beta")),
       q.store_scope(q.Local("_spawn")) == q.store_scope(q.Local("acme")), q.store_scope(q.Fleet(q.home()))), (True, False, False, None),
      "store_scope: a scope's local folder and its shared store one scope; two scopes' folders, and the spawn folder, apart; the fleet none")
# a guarded resume whose eligibility does not read (a torn registry, a login unread) is refused for now, never for good
wt = worktree_row()
put(entry())
for why, code in ((q.UNREAD_WHY, 4), ("acct-x " + q.LOGIN_UNREAD, 4), ("the repo's berths and clone hosts leave out laptop", 7)):
    q.eligibility = (lambda w: lambda e, h, feats=None, *, placing=False: w)(why)
    rc = q.main(["enqueue", "--resume", "--on-here", "--repo", R, "--branch", BR] + QC)
    check(rc, code, "a guarded resume whose eligibility says %r: exit %d" % (why[:40], code))
class Unread(dict):
    unreadable = "not a readable file"
q.features = lambda: Unread()
q.eligibility = lambda e, h, feats=None, *, placing=False: "laptop has no feature line, so lacks feat-a"
rc = q.main(["enqueue", "--resume", "--on-here", "--repo", R, "--branch", BR] + QC)
check(rc, 4, "a guarded resume whose features file does not read: exit 4, never for good")
q.eligibility = lambda e, h, feats=None, *, placing=False: None
q.fleet_hosts = lambda e, local=False, scope=None: []
rc = q.main(["enqueue", "--resume", "--repo", R, "--branch", BR] + QC)
check(rc, 4, "an open-road resume no host may take (the config names none): exit 4, nothing queued")
PY
grp scopes "the resume put: the scope compare, the guarded road's unread verdicts"

git init -q --bare "$T/acme-q.git"; git init -q --bare "$T/beta-q.git"
part move <<'PY'
# the build's fix round 1: the route, the stores found and every host's verdict stood in; the stores written are real (the
# fleet's home, two scopes' shared stores on bare repos of their own, this host's node-local folders)
A = q.Scope("acme", T + "/acme-q.git")
Bs = q.Scope("beta", T + "/beta-q.git")
K = q.key_of(R, BR)
routed = []
def at(store, confined=False, spawn=False, found=()):
    """The resume's world: the route gives STORE (a spawn's when SPAWN), find gives FOUND [(store, entry)]."""
    def route(repo, branch, cwd, args=(), sid=None):
        routed.append(list(args))
        if spawn:
            store.spawn = True
        return store, confined
    q.route = route
    q.find = lambda repo, branch, torn=None, judged=None, scopes_word=False: [(s, K, e, None) for s, e in found]
def fresh():
    reset()
    for s in (A, Bs):
        s.spawn = False
        subprocess.run(["git", "--git-dir=%s" % s.url, "update-ref", "-d", q.REF], capture_output=True)
    subprocess.run(["rm", "-rf", "%s/hm/Library/Caches/run-seed/queue" % T])
    for n in ("acme", "beta", "_spawn"):
        d = str(q.Local(n).dir)
        if d.startswith(T + "/"):   # the suite's own HOME alone
            subprocess.run(["rm", "-rf", d])
    del routed[:]
def go():
    return q.main(["enqueue", "--resume", "--repo", R, "--branch", BR] + QC)
def local(name):
    q._FRESH.clear()
    return q.Local(name).entries().get(K)
def shared(s):
    q._FRESH.clear()
    return s.entries().get(K)
q.scope_fence = lambda e, h, scope: "%s is no berth of the scope" % h
q.fleet_hosts = lambda e, local=False, scope=None: ["laptop"] if local else ["buildbox"]
q.features = lambda: {}
# finding 6: a queued finish of the branch in a spawn's store, no berth eligible: refused for now, never moved beside it
fresh()
fin = dict(entry("queued"), kind=q.FINISH, spawn=True)
put(fin, A)
at(A, spawn=True, found=[(A, fin)])
q.eligibility = lambda e, h, feats=None, *, placing=False: None
check((go(), local("_spawn")), (4, None), "a queued finish of the branch: refused for now, nothing in this host's `_spawn` folder")
# finding 1: a confined put no berth takes, and this host lacks its need: refused for now, nothing written anywhere
fresh()
at(A, confined=True)
q.eligibility = lambda e, h, feats=None, *, placing=False: "%s lacks feat-x" % h
check((go(), local("acme"), shared(A)), (4, None, None), "a confined resume this host cannot run either: exit 4, no entry here or in the scope's store")
# finding 2: the move reserves the branch in the scope's shared store first, as cmd_enqueue's does
fresh()
at(A, confined=True)
q.eligibility = lambda e, h, feats=None, *, placing=False: None if h == "laptop" else "%s lacks feat-x" % h
rc = go()
e, res = local("acme"), shared(A)
check((rc, (e or {}).get("state"), q.RESUMED in (e or {}).get("args", []), (res or {}).get("local_owner"), (res or {}).get("id") == (e or {}).get("id")),
      (0, "queued", True, "laptop", True), "a confined resume moved to this host's folder: queued there, --resumed, its branch reserved in the scope's store")
# finding 3: --origin read in pairs: a note whose text is `--origin` routes nothing again
fresh()
rel = entry(args=["--model", "m", "--note", "--origin", "--needs", "feat-a"])
put(rel)
at(q.Fleet(q.home()), found=[(q.Fleet(q.home()), rel)])
q.eligibility = lambda e, h, feats=None, *, placing=False: None
check((go(), [a for a in routed if "--origin" in a]), (0, []), "an open entry whose note reads `--origin`: resumed in the fleet, never re-routed as a spawn")
# finding 4: an ended spawn tombstone in a scope's store, the caller's route the open fleet: another scope's, for good
fresh()
tomb = dict(entry("ended"), spawn=True)
put(tomb, A)
at(q.Fleet(q.home()), found=[(A, tomb)])
check((go(), cur()), (7, None), "an ended spawn in a scope's store, the caller's route the fleet: refused for good, nothing queued")
# finding 4: a spawn found in this host's `_spawn` folder, the route a spawn of the scope: the fallback keeps its mark
# when it goes to the shared store (a berth eligible), as cmd_enqueue marks a spawn's put
fresh()
tomb = dict(entry("ended"), spawn=True)
put(tomb, q.Local("_spawn"))
at(A, spawn=True, found=[(q.Local("_spawn"), tomb)])
rc = go()
check((rc, (local("_spawn") or {}).get("state")), (0, "queued"), "an ended spawn in the `_spawn` folder, the route a spawn: resumed in that folder")
# finding 5: a relayed spawn in scope A's store, the caller inside scope B (no origin marker): refused for good
fresh()
sp = dict(entry(), spawn=True)
put(sp, A)
at(Bs, found=[(A, sp)])
tip = shared(A)
check((go(), shared(A) == tip, shared(Bs)), (7, True, None), "a spawn in scope A's store, the caller's route scope B: refused for good, neither store written")
# a spawn's route into scope B, its entry a spawn in scope A's store: both read as a spawn's, two scopes all the same
fresh()
sp = dict(entry(), spawn=True)
put(sp, A)
at(Bs, spawn=True, found=[(A, sp)])
tip = shared(A)
check((go(), shared(A) == tip, shared(Bs)), (7, True, None), "a spawn in scope A's store, the caller's route a spawn of scope B: refused for good")
# a spawn's fallback in its scope's store (found there through a stores() copy of it) keeps its spawn mark
fresh()
tomb = dict(entry("ended"), spawn=True)
A2 = q.Scope("acme", T + "/acme-q.git")
put(tomb, A2)
q.fleet_hosts = lambda e, local=False, scope=None: ["laptop"] if local else ["buildbox"]
q.scope_fence = lambda e, h, scope: None
at(A, spawn=True, found=[(A2, tomb)])
rc = go()
check((rc, (shared(A2) or {}).get("spawn"), (shared(A2) or {}).get("state")), (0, True, "queued"),
      "an ended spawn in its scope's store, a berth eligible: the fallback queued there marked a spawn")
# the fix round's review, round 1: this host's own local fallback, a relayed run, resumed in its folder with the
# reservation re-keyed, never "busy transferring"
fresh()
q.scope_fence = lambda e, h, scope: "%s is no berth of the scope" % h
q.eligibility = lambda e, h, feats=None, *, placing=False: None
lf = dict(entry("queued"), id="lf-1", confined=True)
check(q.local_fallback_put(q.Local("acme"), A, {"op": "put", "key": K, "entry": lf}), "queued", "  (a local fallback made, its branch reserved in acme's store)")
q.Local("acme").do([{"op": "set", "key": K, "fields": {"state": "relayed", "relayed_at": q.now(), "ran_on": "laptop"}}], "a case's relay")
at(A, confined=True, found=[(A, shared(A)), (q.Local("acme"), local("acme"))])
rc = go()
e, res = local("acme"), shared(A)
check((rc, (e or {}).get("state"), (e or {}).get("id") != "lf-1", q.RESUMED in (e or {}).get("args", []),
       (res or {}).get("state"), (res or {}).get("id") == (e or {}).get("id"), (res or {}).get("local_owner")),
      (0, "queued", True, True, q.TRANSFERRING, True, "laptop"),
      "this host's relayed local fallback resumed in its folder: a copy queued there, its reservation re-keyed to the copy")
check(((res or {}).get("actor") in q.ACTORS, (res or {}).get("actor")), (True, (e or {}).get("actor")), "  which names its mover too (queue-root-cause S14)")
# a node-local folder the route gives directly is judged by this host: a need it lacks refuses for now, nothing queued
fresh()
at(q.Local("_spawn"))
q.eligibility = lambda e, h, feats=None, *, placing=False: "%s lacks feat-x" % h
check((go(), local("_spawn")), (4, None), "a resume into a node-local folder this host cannot run: exit 4, nothing queued")
# a guarded resume into a scope's shared store from a host off its berths: the absent case goes to this host's folder,
# pinned here, its branch reserved in the shared store
fresh()
worktree_row()
q.eligibility = lambda e, h, feats=None, *, placing=False: None
at(A, confined=True)
rc = q.main(["enqueue", "--resume", "--on-here", "--repo", R, "--branch", BR] + QC)
e, res = local("acme"), shared(A)
check((rc, (e or {}).get("state"), (e or {}).get("host"), (res or {}).get("local_owner")), (0, "queued", "laptop", "laptop"),
      "a guarded resume off the scope's berths: queued in this host's folder pinned here, reserved in the scope's store")
# ...and of an entry in the shared store: refused for good, as the repo's berths are
fresh()
worktree_row()
put(dict(entry(), confined=True), A)
tip = shared(A)
at(A, confined=True, found=[(A, tip)])
rc = q.main(["enqueue", "--resume", "--on-here", "--repo", R, "--branch", BR] + QC)
check((rc, shared(A) == tip, local("acme")), (7, True, None), "a guarded resume of a scope's entry from a host off its berths: exit 7, nothing written")
# round 2: a scope's own repo in its shared store is judged by its berths, absent or not: none meets it → for now
fresh()
q.scope_fence = lambda e, h, scope: None
q.eligibility = lambda e, h, feats=None, *, placing=False: "%s lacks macos" % h
at(A)
check((go(), shared(A)), (4, None), "the absent case of a scope's own repo no berth meets: exit 4, nothing queued")
fresh()
rel = entry(needs=["macos"], args=["--needs", "macos"])
put(rel, A)
tip = shared(A)
at(A, found=[(A, tip)])
check((go(), shared(A) == tip), (4, True), "a relayed entry in a scope's store no berth meets: exit 4, nothing written")
# round 2: this host's own local fallback live here: a copy queued behind its run, never "claimed here"
fresh()
q.scope_fence = lambda e, h, scope: "%s is no berth of the scope" % h
q.eligibility = lambda e, h, feats=None, *, placing=False: None
lf = dict(entry("queued"), id="lf-2", confined=True)
q.local_fallback_put(q.Local("acme"), A, {"op": "put", "key": K, "entry": lf})
q.Local("acme").do([{"op": "set", "key": K, "fields": {"state": "running", "running_on": "laptop", "session": "s-run"}}], "a case's claim")
at(A, confined=True, found=[(A, shared(A)), (q.Local("acme"), local("acme"))])
rc = go()
e, res = local("acme"), shared(A)
check((rc, (e or {}).get("state"), (e or {}).get("id") != "lf-2", (e or {}).get("running_on"), (res or {}).get("id") == (e or {}).get("id")),
      (0, "queued", True, "laptop", True), "this host's live local fallback: a copy queued behind its run, the reservation re-keyed")
# round 2: an entry that moved in the folder since find() read it: refused for now, the newer one kept
fresh()
lf = dict(entry("queued"), id="lf-3", confined=True)
q.local_fallback_put(q.Local("acme"), A, {"op": "put", "key": K, "entry": lf})
q.Local("acme").do([{"op": "set", "key": K, "fields": {"state": "relayed", "relayed_at": q.now(), "ran_on": "laptop"}}], "a case's relay")
at(A, confined=True, found=[(A, shared(A)), (q.Local("acme"), local("acme"))])
in_hand = q.resume_in_hand
def moved(repo, branch):   # read between cmd_resume's first read and its write: a newer word lands in the folder
    q.Local("acme").do([{"op": "set", "key": K, "fields": {"id": "x-new"}}], "a newer word since the read")
    return None
q.resume_in_hand = moved
check((go(), (local("acme") or {}).get("id")), (4, "x-new"), "an entry that moved in this host's folder since the read: exit 4, the newer one kept")
q.resume_in_hand = in_hand
# round 2: a row that is not UTF-8 (a JSON escape of a lone surrogate) is refused for good, nothing stored
fresh()
rc, out, err = run("answers", "add", "--repo", R, "--branch", BR, "--answer",
                   '[{"rel": "docs/x.md", "item": "D1", "line": "Relayed from sk-1 (skipper, 2026-11-23): A \\ud800", "from": "sk-1"}]')
check((rc, "UTF-8" in err, ref(q.ANSWERS_REF)), (7, True, ""), "an answer row holding a lone surrogate: exit 7, nothing stored")
# a flag's word as a note's text is no flag: --harness and --resumed read in pairs
check(q.vendor_road({"args": ["--model", "claude-sonnet-5-5", "--note", "--harness"]}), False, "a note reading `--harness`: no vendor road")
n = {"args": ["--note", "--resumed"], "priority": "normal", "mode": "", "env": {}}
q.resume_shape(n, {"ceiling": "default", "cap": "high"}, False)
check(n["args"][-1], q.RESUMED, "a note reading `--resumed`: --resumed still written")
# the flags enqueue --resume does not take are refused, never ignored
fresh()
at(q.Fleet(q.home()))
for flag in (["--why", "w"], ["--log", T + "/l"], ["--queued-at", "5"], ["--refused-at", "5"], ["--skip-hour"], ["--build-record", T + "/b"],
             ["--prefer-berth"]):
    check(q.main(["enqueue", "--resume", "--repo", R, "--branch", BR] + flag + QC), 7, "enqueue --resume %s: refused for good" % flag[0])
# the landing review: a resume that makes an entry is a put road in the moves log, with the job's fields
rel = {"id": "old1", "state": "relayed", "kind": "build", "repo": R, "branch": BR, "priority": "high"}
cp = dict(rel, id="new1", state="queued")
mv = q.op_moves({"op": "resume", "key": "k"}, rel, cp, "replaced")
check([(m.get("move"), m.get("id"), m.get("branch"), m.get("priority"), m.get("job_id")) for m in mv],
      [("depart", "old1", BR, None, None), ("put", "new1", BR, "high", "new1")],
      "a relayed entry resumed: its depart, then a put line for the copy with branch, priority and job")
mv = q.op_moves({"op": "resume", "key": "k"}, None, dict(cp, id="new2"), None)
check([(m.get("move"), m.get("id"), m.get("repo"), m.get("kind")) for m in mv], [("put", "new2", R, "build")],
      "the absent case's fallback resumed: one put line, with repo and kind")
kept = dict(cp)
mv = q.op_moves({"op": "resume", "key": "k"}, kept, dict(kept, prefer="buildbox"), None)
check([m.get("move") for m in mv], ["set"], "a queued build kept under its own id: no put line")
PY
grp move "the resume put: the move into this host's folder, the scope compare (the build's fix round 1)"

part s7turn <<'PY'
# ask-resume-road S7 (56): the sweep's held re-judge turns a held-pinned vendor entry to the Claude road when this host
# fails it on a vendor need alone — (43)'s fields, nothing else — so the pinned host claims it and its fire applies the answer
vend = entry("queued", id="v-held", host="laptop", pinned_why="commits origin lacks", prefer="",
             args=["--harness", "codex", "--needs", "codex,feat-a", "--model", "gpt-6.1-sol", "--effort", "xhigh", "--resumed"],
             needs=["codex", "feat-a"], arm_need="codex", env={"DISPATCH_MODE": "default", "DISPATCH_SKIPPER": "sk-1"})
check(q.eligibility(vend, "laptop") is not None, True, "a held-pinned vendor entry: laptop (no codex) may not take it as it is")
t = q.held_vendor_turn(vend, "laptop")
check((sorted(t or {}), "--harness" in (t or {}).get("args", []), (t or {}).get("needs"), "--resumed" in (t or {}).get("args", [])),
      (["args", "arm_need", "env", "model_why", "needs"], False, ["feat-a"], True),
      "  held_vendor_turn: (43)'s fields alone (args, env, needs, the arm need and its model reason cleared), the harness gone, --resumed kept")
check((t["model_why"], "--model" in t["args"]), ("vendor fallback: pre-flight failed; run the Claude fallback", True),
      "  …its model_why the fallback's machine reason for the typed pair it carries (model-pin-why)")
check((t["env"].get("DISPATCH_SKIPPER"), q.eligibility(dict(vend, **t), "laptop"), q.bad_args(dict(vend, **t))), ("sk-1", None, None),
      "  turned, its skipper kept, it is eligible on the pinned host and its args read: the host claims it")
check(q.held_vendor_turn(vend, "buildbox"), None, "a host that meets the vendor need: no turn")
check(q.held_vendor_turn(dict(vend, args=["--needs", "feat-a"], needs=["feat-a"], arm_need=None), "laptop"), None,
      "an entry on the Claude road already: no turn")
check(q.held_vendor_turn(dict(vend, needs=["codex", "feat-z"]), "laptop"), None,
      "an entry this host fails for another need too: no turn (the turn would not let it claim)")
# the landing's review, round 3: a read that failed is no vendor need — the turn is a lasting rewrite
real_features, real_elig = q.features, q.eligibility
class UnreadFeats(dict):
    unreadable = "not a readable file"
q.features = lambda: UnreadFeats()
check(q.held_vendor_turn(vend, "laptop"), None, "a features file that does not read (it reads as lacks codex): no turn")
q.features = real_features
for why in (q.UNREAD_WHY, "acct-x " + q.LOGIN_UNREAD):
    q.eligibility = (lambda w: lambda e, h, feats=None, *, placing=False: w)(why)
    check(q.held_vendor_turn(vend, "laptop"), None, "an eligibility that did not read (%s): no turn" % why[:30])
q.eligibility = real_elig
# agy-owner-publish's build review: on a builder whose `only` line refuses the Claude road, the turn would leave the entry
# pinned to a host that claims it neither way, with no inelig_ word or card: no turn
real_only = q.only_refusal
q.only_refusal = lambda e: None if "codex" in (e.get("needs") or []) else "this host takes only entries that need codex"
check((q.host_name(), q.held_vendor_turn(vend, "laptop")), ("laptop", None),
      "a builder's only line refuses the turned entry: no turn (the entry keeps its vendor road)")
q.only_refusal = real_only
check(q.held_vendor_turn(vend, "laptop") is not None, True, "  …the same entry on a host with no only line still turns")
check(open(q.__file__).read().count("turn = held_vendor_turn(e, h)"), 1, "the sweep's held re-judge asks it, for a pin still held here")
PY
grp s7turn "ask-resume-road S7: the sweep's held re-judge turns a held-pinned vendor entry to the Claude road (56)"

fixture_finish_ready   # a finish pinned here is judged as on a Mac, whatever host runs the suite
LEDGER_CFG="$(cfg_own wharf-runs/queue-ledger)"; export LEDGER_CFG
mkdir -p "$T/af-state"; echo "{\"by\": \"t\", \"ts\": 1}" > "$T/af-state/landings"; export AUTOFINISH_STATE_DIR="$T/af-state"
printf 'buildbox:printer only it reaches it\n' > "$(cfg_own wharf-runs/pin-reasons)"
mkrepo bay
git init -q -b main "$T/cove"; mkdir -p "$T/cove/.claude"; echo '{"forge": "none"}' > "$T/cove/.claude/workflow.json"
(cd "$T/cove" && git add -A && git commit -qm init)
part s8 <<'PY'
# answer-road-redo S8: what wakes a parked finish decides what is queued in its place, the job and its count kept
BAY, COVE = (str(q.Path(T, n).resolve()) for n in ("bay", "cove"))
BRIEF = "docs/handoff/2026-11-23-rs.md"


def g(repo, *a):
    return subprocess.run(["git", "-C", repo] + list(a), capture_output=True, text=True, check=True).stdout.strip()


def commit(repo, name):
    """One more commit on BR in REPO, which stays checked out on main; its sha."""
    g(repo, "checkout", "-q", BR)
    with open(os.path.join(repo, name), "w") as f:
        f.write(name + "\n")
    g(repo, "add", name)
    g(repo, "commit", "-qm", name)
    g(repo, "checkout", "-q", "main")
    return g(repo, "rev-parse", BR)


def parked(repo, tip, **kw):
    e = {"id": "fin-1", "key": q.key_of(repo, BR), "repo": q.repo_word(repo), "branch": BR, "topic": q.topic_of(BR), "kind": "finish",
         "tip": tip, "finish": {"by": "handed", "rule": "C"}, "needs": ["finish-queue", "keep"], "args": [], "env": {}, "mode": "",
         "state": "parked", "outcome": "stopped", "ended_at": 900, "priority": "normal", "queued_at": 1, "event_at": 1, "put_at": 1,
         "by": "s-build", "from": "laptop", "prefer": "", "host": "", "attempts": 1, "session": "", "job_id": "job-s8", "step": 2,
         "step_since": 1, "history": [{"i": 1, "n": 1, "step": 2, "outcome": "stopped", "cls": "person", "code": "ask", "host": "laptop"}],
         "lease_n": 3, "park": {"reason": "asked D1", "cls": "person", "code": "ask", "wake": "answer", "at": 900, "by": "laptop"}}
    e.update(kw)
    return e


def woken(repo, tip, rows=None, env=None, flags=(), **kw):
    """(exit, stderr, entry) of a resume over a finish of REPO's BR parked at TIP, ROWS waiting in the store."""
    reset()
    put(parked(repo, tip, **kw))
    if rows:
        rc, out, err = add(rows, repo=repo)
        assert rc == 0, err
    rc, out, err = resume(*flags, repo=repo, env=env)
    return rc, err, cur(key=q.key_of(repo, BR))


g(BAY, "branch", "-q", BR)
one = commit(BAY, "one")
subprocess.run(["git", "--git-dir=%s.git" % BAY, "fetch", "-q", BAY, "+refs/heads/%s:refs/heads/%s" % (BR, BR)], check=True)
g(BAY, "fetch", "-q", "origin")
rc, err, e = woken(BAY, one, [row()])
check((rc, e.get("kind"), e["state"], e.get("tip"), e["job_id"], e["step"]), (0, "finish", "queued", one, "job-s8", 2),
      "a doc's answer: the finish again, at its tip %s" % err[-160:])
rc, err, e = woken(BAY, one, [row(rel=BRIEF)])
check((rc, e.get("kind"), e["state"], e["args"], e["job_id"], e["step"], "tip" in e, "park" in e),
      (0, None, "queued", ["--resumed"], "job-s8", 3, False, False),
      "the dispatch brief's answer: a --resumed build, the same job's next step %s" % err[-160:])
check((q.bad_args(e), resume(repo=BAY)[0], cur(key=q.key_of(BAY, BR))["id"] == e["id"]), (None, 0, True),
      "  a claim takes it, and the outbox's second resume keeps it")
rc, err, e = woken(BAY, one, flags=("--answer-build",))
check((rc, e.get("kind"), e["args"], e["job_id"], e["step"]), (0, None, ["--resumed"], "job-s8", 3),
      "--answer-build, the answers applied and no row left: the build all the same (S10) %s" % err[-160:])
rc, err, e = woken(BAY, one)
check((rc, e.get("kind"), e["step"]), (0, "finish", 2), "  without the word, no row: the finish again %s" % err[-160:])
rc, err, e = woken(BAY, one, [row(), row("D2", rel=BRIEF)])
check((rc, e.get("kind"), e["step"]), (0, None, 3), "both waiting: the build, which applies both")
hits = "%s/round-hit" % T
with open(hits + ".py", "w") as f:
    f.write("""import importlib.machinery, os, sys, types
q = importlib.machinery.SourceFileLoader("dq", os.environ["QB"]).load_module()
hit, why, synced = os.environ["S8_HIT"] or None, os.environ["S8_WHY"] or None, os.environ["S8_SYNCED"]
q._build_review = lambda: types.SimpleNamespace(open_hit=lambda wt, br: (hit, [], why),
                                                _SYNCED={(sys.argv[sys.argv.index("--repo") + 1], sys.argv[sys.argv.index("--branch") + 1]): synced})
try:
    sys.exit(q.main(sys.argv[1:]))
except q.Refused as x:
    print(x, file=sys.stderr)
    sys.exit(x.code)
""")
real_qb = QB
for label, hit, why, synced, want in (("a standing Redesign? hit, a doc's answer: the build", "a" * 40, "", "yes", (0, None, 3)),
                                      ("a round ref that did not fetch: refused for now, the parked finish as it was", "", "", "failed", (4, "finish", 2)),
                                      ("  one whose record does not read: the same", "", "no such commit", "yes", (4, "finish", 2))):
    reset()
    before = parked(BAY, one)
    put(before)
    add([row()], repo=BAY)
    was = cur(key=q.key_of(BAY, BR))
    QB = hits + ".py"
    rc, out, err = resume(repo=BAY, env={"S8_HIT": hit, "S8_WHY": why, "S8_SYNCED": synced})
    QB = real_qb
    e = cur(key=q.key_of(BAY, BR))
    check((rc, e.get("kind"), e["step"]), want, "%s %s" % (label, err.strip()[-160:]))
    if rc:
        check(e == was, True, "  not one field of it moved")
# the row its own build took, that build settled into the landing in place (freed_at, never a put_at of its own)
reset()
put(parked(BAY, one, put_at=q.now() - 1000, freed_at=q.now() + 60))
add([row(rel=BRIEF)], repo=BAY)
key = rows_of(repo=BAY)[1][0]["k"]
run("answers", "took", "--repo", BAY, "--branch", BR, "--key", key, "--entry", "old-build")
add([row()], repo=BAY)
rc, out, err = resume(repo=BAY)
e = cur(key=q.key_of(BAY, BR))
check((rc, e.get("kind"), e["step"]), (0, "finish", 2), "a brief's row the landing's own build took is acted on: a doc's answer wakes the landing %s" % err[-160:])
# a person's pin of the landing stays the job's: the build goes there, and no other host's worktree takes it over
typed = dict(host="buildbox", pin_kind="typed", pin_why="printer: only it reaches it")
rc, err, e = woken(BAY, one, [row(rel=BRIEF)], **typed)
check((rc, e.get("kind"), e.get("host"), e.get("pin_kind"), e.get("pin_why")), (0, None, "buildbox", "typed", typed["pin_why"]),
      "a landing pinned by a person: its build is pinned there too %s" % err[-160:])
# a pin that said where to land (the ladder's) names no host for the build, which may need what that host lacks
ladder = dict(host="laptop", pin_kind="typed", pin_why="a mode yolo launch is judged by this host's plans")
rc, err, e = woken(BAY, one, [row(rel=BRIEF)], flags=("--needs", "codex"), **ladder)
check((rc, e.get("kind"), e["state"], e.get("host") or "", e.get("prefer"), e.get("pin_why")), (0, None, "queued", "", "laptop", None),
      "a landing pinned by the ladder: its build is not, and goes where codex is %s" % err[-200:])
settled = dict(host="laptop", pinned_why=ladder["pin_why"])   # the same pin, as a build settled into its landing carries it
rc, err, e = woken(BAY, one, [row(rel=BRIEF)], flags=("--needs", "codex"), **settled)
check((rc, e.get("kind"), e["state"], e.get("host") or "", e.get("prefer")), (0, None, "queued", "", "laptop"),
      "  nor where a settled build's landing carries that pin %s" % err[-200:])
rc, err, e = woken(BAY, one, [row()], **ladder)
check((rc, e.get("kind"), e.get("host")), (0, "finish", "laptop"), "  the landing itself keeps that pin %s" % err[-160:])
# origin's branch rewritten off the parked tip: no answer builds on that, whatever pin the landing holds
g(BAY, "branch", "-q", "off", "main")
g(BAY, "checkout", "-q", "off")
g(BAY, "commit", "-q", "--allow-empty", "-m", "off")
g(BAY, "checkout", "-q", "main")
force = ["git", "--git-dir=%s.git" % BAY, "fetch", "-q", BAY]
subprocess.run(force + ["+refs/heads/off:refs/heads/" + BR], check=True)
for said, pin in (("no pin", {}), ("a person's pin", typed), ("the ladder's pin", ladder), ("the ladder's, settled", settled), ("a login's pin", dict(host="buildbox", pin_kind="login", account="acct-a"))):
    rc, err, e = woken(BAY, one, [row(rel=BRIEF)], **pin)
    check((rc, e.get("kind"), e["state"], "moved off its parked finish" in err), (4, "finish", "parked", True),
          "a branch rewritten off the parked tip, %s: no build, the park as it was %s" % (said, err[-160:]))
subprocess.run(force + ["+refs/heads/%s:refs/heads/%s" % (BR, BR)], check=True)
# origin behind the parked tip: the parked one stands, pinned here where this clone's worktree holds it
two = commit(BAY, "two")
g(BAY, "worktree", "add", "-q", T + "/wt-bay", BR)
rc, err, e = woken(BAY, two, [row()])
check((rc, e.get("kind"), e.get("tip"), e.get("host")), (0, "finish", two, "laptop"),
      "origin behind the parked tip: the finish at the parked tip, pinned to the host that holds it %s" % err[-200:])
rc, err, e = woken(BAY, two, [row(rel=BRIEF)])
check((rc, e.get("kind"), e["args"], e.get("host")), (0, None, ["--resumed"], "laptop"),
      "  the brief's answer: the build pinned there too, never one that starts from origin's older tip %s" % err[-200:])
theirs = {"finish": {"by": "handed", "rule": "C", "from": "buildbox"}}
rc, err, e = woken(BAY, two, [row(rel=BRIEF)], **typed, **theirs)
check((rc, e.get("host"), e.get("pin_why")), (0, "buildbox", typed["pin_why"]), "  a person's pin to the host that put the landing stands, origin behind or not")
for said, rows in (("the brief's answer", [row(rel=BRIEF)]), ("a doc's", [row()])):
    rc, err, e = woken(BAY, two, rows, **typed)
    check((rc, e.get("kind"), e["state"], "no host is known to hold" in err), (4, "finish", "parked", True),
          "  a pin to a host nothing says holds the commits, %s: refused for now, the park as it was %s" % (said, err[-160:]))
rc, err, e = woken(BAY, two, [row()], finish={"by": "handed", "rule": "C", "origin_has_tip": True})
check((rc, e["state"], "moved off its parked finish" in err), (4, "parked", True), "  commits somebody took back from origin: no answer lands them %s" % err[-160:])
rc, err, e = woken(BAY, two, [row(rel=BRIEF)], **dict(ladder, host="buildbox"), **theirs)
check((rc, e.get("host"), e.get("pin_kind") or "", "origin lacks" in str(e.get("pinned_why"))), (0, "buildbox", "", True),
      "  the ladder's pin then says which host holds the commits: the build is held there %s" % err[-160:])
# a guarded resume: the answer waits in the worktree here
gd = g(T + "/wt-bay", "rev-parse", "--absolute-git-dir") + "/claude"
os.makedirs(gd, exist_ok=True)


def guarded(rows, **kw):
    reset()
    put(parked(BAY, two, **kw))
    with open(gd + "/pending-answers.jsonl", "w") as f:
        f.write("".join(json.dumps(dict(r, t=1)) + "\n" for r in rows))
    rc, out, err = resume("--on-here", repo=BAY)
    return rc, cur(key=q.key_of(BAY, BR)), err


for said in ("on", "off"):
    with open(os.environ["LEDGER_CFG"], "w") as f:
        f.write(said + "\n")
    rc, e, err = guarded([row(rel=BRIEF)])
    check((rc, e.get("kind"), e.get("host"), "keep" in e["needs"]), (0, None, "laptop", True),
          "a guarded resume on the brief's answer, the ledger switch %s: the build, held here %s" % (said, err[-200:]))
rc, e, err = guarded([row(rel=BRIEF)], **typed)
check((rc, e.get("kind"), "pinned elsewhere" in err), (7, "finish", True), "  of a landing a person pinned elsewhere: refused for good, as a doc's is")
rc, e, err = guarded([row(), dict(row("D7", rel=BRIEF), lost=True)])
check((rc, e.get("kind")), (0, "finish"), "  a brief's row its doc refused already waits for its notice alone: the landing %s" % err[-200:])
# a landing that names its evidence, clean here (finish-evidence-redo S5): its preparation still says there is something to
# resume, and the pin that writes is one the next sweep finds no reason for
two_ = {"branch": BR, "tip": two, "intent_ref": "4" * 40}
with open(gd + "/landing-ready.json", "w") as f:
    json.dump(two_, f)
with open(gd + "/build-review.json", "w") as f:
    json.dump({"branch": BR, "ended": 1, "outcome": "clean", "preparation": two_}, f)
was_ = g(BAY + ".git", "rev-parse", BR)
subprocess.run(["git", "--git-dir=%s.git" % BAY, "fetch", "-q", BAY, "+refs/heads/%s:refs/heads/%s" % (BR, BR)], check=True)
rc, e, err = guarded([], finish={"by": "handed", "rule": "C", "origin_has_tip": True, "evidence": "e" * 40})
check((rc, e.get("kind"), e["state"], e.get("host"), "restorable only here" in str(e.get("pinned_why")), q.held_here(BAY, BR, evidence=True)),
      (0, "finish", "queued", "laptop", True, None), "  a clean landing that names its evidence resumes here, for no longer than a sweep %s" % err[-200:])
os.remove(gd + "/landing-ready.json"), os.remove(gd + "/build-review.json")
g(BAY + ".git", "update-ref", "refs/heads/" + BR, was_)
os.remove(gd + "/pending-answers.jsonl")
g(BAY, "worktree", "remove", "--force", T + "/wt-bay")
rc, err, e = woken(BAY, two, [row(rel=BRIEF)])
check((rc, e.get("kind"), e["state"]), (4, "finish", "parked"), "  with no worktree at the tip: refused for now, the park as it was")
# forge none: no origin to ask, the local branch is the run's copy, and a build goes where the finish was
g(COVE, "branch", "-q", BR)
none = commit(COVE, "one")
for rows, want, said in (([row()], (0, "finish", "queued", none, "laptop"), "a doc's answer: the finish, at the local tip"),
                         ([row(rel=BRIEF)], (0, None, "queued", None, "laptop"), "the brief's answer: a build on the finish's host")):
    rc, err, e = woken(COVE, none, rows, host="laptop", pinned_why="forge none")
    check((rc, e.get("kind"), e["state"], e.get("tip"), e.get("host")), want, "forge none, %s %s" % (said, err[-200:]))
PY
grp s8 "answer-road-redo S8: a parked finish's wake: a build for the brief's answer, the finish for a doc's, forge none too"

[ "$fails" = 0 ] && echo "all ok" || { echo "$fails FAILED"; exit 1; }
