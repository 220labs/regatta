#!/usr/bin/env bash
# Landing without GitHub (github-optional S2, docs/github-optional-2026-10-24.md): the pre-push hook's
# A2 door and lib/main_push.py's judge, checkpoint's command-text twin, and `pr` on the forges `none`
# and `git` (a fast-forward of main gated on check --verify, A3); S3's quiet pieces (checkpoint's
# publish and PR, sync's fetch, ci-provider's GitHub verbs). Throwaway repos over local bare remotes; no network.   bash modules/wharf/tests/test_forge.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
D="$(cd "$(dirname "$0")" && pwd)"; M="$(cd "$D/.." && pwd)"; ROOT="$(cd "$M/../.." && pwd)"
PP="$M/templates/code/git-hooks/pre-push"; HOOK="$M/hooks/checkpoint.py"; PR="$M/libexec/pr"
CHECK="$ROOT/modules/wharf-runs/bin/check"
T=$(cd "$(mktemp -d)" && pwd -P); trap 'rm -rf "$T"' EXIT
fails=0
has() { broke has "$@" && { fails=$((fails+1)); return; }; if grep -q -- "$2" "$1"; then echo "  ok   $3"; else echo "  FAIL $3: no [$2] in"; sed 's/^/      /' "$1"; fails=$((fails+1)); fi; }
# what a dispatched or finishing run carries must not decide a case here (AGENTS.md's suite trap)
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CLAUDE_CODE_SESSION_ID GIT_PUSH_OK VSCODE_GIT_COMMAND REGATTA_HOME GIT_SSH_COMMAND GIT_SSH
for v in $(env | sed -n 's/^\(DISPATCH_[A-Za-z_]*\)=.*/\1/p'); do unset "$v"; done
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
export REGATTA_CONFIG="$T/cfg"; mkdir -p "$(cfg_own)"; echo "$ROOT" > "$(cfg_own home)"
export CLAUDE_CONFIG_DIR="$T/claude-config" CLAUDE_REPOS_JSON="$T/repos.json" CLAUDE_HOOK_NO_GITHUB=1 CLAUDE_HOOK_NO_SHEEP=1
export CHECK_LOGS="$T/logs" CHECK_SLOT_DIR="$T/slots" CHECK_SLOTS=1 CHECK_SLOT_POLL=0.2 CHECK_PASS_TTL=3600
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t GIT_CONFIG_NOSYSTEM=1
export HOME="$T/home"; mkdir -p "$HOME"   # the Mac's own git config, credentials and ssh config unread
unset GH_TOKEN GITHUB_TOKEN; mkdir -p "$T/bin"; printf '#!/bin/sh\nexit 1\n' > "$T/bin/gh"; chmod +x "$T/bin/gh"; export PATH="$T/bin:$PATH"
A=1111111111111111111111111111111111111111; Z=0000000000000000000000000000000000000000

# repo <name> <forge|-> [origin url]: main with AGENTS.md's check line (bash ok.sh) and, unless -, a
# committed workflow.json naming the forge; a bare remote at $T/<name>.git unless a url is given or none
repo() {
  local r="$T/$1"; git init -q -b main "$r"
  printf -- '- check: `bash ok.sh`\n' > "$r/AGENTS.md"; echo 'echo ok' > "$r/ok.sh"
  if [ "$2" != - ]; then mkdir -p "$r/.claude"; printf '{"forge": "%s"}\n' "$2" > "$r/.claude/workflow.json"; fi
  git -C "$r" add -A && git -C "$r" commit -qm base
  case "${3-bare}" in
    none) ;;
    bare) git init -q --bare -b main "$T/$1.git"; git -C "$r" remote add origin "$T/$1.git"; GIT_PUSH_OK=1 git -C "$r" push -q origin main ;;
    *) git -C "$r" remote add origin "$3" ;;
  esac
  cp "$PP" "$r/.git/hooks/pre-push"; chmod +x "$r/.git/hooks/pre-push"
  echo "$r"
}
tip() { git -C "$1" rev-parse "${2:-main}"; }

echo "pre-push: every case main had, with no URL (the overlay suite's form) and with the A2 repo's"
G=$(repo g git)
pp() { (cd "$G" && printf "$1" | env "${@:3}" sh "$PP" origin $2 >/dev/null 2>&1); }
CL="refs/heads/claude/x $A refs/heads/claude/x $Z"; MN="refs/heads/main $A refs/heads/main $Z"
for url in "" "$T/g.git"; do
  w=${url:+" (A2 repo's URL)"}
  pp "$CL\n" "$url";                                          check $? 0 "its own claude/* branch is allowed$w"
  pp "refs/heads/claude/x $A refs/heads/claude/x $A\n" "$url"; check $? 0 "  and force-pushing one is too$w"
  pp "$MN\n" "$url";                                          check $? 1 "main is refused$w"
  pp "refs/heads/release $A refs/heads/release $Z\n" "$url";  check $? 1 "  so is any other branch$w"
  pp "refs/tags/v1 $A refs/tags/v1 $Z\n" "$url";              check $? 1 "  so is a tag$w"
  pp "refs/heads/claude/x $Z refs/heads/claude/x $A\n" "$url"; check $? 1 "  deleting a claude/* branch is refused$w"
  pp "HEAD $A refs/heads/main $A\n" "$url";                   check $? 1 "  HEAD:main is seen for what it is$w"
  pp "refs/heads/claude/x $A refs/heads/main $A\n" "$url";    check $? 1 "  a refspec renaming onto main is caught$w"
  pp "$CL\n$MN\n" "$url";                                     check $? 1 "  --all is refused for the main line in it$w"
  pp "" "$url";                                               check $? 0 "nothing to push is not a refusal$w"
  pp "$MN\n" "$url" GIT_PUSH_OK=1;                            check $? 0 "  the owner's override moves main$w"
  pp "$MN\n" "$url" VSCODE_GIT_COMMAND=push;                  check $? 0 "  VS Code's Push button moves main$w"
  pp "$MN\n" "$url" VSCODE_GIT_COMMAND=fetch;                 check $? 1 "  another VS Code git command is not a push$w"
  pp "$MN\n" "$url" VSCODE_GIT_IPC_HANDLE=/tmp/ipc GIT_ASKPASS=/x; check $? 1 "  the integrated terminal is not the button$w"
  pp "$MN\n" "$url" VSCODE_PID=1 VSCODE_CWD=/x;               check $? 1 "  an agent shell under VS Code is not either$w"
  pp "refs/heads/main $Z refs/heads/main $A\n" "$url";        check $? 1 "  deleting main is refused$w"
done

echo "pre-push: A2's door, through a real git push"
echo 2 > "$G/f"; git -C "$G" add f; git -C "$G" commit -qm two
git -C "$G" push -q origin main 2> "$T/p1"; check $? 1 "forge git, a fast-forward, but no check pass for the tree: refused"
has "$T/p1" "no full check pass" "  and the judge says why"
check "$(tip "$T/g.git")" "$(tip "$G" main~1)" "  the remote's main did not move"
"$CHECK" "$G" --full --out "$T/c1" > /dev/null; check $? 0 "the whole line passes on main's tree"
git -C "$G" push -q origin main 2> "$T/p2"; check $? 0 "forge git, a fast-forward, the whole line passed: admitted"
check "$(tip "$T/g.git")" "$(tip "$G")" "  the remote's main is local main"
git -C "$G" push -q origin main:refs/heads/main 2>/dev/null; check $? 0 "  pushing it again (nothing to move) is no refusal"
echo 2b > "$G/f"; git -C "$G" commit -qam two-b; "$CHECK" "$G" --full --out "$T/c1b" > /dev/null; git -C "$G" tag x
git -C "$G" push -q origin main x 2>/dev/null; check $? 1 "main beside a tag: refused whole"
check "$(tip "$T/g.git")" "$(tip "$G" main~1)" "  the remote's main did not move"
git -C "$G" branch claude/y main; echo 3 > "$G/f"; git -C "$G" commit -qam three
"$CHECK" "$G" --full --out "$T/c2" > /dev/null
git -C "$G" push -q origin claude/y:main 2>/dev/null; check $? 1 "a claude/* branch onto main (not local main itself): refused"
git -C "$G" push -q origin HEAD:main 2>/dev/null; check $? 1 "HEAD:main from a checkout on main: refused (the local ref is HEAD)"
git -C "$G" push -q origin :main 2>/dev/null; check $? 1 "deleting main: refused"
# the remote moves on: local main is no fast-forward of it
git clone -q -b main "$T/g.git" "$T/g2"; echo other > "$T/g2/o"; git -C "$T/g2" add o; git -C "$T/g2" commit -qm other
GIT_PUSH_OK=1 git -C "$T/g2" push -q origin main
git -C "$G" fetch -q origin
git -C "$G" push -q origin main 2> "$T/p3"; check $? 1 "the remote's main moved: refused"
has "$T/p3" "rejected\|not a fast-forward" "  (git or the judge says why)"
printf 'refs/heads/main %s refs/heads/main %s\n' "$(tip "$G")" "$(tip "$T/g.git")" | (cd "$G" && sh "$PP" origin "$T/g.git" 2> "$T/p4"); check $? 1 "  the judge alone refuses it too: not a fast-forward"
has "$T/p4" "not a fast-forward" "  in one line"
printf 'refs/heads/main %s refs/heads/main %s\n' "$(tip "$G")" "$Z" | (cd "$G" && sh "$PP" origin "$T/g.git" 2>/dev/null); check $? 1 "a main new on the remote: the owner's, refused"

echo "pre-push: who may open the door"
gate() {  # gate <repo>: a fast-forward of main, the line passed, judged by the hook with the repo's own origin URL
  local r="$1" before; before=$(tip "$r")
  echo 'echo n' >> "$r/ok.sh"; git -C "$r" commit -qam next
  "$CHECK" "$r" --full --out "$T/c-$(basename "$r")-$RANDOM" > /dev/null || { echo "  FAIL the check line failed in $r"; fails=$((fails+1)); }
  printf 'refs/heads/main %s refs/heads/main %s\n' "$(tip "$r")" "$before" | (cd "$r" && sh "$PP" origin "${2:-$(git -C "$r" remote get-url origin)}" 2> "$T/gate.err")
}
# asbefore <label>: the door did not apply, so the hook printed what it always printed and the judge said nothing
asbefore() { if grep -q 'main push refused' "$T/gate.err" || ! grep -q 'open a pull request' "$T/gate.err"; then
  echo "  FAIL $1"; sed 's/^/      /' "$T/gate.err"; fails=$((fails+1)); else echo "  ok   $1"; fi; }
D1=$(repo d1 -); gate "$D1"; check $? 1 "no forge key: a plain git origin detected as git is refused"
asbefore "  the door does not apply: the judge is silent, the hook prints what it printed"
python3 "$M/lib/main_push.py" --text "$D1" origin 2> "$T/text.err"; check $? 3 "  the judge itself, asked by text: refused"
has "$T/text.err" "forge reads .git. (detected)" "  and says why"
R1=$(repo r1 -); printf '{"repos": {"%s": {"forge": "git"}}}\n' "$R1" > "$CLAUDE_REPOS_JSON"
check "$(cd "$ROOT/modules/regatta/hooks" && python3 -c 'import sys, common; print(*common.forge_read(sys.argv[1]))' "$R1")" "git registry" \
  "  (the registry names r1's forge: the case below is the registry's)"
gate "$R1"; check $? 1 "  forge git from the registry alone: refused (the opt-in is main's own)"
asbefore "  as before, the judge silent"
rm -f "$CLAUDE_REPOS_JSON"
B1=$(repo b1 -); git -C "$B1" checkout -q -b claude/z; mkdir -p "$B1/.claude"; echo '{"forge": "git"}' > "$B1/.claude/workflow.json"
git -C "$B1" add -A; git -C "$B1" commit -qm grant; git -C "$B1" checkout -q main
gate "$B1"; check $? 1 "  forge git on a branch only, not main: refused"
asbefore "  as before, the judge silent"
# the branch above merged into local main: local main holds the key, the remote's main does not
B2=$(repo b2 -); mkdir -p "$B2/.claude"; echo '{"forge":"git"}' > "$B2/.claude/workflow.json"   # a tree no other case passes
git -C "$B2" add -A; git -C "$B2" commit -qm grant; "$CHECK" "$B2" --full --out "$T/c-b2" > /dev/null
git -C "$B2" push -q origin main 2> "$T/gate.err"; check $? 1 "  forge git on local main by a commit the remote lacks (a branch's own, merged): refused"
has "$T/gate.err" "does not hold" "  the remote's main has no opt-in, and the judge says so"
check "$(tip "$T/b2.git")" "$(tip "$B2" main~1)" "  the remote's main did not move"
N1=$(repo n1 none none); gate "$N1" "$T/n1.git"; check $? 1 "  forge none: refused"
asbefore "  as before, the judge silent"
H1=$(repo h1 git); git -C "$H1" remote set-url origin https://github.com/o/h1.git; git -C "$H1" remote set-url --push origin "$T/h1.git"
gate "$H1" "$T/h1.git"; check $? 1 "  forge git, origin's fetch URL on github.com: refused"
asbefore "  as before on GitHub: the judge silent, no forge hint"
H2=$(repo h2 git); gate "$H2" "https://github.com/o/h2.git"; check $? 1 "  forge git, the push URL on github.com: refused"
asbefore "  as before, the judge silent"
H3=$(repo h3 git); gate "$H3" "github.com:o/h3.git"; check $? 1 "  …in scp form too"
Q1=$(repo q1 git); gate "$Q1"; check $? 0 "  forge git on main, a plain URL, the line passed: admitted (the control)"
Q2=$(repo q2 git); REGATTA_CONFIG="$T/nocfg" gate "$Q2"; check $? 1 "  no regatta checkout to find the judge in: refused"
Q3=$(repo q3 git); CHECK_PASS_TTL=0 gate "$Q3"; check $? 1 "  the pass memory off: nothing verifies, refused"
has "$T/gate.err" "no full check pass" "  the judge says why"
has "$T/gate.err" "main moves through .pr merge." "  and the hook points at pr merge, not a pull request"
# a judge that fails before it reads the forge (github-optional S4): no word about the door, the GitHub words as before
FH="$T/fakehome"; mkdir -p "$FH/modules/wharf/lib"; printf 'raise SystemExit(1)\n' > "$FH/modules/wharf/lib/main_push.py"
C1=$(repo c1 -); git -C "$C1" remote set-url origin https://github.com/o/c1.git; git -C "$C1" remote set-url --push origin "$T/c1.git"
REGATTA_HOME="$FH" gate "$C1" "$T/c1.git"; check $? 1 "  a judge that crashed (exit 1) on a GitHub repo: refused"
asbefore "  …in GitHub's words, never the door's"
check "$(python3 - "$M/lib/main_push.py" <<'EOF'
import importlib.util, io, sys
sp = importlib.util.spec_from_file_location("main_push_t", sys.argv[1]); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
def boom(*a):
    raise OSError("torn")
m.door_applies = boom
sys.stdin, err, sys.stderr = io.StringIO("refs/heads/main %s refs/heads/main %s\n" % ("a" * 40, "b" * 40)), sys.stderr, io.StringIO()
rc = m.main(["https://example.org/r.git"]); said = sys.stderr.getvalue(); sys.stderr = err
print(rc, "judge failed" in said)
EOF
)" "5 True" "  the judge's own crash before the forge is read exits 5, not the door's 3 (pre-push prints no door words)"

echo "pre-push: the door's edges, with a stub judge (prepush-door-fixes)"
# stubjudge <rc> [stdout]: a regatta home whose main_push.py reads the refs, prints <stdout> (python's repr) and
# exits <rc>; J0 is the admitting judge, which says `admit` (prepush-judge-token: an exit 0 alone admits nothing)
stubjudge() { local h="$T/stub$1${3:+-$3}"; mkdir -p "$h/modules/wharf/lib"; printf 'import sys\nsys.stdin.read()\nsys.stdout.write(%s)\nraise SystemExit(%s)\n' "${2:-''}" "$1" > "$h/modules/wharf/lib/main_push.py"; echo "$h"; }
J0=$(stubjudge 0 "'admit\\n'"); J3=$(stubjudge 3); J4=$(stubjudge 4)
NG="$T/nogrep"; mkdir -p "$NG"   # a PATH holding what the hook runs, grep left out
for t in cat head; do printf '#!/bin/sh\nexec %s "$@"\n' "$(command -v "$t")" > "$NG/$t"; chmod +x "$NG/$t"; done
# the interpreter itself, not a version manager's `#!/usr/bin/env bash` shim, which finds no bash on this PATH
printf '#!/bin/sh\nexec %s "$@"\n' "$(python3 -c 'import sys; print(sys.executable)')" > "$NG/python3"; chmod +x "$NG/python3"
# door <stdin> [env…]: the hook in G, pushing to a plain URL; its stderr in $T/gate.err (asbefore reads it)
door() { (cd "$G" && printf "$1" | env "${@:2}" /bin/sh "$PP" origin "$T/g.git" 2> "$T/gate.err" >/dev/null); }
TG="refs/tags/v1 $A refs/tags/v1 $Z"; DL="refs/heads/claude/x $Z refs/heads/claude/x $A"
door "$MN\n" REGATTA_HOME="$J0";                 check $? 0 "a judge that admits main: main alone passes (the stub's control)"
door "$MN\n$TG\n" REGATTA_HOME="$J0";            check $? 1 "  main beside a tag: the judge is not asked, refused"
door "$MN\n$TG\n" REGATTA_HOME="$J0" PATH="$NG"; check $? 1 "  …and with no grep on PATH (no outside tool decides what else is refused)"
door "$MN\n$DL\n" REGATTA_HOME="$J0" PATH="$NG"; check $? 1 "  main beside a deletion, no grep: refused"
door "$MN\n" REGATTA_HOME="$J0" PATH="$NG";      check $? 0 "  main alone, no grep: the judge still decides"
# a judge admits only in so many words: an exit 0 that said nothing is no decision (prepush-judge-token)
JE="$T/stub-empty"; mkdir -p "$JE/modules/wharf/lib"; : > "$JE/modules/wharf/lib/main_push.py"
door "$MN\n" REGATTA_HOME="$JE";                 check $? 1 "an empty judge file (python3 runs it and exits 0): refused"
asbefore "  in GitHub's words, never the door's"
JS=$(stubjudge 0 "''" silent); door "$MN\n" REGATTA_HOME="$JS"; check $? 1 "a judge exiting 0 that prints nothing: refused"
JN=$(stubjudge 1 "'admit\\n'" crash); door "$MN\n" REGATTA_HOME="$JN"; check $? 1 "a judge printing admit but exiting 1: refused"
JN3=$(stubjudge 3 "'admit\\n'" three); door "$MN\n" REGATTA_HOME="$JN3"; check $? 1 "  …or exiting 3: refused"
JX=$(stubjudge 0 "'admit\\nadmit\\n'" twice); door "$MN\n" REGATTA_HOME="$JX"; check $? 1 "a judge exiting 0 with more than the one line: refused"
JB=$(stubjudge 0 "'admit\\n\\n'" blank); door "$MN\n" REGATTA_HOME="$JB"; check $? 1 "  …including a trailing blank line: refused"
JT=$(stubjudge 0 "'admit'" truncated); door "$MN\n" REGATTA_HOME="$JT"; check $? 1 "a judge with no line terminator: refused"
JO=$(stubjudge 0 "'ok\\n'" other); door "$MN\n" REGATTA_HOME="$JO"; check $? 1 "  …or another word: refused"
check "$(cd "$Q1" && printf 'refs/heads/main %s refs/heads/main %s\n' "$(tip "$Q1")" "$(tip "$T/q1.git")" | python3 "$M/lib/main_push.py" "$T/q1.git" 2>/dev/null; echo "rc=$?")" "admit
rc=0" "the real judge, on Q1's fast-forward with its pass (a door repo's main): says admit and exits 0"
check "$(cd "$G" && printf '%s\n' "$MN" | python3 "$M/lib/main_push.py" "$T/g.git" 2>/dev/null; echo "rc=$?")" "rc=3" "  …and refusing, prints nothing on stdout"
door "$MN\n" REGATTA_HOME="$J3";                 check $? 1 "a judge exiting 3: refused"
has "$T/gate.err" "main moves through .pr merge." "  in the door's words"
door "$MN\n" REGATTA_HOME="$J4";                 check $? 1 "a judge exiting 4: refused"
asbefore "  in GitHub's words, as before"
door "$MN\n" REGATTA_HOME="$J4" door=1;          check $? 1 "  an inherited door=1: refused"
asbefore "  …still in GitHub's words, never the door's"
# the home file, read as main_push.py's door_ready reads it (.splitlines()[0].strip())
for form in crlf blanks; do
  c="$T/cfg-$form"; mkdir -p "$c"
  case $form in crlf) printf '%s\r\n' "$J0" ;; *) printf ' %s \t\nsecond line\n' "$J0" ;; esac > "$c/home"
  check "$(REGATTA_CONFIG="$c" python3 - "$M/lib/main_push.py" "$G" <<'EOF'
import importlib.util, sys
from pathlib import Path
sp = importlib.util.spec_from_file_location("main_push_t", sys.argv[1]); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
print(m.door_ready(Path(sys.argv[2])))
EOF
)" None "a home file with $form: door_ready finds the judge"
  door "$MN\n" REGATTA_CONFIG="$c"; check $? 0 "  and so does the hook (the stub admits)"
done
# $REGATTA_HOME is read as it stands by both: a folder whose name ends in a blank is the one with the judge
SP="$T/stubsp "; mkdir -p "$SP/modules/wharf/lib"; cp "$J0/modules/wharf/lib/main_push.py" "$SP/modules/wharf/lib/"
check "$(REGATTA_HOME="$SP" python3 - "$M/lib/main_push.py" "$G" <<'EOF'
import importlib.util, sys
from pathlib import Path
sp = importlib.util.spec_from_file_location("main_push_t", sys.argv[1]); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
print(m.door_ready(Path(sys.argv[2])))
EOF
)" None "a REGATTA_HOME ending in a blank: door_ready takes it as it stands"
door "$MN\n" REGATTA_HOME="$SP"; check $? 0 "  and so does the hook (never trimmed onto another folder)"
door "$MN\n" REGATTA_HOME="$J0 "; check $? 1 "  a REGATTA_HOME with a blank the folder lacks: no judge, refused (door_ready refuses it too)"

echo "check --verify (A3): the pass memory asked for one commit's tree"
V=$(repo v git)
"$CHECK" "$V" --verify > "$T/v1"; check $? 1 "no pass recorded: exit 1"
has "$T/v1" "^MISSING bash ok.sh" "  the command is MISSING"
has "$T/v1" "^NOT VERIFIED 1 of 1" "  and the last line says so"
"$CHECK" "$V" --local --out "$T/cv" > /dev/null
"$CHECK" "$V" --verify > "$T/v2"; check $? 0 "the line passed on this tree: exit 0"
has "$T/v2" "^VERIFIED 1/1 $(git -C "$V" rev-parse HEAD^{tree})" "  VERIFIED, with the tree"
git -C "$V" checkout -q -b claude/v; printf -- '- check: `bash ok.sh && bash more.sh`\n' > "$V/AGENTS.md"; echo 'echo more' > "$V/more.sh"
git -C "$V" add -A; git -C "$V" commit -qm more
"$CHECK" "$V" --verify --base main > "$T/v3"; check $? 1 "a branch that adds a suite: the new tree needs both"
has "$T/v3" "^MISSING bash more.sh" "  the branch's own command is asked for"
has "$T/v3" "^MISSING bash more.sh — only .* line has it: an attended check --full runs it" "  …said as the branch's own, which only an attended run passes (S4)"
"$CHECK" "$V" --full --out "$T/cv2" > /dev/null; "$CHECK" "$V" --verify --base main > /dev/null; check $? 0 "  passed whole: verified"
git -C "$V" checkout -q -b claude/w main; printf -- '- check: `bash more.sh`\n' > "$V/AGENTS.md"; echo 'echo more' > "$V/more.sh"
git -C "$V" add -A; git -C "$V" commit -qm drop; "$CHECK" "$V" --full --out "$T/cv3" > /dev/null
"$CHECK" "$V" --verify --base main > "$T/v4"; check $? 1 "a branch that drops main's suite from its line: main's line still asks for it"
has "$T/v4" "^MISSING bash ok.sh" "  by name"
git -C "$V" checkout -q -b claude/u main; printf -- '- check: `bash more.sh`\n' > "$V/AGENTS.md"; echo 'echo more' > "$V/more.sh"
git -C "$V" rm -q ok.sh; git -C "$V" add -A; git -C "$V" commit -qm rename; "$CHECK" "$V" --full --out "$T/cv4" > /dev/null
"$CHECK" "$V" --verify --base main > "$T/v6"; check $? 0 "a branch that drops main's suite from its line and its tree (a rename): verified (github-optional S4)"
has "$T/v6" "^DROPPED bash ok.sh — .* line and tree both dropped ok.sh" "  the dropped command said, owed no pass"
has "$T/v6" "^VERIFIED 1/1 " "  and counted out of what is owed"
git -C "$V" checkout -q claude/w
"$CHECK" "$V" --verify --commit main~0 --base main > /dev/null; check $? 0 "--commit names another commit than HEAD: its tree is asked"
echo dirty > "$V/untracked"; "$CHECK" "$V" --verify --commit main > /dev/null; check $? 0 "  the worktree's state is never read"
rm -f "$V/untracked"
CLAUDE_UNATTENDED=1 "$CHECK" "$V" --verify --commit main > /dev/null; check $? 0 "an attended pass answers an unattended verify (a pass of the tree is one)"
"$CHECK" "$V" --verify --out "$T/x" > /dev/null 2>&1; check $? 2 "--verify with --out: refused, exit 2"
"$CHECK" "$V" --commit HEAD > /dev/null 2>&1; check $? 2 "--commit without --verify: refused"
CHECK_PASS_TTL=0 "$CHECK" "$V" --verify > /dev/null 2>&1; check $? 2 "the memory off: refused, never verified"
"$CHECK" "$V" --verify --commit nosuch > /dev/null 2>&1; check $? 2 "a commit that is not there: refused"
# DROPPED's two guards (github-optional S4's review): a commit owing nothing, and a commit that does not hold the base
VD=$(repo vd git); git -C "$VD" checkout -q -b claude/p; git -C "$VD" rm -q ok.sh
printf -- '- check: run the tests by hand\n' > "$VD/AGENTS.md"; git -C "$VD" add -A; git -C "$VD" commit -qm prose
"$CHECK" "$VD" --verify --base main > "$T/v7"; check $? 1 "a commit whose line runs nothing and drops every base suite: not verified"
has "$T/v7" "^MISSING bash ok.sh" "  its line read nothing, so nothing counts as dropped: the base suite is owed"
git -C "$VD" checkout -q -b claude/old main; git -C "$VD" checkout -q main
printf -- '- check: `bash ok.sh && bash new.sh`\n' > "$VD/AGENTS.md"; echo 'echo new' > "$VD/new.sh"; git -C "$VD" add -A; git -C "$VD" commit -qm "main adds new.sh"
git -C "$VD" checkout -q claude/old; "$CHECK" "$VD" --full --out "$T/cvd" > /dev/null
"$CHECK" "$VD" --verify --base main > "$T/v8"; check $? 1 "a branch forked before main added a suite: that suite is MISSING, never DROPPED"
has "$T/v8" "^MISSING bash new.sh" "  by name"
VS=$(repo vs git); git -C "$VS" mv AGENTS.md CLAUDE.md; ln -s CLAUDE.md "$VS/AGENTS.md"; git -C "$VS" add -A; git -C "$VS" commit -qm link
"$CHECK" "$VS" --local --out "$T/cvs" > /dev/null; "$CHECK" "$VS" --verify > "$T/v5"; check $? 0 "an AGENTS.md that links to CLAUDE.md: read through the link, verified"

echo "checkpoint's command-text guard admits the same, judged by the same forge"
tool() { jq -nc --arg c "$1" --arg d "$2" '{hook_event_name:"PreToolUse",tool_name:"Bash",tool_input:{command:$c},session_id:"s-forge",cwd:$d}' \
  | python3 "$HOOK" | jq -r '.hookSpecificOutput.permissionDecision // "allow"' 2>/dev/null | grep . || echo allow; }
check "$(tool 'git push origin main' "$Q1")" allow "forge git on main: git push origin main is allowed (pre-push decides the rest)"
check "$(tool 'git push -q origin main:main' "$Q1")" allow "  main:main and -q too"
check "$(tool "git -C $Q1 push origin refs/heads/main" "$T")" allow "  git -C <repo> from elsewhere: judged by that repo"
check "$(tool 'git push origin main' "$D1")" deny "a plain origin with no forge key: denied as before"
check "$(tool 'git push origin main' "$B1")" deny "  forge git on a branch only: denied"
check "$(tool 'git push origin main' "$H1")" deny "  origin on github.com: denied"
check "$(tool 'git push --force origin main' "$Q1")" deny "  --force: denied"
check "$(tool 'git push origin main --no-verify' "$Q1")" deny "  --no-verify: denied"
check "$(tool 'git push origin HEAD:main' "$Q1")" deny "  HEAD:main: denied"
check "$(tool 'git push origin claude/x:main' "$Q1")" deny "  claude/x:main: denied"
check "$(tool 'git push origin main release' "$Q1")" deny "  main and another ref: denied"
check "$(tool 'git push' "$Q1")" deny "  a bare git push: denied"
check "$(tool "cd $Q1 && git push origin main" "$T")" deny "  cd … && git push: denied (the command must start with git)"
check "$(tool 'git push origin claude/x' "$Q1")" allow "its own claude/* branch: allowed as ever"
check "$(CLAUDE_UNATTENDED=dispatch tool 'git push origin main' "$Q1")" deny "an unattended run: denied (its road to main is pr merge, with every gate)"
check "$(REGATTA_UNATTENDED=dispatch tool 'git push origin main' "$Q1")" deny "  the core's marker too"
Q4=$(repo q4 git); rm -f "$Q4/.git/hooks/pre-push"
check "$(tool 'git push origin main' "$Q4")" deny "no pre-push with the A2 door: denied (nothing would hold the fast-forward and A3)"
check "$(tool 'git push origin main' "$B2")" deny "  the remote-tracking main lacks the opt-in local main has: denied"

echo "pr without GitHub: forge none lands locally, gated on the whole line (A3)"
L=$(repo l none none); git -C "$L" worktree add -q -b claude/t "$T/l-wt" main
echo feature > "$T/l-wt/feat"; git -C "$T/l-wt" add feat; git -C "$T/l-wt" commit -qm "Feat: one"
prr() { (cd "$1" && python3 "$PR" "${@:2}"); }
prr "$T/l-wt" status > "$T/s1"; has "$T/s1" "^none (no pull request: the forge is none" "pr status: none, and why"
prr "$T/l-wt" ready > "$T/s2" 2>&1; check $? 0 "pr ready: nothing to ready, exit 0"
has "$T/s2" "pr merge. lands claude/t on main here" "  and says pr merge lands it"
prr "$T/l-wt" merge > "$T/m1" 2>&1; check $? 1 "pr merge with no pass for the tree: refused"
has "$T/m1" "NOT merged — no pass of the whole check line" "  NOT merged, and why"
check "$(tip "$L")" "$(tip "$L" claude/t~1)" "  main did not move"
echo wip > "$T/l-wt/wip"; prr "$T/l-wt" merge > "$T/m2" 2>&1; check $? 1 "uncommitted changes: refused"
rm "$T/l-wt/wip"
"$CHECK" "$T/l-wt" --full --out "$T/cl" > /dev/null
prr "$T/l-wt" merge > "$T/m3" 2>&1; check $? 0 "the whole line passed on the tip: merged"
check "$(tip "$L")" "$(tip "$L" claude/t)" "  main is the branch's tip, a fast-forward in the primary checkout"
has "$T/m3" "no remote (forge none): nothing pushed" "  nothing pushed"
has "$T/m3" "^rollback: cd $L && git revert --no-edit" "  a rollback line"
git -C "$T/l-wt" checkout -q -b claude/u main~1; echo x > "$T/l-wt/x"; git -C "$T/l-wt" add x; git -C "$T/l-wt" commit -qm x
"$CHECK" "$T/l-wt" --full --out "$T/cl2" > /dev/null
prr "$T/l-wt" merge > "$T/m4" 2>&1; check $? 1 "a branch that does not hold main: refused"
has "$T/m4" "does not hold main: .git rebase main." "  with the rebase to run"
prr "$T/l-wt" carried --launched-via 3 > /dev/null 2>&1; check $? 1 "pr carried --launched-via: needs a pull request, refused"
prr "$L" stuck > "$T/st" 2>&1; check $? 1 "pr stuck off GitHub: nothing done"
has "$T/st" "origin is not on GitHub" "  in the words helm's lander tick reads as a quiet skip"

echo "pr without GitHub: forge git lands and pushes main through the pre-push door"
P=$(repo p git); git -C "$P" worktree add -q -b claude/t "$T/p-wt" main
echo feature > "$T/p-wt/feat"; git -C "$T/p-wt" add feat; git -C "$T/p-wt" commit -qm "Feat: one"
"$CHECK" "$T/p-wt" --full --out "$T/cp" > /dev/null
prr "$T/p-wt" merge > "$T/m5" 2>&1; check $? 0 "merged"
check "$(tip "$P"):$(tip "$T/p.git")" "$(tip "$P" claude/t):$(tip "$P" claude/t)" "  main moved, locally and on the remote"
has "$T/m5" "^pushed main to origin" "  and says it pushed"
has "$T/m5" "GIT_PUSH_OK=1 git push origin main$" "  the rollback line ends with the owner's push"
# the remote moved after the branch was checked: the tip no longer holds origin/main
git clone -q -b main "$T/p.git" "$T/p-clone"; echo o > "$T/p-clone/o"; git -C "$T/p-clone" add o; git -C "$T/p-clone" commit -qm o; GIT_PUSH_OK=1 git -C "$T/p-clone" push -q origin main
git -C "$T/p-wt" checkout -q -b claude/v main; echo v > "$T/p-wt/v"; git -C "$T/p-wt" add v; git -C "$T/p-wt" commit -qm v
"$CHECK" "$T/p-wt" --full --out "$T/cp2" > /dev/null
prr "$T/p-wt" merge > "$T/m6" 2>&1; check $? 1 "the remote's main moved on: refused before anything merges"
has "$T/m6" "does not hold origin/main" "  rebase onto it first"
check "$(tip "$P")" "$(tip "$P" claude/t)" "  local main did not move"
PS=$(repo ps git); printf '#!/bin/sh\nexit 1\n' > "$PS/.git/hooks/pre-push"   # a hook from before the door
git -C "$PS" worktree add -q -b claude/t "$T/ps-wt" main; echo s > "$T/ps-wt/s"; git -C "$T/ps-wt" add s; git -C "$T/ps-wt" commit -qm s
"$CHECK" "$T/ps-wt" --full --out "$T/cps" > /dev/null
prr "$T/ps-wt" merge > "$T/m8" 2>&1; check $? 1 "an opted-in repo whose pre-push lacks the door: refused before anything merges"
has "$T/m8" "does not carry the A2 door" "  and why"
check "$(tip "$PS"):$(tip "$T/ps.git")" "$(tip "$PS" claude/t~1):$(tip "$PS" claude/t~1)" "  neither main moved"
# a plain origin with no forge key reads git by detection: A2 never opens, so pr merges nothing
PD=$(repo pd -); git -C "$PD" worktree add -q -b claude/t "$T/pd-wt" main
echo f > "$T/pd-wt/f2"; git -C "$T/pd-wt" add f2; git -C "$T/pd-wt" commit -qm f
"$CHECK" "$T/pd-wt" --full --out "$T/cp3" > /dev/null
for hook in kept removed; do
  [ "$hook" = kept ] || rm -f "$PD/.git/hooks/pre-push"
  prr "$T/pd-wt" merge > "$T/m7" 2>&1; check $? 1 "forge git by detection, pre-push $hook: refused before anything merges"
  has "$T/m7" "main could not be pushed: the forge reads .git. (detected)" "  and why"
  check "$(tip "$PD"):$(tip "$T/pd.git")" "$(tip "$PD" claude/t~1):$(tip "$PD" claude/t~1)" "  neither main moved"
done

echo "pr on GitHub: the forge reads github, and the old path runs (no token here: it stops there)"
GH=$(repo gh git https://github.com/o/gh.git); git -C "$GH" worktree add -q -b claude/t "$T/gh-wt" main
prr "$T/gh-wt" status > "$T/g1" 2>&1; has "$T/g1" "no GitHub token" "forge git beside a github.com origin is github: pr asks GitHub, as before"

echo "the quiet pieces (S3): checkpoint's push and PR, sync's fetch, ci-provider's GitHub verbs"
# quiet.py <hooks dir> <repo> <what>: checkpoint's publish() or sync's sync() in-process, GitHub's calls
# recorded rather than made (a file of its own: the bash 3.2 heredoc trap in AGENTS.md)
cat > "$T/quiet.py" <<'PY'
import json, os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
os.environ.pop("CLAUDE_HOOK_NO_GITHUB", None)   # the forge alone must keep GitHub out
repo, what = sys.argv[2], sys.argv[3]
os.chdir(repo)
calls = []
if what == "publish":
    import checkpoint as cp
    cp.ROOT = repo
    cp.common.token = lambda *a, **k: calls.append("token") or "t"
    cp.common.find_pr = lambda *a, **k: calls.append("find_pr")
    cp.common.open_pr = lambda *a, **k: calls.append("open_pr")
    st = Path(repo) / ".git" / "claude"; st.mkdir(parents=True, exist_ok=True)
    note = cp.publish(st, cp.git("symbolic-ref", "--short", "HEAD").stdout.strip(), "s-forge", force=True)
    print(json.dumps({"note": note, "calls": calls, "forge": cp.forge_here()}))
else:
    import sync
    print(json.dumps({"notes": sync.sync(Path(repo)), "forge": sync.forge_of(Path(repo))}))
PY
quiet() { python3 "$T/quiet.py" "$M/hooks" "$@" 2>&1; }
jf() { python3 -c 'import json,sys; d=json.loads(sys.stdin.read()); print(eval(sys.argv[1], {}, d))' "$1"; }
# the URL is a bare remote's, so a push would land: the forge is what stops it
git init -q --bare -b main "$T/qn-remote.git"
QN=$(repo qn none "$T/qn-remote.git"); GIT_PUSH_OK=1 git -C "$QN" push -q origin main
git -C "$QN" checkout -q -b claude/q; echo q > "$QN/q"; git -C "$QN" add q; git -C "$QN" commit -qm q
out=$(quiet "$QN" publish); check "$(echo "$out" | jf 'forge, note, calls')" "('none', None, [])" "forge none beside an origin: no push, no note, no GitHub call"
check "$(git -C "$T/qn-remote.git" for-each-ref --format=x refs/heads/claude | wc -l | tr -d ' ')" "0" "  the remote holds no claude/* branch"
QG=$(repo qg git); git -C "$QG" checkout -q -b claude/q; echo q > "$QG/q"; git -C "$QG" add q; git -C "$QG" commit -qm q
out=$(quiet "$QG" publish); check "$(echo "$out" | jf 'forge, calls')" "('git', [])" "forge git: no pull request looked for or opened"
check "$(echo "$out" | jf 'note')" "↑ claude/q is on origin" "  the branch went up, one line, no PR in it"
check "$(git -C "$T/qg.git" rev-parse -q --verify claude/q)" "$(tip "$QG" claude/q)" "  the remote holds the branch"
git init -q --bare -b main "$T/qh.git"
# fetched from github.com, pushed to a bare remote: the forge reads github, and the push lands offline
QH=$(repo qh git https://github.com/o/qh.git); git -C "$QH" config remote.origin.pushurl "$T/qh.git"
git -C "$QH" checkout -q -b claude/q
# main's publish may ask the token more than once (its landed and ready reads); what counts is the PR's two calls
out=$(quiet "$QH" publish); check "$(echo "$out" | jf 'forge, "token" in calls, [c for c in calls if c != "token"]')" "('github', True, ['find_pr', 'open_pr'])" \
  "a github.com origin: the WIP pull request asked for, as before"
# sync: a commit on the remote the primary has not fetched; none never fetches it, git does
for n in qn qg; do
  src="$T/qg.git"; [ $n = qn ] && src="$T/qn-remote.git"
  git clone -q -b main "$src" "$T/$n-clone"
  echo r > "$T/$n-clone/r"; git -C "$T/$n-clone" add r; git -C "$T/$n-clone" commit -qm r
  GIT_PUSH_OK=1 git -C "$T/$n-clone" push -q origin main
  git -C "$T/$n" checkout -q main; rm -f "$T/$n/.git/claude/synced"
done
out=$(quiet "$QN" sync); check "$(echo "$out" | jf 'forge, notes')" "('none', [[], []])" "sync on forge none: nothing said"
check "$(tip "$QN" origin/main)" "$(tip "$QN")" "  and nothing fetched: origin/main is where it was"
out=$(quiet "$QG" sync); check "$(echo "$out" | jf 'forge')" "git" "sync on forge git:"
check "$(tip "$QG" origin/main)" "$(tip "$T/qg-clone")" "  fetched, as before"
check "$(tip "$QG")" "$(tip "$T/qg-clone")" "  and main fast-forwarded"
CP="$M/bin/ci-provider"
"$CP" "$QG" --protect > "$T/ci1" 2>&1; check $? 2 "ci-provider --protect on forge git: refused"
has "$T/ci1" "^ci-provider: --protect needs GitHub — this repo's forge is .git." "  in one line"
"$CP" "$QN" --runner status > "$T/ci2" 2>&1; check $? 2 "ci-provider --runner on forge none: refused"
has "$T/ci2" "^ci-provider: --runner needs GitHub" "  in one line"

echo
[ "$fails" -eq 0 ] && echo "all passed" || { echo "$fails failed"; exit 1; }
