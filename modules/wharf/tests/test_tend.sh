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
clocked() {   # a check of what the clock is handed; wharf-runs' clock is not public, so the published tree has none
  if [ -f "$M/../wharf-runs/bin/clock" ]; then check "$@"; else echo "  SKIP $3 (wharf-runs' clock is not in this tree)"; fi
}
out=$(CLOCK_LAUNCH_DIR="$T/la" sh "$M/install.sh" --schedule --dry-run 2>&1); rc=$?
clocked "$rc|$(echo "$out" | grep -c 'dev.regatta.wharf.transcript-mirror.plist')|$(echo "$out" | grep -c '<string>--mirror</string>')|$(ls -A "$T/la" | wc -l | tr -d ' ')" "0|1|1|0" \
  "--schedule --dry-run: the clock's plist for tend --mirror under the mirror's label, nothing written"
rm -f "$(cfg_own wharf/transcript-mirror)"
out=$(CLOCK_LAUNCH_DIR="$T/la" sh "$M/install.sh" --schedule --dry-run 2>&1); rc=$?
clocked "$rc|$(echo "$out" | grep -c 'transcript-mirror names no host to pull; and .* does not say this host is a berth')|$(ls -A "$T/la" | wc -l | tr -d ' ')" "1|1|0" "  no host listed, on a host that is no berth: refused, both reasons said"
printf '#\nhosts\npeer-a\n' > "$(cfg_own wharf/transcript-mirror)"
out=$(CLOCK_LAUNCH_DIR="$T/la" sh "$M/install.sh" --schedule --dry-run 2>&1); rc=$?
clocked "$rc|$(echo "$out" | grep -c 'reads no host it would pull (exit 1); and .* does not say this host is a berth')|$(ls -A "$T/la" | wc -l | tr -d ' ')" "1|1|0" "  a list tend reads no host from (it opens with a note): refused, as tend reads it"
printf 'peer-a\n# peer-b pushes now\n' > "$(cfg_own wharf/transcript-mirror)"
b_dir="$(dirname "$(cfg_own wharf/transcript-mirror)")/transcripts/peer-b"; mkdir -p "$b_dir"
out=$(CLOCK_LAUNCH_DIR="$T/la" sh "$M/install.sh" --schedule --dry-run 2>&1); rc=$?
seen=$(python3 "$M/bin/tend" --mirror --dry-run 2>&1); seen_rc=$?
clocked "$rc|$(echo "$out" | grep -c 'dev.regatta.wharf.transcript-mirror.plist')|$seen_rc|$(echo "$seen" | grep -c 'holds peer-b but')|$(ls -A "$T/la" | wc -l | tr -d ' ')" "0|1|0|1|0" \
  "  a pushed host's folder the prune holds back: warned of, and the pull is scheduled all the same"
rmdir "$b_dir"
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
# the core whose installer that bootstrap.sh hands on to (coding-scope S6): a stand-in, so a case may edit and move it
IC="$T/inst-core"; INST=modules/lighthouse/libexec/overlay; mkdir -p "$IC/modules/lighthouse/libexec"
IG() { git -C "$IC" -c user.name=fixture -c user.email=fixture "$@"; }
git init -q -b main "$IC"; echo one > "$IC/$INST"; IG add -A; IG commit -qm one
ih() { python3 -c 'import hashlib, sys; print(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest()[:12])' "$IC/$INST"; }
cat > "$T/cfgstart.py" <<'PY'
import importlib.util, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("sync", sys.argv[1]); m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
if not (m.config_core() / "modules/regatta/hooks/common.py").is_file():
    print("config_core names no core: %s" % m.config_core())
m.config_core = lambda: Path(sys.argv[2]).resolve()
slow, git = sys.argv[3:], m.git   # git out of time: `judged` as the hold is judged again, `core` in the core alone
def late(*a, **k):
    if slow == ["judged"] or a[0] == m.config_core() and "status" in a:
        raise m.subprocess.TimeoutExpired("git", 30)
    return git(*a, **k)
if slow == ["judged"]:
    m.config_judged = late
elif slow:
    m.git = late
for n in m.config_notes():
    print(n)
m.spawn_config()
PY
cfgstart() { env -u CLAUDE_UNATTENDED -u REGATTA_UNATTENDED ${UN:+CLAUDE_UNATTENDED=1} REGATTA_CLAUDE_HOST="${CH-1}" REGATTA_CONFIG_ON_MOVE="${MODE-inline}" python3 "$T/cfgstart.py" "$M/hooks/sync.py" "$IC" ${SLOW:+"$SLOW"}; }
runs() { grep -c -- --config "$REGATTA_CONFIG/runs" 2>/dev/null || echo 0; }
head1=$(OG rev-parse HEAD)
out=$(cfgstart)
check "$(runs)|$out" "1|" "a first start with no stamp: --config once (its last run unknown), nothing said"
check "$(cat "$(cfg_own regatta/.config-at)")" "$(cd "$OV" && pwd -P) $head1 $(ih)" "  the stamp: the overlay, the HEAD it ran at and the installer's hash"
check "$(grep -c '3 of 3 values' "$(cfg_own regatta/.config-run.log)")|$(stat -c %a "$(cfg_own regatta/.config-run.log)" 2>/dev/null || stat -f %Lp "$(cfg_own regatta/.config-run.log)")" "1|600" \
  "  its output in the log, the config dir's alone (0600)"
out=$(cfgstart); check "$(runs)|$out" "1|" "the overlay unmoved: no --config, nothing said"
echo two > "$OV/two.txt"; OG add two.txt; OG commit -qm two
CH=0 cfgstart > /dev/null; check "$(runs)" 1 "moved, outside claude-host: no --config (a Drive link may block an ungranted process)"
MODE=off cfgstart > /dev/null; check "$(runs)" 1 "moved, REGATTA_CONFIG_ON_MOVE=off: no --config"
cfgstart > /dev/null; check "$(runs)|$(tail -1 "$REGATTA_CONFIG/runs")" "2|--config $(OG rev-parse --short HEAD)" "moved, under claude-host: --config again, at the new HEAD"
check "$(cat "$(cfg_own regatta/.config-at)")" "$(cd "$OV" && pwd -P) $(OG rev-parse HEAD) $(ih)" "  the stamp moved with it"
OG worktree add -q -b claude/x "$T/ovl-wt" 2>/dev/null; echo "$T/ovl-wt" > "$(cfg_own regatta/overlay)"
echo w > "$T/ovl-wt/w.txt"; git -C "$T/ovl-wt" add w.txt; git -C "$T/ovl-wt" -c user.name=fixture -c user.email=fixture commit -qm w
cfgstart > /dev/null; check "$(runs)" 2 "a marker naming a worktree of the overlay: never its copy of the table"
echo "$OV" > "$(cfg_own regatta/overlay)"
OG checkout -q --detach; echo three > "$OV/three.txt"; OG add three.txt; OG commit -qm three; d3=$(OG rev-parse HEAD)
cfgstart > /dev/null; check "$(runs)" 2 "a primary off its main branch (a pinned, detached HEAD): no --config"
OG checkout -q main; OG merge -q --ff-only "$d3"
touch "$OV/fail"; out=$(cfgstart)
check "$(runs)|$out" "3|" "moved, and --config fails: run once, nothing said in the start that ran it (its notes are read before the run)"
check "$(cat "$(cfg_own regatta/.config-at)")" "$(cd "$OV" && pwd -P) $(OG rev-parse HEAD) $(ih)" "  the stamp written all the same: a failing table waits for the next move"
out=$(UN=1 MODE=off cfgstart); check "$out" "" "  an unattended start says nothing (a dispatched run nobody reads), and keeps it for the next"
out=$(MODE=off cfgstart)
case "$out" in *"⚠ the overlay's config: ovl's bootstrap.sh --config at $(OG rev-parse --short=8 HEAD), installer $(ih): exit 1 — regatta config: a key not written"*) r=said;; *) r="$out";; esac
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
# the installer lives in the core (coding-scope S6): its change is no commit of the overlay's
echo x > "$IC/other.txt"; IG add other.txt; IG commit -qm other
cfgstart > /dev/null; check "$(runs)" 7 "the core moved, its installer the same: no --config (never one per landing there)"
echo two > "$IC/$INST"; out=$(cfgstart); check "$(runs)|$out" "7|" "the installer edited in the core, uncommitted: no --config"
out=$(MODE=off cfgstart)
case "$out" in *"config on move held: $INST edited in inst-core's checkout; ovl's --config waits"*) r=said;; *) r="$out";; esac
check "$r" said "  the hold said at the next attended start, naming the installer"
IG checkout -q -- "$INST"; out=$(cfgstart); check "$(runs)|$out" "7|" "the edit put back: nothing held, nothing run, nothing said"
echo two > "$IC/$INST"; cfgstart > /dev/null; IG checkout -q -- "$INST"
out=$(MODE=off cfgstart); check "$out" "" "  a hold not said yet, its edit put back: never said"
echo two > "$IC/$INST"; cfgstart > /dev/null; IG checkout -q -- "$INST"
out=$(CH=0 MODE=off cfgstart); check "$out" "" "  nor at a start outside claude-host"
cp "$IC/.git/index" "$T/index.inst"; echo "another size, or the kept index reads it as clean" > "$IC/$INST"; echo junk > "$IC/.git/index"; out=$(cfgstart)
check "$(runs)|$(cat "$(cfg_own regatta/.config-run.held)")" "7|config on move held: git did not answer in inst-core's checkout, whose installer it runs; ovl's --config waits until that is landed or put back" \
  "  an edit where git does not answer: held, never run as landed"
cp "$T/index.inst" "$IC/.git/index"; IG checkout -q -- "$INST"; cfgstart > /dev/null; check "$(runs)" 7 "  git answering again, the edit put back: nothing run"
echo two > "$IC/$INST"; out=$(SLOW=core cfgstart); check "$(runs)|$out|$(cut -d\; -f1 "$(cfg_own regatta/.config-run.held)")" \
  "7||config on move held: git did not answer in inst-core's checkout, whose installer it runs" "  git out of time there: the same hold, no raw error"
IG checkout -q -- "$INST"; cfgstart > /dev/null
echo two > "$IC/$INST"; cfgstart > /dev/null; out=$(MODE=off cfgstart)
case "$out" in *"config on move held: $INST edited in inst-core's checkout"*) r=said;; *) r="$out";; esac
check "$r" said "  the same edit made again later: said again"
IG checkout -q -b claude/y; IG commit -qam two; out=$(cfgstart)
check "$(runs)" 7 "the installer's change committed on a branch the core's primary is on: no --config"
case "$out" in *"inst-core's primary, whose installer it runs, is on claude/y"*) r=said;; *) r="$out";; esac
check "$r" said "  the new hold said at that very start (one stood before, so it is judged again), naming the branch"
IG checkout -q main; IG merge -q --ff-only claude/y; out=$(cfgstart)
check "$(runs)|$(cat "$(cfg_own regatta/.config-at)")" "8|$(cd "$OV" && pwd -P) $(OG rev-parse HEAD) $(ih)" \
  "the installer's change on the core's main, the overlay unmoved: --config again, stamped with its hash"
cfgstart > /dev/null; check "$(runs)" 8 "  once: the start after runs nothing"
echo "$(cd "$OV" && pwd -P) $(OG rev-parse HEAD)" > "$(cfg_own regatta/.config-at)"
cfgstart > /dev/null; check "$(runs)" 9 "a stamp from before the hash: --config once more"
# --config failing alike after an installer-only change: a line of its own; and a hold never replaces a failure not said yet
touch "$OV/fail"; echo three > "$IC/$INST"; IG commit -qam three; cfgstart > /dev/null; MODE=off cfgstart > /dev/null
echo four > "$IC/$INST"; IG commit -qam four; cfgstart > /dev/null; f4=$(ih)
echo five > "$IC/$INST"; UN=1 cfgstart > /dev/null; IG checkout -q -- "$INST"; out=$(MODE=off cfgstart)
case "$out" in *held*) r="$out";; *"installer $f4: exit 1"*) r=said;; *) r="$out";; esac
check "$(runs)|$r" "11|said" "a second installer failing as the first did: said, and kept through an edit made and put back"
echo six > "$IC/$INST"; IG commit -qam six; cfgstart > /dev/null; f6=$(ih); echo seven > "$IC/$INST"; UN=1 cfgstart > /dev/null
out=$(SLOW=judged MODE=off cfgstart); case "$out" in *held*) r="$out";; *"installer $f6: exit 1"*) r=said;; *) r="$out";; esac
check "$(runs)|$r" "12|said" "git out of time as the hold is judged again: the failure said all the same, the hold left for later"
IG checkout -q -- "$INST"
rm -f "$OV/fail"
IG rm -q "$INST"; IG commit -qm gone; cfgstart > /dev/null
check "$(runs)|$(cat "$(cfg_own regatta/.config-at)")" "13|$(cd "$OV" && pwd -P) $(OG rev-parse HEAD)" "a core with no installer: the overlay's HEAD alone"
IG checkout -q --detach; mkdir -p "$IC/${INST%/*}"; echo pin > "$IC/$INST"; IG add "$INST"; IG commit -qm pin; cfgstart > /dev/null
check "$(runs)|$(cat "$(cfg_own regatta/.config-run.held)")" "14|" "a core on a detached HEAD: a pin, so --config runs its installer and nothing is held"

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

echo "mirror-push-split S2: push key, --mirror --counts, window scan, text fence and NAS spy"
S2="$T/s2"
mkdir -p "$S2/cfg/regatta" "$S2/cfg/wharf" "$S2/cfg/wharf-runs" "$S2/cfg/lighthouse" "$S2/u" "$S2/real" "$S2/net" "$S2/out"
ln -s "$S2/real" "$S2/projects"
echo here > "$S2/cfg/wharf-runs/host"
echo "$S2/projects" > "$S2/cfg/regatta/projects"
echo "$S2/net" > "$S2/cfg/lighthouse/nas"
printf 'guardrepo\n' > "$S2/cfg/regatta/guarded"
printf 'here\npeer-a\npeer-b\n' > "$S2/cfg/lighthouse/hosts"   # the push list's berths, for the open scope below
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$S2/gitconfig"
env -u CLAUDE_REPOS_JSON -u ACCOUNTS_FILE -u ACCOUNT_ORCA_FILE -u REGATTA_PROJECTS -u REGATTA_CONFIG \
  HOME="$S2/u" REGATTA_CONFIG="$S2/cfg" REGATTA_PROJECTS="$S2/projects" GIT_CONFIG_GLOBAL="$S2/gitconfig" \
  python3 - "$M/bin/tend" "$S2" "$M/lib" "$M/../regatta/hooks" <<'PY' || fails=$((fails+1))
import builtins
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from unittest import mock

TEND_PATH, S2 = Path(sys.argv[1]), Path(sys.argv[2])
sys.path[:0] = [sys.argv[3], sys.argv[4]]
CFG, U, REAL, P, NAS, OUT = S2 / "cfg", S2 / "u", S2 / "real", S2 / "projects", S2 / "net", S2 / "out"
REGISTRY = CFG / "wharf" / "repos.json"
ACCOUNTS = CFG / "lighthouse" / "accounts.json"
ORCA = U / ".claude" / "account-orca.json"
MIRROR_PULL = CFG / "wharf" / "transcript-mirror"
MIRROR_TO = CFG / "wharf" / "transcript-mirror-to"


def git(at, *args):
    subprocess.run(["git", "-C", str(at), *args], check=True, capture_output=True)


def mkrepo(at, commit=True):
    at.mkdir(parents=True, exist_ok=True)
    git(at, "init", "-q")
    if commit:
        git(at, "commit", "-q", "--allow-empty", "-m", "init")
    return at


def slug(p):
    return re.sub(r"[^A-Za-z0-9]", "-", str(p))


def write_jsonl(path, lines, age_days=0):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = b"".join(l if isinstance(l, bytes) else (json.dumps(l) + "\n").encode("utf-8") for l in lines)
    path.write_bytes(data)
    if age_days:
        t = time.time() - age_days * 86400
        os.utime(path, (t, t))
    return len(data)


def run_tend(*args, extra_env=None):
    env = dict(os.environ)
    if extra_env:
        env.update(extra_env)
    return subprocess.run([sys.executable, str(TEND_PATH), *args], capture_output=True, text=True, env=env)


def load_tend():
    ld = importlib.machinery.SourceFileLoader("tend_s2_mod", str(TEND_PATH))
    spec = importlib.util.spec_from_loader("tend_s2_mod", ld)
    mod = importlib.util.module_from_spec(spec)
    ld.exec_module(mod)
    return mod


strace = shutil.which("strace")
if strace:
    probe = subprocess.run([strace, "-qq", "-o", str(S2 / "strace-probe.log"), sys.executable, "-c", "pass"],
                           capture_output=True)
    if probe.returncode:
        print("  --   strace cannot trace here; the NAS lookup spy still runs (git syscalls unverified)")
        strace = None


class Spy:
    LSTAT = ("lstat", "readlink")

    def __init__(self, nas_root):
        self.nas = str(nas_root)
        self.seen, self.opened, self.busy = [], [], False
        self.strace = strace
        self.realpath, self.run = os.path.realpath, subprocess.run

    def look(self, name, path, base="/", follow=True):
        if self.busy or isinstance(path, int):
            return
        self.busy = True
        typed = os.path.join(base, os.fsdecode(path))
        folder, last = os.path.split(typed)
        led = self.realpath(typed) if follow else os.path.join(self.realpath(folder), last)
        self.busy = False
        if name in ("open", "os.open"):
            self.opened.append(typed)
        if any((x + "/").startswith(self.nas + "/") for x in (typed, led)):
            self.seen.append((name, typed))

    def wrap(self, owner, name, label=None):
        real, spy, tag = getattr(owner, name), self, label or name

        class Call:
            def __call__(self, path=".", *a, **kw):
                follow = tag not in spy.LSTAT
                if tag == "os.open" and len(a) >= 1 and isinstance(a[0], int) and (a[0] & getattr(os, "O_NOFOLLOW", 0)):
                    follow = False
                spy.look(tag, path, follow=follow)
                return real(path, *a, **kw)
        return mock.patch.object(owner, name, Call())

    def git(self, cmd, *a, **kw):
        here = cmd[cmd.index("-C") + 1] if "-C" in cmd else "/"
        self.look("git -C", here)
        if not self.strace:
            return self.run(cmd, *a, **kw)
        log = S2 / "strace.log"
        r = self.run([self.strace, "-f", "-qq", "-e", "trace=file", "-o", str(log), *cmd], *a, **kw)
        for line in log.read_text(errors="replace").splitlines():
            m = re.search(r'(\w+)\([^"]*"((?:[^"\\]|\\.)*)"', line)
            if m and m[1] != "execve":
                self.look("git " + m[1], m[2], here, "readlink" not in m[1] and m[1] != "lstat" and "NOFOLLOW" not in line)
                if m[1] == "chdir" and line.rstrip().endswith("= 0"):
                    here = os.path.join(here, m[2])
        return r

    def __enter__(self):
        self.patches = [self.wrap(os, n) for n in ("stat", "lstat", "readlink", "listdir", "scandir")]
        self.patches += [self.wrap(os, "open", "os.open"), self.wrap(os.path, "realpath"),
                         self.wrap(builtins, "open"), self.wrap(io, "open"), mock.patch.object(subprocess, "run", self.git)]
        for p in self.patches:
            p.start()
        return self

    def __exit__(self, *_):
        for p in self.patches:
            p.stop()


# Seed repositories: open, guardrepo, sec (+ local wt + NAS worktree record), sec-x, other, glob-taken wt & plain sub.
open_r = mkrepo(REAL / "open")
guard_r = mkrepo(REAL / "guardrepo")
sec_r = mkrepo(REAL / "sec")
sec_x_r = mkrepo(REAL / "sec-x")
other_r = mkrepo(REAL / "other")
git(sec_r, "worktree", "add", "-q", "--detach", str(REAL / "wt-sec"))
# Synthetic NAS worktree record in sec/.git/worktrees/nas-wt/gitdir (local file naming a NAS path).
nas_wt_rec = sec_r / ".git" / "worktrees" / "nas-wt"
nas_wt_rec.mkdir(parents=True)
(nas_wt_rec / "gitdir").write_text(f"{NAS}/projects/sec-wt/.git\n")
# Open repo's linked worktree and plain subfolder taken by confidential globs; open itself must stay open.
git(open_r, "worktree", "add", "-q", "--detach", str(REAL / "wt-glob-1"))
(open_r / "sub-1").mkdir()
(open_r / "sub-empty" / ".git").mkdir(parents=True)

REGISTRY.write_text(json.dumps({
    "repos": {"open": {}, "guardrepo": {}, "sec": {}, "sec-x": {}},
    "scopes": {"shut": {"confidential": True, "repos": ["sec", "wt-glob-*", "open/sub-*"]}, "pub": {"repos": ["open"]}},
}))

# 1. R6: option rejections, push key parsing, no pull fallback, bare tend skips push.
r = run_tend("--counts")
assert r.returncode != 0 and "--counts" in (r.stderr + r.stdout), r
r = run_tend("--mirror", "--counts", str(open_r))
assert r.returncode != 0, r
r = run_tend("--mirror", "--counts", "--list")
assert r.returncode != 0, r

# Recording rsync + quiet sync stub for CLI checks.
rsync_rec = S2 / "rsync-rec"
rsync_rec.write_text(f"#!/bin/sh\necho ran >> {S2}/rsync.hit\n")
rsync_rec.chmod(0o755)
quiet_sync = S2 / "quiet-sync"
quiet_sync.write_text('#!/bin/sh\necho \'{"systemMessage": ""}\'\n')
quiet_sync.chmod(0o755)
no_ssh = S2 / "no-ssh"   # every receiver is silent here; the transfer itself is test_mirror_push.py's
no_ssh.write_text("#!/bin/sh\necho 'ssh: no road' >&2\nexit 255\n")
no_ssh.chmod(0o755)
cli_env = {"TEND_RSYNC": str(rsync_rec), "TEND_SYNC": str(quiet_sync), "TEND_SSH": str(no_ssh)}

# --mirror --counts works without transcript-mirror-to and ignores broken transcript-mirror.
MIRROR_PULL.write_text("-oBadOption\n")
r = run_tend("--mirror", "--counts", extra_env=cli_env)
assert r.returncode == 0 and "mirror counts: share=0.0% (0/0, open-only=0.0% 0/0)" in r.stdout, r
assert not (S2 / "rsync.hit").exists()

# Valid transcript-mirror-to selects push road, ignores pull list, asks the receiver first under bare --mirror, leaves bare tend tending.
for valid_to in (
    "peer-a:.config/regatta/wharf/transcripts\n",
    "user@peer-b:/srv/u/wharf/transcripts/\n",
    "peer-a:wharf/transcripts\npeer-b:" + "~" + "/.config/regatta/wharf/transcripts\n",
    "peer-a=peer-a-alias:" + "~" + "/.config/regatta/wharf/transcripts\n",
    "peer-a:wharf/transcripts\n#\nweekly\nhost\n",
):
    MIRROR_TO.write_text(valid_to)
    r_dry = run_tend("--mirror", "--dry-run", extra_env=cli_env)
    assert r_dry.returncode == 0 and "mirror counts:" in r_dry.stdout, (valid_to, r_dry)
    r_bare = run_tend("--mirror", extra_env=cli_env)
    assert r_bare.returncode == 1 and "open exit 255: ssh: no road — not sent to" in r_bare.stdout, (valid_to, r_bare)
    assert not (S2 / "rsync.hit").exists()
# Own line alone (R16): sends nothing and is no error.
for self_only in ("here:.config/regatta/wharf/transcripts\n", "Here.example:wharf/transcripts\n"):
    MIRROR_TO.write_text(self_only)
    r_dry = run_tend("--mirror", "--dry-run", extra_env=cli_env)
    r_bare = run_tend("--mirror", extra_env=cli_env)
    assert r_dry.returncode == 0 and r_dry.stdout == "", (self_only, r_dry)
    assert r_bare.returncode == 0 and r_bare.stdout == "", (self_only, r_bare)
    assert not (S2 / "rsync.hit").exists()
MIRROR_PULL.write_text("peer-a\n")
r_tend = run_tend(extra_env=cli_env)
assert r_tend.returncode == 0 and "open: nothing to say" in r_tend.stdout, r_tend
assert not (S2 / "rsync.hit").exists() and not (CFG / "wharf" / "transcripts").exists()

# Invalid transcript-mirror-to refuses without falling back to valid pull list; bare tend warns and still tends.
for bad_to in (
    "",
    "#\npeer-a:wharf/transcripts\n",
    "peer-a\n",
    "peer-a::wharf/transcripts\n",
    "-oProxyCommand=x:wharf/transcripts\n",
    "peer-a:~\n",
    "peer-a:~other/wharf/transcripts\n",
    "peer-a:.config/regatta/wharf/other\n",
    "peer-a:mywharf/transcripts\n",
    "peer-a:wharf/transcripts/sub\n",
    "peer-a:foo/../wharf/transcripts\n",
):
    MIRROR_TO.write_text(bad_to)
    r1 = run_tend("--mirror", "--dry-run", extra_env=cli_env)
    r2 = run_tend("--mirror", extra_env=cli_env)
    assert r1.returncode == 1 and "WARN mirror:" in r1.stdout, (bad_to, r1)
    assert r2.returncode == 1 and "WARN mirror:" in r2.stdout, (bad_to, r2)
    assert not (S2 / "rsync.hit").exists()
MIRROR_TO.unlink()
MIRROR_TO.symlink_to(S2 / "no-such-target")
r_dang = run_tend("--mirror", "--dry-run", extra_env=cli_env)
assert r_dang.returncode == 1 and "dangling" in r_dang.stdout and not (S2 / "rsync.hit").exists(), r_dang
r_tb = run_tend(extra_env=cli_env)
assert r_tb.returncode == 0 and "WARN mirror:" in r_tb.stdout and "open: nothing to say" in r_tb.stdout, r_tb
assert not (S2 / "rsync.hit").exists()
MIRROR_TO.unlink()
MIRROR_PULL.unlink()
print("  ok   R6: --counts option checks, valid/invalid/dangling transcript-mirror-to, no pull fallback, bare tend")

# 2. Build full multi-login 8-day fixture for R4, R5, R7 and NAS lookup Spy.
# Home .claude + second login (.claude-b via accounts.json) + Orca login (.claude-orca via account-orca.json)
# + NAS login + symlinked login + login with symlinked projects + missing login + non-claude login + duplicate spelling.
c_home = U / ".claude"
c_b = U / ".claude-b"
c_orca = U / ".claude-orca"
c_sym = U / ".claude-sym"
c_sym_target = U / ".claude-sym-real"
c_sym_target.mkdir(parents=True)
c_sym.symlink_to(c_sym_target)
c_nas_sym = U / ".claude-nas-sym"
c_nas_sym.symlink_to(NAS / "claude-link")
c_sym_proj = U / ".claude-sym-proj"
c_sym_proj.mkdir(parents=True)
(c_sym_proj / "projects").symlink_to(NAS / "proj-link")
for d in (c_home / "projects", c_b / "projects", c_orca / "projects"):
    d.mkdir(parents=True)
write_jsonl(c_sym_target / "projects" / slug(P / "open") / "s-hidden-sym-login.jsonl", [{"cwd": str(P / "open")}])

ACCOUNTS.write_text(json.dumps({"accounts": [
    {"label": "acct-home-dup", "home": str(U / "." / ".claude")},
    {"label": "acct-b", "home": str(c_b)},
    {"label": "acct-orca", "via": "orca"},
    {"label": "acct-missing", "home": str(U / ".claude-missing")},
    {"label": "acct-sym", "home": str(c_sym)},
    {"label": "acct-nas", "home": f"{NAS}/.claude-nas"},
    {"label": "acct-nas-sym", "home": str(c_nas_sym)},
    {"label": "acct-sym-proj", "home": str(c_sym_proj)},
    {"label": "acct-codex", "provider": "codex", "home": str(U / ".codex-x")},
]}))
ORCA.write_text(json.dumps({
    "_default": True,
    "acct-orca": {"home": str(c_orca)},
    "acct-orca-codex": {"home": str(U / ".codex-orca"), "provider": "codex"},
}))

# Session files under c_home, c_b, c_orca covering every R4/R7 rule.
hp, bp, op = c_home / "projects", c_b / "projects", c_orca / "projects"
b_open = write_jsonl(hp / slug(P / "open") / "s-open-only.jsonl",
                     [{"cwd": str(P / "open")}, b'{"cwd": "/truncated-no-newline"'])
b_open_orca = write_jsonl(op / slug(P / "open") / "s-open-orca.jsonl", [{"cwd": str(open_r)}])
write_jsonl(hp / slug(P / "open") / "s-old-9d.jsonl", [{"cwd": str(P / "open")}], age_days=9)
write_jsonl(hp / "-tmp-scratch-no-proj" / "s-nonproj.jsonl", [{"cwd": str(P / "open")}])
# Symlinked session dir (must not follow) and symlinked .jsonl pointing into NAS (must hold without following).
(hp / slug(P / "open-symdir")).symlink_to(NAS / "sym-session-dir")
(hp / slug(P / "open") / "s-sym-jsonl.jsonl").symlink_to(NAS / "secret.jsonl")

b_guarded = write_jsonl(hp / slug(P / "open") / "s-guarded.jsonl",
                        [{"cwd": str(P / "open")}, {"cwd": str(P / "guardrepo")}])
b_merge_g1 = write_jsonl(hp / slug(P / "open") / "s-merge-guard.jsonl", [{"cwd": str(P / "open")}])
b_merge_g2 = write_jsonl(bp / slug(P / "guardrepo") / "s-merge-guard.jsonl", [{"cwd": str(P / "guardrepo")}])

# Fenced files (MUST NEVER be opened!).
fenced_files = [
    hp / slug(P / "sec") / "s-fenced-sec.jsonl",
    hp / slug(P / "wt-sec") / "s-fenced-wt.jsonl",
    hp / slug(f"{NAS}/projects/sec-wt") / "s-fenced-nas-wt.jsonl",
    hp / slug(P / "transcripts" / "sec") / "s-fenced-archive.jsonl",
    hp / slug(P / "sec-x") / "s-fenced-prefix.jsonl",
    hp / slug(P / "wt-glob-1") / "s-fenced-glob-wt.jsonl",
    hp / slug(P / "open" / "sub-1") / "s-fenced-glob-sub.jsonl",
    bp / slug(P / "sec") / "s-merge-fenced.jsonl",
]
for fp in fenced_files:
    write_jsonl(fp, [{"cwd": str(P / "open")}])
write_jsonl(hp / slug(P / "open") / "s-merge-fenced.jsonl", [{"cwd": str(P / "open")}])

# Full cwd scan (no early exit) + withdraw reasons.
write_jsonl(hp / slug(P / "open") / "s-late-other.jsonl", [{"cwd": str(P / "open")}, {"cwd": str(other_r)}])
write_jsonl(hp / slug(P / "open") / "s-mal-then-other.jsonl", [b"{broken json\n", {"cwd": str(other_r)}])
write_jsonl(hp / slug(P / "open") / "s-gone-then-other.jsonl", [{"cwd": str(P / "gone-x")}, {"cwd": str(other_r)}])
write_jsonl(hp / slug(P / "open") / "s-nas-cwd.jsonl", [{"cwd": str(P / "open")}, {"cwd": f"{NAS}/some/dir"}])

# Holds: gone-projects vs non-gone-projects.
write_jsonl(hp / slug(P / "open") / "s-gone-proj.jsonl",
            [{"cwd": str(P / "open")}, {"cwd": str(P / "removed-wt")}, {"cwd": str(REAL / "removed-real")}])
write_jsonl(hp / slug(P / "open") / "s-gone-mixed.jsonl", [{"cwd": str(P / "removed-wt")}, {"cwd": str(OUT / "gone-out")}])
write_jsonl(hp / slug(P / "open") / "s-gone-dotdot.jsonl", [{"cwd": f"{P}/sub/../../outside/gone"}])
write_jsonl(hp / slug(P / "open") / "s-gone-and-mal.jsonl", [b"{bad\n", {"cwd": str(P / "removed-wt")}])
write_jsonl(hp / slug(P / "open") / "s-nul.jsonl", [b'{"cwd": "/x"}\x00\n', {"cwd": str(P / "open")}])
write_jsonl(hp / slug(P / "open") / "s-zero-cwd.jsonl", [{"type": "summary"}])
write_jsonl(hp / slug(P / "open") / "s-partial-only.jsonl", [b'{"cwd": "' + str(P / "open").encode() + b'"}'])

tend = load_tend()
# Positive control for Spy: a deliberate NAS stat must be caught.
with Spy(NAS) as ctrl:
    os.path.exists(NAS / "probe-control")
assert ctrl.seen, "Spy positive control failed to report NAS lookup"
with Spy(NAS) as ctrl:
    try:
        (NAS / "probe-control").read_text()   # pathlib opens through io.open, never builtins.open
    except OSError:
        pass
assert ("open", str(NAS / "probe-control")) in ctrl.seen, ctrl.seen

# S25: the prune beside the push key looks nothing up under the network root, and its fence says what the core's says.
far_link = S2 / "far-link"
far_link.symlink_to(NAS / "Work")
(P / "nas-repo").symlink_to(NAS / "nr")
far_reg = {"repos": {"open": {}, "nas-repo": {}, "kept": {}, f"{NAS}/projects/sec2": {}, f"{NAS}/Work/far": {}, f"{NAS}/gl/a/deep": {},
                     f"{NAS}/free": {}},
           "scopes": {"shut": {"confidential": True, "repos": ["sec", f"{NAS}/projects/sec2/", f"{NAS}/gl/*", f"{far_link}/far",
                                                                f"{P}/nas-repo", f"{S2}/local-only"]},
                      "pub": {"repos": ["open", f"{NAS}/free"]}}}
names = [slug(x) for x in (NAS / "projects/sec2", NAS / "Work/far", far_link / "far", NAS / "gl/a/deep", NAS / "gl/new", NAS / "nr", NAS / "free",
                           P / "nas-repo", REAL / "nas-repo", S2 / "local-only", P / "open", P / "sec", P / "kept")]
names += ["-Users-z-projects-" + n for n in ("open", "sec", "sec2", "far", "deep", "nas-repo", "nr", "free", "kept", "transcripts-sec2",
                                              "transcripts-far", "transcripts-nr", "transcripts-open")]
rels = [f".claude/projects/{n}{x}/s.jsonl" for n in names for x in ("", "-t", "t")]
rels += [f"projects/transcripts/{n}/s.jsonl" for n in ("open", "sec", "sec2", "far", "deep", "new", "nas-repo", "nr", "free", "local-only", "kept")]
mod = load_tend()
mod.common.PROJECTS = P
for reg in (far_reg, {**far_reg, "scopes": {"shut": {"confidential": True, "repos": [f"{NAS}/projects/sec2", f"{far_link}/far", f"{P}/nas-repo"]}}},
            {"repos": {"open": {}}, "scopes": {"shut": {"confidential": True, "repos": ["sec", f"{P}/kept"]}}}):
    with Spy(NAS) as spy:
        mine = mod._push_fence(reg)
        got = {rel: mine(rel) for rel in rels}
    assert not spy.seen, spy.seen[:5]
    want = {rel: mod.common.mirror_fence(reg=reg)(rel) for rel in rels}
    assert set(got.values()) >= {"quote", "fenced"}, got
    assert got == want, {rel: (got[rel], want[rel]) for rel in rels if got[rel] != want[rel]}
# The projects folder on this disk, under the root, and a link into it; each registry is one shape a narrower rewrite got wrong.
(NAS / "real" / "lab[1]").mkdir(parents=True)
for name, to in (("far-projects", NAS / "real"), ("alias", NAS / "real"), ("to-lab", NAS / "real" / "lab[1]")):
    (S2 / name).symlink_to(to)
WT = "/".join((".claude", "worktrees"))
one = lambda keys, *entries: {"repos": dict.fromkeys(keys, {}), "scopes": {"shut": {"confidential": True, "repos": list(entries)}}}
for projects in (P, NAS / "real", S2 / "far-projects"):
    mod.common.PROJECTS = projects
    for reg in (one(["open", "sec"], f"{NAS}/*"), one(["nas-repo", "open"], f"{projects}/nas-repo/{WT}/*"),
                one(["open", "other"], f"{S2}/alias/*"), one(["open"], f"{S2}/srv/sec"), one(["lab1", "lab[1]"], f"{S2}/to-lab"),
                one(["lab1", "lab[1]"], f"{projects}/lab[1]", f"{NAS}/x"), one([f"{S2}/srv/a", "open"], f"{NAS}/../srv/a"),
                one([f"{NAS}/../srv/a", "open"], f"{S2}/srv/a"), one(["open", f"{projects}/other"], f"{S2}/*"),
                one(["open", "sec"], f"{projects}//sec", f"{NAS}/x"), one(["open", "sec"], f"{projects}//s*", f"{NAS}/x"),
                one(["open"], str(projects), f"{NAS}/x"), one(["open"], f"{projects}/{WT}/w", f"{NAS}/x")):
        texts = [*reg["repos"], *reg["scopes"]["shut"]["repos"], f"{S2}/srv/a", "lab-1-", "/sec", "--t"]
        mine_rels = rels + [f".claude/projects/{pre}{slug(t)}{x}/s.jsonl" for t in texts for pre in ("", "-Users-z-projects-") for x in ("", "-t")]
        with Spy(NAS) as spy:
            mine = mod._push_fence(reg)
            got = {rel: mine(rel) for rel in mine_rels}
        assert not spy.seen, (str(projects), reg, spy.seen[:5])
        want = {rel: mod.common.mirror_fence(reg=reg)(rel) for rel in mine_rels}
        assert got == want, (str(projects), reg, {rel: (got[rel], want[rel]) for rel in mine_rels if got[rel] != want[rel]})
mod.common.PROJECTS = P
for name in ("far-projects", "alias", "to-lab"):
    (S2 / name).unlink()
shutil.rmtree(NAS)   # made for these cases alone
reg_saved = REGISTRY.read_text()
REGISTRY.write_text(json.dumps(far_reg))
pushed = CFG / "wharf" / "transcripts" / "peer-a" / ".claude" / "projects"
for folder in (slug(NAS / "projects/sec2"), "-Users-z-projects-open"):
    write_jsonl(pushed / folder / "s.jsonl", [{"cwd": "/x"}])
with Spy(NAS) as spy:
    failed, lines = mod.mirror_prune(False)
assert not spy.seen and not failed and "1 fenced folder(s) removed" in lines[0], (spy.seen[:5], lines)
assert sorted(os.listdir(pushed)) == ["-Users-z-projects-open"], os.listdir(pushed)
shutil.rmtree(CFG / "wharf" / "transcripts")
REGISTRY.write_text(reg_saved)
(P / "nas-repo").unlink()
far_link.unlink()
print("  ok   S25: the prune beside the push key looks up nothing under the network root and fences what the core fences")

with Spy(NAS) as spy:
    failed, lines = tend.mirror_counts()
assert not failed, lines
assert spy.seen == [], f"NAS lookup detected: {spy.seen}"
fenced_reals = {os.path.realpath(fp) for fp in fenced_files}
opened_fenced = [p for p in spy.opened if os.path.realpath(p) in fenced_reals]
assert opened_fenced == [], f"fenced files were opened: {opened_fenced}"
out = "\n".join(lines)
# Totals:
# open (2): s-open-only, s-open-orca (open stays open despite wt-glob-1, sub-1, sub-empty!)
# guarded (2): s-guarded, s-merge-guard
# hold (8): s-sym-jsonl, s-gone-proj (ONLY gone-projects=1!), s-gone-mixed, s-gone-dotdot,
#           s-gone-and-mal, s-nul, s-zero-cwd, s-partial-only
# withdraw (12): fenced=8 (fenced-longer-open=1: s-fenced-prefix), another repository=3, no git answer=1
# total = 2 + 2 + 8 + 12 = 24; share = 4/24 = 16.7%, open-only = 2/24 = 8.3%
# held-logins = 5 (acct-missing, acct-sym, acct-nas, acct-nas-sym, acct-sym-proj)
assert "share=16.7% (4/24, open-only=8.3% 2/24)" in out, out
assert "sessions: total=24 open=2 guarded=2 hold=8 (gone-projects=1) withdraw=12 (fenced=8, fenced-longer-open=1) held-logins=5" in out, out
assert "withdraw: fenced=8, confidential=0, holds a confidential place=0, nearer .git=0, another repository=3, no git answer=1" in out, out
want_open_b = b_open - len(b'{"cwd": "/truncated-no-newline"') + b_open_orca
want_guard_b = b_guarded + b_merge_g1 + b_merge_g2
assert f"bytes: send={want_open_b + want_guard_b} (open={want_open_b}, guarded={want_guard_b}) " in out, out
assert re.search(r"timing: scan=\d+\.\d+s decode=\d+\.\d+s git=\d+\.\d+s", out), out
# R7 privacy: no session id, repo name, or folder name in output.
for secret in ("s-open-only", "s-fenced-sec", "guardrepo", "sec-x", "wt-glob-1", str(S2), ".claude"):
    assert secret not in out, (secret, out)
print("  ok   R4/R7: multi-login scan, text fence (unopened), glob-taken wt/plain sub, NAS spy (0 lookups), counts & privacy")

# 3. R5: missing home .claude / missing home .claude/projects / dangling home .claude are no stop (held).
ORCA.unlink()   # absent non-dangling account-orca.json defaults to {}
shutil.move(str(c_home / "projects"), str(S2 / "projects-bak"))
failed, lines = tend.mirror_counts()
assert not failed and "held-logins=" in "\n".join(lines), lines
shutil.move(str(S2 / "projects-bak"), str(c_home / "projects"))
shutil.move(str(c_home), str(S2 / "claude-bak"))
c_home.symlink_to(S2 / "no-such-claude-dir")   # dangling home .claude is a symlinked login dir -> held, no stop
failed, lines = tend.mirror_counts()
assert not failed, lines
c_home.unlink()
c_home.symlink_to(c_home)   # a link to itself, then a plain file: neither can hold an account-orca.json
failed, lines = tend.mirror_counts()
assert not failed and "held-logins=" in "\n".join(lines), lines
c_home.unlink()
c_home.write_text("")
failed, lines = tend.mirror_counts()
assert not failed and "held-logins=" in "\n".join(lines), lines
c_home.unlink()
shutil.move(str(S2 / "claude-bak"), str(c_home))
print("  ok   R5: absent account-orca.json -> {}, missing/dangling home .claude and missing projects -> held, no stop")

# 4. R5 refusals: every structural error stops and opens NOTHING (verified with Spy!).
def assert_refused_opens_nothing(label):
    with Spy(NAS) as sp:
        f_flag, f_lines = tend.mirror_counts()
    assert f_flag and "nothing opened" in "\n".join(f_lines), (label, f_flag, f_lines)
    opened_jsonl = [p for p in sp.opened if p.endswith(".jsonl")]
    assert opened_jsonl == [], (label, opened_jsonl)

# A login whose folder cannot be told from its row is refused, never dropped unsaid.
ORCA.write_text('{"acct-orca": {"home": 123}}')
assert_refused_opens_nothing("non-string orca home")
# Torn/malformed/dangling account-orca.json
ORCA.write_text("{torn")
assert_refused_opens_nothing("torn orca")
ORCA.write_text('{"_default": true, "bad": "not-a-dict"}')
assert_refused_opens_nothing("non-dict orca entry")
ORCA.unlink()
ORCA.symlink_to(S2 / "no-such-orca")
assert_refused_opens_nothing("dangling orca")
ORCA.unlink()

# Torn/malformed/dangling/missing-beside-overlay accounts.json
acct_saved = ACCOUNTS.read_text()
for bad_a in (
    "{torn",
    "[]",
    "{}",
    '{"acounts": [{"label": "acct-b", "home": "/tmp/x"}]}',
    '{"accounts": [{"label": "acct-b", "home": 123}]}',
    '{"accounts": "bad"}',
    '{"accounts": [1]}',
    '{"accounts": [{"label": ["bad"], "home": "/tmp/x"}]}',
    '{"accounts": [{"label": 123, "home": "/tmp/x"}]}',
):
    ACCOUNTS.write_text(bad_a)
    assert_refused_opens_nothing(f"bad accounts {bad_a}")
ACCOUNTS.unlink()
ACCOUNTS.symlink_to(S2 / "no-such-accounts")
assert_refused_opens_nothing("dangling accounts")
ACCOUNTS.unlink()
(CFG / "regatta" / "overlay").write_text(str(S2) + "\n")
assert_refused_opens_nothing("missing accounts beside overlay")
ACCOUNTS.write_text(acct_saved)
reg_saved = REGISTRY.read_text()
REGISTRY.unlink()
assert_refused_opens_nothing("missing registry beside overlay")
REGISTRY.write_text(reg_saved)
(CFG / "regatta" / "overlay").unlink()

# Torn registry and untied guard address
REGISTRY.write_text("{torn")
assert_refused_opens_nothing("torn registry")
REGISTRY.write_text(reg_saved)
(CFG / "regatta" / "guarded").write_text("https://github.com/no-org/no-repo\n")
assert_refused_opens_nothing("untied guard address")
(CFG / "regatta" / "guarded").write_text("guardrepo\n")

# Unlistable projects dir and session dir stop and open nothing (non-root only); unreadable .jsonl holds without stopping.
if os.geteuid() != 0:
    try:
        (bp / slug(P / "guardrepo")).chmod(0o000)
        assert_refused_opens_nothing("unlistable session dir")
    finally:
        (bp / slug(P / "guardrepo")).chmod(0o755)
    ro_dir = bp / slug(P / "mode0444-dir")
    ro_dir.mkdir(parents=True)
    old_f = ro_dir / "old-1970.jsonl"
    old_f.write_text('{"cwd": "/tmp"}\n')
    os.utime(old_f, (0, 0))
    (ro_dir / "subdir.jsonl").mkdir()
    try:
        ro_dir.chmod(0o444)
        assert_refused_opens_nothing("mode-0444 non-searchable session dir")
    finally:
        ro_dir.chmod(0o755)
        shutil.rmtree(ro_dir)
    try:
        bp.chmod(0o000)
        assert_refused_opens_nothing("unlistable projects dir")
    finally:
        bp.chmod(0o755)
    unr = hp / slug(P / "open") / "s-unreadable.jsonl"
    write_jsonl(unr, [{"cwd": str(P / "open")}])
    try:
        unr.chmod(0o000)
        f_flag, f_lines = tend.mirror_counts()
        assert not f_flag and "hold=9 (gone-projects=1)" in "\n".join(f_lines), f_lines
    finally:
        unr.chmod(0o644)
        unr.unlink()
print("  ok   R5: torn/malformed/dangling/overlay-missing registries, accounts, orca & unlistable dirs stop opening nothing")

# 5. A confidential clone's worktree records are judged one by one, and one that cannot be read stops the scan.
def counts_of():
    with Spy(NAS) as sp:
        f_flag, f_lines = tend.mirror_counts()
    assert not f_flag and sp.seen == [], (f_lines, sp.seen)
    return "\n".join(f_lines), sp

records = sec_r / ".git" / "worktrees"
wt_sec_file = os.path.realpath(hp / slug(P / "wt-sec") / "s-fenced-wt.jsonl")
(records / "far-link").mkdir()
(records / "far-link" / "gitdir").symlink_to(NAS / "gitdir")
got, sp = counts_of()
assert "(fenced=8," in got and wt_sec_file not in map(os.path.realpath, sp.opened), got
shutil.rmtree(records / "far-link")
(sec_r / ".git" / "commondir").symlink_to(NAS / "commondir")   # git's own folder leads away: nothing of it is read
counts_of()
(sec_r / ".git" / "commondir").unlink()
if os.geteuid() != 0:
    for shut in (sec_r, sec_r / ".git", records, records / "wt-sec" / "gitdir"):
        was = shut.stat().st_mode
        try:
            shut.chmod(0o000)
            assert_refused_opens_nothing(f"unreadable {shut.name}")
        finally:
            shut.chmod(was)
print("  ok   worktree records: one on the NAS frees no sibling, an unreadable one stops the scan, 0 lookups")

# 6. A session filed under an open repo that later moved into a confidential place, above one, or into a nearer .git.
moved = []
(open_r / "inner" / ".git").mkdir(parents=True)
for n, to in enumerate((P / "sec", REAL, P / "open" / "inner")):
    moved.append(hp / slug(P / "open") / f"s-moved-{n}.jsonl")
    write_jsonl(moved[-1], [{"cwd": str(P / "open")}, {"cwd": str(to)}])
got, _ = counts_of()
assert "withdraw: fenced=8, confidential=1, holds a confidential place=1, nearer .git=1, another repository=3" in got, got
for f in moved:
    f.unlink()
print("  ok   R4: a later cwd in a confidential place, above one or in a nearer .git withdraws the session")

# 7. R7: `scan` holds the read, `decode` json.loads alone.
import mirror_send
import openplace
snap = openplace.snapshot()
real_loads = tend.json.loads
def slow_loads(raw, *a, **kw):
    if isinstance(raw, bytes):
        time.sleep(0.005)
    return real_loads(raw, *a, **kw)
one = OUT / "timed.jsonl"
write_jsonl(one, [{"cwd": "/x"}] * 20)
with mock.patch.object(tend.json, "loads", slow_loads):
    verdict = mirror_send.judge(one, snap, place_cache={"/x": ("open", "open")})
assert verdict.action == "send" and verdict.decode_s >= 0.1, verdict
real_read = mirror_send._read_file
def late_read(real_file):
    time.sleep(0.02)
    result = real_read(real_file)
    return (*result[:-1], 0.0)
with mock.patch.object(mirror_send, "_read_file", late_read):
    _, t_lines = tend.mirror_counts()
timing = re.search(r"scan=([\d.]+)s decode=([\d.]+)s", t_lines[-1])
assert float(timing[1]) >= 0.2 and float(timing[2]) == 0, t_lines
print("  ok   R7: the read is timed as scan, the JSON decode apart")

# 8. A core with no nolookup.py: the repos are still tended, the pull still previewed, the counter says why it stops.
def old_core(*args, lose="sys.modules['nolookup'] = None"):
    code = f"import runpy, sys; {lose}; sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')"
    return subprocess.run([sys.executable, "-c", code, str(TEND_PATH), *args], capture_output=True, text=True,
                          env={**os.environ, **cli_env})
r = old_core()
assert r.returncode == 0 and "open: nothing to say" in r.stdout, r
MIRROR_PULL.write_text("peer-a\n")
r = old_core("--mirror", "--dry-run")
assert r.returncode == 0 and "mirror peer-a: would run" in r.stdout, r
MIRROR_PULL.unlink()
r = old_core("--mirror", "--counts")
assert r.returncode == 1 and "core predates" in r.stdout and "Traceback" not in r.stderr, r
r = old_core("--mirror", "--counts", lose=f"sys.path.insert(0, {sys.argv[4]!r}); import common; del common.guard_kinds")
assert r.returncode == 1 and "core predates" in r.stdout and "Traceback" not in r.stderr, r
r = old_core("--mirror", "--counts", lose=f"sys.path.insert(0, {sys.argv[4]!r}); import common; del common.repo_action_guard")
assert r.returncode == 1 and "core predates" in r.stdout and "Traceback" not in r.stderr, r
had_to = MIRROR_TO.read_text() if MIRROR_TO.exists() else None
MIRROR_TO.write_text("peer-a:./wharf/transcripts\n")
r = old_core("--mirror", "--dry-run")
assert r.returncode == 1 and "core predates" in r.stdout and "update the regatta plugin" in r.stdout, r
MIRROR_TO.unlink() if had_to is None else MIRROR_TO.write_text(had_to)
print("  ok   a core without nolookup: bare tend tends, the pull previews, --counts and push --dry-run say the core is too old")

# S4: stage only merged sends, under private login folders; counts never stage (push key or not).
import fcntl
import stat
for d in (hp, bp, op):
    shutil.rmtree(d)
extra_login = OUT / "login-store"
extra_login.mkdir()
rows = [{"label": "acct-b", "home": str(c_b)}, {"label": "acct-extra", "home": str(extra_login)}]
ACCOUNTS.write_text(json.dumps({"accounts": rows}))
good = hp / slug(P / "open") / "s4-good.jsonl"
fork = {"type": "forked-from", "sessionId": "parent"}
write_jsonl(good, [{"type": "custom-title", "customTitle": "drop"}, {"cwd": str(P / "open"), "t": f"a\u2028b {P / 'sec'}"}, fork])   # named, not opened: it leaves (S27)
other_good = bp / slug(P / "open") / good.name
write_jsonl(other_good, [{"cwd": str(P / "open")}])
guarded = extra_login / "projects" / slug(P / "guardrepo") / "s4-guarded.jsonl"
write_jsonl(guarded, [{"cwd": str(P / "guardrepo"), "t": "guarded work stays under D2-C"}])
opens = {"type": "tool_use", "name": "Read", "input": {"file_path": str(P / "sec" / "private")}}
for sid, second in (("s4-withdraw", [{"cwd": str(P / "open"), "message": {"content": [opens]}}]),
                    ("s4-hold", [b"{bad json\n"]), ("s4-fenced", [{"cwd": str(P / "open")}])):
    # its dropped line is not `cut`: nothing of a held or withdrawn session is sent
    write_jsonl(hp / slug(P / "open") / f"{sid}.jsonl", [{"type": "custom-title", "customTitle": "t"}, {"cwd": str(P / "open")}])
    write_jsonl(bp / slug(P / ("sec" if sid == "s4-fenced" else "open")) / f"{sid}.jsonl", second)
source_mtime = time.time_ns() - 123456000000
os.utime(good, ns=(source_mtime, source_mtime))
real_counts, real_judge = tend.mirror_counts, mirror_send.judge
seen_stages, seen_judges = [], []
def record_judge(path, *a, **kw):
    seen_judges.append((path, kw.get("stage")))
    return real_judge(path, *a, **kw)
def inspect_stage(stage=None):
    assert stage is not None and stat.S_IMODE(stage.stat().st_mode) == stat.S_IMODE(stage.parent.stat().st_mode) == 0o700
    assert stage.parent.parent == tend.common.LOG_DIR, stage
    seen_stages.append(stage)
    with mock.patch.object(mirror_send, "judge", side_effect=record_judge):
        failed, lines = real_counts(stage=stage)
    assert not failed, lines
    files = {p.relative_to(stage): p for p in stage.rglob("*.jsonl")}
    want = {Path(".claude/projects") / good.parent.name / good.name,
            Path(".claude-b/projects") / other_good.parent.name / other_good.name,
            Path(".claude-acct-extra/projects") / guarded.parent.name / guarded.name}
    assert set(files) == want, files   # withdraw/hold multi-copy sessions leave zero files
    for rel, p in files.items():
        assert stat.S_IMODE(p.stat().st_mode) == 0o600, p
        for d in p.parents:
            assert stat.S_IMODE(d.stat().st_mode) == 0o700, d
            if d == stage:
                break
    staged_good = files[Path(".claude/projects") / good.parent.name / good.name]
    assert staged_good.read_bytes() == b"".join(good.read_bytes().splitlines(keepends=True)[1:])
    assert staged_good.stat().st_mtime_ns == good.stat().st_mtime_ns
    assert files[Path(".claude-acct-extra/projects") / guarded.parent.name / guarded.name].read_bytes() == guarded.read_bytes()
    out = "\n".join(lines)
    assert "share=40.0% (2/5, open-only=20.0% 1/5)" in out and "hold=1" in out, out
    assert "opened=1, no kept cwd=0, D2=0" in out and "fenced=1" in out and "lines: cut=1 kept=4 (D2=0; D2-C)" in out, out
    assert f"bytes: send={sum(p.stat().st_size for p in files.values())} " in out, out
    assert len(seen_judges) == len({p for p, _ in seen_judges}) == 8, seen_judges
    return failed, lines
tend.common.LOG_DIR = S2 / "logs"
old_umask = os.umask(0o002)
try:
    with mock.patch.object(tend, "mirror_counts", side_effect=inspect_stage), mock.patch.object(os, "nice") as nice, \
            mock.patch.dict(os.environ, {k: str(NAS / "tmp") for k in ("TMPDIR", "TEMP", "TMP")}), \
            mock.patch.object(tend.tempfile, "tempdir", str(NAS / "cached")), \
            mock.patch.object(tend.tempfile, "gettempdir", side_effect=AssertionError("unchecked temp parent probed")), \
            Spy(NAS) as stage_spy:
        failed, lines = tend.mirror_stage()
    assert not failed and nice.call_args_list == [mock.call(10)], lines
    assert stage_spy.seen == [], stage_spy.seen
finally:
    os.umask(old_umask)
assert all(not p.exists() for p in seen_stages), seen_stages
print("  ok   S4: layout, single judge pass, merged withdrawal/hold cleanup, D2-C counts, 0600/0700, mtime, dry-run cleanup")
with mock.patch.object(tend.common, "LOG_DIR", NAS / "logs"), Spy(NAS) as stage_spy:
    failed, lines = tend.mirror_stage()
assert failed and "network root" in "\n".join(lines) and stage_spy.seen == [], (lines, stage_spy.seen)
print("  ok   S4: stage parent screened before tempfile probes; NAS temp environment/cache ignored, NAS log dir refused")

# The stable lock refuses at once, before reads or temp creation, and stays the same inode on release.
lock_path = tend.common.LOG_DIR / "mirror-stage.lock"
inode = lock_path.stat().st_ino
with lock_path.open("rb") as holder, mock.patch.object(tend, "mirror_counts", side_effect=AssertionError("held lock scanned")):
    fcntl.flock(holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
    failed, lines = tend.mirror_stage()
assert failed and "stage lock is held" in "\n".join(lines) and lock_path.stat().st_ino == inode, lines
lock_path.unlink()
victim = S2 / "lock-victim"
victim.write_text("untouched")
lock_path.symlink_to(victim)
failed, lines = tend.mirror_stage()
assert failed and victim.read_text() == "untouched", lines
lock_path.unlink()
def fail_stage(stage=None):
    seen_stages.append(stage)
    raise OSError("stage failed")
with mock.patch.object(tend, "mirror_counts", side_effect=fail_stage), mock.patch.object(os, "nice"):
    failed, lines = tend.mirror_stage()
assert failed and all(not p.exists() for p in seen_stages), lines
def full_disk(src, dst, **kw):
    raise OSError(28, "No space left on device", str(src), None, str(dst))
with mock.patch.object(os, "nice"), mock.patch.object(os, "replace", full_disk):
    failed, lines = tend.mirror_stage()
out = "\n".join(lines)
assert failed and "No space left on device" in out and "s4-" not in out and "projects" not in out, out
print("  ok   S4: held lock refuses, lock inode stable, linked lock refused, staging failure cleans up and names no id or folder")

for key in (None, "peer-a:./wharf/transcripts"):
    if key:
        MIRROR_TO.write_text(key + "\n")
    else:
        MIRROR_TO.unlink(missing_ok=True)
    with mock.patch.object(mirror_send, "_write_staged", side_effect=AssertionError("counts staged")), \
            mock.patch.object(tend, "mirror_stage", side_effect=AssertionError("counts locked")), \
            mock.patch.object(tend.common, "tool", side_effect=AssertionError("D2-C consulted push_refused")):
        failed, lines = tend.mirror_counts()
    assert not failed and "D2=0" in "\n".join(lines), lines
    r = run_tend("--mirror", "--counts")
    assert r.returncode == 0 and "share=40.0%" in r.stdout, r
# CLI dry-run stages and cleans up on the push road, never pulling or pruning.
cli_tmp = S2 / "cli-tmp"
cli_tmp.mkdir()
r = run_tend("--mirror", "--dry-run", extra_env={"TMPDIR": str(cli_tmp)})
assert r.returncode == 0 and "share=40.0%" in r.stdout and not list(cli_tmp.iterdir()), r
cli_logs = Path.home() / ".local/state/regatta"   # where this CLI stages: the fixture sets no regatta/log-dir
def stages_left():
    assert (cli_logs / "mirror-stage.lock").exists(), "the case looks in the wrong folder"
    return [p for p in cli_logs.glob("mirror-stage-*") if not p.is_symlink()]
assert stages_left() == [], stages_left()

# A signal once the stage stands: a hangup cleans up, nohup's ignored one changes nothing, a SIGKILL's stage goes next run.
def signalled(sig, hup="SIG_DFL", second=""):
    code = f"""import os, runpy, shutil, signal, sys
signal.signal(signal.SIGHUP, signal.{hup})
signal.signal(signal.SIGINT, signal.default_int_handler)
real, real_rmtree, sent = os.chmod, shutil.rmtree, []
def chmod(path, *a, **kw):
    real(path, *a, **kw)
    if not sent and "mirror-stage-" in str(path):
        sent.append(path)
        open(os.path.join(path, "copy.jsonl"), "w").close()
        os.kill(os.getpid(), signal.{sig})
def rmtree(path, *a, **kw):   # the second signal lands inside the first one's cleanup
    if sent and {second!r}:
        os.kill(os.getpid(), getattr(signal, {second!r}))
    return real_rmtree(path, *a, **kw)
os.chmod, shutil.rmtree = chmod, rmtree
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")"""
    return subprocess.run([sys.executable, "-c", code, str(TEND_PATH), "--mirror", "--dry-run"], capture_output=True, text=True)
for sig, rc in (("SIGHUP", 129), ("SIGTERM", 143), ("SIGINT", -2)):
    for second in ("", "SIGHUP", "SIGTERM", "SIGINT"):
        r = signalled(sig, second=second)
        assert r.returncode == rc and stages_left() == [], (sig, second, r, stages_left())
r = signalled("SIGHUP", hup="SIG_IGN")
assert r.returncode == 0 and "share=40.0%" in r.stdout and stages_left() == [], r
r = signalled("SIGKILL")
assert r.returncode == -9 and len(stages_left()) == 1, (r, stages_left())
kept = S2 / "sweep-victim"
kept.mkdir()
(kept / "file").write_text("untouched")
(cli_logs / "mirror-stage-link").symlink_to(kept)
r = run_tend("--mirror", "--dry-run")
assert r.returncode == 0 and stages_left() == [] and (kept / "file").read_text() == "untouched", (r, stages_left())
(cli_logs / "mirror-stage-link").unlink()
print("  ok   S4: a hangup, SIGTERM or Ctrl-C removes the stage, a second one too; nohup survives; a killed run's goes next run, never a link")

# What a failure stopped is said by a safe path, and a cleanup that fails keeps the counts.
def no_rmtree(path, *a, **kw):
    raise OSError(13, "Permission denied", str(path) + "/s4-good.jsonl")
stale = tend.common.LOG_DIR / "mirror-stage-stale"
stale.mkdir()
with mock.patch.object(os, "nice"), mock.patch.object(tend.shutil, "rmtree", no_rmtree):
    failed, lines = tend.mirror_stage()
out = "\n".join(lines)
assert failed and "killed run's stage" in out and str(tend.common.LOG_DIR) in out and "s4-" not in out, out
stale.rmdir()
with mock.patch.object(os, "nice"), mock.patch.object(tend.tempfile.TemporaryDirectory, "cleanup", side_effect=OSError(5, "I/O error")):
    failed, lines = tend.mirror_stage()
out = "\n".join(lines)
assert failed and "share=40.0%" in out and "private copies remain" in out and "I/O error" in out, out
print("  ok   S4: a sweep that fails names the log dir, a cleanup that fails keeps the counts and says copies remain")

# A hangup to a bare tend alone lets the sync.py it waits on finish.
slow_sync = S2 / "slow-sync"
slow_sync.write_text(f"#!/bin/sh\ntouch {S2}/sync.started\nsleep 1\ntouch {S2}/sync.finished\necho '{{}}'\n")
slow_sync.chmod(0o755)
hup_code = "import runpy, signal, sys; signal.signal(signal.SIGHUP, signal.SIG_DFL); sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')"
bare = subprocess.Popen([sys.executable, "-c", hup_code, str(TEND_PATH)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        env={**os.environ, **cli_env, "TEND_SYNC": str(slow_sync)})
def wait_for(name):
    end = time.time() + 20
    while not (S2 / name).exists() and time.time() < end:
        time.sleep(0.05)
    return (S2 / name).exists()
assert wait_for("sync.started"), "the bare tend never ran its sync"
bare.send_signal(1)
assert bare.wait(20) == -1 and wait_for("sync.finished"), bare.returncode
print("  ok   S4: a hangup to a bare tend alone lets its sync.py finish")

# A folder the core's mirror fence takes by name is fenced, though every line's cwd is open.
named = [hp / n / f"s4-named-{i}.jsonl" for i, n in enumerate(
    ("-other-home-projects-sec", "-net-x-projects-sec-deep", slug(P / "wt-glob-gone")))]
for f in named:
    write_jsonl(f, [{"cwd": str(P / "open")}])
staged_names = []
def see_stage(stage=None):
    result = real_counts(stage=stage)
    staged_names.extend(p.name for p in stage.rglob("*.jsonl"))
    return result
with mock.patch.object(tend, "mirror_counts", side_effect=see_stage), mock.patch.object(os, "nice"):
    failed, lines = tend.mirror_stage()
out = "\n".join(lines)
assert not failed and "(2/8," in out and "fenced=4" in out and not any("named" in n for n in staged_names), (out, staged_names)
assert staged_names, "nothing staged"
for f in named:
    f.unlink()
    f.parent.rmdir()
print("  ok   S4: a folder whose name the core's mirror fence takes is never staged, whatever its lines' cwd")
print("  ok   S4: --counts with/without push key writes no stage or lock, D2-C skips word checks; CLI dry-run cleanup")

# Refuse login-folder collisions even for held dirs, and case/NFD stage collisions, before any session opens.
for missing in (False, True):
    rival = (S2 / "missing" if missing else OUT) / ".claude-b"
    if not missing:
        rival.mkdir()
    ACCOUNTS.write_text(json.dumps({"accounts": rows + [{"label": "acct-rival", "home": str(rival)}]}))
    assert_refused_opens_nothing("login-folder collision, missing=" + str(missing))
# A home outside .claude* is staged under its label, so a label that is no plain word refuses.
ACCOUNTS.write_text(json.dumps({"accounts": [rows[0], {"label": "../up", "home": str(extra_login)}]}))
failed, lines = tend.mirror_counts()
assert failed and "plain account label" in "\n".join(lines), lines
assert_refused_opens_nothing("login label is no plain word")
ACCOUNTS.write_text(json.dumps({"accounts": rows}))
# Two login paths that are one folder (a bind mount, a case-ignoring volume) refuse, never count twice.
with mock.patch.object(tend, "_standing_dir", return_value=str(extra_login)):
    failed, lines = tend.mirror_counts()
    assert failed and "login source collision" in "\n".join(lines), lines
    assert_refused_opens_nothing("login source collision")
for rival_name in ("S4-GOOD.jsonl", "\u00e9.jsonl"):
    # Two folders differing only in case, or two Unicode file spellings, may stand on Linux but alias on Macs.
    a = hp / slug(P / "open") / ("s4-good.jsonl" if rival_name.startswith("S4") else "e\u0301.jsonl")
    b = a.with_name(rival_name)
    if not a.exists():
        write_jsonl(a, [{"cwd": str(P / "open")}])
    with mock.patch.object(tend, "_discover_window", wraps=tend._discover_window):
        # Supply directory entries even on a case-ignoring volume so both spellings reach discovery.
        entry = mock.Mock(name=rival_name)
        entry.name = rival_name
        entry.stat.return_value = a.stat()
        real_scandir = os.scandir
        def duplicate_scan(path):
            result = real_scandir(path)
            if str(path) != str(a.parent):
                return result
            with result:
                entries = list(result) + [entry]
            cm = mock.MagicMock()
            cm.__enter__.return_value = iter(entries)
            return cm
        with mock.patch.object(os, "scandir", side_effect=duplicate_scan):
            assert_refused_opens_nothing("stage-path collision")
    if a != good:
        a.unlink()
with mock.patch.object(openplace, "snapshot", return_value=openplace.snapshot()._replace(whole=False)):
    assert_refused_opens_nothing("incomplete snapshot")
print("  ok   S4: login/stage collisions and incomplete snapshot refuse before transcript opens")
PY

echo "mirror-push-split S5: weekly-host tend prune without pull key (R12)"
S5="$T/s5"
mkdir -p "$S5/cfg/regatta" "$S5/cfg/wharf" "$S5/cfg/wharf-runs" "$S5/u/projects" "$S5/ext"
echo here > "$S5/cfg/wharf-runs/host"
echo Owner > "$S5/cfg/regatta/owner"
: > "$S5/cfg/regatta/guarded"
echo "$S5/logs" > "$S5/cfg/regatta/log-dir"
echo "$S5/u/projects" > "$S5/cfg/regatta/projects"
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$S5/gitconfig"
env -u CLAUDE_REPOS_JSON -u ACCOUNTS_FILE -u ACCOUNT_ORCA_FILE -u REGATTA_PROJECTS -u REGATTA_CONFIG \
  HOME="$S5/u" REGATTA_CONFIG="$S5/cfg" REGATTA_PROJECTS="$S5/u/projects" GIT_CONFIG_GLOBAL="$S5/gitconfig" \
  python3 - "$M/bin/tend" "$S5" "$M/../regatta/hooks" <<'PY' || fails=$((fails+1))
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

TEND_PATH, S5, CORE_DIR = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
CFG, U, EXT = S5 / "cfg", S5 / "u", S5 / "ext"
MD = CFG / "wharf" / "transcripts"
REGISTRY = CFG / "wharf" / "repos.json"
OVERLAY = CFG / "regatta" / "overlay"
MIRROR_PULL = CFG / "wharf" / "transcript-mirror"
MIRROR_TO = CFG / "wharf" / "transcript-mirror-to"
DAY = 86400

# One cloned open repo for bare `tend`, plus a quiet sync stub and a no-op rsync stub.
open_r = U / "projects" / "open"
open_r.mkdir(parents=True)
subprocess.run(["git", "-C", str(open_r), "init", "-q"], check=True, capture_output=True)
quiet_sync = S5 / "quiet-sync"
quiet_sync.write_text('#!/bin/sh\necho \'{"systemMessage": ""}\'\n')
quiet_sync.chmod(0o755)
noop_rsync = S5 / "noop-rsync"
noop_rsync.write_text("#!/bin/sh\nexit 0\n")
noop_rsync.chmod(0o755)
BASE_ENV = {**os.environ, "TEND_SYNC": str(quiet_sync), "TEND_RSYNC": str(noop_rsync)}


def run_tend(*args, extra_env=None):
    env = dict(BASE_ENV)
    if extra_env:
        env.update(extra_env)
    return subprocess.run([sys.executable, str(TEND_PATH), *args], capture_output=True, text=True, env=env)


def put(path, age_secs=0, body='{"cwd": "/tmp/open"}\n'):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)
    if age_secs:
        t = time.time() - age_secs
        os.utime(path, (t, t))
    return path


def set_reg(extra_conf=()):
    REGISTRY.write_text(json.dumps({
        "repos": {"open": {}, "sec": {}, "later": {}},
        "scopes": {"shut": {"confidential": True, "repos": ["sec", "cli-*x", *extra_conf]}, "pub": {"repos": ["open"]}},
    }))


set_reg()
ext_old = put(EXT / "outside-old.jsonl", age_secs=30 * DAY)
ext_dir = EXT / "outside-dir"
ext_target_file = put(ext_dir / "keep.jsonl", age_secs=30 * DAY)

# 1. --dry-run, pull-key-absent prune, 8-day boundary, newly fenced scope, symlink .jsonl kept, <host> & .at kept.
MD.mkdir(parents=True)
p1 = MD / "peer-push"
stamp1 = MD / "peer-push.at"
stamp1.write_text("1700000000\n")
arch_keep = put(p1 / "projects" / "transcripts" / "open" / "keep-7d.jsonl", age_secs=7 * DAY)
arch_old = put(p1 / "projects" / "transcripts" / "open" / "old-9d.jsonl", age_secs=9 * DAY)
arch_sec = put(p1 / "projects" / "transcripts" / "sec" / "s.jsonl", age_secs=60)
live_open = p1 / ".claude" / "projects" / "-Users-z-projects-open"
live_keep = put(live_open / "edge-keep.jsonl", age_secs=8 * DAY - 300)
live_drop = put(live_open / "edge-drop.jsonl", age_secs=8 * DAY + 300)
live_note = put(live_open / "notes.txt", age_secs=30 * DAY, body="keep\n")
live_link = live_open / "link-old.jsonl"
live_link.symlink_to(ext_old)
live_glob = put(p1 / ".claude-b" / "projects" / "-Users-z-projects-cli-x" / "g.jsonl", age_secs=60)
live_unk = put(p1 / ".claude" / "projects" / "-Users-z-work-q" / "u.jsonl", age_secs=60)
later_arch = put(p1 / "projects" / "transcripts" / "later" / "fresh.jsonl", age_secs=60)
later_live = put(p1 / ".claude" / "projects" / "-Users-z-projects-later" / "fresh.jsonl", age_secs=60)

# --dry-run previews and deletes nothing.
r = run_tend("--mirror", "--dry-run")
assert r.returncode == 0 and "mirror peer-push: would prune 3 fenced folder(s), 2 aged-out transcript(s)" in r.stdout, r
for f in (arch_keep, arch_old, arch_sec, live_keep, live_drop, live_note, live_glob, live_unk, later_arch, later_live):
    assert f.exists(), f"dry-run removed {f}"
assert live_link.is_symlink() and ext_old.exists() and stamp1.read_text() == "1700000000\n"
print("  ok   S5: --dry-run previews fenced folders and >8d files and deletes nothing")

# Live --mirror without pull key prunes fenced/unknown folders and >8d regular .jsonl, keeping <=8d, non-.jsonl, symlink .jsonl, and .at.
r = run_tend("--mirror")
assert r.returncode == 0 and "mirror peer-push: 4 transcript(s)" in r.stdout, r
assert "3 fenced folder(s) removed, 2 aged-out transcript(s) removed" in r.stdout, r
for gone in (arch_old, arch_sec.parent, live_drop, live_glob.parent, live_unk.parent):
    assert not gone.exists(), f"expected removed: {gone}"
assert not (p1 / ".claude-b").exists(), "emptied .claude-b login dir should be removed"
for kept in (arch_keep, live_keep, live_note, later_arch, later_live, p1, stamp1, ext_old):
    assert kept.exists(), f"expected kept: {kept}"
assert live_link.is_symlink() and stamp1.read_text() == "1700000000\n"
print("  ok   S5: pull-key-absent prune removes fenced/unknown dirs and >8d .jsonl (8d boundary, symlink .jsonl untouched)")

# Newly fenced scope removes its previously quoted archive and live folders.
set_reg(extra_conf=("later",))
r = run_tend("--mirror")
assert r.returncode == 0 and "2 fenced folder(s) removed" in r.stdout, r
assert not later_arch.parent.exists() and not later_live.parent.exists()
assert arch_keep.exists() and live_keep.exists()
set_reg()
print("  ok   S5: newly confidential scope removes its mirrored archive and live folders")

# 2. Empty host folder after prune: all subfolders emptied, <host>/ stays empty and <host>.at stays intact.
shutil.rmtree(MD)
pe = MD / "peer-empty"
stampe = MD / "peer-empty.at"
MD.mkdir(parents=True)
stampe.write_text("1700000001\n")
put(pe / "projects" / "transcripts" / "open" / "old.jsonl", age_secs=9 * DAY)
put(pe / ".claude" / "projects" / "-Users-z-projects-open" / "old2.jsonl", age_secs=9 * DAY)
put(pe / ".claude-b" / "projects" / "-Users-z-projects-sec" / "s.jsonl", age_secs=60)
r = run_tend("--mirror")
assert r.returncode == 0 and "mirror peer-empty: 0 transcript(s)" in r.stdout, r
assert pe.is_dir() and list(pe.iterdir()) == [], list(pe.iterdir())
assert stampe.read_text() == "1700000001\n"
# A second run on the already-empty host folder is clean and quiet.
r = run_tend("--mirror")
assert r.returncode == 0 and r.stdout == "", r
print("  ok   S5: empty host folder after prune keeps empty <host>/ and <host>.at")

# 3. Pulled host keeps today's prune (>8d file kept), while pushed-only sibling is pruned; push key disables prune.
shutil.rmtree(MD)
pulled_old = put(MD / "peer-pull" / ".claude" / "projects" / "-Users-z-projects-open" / "old-pull.jsonl", age_secs=12 * DAY)
pushed_old = put(MD / "peer-push" / ".claude" / "projects" / "-Users-z-projects-open" / "old-push.jsonl", age_secs=12 * DAY)
MIRROR_PULL.write_text("peer-pull\n")
r = run_tend("--mirror")
assert r.returncode == 0, r
assert pulled_old.exists(), "pulled host must keep >8d file (today's prune only)"
assert not pushed_old.exists() and (MD / "peer-push").is_dir() and list((MD / "peer-push").iterdir()) == []
# A pull list with one line that does not read cannot say which folders are pushed: nothing is pruned.
torn_old = put(MD / "peer-torn" / ".claude" / "projects" / "-Users-z-projects-open" / "old.jsonl", age_secs=12 * DAY)
MIRROR_PULL.write_text("peer-pull\npeer-torn:/x y\n")
r = run_tend("--mirror")
assert r.returncode == 1 and "nothing pruned" in r.stdout and torn_old.exists() and pulled_old.exists(), r
# A host the list holds in a note (on its own line, split one word per line, beside a host, punctuated), or this host's own name: left whole, said, the rest pruned.
for listed in ("peer-pull\n# the laptop\npeer-torn\nHERE.example\n", "peer-pull\nhere\n#\nthe\nlaptop\nz@peer-torn\n",
               "peer-pull #peer-torn is off\nhere\n", "peer-pull\nhere\n(z@peer-torn, peer-x/y)\n",
               "peer-pull # moved.peer-torn\nhere\n", "peer-pull # ex-peer-torn--off, not peer-otherwise\nhere\n"):
    own_old = put(MD / "here" / ".claude" / "projects" / "-Users-z-projects-open" / "old.jsonl", age_secs=12 * DAY)
    other_old = put(MD / "peer-other" / ".claude" / "projects" / "-Users-z-projects-open" / "old.jsonl", age_secs=12 * DAY)
    MIRROR_PULL.write_text(listed)
    r = run_tend("--mirror")
    assert r.returncode == 1 and "holds here, peer-torn but" in r.stdout, r
    assert torn_old.exists() and own_old.exists() and pulled_old.exists() and not other_old.exists(), r
for d in ("peer-torn", "here", "peer-other"):
    shutil.rmtree(MD / d)
# This host's own listed name matches whole, not by containment: a pushed host named for only part of it is still pruned.
host_key = CFG / "wharf-runs" / "host"
host_saved = host_key.read_text()
try:
    host_key.write_text("mac-mini\n")
    MIRROR_PULL.write_text("peer-pull\nmac-mini\n")
    mini_old = put(MD / "mini" / ".claude" / "projects" / "-Users-z-projects-open" / "old.jsonl", age_secs=12 * DAY)
    mini_sec = put(MD / "mini" / ".claude" / "projects" / "-Users-z-projects-sec" / "s.jsonl", age_secs=60)
    r = run_tend("--mirror")
    assert r.returncode == 0 and "holds" not in r.stdout, r
    assert not mini_old.exists() and not mini_sec.parent.exists() and pulled_old.exists(), r
    assert (MD / "mini").is_dir() and list((MD / "mini").iterdir()) == [], list((MD / "mini").iterdir())
    # Exact own-name folder is still held while the part-named sibling is pruned.
    mac_mini_old = put(MD / "mac-mini" / ".claude" / "projects" / "-Users-z-projects-open" / "old.jsonl", age_secs=12 * DAY)
    mini_old2 = put(MD / "mini" / ".claude" / "projects" / "-Users-z-projects-open" / "old.jsonl", age_secs=12 * DAY)
    r = run_tend("--mirror")
    assert r.returncode == 1 and "holds mac-mini but" in r.stdout, r
    assert mac_mini_old.exists() and not mini_old2.exists() and pulled_old.exists(), r
finally:
    host_key.write_text(host_saved)
    for d in ("mini", "mac-mini"):
        shutil.rmtree(MD / d, ignore_errors=True)
MIRROR_PULL.unlink()
pushed_keep = put(MD / "peer-push" / ".claude" / "projects" / "-Users-z-projects-open" / "old.jsonl", age_secs=12 * DAY)
print("  ok   S5: pulled host keeps today's prune, pushed-only host pruned")

# 4. Bare `tend` prunes pushed host and tends repos (exit 0); failure in mirror is WARN only, repos still tended.
r = run_tend()
assert r.returncode == 0 and "open: nothing to say" in r.stdout and not pushed_keep.exists(), r
print("  ok   S5: bare tend prunes pushed host and tends repos (exit 0)")

# S25 (R12, R17): beside the push key every <host> folder but this host's own is pruned, whatever the pull list names.
SEND_TRIED = "open exit 255: ssh: no road — not sent to"   # the one receiver is silent: the send was reached (S26)
no_ssh = S5 / "no-ssh"
no_ssh.write_text("#!/bin/sh\necho 'ssh: no road' >&2\nexit 255\n")
no_ssh.chmod(0o755)
BASE_ENV["TEND_SSH"] = str(no_ssh)
(CFG / "lighthouse").mkdir(exist_ok=True)
(CFG / "lighthouse" / "hosts").write_text("here\nweekly\n")


def seed_s25():
    shutil.rmtree(MD, ignore_errors=True)
    live = MD / "peer-mac" / ".claude" / "projects" / "-Users-z-projects-open"
    gone = [put(live / "old.jsonl", age_secs=9 * DAY), put(live / ".old.jsonl.Ab12Cd", age_secs=9 * DAY),
            put(MD / "peer-mac" / "projects" / "transcripts" / "later" / "fenced.jsonl", age_secs=60)]
    kept = [put(live / "new.jsonl", age_secs=7 * DAY), put(live / ".new.jsonl.Ef34Gh", age_secs=7 * DAY),
            put(live / ".notes.txt.Ij56Kl", age_secs=30 * DAY)]
    return gone, kept


set_reg(extra_conf=("later",))
MIRROR_PULL.write_text("peer-mac\n")
MIRROR_TO.write_text("weekly:.config/regatta/wharf/transcripts\n")
gone, kept = seed_s25()
for args in (("--mirror", "--dry-run"), ("--dry-run",)):
    r = run_tend(*args)
    assert r.returncode == 0 and "mirror peer-mac: would prune 1 fenced folder(s), 2 aged-out transcript(s)" in r.stdout, (args, r)
    assert all(f.exists() for f in gone + kept) and "mirror peer-mac: would run" not in r.stdout, (args, r)
r = run_tend("--mirror")
assert r.returncode == 1 and SEND_TRIED in r.stdout, r
assert r.stdout.index("mirror peer-mac: 1 transcript(s)") < r.stdout.index(SEND_TRIED), "the prune comes before the send"
assert not any(f.exists() for f in gone) and all(f.exists() for f in kept), r
gone, kept = seed_s25()
r = run_tend()
assert r.returncode == 0 and "WARN" not in r.stdout and "open: nothing to say" in r.stdout, r
assert not any(f.exists() for f in gone) and all(f.exists() for f in kept), r
print("  ok   S25: a sending host prunes the other's folder before its send, a killed rsync's old temporary file too; bare tend; --dry-run")

# A push key that does not read, or names this host alone, prunes all the same; so does one that is a dangling link.
for to_text, rc, said in (("#\nnote\n", 1, "opens with a note"), ("", 1, "is empty"), (None, 1, "dangling"),
                          ("here:wharf/transcripts\n", 0, "")):
    MIRROR_TO.unlink()
    if to_text is None:
        MIRROR_TO.symlink_to(S5 / "no-such-list")
    else:
        MIRROR_TO.write_text(to_text)
    for args in (("--mirror",), ()):
        gone, kept = seed_s25()
        r = run_tend(*args)
        assert r.returncode == (rc if args else 0) and said in r.stdout, (to_text, args, r)
        assert not any(f.exists() for f in gone) and all(f.exists() for f in kept), (to_text, args, r)
MIRROR_TO.unlink()
print("  ok   S25: a push key that does not read, or that names this host alone, still prunes")

# This host's own name: left whole with a WARN, the rest pruned. A prune that fails, or breaks, stops no send.
MIRROR_TO.write_text("weekly:.config/regatta/wharf/transcripts\n")
gone, kept = seed_s25()
own_old = put(MD / "here" / ".claude" / "projects" / "-Users-z-projects-sec" / "old.jsonl", age_secs=12 * DAY)
r = run_tend("--mirror", "--dry-run")
assert r.returncode == 1 and "has this host's own name — not pruned" in r.stdout and "mirror counts:" in r.stdout, r
r = run_tend("--mirror")
assert r.returncode == 1 and own_old.exists() and not any(f.exists() for f in gone) and SEND_TRIED in r.stdout, r
gone, kept = seed_s25()
REGISTRY.write_text("{torn")
r = run_tend("--mirror")
assert r.returncode == 1 and "nothing pruned" in r.stdout and "no open berths can be told" in r.stdout, r   # the send asks too, and has no one
assert all(f.exists() for f in gone + kept), r
set_reg(extra_conf=("later",))
broken = (f"import runpy, sys; sys.path.insert(0, {CORE_DIR!r}); import common\n"
          f"real = common.mirror_fence\n"
          f"def fence(reg=None):   # the prune's own ask alone breaks: the scan asks it again\n"
          f"    common.mirror_fence = real\n"
          f"    raise RuntimeError('boom')\n"
          f"common.mirror_fence = fence\n"
          f"sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')")
r = subprocess.run([sys.executable, "-c", broken, str(TEND_PATH), "--mirror"], capture_output=True, text=True, env=BASE_ENV)
assert r.returncode == 1 and "RuntimeError: boom" in r.stdout and SEND_TRIED in r.stdout, r
assert all(f.exists() for f in gone + kept), r
MIRROR_TO.unlink()
MIRROR_PULL.unlink()
set_reg()
print("  ok   S25: this host's own name left whole; a failed prune stops no send and fails the run")

# 5. Fail closed (delete nothing, WARN, exit 1 under --mirror; WARN + exit 0 in bare tend) on torn/overlay-missing registry and absent mirror_fence.
def seed_fail_host():
    shutil.rmtree(MD, ignore_errors=True)
    f_old = put(MD / "peer-f" / "projects" / "transcripts" / "open" / "old.jsonl", age_secs=12 * DAY)
    f_sec = put(MD / "peer-f" / "projects" / "transcripts" / "sec" / "s.jsonl", age_secs=60)
    return f_old, f_sec

f_old, f_sec = seed_fail_host()
REGISTRY.write_text("{torn")
r = run_tend("--mirror")
assert r.returncode == 1 and "WARN mirror:" in r.stdout and f_old.exists() and f_sec.exists(), r
r_b = run_tend()
assert "WARN mirror:" in r_b.stdout and f_old.exists() and f_sec.exists(), r_b
r_dry = run_tend("--mirror", "--dry-run")
assert r_dry.returncode == 1 and "WARN mirror:" in r_dry.stdout, r_dry
REGISTRY.write_text(json.dumps({"repos": {"open": {}}, "scopes": {"shut": {"confidential": True, "repos": "bad"}}}))
r = run_tend("--mirror")
assert r.returncode == 1 and "WARN mirror:" in r.stdout and f_old.exists() and f_sec.exists(), r

# Missing registry beside standing and dangling overlay marker.
REGISTRY.unlink()
OVERLAY.write_text(str(S5) + "\n")
r = run_tend("--mirror")
assert r.returncode == 1 and "missing beside an overlay" in r.stdout and str(REGISTRY) in r.stdout and "None" not in r.stdout, r
assert f_old.exists() and f_sec.exists()
OVERLAY.unlink()
OVERLAY.symlink_to(S5 / "no-such-overlay")
r = run_tend("--mirror")
assert r.returncode == 1 and "missing beside an overlay" in r.stdout and str(REGISTRY) in r.stdout and "None" not in r.stdout, r
assert f_old.exists() and f_sec.exists()
OVERLAY.unlink()
set_reg()

# Absent common.mirror_fence fails closed in --mirror (exit 1) and bare tend (WARN, repos tended, exit 0).
def run_without_fence(*args):
    code = (f"import runpy, sys; sys.path.insert(0, {CORE_DIR!r}); import common; "
            f"del common.mirror_fence; sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')")
    return subprocess.run([sys.executable, "-c", code, str(TEND_PATH), *args],
                          capture_output=True, text=True, env=BASE_ENV)

r = run_without_fence("--mirror")
assert r.returncode == 1 and "predates mirror_fence" in r.stdout and f_old.exists() and f_sec.exists(), r
r = run_without_fence()
assert r.returncode == 0 and "predates mirror_fence" in r.stdout and "open: nothing to say" in r.stdout, r
assert f_old.exists() and f_sec.exists()
print("  ok   S5: torn/malformed/overlay-missing registry and absent mirror_fence fail closed and delete nothing")

# A folder name no strict stdout encodes is escaped in the WARN; the repos are still tended.
odd = os.fsencode(str(MD)) + b"/peer-\xff"
try:
    os.symlink(os.fsencode(str(ext_dir)), odd)
except OSError:
    odd = None   # a volume that refuses such a name (APFS)
if odd:
    r = run_tend(extra_env={"PYTHONIOENCODING": "utf-8:strict"})
    assert r.returncode == 0 and "WARN mirror peer-" in r.stdout and "open: nothing to say" in r.stdout, r
    os.unlink(odd)

# 6. Symlinked layers refused at every level (wharf/transcripts, <host>, projects, transcripts, .claude*, .claude*/projects, leaf folder).
def check_link_refused(name, setup_fn, preserve):
    shutil.rmtree(MD, ignore_errors=True)
    if MD.is_symlink():
        MD.unlink()
    setup_fn()
    r_m = run_tend("--mirror")
    assert r_m.returncode == 1 and "is a link" in r_m.stdout, (name, r_m)
    assert ext_target_file.exists() and all(p.exists() for p in preserve()), (name, "deleted through link or in refused host")
    r_b = run_tend()
    assert r_b.returncode == 0 and "WARN mirror" in r_b.stdout and "open: nothing to say" in r_b.stdout, (name, r_b)
    assert ext_target_file.exists() and all(p.exists() for p in preserve()), (name, "bare tend deleted through link")

check_link_refused("MIRROR_DIR link", lambda: MD.symlink_to(ext_dir), lambda: [ext_target_file])
check_link_refused("host dir link", lambda: (MD.mkdir(parents=True), (MD / "peer-l").symlink_to(ext_dir)), lambda: [ext_target_file])

def _setup_layer(rel_link):
    keep_old = put(MD / "peer-l" / ".claude-other" / "projects" / "-Users-z-projects-open" / "old.jsonl", age_secs=12 * DAY)
    lp = MD / "peer-l" / rel_link
    lp.parent.mkdir(parents=True, exist_ok=True)
    lp.symlink_to(ext_dir)
    return keep_old

for layer_rel in (
    "projects",
    "projects/transcripts",
    "projects/transcripts/sec",
    ".claude",
    ".claude/projects",
    ".claude/projects/-Users-z-projects-sec",
):
    saved = []
    check_link_refused(f"layer {layer_rel}", lambda r=layer_rel, s=saved: s.append(_setup_layer(r)), lambda s=saved: s)

# A folder, or a root above it, swapped for a link after the layers were read: never followed.
for swap, verdict in ((s, v) for s in ("projects/transcripts/open", ".claude/projects", ".", "..") for v in ("quote", "fenced")):
    shutil.rmtree(MD, ignore_errors=True)
    host = MD / "peer-s"
    put(host / "projects" / "transcripts" / "open" / "new.jsonl", age_secs=60)
    put(host / ".claude" / "projects" / "open" / "new.jsonl", age_secs=60)
    outside = EXT / ("swap-" + swap.replace("/", "-"))
    victim = put(outside / {"projects/transcripts/open": "x.jsonl", ".claude/projects": "open/x.jsonl",
                            ".": "projects/transcripts/open/x.jsonl", "..": "peer-s/projects/transcripts/open/x.jsonl"}[swap],
                 age_secs=30 * DAY)
    at = Path(os.path.normpath(host / swap))
    code = (f"import os, runpy, sys; sys.path.insert(0, {CORE_DIR!r}); import common\n"
            f"at, out = {str(at)!r}, {str(outside)!r}\n"
            f"def fence(_rel):\n"
            f"    if not os.path.islink(at):\n"
            f"        os.rename(at, at + '.was'); os.symlink(out, at)\n"
            f"    return {verdict!r}\n"
            f"common.mirror_fence = lambda reg=None: fence\n"
            f"sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')")
    r = subprocess.run([sys.executable, "-c", code, str(TEND_PATH), "--mirror"], capture_output=True, text=True, env=BASE_ENV)
    assert at.is_symlink() and victim.exists(), (swap, verdict, r)
    assert r.returncode == 1 and "is a link — not pruned" in r.stdout, (swap, verdict, r)
    at.unlink()
    shutil.rmtree(f"{at}.was", ignore_errors=True)
# A root another tend's prune takes between the lstat and the listing: no WARN, the host's other layers pruned.
gone_root = MD / "peer-g" / ".claude-b" / "projects"
gone_root.mkdir(parents=True)
gone_old = put(MD / "peer-g" / "projects" / "transcripts" / "open" / "old.jsonl", age_secs=12 * DAY)
code = (f"import os, runpy, sys\n"
        f"real, at = os.scandir, {str(gone_root)!r}\n"
        f"def scandir(p='.'):\n"
        f"    if str(p) == at and os.path.isdir(at):\n"
        f"        os.rmdir(at)\n"
        f"    return real(p)\n"
        f"os.scandir = scandir\n"
        f"sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')")
r = subprocess.run([sys.executable, "-c", code, str(TEND_PATH), "--mirror"], capture_output=True, text=True, env=BASE_ENV)
assert not gone_root.exists() and r.returncode == 0 and "WARN" not in r.stdout and not gone_old.exists(), r
# A folder found empty (a push has just made it) stays, with its root; one this run emptied goes.
fresh = MD / "peer-e" / ".claude" / "projects" / "-Users-z-projects-new"
fresh.mkdir(parents=True)
bare_root = MD / "peer-e" / ".claude-b" / "projects"
bare_root.mkdir(parents=True)
aged = put(fresh.parent / "-Users-z-projects-open" / "old.jsonl", age_secs=12 * DAY)
r = run_tend("--mirror")
assert r.returncode == 0 and fresh.is_dir() and bare_root.is_dir() and not aged.parent.exists(), r
if MD.is_symlink():
    MD.unlink()
shutil.rmtree(MD, ignore_errors=True)
# Symlinked wharf/ itself: refused without entering the target where a transcripts/ stands behind it; with none there, or dangling, no line.
wharf_dir = CFG / "wharf"
wharf_bak = S5 / "wharf-bak"
wharf_ext = EXT / "wharf-real"
wharf_empty = EXT / "wharf-no-transcripts"
wharf_empty.mkdir(parents=True, exist_ok=True)
ext_wharf_old = put(wharf_ext / "transcripts" / "peer-w" / "projects" / "transcripts" / "open" / "old.jsonl", age_secs=12 * DAY)
shutil.move(str(wharf_dir), str(wharf_bak))
try:
    for w_target in (wharf_ext, wharf_empty, EXT / "no-such-wharf"):
        wharf_dir.symlink_to(w_target)
        try:
            r = run_tend("--mirror")
            if w_target == wharf_ext:
                assert r.returncode == 1 and f"{wharf_dir} is a link" in r.stdout, (w_target, r)
            else:
                assert (r.returncode, r.stdout, r.stderr) == (0, "", ""), (w_target, r)
            assert ext_wharf_old.exists(), (w_target, r)
        finally:
            wharf_dir.unlink()
finally:
    shutil.move(str(wharf_bak), str(wharf_dir))
if os.geteuid() != 0:
    u_old = put(MD / "peer-u" / "projects" / "transcripts" / "open" / "old.jsonl", age_secs=12 * DAY)
    (MD / "peer-u").chmod(0o000)
    try:
        r = run_tend("--mirror")
        assert r.returncode == 1 and "WARN mirror peer-u:" in r.stdout, r
    finally:
        (MD / "peer-u").chmod(0o755)
    assert u_old.exists()
    shutil.rmtree(MD)
    # Unreadable quoted folder must not abort pruning of later confidential folders.
    p_unr = MD / "peer-p"
    q_unr = p_unr / ".claude" / "projects" / "-Users-z-projects-open"
    put(q_unr / "old.jsonl", age_secs=12 * DAY)
    sec_same = put(p_unr / ".claude" / "projects" / "-Users-z-projects-sec" / "s.jsonl", age_secs=60)
    sec_next = put(p_unr / ".claude-b" / "projects" / "-Users-z-projects-sec" / "s.jsonl", age_secs=60)
    q_unr.chmod(0o000)
    try:
        r = run_tend("--mirror")
        assert r.returncode == 1 and "WARN mirror peer-p:" in r.stdout, r
        assert not sec_same.exists() and not sec_next.exists(), "unreadable quoted folder left later confidential folders unpruned"
    finally:
        q_unr.chmod(0o755)
    shutil.rmtree(MD)
    # One entry of a fenced folder that will not go never keeps the rest of it.
    f_sec = MD / "peer-e" / "projects" / "transcripts" / "sec"
    fresh = [put(f_sec / f"{n}.jsonl", age_secs=60) for n in ("a", "z")]
    put(f_sec / "m" / "x.jsonl", age_secs=60)
    (f_sec / "m").chmod(0o000)
    try:
        r = run_tend("--mirror")
        assert r.returncode == 1 and "WARN mirror peer-e: 1 path(s) would not go" in r.stdout, r
        assert not any(f.exists() for f in fresh) and (f_sec / "m").is_dir(), "a stuck entry kept fenced transcripts"
    finally:
        (f_sec / "m").chmod(0o755)
    shutil.rmtree(MD)
    # Read-only parent directory (0555) failing rmdir must not abort pruning of later confidential folders.
    p_ro = MD / "peer-ro"
    ro_old = put(p_ro / "projects" / "transcripts" / "open" / "old.jsonl", age_secs=12 * DAY)
    ro_sec = put(p_ro / ".claude" / "projects" / "-Users-z-projects-sec" / "s.jsonl", age_secs=60)
    (p_ro / "projects").chmod(0o555)
    try:
        r = run_tend("--mirror")
        assert r.returncode == 1 and "WARN mirror peer-ro:" in r.stdout, r
        assert not ro_old.exists() and not ro_sec.exists(), "read-only parent dir left later confidential folder unpruned"
    finally:
        (p_ro / "projects").chmod(0o755)
print("  ok   S5: symlinked layers, unreadable quoted folder and read-only parent dir handled safely (confidential folders still pruned)")
PY

echo "mirror-push-split S24: receivers, mirror_to list, dispatch lanes and --mirror --receivers"
S24="$T/s24"
mkdir -p "$S24/cfg/regatta" "$S24/cfg/wharf" "$S24/cfg/wharf-runs/nodes/box" "$S24/cfg/lighthouse" "$S24/u/projects"
echo here > "$S24/cfg/wharf-runs/host"
echo Owner > "$S24/cfg/regatta/owner"
: > "$S24/cfg/regatta/guarded"
echo "$S24/logs" > "$S24/cfg/regatta/log-dir"
echo "$S24/u/projects" > "$S24/cfg/regatta/projects"
echo sec > "$S24/cfg/wharf-runs/nodes/box/scope"
echo box-ssh > "$S24/cfg/wharf-runs/nodes/box/ssh"
printf 'here\npeer-a\npeer-b\npeer-off\npeer-ret\npeer-noroad\nbox-agent\n' > "$S24/cfg/lighthouse/hosts"
env -u CLAUDE_REPOS_JSON -u ACCOUNTS_FILE -u ACCOUNT_ORCA_FILE -u REGATTA_PROJECTS -u REGATTA_CONFIG -u TEND_DISPATCH \
  -u REGATTA_HOME -u CLAUDE_CONFIG_DIR HOME="$S24/u" REGATTA_CONFIG="$S24/cfg" REGATTA_PROJECTS="$S24/u/projects" \
  python3 - "$M/bin/tend" "$S24" "$M" "$M/../regatta" <<'PY' || fails=$((fails+1))
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

TEND_PATH, S24, WHARF_MOD, REGATTA_MOD = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
CFG = S24 / "cfg"
REG = CFG / "wharf" / "repos.json"
MIRROR_TO = CFG / "wharf" / "transcript-mirror-to"
MIRROR_PULL = CFG / "wharf" / "transcript-mirror"
STUB_JSON = S24 / "lanes.json"
STUB_RC = S24 / "lanes.rc"
DISP = S24 / "dispatch-stub"
DISP.write_text(
    "#!/bin/sh\n"
    '[ "$1" = host ] && [ "$2" = --json ] || { echo "bad args: $*" >&2; exit 2; }\n'
    f'cat "{STUB_JSON}"\n'
    f'exit "$(cat "{STUB_RC}")"\n'
)
DISP.chmod(0o755)

REG.write_text(json.dumps({
    "repos": {"open-r": {}, "sec-r": {}},
    "scopes": {
        "opn": {"repos": ["open-r"]},
        "sec": {"repos": ["sec-r"], "confidential": True, "berths": ["sec-agent", "box-agent"]},
    },
}))

def set_lanes(payload, rc=0):
    STUB_JSON.write_text(json.dumps(payload) if isinstance(payload, dict) else str(payload))
    STUB_RC.write_text(str(rc))

def run_tend(*args, env_over=None):
    env = dict(os.environ, TEND_DISPATCH=str(DISP))
    if env_over:
        for k, v in env_over.items():
            if v is None:
                env.pop(k, None)
            else:
                env[k] = v
    return subprocess.run([sys.executable, str(TEND_PATH), *args], capture_output=True, text=True, env=env)

all_on = {
    "home": True, "unreadable": None, "offline": None, "bad": [], "retired": ["peer-ret"],
    "hosts": {
        "here": {"builds": "off", "finishes": "on"},   # own lane off must not affect `this host: a berth`
        "peer-a": {"builds": "on", "finishes": "on"},
        "peer-b": {"builds": "on", "finishes": "on"},
        "peer-off": {"builds": "off", "finishes": "on"},
        "peer-noroad": {"builds": "on", "finishes": "on"},
    },
}
set_lanes(all_on)

# 1. Option rejections.
for bad_args in (("--receivers",), ("--mirror", "--receivers", "--counts"),
                 ("--mirror", "--receivers", "--list"), ("--mirror", "--receivers", str(S24))):
    r = run_tend(*bad_args)
    assert r.returncode != 0, (bad_args, r)

# 2. Without push key, ignores broken pull list, reports no road / lane off / retired and `this host: a berth`.
MIRROR_PULL.write_text("-oBadOption\n")
r = run_tend("--mirror", "--receivers")
assert r.returncode == 0, r
lines = r.stdout.splitlines()
assert "mirror peer-a: no road" in lines, lines
assert "mirror peer-b: no road" in lines, lines
assert "mirror peer-noroad: no road" in lines, lines
assert "mirror peer-off: lane off" in lines, lines
assert "mirror peer-ret: lane off (retired)" in lines, lines
assert lines[-1] == "this host: a berth", lines
assert not any("here:" in l for l in lines), lines
MIRROR_PULL.unlink()
print("  ok   S24: --receivers without push key, option rejections, no road / lane off / retired, own lane off still a berth")

# 3. Alias with berth named, ~/ path cut once, own line skipped, note ends list, off:<host> lane.
all_on_offhost = json.loads(json.dumps(all_on))
all_on_offhost["hosts"]["peer-off"]["builds"] = "off:parent"
set_lanes(all_on_offhost)
MIRROR_TO.write_text(
    "here:" + "~" + "/.config/regatta/wharf/transcripts\n"
    "Here=here-alias:wharf/transcripts\n"
    "peer-a=user@peer-a-alias:" + "~" + "/.config/regatta/wharf/transcripts/\n"
    "peer-b:" + "~" + "/wharf/transcripts\n"
    "peer-off:wharf/transcripts\n"
    "(\nignored-after-note\n"
    "ghost:wharf/transcripts\n"
)
r = run_tend("--mirror", "--receivers")
assert r.returncode == 0, r
lines = r.stdout.splitlines()
assert "mirror peer-a: receives by user@peer-a-alias (.config/regatta/wharf/transcripts)" in lines, lines
assert "mirror peer-b: receives by peer-b (wharf/transcripts)" in lines, lines
assert "mirror peer-off: lane off (off:parent)" in lines, lines
assert "mirror peer-noroad: no road" in lines, lines
assert "mirror peer-ret: lane off (retired)" in lines, lines
assert not any("ghost" in l or "ignored-after-note" in l or "mirror here:" in l for l in lines), lines
assert lines[-1] == "this host: a berth", lines
print("  ok   S24: alias with berth named, ~/ cut once, own line skipped, note ends list, off:<host>")

# 4. Own line alone: valid, no error.
MIRROR_TO.write_text("here:" + "~" + "/.config/regatta/wharf/transcripts\n#\nnote\n")
r = run_tend("--mirror", "--receivers")
assert r.returncode == 0 and "WARN" not in r.stdout and r.stdout.splitlines()[-1] == "this host: a berth", r

# 5. Invented host, confidential scope's node (named and folder-bound), alias without berth named, bad line beside good, duplicate label.
set_lanes(all_on)
MIRROR_TO.write_text(
    "peer-a=peer-a-alias:" + "~" + "/.config/regatta/wharf/transcripts\n"
    "peer-a:wharf/transcripts\n"
    "peer-a-alias:wharf/transcripts\n"
    "ghost:wharf/transcripts\n"
    "sec-agent:wharf/transcripts\n"
    "box-agent:wharf/transcripts\n"
    "bad-no-colon\n"
    "peer-b:~other/wharf/transcripts\n"
    "peer-b:~/~/wharf/transcripts\n"
    "peer-b:-bad/wharf/transcripts\n"
    "peer-b:wharf/transcripts\n"
)
r = run_tend("--mirror", "--receivers")
assert r.returncode == 1, r
out = r.stdout
assert "mirror peer-a: receives by peer-a-alias (.config/regatta/wharf/transcripts)" in out, out
assert "mirror peer-b: receives by peer-b (wharf/transcripts)" in out, out
assert "peer-a named twice" in out, out
assert "WARN mirror peer-a-alias: refused by berth rule" in out, out
assert "WARN mirror ghost: refused by berth rule" in out, out
assert "WARN mirror sec-agent: refused by berth rule" in out, out
assert "WARN mirror box-agent: refused by berth rule" in out, out
assert "bad-no-colon" in out and "~other/wharf/transcripts" in out, out
assert out.splitlines()[-1] == "this host: a berth", out
print("  ok   S24: invented host, confidential nodes, alias without berth, bad lines beside good, duplicate label")

# 6. Alias without berth named leaves real berth as `no road`.
MIRROR_TO.write_text("peer-a-alias:wharf/transcripts\n")
r = run_tend("--mirror", "--receivers")
assert r.returncode == 1 and "mirror peer-a: no road" in r.stdout and "WARN mirror peer-a-alias: refused by berth rule" in r.stdout, r

# 7. Fatal file errors (opens with note, empty, dangling link) refuse every send, still print `this host`.
for content in ("#\nnote\npeer-a:wharf/transcripts\n", "(\nnote\n", "   \n"):
    MIRROR_TO.write_text(content)
    r = run_tend("--mirror", "--receivers")
    assert r.returncode == 1 and "WARN mirror:" in r.stdout and "receives by" not in r.stdout and r.stdout.splitlines()[-1] == "this host: a berth", (content, r)
    for peer in ("peer-a", "peer-b", "peer-noroad", "peer-off", "peer-ret"):
        assert r.stdout.splitlines().count(f"WARN mirror {peer}: push list unread — not sent to") == 1, (content, r)
MIRROR_TO.unlink()
MIRROR_TO.symlink_to(S24 / "no-target")
r = run_tend("--mirror", "--receivers")
assert r.returncode == 1 and "dangling" in r.stdout and "receives by" not in r.stdout, r
MIRROR_TO.unlink()

# 8. Lane states: held, bad, unlisted, unreadable (exit 4), no answer (exit 1 / bad JSON), offline (used, exit 0).
MIRROR_TO.write_text("peer-a:wharf/transcripts\npeer-b:wharf/transcripts\n")
lanes_prob = json.loads(json.dumps(all_on))
lanes_prob["hosts"]["peer-a"]["builds"] = "held"
lanes_prob["bad"] = ["peer-b"]
del lanes_prob["hosts"]["peer-noroad"]
set_lanes(lanes_prob)
r = run_tend("--mirror", "--receivers")
assert r.returncode == 1, r
assert "WARN mirror peer-a: lane held — not sent to" in r.stdout, r.stdout
assert "WARN mirror peer-b: lane bad — not sent to" in r.stdout, r.stdout
assert "WARN mirror peer-noroad: lane unlisted — not sent to" in r.stdout, r.stdout
assert "receives by" not in r.stdout, r.stdout

def assert_lanes_unavailable(result):
    lines = result.stdout.splitlines()
    assert result.returncode == 1 and "receives by" not in result.stdout, result
    for peer in ("peer-a", "peer-b", "peer-noroad", "peer-off", "peer-ret"):
        assert lines.count(f"WARN mirror {peer}: lane unavailable — not sent to") == 1, lines
    assert lines[-1] == "this host: a berth", lines
    assert not any("mirror here:" in line for line in lines), lines

set_lanes({"home": True, "unreadable": "torn switches.json", "offline": None, "bad": [], "retired": [], "hosts": {}}, rc=4)
r = run_tend("--mirror", "--receivers")
assert r.returncode == 1 and "unreadable (torn switches.json)" in r.stdout and "receives by" not in r.stdout, r
assert_lanes_unavailable(r)

r = run_tend("--mirror", "--receivers", env_over={
    "TEND_DISPATCH": shlex.join([sys.executable, "-c", "import time; time.sleep(5)"]),
    "TEND_LANE_TIMEOUT": "0.1",
})
assert "no answer within 0.1 s" in r.stdout, r
assert_lanes_unavailable(r)

set_lanes("not json", rc=1)
r = run_tend("--mirror", "--receivers")
assert r.returncode == 1 and "lane switches exit 1" in r.stdout and "receives by" not in r.stdout, r
assert_lanes_unavailable(r)

lanes_off = json.loads(json.dumps(all_on))
lanes_off["offline"] = "hosts ref unreachable"
set_lanes(lanes_off, rc=0)
r = run_tend("--mirror", "--receivers")
assert r.returncode == 0 and "offline (hosts ref unreachable)" in r.stdout, r
assert "mirror peer-a: receives by peer-a (wharf/transcripts)" in r.stdout, r.stdout
assert "mirror peer-b: receives by peer-b (wharf/transcripts)" in r.stdout, r.stdout
print("  ok   S24: lane held/bad/unlisted/unreadable/timeout/no-answer fail closed with peer verdicts; offline uses last copy")

# 8b. No queue home: no switch was read, so the berth rule alone decides without an overlay and the run fails beside one.
no_home = json.loads(json.dumps(all_on))
no_home["home"] = False
no_home["retired"] = []
no_home["hosts"] = {"peer-a": {"builds": "on", "finishes": "on"}}
set_lanes(no_home)
r = run_tend("--mirror", "--receivers")
assert r.returncode == 0 and "mirror peer-b: receives by peer-b (wharf/transcripts)" in r.stdout and "WARN" not in r.stdout, r
(CFG / "regatta" / "overlay").write_text(str(S24 / "ov") + "\n")
r = run_tend("--mirror", "--receivers")
assert "no queue home" in r.stdout, r
assert_lanes_unavailable(r)
(CFG / "regatta" / "overlay").unlink()
print("  ok   S24: no queue home: the berth rule alone, or a failed run beside an overlay")

# 9. Running as a confidential scope's own node: `this host: no berth`.
(CFG / "wharf-runs" / "host").write_text("sec-agent\n")
set_lanes(all_on)
r = run_tend("--mirror", "--receivers")
assert r.stdout.splitlines()[-1] == "this host: no berth", r
(CFG / "wharf-runs" / "host").write_text("here\n")

# 9b. A node folder, or this host's own node config, that does not read: said, failed, the rest still judged.
OTH = CFG / "wharf-runs" / "nodes" / "oth"
OTH.mkdir()
(OTH / "ssh").write_bytes(b"\xff\n")
MIRROR_TO.write_text("peer-a:wharf/transcripts\nshr-agent:wharf/transcripts\nghost:wharf/transcripts\n")
r = run_tend("--mirror", "--receivers")
lines = r.stdout.splitlines()
assert r.returncode == 1 and "cannot all be told" in lines[0], r
assert "mirror peer-a: receives by peer-a (wharf/transcripts)" in lines, lines
assert "WARN mirror shr-agent: cannot be told an open berth — not sent to" in lines, lines
assert "WARN mirror ghost: refused by berth rule — not an open berth" in lines, lines
assert lines[-1] == "this host: a berth", lines
MIRROR_TO.unlink()
r = run_tend("--mirror", "--receivers")
assert r.returncode == 1 and "cannot all be told" in r.stdout, r
shutil.rmtree(OTH)
OWN = CFG / "wharf-runs" / "node"
OWN.mkdir()
(OWN / "scope").write_bytes(b"\xff\n")
r = run_tend("--mirror", "--receivers")
assert r.returncode == 1 and "cannot all be told" in r.stdout and "this host:" not in r.stdout, r
assert "mirror peer-a: no road" in r.stdout, r
shutil.rmtree(OWN)
MIRROR_TO.write_text("peer-a:wharf/transcripts\npeer-b:wharf/transcripts\n")
print("  ok   S24: unreadable node config is said and fails the run; told berths still judged; this host's line only when known")

# 10. Torn registry and missing registry beside overlay fail closed and never print `this host: a berth`.
REG_GOOD = REG.read_text()
REG.write_text("{torn")
r = run_tend("--mirror", "--receivers")
assert r.returncode == 1 and "does not read" in r.stdout and "this host:" not in r.stdout, r
REG.unlink()
(CFG / "regatta" / "overlay").write_text(str(S24 / "ov") + "\n")
r = run_tend("--mirror", "--receivers")
assert r.returncode == 1 and "missing beside an overlay" in r.stdout and "this host:" not in r.stdout, r
(CFG / "regatta" / "overlay").unlink()
REG.write_text(REG_GOOD)

# 11. Real peer-absent check (copy of regatta + wharf without wharf-runs): without overlay berth rule alone decides; with overlay fails closed.
SOLO = S24 / "solo"
shutil.copytree(REGATTA_MOD, SOLO / "modules" / "regatta")
shutil.copytree(WHARF_MOD, SOLO / "modules" / "wharf")
(CFG / "home").write_text(str(SOLO) + "\n")
r = subprocess.run([sys.executable, str(SOLO / "modules" / "wharf" / "bin" / "tend"), "--mirror", "--receivers"],
                   capture_output=True, text=True,
                   env={k: v for k, v in os.environ.items() if k != "TEND_DISPATCH"})
assert r.returncode == 0 and "mirror peer-a: receives by peer-a (wharf/transcripts)" in r.stdout and "mirror peer-off: no road" in r.stdout, r
(CFG / "regatta" / "overlay").write_text(str(S24 / "ov") + "\n")
r = subprocess.run([sys.executable, str(SOLO / "modules" / "wharf" / "bin" / "tend"), "--mirror", "--receivers"],
                   capture_output=True, text=True,
                   env={k: v for k, v in os.environ.items() if k != "TEND_DISPATCH"})
assert r.returncode == 1 and "dispatch not found beside an overlay" in r.stdout and "receives by" not in r.stdout, r
(CFG / "regatta" / "overlay").unlink()
print("  ok   S24: torn/missing registry, this host no berth, peer-absent dispatch with and without overlay")

# S25 (R18): install.sh --schedule on a berth, from the copy above, with a clock that only records what it is handed.
RUNS = SOLO / "modules" / "wharf-runs" / "bin"
RUNS.mkdir(parents=True)
CLOCK_LOG, UNAME = S24 / "clock.log", S24 / "uname-bin"
(RUNS / "clock").write_text(f'#!/bin/sh\n{{ echo "launchctl=${{CLOCK_LAUNCHCTL:-}}"; for a in "$@"; do echo "$a"; done; }} > "{CLOCK_LOG}"\n')
(RUNS / "clock").chmod(0o755)
UNAME.mkdir()
(UNAME / "uname").write_text('#!/bin/sh\necho "$FAKE_UNAME"\n')
(UNAME / "uname").chmod(0o755)
HOST_KEY = CFG / "wharf-runs" / "host"
MIRROR_TO.unlink(missing_ok=True)


def schedule(system="Darwin"):
    CLOCK_LOG.unlink(missing_ok=True)
    env = {k: v for k, v in os.environ.items() if k != "CLOCK_LAUNCHCTL"}
    env.update(TEND_DISPATCH=str(DISP), FAKE_UNAME=system, PATH=f"{UNAME}{os.pathsep}{os.environ['PATH']}")
    r = subprocess.run(["sh", str(SOLO / "modules" / "wharf" / "install.sh"), "--schedule", "--dry-run"],
                       capture_output=True, text=True, env=env)
    return r, CLOCK_LOG.read_text().splitlines() if CLOCK_LOG.exists() else None


job = ["schedule", "transcript-mirror", "--run", f"{shlex.quote(str(SOLO / 'modules' / 'wharf' / 'bin' / 'tend'))} --mirror",
       "--trigger", "hourly", "--launchd", "--label", "dev.regatta.wharf.transcript-mirror", "--dry-run"]
# A berth with no pull list, with its lane on, off, and not read (--receivers fails, the berth line stands), with the push key too.
lane_on = json.loads(json.dumps(all_on))
lane_on["hosts"]["here"]["builds"] = "on"
for payload, lane_rc, push in ((lane_on, 0, ""), (all_on, 0, ""), ("{torn", 1, ""), (all_on, 0, "peer-a:wharf/transcripts\n")):
    set_lanes(payload, lane_rc)
    if push:
        MIRROR_TO.write_text(push)
    r, handed = schedule()
    assert r.returncode == 0 and handed == ["launchctl=", *job], (payload, push, r, handed)
MIRROR_TO.unlink()
r, handed = schedule("Linux")
assert r.returncode == 0 and handed == [f"launchctl={RUNS / 'systemd-launchctl'}", *job], (r, handed)
# No berth: refused, naming both reasons, by the pull list's state, and the clock is never called.
host_saved = HOST_KEY.read_text()
HOST_KEY.write_text("stranger\n")
for pull, push, why in ((None, None, "names no host to pull"), ("#\npeer-a\n", None, "reads no host it would pull (exit 1)"),
                        ("peer-a\n", "peer-a:wharf/transcripts\n", "transcript-mirror-to stands, so nothing is pulled here")):
    for path, text in ((MIRROR_PULL, pull), (MIRROR_TO, push)):
        path.unlink(missing_ok=True)
        if text:
            path.write_text(text)
    r, handed = schedule()
    assert r.returncode == 1 and handed is None and "does not say this host is a berth" in r.stderr, (pull, push, r)
    assert why in r.stderr and "this host: no berth" in r.stderr, (pull, push, r)
# Where the registry does not read no host is known to be a berth; a host with a pull list goes on with no berth asked.
MIRROR_TO.unlink(missing_ok=True)
MIRROR_PULL.write_text("peer-a\n")
r, handed = schedule()
assert r.returncode == 0 and handed == ["launchctl=", *job], (r, handed)
HOST_KEY.write_text(host_saved)
MIRROR_PULL.unlink()
REG.write_text("{torn")
r, handed = schedule()
assert r.returncode == 1 and handed is None and "does not read" in r.stderr, r
REG.write_text(REG_GOOD)
(CFG / "home").unlink()
print("  ok   S25: --schedule on a berth (lane on, off, unread; with the push key; off a Mac), refused on no berth with both reasons")
PY
[ "$fails" = 0 ] && echo "all ok" || { echo "$fails FAILED"; exit 1; }
