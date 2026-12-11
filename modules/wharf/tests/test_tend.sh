#!/usr/bin/env bash
# tend's verdict on what sync.py --tend said, against a stub sync.py (TEND_SYNC): a refused push of a
# stale branch is a WARN and the repo counts as tended; any other failed step is still FAILED (embark
# 2026-10-24 D13). The other cases (a hang, --dry-run, --list, a broken registry) are in the
# overlay's hooks/test_hooks.sh. Scratch paths only; no network.
#   bash modules/wharf/tests/test_tend.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
M="$(cd "$(dirname "$0")/.." && pwd)"
T=$(cd "$(mktemp -d)" && pwd -P); trap 'rm -rf "$T"' EXIT
fails=0
# a write into the config dir goes through cfg_own: the path only while REGATTA_CONFIG lies under this suite's T
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
git init -q -b main "$T/b"
# A stub that answers as sync.py's hook does: one JSON object, its systemMessage the owner's line.
stub() { printf '#!/bin/sh\ncat <<"EOF"\n{"systemMessage": "%s"}\nEOF\n' "$2" > "$T/$1"; chmod +x "$T/$1"; }
# checkpoint.publish() keeps push_error()'s `! [rejected]` line, cut at 160 characters: on a 60-character
# branch the cut drops the reason, so the tag at its head is what tend must read (the landing review, 2026-11-09)
LONG=claude/host/2026-11-05-a-topic-name-that-runs-to-sixty-chars
HINT="! [rejected]        $LONG -> $LONG (non-fast-forw"  # the cut, as publish() makes it
# git's fast-forwards hint, the shape publish() kept before push_error: still accepted
OLDHINT="hint: See the 'Note about fast-forwards' in 'git push --help' for details."
stub nff "⇣ b: main +1 from origin\\n⚠ b: w-old (claude/x) still not on origin — ⚠ push of claude/x failed: $HINT"
out=$(TEND_SYNC="$T/nff" python3 "$M/bin/tend" "$T/b"); rc=$?
check "$rc" 0 "a stale branch's refused push: exit 0, the repo tended"
echo "$out" | grep -q "^b: main +1 from origin"; check $? 0 "  what sync.py said is printed as it was"
echo "$out" | grep -q "^WARN b: origin refused 1 stale-branch push"; check $? 0 "  and one WARN line names it"
echo "$out" | grep -q "FAILED"; check $? 1 "  no FAILED line"
stub ff "⇣ b: committed what session 1a7e0000 left in w-late (abc1234) · ⚠ push of claude/y failed:  ! [rejected] claude/y -> claude/y (fetch first) — not on origin yet; retried next start\\n⚠ b: w2 (claude/z) still not on origin — ⚠ push of claude/z failed:  ! [rejected] claude/z -> claude/z (non-fast-forward)"
out=$(TEND_SYNC="$T/ff" python3 "$M/bin/tend" "$T/b"); rc=$?
check "$rc|$(echo "$out" | grep -c '^WARN')" "0|1" "  a dead session's commit refused (fetch first) and a non-fast-forward: one WARN, exit 0"
echo "$out" | grep -q "origin refused 2 stale-branch pushes"; check $? 0 "  counting both"
stub down "⇣ b: main +1 from origin\\n⚠ b: w-old (claude/x) still not on origin — ⚠ push of claude/x failed: fatal: Could not read from remote repository."
out=$(TEND_SYNC="$T/down" python3 "$M/bin/tend" "$T/b"); rc=$?
check "$rc|$(echo "$out" | head -1 | cut -c1-9)" "1|FAILED b:" "a push that failed for another reason (origin unreachable): FAILED, exit 1"
stub mixed "⇣ b: main +1 from origin\\n⚠ b: w-old (claude/x) still not on origin — ⚠ push of claude/x failed: $HINT\\n⚠ b: the worktree pass failed: boom"
out=$(TEND_SYNC="$T/mixed" python3 "$M/bin/tend" "$T/b"); rc=$?
check "$rc|$(echo "$out" | grep -c '^FAILED')" "1|2" "a refused push beside another failed step: still FAILED (the repo and the tend), exit 1"
# sync.py's emit() joins notes with " · " on ONE line; the cases above use newlines, this is its real shape
stub oneline "⇣ b: main +1 from origin · ⚠ push of claude/x failed: $HINT · ⚠ b: w2 holds files a dead session left; committing failed: index.lock exists · ⚠ push of claude/z failed: $HINT"
out=$(TEND_SYNC="$T/oneline" python3 "$M/bin/tend" "$T/b"); rc=$?
check "$rc|$(echo "$out" | head -1 | cut -c1-9)" "1|FAILED b:" "a refusal and a failed commit on one ' · ' line: FAILED, exit 1"
stub twoline "⇣ b: main +1 from origin · ⚠ push of claude/x failed: $HINT · ⚠ push of claude/z failed: $HINT"
out=$(TEND_SYNC="$T/twoline" python3 "$M/bin/tend" "$T/b"); rc=$?
check "$rc" 0 "two refusals on one ' · ' line: exit 0"
echo "$out" | grep -q "origin refused 2 stale-branch pushes"; check $? 0 "  counted as 2"
stub old "⇣ b: w-old (claude/x) still not on origin — ⚠ push of claude/x failed: $OLDHINT"
out=$(TEND_SYNC="$T/old" python3 "$M/bin/tend" "$T/b"); rc=$?
check "$rc|$(echo "$out" | grep -c '^WARN')" "0|1" "the older note shape, git's fast-forwards hint: still a WARN, exit 0"
stub remote "⇣ b: w-old (claude/x) still not on origin — ⚠ push of claude/x failed:  ! [remote rejected] claude/x -> claude/x (pre-receive hook declined)"
out=$(TEND_SYNC="$T/remote" python3 "$M/bin/tend" "$T/b"); rc=$?
check "$rc|$(echo "$out" | head -1 | cut -c1-9)" "1|FAILED b:" "a push origin's hook declined ([remote rejected]): FAILED, exit 1"
stub quiet ""
out=$(TEND_SYNC="$T/quiet" python3 "$M/bin/tend" "$T/b"); rc=$?
check "$out|$rc" "b: nothing to say|0" "a quiet pass: nothing to say, exit 0, no WARN"

echo "transcript-mirror: tend pulls every host wharf/transcript-mirror names, a confidential scope's folders never copied"
# A scratch HOME, config dir and registry: scope node (confidential: sec and the glob cli-*), scope pub (open).
# The other hosts are folders under $T/remote-<host>, reached by a stand-in ssh that runs rsync's server there.
for v in $(env | sed -n 's/^\(REGATTA[A-Za-z0-9_]*\)=.*/\1/p; s/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
export HOME="$T/u" REGATTA_CONFIG="$T/cfg" CLAUDE_REPOS_JSON="$T/repos.json" ACCOUNTS_FILE="$T/no-accounts.json"
mkdir -p "$T/u/projects" "$(cfg_own wharf)" "$(cfg_own wharf-runs)"
echo here > "$(cfg_own wharf-runs/host)"   # this host's name (the core's host_name), skipped in the list
printf '{"repos": {"b": {}, "sec": {}, "open": {}},\n "scopes": {"node": {"repos": ["sec", "cli-*"], "confidential": true},\n  "pub": {"repos": ["open"]}}}\n' > "$CLAUDE_REPOS_JSON"
printf 'peer-a\nuser@peer-b\nhere\nHere.example\n-oProxyCommand=x\npeer-a\n' > "$(cfg_own wharf/transcript-mirror)"
MD="$(cfg_own wharf/transcripts)"
# a recording rsync: its arguments, one per line, and nothing pulled
printf '#!/bin/sh\nfor a in "$@"; do printf "%%s\\n" "$a"; done >> "%s/rsync.args"\necho "---" >> "%s/rsync.args"\n' "$T" "$T" > "$T/rsync-rec"
chmod +x "$T/rsync-rec"
out=$(TEND_RSYNC="$T/rsync-rec" python3 "$M/bin/tend" --mirror --dry-run); rc=$?
check "$rc|$(echo "$out" | grep -c '^mirror peer-a: would run ')|$(echo "$out" | grep -c '^mirror peer-b: would run ')|$(echo "$out" | grep -c 'mirror here')" "1|1|1|0" \
  "--dry-run: one line per host, this host's name skipped (as typed and as Here.example); exit 1 for the list's two bad words"
echo "$out" | grep -q "^WARN mirror: .*'-oProxyCommand=x' is no ssh destination — not pulled$"; check $? 0 "  a word that would be an ssh option is refused"
echo "$out" | grep -q "^WARN mirror: .*peer-a named twice — pulled once$"; check $? 0 "  a host named twice is pulled once"
check "$([ -e "$T/rsync.args" ] || [ -e "$MD" ]; echo $?)" 1 "  --dry-run runs no rsync and writes no folder"
out=$(TEND_RSYNC="$T/rsync-rec" python3 "$M/bin/tend" --mirror); rc=$?
check "$rc|$(grep -c '^---$' "$T/rsync.args")" "1|2" "--mirror: one rsync per host (the list's problems still exit 1)"
args=$(sed -n '1,/^---$/p' "$T/rsync.args")
check "$(echo "$args" | grep -c -E '^(-a|-L|-l|--links|--copy-links|--copy-dirlinks|-K|--keep-dirlinks|-rtL)$')" 0 "  no flag that copies or follows a link"
check "$(echo "$args" | sed -n '1,4p' | paste -sd ' ' -)" "-rt --delete -e ssh -o BatchMode=yes -o ConnectTimeout=15" "  -rt --delete over ssh in batch mode"
check "$(echo "$args" | tail -3 | head -2 | paste -sd ' ' -)" "peer-a:./ $MD/peer-a/" "  pulled from the host's home into the config dir's wharf/transcripts/<host>/"
first_inc=$(echo "$args" | grep -n -- '^--include=' | head -1 | cut -d: -f1)
last_exc=$(echo "$args" | grep -n -- '^--exclude=/' | tail -1 | cut -d: -f1)
check "$([ "$last_exc" -lt "$first_inc" ] && echo before)" before "  every confidential exclude comes before the first include (rsync's first match wins)"
check "$(echo "$args" | grep -c -- '^--exclude=/projects/transcripts/\[sS\]\[eE\]\[cC\]/$') $(echo "$args" | grep -c -- '^--exclude=/.claude\*/projects/\*-projects-\[cC\]\[lL\]\[iI\]-\*-\*/$')" "1 1" \
  "  a repo's archive folder and a glob's live folders excluded, either case"
check "$(echo "$args" | grep -c -- 'pub\|open')" 0 "  an open scope's repos are not named"
rm -f "$T/rsync.args"
# a note the overlay split one word per line (`peer-a # the other peer` as four lines): the list ends at the lone `#`
for note in '#' '#the' '(the'; do
  printf 'peer-a\n%s\nother\npeer\n' "$note" > "$(cfg_own wharf/transcript-mirror)"
  out=$(TEND_RSYNC="$T/rsync-rec" python3 "$M/bin/tend" --mirror --dry-run); rc=$?
  check "$rc|$(echo "$out" | grep -c '^mirror ')|$(echo "$out" | grep -c '^mirror peer-a: would run ')" "0|1|1" "a note split one word per line, opening $note: its words are no hosts"
done
printf '#\nhosts\npeer-a\n' > "$(cfg_own wharf/transcript-mirror)"
out=$(TEND_RSYNC="$T/rsync-rec" python3 "$M/bin/tend" --mirror --dry-run); rc=$?
check "$rc|$(echo "$out" | grep -c '^mirror ')|$(echo "$out" | grep -c 'opens with a note — no host read, nothing pulled')" "1|0|1" "a list that opens with a note: nothing pulled, and said (exit 1)"
printf 'peer-a\nuser@peer-b\nhere\nHere.example\n-oProxyCommand=x\npeer-a\n' > "$(cfg_own wharf/transcript-mirror)"
# bare tend: the mirror first, its WARN never a failed tend; a tend of named checkouts pulls nothing
mkdir -p "$T/u/projects/b"; git init -q -b main "$T/u/projects/b"
out=$(TEND_RSYNC="$T/rsync-rec" TEND_SYNC="$T/quiet" python3 "$M/bin/tend"); rc=$?
check "$rc|$(echo "$out" | head -1 | cut -c1-12)|$(echo "$out" | tail -1)" "0|WARN mirror:|b: nothing to say" "a bare tend: the mirror first, then the repos; its WARN lines exit 0"
check "$(grep -c '^---$' "$T/rsync.args")" 2 "  both hosts pulled"
rm -f "$T/rsync.args"
TEND_RSYNC="$T/rsync-rec" TEND_SYNC="$T/quiet" python3 "$M/bin/tend" "$T/b" > /dev/null
check "$([ -e "$T/rsync.args" ]; echo $?)" 1 "  tend <checkout>: no mirror"
TEND_RSYNC="$T/rsync-rec" python3 "$M/bin/tend" --list > /dev/null
check "$([ -e "$T/rsync.args" ]; echo $?)" 1 "  tend --list: no mirror"
# a torn registry: nothing pulled (the fence fails closed)
head -c 30 "$CLAUDE_REPOS_JSON" > "$T/torn.json"
out=$(CLAUDE_REPOS_JSON="$T/torn.json" TEND_RSYNC="$T/rsync-rec" python3 "$M/bin/tend" --mirror); rc=$?
check "$rc|$([ -e "$T/rsync.args" ]; echo $?)" "1|1" "a torn registry: exit 1, no rsync run"
echo "$out" | grep -q "^WARN mirror: the registry .* does not read, so no confidential scope's folders can be told — nothing pulled$"; check $? 0 "  one line says why"
# a mirror folder that is a link (into a shared drive, say): never pulled through
rm -rf "$MD"; mkdir -p "$T/drive" "$MD"; ln -s "$T/drive" "$MD/peer-a"
out=$(TEND_RSYNC="$T/rsync-rec" python3 "$M/bin/tend" --mirror)
echo "$out" | grep -q "^WARN mirror peer-a: $MD/peer-a is a link — never pulled through one"; check $? 0 "a host's folder that is a link: refused, naming it"
check "$(cat "$T/rsync.args" 2>/dev/null | grep -c "$MD/peer-a/")|$(ls -A "$T/drive" | wc -l | tr -d ' ')" "0|0" "  and no rsync writes through it"
rm -f "$MD/peer-a" "$T/rsync.args"; rm -rf "$MD"
mkdir -p "$MD/peer-a" "$T/drive/transcripts/sec"; ln -s "$T/drive" "$MD/peer-a/projects"   # a layer below the host folder
out=$(TEND_RSYNC="$T/rsync-rec" python3 "$M/bin/tend" --mirror)
echo "$out" | grep -q "^WARN mirror peer-a: $MD/peer-a/projects is a link — never pulled through one"; check $? 0 "  and a layer below it, projects/: refused"
check "$([ -d "$T/drive/transcripts/sec" ]; echo $?)" 0 "  the link's target untouched (no prune through it)"
rm -rf "$MD" "$T/drive" "$T/rsync.args"
# a bare tend whose mirror meets a file where a host's folder goes: a WARN, and the repos still tended
mkdir -p "$MD"; : > "$MD/peer-a"
out=$(TEND_RSYNC="$T/rsync-rec" TEND_SYNC="$T/quiet" python3 "$M/bin/tend" 2>&1); rc=$?
check "$rc|$(echo "$out" | grep -c '^WARN mirror peer-a: ')|$(echo "$out" | tail -1)" "0|1|b: nothing to say" "a bare tend: a host's mirror that cannot be made is a WARN, the repos still tended"
rm -rf "$MD" "$T/rsync.args"

# the pull itself, through the real rsync and a stand-in ssh (no network): what lands and what never does
printf 'peer-a\npeer-b\n' > "$(cfg_own wharf/transcript-mirror)"
cat > "$T/ssh" <<'SH'
#!/bin/sh
# rsync's -e: `ssh [options] host command…` — the command runs in that host's stand-in home, as ssh runs it in the login's
while [ $# -gt 0 ]; do
  case "$1" in -o|-l|-p) shift 2 ;; -*) shift ;; *) break ;; esac
done
host=$1; shift
echo "$host" >> "$TEND_SSH_LOG"
cd "$TEND_SSH_ROOT/remote-$host" 2>/dev/null || { echo "ssh: connect to host $host: Connection refused" >&2; exit 255; }
exec sh -c "$*"
SH
chmod +x "$T/ssh"
R="$T/remote-peer-a"
put() { mkdir -p "$(dirname "$R/$1")"; echo '{"sessionId": "x"}' > "$R/$1"; }
put projects/transcripts/open/a.jsonl; put projects/transcripts/sec/b.jsonl; put projects/transcripts/cli-x/c.jsonl
put projects/transcripts/open/notes.md
put .claude/projects/-Users-z-projects-open/d.jsonl; put .claude/projects/-Users-z-projects-open/memory/m.md
put .claude/projects/-Users-z-projects-sec/e.jsonl; put .claude/projects/-Users-z-projects-Sec--claude-worktrees-t/f.jsonl
put .claude/projects/-Users-z-projects-cli-yx/g.jsonl; put .claude-f/projects/-Users-z-projects-open--claude-worktrees-w/h.jsonl
put .claude/projects/-Users-z-work-q/i.jsonl; put .claude/settings.json; put projects/open/README.md
put projects/transcripts/acme/j.jsonl; put .claude/projects/-Users-z-projects-clients-acme/k.jsonl   # clients*me takes clients/acme
put .claude/projects/-Users-z-projects-lab/l.jsonl; put projects/transcripts/lab/n.jsonl            # an absolute entry, here's home
put .claude/projects/-Users-z-projects-foo-bar/o.jsonl                                              # foo[._]bar's slug
put .claude/projects/-Users-z-projects-foo5bar/p.jsonl   # foo[.-_]bar's range takes 5, a key this registry lacks
put .claude/projects/-Users-z-projects-x-y/q.jsonl       # x[!_]y takes x.y, a key this registry lacks
put projects/transcripts/zedxq/r.jsonl                   # zed[^x]q: fnmatch reads ^ as a literal, rsync as a negation
ln -s /etc/hostname "$R/.claude/projects/-Users-z-projects-open/link.jsonl"
printf '{"repos": {"b": {}, "sec": {}, "open": {}, "clients/acme": {}, "foo.bar": {}},\n "scopes": {"node": {"repos": ["sec", "cli-*x", "clients*me", "foo[._]bar", "foo[.-_]bar", "x[!_]y", "zed[^x]q", "%s"], "confidential": true},\n  "pub": {"repos": ["open"]}}}\n' "$T/u/projects/lab" > "$CLAUDE_REPOS_JSON"
if command -v rsync > /dev/null; then
  export TEND_SSH="$T/ssh" TEND_SSH_ROOT="$T" TEND_SSH_LOG="$T/ssh.log"
  out=$(python3 "$M/bin/tend" --mirror 2>&1); rc=$?
  got=$(cd "$MD/peer-a" && find . -type f | LC_ALL=C sort | paste -sd ' ' -)
  check "$got" "./.claude-f/projects/-Users-z-projects-open--claude-worktrees-w/h.jsonl ./.claude/projects/-Users-z-projects-open/d.jsonl ./projects/transcripts/open/a.jsonl" \
    "the real rsync: the open scope's transcripts only — no confidential folder (either case, a glob's, a glob's nested key, an absolute entry by its key, a class, a range, a negation, a leading ^), no memory, settings, other layout or link"
  check "$(find "$MD/peer-a" -type l | wc -l | tr -d ' ')" 0 "  no link in the mirror"
  check "$rc|$(echo "$out" | grep -c "^mirror peer-a: 3 transcript(s) in $MD/peer-a\$")|$(echo "$out" | grep -c '^WARN mirror peer-b: rsync exit ')" "1|1|1" \
    "  one line per host: peer-a pulled with nothing for the prune to remove (rsync's own excludes), peer-b unreachable (a WARN, exit 1 under --mirror)"
  check "$([ -s "$MD/peer-a.at" ] && [ ! -e "$MD/peer-b.at" ]; echo $?)" 0 "  a whole pull stamps its host, a failed one does not"
  # the scope made confidential since the last pull: rsync's --delete keeps an excluded folder, the prune removes it
  printf '{"repos": {"b": {}, "sec": {}, "open": {}, "clients/acme": {}, "foo.bar": {}},\n "scopes": {"node": {"repos": ["sec", "cli-*x", "clients*me", "foo[._]bar", "foo[.-_]bar", "x[!_]y", "zed[^x]q", "%s", "open"], "confidential": true}}}\n' "$T/u/projects/lab" > "$CLAUDE_REPOS_JSON"
  out=$(python3 "$M/bin/tend" --mirror 2>&1)
  check "$(cd "$MD/peer-a" && find . -type f | wc -l | tr -d ' ')" 0 "a scope made confidential: its mirrored folders removed at the next pull"
  echo "$out" | grep -q "^mirror peer-a: 0 transcript(s) in $MD/peer-a, 3 fenced folder(s) removed\$"; check $? 0 "  and said"
else
  # a self-hosted Linux runner's image gains rsync at its next --runner install (ci-provider's RUNNER_CONTAINERFILE);
  # the argument cases above ran, the pull itself did not
  echo "  --   no rsync on this host: the end-to-end pull did not run (the argument cases above did)"
fi

echo "the core's mirror rule, shape by shape, for keys only the other host clones (never narrower than entry_takes)"
check "$(python3 - "$M/../regatta/hooks" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import common as c
P = str(c.PROJECTS)
cases = [([P + "/client-*"], [], ".claude/projects/-Users-z-projects-client-new/s.jsonl", "fenced"),
         (["x[!a]y"], [], "projects/transcripts/xAy/s.jsonl", "fenced"),
         (["a[0-z]b"], [], ".claude/projects/-Users-z-projects-a-b/s.jsonl", "fenced"),
         (["a[1]"], ["a[1]"], "projects/transcripts/a[1]/s.jsonl", "fenced"),
         (["a[1]"], ["a[1]"], ".claude/projects/-Users-z-projects-a-1-/s.jsonl", "fenced"),
         (["foo[.-_]bar"], [], ".claude/projects/-Users-z-projects-foo5bar/s.jsonl", "fenced"),
         (["x[!_]y"], [], ".claude/projects/-Users-z-projects-x-y/s.jsonl", "fenced"),
         (["a[0-9]b"], [], ".claude/projects/-Users-z-projects-open/s.jsonl", "quote"),
         (["sec"], ["sec"], ".claude/projects/-Users-z-work-q/s.jsonl", "unknown"),
         (["sec"], ["sec"], ".claude/projects/-Users-z-projects-transcripts-sec/s.jsonl", "fenced"),
         (["sec"], ["sec"], ".claude/projects/-Users-z-projects-transcripts-sec-sub/s.jsonl", "fenced"),
         (["sec"], ["sec"], ".claude/projects/-Users-z-projects-transcripts-open/s.jsonl", "quote"),
         (["x[!]a]y"], [], "projects/transcripts/xby/s.jsonl", "fenced"),
         (["x[!]a]y"], [], ".claude/projects/-U-projects-xby/s.jsonl", "fenced"),
         (["/srv/work/sec"], [], ".claude/projects/-Users-z-projects-transcripts-sec/s.jsonl", "fenced"),
         (["x[^-a]y"], [], "projects/transcripts/x_y/s.jsonl", "fenced"),
         (["caf\u00e9"], ["caf\u00e9"], "projects/transcripts/cafe\u0301/s.jsonl", "fenced"),
         (["caf\u00e9"], ["caf\u00e9"], ".claude/projects/-Users-z-projects-cafe-/s.jsonl", "fenced"),
         (["a\U0001F600b"], [], ".claude/projects/-Users-z-projects-a--b/s.jsonl", "fenced"),
         (["clients*"], ["clients/acme"], "projects/transcripts/newco/s.jsonl", "fenced"),
         (["client*-app"], [], "projects/transcripts/beta-app/s.jsonl", "fenced"),
         (["client*-app"], [], "projects/transcripts/open/s.jsonl", "quote"),
         (["a[b"], [], ".claude/projects/-U-projects-a-b/s.jsonl", "fenced"),
         (["caf?"], [], "projects/transcripts/cafe\u0301/s.jsonl", "fenced"),
         (["x[A-c]y"], [], "projects/transcripts/xdy/s.jsonl", "fenced"),
         (["foo[.-_]bar"], [], "projects/transcripts/fooxbar/s.jsonl", "fenced")]
bad = []
for entries, keys, rel, want in cases:
    reg = {"repos": {k: {} for k in keys + ["open"]}, "scopes": {"n": {"repos": entries, "confidential": True}}}
    got = c.mirror_fence(reg=reg)(rel)
    if got != want:
        bad.append("%s %s: %s" % (entries, rel, got))
print("; ".join(bad) or "all")
PY
)" all "an absolute glob, a negated class, a range over punctuation, a key that is its own glob, a leading ^ and a negation, a session in the archive folder, a ] right after [!"

echo "install.sh --schedule: the hourly job, handed to the clock (dry runs only: a live write)"
mkdir -p "$T/la"
out=$(CLOCK_LAUNCH_DIR="$T/la" sh "$M/install.sh" --schedule --dry-run 2>&1); rc=$?
check "$rc|$(echo "$out" | grep -c 'dev.regatta.wharf.transcript-mirror.plist')|$(echo "$out" | grep -c '<string>--mirror</string>')|$(ls -A "$T/la" | wc -l | tr -d ' ')" "0|1|1|0" \
  "--schedule --dry-run: the clock's plist for tend --mirror under the mirror's label, nothing written"
rm -f "$(cfg_own wharf/transcript-mirror)"
out=$(CLOCK_LAUNCH_DIR="$T/la" sh "$M/install.sh" --schedule --dry-run 2>&1); rc=$?
check "$rc|$(echo "$out" | grep -c 'names no host — no mirror to schedule')" "1|1" "  no host listed: refused, nothing to pull"
printf '#\nhosts\npeer-a\n' > "$(cfg_own wharf/transcript-mirror)"
out=$(CLOCK_LAUNCH_DIR="$T/la" sh "$M/install.sh" --schedule --dry-run 2>&1); rc=$?
check "$rc|$(echo "$out" | grep -c 'reads no host it would pull')|$(ls -A "$T/la" | wc -l | tr -d ' ')" "1|1|0" "  a list tend reads no host from (it opens with a note): refused, as tend reads it"
echo peer-a > "$(cfg_own wharf/transcript-mirror)"
for typo in --dryrun -n; do
  out=$(CLOCK_LAUNCH_DIR="$T/la" sh "$M/install.sh" --schedule "$typo" 2>&1); rc=$?
  check "$rc|$(ls -A "$T/la" | wc -l | tr -d ' ')" "2|0" "  --schedule $typo: a usage error, never the live write"
done
out=$(CLOCK_LAUNCH_DIR="$T/la" sh "$M/install.sh" --schedule --dry-run extra 2>&1); rc=$?
check "$rc|$(ls -A "$T/la" | wc -l | tr -d ' ')" "2|0" "  a word after --dry-run: a usage error"

echo "sync.py: the overlay's bootstrap.sh --config where its checkout moved (config-on-move, 2026-12-02)"
# A stand-in overlay, a primary checkout on main whose bootstrap.sh logs each run (its verb and HEAD) into the config
# dir it was given; that dir's marker names it. The session start's two steps (config_notes, spawn_config) run from
# sync.py as a module, in place (REGATTA_CONFIG_ON_MOVE=inline) unless a case says otherwise, under a pinned claude-host.
export REGATTA_CONFIG="$T/ovl-config"; OV="$T/ovl"; mkdir -p "$(cfg_own regatta)"
OG() { git -C "$OV" -c user.name=fixture -c user.email=fixture "$@"; }
git init -q -b main "$OV"
cat > "$OV/bootstrap.sh" <<'SH'
#!/bin/bash
d=$(cd "$(dirname "$0")" && pwd)
echo "$1 $(git -C "$d" rev-parse --short HEAD)" >> "$REGATTA_CONFIG/runs"
[ -f "$d/fail" ] && { echo "regatta config: a key not written" >&2; exit 1; }
[ -f "$d/hang" ] && { sleep 30; echo late; }
echo "  regatta config: 3 of 3 values"
SH
OG add bootstrap.sh && OG commit -qm one
echo "$OV" > "$(cfg_own regatta/overlay)"
# the core loads under a marker only with its private keys (B2b): neutral ones
echo Owner > "$(cfg_own regatta/owner)"; : > "$(cfg_own regatta/guarded)"; echo "$T/usage" > "$(cfg_own regatta/log-dir)"; echo "$T/u/projects" > "$(cfg_own regatta/projects)"
cat > "$T/cfgstart.py" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("sync", sys.argv[1]); m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
for n in m.config_notes():
    print(n)
m.spawn_config()
PY
cfgstart() { env -u CLAUDE_UNATTENDED -u REGATTA_UNATTENDED ${UN:+CLAUDE_UNATTENDED=1} REGATTA_CLAUDE_HOST="${CH-1}" REGATTA_CONFIG_ON_MOVE="${MODE-inline}" python3 "$T/cfgstart.py" "$M/hooks/sync.py"; }
runs() { grep -c -- --config "$REGATTA_CONFIG/runs" 2>/dev/null || echo 0; }
head1=$(OG rev-parse HEAD)
out=$(cfgstart)
check "$(runs)|$out" "1|" "a first start with no stamp: --config once (its last run unknown), nothing said"
check "$(cat "$(cfg_own regatta/.config-at)")" "$(cd "$OV" && pwd -P) $head1" "  the stamp: the overlay and the HEAD it ran at"
check "$(grep -c '3 of 3 values' "$(cfg_own regatta/.config-run.log)")|$(stat -c %a "$(cfg_own regatta/.config-run.log)" 2>/dev/null || stat -f %Lp "$(cfg_own regatta/.config-run.log)")" "1|600" \
  "  its output in the log, the config dir's alone (0600)"
out=$(cfgstart); check "$(runs)|$out" "1|" "the overlay unmoved: no --config, nothing said"
echo two > "$OV/two.txt"; OG add two.txt; OG commit -qm two
CH=0 cfgstart > /dev/null; check "$(runs)" 1 "moved, outside claude-host: no --config (a Drive link may block an ungranted process)"
MODE=off cfgstart > /dev/null; check "$(runs)" 1 "moved, REGATTA_CONFIG_ON_MOVE=off: no --config"
cfgstart > /dev/null; check "$(runs)|$(tail -1 "$REGATTA_CONFIG/runs")" "2|--config $(OG rev-parse --short HEAD)" "moved, under claude-host: --config again, at the new HEAD"
check "$(cat "$(cfg_own regatta/.config-at)")" "$(cd "$OV" && pwd -P) $(OG rev-parse HEAD)" "  the stamp moved with it"
OG worktree add -q -b claude/x "$T/ovl-wt" 2>/dev/null; echo "$T/ovl-wt" > "$(cfg_own regatta/overlay)"
echo w > "$T/ovl-wt/w.txt"; git -C "$T/ovl-wt" add w.txt; git -C "$T/ovl-wt" -c user.name=fixture -c user.email=fixture commit -qm w
cfgstart > /dev/null; check "$(runs)" 2 "a marker naming a worktree of the overlay: never its copy of the table"
echo "$OV" > "$(cfg_own regatta/overlay)"
OG checkout -q --detach; echo three > "$OV/three.txt"; OG add three.txt; OG commit -qm three; d3=$(OG rev-parse HEAD)
cfgstart > /dev/null; check "$(runs)" 2 "a primary off its main branch (a pinned, detached HEAD): no --config"
OG checkout -q main; OG merge -q --ff-only "$d3"
touch "$OV/fail"; out=$(cfgstart)
check "$(runs)|$out" "3|" "moved, and --config fails: run once, nothing said in the start that ran it (its notes are read before the run)"
check "$(cat "$(cfg_own regatta/.config-at)")" "$(cd "$OV" && pwd -P) $(OG rev-parse HEAD)" "  the stamp written all the same: a failing table waits for the next move"
out=$(UN=1 MODE=off cfgstart); check "$out" "" "  an unattended start says nothing (a dispatched run nobody reads), and keeps it for the next"
out=$(MODE=off cfgstart)
case "$out" in *"⚠ the overlay's config: ovl's bootstrap.sh --config at $(OG rev-parse --short=8 HEAD): exit 1 — regatta config: a key not written"*) r=said;; *) r="$out";; esac
check "$r" said "  the next start says the failure, its last line and the log"
out=$(MODE=off cfgstart); check "$out" "" "  once: the start after says nothing"
out=$(cfgstart); check "$(runs)|$out" "3|" "  and no retry until the overlay moves"
rm -f "$OV/fail"; touch "$OV/hang"; echo four > "$OV/four.txt"; OG add four.txt; OG commit -qm four
s=$(date +%s); REGATTA_CONFIG_BUDGET=2 cfgstart > /dev/null; e=$(( $(date +%s) - s ))
check "$(runs)|$([ "$e" -lt 15 ] && echo bounded || echo "took $e s")" "4|bounded" "a --config past its budget: killed, the start never waits it out"
out=$(MODE=off cfgstart)
case "$out" in *"no end within 2 s"*) r=said;; *) r="$out";; esac; check "$r" said "  and said at the next start"
rm -f "$OV/hang"; echo five > "$OV/five.txt"; OG add five.txt; OG commit -qm five
MODE= cfgstart > /dev/null
for _ in $(seq 1 100); do [ "$(runs)" = 5 ] && break; sleep 0.1; done
check "$(runs)" 5 "the hook's own road (REGATTA_CONFIG_ON_MOVE unset): a detached child runs it"
for _ in $(seq 1 100); do grep -q "$(OG rev-parse HEAD)" "$(cfg_own regatta/.config-at)" && break; sleep 0.1; done
out=$(MODE=off cfgstart); check "$out" "" "  a green run after a failure: the failure is not said again"
echo six > "$OV/six.txt"; OG add six.txt; OG commit -qm six; at6=$(cat "$(cfg_own regatta/.config-at)")
mkdir -p "$(cfg_own lighthouse)"; ln -s "$T/no-drive-mounted" "$(cfg_own lighthouse/drive)"
cfgstart > /dev/null; check "$(runs)|$(cat "$(cfg_own regatta/.config-at)")" "5|$at6" "moved while Drive is away (lighthouse/drive dangles): no --config and no stamp, so its links stay"
mkdir -p "$T/no-drive-mounted"; cfgstart > /dev/null; check "$(runs)" 6 "  Drive back: the next start runs it"
echo seven > "$OV/six.txt"; OG commit -qam seven; echo dirt >> "$OV/bootstrap.sh"
cfgstart > /dev/null; check "$(runs)" 6 "moved, with tracked edits on the primary: no --config (no landed table)"
out=$(MODE=off cfgstart)
case "$out" in *"⚠ the overlay's config: config on move held: bootstrap.sh edited on ovl's primary"*) r=said;; *) r="$out";; esac
check "$r" said "  the hold said at the next attended start, naming the edited path"
out=$(cfgstart); check "$(runs)|$out" "6|" "  once: the start after says nothing, and still runs nothing"
OG checkout -q -- bootstrap.sh
mkdir -p "$OV/.claude"; echo '{}' > "$OV/.claude/settings.json"; OG add .claude/settings.json; OG commit -qm claude
echo '{"x": 1}' > "$OV/.claude/settings.json"
cfgstart > /dev/null; check "$(runs)" 7 "moved, with only .claude/ edited (Claude Code's own settings, which --config never reads): --config runs"
OG checkout -q -- .claude/settings.json

echo "sync.py: automatic invitation acceptance (repos --accept, hourly stamp)"
export REGATTA_CONFIG="$T/inv-config"; mkdir -p "$(cfg_own wharf)"
echo "$M/../.." > "$(cfg_own home)"
printf '{"machine_account": "m", "repos": {"x": {"github": "o/x"}, "y": {"github": "o/y"}}}\n' > "$(cfg_own wharf/repos.json)"
# A scratch copy of wharf holding sync.py, lib/ and a stand-in bin/repos that logs each call.
IV="$T/inv-wharf"; mkdir -p "$IV/hooks" "$IV/lib" "$IV/bin"
cp "$M/hooks/sync.py" "$IV/hooks/sync.py"
cp -R "$M/lib/." "$IV/lib/"
cat > "$IV/bin/repos" <<'PY'
#!/usr/bin/env python3
import os, sys
with open(os.environ["INV_LOG"], "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\n")
PY
chmod +x "$IV/bin/repos"
cat > "$T/invstart.py" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("sync", sys.argv[1]); m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
m.spawn_accept_invitations()
PY
invrun() { env -u CLAUDE_HOOK_NO_GITHUB -u CLAUDE_REPOS_JSON ${NO_GH:+CLAUDE_HOOK_NO_GITHUB=1} INV_LOG="$T/inv.log" REGATTA_ACCEPT_INVITES="${IMODE-inline}" python3 "$T/invstart.py" "$IV/hooks/sync.py"; }
icount() { grep -c '^--accept$' "$T/inv.log" 2>/dev/null || echo 0; }
ISTAMP="$(cfg_own wharf/.invites-checked)"
IMODE=off invrun; check "$(icount)|$([ -e "$ISTAMP" ] && echo yes || echo no)" "0|no" "REGATTA_ACCEPT_INVITES=off: no call, no stamp"
NO_GH=1 invrun; check "$(icount)|$([ -e "$ISTAMP" ] && echo yes || echo no)" "0|no" "CLAUDE_HOOK_NO_GITHUB=1: no call, no stamp"
mv "$(cfg_own wharf/repos.json)" "$T/inv-repos.keep"
invrun; check "$(icount)|$([ -e "$ISTAMP" ] && echo yes || echo no)" "0|no" "no registry: no call, no stamp"
mv "$T/inv-repos.keep" "$(cfg_own wharf/repos.json)"
invrun; check "$(icount)|$([ -f "$ISTAMP" ] && echo yes || echo no)" "1|yes" "first call: runs repos --accept and writes hourly stamp"
invrun; check "$(icount)" 1 "second call within the hour: held by the hourly stamp"
python3 -c 'import os, sys, time; t = time.time() - 3605; os.utime(sys.argv[1], (t, t))' "$ISTAMP"
invrun; check "$(icount)" 2 "past one hour: runs repos --accept again and refreshes stamp"
invrun; check "$(icount)" 2 "refreshed stamp holds another immediate call"
rm -f "$ISTAMP"
IMODE= invrun
for _ in $(seq 1 100); do [ "$(icount)" = 3 ] && break; sleep 0.1; done
check "$(icount)|$([ -f "$ISTAMP" ] && echo yes || echo no)" "3|yes" "detached road (REGATTA_ACCEPT_INVITES unset): child runs repos --accept and stamps"
# End-to-end on a stub API: real sync.py + real repos.accept_invitations with hourly stamp holding a second pass.
env -u CLAUDE_REPOS_JSON -u CLAUDE_HOOK_NO_GITHUB python3 - "$M/hooks/sync.py" "$M/bin/repos" "$ISTAMP" <<'PY' || fails=$((fails+1))
import contextlib, importlib.machinery, importlib.util, io, os, sys
from pathlib import Path
def load(name, path):
    ld = importlib.machinery.SourceFileLoader(name, path)
    spec = importlib.util.spec_from_loader(name, ld)
    mod = importlib.util.module_from_spec(spec)
    ld.exec_module(mod)
    return mod
sync = load("sync_inv_e2e", sys.argv[1])
repos = load("repos_inv_e2e", sys.argv[2])
stamp = Path(sys.argv[3])
stamp.unlink(missing_ok=True)
calls = []
def stub_api(method, path, body=None, tok=None, timeout=15):
    calls.append((method, path))
    if path == "/user":
        return 200, {"login": "m"}
    if path == "/user/repository_invitations":
        return 200, [
            {"id": 10, "repository": {"full_name": "o/x"}, "inviter": {"login": "o"}},
            {"id": 11, "repository": {"full_name": "o/y"}, "inviter": {"login": "other"}},
            {"id": 12, "repository": {"full_name": "o/unlisted"}, "inviter": {"login": "o"}},
        ]
    if method == "PATCH" and path == "/user/repository_invitations/10":
        return 204, None
    return 404, None
repos.common.api = stub_api
repos.common.token = lambda: "t"
sync.accept_invitations_run = lambda: repos.accept_invitations(repos.load())
os.environ["REGATTA_ACCEPT_INVITES"] = "inline"
os.environ.pop("CLAUDE_HOOK_NO_GITHUB", None)
with contextlib.redirect_stdout(io.StringIO()):
    sync.spawn_accept_invitations()
first_calls = list(calls)
with contextlib.redirect_stdout(io.StringIO()):
    sync.spawn_accept_invitations()
patches = [c for c in first_calls if c[0] == "PATCH"]
assert patches == [("PATCH", "/user/repository_invitations/10")], patches
assert calls == first_calls, (first_calls, calls)
print("  ok   stub-API end-to-end: owner invite accepted, other/unlisted left, second call held by hourly stamp")

# A second start cannot pass the same check while the first holds its lock, even before a stamp exists.
import fcntl
from concurrent.futures import ThreadPoolExecutor
stamp.unlink()
with open(stamp.with_name(stamp.name + ".lock"), "a") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    assert not sync.invites_due(stamp), "another start passed the held lock"
    assert not stamp.exists(), "a start that lost the lock wrote the stamp"
with ThreadPoolExecutor(max_workers=8) as pool:
    due = list(pool.map(lambda _: sync.invites_due(stamp), range(8)))
assert due.count(True) == 1, due
future = sync.time.time() + 60
os.utime(stamp, (future, future))
assert not sync.invites_due(stamp), "a backwards clock step reopened the hourly window"
print("  ok   simultaneous starts: one hourly pass, held lock skips, backwards clock keeps the stamp")
PY
unset REGATTA_CONFIG
[ "$fails" = 0 ] && echo "all ok" || { echo "$fails FAILED"; exit 1; }
