#!/usr/bin/env bash
# Tests for bin/principal, the council's road for /sounding --principal (the principal tier's S4): run, examine,
# receipt and check against a stand-in for wharf's council that writes the run.json and papers the real one does,
# and hands `receipt` to the real council (it reads run.json alone, no arm), so the Receipt's shape is council's
# own. No model, no CLI, any OS. An answered run, a partial one (an arm failed, one refused), one the council
# refused before any arm started, one where no arm answered (council's road off macOS), a paper holding a token's
# shape, an examine that refused, a council that is not installed: each leaves the record and the Receipt saying so
# and stops with exit 4 naming each failure and its fix (the hard stop, council-hardstop), every asset kept; `check` holds the doc's Receipt to the record. The stubbed CLIs through the
# real council: wharf's tests/test_council.sh, its principal cases.
#   bash modules/sextant/tests/principal.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
D="$(cd "$(dirname "$0")/.." && pwd)"
P="$D/bin/principal"
REAL="$D/../wharf/bin/council"
T=$(mktemp -d "${TMPDIR:-/tmp}/principal-test-XXXXXX"); T=$(cd "$T" && pwd -P)
trap 'rm -rf "$T"' EXIT
fails=0
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: has [$2]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }
jget()  { python3 -c "import json,sys; d=json.load(open(sys.argv[1])); print($2)" "$1"; }
unset PRINCIPAL_COUNCIL STUB_MODE
# the cases are an attended caller's: $PRINCIPAL_COUNCIL is refused to an unattended one (council_path), and a
# dispatched run or an unattended /finish runs this suite with the markers set (AGENTS.md: reset them by name)
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS

# the stand-in: STUB_MODE picks what the council did; every call is logged to $T/calls
cat > "$T/council" <<'PY'
#!/usr/bin/env python3
import json, os, sys
mode, args = os.environ.get("STUB_MODE", "ok"), sys.argv[1:]
if args[0] == "wall":   # principal's first question (council-papers-walled): STUB_WALL picks the answer
    wall = os.environ.get("STUB_WALL", "ok")
    say = {"crash": "AttributeError: x", "old": "council: error: argument verb: invalid choice: 'wall' (choose from run, receipt)",
           "refused": "council: refused: this session is not inside that scope"}
    print(say.get(wall, ""), file=sys.stderr); sys.exit({"ok": 0, "crash": 1}.get(wall, 2))
with open(os.environ["STUB_CALLS"], "a") as f:
    f.write(" ".join(args) + "\n")
def opt(name):
    return args[args.index(name) + 1] if name in args else None
def write(p, text):
    with open(p, "w") as f:
        f.write(text)
verb = args[0]
if verb == "receipt":
    os.execv(sys.executable, [sys.executable, os.environ["REAL_COUNCIL"]] + args)
if mode == "hang" and verb in ("run", "examine", "redo"):
    # a council that runs until stopped: it records the TERM it got (principal forwards a stop) and its pid
    import signal, tempfile, time
    hrun = None
    if verb == "run":
        # council's stop saves the run (an arm that answered, the others stopped) and prints its dir as it ends
        hrun = tempfile.mkdtemp(prefix="run-hang-", dir=os.environ["STUB_RUNS"])
        write(os.path.join(hrun, "opus.md"), "# opus's paper\nthe premise holds\n")
        arms = {"opus": {"arm": "opus", "state": "ok", "paper": os.path.join(hrun, "opus.md"), "login": "acct-o"},
                "codex": {"arm": "codex", "state": "failed", "why": "stopped by signal 15 before it ended", "login": "acct-c"},
                "antigravity": {"arm": "antigravity", "state": "failed", "why": "stopped by signal 15 before it ended", "login": "acct-a"}}
        write(os.path.join(hrun, "run.json"), json.dumps({"id": "u9", "commit": "c0ffee" * 6, "source": "site",
                                                          "brief": os.path.join(hrun, "brief.md"), "home": "/x", "arms": arms}))
    write(os.environ["STUB_RUNS"] + "/hang.pid", str(os.getpid()))
    def term(signum, _f):
        write(os.environ["STUB_RUNS"] + "/hang.term", str(signum))
        if hrun:
            print(json.dumps({"run": hrun}), flush=True)
        sys.exit(128 + signum)
    signal.signal(signal.SIGTERM, term)
    time.sleep(120); sys.exit(1)
if verb == "redo" and "--check" in args:
    if mode == "redocheckcrash":
        print("Traceback (most recent call last):\nKeyError: 'x'", file=sys.stderr); sys.exit(1)
    bad = mode == "redocheckfail"
    rows = {arm: {"arm": arm, "state": "refused" if bad else "ready",
                  "why": "its login acct-c has used up its five_hour window" if bad else None}
            for arm in opt("--arms").split(",")}
    print(json.dumps({"check": True, "arms": rows}))
    sys.exit(3 if bad else 0)
if verb == "redo" and mode == "redorefused":
    print("council: refused: site is a confidential scope's repo since the run: redo sends nothing of this run", file=sys.stderr)
    sys.exit(2)
if verb == "redo":
    run = opt("--run"); d = json.load(open(os.path.join(run, "run.json")))
    for arm in opt("--arms").split(","):
        if mode == "redofail":
            d["arms"][arm] = {"arm": arm, "state": "failed", "why": "still broken", "login": "acct-%s" % arm[0]}
            continue
        p = os.path.join(run, arm + "-redo.md"); write(p, "# %s's paper, redone\nthe premise holds\n" % arm)
        d["arms"][arm] = {"arm": arm, "state": "ok", "paper": p, "login": "acct-%s" % arm[0], "requested": {"model": "m-" + arm}, "redo": 1}
    write(os.path.join(run, "run.json"), json.dumps(d))
    print(json.dumps({"run": run})); sys.exit(0 if mode != "redofail" else 1)
if verb == "run":
    if mode == "refused":
        # council's own text (judge_home): a torn registry says the same, so principal asks the core which it was
        print("council: refused: site is a confidential scope's repo (or the registry cannot be read): no arm reads it, "
              "nothing was copied (D2-B: non-confidential scopes only)", file=sys.stderr); sys.exit(2)
    if mode == "oldcouncil":
        print("usage: council [-h]\ncouncil: error: unrecognized arguments: --check", file=sys.stderr); sys.exit(2)
    if mode == "multiline":
        # a refusal whose reason runs over lines (git's own refusal quoted, council's git())
        print("council: refused: git -C /x rev-parse failed: fatal: detected dubious ownership in repository at '/x'\n"
              "To add an exception for this directory, call:\n\n\tgit config --global --add safe.directory /x", file=sys.stderr)
        sys.exit(2)
    if mode == "crash":
        print("Traceback (most recent call last):\nValueError: boom", file=sys.stderr); sys.exit(1)
    if "--check" in args:
        # council run --check: a row per arm, nothing made (council's own cases: wharf's tests/test_council.sh)
        st = {"ok": ("ready",) * 3, "partial": ("ready", "refused", "refused"), "noarm": ("refused",) * 3,
              "offonly": ("ready", "ready", "off")}[mode]
        rows = {a: {"arm": a, "state": x, "why": None if x == "ready" else "off in the gate table" if x == "off"
                    else os.environ.get("STUB_WHY") or "no seatbelt here"}
                for a, x in zip(("opus", "codex", "antigravity"), st)}
        print(json.dumps({"check": True, "arms": rows, "ready": [a for a in rows if rows[a]["state"] == "ready"]}))
        sys.exit(0 if "ready" in st else 1)
    import tempfile; run = tempfile.mkdtemp(prefix="run-%s-" % mode, dir=os.environ["STUB_RUNS"])
    states = {"ok": ("ok", "ok", "ok"), "partial": ("ok", "failed", "refused"), "noarm": ("refused",) * 3,
              "leak": ("ok", "ok", "ok"), "timeout": ("timeout", "failed", "refused"),
              "off": ("off", "refused", "refused")}[mode]
    arms = {}
    for arm, st in zip(("opus", "codex", "antigravity"), states):
        r = {"arm": arm, "state": st, "login": "acct-%s" % arm[0], "requested": {"model": "m-" + arm}}
        if st == "ok":
            r["paper"] = os.path.join(run, arm + ".md")
            body = "# %s's paper\nthe premise holds\n\n## Owner decisions\n\n**D1 — Which?** pick A\n➤ Answer:\n- [ ] probe it\nsee docs/handoff/x.md\n" % arm
            if mode == "leak" and arm == "codex":
                body += "a key: %s%s\n" % ("sk-ant-", "x" * 24)
            write(r["paper"], body)
        else:
            r["why"] = {"failed": "F5: a tool the start did not allow", "refused": "no seatbelt here",
                        "timeout": "claude -p did not answer in 1200 s",
                        "off": "off in the gate table"}[st]
        arms[arm] = r
    write(os.path.join(run, "run.json"), json.dumps({"id": "u1", "commit": "c0ffee" * 6, "source": "site",
                                                     "brief": os.path.join(run, "brief.md"), "home": "/x", "arms": arms}))
    print(json.dumps({"run": run, "completion": "x", "arms": {}}))
    sys.exit(0 if "ok" in states else 1)
if verb == "examine":
    draft = open(opt("--draft")).read()
    write(os.environ["STUB_RUNS"] + "/examine-draft.txt", draft)
    if mode == "exrefused":
        print("council: refused: --draft holds a credential shape: no examiner gets it", file=sys.stderr); sys.exit(2)
    run = opt("--run"); d = json.load(open(os.path.join(run, "run.json")))
    only = opt("--arms")
    ok = sorted(a for a, r in d["arms"].items() if r["state"] == "ok" and a not in d.get("withheld", {}))
    # the draft hashed as council hashes it, and an --arms re-run judged by council's own examine_again (the real one,
    # loaded from wharf's bin/council): a resume whose draft is not byte for byte the recorded one is refused here as
    # council refuses it (council-hardstop's round 2 finding: principal once handed council a draft defang changed)
    import hashlib, importlib.machinery, importlib.util
    sha = hashlib.sha256(draft.encode("utf-8", "surrogatepass")).hexdigest()
    if only:
        real = os.environ["REAL_COUNCIL"]; sys.path.insert(0, os.path.dirname(real))
        ld = importlib.machinery.SourceFileLoader("real_council", real)
        rc_ = importlib.util.module_from_spec(importlib.util.spec_from_loader("real_council", ld)); ld.exec_module(rc_)
        papers = dict({"draft": draft}, **{a: open(d["arms"][a]["paper"]).read() for a in ok})
        try:
            rc_.examine_again(only, d, run, ok, papers, sha)
        except rc_.Refused as e:
            print("council: refused: %s" % e, file=sys.stderr); sys.exit(2)
    else:
        d["examine"], d["examine_keys"], d["draft_sha"] = {}, {}, sha
    for arm in (only.split(",") if only else ok):
        # each examiner its own labels, the draft among them (council's per-arm shuffle): reversed here
        d["examine_keys"][arm] = dict(zip("ABCDEFG", list(reversed(["draft"] + ok))))
        p = os.path.join(run, arm + "-critique.md"); write(p, "# a critique\nPaper A is weakest\n")
        d["examine"][arm] = {"arm": arm, "state": "ok", "paper": p}
        if mode == "exfail" and arm == "codex":
            d["examine"][arm] = {"arm": arm, "state": "failed", "why": "F5 broke"}
    write(os.path.join(run, "run.json"), json.dumps(d))
    print(json.dumps({"run": run})); sys.exit(0)
sys.exit(2)
PY
chmod +x "$T/council"
export PRINCIPAL_COUNCIL="$T/council" STUB_CALLS="$T/calls" STUB_RUNS="$T/runs" REAL_COUNCIL="$REAL"
mkdir -p "$T/runs" "$T/repo/docs"
# the registry the core reads for council's either-or refusal (ways_for): an open one here, never the Mac's
printf '{"repos": {}, "scopes": {}}' > "$T/open.json"; export CLAUDE_REPOS_JSON="$T/open.json"
printf '# the brief\nIs the premise sound?\n' > "$T/brief.md"
printf '# the draft\n' > "$T/draft.md"
REC="$T/repo/docs/x-2026-11-03/council"
doc() {  # doc <file> <completion> <rows…>: a doc whose Receipt holds these rows and that completion
  local f=$1 c=$2; shift 2
  { printf '# X — a test (design, 2026-11-03)\n\n## Summary\n\nx\n\n## Receipt — who ran, at what, for how much\n\n'
    printf '| Arm (login) | Requested / observed | Cost | Caught | State |\n| --- | --- | --- | --- | --- |\n'
    for r in "$@"; do printf '%s\n' "$r"; done
    printf '\nCompletion: **%s** — test.\n\n## Open feedback\n' "$c"; } > "$f"
}

if [ ! -f "$REAL" ]; then
  echo "skipped: wharf's council is not beside this module (an install of sextant alone): the Receipt is its"
  exit 0
fi

echo "run --check: the preflight before any head is spawned (principal-preflight)"
X0="$T/repo/docs/pre-2026-11-16.md"; R0="$T/repo/docs/pre-2026-11-16"
runs0=$(ls "$T/runs" | wc -l | tr -d ' ')
STUB_MODE=ok python3 "$P" run --check --doc "$X0" --brief "$T/brief.md" --home "$T/repo" --files a.md > "$T/out" 2>&1
check "$?" 0 "every arm ready: exits 0"
has "$T/out" "ready: 3 of 3 (nothing was copied)" "  saying so"
has "$T/calls" "run --home $T/repo --brief $T/brief.md --json --arms opus,codex,antigravity --files a.md --check" \
  "  council run --check, on the arguments run would send"
STUB_MODE=ok python3 "$P" run --check --doc "$X0" --brief "$T/brief.md" --home "$T/repo" --files a.md --commit abc1234 > "$T/out" 2>&1
check "$?" 0 "run --commit: exits 0"
has "$T/calls" "run --home $T/repo --brief $T/brief.md --json --arms opus,codex,antigravity --files a.md --commit abc1234 --check" \
  "  …and council run reads the brief's commit, not HEAD (a re-run after the blind draft's probes)"
STUB_MODE=partial python3 "$P" run --check --doc "$X0" --brief "$T/brief.md" --home "$T/repo" > "$T/out" 2>&1
check "$?" 3 "one arm ready of three: exits 3, spawn nothing (the hard stop, council-hardstop)"
has "$T/out" "codex                refused: no seatbelt here" "  each arm not ready, with why"
has "$T/out" "ready: 1 of 3 — codex, antigravity would not start: spawn nothing." "  …saying which would not start"
has "$T/out" "the preflight and the run with \`--arms opus\`" "  …the owner's word to leave them out, named as --arms"
for m in noarm refused; do
  STUB_MODE=$m python3 "$P" run --check --doc "$X0" --brief "$T/brief.md" --home "$T/repo" > "$T/out-$m" 2>&1
  check "$?" 3 "council says $m: exits 3, spawn nothing"
  has "$T/out-$m" "no arm would start: spawn nothing" "  …saying so"
done
has "$T/out-refused" "a scrubbed brief in a repo outside every confidential scope" "  a scope's refusal: the scrubbed brief"
hasnt "$T/out-refused" "\`council fences\` (the owner's" "  …and not the fences, which would not fix it"
has "$T/out-noarm" "fix what each arm's line names" "  no seatbelt here: fix what each arm names (the landing's review)"
hasnt "$T/out-noarm" "a scrubbed brief" "  …and neither way that would not fix it"
hasnt "$T/out-noarm" "\`council fences\` (the owner's" "  …nor the fences"
STUB_WHY="\`council fences\` of 2026-11-01 found codex's fence broken (x)" STUB_MODE=noarm \
  python3 "$P" run --check --doc "$X0" --brief "$T/brief.md" --home "$T/repo" > "$T/out" 2>&1
check "$?" 3 "every arm's fence broken: exits 3"
has "$T/out" "\`council fences\` (the owner's" "  …with council fences as the way forward"
hasnt "$T/out" "a scrubbed brief" "  …alone"
STUB_WHY="a codex arm out of a confidential scope with no review that vouches for its brief: a --start from inside a confidential scope hands the run a prompt no review read" STUB_MODE=noarm \
  python3 "$P" run --check --doc "$X0" --brief "$T/brief.md" --home "$T/repo" > "$T/out" 2>&1
check "$?" 3 "the spawn gate refused every arm: exits 3"
has "$T/out" "a session started outside every confidential scope" "  the spawn gate's refusal: a session outside the scope (round 2)"
hasnt "$T/out" "reviewed out of the scope" "  …never a review, which a --start from inside the scope never reaches (the narrow review)"
hasnt "$T/out" "a scrubbed brief" "  …never the scrubbed brief, which the same session would meet again"
STUB_WHY="a codex arm out of a confidential scope with no review that vouches for its brief: the scope registry cannot be read here, so whether this run leaves a confidential scope cannot be told (fails closed)" STUB_MODE=noarm \
  python3 "$P" run --check --doc "$X0" --brief "$T/brief.md" --home "$T/repo" > "$T/out" 2>&1
check "$?" 3 "the spawn gate on a torn registry: exits 3"
has "$T/out" "fix the scope registry" "  a registry that does not read: fix it"
hasnt "$T/out" "a session started outside" "  …first and alone: the spawn gate's tear is no session's"
printf '{"repos": {"site": ' > "$T/torn.json"
CLAUDE_REPOS_JSON="$T/torn.json" STUB_MODE=refused python3 "$P" run --check --doc "$X0" --brief "$T/brief.md" --home "$T/repo" > "$T/out" 2>&1
check "$?" 3 "council's either-or refusal on a torn registry: exits 3"
has "$T/out" "fix the scope registry" "  …the registry way (the core's registry_unreadable, D1-A)"
hasnt "$T/out" "a scrubbed brief" "  …and not the scrubbed brief, which the tear refuses too"
ways() {  # ways <why>: ways_for's picks for one refusal text, one per line
  python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L
m = L("principal", sys.argv[1]).load_module(); m.registry_torn = lambda: False
print("\n".join(w[:24] for w in m.ways_for([sys.argv[2]])))' "$P" "$1"; }
check "$(ways "a claude arm out of a confidential scope with no review that vouches for its brief: its repo is in a confidential scope: a spawn out of one goes to an open repo, and no bridge waives that")" \
  "run the sounding from a 
fix what each arm's line" "a confined repo: a session outside the caller's scope, then the arm's own fix (the build review's round 2)"
check "$(ways "a claude arm out of a confidential scope with no review that vouches for its brief: git could not read the branch here (timeout, twice), so whether it carries a review cannot be judged yet")" \
  "fix what each arm's line" "the spawn gate's other refusals: the arm's own fix, never a new session (the build review)"
check "$(ways "--approved stands for the owner's yes and the caller is unattended (CLAUDE_UNATTENDED): an unattended run never passes it, so a guarded home is refused; nothing was copied")" \
  "fix what each arm's line" "an unattended --approved: the arm's fix, never the scrubbed brief"
check "$(ways "site: refused: data from site goes to openai only with the owner's say-so — approved has no 'openai' quote")" \
  "the owner's quote for ea" "a guarded home with no quote: the owner's --approved quote (the finish review)"
for why in "this council run holds a confidential scope's text, and this session is not inside that scope: only a session started in the scope's own checkout" \
           "/x/docs lies outside the confidential scope this run reads: a record of it there would carry its papers past the wall" \
           "/x/-site is not this account's own closed folder (0700): no confidential run's papers go under it until it is: chmod 700 it" \
           "no one scratch folder is closed to every session outside the confidential scopes this run reads (they share no repo the registry lists)" \
           "this run's papers lie outside its confidential scope's scratch folder (it was made while the scope was open, or reads another scope now): start a new council run" \
           "a source here shares its folder's name with a confidential scope's repo, and the name is what the fence goes by: rename the folder" \
           "the brief or draft lies in a confidential scope's scratch folder and the home is not that scope's: put it in the scope's own repo"; do
  check "$(ways "$why")" "do what the refusal name" "council's wall (${why%%:*}): what the refusal names, never the scrubbed brief"
done
check "$(ways "vault is guarded, and no openai login may run it")" \
  "a scrubbed brief in a re" "a guarded repo: a brief outside the guarded list too"
check "$(python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L
m = L("principal", sys.argv[1]).load_module(); print(int("guarded list" in m.ways_for([sys.argv[2]])[0]))' "$P" "vault is guarded, and no openai login may run it")" 1 "  …naming the guarded list, not only the scopes"
check "$(ways "the fences verdicts do not read: x; every arm is refused until the file is fixed or removed")" \
  "fix what each arm's line" "a torn fences verdict: fixed by hand, never \`council fences\`, which refuses it"
check "$(ways "\`council fences\` of 2026-11-01 found codex's fence broken (ls: tenant-portal)")" \
  "\`council fences\` (the ow" "a broken fence quoting a scope word: still \`council fences\`"
STUB_MODE=multiline python3 "$P" run --check --doc "$X0" --brief "$T/brief.md" --home "$T/repo" > "$T/out" 2>&1
check "$?" 3 "a refusal over several lines: exits 3"
has "$T/out" "refused: git -C /x rev-parse failed: fatal: detected dubious ownership" "  read as council's refusal, from its first line"
hasnt "$T/out" "could not judge" "  …never as the preflight's own failure"
STUB_WHY="the scope registry cannot be read: no arm reads any repo until it does (D2-B)" STUB_MODE=noarm \
  python3 "$P" run --check --doc "$X0" --brief "$T/brief.md" --home "$T/repo" > "$T/out" 2>&1
has "$T/out" "fix the scope registry" "  council's scoped judgement on a torn registry (jev's council_scope): the registry way"
hasnt "$T/out" "a scrubbed brief" "  …alone"
python3 "$P" run --check --doc "$X0" --brief "$T/brief.md" --home "$T/repo" --arms , > "$T/out" 2>&1
check "$?" 2 "--arms naming no arm: a usage error, never ready: 0 of 0 (council reads it as every arm)"
has "$T/out-refused" "refused: site is a confidential scope's repo" "  a refused council's reason, per arm"
STUB_MODE=crash python3 "$P" run --check --doc "$X0" --brief "$T/brief.md" --home "$T/repo" > "$T/out-crash" 2>&1
check "$?" 3 "council's check crashed: exits 3, spawn nothing"
has "$T/out-crash" "council's check did not answer" "  a check that crashed reads as no arm known to start"
has "$T/out-crash" "the preflight could not judge" "  …said as the preflight's own failure, not the council's refusal"
hasnt "$T/out-crash" "a scrubbed brief" "  …with no way forward that would not fix it"
STUB_MODE=oldcouncil python3 "$P" run --check --doc "$X0" --brief "$T/brief.md" --home "$T/repo" > "$T/out" 2>&1
check "$?" 3 "a council without --check (argparse's exit 2): exits 3, spawn nothing"
has "$T/out" "the preflight could not judge" "  …said as could not judge, not as the council's refusal (round 2)"
PRINCIPAL_COUNCIL="$T/nothing" python3 "$P" run --check --doc "$X0" --brief "$T/brief.md" --home "$T/repo" > "$T/out" 2>&1
check "$?" 3 "no council installed: exits 3"
check "$([ -e "$R0" ] && echo there || echo none)/$(ls "$T/runs" | wc -l | tr -d ' ')" "none/$runs0" \
  "  none of these wrote a record or made a run dir"
mkdir -p "$R0/council"; STUB_MODE=ok python3 "$P" run --check --doc "$X0" --brief "$T/brief.md" --home "$T/repo" >/dev/null 2>"$T/err"
check "$?" 2 "a record there without --again: run's own refusal, before the council is asked"
rm -rf "$R0"

echo "run --check through the real council: a confidential scope's home refuses, nothing copied"
CH="$T/projects/site"; mkdir -p "$CH" "$T/config/regatta" "$T/cruns"
printf '# site\n' > "$CH/AGENTS.md"
git -C "$CH" init -q -b main && git -C "$CH" add -A && git -C "$CH" -c user.name=t -c user.email=t@t commit -qm one
printf '{"repos": {"site": {}}, "scopes": {"work": {"file": "w.code-workspace", "repos": ["site"], "confidential": true}}}' > "$T/repos.json"
(cd "$D/../.." && pwd -P) > "$T/config/home"; echo "$T/projects" > "$T/config/regatta/projects"
CX="$CH/docs/c-2026-11-16.md"; mkdir -p "$CH/docs"
( export REGATTA_CONFIG="$T/config" CLAUDE_REPOS_JSON="$T/repos.json" COUNCIL_TMP="$T/cruns"; unset PRINCIPAL_COUNCIL
  python3 "$P" run --check --doc "$CX" --brief "$T/brief.md" --home "$CH" ) > "$T/out" 2>&1
check "$?" 3 "a confidential scope's home: exits 3"
has "$T/out" "is a confidential scope's repo" "  council's own refusal, per arm"
has "$T/out" "no arm would start: spawn nothing" "  spawn nothing"
has "$T/out" "a scrubbed brief" "  the way: a scrubbed brief (the narrow review's finding 1, the real council's text)"
has "$T/out" "the scope's council allowlist, the owner's" "  …or the scope's council allowlist, which the refusal names (the owner's revision of D2-B)"
hasnt "$T/out" "fix the scope registry" "  …never the registry, which reads"
check "$([ -e "$CH/docs/c-2026-11-16" ] && echo there || echo none)/$(ls -A "$T/cruns" | wc -l | tr -d ' ')" "none/0" \
  "  nothing copied: no record in the doc's folder, no run dir"

echo "run: three arms answered"
X="$T/repo/docs/x-2026-11-03.md"
STUB_MODE=ok python3 "$P" run --doc "$X" --brief "$T/brief.md" --home "$T/repo" --files a.md > "$T/out" 2>&1
check "$?" 0 "exits 0"
check "$([ -e "$REC/papers" ] && echo there || echo none)" none "  no paper in the doc's folder yet: the head drafts blind beside it"
has "$T/out" "answered: 3" "  saying how many answered"
has "$REC/brief.md" "Is the premise sound?" "  the brief kept"
has "$T/calls" "run --home $T/repo --brief $T/brief.md --json --arms opus,codex,antigravity --files a.md" "  council run with the brief, the arms it records, the files, and no --timeout: council bounds each arm itself (ARM_TIMEOUT)"
hasnt "$T/calls" "--timeout" "  …no --timeout on either call unless the caller gave one"
has "$REC/receipt.md" "Completion: **complete**" "  the receipt: council's own word"
has "$REC/receipt.md" "| opus (acct-o) |" "  …a row per arm, from council receipt"
has "$REC/receipt.md" "Examine: not run." "  …examine not run yet"
check "$(jget "$REC/state.json" '(d["receipt"]["completion"], sorted(d["receipt"]["states"].items()))')" \
  "('complete', [('antigravity', 'ok'), ('codex', 'ok'), ('opus', 'ok')])" "  council's Receipt kept in the record"
STUB_MODE=ok python3 "$P" run --doc "$X" --brief "$T/brief.md" --home "$T/repo" >/dev/null 2>"$T/err"
check "$?" 2 "a second run on the same doc is refused"
has "$T/err" "--again" "  naming --again"

echo "examine"
STUB_MODE=ok python3 "$P" examine --doc "$X" --draft "$T/draft.md" --approved google=yes > "$T/out" 2>&1
check "$?" 0 "exits 0"
check "$(ls "$REC/papers" | tr '\n' ' ')" "A.md B.md C.md " "  three papers now, under labels"
check "$(jget "$REC/state.json" 'sorted(d["labels"]["papers"].values())')" "['antigravity', 'codex', 'opus']" "  the key in state.json"
hasnt "$REC/papers/A.md" "acct-" "  a paper names no login"
check "$(ls "$REC/critiques" | wc -l | tr -d ' ')" 3 "  three critiques, under labels"
has "$T/out" "answered: 3" "  how many answered, for the synthesis guard"
has "$T/calls" "draft.md --json --approved google=yes" "  the owner's quote handed to council examine too (a guarded home)"
check "$(python3 -c '
import json, re, sys
st = json.load(open(sys.argv[1] + "/state.json")); arm_of = st["labels"]["papers"]; label_of = {a: l for l, a in arm_of.items()}
ok = True
for cl, examiner in st["labels"]["critiques"].items():
    first = open("%s/critiques/%s.md" % (sys.argv[1], cl)).readline()
    want = dict(zip("ABCD", reversed(["draft", "antigravity", "codex", "opus"])))
    for theirs, src in want.items():
        say = "the draft" if src == "draft" else "papers/%s.md" % label_of[src]
        ok = ok and ("%s = %s" % (theirs, say)) in first
print(ok)' "$REC")" True "  each critique opens with its examiner's labels: which is the draft, which papers/<label>.md"
hasnt "$REC/critiques/A.md" "opus" "  …never naming an arm"
check "$(grep -l 'D1 — Which' "$REC"/papers/*.md | wc -l | tr -d ' ')/$(cat "$REC"/papers/*.md | grep -c '\*\*D1 —\|➤ Answer:\|- \[ \]\|docs/handoff/')" "3/0" \
  "  the papers' owner decisions kept, none reading as an open ask to autofinish (D-item, answer box, checkbox, handoff path)"
has "$REC/papers/A.md" "**Paper D1 — Which?**" "  …a D-item as the paper's"
has "$REC/draft.md" "# the draft" "  the pen's draft copied into the record for the synthesis"
check "$(jget "$REC/state.json" 'd["examine"]["rc"]')" 0 "  recorded"
hasnt "$REC/receipt.md" "Examine:" "  the receipt has examine's rows, no line for it"
python3 "$P" receipt --doc "$X" > "$T/rcpt"; check "$?" 0 "receipt prints"
check "$(grep -c '^| [a-z]*, examine (' "$T/rcpt")" 3 "  …examine's rows"

echo "check: the doc's Receipt against the record"
doc "$X" complete "| opus (acct-o) | m / m | — | x | ok |" "| codex (acct-c) | m / m | — | x | ok |" "| antigravity (acct-a) | m / m | — | x | ok |"
python3 "$P" check --doc "$X" > "$T/out"; check "$?" 0 "every arm, complete: passes"
doc "$X" complete "| Opus (acct-o) | m / m | — | x | ok |" "| codex (acct-c) | m / m | — | x | ok |" "| antigravity (acct-a) | m / m | — | x | ok |"
python3 "$P" check --doc "$X" > "$T/out"; check "$?" 0 "  an arm's name in another case is its row"
doc "$X" complete "| opus (acct-o) | m / m | — | x | ok |" "| antigravity-claude (—) | m | — | — | off |"
python3 "$P" check --doc "$X" > "$T/out"; check "$?" 1 "an arm left out: fails"
has "$T/out" "no row for the council's codex arm" "  naming it"
has "$T/out" "no row for the council's antigravity arm" "  antigravity-claude's row is not antigravity's"
printf '# X\n\n## Summary\n' > "$X"; python3 "$P" check --doc "$X" > "$T/out"; check "$?" 1 "no Receipt: fails"
has "$T/out" "no \`## Receipt\` section" "  saying so"
doc "$X" "" "| opus (acct-o) | m / m | — | x | ok |" "| codex (acct-c) | m / m | — | x | ok |" "| antigravity (acct-a) | m / m | — | x | ok |"
sed -i.bak '/^Completion:/d' "$X" && rm -f "$X.bak"
python3 "$P" check --doc "$X" > "$T/out"; check "$?" 1 "no completion state: fails"

echo "check: the run dir gone (another host, a restart)"
PRUN=$(jget "$REC/state.json" 'd["run"]["dir"]'); mv "$PRUN" "$PRUN.gone"
doc "$X" complete "| opus (acct-o) | m / m | — | x | ok |" "| codex (acct-c) | m / m | — | x | ok |" "| antigravity (acct-a) | m / m | — | x | ok |"
python3 "$P" check --doc "$X" > "$T/out"; check "$?" 0 "a correct doc still passes, judged against the recorded Receipt"
python3 "$P" receipt --doc "$X" > "$T/rcpt"
has "$T/rcpt" "| opus, examine (—) |" "  receipt prints council's Receipt as recorded"
has "$T/rcpt" "does not read here: council's Receipt as recorded at" "  …saying the dir is gone"
hasnt "$T/rcpt" "refused" "  …never a false refusal"
mv "$PRUN.gone" "$PRUN"

echo "check: the doc's folder holds no open ask"
doc "$X" complete "| opus (acct-o) | m / m | — | x | ok |" "| codex (acct-c) | m / m | — | x | ok |" "| antigravity (acct-a) | m / m | — | x | ok |"
printf '# a note\n\n**D2 — Left here?** yes\n' > "$T/repo/docs/x-2026-11-03/note.md"
python3 "$P" check --doc "$X" > "$T/out"; check "$?" 1 "a D-item in a file of the doc's folder fails check"
has "$T/out" "x-2026-11-03/note.md:3 reads as an open ask to autofinish" "  naming the file and line"
printf '# a note\n\nthe `**D2 —` shape, in a code span\n' > "$T/repo/docs/x-2026-11-03/note.md"
python3 "$P" check --doc "$X" > "$T/out"; check "$?" 0 "  one in a code span is prose, as autofinish reads it"
rm -f "$T/repo/docs/x-2026-11-03/note.md"

echo "check: the Receipt's shape — any heading level, a --- ends it, the bold label, an arm's row by its shape"
R3="| opus (acct-o) | m / m | — | x | ok |"; R4="| codex (acct-c) | m / m | — | x | ok |"; R5="| antigravity (acct-a) | m / m | — | x | ok |"
doc "$X" complete "$R3" "$R4" "$R5"; sed -i.bak 's/^## Receipt/### Receipt/' "$X" && rm -f "$X.bak"
python3 "$P" check --doc "$X" > "$T/out"; check "$?" 0 "a ### Receipt is the Receipt, as keel reads it"
doc "$X" complete "$R3" "$R4" "$R5"; sed -i.bak 's/^Completion: \*\*complete\*\* — test\./**Completion:** **complete** — test./' "$X" && rm -f "$X.bak"
python3 "$P" check --doc "$X" > "$T/out"; check "$?" 0 "  the bold label, \`**Completion:** **complete**\`, reads"
doc "$X" complete "| Opus 5.5, this session (the parent) | m | — | x | complete |" "$R4" "$R5"
python3 "$P" check --doc "$X" > "$T/out"; check "$?" 1 "  the parent's row (\"Opus 5.5, …\") is not the opus arm's"
has "$T/out" "no row for the council's opus arm" "  …naming the missing row"
doc "$X" complete "$R3" "$R4" "$R5"; sed -i.bak 's/^Completion: \*\*complete\*\* — test\./---\
\
Completion: **complete** — a later note./' "$X" && rm -f "$X.bak"
python3 "$P" check --doc "$X" > "$T/out"; check "$?" 1 "  a completion line after a --- is not the Receipt's"
has "$T/out" "no completion state" "  …the Receipt states none"

echo "check: nothing in the doc's folder holds a login's shape"
python3 -c 'import sys; open(sys.argv[1], "w").write("draft quoting " + "sk-" + "ant-" + "x" * 30 + "\n")' "$T/draft-tok.md"
STUB_MODE=exrefused python3 "$P" examine --doc "$X" --draft "$T/draft-tok.md" > /dev/null 2>&1; check "$?" 4 "examine with a draft holding a token's shape: stops, exit 4"
has "$REC/draft.md" "the draft is not copied here: it holds a sk-ant… token (draft-tok.md line 1)" "  the draft is not copied into the record, its line named"
check "$(grep -rl 'sk-ant-x' "$T/repo/docs/x-2026-11-03" | wc -l | tr -d ' ')" 0 "  nothing in the doc's folder holds it"
python3 -c 'import sys; open(sys.argv[1], "w").write("a probe printed " + "sk-" + "ant-" + "x" * 30 + "\n")' "$T/repo/docs/x-2026-11-03/probe.txt"
doc "$X" incomplete "$R3" "$R4" "$R5" "" "Examine: refused."
python3 "$P" check --doc "$X" > "$T/out"; check "$?" 1 "check refuses a file of the doc's folder holding a login's shape"
has "$T/out" "x-2026-11-03/probe.txt:1 holds a login's shape" "  naming it, by place, never by value"
hasnt "$T/out" "sk-ant-x" "  …and never printing it"
rm -f "$T/repo/docs/x-2026-11-03/probe.txt"
STUB_MODE=ok python3 "$P" examine --doc "$X" --draft "$T/draft.md" > /dev/null 2>&1

echo "examine again: the same papers keep their labels; one that does not answer drops the old critiques"
before=$(jget "$REC/state.json" 'sorted(d["labels"]["papers"].items())')
STUB_MODE=ok python3 "$P" examine --doc "$X" --draft "$T/draft.md" > /dev/null 2>&1
check "$(jget "$REC/state.json" 'sorted(d["labels"]["papers"].items())')" "$before" "a second examine keeps the papers' labels"
STUB_MODE=exrefused python3 "$P" examine --doc "$X" --draft "$T/draft.md" > /dev/null 2>&1
check "$(jget "$REC/state.json" 'sorted(d["labels"]["papers"].items())')/$([ -e "$REC/critiques" ] && echo kept || echo gone)/$(jget "$REC/state.json" '"critiques" in d["labels"]')" \
  "$before/gone/False" "  a refused one: the labels kept, the old critiques and their key gone"

echo "check: an examine arm that failed"
W="$T/repo/docs/w-2026-11-03.md"
STUB_MODE=ok python3 "$P" run --doc "$W" --brief "$T/brief.md" --home "$T/repo" > /dev/null 2>&1
STUB_MODE=exfail python3 "$P" examine --doc "$W" --draft "$T/draft.md" > /dev/null 2>&1
doc "$W" incomplete "| opus (acct-o) | m / m | — | x | ok |" "| codex (acct-c) | m / m | — | x | ok |" "| antigravity (acct-a) | m / m | — | x | ok |" "| codex, examine (acct-c) | m / m | — | x | ok |"
python3 "$P" check --doc "$W" > "$T/out"; check "$?" 1 "an examine row saying ok where the record says failed: fails"
has "$T/out" "the codex arm's examine row does not say failed" "  naming it"
doc "$W" incomplete "| opus (acct-o) | m / m | — | x | ok |" "| codex (acct-c) | m / m | — | x | ok |" "| antigravity (acct-a) | m / m | — | x | ok |" "| codex, examine (acct-c) | m / m | — | x | failed: F5 |"
python3 "$P" check --doc "$W" > "$T/out"; check "$?" 0 "  saying failed: passes"
doc "$W" incomplete "| codex (acct-c) | m / m | — | x | ok |" "| antigravity (acct-a) | m / m | — | x | ok |" "| opus, examine (acct-o) | m / m | — | x | ok |" "| codex, examine (acct-c) | m / m | — | x | failed: F5 |"
python3 "$P" check --doc "$W" > "$T/out"; check "$?" 1 "  an arm's examine row is not its run row"
has "$T/out" "no row for the council's opus arm" "  …naming the missing run row"
doc "$W" incomplete "| opus (acct-o) | m / m | — | x | ok |" "| codex (acct-c) | m / m | — | x | ok |" "| antigravity (acct-a) | m / m | — | x | ok |" "| codex, examine #1 (acct-c) | m / m | — | x | failed: F5 |" "| codex, examine (acct-c) | m / m | — | x | ok |"
python3 "$P" check --doc "$W" > "$T/out"; check "$?" 1 "  an earlier round's examine row saying failed does not stand for the last one's"

echo "run: an arm failed, one refused (partial)"
Y="$T/repo/docs/y-2026-11-03.md"; RY="$T/repo/docs/y-2026-11-03/council"
STUB_MODE=partial python3 "$P" run --doc "$Y" --brief "$T/brief.md" --home "$T/repo" > "$T/out" 2>&1
check "$?" 4 "stops, exit 4: never goes on past a failed arm (council-hardstop)"
has "$T/out" "codex                failed: F5: a tool the start did not allow" "  saying what each arm did, and why"
has "$T/out" "--redo codex,antigravity\` (the other arms' papers kept)" "  the fix: those two arms redone alone"
has "$T/out" "stopped: 2 failures — every asset is kept in" "  …every asset kept, the owner asked"
has "$RY/receipt.md" "| codex (acct-c) | m-codex / unknown, effort unknown | — | — | failed: F5: a tool the start did not allow |" "  the receipt names the failure"
has "$RY/receipt.md" "refused: no seatbelt here" "  …and the refusal"
has "$RY/receipt.md" "Completion: **incomplete**" "  …incomplete"
doc "$Y" complete "| opus (acct-o) | m / m | — | x | ok |" "| codex (acct-c) | m / m | — | x | ok |" "| antigravity (acct-a) | m / m | — | x | refused: no seatbelt |"
python3 "$P" check --doc "$Y" > "$T/out"; check "$?" 1 "a doc that hides the failure fails check"
has "$T/out" "the codex arm's row does not say failed" "  naming the arm"
has "$T/out" "the completion state says complete, the council's is incomplete" "  …and the completion"
has "$T/out" "examine was not run, and the Receipt does not say so" "  …and examine"
doc "$Y" "complete with limitation" "| opus (acct-o) | m / m | — | x | ok |" "| codex (acct-c) | m / m | — | x | failed: F5 |" "| antigravity (acct-a) | m / m | — | x | refused: no seatbelt |" "" "Examine: not run yet."
python3 "$P" check --doc "$Y" > "$T/out"; check "$?" 1 "complete with limitation while the council is incomplete: fails"
doc "$Y" incomplete "| opus (acct-o) | m / m | — | x | ok |" "| codex (acct-c) | m / m | — | x | failed: F5 |" "| antigravity (acct-a) | m / m | — | x | refused: no seatbelt |" "" "Examine: not run yet."
python3 "$P" check --doc "$Y" > "$T/out"; check "$?" 0 "one that says so passes"
STUB_MODE=ok python3 "$P" examine --doc "$Y" --draft "$T/draft.md" > /dev/null 2>&1
check "$(ls "$RY/papers" | tr '\n' ' ')" "A.md " "  examine: one paper"

echo "examine: refused by the council"
STUB_MODE=ok python3 "$P" run --doc "$T/repo/docs/e-2026-11-03.md" --brief "$T/brief.md" --home "$T/repo" > /dev/null 2>&1
E="$T/repo/docs/e-2026-11-03.md"; RE="$T/repo/docs/e-2026-11-03/council"
STUB_MODE=exrefused python3 "$P" examine --doc "$E" --draft "$T/draft.md" > "$T/out" 2>&1
check "$?" 4 "stops, exit 4"
has "$RE/receipt.md" "Examine: refused or failed — --draft holds a credential shape: no examiner gets it." "  the receipt says why"
check "$(ls "$RE/critiques" 2>/dev/null | wc -l | tr -d ' ')/$(ls "$RE/papers" | wc -l | tr -d ' ')" "0/3" "  no critiques; the papers for the pen all the same"
doc "$E" complete "| opus (acct-o) | m / m | — | x | ok |" "| codex (acct-c) | m / m | — | x | ok |" "| antigravity (acct-a) | m / m | — | x | ok |"
python3 "$P" check --doc "$E" > "$T/out"; check "$?" 1 "check: complete with examine refused and unsaid fails"
has "$T/out" "examine did not answer" "  naming examine"
has "$T/out" "the completion state says complete, the council's is incomplete" "  …and the completion"
doc "$E" incomplete "| opus (acct-o) | m / m | — | x | ok |" "| codex (acct-c) | m / m | — | x | ok |" "| antigravity (acct-a) | m / m | — | x | ok |" "" "Examine: refused (a draft holding a token's shape)."
python3 "$P" check --doc "$E" > "$T/out"; check "$?" 0 "  saying so, incomplete: passes"

echo "run: the council refused before any arm started"
Z="$T/repo/docs/z-2026-11-03.md"; RZ="$T/repo/docs/z-2026-11-03/council"
STUB_MODE=refused python3 "$P" run --doc "$Z" --brief "$T/brief.md" --home "$T/repo" --arms opus,codex > "$T/out" 2>&1
check "$?" 4 "stops, exit 4"
check "$(jget "$RZ/state.json" '[d["run"]["rc"], d["run"]["dir"]]')" "[2, None]" "  recorded: rc 2, no run dir"
has "$RZ/receipt.md" "| codex (—) | unknown / unknown | — | — | refused: site is a confidential scope's repo (or the registry cannot be read): no arm reads it" "  a row per arm asked, refused with the reason"
check "$(grep -c '^| [a-z]* (—)' "$RZ/receipt.md")" 2 "  …the two asked, no more"
has "$RZ/receipt.md" "Completion: **incomplete** — the council refused before any arm started" "  …incomplete"
n0=$(grep -c '^examine' "$T/calls")
STUB_MODE=ok python3 "$P" examine --doc "$Z" --draft "$T/draft.md" > "$T/out" 2>&1
check "$?" 4 "examine: stops, exit 4"
has "$T/out" "examine not run: no arm answered the run" "  not run, saying why"
has "$T/out" "a scrubbed brief in a repo outside every confidential scope" "  …and the way forward, from the council's reason (round 2 of the landing's review)"
has "$T/out" "\`principal run --again\` once" "  …then the run again, the whole run having been refused"
check "$(grep -c '^examine' "$T/calls")" "$n0" "  …council examine not called"
has "$RZ/receipt.md" "Examine: not run — no arm answered the run." "  the receipt says so"
doc "$Z" incomplete "| opus (—) | — | — | — | refused: a confidential scope |" "| codex (—) | — | — | — | refused: likewise |" "" "Examine: not run — no arm answered."
python3 "$P" check --doc "$Z" > "$T/out"; check "$?" 0 "check: the refused arms said, incomplete: passes"

echo "run: no arm answered (council's road off macOS)"
N="$T/repo/docs/n-2026-11-03.md"
STUB_MODE=noarm python3 "$P" run --doc "$N" --brief "$T/brief.md" --home "$T/repo" > "$T/out" 2>&1
check "$?" 4 "stops, exit 4, as council exits 1"
has "$T/repo/docs/n-2026-11-03/council/receipt.md" "| opus (acct-o) | m-opus / unknown, effort unknown | — | — | refused: no seatbelt here |" "  the receipt is council's, each arm refused"
STUB_MODE=ok python3 "$P" examine --doc "$N" --draft "$T/draft.md" > "$T/out" 2>&1
has "$T/out" "fix what each arm's line names" "  answered: 0 prints the ways from the run's rows: no seatbelt, fix what each names"
has "$T/out" "codex                refused: no seatbelt here" "  …each arm's state and reason above them"

echo "run: no arm answered at run time (a timeout, a failure, a refusal)"
TO="$T/repo/docs/to-2026-11-03.md"
STUB_MODE=timeout python3 "$P" run --doc "$TO" --brief "$T/brief.md" --home "$T/repo" > /dev/null 2>&1; check "$?" 4 "stops, exit 4"
STUB_MODE=ok python3 "$P" examine --doc "$TO" --draft "$T/draft.md" > "$T/out" 2>&1
has "$T/out" "opus                 timeout: claude -p did not answer in 1200 s" "  each arm's state and reason (D2-A)"
has "$T/out" "--redo opus,codex,antigravity\` (the other arms' papers kept)" "  a timeout or failure: those arms redone, never the run again"
has "$T/out" "fix what each arm's line names" "  …the refused arm's own way beside it"
STUB_MODE=crash python3 "$P" run --doc "$TO" --brief "$T/brief.md" --home "$T/repo" --again > /dev/null 2>&1
STUB_MODE=ok python3 "$P" examine --doc "$TO" --draft "$T/draft.md" > "$T/out" 2>&1
has "$T/out" "the run              ValueError: boom" "  a council that crashed: the run's reason"
has "$T/out" "\`principal run --again\` once" "  …run again"
hasnt "$T/out" "fix what each arm's line names" "  …and no preflight way, which passed"
OF="$T/repo/docs/of-2026-11-03.md"
STUB_MODE=off python3 "$P" run --doc "$OF" --brief "$T/brief.md" --home "$T/repo" > /dev/null 2>&1; check "$?" 4 "an off arm beside refused ones: stops, exit 4"
STUB_MODE=ok python3 "$P" examine --doc "$OF" --draft "$T/draft.md" > "$T/out" 2>&1
hasnt "$T/out" "opus                 off:" "  the off arm is the Receipt's stated limitation, no failure line (round 2)"
has "$T/out" "codex                refused: no seatbelt here" "  …the refused arms' are"
hasnt "$T/out" "principal run --again" "  …and no run again, which meets the off arm again (the finish review)"
check "$(ls "$T/repo/docs/n-2026-11-03/council/papers" 2>/dev/null | wc -l | tr -d ' ')" 0 "  no papers"

echo "run: a council that crashed, none installed, and an interrupted run"
C="$T/repo/docs/c-2026-11-03.md"
STUB_MODE=crash python3 "$P" run --doc "$C" --brief "$T/brief.md" --home "$T/repo" > /dev/null 2>&1; check "$?" 4 "a crash: stops, exit 4"
has "$T/repo/docs/c-2026-11-03/council/receipt.md" "refused: ValueError: boom" "  the receipt says what it said last"
PRINCIPAL_COUNCIL="$T/nothing" python3 "$P" run --doc "$T/repo/docs/m-2026-11-03.md" --brief "$T/brief.md" --home "$T/repo" > /dev/null 2>&1
check "$?" 4 "none installed: stops, exit 4"
has "$T/repo/docs/m-2026-11-03/council/receipt.md" "refused: council is not installed" "  the receipt says so"
I="$T/repo/docs/i-2026-11-03.md"; mkdir -p "$T/repo/docs/i-2026-11-03/council"; cp "$T/brief.md" "$T/repo/docs/i-2026-11-03/council/brief.md"
STUB_MODE=ok python3 "$P" run --doc "$I" --brief "$T/brief.md" --home "$T/repo" > /dev/null 2>"$T/err"
check "$?" 2 "a folder an interrupted run left: refused, never a traceback"
has "$T/err" "--again" "  naming --again"
STUB_MODE=ok python3 "$P" run --doc "$I" --brief "$T/brief.md" --home "$T/repo" --again > /dev/null 2>&1; check "$?" 0 "  --again moves it aside and runs"
check "$(jget "$T/repo/docs/i-2026-11-03/council/state.json" 'd["run"]["rc"]')" 0 "  …a fresh record"
for w in crash refused; do
  STUB_WALL=$w STUB_MODE=ok python3 "$P" run --doc "$T/repo/docs/w-2026-12-28.md" --brief "$T/brief.md" --home "$T/repo" > /dev/null 2>&1
  check "$?/$([ -e "$T/repo/docs/w-2026-12-28" ] && echo made)" "2/" "a wall check that answers $w: nothing written (council-papers-walled)"
done
check "$(python3 -c '
import sys; from importlib.machinery import SourceFileLoader as L
m = L("principal", sys.argv[1]).load_module(); m.call = lambda *a, **k: (None, "", "council did not end within 120 s")
print(m.main(["run", "--doc", sys.argv[2], "--brief", sys.argv[3], "--home", "/x"]))' "$P" "$T/repo/docs/w-2026-12-28.md" "$T/brief.md" 2>/dev/null)/$([ -e "$T/repo/docs/w-2026-12-28" ] && echo made)" "2/" "  one that does not end: the same"
STUB_WALL=refused STUB_MODE=ok python3 "$P" run --check --doc "$T/repo/docs/w-2026-12-28.md" --brief "$T/brief.md" --home "$T/repo" > "$T/out" 2>&1
check "$?/$(grep -c 'go on' "$T/out")/$(grep -c 'spawn nothing' "$T/out")" "3/0/1" "  run --check, its arms ready: the wall's refusal stops the preflight before any go on"
STUB_WALL=old STUB_MODE=ok python3 "$P" run --doc "$T/repo/docs/w-2026-12-28.md" --brief "$T/brief.md" --home "$T/repo" > /dev/null 2>&1
check "$?" 0 "  an older wharf's council, which has no such verb: as before"
check "$(python3 -c '
import sys; from importlib.machinery import SourceFileLoader as L
m = L("principal", sys.argv[1]).load_module(); m.wall = lambda a: None; m.call = lambda *a, **k: (_ for _ in ()).throw(KeyboardInterrupt)
try: m.main(["run", "--doc", sys.argv[2], "--brief", sys.argv[3], "--home", "/x"])
except KeyboardInterrupt: pass
import json; print(json.load(open(sys.argv[4]))["run"]["why"])' "$P" "$T/repo/docs/k-2026-11-03.md" "$T/brief.md" "$T/repo/docs/k-2026-11-03/council/state.json")" \
  "interrupted: \`principal run\` did not finish" "  a run interrupted mid-council leaves a record saying so"

echo "a paper holding a token's shape is not written into the repo"
L="$T/repo/docs/l-2026-11-03.md"; RL="$T/repo/docs/l-2026-11-03/council"
STUB_MODE=leak python3 "$P" run --doc "$L" --brief "$T/brief.md" --home "$T/repo" > /dev/null 2>&1; check "$?" 0 "exits 0"
STUB_MODE=ok python3 "$P" examine --doc "$L" --draft "$T/draft.md" > /dev/null 2>&1
check "$(ls "$RL/papers" | wc -l | tr -d ' ')" 2 "  two papers, the third left out"
check "$(grep -rl 'sk-ant-' "$RL" | wc -l | tr -d ' ')" 0 "  nothing in the record holds it"
has "$RL/receipt.md" "Not handed to the pen: codex (holds a sk-ant… token (codex.md line 10))" "  the receipt says which, by kind, file and line"

echo "the hard stop and its resume (council-hardstop): a held paper, an arm redone, an examiner re-run"
n0=$(grep -c '^examine' "$T/calls")
STUB_MODE=ok python3 "$P" examine --doc "$L" --draft "$T/draft.md" > "$T/out" 2>&1
check "$?" 4 "a paper held back: examine stops, exit 4"
check "$(grep -c '^examine' "$T/calls")" "$n0" "  …before the agreement round: council examine not called"
has "$T/out" "codex                paper held: holds a sk-ant… token (codex.md line 10)" "  naming the file and line, never the value"
hasnt "$T/out" "sk-ant-x" "  …the value never printed"
has "$T/out" "--redo codex\`: the arm's prompt forbids credential shapes" "  the fix: that arm's design redone alone"
check "$(ls "$RL/papers" | wc -l | tr -d ' ')/$([ -s "$RL/draft.md" ] && echo draft)" "2/draft" "  …the two papers and the draft kept"
python3 "$P" run --doc "$L" --redo codex --again > /dev/null 2>&1; check "$?" 2 "  --redo with --again: a usage error"
python3 "$P" run --doc "$L" --redo nope > /dev/null 2>&1; check "$?" 2 "  --redo naming an arm the run was not asked for: a usage error"
STUB_MODE=redofail python3 "$P" run --doc "$L" --redo codex > "$T/out" 2>&1
check "$?" 4 "a redo that fails again: stops, exit 4"
has "$T/out" "codex                failed: still broken" "  …naming it"
STUB_MODE=ok python3 "$P" run --doc "$L" --redo codex > "$T/out" 2>&1
check "$?" 0 "the arm redone: exits 0"
has "$T/calls" "redo --run " "  council redo, into the same run"
check "$(jget "$RL/state.json" '[x["arms"] for x in d["run"]["redos"]]')" "[['codex'], ['codex']]" "  each redo recorded"
STUB_MODE=ok python3 "$P" examine --doc "$L" --draft "$T/draft.md" > "$T/out" 2>&1
check "$?" 0 "examine after the redo: exits 0"
check "$(ls "$RL/papers" | wc -l | tr -d ' ')/$(ls "$RL/critiques" | wc -l | tr -d ' ')" "3/3" "  three papers, three critiques"
check "$(jget "$RL/state.json" 'sorted(d["labels"]["papers"].items())' | grep -c codex)/$(jget "$RL/state.json" 'sorted(d["labels"]["papers"])')" \
  "1/['A', 'B', 'C']" "  a new arm set: every paper relabelled, A to C (the landing review: a free label named the redone arm)"
has "$RL/papers/$(jget "$RL/state.json" '[l for l, a in d["labels"]["papers"].items() if a == "codex"][0]').md" "codex's paper, redone" "  …holding the redone paper"
V="$T/repo/docs/v-2026-12-05.md"; RV="$T/repo/docs/v-2026-12-05/council"
STUB_MODE=ok python3 "$P" run --doc "$V" --brief "$T/brief.md" --home "$T/repo" > /dev/null 2>&1
STUB_MODE=exfail python3 "$P" examine --doc "$V" --draft "$T/draft.md" > "$T/out" 2>&1
check "$?" 4 "an examiner that failed: stops, exit 4"
has "$T/out" "codex                examine failed: F5 broke" "  …naming it"
has "$T/out" "--draft $RV/draft.md --arms codex\` (the other critiques kept; the same draft)" \
  "  the fix: that examiner alone, on the record's draft, which outlives the head's scratch one (the fix round's review)"
check "$(jget "$RV/state.json" 'sorted(d["labels"]["critiques"].values())')" "['antigravity', 'opus']" "  …the two critiques that answered kept"
STUB_MODE=ok python3 "$P" examine --doc "$V" --draft "$T/draft.md" --arms codex > "$T/out" 2>&1
check "$?" 0 "examine --arms codex: exits 0"
has "$T/calls" "draft.md --json --arms codex" "  council examine --arms, that examiner alone"
check "$(ls "$RV/critiques" | wc -l | tr -d ' ')" 3 "  three critiques now"
check "$(jget "$RV/state.json" 'sorted(d["labels"]["critiques"].values())')" "['antigravity', 'codex', 'opus']" \
  "  the kept critiques and the re-run one, under one key"
cat > "$T/labels.py" <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("principal_labels", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("principal_labels", ld)); ld.exec_module(m)
keep = {"A": "claude", "B": "gemini"}
same = m.keep_labels(keep, ["claude", "gemini"]) == keep
seen = {[l for l, a in m.keep_labels(keep, ["claude", "codex", "gemini"]).items() if a == "codex"][0] for _ in range(200)}
print(same, sorted(seen))
PY
check "$(python3 "$T/labels.py" "$P")" "True ['A', 'B', 'C']" \
  "keep_labels: the same arms keep their key; an added arm reshuffles every label, so its label names nothing (the landing review)"
cat > "$T/endonce.py" <<'PY'
import importlib.machinery, importlib.util, subprocess, sys
ld = importlib.machinery.SourceFileLoader("principal_endonce", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("principal_endonce", ld)); ld.exec_module(m)
class Stuck:   # a council stuck in the kernel: never answers, never ends
    pid = 999999; returncode = None
    def __init__(self, *a, **k): pass
    def communicate(self, timeout=None): raise subprocess.TimeoutExpired("council", timeout)
calls = []
m.subprocess.Popen = Stuck
m.end_child = lambda p: calls.append(p) or ""
print(m.call(["council"], 1)[0], len(calls))
PY
check "$(python3 "$T/endonce.py" "$P")" "None 1" "call: a council that outlives its end is ended once, never waited on twice (the landing review)"
cat > "$T/endstop.py" <<'PY'
import importlib.machinery, importlib.util, os, signal, subprocess, sys, time
ld = importlib.machinery.SourceFileLoader("principal_endstop", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("principal_endstop", ld)); ld.exec_module(m)
log = []
class Slow:   # past its bound, then a stop lands while end_child waits for the TERMed council
    pid = 999999; returncode = None
    def __init__(self, *a, **k): self.n = 0
    def terminate(self): log.append("TERM")
    def wait(self, timeout=None): log.append("wait"); return 0
    def communicate(self, timeout=None):
        self.n += 1
        if self.n == 1:
            raise subprocess.TimeoutExpired("council", timeout)
        os.kill(os.getpid(), signal.SIGTERM); time.sleep(0.2)
        raise subprocess.TimeoutExpired("council", timeout)
m.subprocess.Popen = Slow
m.os.killpg = lambda pid, sig: log.append("killpg %d" % sig)
m.stop_signals()
try:
    print(m.call(["council"], 1)[0], m.STOP["sig"], "killpg 9" in log)
except m.Stopped:
    print("Stopped", log)
PY
check "$(python3 "$T/endstop.py" "$P")" "None 15 True" "call: a stop during the timeout's end wait is noted, and the end still waits and kills (the landing review's round 2)"
python3 "$P" examine --doc "$X" --draft "$T/draft.md" --arms , > /dev/null 2>&1; check "$?" 2 "  --arms naming no arm: a usage error"

echo "the build review's round 1: a refused re-run keeps the critiques, council's word on a redo, the preflight of a redo"
STUB_MODE=exrefused python3 "$P" examine --doc "$V" --draft "$T/draft.md" --arms codex > "$T/out" 2>&1
check "$?" 4 "examine --arms that council refuses whole: stops, exit 4"
check "$(ls "$RV/critiques" | wc -l | tr -d ' ')/$(jget "$RV/state.json" 'sorted(d["labels"]["critiques"].values())')/$(jget "$RV/state.json" 'd["examine"]["rc"]')" \
  "3/['antigravity', 'codex', 'opus']/0" "  …the kept critiques, their labels and the round's record stand"
has "$T/out" "examine --arms       --draft holds a credential shape" "  …saying council's own word"
python3 "$P" examine --doc "$V" --draft "$T/draft.md" --arms gemini > "$T/out" 2>&1; check "$?" 2 "  --arms naming an arm that did not answer: a usage error, council never asked"
has "$T/out" "which did not answer the run" "  …saying so"
RD="$T/repo/docs/rd-2026-12-05.md"
STUB_MODE=partial python3 "$P" run --doc "$RD" --brief "$T/brief.md" --home "$T/repo" > /dev/null 2>&1
STUB_MODE=redorefused python3 "$P" run --doc "$RD" --redo codex > "$T/out" 2>&1
check "$?" 4 "a redo council refuses whole: stops, exit 4"
has "$T/out" "the redo             site is a confidential scope's repo since the run" "  …saying council's own word first"
STUB_MODE=redocheckfail python3 "$P" run --doc "$RD" --redo codex --check > "$T/out" 2>&1
check "$?" 3 "run --redo --check, an arm that would not start: exit 3, spawn nothing"
has "$T/out" "its login acct-c has used up its five_hour window" "  …each arm's line"
STUB_MODE=ok python3 "$P" run --doc "$RD" --redo codex --check > /dev/null 2>&1; check "$?" 0 "  …and exit 0 when each would start"
STUB_MODE=offonly python3 "$P" run --doc "$T/repo/docs/off1-2026-12-05.md" --brief "$T/brief.md" --home "$T/repo" --check > "$T/out" 2>&1
check "$?" 0 "run --check with an arm the gate table turns off: no stop, the Receipt's stated limitation (round 2)"
has "$T/out" "off: antigravity, the Receipt's stated limitation" "  …said so"
STUB_MODE=redocheckcrash python3 "$P" run --doc "$RD" --redo codex --check > "$T/out" 2>&1
check "$?" 3 "  a redo check that crashed: exit 3, never read as an arm refused"
has "$T/out" "could not judge (KeyError: 'x')" "  …saying it could not judge"
python3 "$P" run --doc "$RD" --redo codex --brief "$T/brief.md" > "$T/out" 2>&1; check "$?" 2 "  --redo with --brief: a usage error, the recorded brief is what it redoes"
RO="$T/repo/docs/ro-2026-12-06.md"
STUB_MODE=off python3 "$P" run --doc "$RO" --brief "$T/brief.md" --home "$T/repo" > /dev/null 2>&1
STUB_MODE=ok python3 "$P" run --doc "$RO" --redo codex,antigravity > "$T/out" 2>&1
check "$?" 0 "a redo beside an arm the gate table turned off: exits 0"
has "$T/out" "answered: 2 of 3; off: opus, the Receipt's stated limitation" "  …counting the arms that answered (the fix round's review)"
STUB_MODE=exrefused python3 "$P" examine --doc "$RO" --draft "$T/draft.md" > /dev/null 2>&1; check "$?" 4 "an examine council refuses whole"
STUB_MODE=ok python3 "$P" run --doc "$RO" --redo codex > /dev/null 2>&1
check "$?" 0 "  a redo after it: exits 0, as council's own record holds no examine (the fix round's review)"
STUB_MODE=ok python3 "$P" examine --doc "$RO" --draft "$T/draft.md" > /dev/null 2>&1
STUB_MODE=ok python3 "$P" run --doc "$RO" --redo codex > "$T/out" 2>&1; check "$?" 2 "  …refused once an examine read the papers"
has "$T/out" "resume the examine (\`principal examine --doc $RO --draft $T/repo/docs/ro-2026-12-06/council/draft.md\`)" \
  "  …naming the record's draft"
check "$(grep '^examine ' "$T/calls" | tail -1 | grep -c -- "--draft-from $T/draft.md")" 1 \
  "an examine hands council where its draft came from, judged as the draft is (the fix round's review)"

echo "round 2: council examines the draft the record keeps, byte for byte"
DD="$T/repo/docs/dd-2026-12-05.md"
STUB_MODE=ok python3 "$P" run --doc "$DD" --brief "$T/brief.md" --home "$T/repo" > /dev/null 2>&1
printf '# a draft\n\n**D1 — Which?** pick A\n➤ Answer:\n- [ ] probe it\n' > "$T/draft-d.md"
STUB_MODE=exfail python3 "$P" examine --doc "$DD" --draft "$T/draft-d.md" > /dev/null 2>&1; check "$?" 4 "an examine with a failed examiner, of a draft holding a D-item"
check "$(cmp -s "$T/runs/examine-draft.txt" "$T/repo/docs/dd-2026-12-05/council/draft.md" && echo same || echo differs)" same "  council read the record's (defanged) copy, byte for byte"
check "$(grep '^examine ' "$T/calls" | tail -1 | grep -c -- "--draft $T/repo/docs/dd-2026-12-05/council/draft.md ")" 1 \
  "  …by the record's own path, which council's fences judge where it lies (the fix round's review: never a temp copy)"
cp "$T/repo/docs/dd-2026-12-05/council/draft.md" "$T/dd-kept.md"
printf 'another draft\n' > "$T/draft-other.md"
python3 "$P" examine --doc "$DD" --draft "$T/draft-other.md" --arms codex > "$T/out" 2>&1; check "$?" 2 "  --arms with another draft: a usage error"
check "$(cmp -s "$T/dd-kept.md" "$T/repo/docs/dd-2026-12-05/council/draft.md" && echo kept || echo overwritten)" kept "  …the recorded draft untouched"
STUB_MODE=ok python3 "$P" examine --doc "$DD" --draft "$T/repo/docs/dd-2026-12-05/council/draft.md" --arms codex > /dev/null 2>&1
check "$?" 0 "  --arms from the record's draft.md: resumes"
check "$(cmp -s "$T/runs/examine-draft.txt" "$T/dd-kept.md" && echo same || echo differs)" same "  …council handed the same bytes again"
DDRUN=$(jget "$T/repo/docs/dd-2026-12-05/council/state.json" 'd["run"]["dir"]')
STUB_MODE=ok "$T/council" examine --run "$DDRUN" --draft "$T/draft-d.md" --arms codex --json > "$T/out" 2>&1
check "$?" 2 "  (the raw draft, defang's input, through council's real examine_again: refused, its sha256 differs)"
has "$T/out" "its sha256 differs" "  …in council's own words"
DDREC="$T/repo/docs/dd-2026-12-05/council"
python3 "$P" examine --doc "$DD" --draft "$T/draft-tok.md" --arms codex > "$T/out" 2>&1
check "$?" 2 "  --arms with a draft holding a token's shape: a usage error before any write (the fix round's review)"
check "$(cmp -s "$T/dd-kept.md" "$DDREC/draft.md" && echo kept || echo overwritten)" kept "  …the kept critiques' draft untouched"
ncrit=$(ls "$DDREC/critiques" | wc -l | tr -d ' ')
PRINCIPAL_COUNCIL="$T/nothing" python3 "$P" examine --doc "$DD" --draft "$DDREC/draft.md" --arms codex > "$T/out" 2>&1
check "$?" 4 "  --arms where council is not installed: stops, exit 4"
check "$(ls "$DDREC/critiques" | wc -l | tr -d ' ')/$(jget "$DDREC/state.json" 'd["examine"]["rc"]')" "$ncrit/0" \
  "  …the kept critiques and the round's record stand (the fix round's review)"
python3 "$P" keep --doc "$DD" --draft "$T/draft-other.md" > "$T/out" 2>&1
check "$?" 2 "keep after an examine read the record's draft: a usage error (the fix round's review)"
check "$(cmp -s "$T/dd-kept.md" "$DDREC/draft.md" && echo kept || echo overwritten)" kept "  …the draft the critiques read untouched"
cat > "$T/stopped.py" <<'PY'
import contextlib, importlib.machinery, importlib.util, io, json, os, sys, types
ld = importlib.machinery.SourceFileLoader("principal_stop", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("principal_stop", ld)); ld.exec_module(m)
T = sys.argv[2]; run = os.path.join(T, "stoprun"); rec = os.path.join(T, "stoprec")
os.makedirs(run, exist_ok=True); os.makedirs(rec, exist_ok=True)
# council's run.json after examine #1 (every row ok), untouched: the second examine's council never started
json.dump({"examines": 1, "examine_n": 1, "arms": {"opus": {"state": "ok"}, "codex": {"state": "ok"}},
           "examine": {"opus": {"state": "ok", "paper": "x"}, "codex": {"state": "ok", "paper": "y"}}},
          open(os.path.join(run, "run.json"), "w"))
took = []
m.take_critiques = lambda rec, st, state, scan: took.append(1)
m.write_receipt = lambda rec, st: []
m.STOP["sig"] = 15
a = types.SimpleNamespace(doc=os.path.join(T, "stopdoc.md"), draft="/new/draft.md", approved=None)
out = []
for again in (None, ["codex"], None):
    if len(out) == 2:
        # council took examine #2's number, then was killed before it saved any rows (its two saves): still #1's rows
        d = json.load(open(os.path.join(run, "run.json"))); d["examines"] = 2
        json.dump(d, open(os.path.join(run, "run.json"), "w"))
    prev = {"rc": 0, "draft": "/old/draft.md"}
    st = {"run": {"dir": run, "arms": ["opus", "codex"]}, "examine": dict(prev), "labels": {"critiques": {"A": "opus"}},
          "left": {}}
    open(os.path.join(rec, "draft.md"), "w").write("draft v2")   # a whole examine wrote its new draft
    try:
        m.call(["true"], 10)
    except m.Stopped as e:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = m.examine_stopped(a, rec, st, {"draft": "/new/draft.md"}, st["run"], None, e, again or ["opus", "codex"],
                                   1, prev, again, None if again else {"text": "draft v1", "from": "/old/draft.md"})
        out.append("%s %s %s %s %s" % (rc, st["examine"].get("rc"), st["examine"].get("draft"), "principal examine" in buf.getvalue(),
                                       open(os.path.join(rec, "draft.md")).read()))
import signal
signal.signal(signal.SIGHUP, signal.SIG_IGN)
m.stop_signals()
print(" | ".join(out), len(took), signal.getsignal(signal.SIGHUP) is signal.SIG_IGN, signal.getsignal(signal.SIGTERM) is m._on_stop)
PY
check "$(python3 "$T/stopped.py" "$P" "$T" 2>/dev/null)" \
  "143 None /new/draft.md True draft v1 | 143 0 /old/draft.md True draft v2 | 143 None /new/draft.md True draft v1 0 True True" \
  "a stop before council started, or after it took a number and saved no rows: no earlier examine's rows read as this one's, the kept critiques' draft put back; an --arms re-run keeps the kept record; nohup's HUP stays ignored (the fix round's review)"
has "$T/calls" "redo --run " "  (council redo --check asked)"

echo "council-hardstop-fix2: the record's draft.md, its origin and the resume lines"
H2="$T/repo/docs/h2-2026-12-06.md"; H2REC="$T/repo/docs/h2-2026-12-06/council"
STUB_MODE=ok python3 "$P" run --doc "$H2" --brief "$T/brief.md" --home "$T/repo" > /dev/null 2>&1
cp "$T/draft-tok.md" "$H2REC/draft.md"; nex=$(grep -c '^examine ' "$T/calls")
STUB_MODE=ok python3 "$P" examine --doc "$H2" --draft "$H2REC/draft.md" > "$T/out" 2>&1
check "$?" 4 "examine --draft the record's own draft.md holding a token's shape: stops, exit 4"
has "$H2REC/draft.md" "the draft is not copied here: it holds a sk-ant… token (draft.md line 1)" \
  "  …the note written over it, as main wrote it, never the token left in the repo"
check "$(grep -c '^examine ' "$T/calls")" "$nex" "  …council never asked: it would examine the note"
has "$T/out" "it would go to every examiner's vendor" "  …saying council's own refusal"
has "$T/out" "--draft '<the draft, written again without the credential>'" "  …its fix line never names the note as a draft"
STUB_MODE=ok python3 "$P" examine --doc "$H2" --draft "$H2REC/draft.md" > "$T/out" 2>&1
check "$?/$(grep -c '^examine ' "$T/calls")" "2/$nex" "  examining the note: a usage error, council never asked (its review: the note went to every examiner, exit 0)"
python3 "$P" keep --doc "$H2" --draft "$H2REC/draft.md" > /dev/null 2>&1; check "$?" 2 "  keep of the note: a usage error"
K5="$T/repo/docs/k5-2026-12-06.md"; K5REC="$T/repo/docs/k5-2026-12-06/council"
STUB_MODE=ok python3 "$P" run --doc "$K5" --brief "$T/brief.md" --home "$T/repo" > /dev/null 2>&1
printf '# draft one\n' > "$T/k5d1.md"; printf '# draft two\n' > "$T/k5d2.md"; printf '# draft three\n' > "$T/k5d3.md"
STUB_MODE=ok python3 "$P" examine --doc "$K5" --draft "$T/k5d1.md" > /dev/null 2>&1; check "$?" 0 "keep after a skipped examine: examine 1 answers"
K5RUN=$(jget "$K5REC/state.json" 'd["run"]["dir"]'); mv "$K5RUN/codex.md" "$K5RUN/codex.md.gone"
STUB_MODE=ok python3 "$P" examine --doc "$K5" --draft "$T/k5d2.md" > /dev/null 2>&1
check "$?/$(jget "$K5REC/state.json" 'd["examine"].get("skipped")')/$(cat "$K5REC/draft.md")" "4/True/# draft one" \
  "  a whole examine the hard stop skipped (a paper gone): the critiques and their draft kept"
python3 "$P" keep --doc "$K5" --draft "$T/k5d3.md" > "$T/out" 2>&1
check "$?/$(cat "$K5REC/draft.md")" "2/# draft one" "  keep then refuses: the kept critiques read draft.md (council-hardstop-fix2's review)"
mv "$K5RUN/codex.md.gone" "$K5RUN/codex.md"
cat > "$T/origin.py" <<'PY'
import importlib.machinery, importlib.util, json, os, sys, types
ld = importlib.machinery.SourceFileLoader("principal_origin", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("principal_origin", ld)); ld.exec_module(m)
T = sys.argv[2]; rec = os.path.join(T, "orec"); os.makedirs(rec, exist_ok=True)
dmd = os.path.join(rec, "draft.md")
def put(name, text):
    path = os.path.join(T, name); open(path, "w").write(text); return path
x, y, z = put("o-x.md", "draft X\n"), put("o-y.md", "draft Y\n"), put("o-z.md", "draft Z\n")
ns = lambda d: types.SimpleNamespace(draft=d, doc=os.path.join(T, "odoc.md"))
out = []
st = {}
# an examine of X writes draft.md (its origin X); `keep`'s write of Y, as cmd_keep does, replaces both
m.record_draft(ns(x), rec, st, "draft X\n", [], None)
out.append(os.path.basename(m.draft_origin(ns(dmd), rec, st)))
open(dmd, "w").write(m.defang("draft Y\n")); st["draft_md_from"] = y; st["examine"] = {"draft_from": x, "skipped": True}
out.append(os.path.basename(m.draft_origin(ns(dmd), rec, st)))
# a whole examine of Z writes draft.md, then put_back restores Y's text: Y's origin with it
old = m.record_draft(ns(z), rec, st, "draft Z\n", [], None)
out.append(os.path.basename(st["draft_md_from"]))
m.put_back(rec, st, old)
out.append("%s %s" % (open(dmd).read().strip(), os.path.basename(m.draft_origin(ns(dmd), rec, st))))
# the record copy alone, no origin written: council judges the copy alone
out.append(str(m.draft_origin(ns(dmd), rec, {})))
# a whole examine's resume line: draft.md holding the given text names it, though the head's scratch draft is gone
gone = os.path.join(T, "gone", "draft.md")
a = types.SimpleNamespace(doc=os.path.join(T, "odoc.md"), draft=gone, draft_text="draft Y\n", approved=None)
m.folder = lambda doc: rec
out.append(str(m.examine_line(a, {}) == "`principal examine --doc %s --draft %s`" % (a.doc, dmd)))
# …and the draft given where draft.md holds another text (the older one put_back restored)
a.draft_text = "draft W\n"
out.append(str(gone in m.examine_line(a, {})))
# the examine_failures fix line of a whole examine council refused
a.draft_text = "draft Y\n"
buf = []
m.stop_here = lambda rec_, lines, fixes: buf.extend(fixes) or 4
m.examine_failures(a, rec, {"labels": {}, "left": {}}, {"rc": 1, "why": "council exited 1"}, {}, ["opus"])
out.append(str(any(dmd in f and gone not in f for f in buf)))
print(" | ".join(out))
PY
check "$(python3 "$T/origin.py" "$P" "$T" 2>&1)" "o-x.md | o-y.md | o-z.md | draft Y o-y.md | None | True | True | True" \
  "draft.md's origin is whatever last wrote it (an examine, keep, put_back); a whole examine's resume names draft.md where it holds the given text (council-hardstop-fix2)"
G2="$T/repo/docs/g2-2026-12-05.md"
STUB_MODE=partial python3 "$P" run --doc "$G2" --brief "$T/brief.md" --home "$T/repo" --approved google=yes > "$T/out" 2>&1
has "$T/out" "with the owner's \`--approved VENDOR=QUOTE\` again (a guarded home)" "a guarded home's fix names the owner's quotes again"
python3 "$P" keep --doc "$G2" --draft "$T/draft.md" > "$T/out" 2>&1; check "$?" 0 "keep: the blind draft into the record"
check "$(cmp -s "$T/repo/docs/g2-2026-12-05/council/draft.md" "$T/draft.md" && echo same || echo defanged)/$(jget "$T/repo/docs/g2-2026-12-05/council/state.json" '"from" in d["draft_kept"]')" \
  "$(python3 -c 'import sys; t = open(sys.argv[1]).read(); print("same" if "Answer" not in t and "[ ]" not in t else "defanged")' "$T/draft.md")/True" "  …as examine writes it, recorded"
python3 "$P" keep --doc "$G2" --draft "$T/draft-tok.md" > "$T/out" 2>&1; check "$?" 2 "  a draft holding a credential's shape: refused"
has "$T/out" "draft-tok.md line 1" "  …naming its line"

echo "a stop: principal forwards it, council ends its arms, the record says so"
S="$T/repo/docs/s-2026-12-05.md"; rm -f "$T/runs/hang.pid" "$T/runs/hang.term"
STUB_MODE=hang python3 "$P" run --doc "$S" --brief "$T/brief.md" --home "$T/repo" > "$T/out" 2>&1 &
pp=$!
for _ in $(seq 1 100); do [ -s "$T/runs/hang.pid" ] && break; sleep 0.1; done
kill -TERM "$pp"; wait "$pp"; rc=$?
check "$rc" 143 "principal run stopped by TERM: exits 128 + 15"
check "$(cat "$T/runs/hang.term" 2>/dev/null)" 15 "  …council got TERM from it, its own stop's signal"
hp=$(cat "$T/runs/hang.pid" 2>/dev/null); sleep 0.2
check "$(kill -0 "$hp" 2>/dev/null && echo alive || echo gone)" gone "  …and is gone: nothing it started outlives the run"
has "$T/repo/docs/s-2026-12-05/council/state.json" "stopped by signal 15: council ended every arm it started" "  the record says it was stopped"
check "$(jget "$T/repo/docs/s-2026-12-05/council/state.json" 'd["run"]["dir"].split("/")[-1][:9]')" "run-hang-" "  …and keeps council's run dir, which it printed as it ended"
has "$T/out" "--redo codex,antigravity" "  …so the stopped arms' redo is printed"
STUB_MODE=ok python3 "$P" run --doc "$S" --redo codex,antigravity > /dev/null 2>&1; check "$?" 0 "  …and resumes the stopped run"

echo "an unattended caller: \$PRINCIPAL_COUNCIL is refused (council's own override rule); a row's 'timed out'"
check "$(python3 -c '
import os, sys; from importlib.machinery import SourceFileLoader as L
m = L("principal", sys.argv[1]).load_module()
os.environ["REGATTA_UNATTENDED"] = "1"; u = m.council_path()
os.environ.pop("REGATTA_UNATTENDED"); a = m.council_path()
print(u != os.environ["PRINCIPAL_COUNCIL"], a == os.environ["PRINCIPAL_COUNCIL"])' "$P")" "True True" \
  "  unattended: the override is not the council; attended: it is"
check "$(python3 -c '
import re, sys; from importlib.machinery import SourceFileLoader as L
m = L("principal", sys.argv[1]).load_module()
print(bool(re.search(m.said("timeout"), "| codex (a) | x | timed out after 1200 s |", re.I)),
      bool(re.search(m.said("timeout"), "| codex (a) | x | timeout |", re.I)),
      bool(re.search(m.said("refused"), "| codex (a) | x | ok |", re.I)))' "$P")" "True True False" \
  "  a row saying 'timed out' says the record's timeout, as keel reads it"

echo "examine with the run dir gone (a restart, another host): answered unknown, never 0 (round 2)"
G="$T/repo/docs/g-2026-11-17.md"
STUB_MODE=ok python3 "$P" run --doc "$G" --brief "$T/brief.md" --home "$T/repo" > /dev/null 2>&1
GRUN=$(jget "$T/repo/docs/g-2026-11-17/council/state.json" 'd["run"]["dir"]'); mv "$GRUN" "$GRUN.gone"
STUB_MODE=ok python3 "$P" examine --doc "$G" --draft "$T/draft.md" > "$T/out" 2>&1; check "$?" 4 "stops, exit 4"
has "$T/out" "answered: unknown — the run dir" "  answered unknown"
hasnt "$T/out" "no arm answered" "  …never 'no arm answered'"
mv "$GRUN.gone" "$GRUN"

echo "usage"
python3 "$P" run --doc "$T/none/x.md" --brief "$T/brief.md" --home "$T/repo" >/dev/null 2>&1; check "$?" 2 "a doc whose folder does not exist: 2"
python3 "$P" examine --doc "$T/repo/docs/q-2026-11-03.md" --draft "$T/draft.md" >/dev/null 2>&1; check "$?" 2 "examine with no record: 2"
python3 "$P" check --doc "$T/repo/docs/q-2026-11-03.md" >/dev/null 2>&1; check "$?" 2 "check with no record: 2"
python3 "$P" >/dev/null 2>&1; check "$?" 2 "no verb: 2"
STUB_MODE=ok python3 "$P" run --doc "$X" --brief "$T/brief.md" --home "$T/repo" --again >/dev/null 2>&1; check "$?" 0 "--again: a fresh record"
check "$(ls -d "$T/repo/docs/x-2026-11-03/council-"* | wc -l | tr -d ' ')" 1 "  the old one moved aside"
for _ in 1 2; do PRINCIPAL_COUNCIL="$T/nothing" python3 "$P" run --doc "$X" --brief "$T/brief.md" --home "$T/repo" --again >/dev/null 2>&1; [ "$?" = 4 ] || echo bad; done > "$T/out"
check "$(cat "$T/out")/$(ls -d "$T/repo/docs/x-2026-11-03/council-"* | wc -l | tr -d ' ')" "/3" "  --again twice in a second: each old record aside under its own name"

if [ "$fails" = 0 ]; then echo "principal: all passed"; else echo "principal: $fails failed"; fi
[ "$fails" = 0 ]
