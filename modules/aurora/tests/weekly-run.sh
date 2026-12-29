#!/usr/bin/env bash
# The proof by cycle and weekly-run's use of it (evolve-any-node S1): one pass a week for a scope, whichever host runs it.
# Other hosts' passes (`beta`, `gamma`) are written straight onto the origins (put.py), so this host's clones are behind until
# a proof fetches. `fleet` is open (anchor fleet-knowledge), `seal` confidential, `atlas` keeps its Evolve records in the
# vault. The week under test is 2026-W10: Monday 2 March to Sunday 8 March 2026. No network, no `claude`, no real repo.
#   bash modules/aurora/tests/weekly-run.sh
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
set -u
D="$(cd "$(dirname "$0")/.." && pwd -P)"
S="$D/bin/scope-pass"; W="$D/bin/weekly-run"; E="$D/bin/evolve"
T="$(mktemp -d)" && [ -n "$T" ] && T="$(cd "$T" && pwd -P)" || exit 2
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
trap 'rm -rf "$T"' EXIT
for v in $(env | sed -nE 's/^((REGATTA|CLAUDE|ATLAS|WEEKLY|AURORA|EVOLVE|SCOPE_PASS|DISPATCH|GATE_|HARNESS|SOUNDINGS|USAGE)[A-Za-z0-9_]*)=.*/\1/p'); do unset "$v"; done
export HOME="$T/u" REGATTA_CONFIG="$T/config" ACCOUNTS_FILE="$T/no-accounts.json" CLAUDE_REPOS_JSON="$T/repos.json" \
       WEEKLY_LOG_DIR="$T/logs" SCOPE_PASS_COMMIT="$T/kc" SCOPE_PASS_PR="$T/pr" GIT_CONFIG_GLOBAL="$T/gitconfig" \
       EVOLVE_STATE="$T/state" GATE_ACCOUNT="" PYTHONDONTWRITEBYTECODE=1
# the days below are read again by the tools: check.sh pins a zone where it is midday; run alone, never start in a day's last minutes
while [ "$(date +%H%M)" -ge 2357 ]; do sleep 5; done
fails=0
P="$T/u/projects"; V="$P/vault"; O="$T/origins"
mkdir -p "$P" "$O" "$T/u/.claude/projects" "$(cfg_own atlas)" "$(cfg_own aurora/scopes)" "$(cfg_own regatta)" "$(cfg_own sextant)"
printf '[user]\n\tname = t\n\temail = t@example.invalid\n[init]\n\tdefaultBranch = main\n[maintenance]\n\tauto = false\n' > "$GIT_CONFIG_GLOBAL"
host=$(python3 -c "import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.host_name())" "$D/../regatta/hooks")
printf '%s\n' "$host" > "$(cfg_own aurora/host)"
printf 'vlt\n%s\n' "$V" > "$(cfg_own atlas/vault)"; printf 'layer\n%s\n' "$P/layer" > "$(cfg_own atlas/layer)"
printf '{"goals": [{"id": "g1"}]}\n' > "$(cfg_own sextant/north-star.json)"
cat > "$CLAUDE_REPOS_JSON" <<'J'
{"repos": {"layer": {}, "fleet-knowledge": {}, "seal-knowledge": {}},
 "scopes": {"fleet": {"repos": ["fleet-knowledge"]}, "atlas": {"repos": ["layer"]},
            "seal": {"repos": ["seal-knowledge"], "confidential": true}}}
J
printf '#!/bin/sh\nshift; shift; m=$1; shift\ngit add -- "$@" && { git diff --cached --quiet || git commit -qm "$m"; } && { [ -n "${KC_UNSENT:-}" ] || git push -q origin main; }\n' > "$T/kc"
printf '#!/bin/sh\necho "$1" >> "%s/pr.log"\ncat "%s/pr-says" 2>/dev/null || echo "ready https://example.invalid/pr/1"\n' "$T" "$T" > "$T/pr"
# a git and a python3 to put first on PATH: `$T/on-git <args>` runs before each git, and python3 says a line on stderr first
mkdir "$T/gitdir" "$T/pydir"
printf '#!/bin/sh\n. "%s/on-git"\nexec "%s" "$@"\n' "$T" "$(command -v git)" > "$T/gitdir/git"
printf '#!/bin/sh\necho "notice: from the host" >&2\nexec "%s" "$@"\n' "$(command -v python3)" > "$T/pydir/python3"
chmod +x "$T/gitdir/git" "$T/pydir/python3"
cat > "$T/fake-claude" <<EOF
#!/bin/sh
echo "session cycle=\${WEEKLY_CYCLE:-none}" >> "$T/sessions.log"
[ -z "\${FAKE_PASS:-}" ] || sh "$T/pass.sh"
EOF
chmod +x "$T/kc" "$T/pr" "$T/fake-claude"; : > "$T/sessions.log"
export WEEKLY_CLAUDE="$T/fake-claude"
for r in vault layer fleet-knowledge seal-knowledge; do
  git init -q "$P/$r"; mkdir -p "$P/$r/.claude"
  printf '{"main": "main", "in_place": ["dreams/", "evolve/", "inbox/", "log.md"], "records": ["dreams/"]}\n' > "$P/$r/.claude/workflow.json"
  printf '# %s\n' "$r" > "$P/$r/AGENTS.md"
  [ "$r" = seal-knowledge ] && printf 'SEALWORD\n' > "$P/$r/.claude/words.txt"
  git -C "$P/$r" add -A; git -C "$P/$r" commit -qm init
  git clone -q --bare "$P/$r" "$O/$r.git"; git -C "$P/$r" remote add origin "$O/$r.git"; git -C "$P/$r" fetch -q origin
done

# put.py <origins> <repo> <host> <scope label> <day> <cycle or -> <dream|evolve|both|inbox> [key=value…] — a pass another host recorded:
# its receipts on that host's records branch at the origin (host `main`: on main), and, for a dream, the inbox file its
# receipt certifies on the vault's origin main (`inbox`: that file alone). rev=<judge revision>, line=<the upstream line>, receipt=<word>.
cat > "$T/put.py" <<'PY'
import hashlib, json, os, subprocess, sys, tempfile
org, repo, host, label, day, cycle, what = sys.argv[1:8]
kw = dict(a.split("=", 1) for a in sys.argv[8:])

def git(d, *a):
    return subprocess.run(["git", "-C", d, *a], check=True, capture_output=True, text=True).stdout

def commit(repo, branch, files):
    with tempfile.TemporaryDirectory() as t:
        subprocess.run(["git", "clone", "-q", "%s/%s.git" % (org, repo), t], check=True)
        there = git(t, "ls-remote", "--heads", "origin", branch).strip()
        git(t, "checkout", "-q", *(["-B", branch, "origin/" + branch] if there else ["-b", branch]))
        for rel, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(t, rel)), exist_ok=True)
            open(os.path.join(t, rel), "w", encoding="utf-8").write(text)
        git(t, "add", "-A")
        git(t, "commit", "--allow-empty", "-qm", "a pass of %s" % day)
        git(t, "push", "-q", "origin", branch)

body = "# Upstream — %s\n\nU1. %s — rules/x.md\n" % (day, kw.get("line", "a line of %s" % day))
rc = {"receipt": kw.get("receipt", "complete"), "scope": label, "day": day, "time": kw.get("time", day + "T07:00:00+00:00")}
if cycle != "-":
    rc["cycle"] = cycle
files = {}
if what == "inbox":
    commit("vault", "main", {"inbox/upstream/%s.md" % kw.get("name", label): body})
    sys.exit(0)
if what in ("dream", "both"):
    dream = dict(rc, sha256=hashlib.sha256(body.encode()).hexdigest(), judge="clean" if "rev" in kw else None, judge_rev=kw.get("rev"),
                 records_ref=kw.get("ref"))
    files["dreams/%s.md" % day] = "# Dream\n"
    files["dreams/%s-receipt%s.json" % (day, kw.get("beside", ""))] = json.dumps(dream)
    if "unsent" not in kw:
        commit("vault", "main", {"inbox/upstream/%s.md" % kw.get("name", label): body})
if what in ("evolve", "both"):
    files["evolve/%s-receipt.json" % day] = json.dumps(rc)
commit(repo, "main" if host == "main" else "claude/%s/%s-scope-pass" % (host, day), files)
PY
put() { python3 "$T/put.py" "$O" "$@" || { echo "  FAIL put $*"; fails=$((fails + 1)); }; }
proof() { "$S" proof "$@" 2>/dev/null; echo "rc $?"; }          # its line, then its exit code
said() { printf '%s' "$1" | awk 'NR==1 {w=$1} /^rc / {print w, $2}'; }   # "<WORD> <exit>"
reset_repo() {   # reset_repo <repo> — its origin and this host's clone as they were made
  rm_own "$P/$1" "$O/$1.git"; cp -R "$T/keep/$1" "$P/$1"; cp -R "$T/keep/$1.git" "$O/$1.git"
}
mkdir "$T/keep"; for r in vault layer fleet-knowledge seal-knowledge; do cp -R "$P/$r" "$T/keep/$r"; cp -R "$O/$r.git" "$T/keep/$r.git"; done
# land <repo> <branch>: the branch merged into the origin's main and is gone there, as the anchor's automerge leaves it
cat > "$T/land" <<EOF
#!/bin/sh
o="$O/\$1.git"; git -C "\$o" update-ref refs/heads/main "\$(git -C "\$o" rev-parse "refs/heads/\$2")"
EOF
chmod +x "$T/land"
seal="confidential:$(python3 -c 'import hashlib; print(hashlib.sha256(b"seal").hexdigest()[:8])')"
C=2026-W10

echo "proof --cycle: another host's pass, past this host's stale clones"
check "$(said "$(proof fleet --cycle $C)")" "MISSING 1" "no pass anywhere: MISSING"
put fleet-knowledge beta fleet 2026-03-04 $C both
check "$(git -C "$P/fleet-knowledge" for-each-ref | grep -c scope-pass) $(git -C "$V" ls-tree -r origin/main --name-only | grep -c inbox)" "0 0" "  (this host's clones have not seen beta's pass)"
out=$(proof fleet --cycle $C); check "$(said "$out")" "WAITING 5" "beta's branch, fetched: the week has its pass, waiting on its merge"
case "$out" in *"origin/claude/beta/2026-03-04-scope-pass"*) got=named ;; *) got="$out" ;; esac; check "$got" named "  naming beta's branch"
check "$(git -C "$V" log --format=%s main | head -1)" init "  the vault's local main still behind: its certificate was read from origin's"
check "$("$S" receipt fleet --cycle $C | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["receipt"], d["verified"], d["day"], d["cycle"])')" "complete True 2026-03-04 $C" "  receipt --cycle: that receipt, verified"
check "$(said "$(proof fleet --cycle 2026-W11)") $(said "$(proof fleet --cycle 2026-W09)")" "MISSING 1 MISSING 1" "  the weeks beside it have none"
put fleet-knowledge gamma fleet 2026-03-06 $C both line=later
check "$(said "$(proof fleet --cycle $C)")" "WAITING 5" "a second host's branch: still one answer"
put fleet-knowledge main fleet 2026-03-04 $C both
check "$(said "$(proof fleet --cycle $C)")" "LAUNCHED 0" "  one of them on main: LAUNCHED, though a later pass wrote over its inbox file"
mv "$O/fleet-knowledge.git" "$O/away"
check "$(said "$(proof fleet --cycle $C)") $(said "$(proof fleet --cycle 2026-W11)")" "LAUNCHED 0 UNREAD 7" "origin does not answer: what was fetched still proves a pass, and never proves there is none"
check "$("$S" receipt fleet --cycle 2026-W11 > /dev/null; echo $?)" 1 "  receipt --cycle: not verified"
mv "$O/away" "$O/fleet-knowledge.git"
"$S" proof fleet --cycle 2026-W60 > /dev/null 2>&1; check $? 2 "a cycle that is no week: exit 2"

echo "which week a receipt counts for"
reset_repo fleet-knowledge; reset_repo vault
put fleet-knowledge beta fleet 2026-03-09 $C both
check "$(said "$(proof fleet --cycle $C)") $(said "$(proof fleet --cycle 2026-W11)")" "WAITING 5 MISSING 1" "a pass that crossed into Monday keeps its entry's week, and is found on Monday's branch"
reset_repo fleet-knowledge; reset_repo vault
put fleet-knowledge beta fleet 2026-03-08 2026-W11 both
check "$(said "$(proof fleet --cycle $C)") $(said "$(proof fleet --cycle 2026-W11)")" "WAITING 5 MISSING 1" "an old Sunday receipt named by the next week counts for its day's own"
reset_repo fleet-knowledge; reset_repo vault
put fleet-knowledge beta fleet 2026-03-05 - both
check "$(said "$(proof fleet --cycle $C)")" "WAITING 5" "a receipt with no cycle counts for its day's week"

printf 'sat 07:00 Europe/Berlin\n' | tr ' ' '\n' > "$(cfg_own aurora/pass-slot)"
reset_repo fleet-knowledge; reset_repo vault
put fleet-knowledge beta fleet 2026-03-08 2026-W11 both time=2026-03-08T16:30:00-07:00
check "$(said "$(proof fleet --cycle $C)") $(said "$(proof fleet --cycle 2026-W11)")" "MISSING 1 WAITING 5" "  but one started past the slot zone's Monday, on a host west of it, keeps its name"
rm -f "$(cfg_own aurora/pass-slot)"

echo "what proves a pass"
reset_repo fleet-knowledge; reset_repo vault
put fleet-knowledge beta fleet 2026-03-05 $C both unsent=1
check "$(said "$(proof fleet --cycle $C)")" "MISSING 1" "a receipt whose bytes the vault's main never held certifies nothing"
put fleet-knowledge beta fleet 2026-03-05 $C dream line=again
check "$(said "$(proof fleet --cycle $C)")" "WAITING 5" "  once it holds them it does"
put fleet-knowledge gamma fleet 2026-03-11 2026-W11 dream
out=$(proof fleet --cycle 2026-W11); check "$(said "$out") $(printf '%s' "$out" | head -1 | cut -d' ' -f2,3)" "HALF 6 2026-03-11 2026-W11" "a dream with no Evolve receipt: HALF, with that receipt's day and cycle"
put fleet-knowledge beta fleet 2026-03-11 2026-W11 evolve
check "$(said "$(proof fleet --cycle 2026-W11)")" "HALF 6" "  Evolve's on another host's branch is another pass's: still HALF"
put fleet-knowledge main fleet 2026-03-11 2026-W11 dream ref=claude/gamma/2026-03-11-scope-pass
check "$(said "$(proof fleet --day 2026-03-11 --cycle 2026-W11)")" "HALF 6" "the dream merged, its Evolve receipt nowhere of its own: HALF by day"
put fleet-knowledge gamma fleet 2026-03-11 2026-W11 both ref=claude/gamma/2026-03-11-scope-pass
check "$(said "$(proof fleet --cycle 2026-W11)") $(said "$(proof fleet --day 2026-03-11 --cycle 2026-W11)")" "WAITING 5 WAITING 5" \
  "  that receipt still on the pass's own branch: whole, by the week and by the day"
echo "none no pull request open" > "$T/pr-says"
check "$(said "$(proof fleet --day 2026-03-11 --cycle 2026-W11)")" "MISSING 1" "  and with nothing to land that branch, the day is not done"
case "$(proof fleet --cycle 2026-W11)" in *"no ready pull request lands it (none: no pull request open)"*) got=said ;; *) got=silent ;; esac
check "$got" said "  a records branch with no pull request: the line says nothing lands it"
rm -f "$T/pr-says"
printf 'case " $* " in (*" ls-remote "*) if mkdir "%s/once" 2>/dev/null; then "%s" "$@"; printf "%%040d\\trefs/heads/claude/zeta/2026-03-17-scope-pass\\n" 1; exit; fi ;; esac\n' "$T" "$(command -v git)" > "$T/on-git"
check "$(said "$(PATH="$T/gitdir:$PATH" proof fleet --cycle 2026-W12)") $([ -d "$T/once" ] && echo hit)" "MISSING 1 hit" "a branch that merged away between the listing and the fetch: listed again, never an origin that is silent"
reset_repo fleet-knowledge; reset_repo vault
put seal-knowledge beta "$seal" 2026-03-05 $C dream name=seal rev=aaaaaaaaaaaa
check "$(said "$(proof seal --cycle $C)")" "WAITING 5" "a confidential receipt under another host's judge revision: proven, by the dream's alone"
check "$(said "$(proof seal --day 2026-03-05)")" "MISSING 1" "  the day's own proof still asks for this host's revision"
put seal-knowledge gamma "$seal" 2026-03-12 2026-W11 dream name=seal
check "$(said "$(proof seal --cycle 2026-W11)")" "MISSING 1" "  one that names no judge proves nothing"
put seal-knowledge gamma "$seal" 2026-03-12 2026-W11 inbox name=seal line=other
check "$(said "$(proof seal --cycle 2026-W11)")" "LEAKED 4" "  bytes on the vault's origin main that no receipt of their day names: LEAKED"
put seal-knowledge gamma "$seal" 2026-03-13 2026-W11 dream name=seal rev=bbbbbbbbbbbb "line=the SEALWORD plan"
check "$(said "$(proof seal --cycle 2026-W11)")" "LEAKED 4" "  and so is a name of the scope there, which the vault's local main has not seen"
printf 'case " $* " in (*" ls-remote "*) if mkdir "%s/first" 2>/dev/null; then :; elif mkdir "%s/twice" 2>/dev/null; then python3 "%s/put.py" "%s" seal-knowledge beta "%s" 2026-03-05 %s dream name=seal rev=aaaaaaaaaaaa; fi ;; esac\n' "$T" "$T" "$T" "$O" "$seal" "$C" > "$T/on-git"
sed -i.bak "s,^case,PATH=\"$PATH\"; case," "$T/on-git"
for r in seal-knowledge vault; do reset_repo $r; done
check "$(said "$(PATH="$T/gitdir:$PATH" proof seal --cycle $C)")" "WAITING 5" "a pass recorded between the proof's two fetches: read again, never LEAKED"
for r in seal-knowledge vault; do reset_repo $r; done
put seal-knowledge beta "$seal" 2026-03-05 $C dream name=seal rev=aaaaaaaaaaaa
mv "$O/seal-knowledge.git" "$O/away"
check "$(said "$(proof seal --day 2026-03-05 --cycle $C)")" "MISSING 1" "the anchor's origin silent, another host's bytes of the day on the vault: no LEAKED by day either"
check "$(said "$(proof seal --cycle $C)")" "UNREAD 7" "the anchor's origin silent, the vault's not: UNREAD, never a LEAKED for a receipt that was not fetched"
mv "$O/away" "$O/seal-knowledge.git"
printf 'SEALWORD\nre:(((\n' > "$P/seal-knowledge/.claude/words.txt"
check "$(said "$(proof seal --cycle 2026-W11)")" "rc 2" "a word list that cannot judge, last week's file from a branch not fetched here: exit 2, never LEAKED"
put seal-knowledge gamma "$seal" 2026-03-12 2026-W11 dream name=seal unsent=1 receipt=held
check "$(said "$(proof seal --cycle 2026-W11)")" "rc 2" "  exit 2 over this week's held receipt too"
printf 'SEALWORD\n' > "$P/seal-knowledge/.claude/words.txt"
check "$(said "$(proof seal --cycle 2026-W11)")" "HELD 3" "  and with a list that judges: HELD"
put seal-knowledge beta "$seal" 2026-03-18 2026-W12 dream name=seal unsent=1 receipt=held time=2026-03-18T23:00:00-08:00
put seal-knowledge gamma "$seal" 2026-03-19 2026-W12 dream name=seal unsent=1 receipt=failed time=2026-03-19T02:00:00+00:00
check "$(said "$(proof seal --cycle 2026-W12)")" "HELD 3" "two hosts' receipts, neither whole: the later instant's is told, whatever its offset"
rm_own "$O/seal-knowledge.git"; cp -R "$T/keep/seal-knowledge.git" "$O/seal-knowledge.git"
check "$(said "$(proof seal --cycle 2026-W12)")" "MISSING 1" "branches fetched once and gone from origin since: not counted"
mkdir -p "$V/inbox/upstream"; printf '# Upstream — 2026-03-05\n\nU1. the SEALWORD plan — rules/x.md\n' > "$V/inbox/upstream/seal.md"
(cd "$V" && KC_UNSENT=1 "$T/kc" vlt -m leak inbox/upstream/seal.md)
check "$(said "$(proof seal --cycle $C)")" "LEAKED 4" "a name of the scope on the vault's local main, ahead of its origin: LEAKED before the next commit sends it"
reset_repo vault
mkdir -p "$V/inbox/upstream"; printf '# Upstream — 2026-03-05\n\nU1. a plain line — rules/x.md\n' > "$V/inbox/upstream/seal.md"
(cd "$V" && KC_UNSENT=1 "$T/kc" vlt -m unjudged inbox/upstream/seal.md)
check "$(said "$(proof seal --cycle $C)") $(said "$(proof seal --day 2026-03-05 --cycle $C)")" "LEAKED 4 LEAKED 4" "  and so is text there that no judge passed, by the week and by the day"
reset_repo vault
check "$(said "$(proof atlas --cycle $C)")" "MISSING 1" "a vault-records scope with no Evolve receipt: MISSING"
put vault beta atlas 2026-03-05 $C evolve
check "$(said "$(proof atlas --cycle $C)")" "WAITING 5" "  on a records branch of the vault: waiting on its merge"
put vault main atlas 2026-03-06 $C evolve
check "$(said "$(proof atlas --cycle $C)")" "LAUNCHED 0" "  on the vault's origin main, past a local main that is behind: LAUNCHED, no dream asked for"

echo "weekly-run asks the week's proof before any session"
sessions() { wc -l < "$T/sessions.log" | tr -d ' '; }
day=$(date +%F); lg="$T/logs/$day-aurora-fleet.log"
week=$(date +%G-W%V)   # a session starts for this week alone: a pass dated outside its week no proof would find again
run() { rm -f "$lg"; env "$@" "$W" aurora --scope fleet > "$T/run.out" 2>&1; echo "$? $(sessions)"; }
reset_repo fleet-knowledge; reset_repo vault
put fleet-knowledge beta fleet 2026-03-04 $C both
check "$(run WEEKLY_CYCLE=$C) $(grep -c '^WAITING .*claude/beta/2026-03-04-scope-pass.*(already, before this run)' "$lg")" "0 0 1" "another host's pass of the week: exit 0, no session"
check "$(run WEEKLY_CYCLE=$C PATH="$T/pydir:$PATH")" "0 0" "  a notice on python's stderr is no week: the same answer"
check "$(run WEEKLY_CYCLE=$C WEEKLY_AGAIN=1) $(grep -c "^FAILED scope fleet .*$day is no day of $C" "$lg")" "1 0 1" "  WEEKLY_AGAIN=1 for a week today is no day of: FAILED, no session"
put fleet-knowledge beta fleet "$day" "$week" both
check "$(run WEEKLY_CYCLE=$week WEEKLY_AGAIN=1 | cut -d' ' -f2) $(tail -1 "$T/sessions.log")" "1 session cycle=$week" "  WEEKLY_AGAIN=1: a second pass, and its session inherits the cycle"
check "$(run WEEKLY_CYCLE=2026-W99) $(grep -c 'no cycle can be named' "$lg")" "1 1 1" "a WEEKLY_CYCLE that is no week: FAILED, no session"
mv "$O/fleet-knowledge.git" "$O/away"
check "$(run WEEKLY_CYCLE=2026-W11) $(grep -c '^FAILED scope fleet .*origin did not answer' "$lg")" "1 1 1" "origin does not answer: FAILED, no session"
mv "$O/away" "$O/fleet-knowledge.git"
for w in "none no pull request open" "unknown no GitHub token here"; do
  echo "$w" > "$T/pr-says"
  check "$(run WEEKLY_CYCLE=$C) $(grep -c '^FAILED scope fleet .*no ready pull request lands it' "$lg")" "1 1 1" "another host's pass that nothing lands (${w%% *}): FAILED, no session"
done
rm -f "$T/pr-says"
reset_repo fleet-knowledge; reset_repo vault; put fleet-knowledge beta fleet "$day" "$week" dream
run WEEKLY_CYCLE=$week > /dev/null
check "$(sessions) $(grep -c "^== half: $day's dream has no Evolve receipt, and its drafts are not here" "$lg")" "2 1" "another host's half: its drafts are not here, so a full pass runs"

echo "the slot names the week: weekly-run, on two hosts' clocks and with no key"
reset_repo fleet-knowledge; reset_repo vault
# a named zone (a slot takes no other) in which it is now 12:xx, so no midnight falls between a read here and a tool's
noon="Etc/GMT$(printf '%+d' $((10#$(date -u +%H) - 12)))"; week=$(TZ=$noon date +%G-W%V); noonday=$(TZ=$noon date +%F)
run TZ=$noon > /dev/null
check "$(sessions) $(tail -1 "$T/sessions.log") $(grep -c "^== aurora/pass-slot is not set: $noonday is named $week by this host's date" "$T/logs/$noonday-aurora-fleet.log")" "3 session cycle=none 1" \
  "no aurora/pass-slot: each tool names the pass as it did (nothing exported), and the log says so"
put fleet-knowledge beta fleet "$noonday" "$week" both
check "$(TZ=$noon "$W" aurora --scope fleet --dry-run | grep -c "$week has its pass")" 1 "  the proof asks the day's own week all the same"
printf 'sat\n07:00\n%s\n' "$noon" > "$(cfg_own aurora/pass-slot)"
for z in Pacific/Kiritimati Etc/GMT+12; do
  check "$(TZ=$z "$W" aurora --scope fleet --dry-run | grep -c "$week has its pass")" 1 "a host on $z names the slot's week, whatever its own date"
done
run TZ=$noon WEEKLY_AGAIN=1 > /dev/null; check "$(tail -1 "$T/sessions.log")" "session cycle=$week" "  and the session inherits it"
printf 'sat 07:00\n' > "$(cfg_own aurora/pass-slot)"
n=$(sessions); check "$(run TZ=$noon) $(grep -c '^FAILED scope fleet .*aurora/pass-slot holds 2 word' "$T/logs/$noonday-aurora-fleet.log")" "1 $n 1" "a slot with no zone: refused, no session"
"$E" open fleet --day "$day" > /dev/null 2> "$T/err"; check "$? $(grep -c 'pass-slot holds 2 word' "$T/err")" "2 1" "  evolve refuses it too"
rm -f "$(cfg_own aurora/pass-slot)"

echo "a half on the host that holds its drafts, repaired after midnight"
reset_repo fleet-knowledge; reset_repo vault
A="$P/fleet-knowledge"; mkdir -p "$A/dreams" "$A/evolve" "$V/inbox/upstream"; printf '# Log\n\n' > "$V/log.md"
d=2026-03-08; printf '# Dream — fleet — %s\n\nP1. x — AGENTS.md\n' "$d" > "$A/dreams/$d.md"
printf '# Upstream — fleet — %s (1 lines)\n\nU1. a line — rules/x.md\n' "$d" > "$A/dreams/$d-upstream.md"
"$S" record fleet --day "$d" --cycle $C > /dev/null 2> "$T/err"; check "$?" 0 "Sunday's dream recorded ($(tail -1 "$T/err"))"
printf '{"version": 1, "scope": "fleet", "cycle": "%s", "cutoff": "%sT21:00:00+00:00", "findings": []}\n' $C "$d" > "$A/evolve/$d.findings.json"
printf '# Evolve — fleet — %s\n\nNothing this week.\n' "$d" > "$A/evolve/$d.md"
check "$(said "$(proof fleet --cycle $C)")" "HALF 6" "  the pass ended before its Evolve receipt: HALF"
git -C "$P/fleet-knowledge" fetch -q origin; : > "$T/pr.log"   # the dream's own pull request has merged since
"$T/land" fleet-knowledge "claude/$host/$d-scope-pass"
n=$(sessions); check "$(run WEEKLY_CYCLE=$C) $(grep -c "^== half: evolve record fleet --day $d --cycle $C, before any session (exit 0)" "$lg") $(grep -c open "$T/pr.log")" "0 $n 1 2" \
  "the next start here, on another day, records Evolve's half and runs no session"
check "$(git -C "$O/fleet-knowledge.git" show "claude/$host/$d-scope-pass:evolve/$d-receipt.json" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["receipt"], d["day"], d["cycle"])')" "complete $d $C" \
  "  under the dream's own day and cycle, on its branch at origin"
check "$(said "$(proof fleet --cycle $C)")" "WAITING 5" "  and the week has its pass"

fresh() { reset_repo fleet-knowledge; reset_repo vault; mkdir -p "$V/inbox/upstream"; printf '# Log\n\n' > "$V/log.md"; }

echo "after a session: its own day, both receipts"
week=$(date +%G-W%V)
cat > "$T/pass.sh" <<EOF
d=\$(date +%F); mkdir -p "$A/dreams" "$A/evolve"
printf '# Dream — fleet — %s\n\nP1. x — AGENTS.md\n' "\$d" > "$A/dreams/\$d.md"
printf '# Upstream — fleet — %s (1 lines)\n\nU1. a line — rules/x.md\n' "\$d" > "$A/dreams/\$d-upstream.md"
if [ "\$FAKE_PASS" = dream ]; then "$S" record fleet; exit; fi
printf '{"version": 1, "scope": "fleet", "cycle": "%s", "cutoff": "%sT21:00:00+00:00", "findings": []}\n' "\$WEEKLY_CYCLE" "\$d" > "$A/evolve/\$d.findings.json"
printf '# Evolve\n\nNothing.\n' > "$A/evolve/\$d.md"
EOF
fresh; n=$(sessions)
check "$(run WEEKLY_CYCLE=$week FAKE_PASS=dream) $(grep -c '^FAILED scope fleet .*half recorded: its dream is' "$lg")" "1 $((n + 1)) 1" "a session that recorded its dream alone: FAILED, half recorded"
fresh
check "$(run WEEKLY_CYCLE=$week FAKE_PASS=both) $(grep -c "^RECEIPT {\"receipt\": \"complete\", \"verified\": true.*\"cycle\": \"$week\"" "$lg")" "0 $((n + 2)) 1" \
  "one that drafted both and stopped: evolve record lands them under the entry's cycle, exit 0"
n=$(sessions)
check "$(WEEKLY_CYCLE=$C proof fleet --day "$day" --cycle $C | grep -c "^MISSING a pass of $C on $day")" 1 "  and that day is no pass of another week a start was for"
check "$(run WEEKLY_CYCLE=$week WEEKLY_AGAIN=1) $(grep -c '^FAILED scope fleet .*an earlier pass of' "$lg")" "1 $((n + 1)) 1" "WEEKLY_AGAIN=1 and a session that records nothing: FAILED, never the first pass's receipt"
sed -i.bak 's/U1. a line/U1. a second line/' "$T/pass.sh"
check "$(run WEEKLY_CYCLE=$week WEEKLY_AGAIN=1 FAKE_PASS=both) $(git -C "$A" ls-files --others -- dreams evolve | wc -l | tr -d ' ')" "0 $((n + 2)) 0" \
  "  one that drafted and stopped: its drafts are recorded, not left behind the first pass's proof"

echo "a core from before the slot"
mkdir -p "$T/old/modules"; cp -R "$D" "$D/../regatta" "$T/old/modules/"; rm_own "$T/old/modules/regatta/hooks/pass_slot.py"
"$T/old/modules/aurora/bin/scope-pass" where fleet > /dev/null 2> "$T/err"; check "$? $(grep -c Traceback "$T/err")" "0 0" "scope-pass where still answers"
"$T/old/modules/aurora/bin/scope-pass" proof fleet --cycle $C > /dev/null 2> "$T/err"; check "$? $(grep -c 'predates pass_slot' "$T/err")" "2 1" "  a proof by cycle: exit 2, naming the plugin to update"
"$T/old/modules/aurora/bin/evolve" open fleet --day "$day" > /dev/null 2> "$T/err"; check "$? $(grep -c 'predates pass_slot' "$T/err")" "2 1" "  evolve open too"

echo "what this host recorded and could not send"
fresh; n=$(sessions)
check "$(run WEEKLY_CYCLE=$week FAKE_PASS=both KC_UNSENT=1) $(sessions)" "1 $((n + 1)) $((n + 1))" "the vault's push refused all night: FAILED"
check "$(run WEEKLY_CYCLE=$week) $(grep -c "^inbox/upstream/fleet.md of $day: sent" "$lg")" "0 $((n + 1)) 1" "  the next start sends it, and runs no second session"
fresh; n=$(sessions); echo "none no pull request open" > "$T/pr-says"; : > "$T/pr.log"
run WEEKLY_CYCLE=$week FAKE_PASS=both > /dev/null
check "$(run WEEKLY_CYCLE=$week) $(grep -c open "$T/pr.log" | sed 's/^[1-9].*/asked/') $(grep -c '^FAILED scope fleet .*no ready pull request lands it' "$lg")" "1 $((n + 1)) asked 1" "a pass with no pull request: a later start asks for one again, and says FAILED while there is none"
rm -f "$T/pr-says"
check "$(run WEEKLY_CYCLE=$week)" "0 $((n + 1))" "  and ends quietly once there is"
fresh; n=$(sessions); run WEEKLY_CYCLE=$week FAKE_PASS=dream > /dev/null; mkdir -p "$A/evolve"
printf '{"version": 1, "scope": "fleet", "cycle": "%s", "cutoff": "%sT21:00:00+00:00", "findings": []}\n' $week "$day" > "$A/evolve/$day.findings.json"
printf '# Evolve\n\nNothing.\n' > "$A/evolve/$day.md"
put fleet-knowledge beta fleet "$(python3 -c 'import datetime as d, sys; print(d.date.fromisoformat(sys.argv[1]) + d.timedelta(1))' "$day")" $week dream
printf '#!/bin/sh\nexit 1\n' > "$O/fleet-knowledge.git/hooks/pre-receive"; chmod +x "$O/fleet-knowledge.git/hooks/pre-receive"
check "$(run WEEKLY_CYCLE=$week) $(grep -c '^FAILED scope fleet .*could not be recorded' "$lg")" "1 $((n + 1)) 1" "a half whose record origin refuses: FAILED, no session, though another host's newer half has no drafts here"
rm -f "$O/fleet-knowledge.git/hooks/pre-receive"
check "$(run WEEKLY_CYCLE=$week PATH="$T/pydir:$PATH") $(grep -c "scope-pass: sent to origin" "$lg")" "0 $((n + 1)) 1" "  the next start sends that commit, and runs no session"
check "$(ls "$EVOLVE_STATE/receipts/fleet/$day-receipt.json" "$EVOLVE_STATE/manifests/fleet.complete.json" 2>/dev/null | wc -l | tr -d ' ')" 2 "  and this host holds that pass's receipt and baseline"

echo "which pass of a week the proof and the send take"
sent() { printf '%s\n' "$1" > "$T/pr-says"; : > "$T/pr.log"; }
H="claude/$host"; fresh; sent "ready https://example.invalid/pr/1"
put fleet-knowledge "$host" fleet 2026-03-04 $C dream ref="$H/2026-03-04-scope-pass"
put fleet-knowledge "$host" fleet 2026-03-06 $C dream ref="$H/2026-03-06-scope-pass"
check "$(proof fleet --cycle $C | head -1 | cut -d' ' -f1,2)" "HALF 2026-03-06" "two halves of this host: the newer, whose drafts may be here"
read -r sun last <<<"$(python3 -c 'import datetime as d; t = d.date.today(); s = t - d.timedelta(t.isoweekday()); print(s, "%d-W%02d" % s.isocalendar()[:2])')"
fresh; put fleet-knowledge "$host" fleet "$sun" "$last" both; sent "none no pull request open"; n=$(sessions)
check "$(run WEEKLY_CYCLE=$week | cut -d' ' -f2) $(grep -c 'cannot send it' "$lg")" "$((n + 1)) 0" "last Sunday's pass that nothing lands is no word on this week: its session runs"
fresh; put fleet-knowledge "$host" fleet 2026-03-08 $C both; : > "$T/pr.log"
"$S" land fleet --cycle $C > /dev/null; check "$? $(grep -c open "$T/pr.log")" "5 1" "  asked for its own week, land opens it, and exits 5 while nothing ready lands it"
sent "draft https://example.invalid/pr/1"; "$S" land fleet --cycle $C > /dev/null; check "$? $(grep -c open "$T/pr.log")" "5 1" "  a pull request left a draft is readied again"
n=$(sessions); check "$(run WEEKLY_CYCLE=$C) $(grep -c '^FAILED scope fleet .*no ready pull request lands it' "$lg")" "1 $n 1" "  and the start says FAILED while it stays one"
check "$("$W" aurora --scope fleet --dry-run | grep -c 'has its pass')$(WEEKLY_CYCLE=$C "$W" aurora --scope fleet --dry-run | grep -c 'says FAILED where none is ready')$(WEEKLY_CYCLE=$C WEEKLY_AGAIN=1 "$W" aurora --scope fleet --dry-run | grep -c 'asks for a second one')" 011 "  as its dry run does, and one with WEEKLY_AGAIN=1 names the second pass"
fresh; put fleet-knowledge beta fleet 2026-03-04 $C both; put fleet-knowledge gamma fleet 2026-03-06 $C both
printf '#!/bin/sh\ncase "$3" in (*/beta/*) echo "ready u" ;; (*) echo "held u" ;; esac\n' > "$T/pr2"; chmod +x "$T/pr2"
check "$(SCOPE_PASS_PR="$T/pr2" proof fleet --cycle $C | grep -c '^WAITING .*claude/beta/.* pull request is ready')" 1 "a newer pass on a held pull request: the older one's, which lands, is told"
fresh; put fleet-knowledge beta fleet 2026-03-04 $C both; n=$(sessions)
printf '#!/bin/sh\n"%s/land" fleet-knowledge "$3" 2>/dev/null; git -C "%s/fleet-knowledge.git" update-ref -d "refs/heads/$3"; echo "none merged"\n' "$T" "$O" > "$T/pr2"
check "$(run WEEKLY_CYCLE=$C SCOPE_PASS_PR="$T/pr2") $(grep -c '^LAUNCHED .*(already' "$lg")" "0 $n 1" "a pull request that merges as the proof looks at it: the proof is asked again, never FAILED"
fresh; n=$(sessions); : > "$T/ls"
printf 'case " $* " in (*" ls-remote "*) echo x >> "%s/ls"; [ "$(wc -l < "%s/ls")" -lt 3 ] || exit 128 ;; esac\n' "$T" "$T" > "$T/on-git"
check "$(run WEEKLY_CYCLE=$C PATH="$T/gitdir:$PATH") $(grep -c '^FAILED .*origin did not answer' "$lg") $(grep -c 'cannot send it' "$lg")" "1 $n 1 0" "origin silent from the send on: FAILED for that, no pass of this host's named"
printf 'sat\n07:00\nUTC\n' > "$(cfg_own aurora/pass-slot)"; fresh; sent "ready u"
put fleet-knowledge beta fleet 2026-03-08 2026-W11 dream time=2026-03-08T21:00:00+00:00
put fleet-knowledge beta fleet 2026-03-08 2026-W11 evolve time=2026-03-09T08:00:00+00:00
check "$(said "$(proof fleet --cycle $C)")" "WAITING 5" "a Sunday dream named by the next week, its half recorded on Monday: one pass, of the dream's week"
rm -f "$(cfg_own aurora/pass-slot)"
fresh; n=$(sessions); git -C "$A" remote remove origin; run WEEKLY_CYCLE=$week FAKE_PASS=both > /dev/null
check "$(run WEEKLY_CYCLE=$week) $(grep -c '^FAILED scope fleet .*no ready pull request lands it' "$lg")" "1 $((n + 1)) 1" "an anchor with no origin: each later start says nothing lands its pass, and runs no session"
fresh; n=$(sessions); run WEEKLY_CYCLE=$week FAKE_PASS=both > /dev/null; sed -i.bak 's/U1. a second line/U1. a third line/' "$T/pass.sh"
check "$(run WEEKLY_CYCLE=$week WEEKLY_AGAIN=1 FAKE_PASS=dream) $(grep -c '^FAILED scope fleet .*half recorded' "$lg")" "1 $((n + 2)) 1" "a second pass that recorded its dream alone: the first one's Evolve receipt does not complete it"
printf '[ "$FAKE_PASS" != torn ] || { "%s" record fleet; echo "{" > "%s/evolve/$d.findings.json"; }\n' "$E" "$A" >> "$T/pass.sh"
fresh; n=$(sessions); check "$(run WEEKLY_CYCLE=$week FAKE_PASS=torn) $(grep -c "^FAILED scope fleet .*Evolve's drafts of $day are not" "$lg")" "1 $((n + 1)) 1" "a first pass with a draft left unrecorded: FAILED for that, no earlier pass named"
printf '[ "$FAKE_PASS" != apart ] || { "%s" record fleet; "%s" record fleet; }\n' "$S" "$E" >> "$T/pass.sh"
fresh; n=$(sessions); check "$(run WEEKLY_CYCLE=$week FAKE_PASS=apart)" "0 $((n + 1))" "a session that records its dream, then Evolve's half: whole"
sed -i.bak 's/U1. a third line/U1. a fourth line/' "$T/pass.sh"
check "$(run WEEKLY_CYCLE=$week WEEKLY_AGAIN=1 FAKE_PASS=dream) $(grep -c '^FAILED scope fleet .*half recorded' "$lg")" "1 $((n + 2)) 1" "  a second pass's dream alone is not completed by that half either"
printf '#!/bin/sh\n[ "$1" = open ] && mkdir "%s/dream-pr" 2>/dev/null && { "%s/land" fleet-knowledge "$3"; echo "ready u"; exit; }\necho "none refused"\n' "$T" "$T" > "$T/pr2"
fresh; n=$(sessions); check "$(run WEEKLY_CYCLE=$week FAKE_PASS=apart SCOPE_PASS_PR="$T/pr2") $(grep -c "^FAILED scope fleet .*Evolve's receipt has no ready pull request (scope-pass land fleet --day $day" "$lg")" "1 $((n + 1)) 1" "a dream that merged, its Evolve receipt with no pull request: FAILED names that, and what opens one"
fresh; run FAKE_PASS=dream > /dev/null; mkdir -p "$A/evolve"; printf '# Evolve\n\nNothing.\n' > "$A/evolve/$day.md"; n=$(sessions)
printf '{"version": 1, "scope": "fleet", "cycle": "%s", "cutoff": "%sT21:00:00+00:00", "findings": []}\n' "$(python3 -c 'import datetime as d; print("%d-W%02d" % (d.date.today() + d.timedelta(1)).isocalendar()[:2])')" "$day" > "$A/evolve/$day.findings.json"
check "$(run A=) $(grep -c "^== half: evolve record fleet --day $day, before any session (exit 0)" "$lg")" "0 $n 1" "a half with no aurora/pass-slot: Evolve names the week as its drafts do"

echo "a confidential week: what lies under the vault's tip, and Evolve's half"
B="$P/seal-knowledge"; reset_repo seal-knowledge; fresh; mkdir -p "$B/evolve"
put seal-knowledge "$host" "$seal" 2026-03-05 $C dream name=seal unsent=1 rev=aaaaaaaaaaaa
for l in "the SEALWORD plan" "a line of 2026-03-05"; do
  printf '# Upstream — 2026-03-05\n\nU1. %s — rules/x.md\n' "$l" > "$V/inbox/upstream/seal.md"; (cd "$V" && KC_UNSENT=1 "$T/kc" vlt -m x inbox/upstream/seal.md)
done
check "$(said "$(proof seal --cycle $C)")" "LEAKED 4" "a name of the scope in an unsent commit under a judged one: LEAKED"
"$S" land seal --cycle $C > /dev/null; check "$? $(git -C "$O/vault.git" log --oneline main -- inbox | wc -l | tr -d ' ')" "4 0" "  and land sends nothing"
up() { printf '%s\n\nU1. %s — rules/x.md\n' "$1" "$2" > "$V/inbox/upstream/seal.md"; }
kept() { (cd "$V" && KC_UNSENT=1 "$T/kc" vlt -m x inbox/upstream/seal.md); }
for h in "# Upstream — node — 2026-03-05 (1 lines)" "# Upstream — 2026-02-26" "no heading"; do
  reset_repo vault; mkdir -p "$V/inbox/upstream"; up "$h" "the client in Lisbon"; kept; up "# Upstream — 2026-03-05" "a line of 2026-03-05"; kept
  check "$(said "$(proof seal --cycle $C)")" "LEAKED 4" "  nor text no judge passed under one, headed '$h'"
done
reset_repo vault; mkdir -p "$V/inbox/upstream"; up "# Upstream — 2026-03-05" "a line of 2026-03-05"; kept; up "# Upstream — 2026-03-05" "the SEALWORD plan"
"$S" land seal --cycle $C > /dev/null; check "$? $(git -C "$O/vault.git" log --oneline main -- inbox | wc -l | tr -d ' ')" "4 0" "  nor a judged one whose working copy, which the vault's commit takes, was changed since"
up "# Upstream — 2026-03-05" "a line of 2026-03-05"; "$S" land seal --cycle $C > /dev/null; check "$? $(git -C "$O/vault.git" log --oneline main -- inbox | wc -l | tr -d ' ')" "0 1" "  the judged text alone is sent"
put seal-knowledge "$host" "$seal" 2026-03-05 $C dream name=seal unsent=1 receipt=held beside=-held ref="$H/2026-03-05-scope-pass" time=2026-03-05T09:00:00+00:00
put seal-knowledge "$host" "$seal" 2026-03-05 $C dream name=seal unsent=1 rev=aaaaaaaaaaaa ref="$H/2026-03-05-scope-pass"
check "$(said "$(proof seal --day 2026-03-05 --cycle $C)")" "HELD 3" "a second pass of the day that was held after a whole one: HELD by day"
reset_repo seal-knowledge; fresh
put seal-knowledge main "$seal" 2026-03-05 $C dream name=seal rev=aaaaaaaaaaaa ref=claude/beta/2026-03-05-scope-pass
put seal-knowledge gamma "$seal" 2026-03-05 $C dream name=seal unsent=1 receipt=held beside=-held ref=claude/gamma/2026-03-05-scope-pass time=2026-03-05T09:00:00+00:00
check "$(said "$(proof seal --day 2026-03-05 --cycle $C)")" "LAUNCHED 0" "  a third host's held draft after another's whole pass is not this host's to tell"
reset_repo seal-knowledge; put seal-knowledge main "$seal" 2026-03-05 $C dream name=seal rev=aaaaaaaaaaaa ref=claude/beta/2026-03-05-scope-pass
put seal-knowledge "$host" "$seal" 2026-03-05 $C dream name=seal unsent=1 receipt=held beside=-held ref="$H/2026-03-05-scope-pass" time=2026-03-05T06:00:00+00:00
check "$(said "$(proof seal --day 2026-03-05 --cycle $C)")" "LAUNCHED 0" "  nor is one held here before the other host's whole pass"
cat >> "$T/pass.sh" <<EOF
[ "\$FAKE_PASS" != sealed ] || { mkdir -p "$B/dreams" "$B/evolve"; printf '# Dream\n\nP1. x — AGENTS.md\n' > "$B/dreams/\$d.md"
  printf '# Upstream — seal — %s (1 lines)\n\nU1. the SEALWORD plan — rules/x.md\n' "\$d" > "$B/dreams/\$d-upstream.md"
  printf '{"version": 1, "scope": "%s", "cycle": "%s", "cutoff": "%sT21:00:00+00:00", "findings": []}\n' "$seal" "\$WEEKLY_CYCLE" "\$d" > "$B/evolve/\$d.findings.json"
  printf '# Evolve\n\nNothing.\n' > "$B/evolve/\$d.md"; "$E" record seal; }
EOF
sl="$T/logs/$day-aurora-seal.log"; n=$(sessions); reset_repo seal-knowledge; fresh
put seal-knowledge main "$seal" "$day" "$week" dream name=seal rev=aaaaaaaaaaaa ref="claude/beta/$day-scope-pass" time="${day}T00:00:00+14:00"
git -C "$V" pull -q origin main; rm -f "$sl"; WEEKLY_CYCLE=$week WEEKLY_AGAIN=1 FAKE_PASS=sealed "$W" aurora --scope seal > /dev/null 2>&1
check "$? $(sessions) $(grep -c '^FAILED scope seal .*its draft was held inside the anchor' "$sl") $(grep -c 'evolve record.*: complete' "$sl")" "1 $((n + 1)) 1 0" \
  "WEEKLY_AGAIN=1 after another host's pass of the day, its draft held here: FAILED for that, never the first one's success"
rm -f "$sl"; WEEKLY_CYCLE=$week "$W" aurora --scope seal > /dev/null 2>&1
check "$? $(sessions) $(git -C "$B" ls-files --others -- evolve | wc -l | tr -d ' ') $(grep -c '^== half: \|evolve record.*: complete' "$sl")" "0 $((n + 1)) 2 0" \
  "  the next start finds the week done, and never records the held pass's Evolve drafts as the first one's half"
reset_repo seal-knowledge; fresh; mkdir -p "$B/evolve"
put seal-knowledge "$host" "$seal" 2026-03-05 $C dream name=seal rev=aaaaaaaaaaaa; git -C "$V" pull -q origin main; git -C "$B" fetch -q origin "$H/2026-03-05-scope-pass:$H/2026-03-05-scope-pass"
printf '# Evolve\n\nNothing.\n' > "$B/evolve/2026-03-05.md"; echo '{' > "$B/evolve/2026-03-05.findings.json"
half() { WEEKLY_CYCLE=$C "$W" aurora --scope seal > /dev/null 2>&1; echo "$? $(sessions)"; }
n=$(sessions); check "$(half) $(grep -c "^FAILED .*Evolve's half of 2026-03-05 is not recorded" "$T/logs/$day-aurora-seal.log")" "1 $n 1" "its dream alone proves it, and Evolve's drafts here cannot be recorded: FAILED"
printf '{"version": 1, "scope": "%s", "cycle": "%s", "cutoff": "2026-03-05T21:00:00+00:00", "findings": []}\n' "$seal" $C > "$B/evolve/2026-03-05.findings.json"
check "$(half) $(git -C "$O/seal-knowledge.git" show "$H/2026-03-05-scope-pass:evolve/2026-03-05-receipt.json" | grep -c complete)" "0 $n 1" "  drafts that can be: recorded by the next start under the judge the dream names, no session"
check "$(grep -oE '^== (account|half)' "$T/logs/$day-aurora-seal.log" | tail -2 | tr '\n' ' ')" "== account == half " "  its login chosen first: the record may ask the judge"

echo; if [ "$fails" -eq 0 ]; then echo "weekly-run: all ok"; else echo "weekly-run: $fails failed"; exit 1; fi
