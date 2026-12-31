#!/usr/bin/env bash
# carried.py --pull (hooks/carried.py): its stash folder beside the carries record, and the untracked files a
# ref holds byte for byte (carried-stash-collision, 2026-11-16: a primary whose `claude/carried` was the carries
# record died "Not a directory" with nothing settled, and five untracked memory notes identical to origin/main
# kept `merge --ff-only` refusing), and sync.py moving a stash folder of the old name aside once, so the record
# writes again (carried-old-folder, 2026-11-24). The answer-carrying cases (line for line, recorded, sync.py's whole mode) are
# in the overlay's hooks/test_hooks.sh. Scratch paths only; a bare origin per case, no network.
#   bash modules/wharf/tests/test_carried.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
M="$(cd "$(dirname "$0")/.." && pwd)"
C="$M/hooks/carried.py"
T=$(cd "$(mktemp -d)" && pwd -P); trap 'rm -rf "$T"' EXIT
fails=0
# The suite's own git identity: check.yml's global one may be gone, and an ubuntu runner's hostname has no dot.
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$T/gitconfig"
export GIT_CONFIG_GLOBAL="$T/gitconfig" GIT_CONFIG_NOSYSTEM=1

# fixture <name>: $T/<name> the primary (docs/d.md committed and pushed), $T/<name>-w a clone that moves origin
fixture() {
  local p="$T/$1"
  git init -q -b main "$p" && mkdir -p "$p/docs" && printf 'D1 q\n> Answer: yes\n' > "$p/docs/d.md"
  git -C "$p" add -A && git -C "$p" commit -qm doc
  git init -q --bare "$T/$1-origin.git" && git -C "$p" remote add origin "$T/$1-origin.git" && git -C "$p" push -q -u origin main
  git clone -q "$T/$1-origin.git" "$T/$1-w"
}
on_origin() { git -C "$T/$1" rev-parse main; }  # the primary's main …
origin_main() { git -C "$T/$1-origin.git" rev-parse main; }  # … and origin's
pull() { python3 "$C" "$T/$1" --pull > "$T/$1.out" 2> "$T/$1.err"; }

echo "the carries record is a file at claude/carried: a carried answer still settles, under carried-stash"
fixture a; P="$T/a"
mkdir -p "$P/.git/claude" && printf 'claude/gone checkout %s claude/src\n' "$(git -C "$P" rev-parse HEAD)" > "$P/.git/claude/carried"
cp "$P/.git/claude/carried" "$T/a-record"
printf 'D1 q\n> Answer: yes, later\n' > "$P/docs/d.md"                     # the owner, on the primary
printf 'D1 q\n> Answer: yes, later\n> **Done.** ok\n' > "$T/a-w/docs/d.md"   # the branch that landed it
git -C "$T/a-w" commit -qam "answers + replies" && git -C "$T/a-w" push -q origin main
pull a
check "$(cat "$T/a.err")" "" "  no error (was: [Errno 20] Not a directory)"
check "$(on_origin a)" "$(origin_main a)" "  the primary fast-forwards"
check "$(git -C "$P" status --porcelain | wc -l | tr -d ' ')" 0 "  and ends clean"
cmp -s "$P/.git/claude/carried" "$T/a-record"; check $? 0 "  the carries record is untouched, still a file"
check "$(cat "$P"/.git/claude/carried-stash/*/docs/d.md)" "$(printf 'D1 q\n> Answer: yes, later')" "  the discarded copy is kept under carried-stash/<stamp>/"
grep -q "a copy is kept under .git/claude/carried-stash/)" "$T/a.out"; check $? 0 "  and the line names that place"

echo "an untracked file the ref holds byte for byte: stashed, removed, fast-forwarded"
fixture b; P="$T/b"
mkdir -p "$T/b-w/memory/new" && printf 'note one\n' > "$T/b-w/memory/n1.md" && printf 'note two\n' > "$T/b-w/memory/new/n2.md"
printf '#!/bin/sh\necho hi\n' > "$T/b-w/run.sh" && chmod +x "$T/b-w/run.sh"
git -C "$T/b-w" add -A && git -C "$T/b-w" commit -qm notes && git -C "$T/b-w" push -q origin main
mkdir -p "$P/memory/new" && cp "$T/b-w/memory/n1.md" "$P/memory/n1.md" && cp "$T/b-w/memory/new/n2.md" "$P/memory/new/n2.md"
cp "$T/b-w/run.sh" "$P/run.sh" && chmod -x "$P/run.sh"   # a copy that lost its x bit: the bytes are what is compared
pull b
check "$(cat "$T/b.err")" "" "  no error"
check "$(on_origin b)" "$(origin_main b)" "  the primary fast-forwards"
check "$(git -C "$P" status --porcelain | wc -l | tr -d ' ')" 0 "  and ends clean"
check "$(cat "$P/memory/n1.md")|$(cat "$P/memory/new/n2.md")" "note one|note two" "  the notes are on disk again, now tracked"
check "$(cat "$P"/.git/claude/carried-stash/*/memory/new/n2.md)" "note two" "  a copy of a file in a new untracked folder is kept"
grep -q "memory/n1.md" "$T/b.out" && grep -q "memory/new/n2.md" "$T/b.out"; check $? 0 "  and both are named"
[ -x "$P/run.sh" ]; check $? 0 "  the copy without its x bit was settled too, and the fast-forward wrote the ref's x bit"

echo "an untracked file that differs: kept, and the primary is not pulled"
fixture c; P="$T/c"; before=$(on_origin c)
mkdir -p "$T/c-w/memory" && printf 'theirs\n' > "$T/c-w/memory/n3.md"
git -C "$T/c-w" add -A && git -C "$T/c-w" commit -qm n3 && git -C "$T/c-w" push -q origin main
mkdir -p "$P/memory" && printf 'ours\n' > "$P/memory/n3.md"
pull c
check "$(on_origin c)" "$before" "  HEAD stays where it was"
check "$(cat "$P/memory/n3.md")" "ours" "  the file keeps its bytes"
grep -q "did not fast-forward" "$T/c.err"; check $? 0 "  and the refusal is said"
check "$(ls "$P/.git/claude/carried-stash" 2>/dev/null | wc -l | tr -d ' ')" 0 "  nothing stashed"

echo "an identical untracked file beside a differing one: nothing removed while the other still blocks"
fixture d; P="$T/d"; before=$(on_origin d)
mkdir -p "$T/d-w/memory" && printf 'same\n' > "$T/d-w/memory/same.md" && printf 'theirs\n' > "$T/d-w/memory/diff.md"
git -C "$T/d-w" add -A && git -C "$T/d-w" commit -qm two && git -C "$T/d-w" push -q origin main
mkdir -p "$P/memory" && printf 'same\n' > "$P/memory/same.md" && printf 'ours\n' > "$P/memory/diff.md"
chmod 600 "$P/memory/same.md"
pull d
check "$(on_origin d)" "$before" "  HEAD stays where it was"
check "$(cat "$P/memory/same.md")|$(cat "$P/memory/diff.md")" "same|ours" "  both files are on disk as they were"
mode=$(stat -c %a "$P/memory/same.md" 2>/dev/null || stat -f %Lp "$P/memory/same.md")
check "$mode" 600 "  the identical file keeps its mode"
check "$(cat "$T/d.out")|$(ls "$P/.git/claude/carried-stash" 2>/dev/null | wc -l | tr -d ' ')" "|0" "  nothing said discarded, nothing stashed"
grep -q "put back" "$T/d.err"; check $? 1 "  nothing to put back"

echo "a carried answer beside a differing untracked file: the answer stays in the open doc"
fixture l; P="$T/l"; before=$(on_origin l)
printf 'D1 q\n> Answer: later\n' > "$P/docs/d.md"
printf 'D1 q\n> Answer: later\n> **Done.** ok\n' > "$T/l-w/docs/d.md" && mkdir -p "$T/l-w/memory" && printf 'theirs\n' > "$T/l-w/memory/x.md"
git -C "$T/l-w" add -A && git -C "$T/l-w" commit -qm both && git -C "$T/l-w" push -q origin main
mkdir -p "$P/memory" && printf 'ours\n' > "$P/memory/x.md"
pull l
check "$(on_origin l)|$(cat "$P/docs/d.md")" "$before|$(printf 'D1 q\n> Answer: later')" "  HEAD unmoved, the owner's answer still on disk"

echo "a carried answer beside a staged rename whose source the ref changes: the answer stays"
fixture r; P="$T/r"; before=$(on_origin r)
printf 'a\n' > "$P/a.txt" && git -C "$P" add a.txt && git -C "$P" commit -qm a && git -C "$P" push -q origin main && git -C "$T/r-w" pull -q
before=$(on_origin r)
printf 'a2\n' > "$T/r-w/a.txt" && printf 'D1 q\n> Answer: later\n> **Done.** ok\n' > "$T/r-w/docs/d.md"
git -C "$T/r-w" commit -qam both && git -C "$T/r-w" push -q origin main
git -C "$P" mv a.txt b.txt && printf 'D1 q\n> Answer: later\n' > "$P/docs/d.md"
pull r
check "$(on_origin r)|$(cat "$P/docs/d.md")" "$before|$(printf 'D1 q\n> Answer: later')" "  HEAD unmoved, the owner's answer still on disk"

echo "a carried answer beside an untracked file where the ref adds a folder of that name: the answer stays"
fixture s; P="$T/s"; before=$(on_origin s)
mkdir -p "$T/s-w/notes" && printf 'x\n' > "$T/s-w/notes/x.md" && printf 'D1 q\n> Answer: later\n> **Done.** ok\n' > "$T/s-w/docs/d.md"
git -C "$T/s-w" add -A && git -C "$T/s-w" commit -qm both && git -C "$T/s-w" push -q origin main
printf 'mine\n' > "$P/notes" && printf 'D1 q\n> Answer: later\n' > "$P/docs/d.md"
pull s
check "$(on_origin s)|$(cat "$P/docs/d.md")|$(cat "$P/notes")" "$before|$(printf 'D1 q\n> Answer: later')|mine" "  HEAD unmoved, the answer and the file on disk"

echo "an untracked file with its x bit where the ref's blob has none: kept"
fixture m; P="$T/m"; before=$(on_origin m)
printf '#!/bin/sh\n' > "$T/m-w/tool" && git -C "$T/m-w" add -A && git -C "$T/m-w" commit -qm tool && git -C "$T/m-w" push -q origin main
printf '#!/bin/sh\n' > "$P/tool" && chmod 755 "$P/tool"
pull m
[ -x "$P/tool" ]; check "$?|$(on_origin m)" "0|$before" "  not removed (its x bit kept), not pulled"

echo "an untracked regular file where the ref holds a link with those bytes: kept"
fixture e; P="$T/e"; before=$(on_origin e)
ln -s target "$T/e-w/lnk" && git -C "$T/e-w" add -A && git -C "$T/e-w" commit -qm link && git -C "$T/e-w" push -q origin main
printf 'target' > "$P/lnk"
pull e
check "$(on_origin e)|$(cat "$P/lnk")" "$before|target" "  not removed, not pulled"

echo "an untracked file HEAD tracks (deleted from the index): left alone"
fixture f; P="$T/f"; before=$(on_origin f)
printf 'x\n' >> "$T/f-w/docs/d.md" && git -C "$T/f-w" commit -qam more && git -C "$T/f-w" push -q origin main
git -C "$P" rm -q --cached docs/d.md
python3 - "$C" "$P" > "$T/f.py.out" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("carried", sys.argv[1]); c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
import subprocess; subprocess.run(["git", "-C", sys.argv[2], "fetch", "-q", "origin"])
print(c._settle(sys.argv[2], "origin/main", untracked_too=True))
PY
check "$(cat "$T/f.py.out")|$(test -f "$P/docs/d.md" && echo kept)" "[]|kept" "  not settled, the file kept"

echo "an untracked file whose name holds a glob character: HEAD's lack of it is read, not guessed"
fixture i; P="$T/i"
mkdir -p "$T/i-w/memory" && printf 'q\n' > "$T/i-w/memory/why?.md" && printf 'b\n' > "$T/i-w/memory/a [draft].md"
git -C "$T/i-w" add -A && git -C "$T/i-w" commit -qm odd && git -C "$T/i-w" push -q origin main
mkdir -p "$P/memory" && printf 'q\n' > "$P/memory/why?.md" && printf 'b\n' > "$P/memory/a [draft].md"
pull i
check "$(on_origin i)|$(git -C "$P" status --porcelain | wc -l | tr -d ' ')" "$(origin_main i)|0" "  both settled, fast-forwarded, clean"

echo "a sparse checkout: untracked files are left to git, as before"
fixture j; P="$T/j"
mkdir -p "$T/j-w/memory" && printf 'n\n' > "$T/j-w/memory/n.md"
git -C "$T/j-w" add -A && git -C "$T/j-w" commit -qm n && git -C "$T/j-w" push -q origin main
git -C "$P" sparse-checkout set --cone docs 2>/dev/null
mkdir -p "$P/memory" && printf 'n\n' > "$P/memory/n.md"
pull j
check "$(cat "$P/memory/n.md" 2>/dev/null)|$(ls "$P/.git/claude/carried-stash" 2>/dev/null | wc -l | tr -d ' ')" "n|0" "  the file outside the cone is still on disk, nothing stashed"

echo "a raise after an untracked file went (the merge call raises): the file is put back, the raise said"
fixture k; P="$T/k"; before=$(on_origin k)
mkdir -p "$T/k-w/memory" && printf 'same\n' > "$T/k-w/memory/same.md"
git -C "$T/k-w" add -A && git -C "$T/k-w" commit -qm one && git -C "$T/k-w" push -q origin main
mkdir -p "$P/memory" && printf 'same\n' > "$P/memory/same.md"
cat > "$T/k.py" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("carried", sys.argv[1]); c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
real = c.git
def git(repo, *args):
    if args[:1] == ("merge",):
        raise RuntimeError("merge died")
    return real(repo, *args)
c.git = git
try:
    c.pull(sys.argv[2])
except RuntimeError as e:
    print(f"raised: {e}", file=sys.stderr)
PY
python3 "$T/k.py" "$C" "$P" > "$T/k.out" 2> "$T/k.err"
check "$(on_origin k)|$(cat "$P/memory/same.md" 2>/dev/null)" "$before|same" "  HEAD unmoved, the identical file on disk again"
grep -q "put back the untracked memory/same.md" "$T/k.err" && grep -q "raised: merge died" "$T/k.err"; check $? 0 "  the put-back and the raise are said"

echo "a settle that raises still fast-forwards"
fixture n; P="$T/n"
printf 'x\n' >> "$T/n-w/docs/d.md" && git -C "$T/n-w" commit -qam more && git -C "$T/n-w" push -q origin main
cat > "$T/n.py" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("carried", sys.argv[1]); c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
def boom(*a, **k):
    raise OSError("status timed out")
c._settle = boom
c.pull(sys.argv[2])
PY
python3 "$T/n.py" "$C" "$P" > "$T/n.out" 2> "$T/n.err"
check "$(on_origin n)" "$(origin_main n)" "  the primary fast-forwards"
grep -q "carried: status timed out" "$T/n.err"; check $? 0 "  and the fault is said"

echo "a SIGTERM during the merge: git finishes, then the run exits 143"
fixture o; P="$T/o"
mkdir -p "$T/o-w/memory" && printf 'same\n' > "$T/o-w/memory/same.md"
git -C "$T/o-w" add -A && git -C "$T/o-w" commit -qm one && git -C "$T/o-w" push -q origin main
mkdir -p "$P/memory" && printf 'same\n' > "$P/memory/same.md"
cat > "$T/o.py" <<'PY'
import importlib.util, os, signal, sys
spec = importlib.util.spec_from_file_location("carried", sys.argv[1]); c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
real = c.git
def git(repo, *args):
    if args[:1] == ("merge",):
        os.kill(os.getpid(), signal.SIGTERM)
    return real(repo, *args)
c.git = git
c.pull(sys.argv[2])
PY
python3 "$T/o.py" "$C" "$P" > "$T/o.out" 2> "$T/o.err"; rc=$?
check "$rc|$(cat "$P/memory/same.md" 2>/dev/null)|$(on_origin o)" "143|same|$(origin_main o)" "  exit 143, the merge done, the file on disk"

echo "a SIGTERM during the fetch: nothing settled, the answer stays, exit 143"
fixture u; P="$T/u"; before=$(on_origin u)
printf 'D1 q\n> Answer: later\n' > "$P/docs/d.md"
printf 'D1 q\n> Answer: later\n> **Done.** ok\n' > "$T/u-w/docs/d.md" && git -C "$T/u-w" commit -qam r && git -C "$T/u-w" push -q origin main
cat > "$T/u.py" <<'PY'
import importlib.util, os, signal, sys
spec = importlib.util.spec_from_file_location("carried", sys.argv[1]); c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
real = c.git
def git(repo, *args):
    r = real(repo, *args)
    if args[:1] == ("fetch",):
        os.kill(os.getpid(), signal.SIGTERM)
    return r
c.git = git
c.pull(sys.argv[2])
PY
python3 "$T/u.py" "$C" "$P" > "$T/u.out" 2> "$T/u.err"; rc=$?
check "$rc|$(on_origin u)|$(cat "$P/docs/d.md")" "143|$before|$(printf 'D1 q\n> Answer: later')" "  exit 143, HEAD unmoved, the owner's answer on disk"

echo "on a case-insensitive repo, an untracked README.MD where the ref adds readme.md blocks: the answer stays"
fixture v; P="$T/v"; before=$(on_origin v)
git -C "$P" config core.ignorecase true
printf 'r\n' > "$T/v-w/readme.md" && printf 'D1 q\n> Answer: later\n> **Done.** ok\n' > "$T/v-w/docs/d.md"
git -C "$T/v-w" add -A && git -C "$T/v-w" commit -qm both && git -C "$T/v-w" push -q origin main
printf 'mine\n' > "$P/README.MD" && printf 'D1 q\n> Answer: later\n' > "$P/docs/d.md"
pull v
check "$(on_origin v)|$(cat "$P/docs/d.md")" "$before|$(printf 'D1 q\n> Answer: later')" "  HEAD unmoved, the owner's answer on disk"

echo "the plain <repo> <ref> form and sync.py's whole mode leave an identical untracked file alone"
fixture g; P="$T/g"
mkdir -p "$T/g-w/memory" && printf 'same\n' > "$T/g-w/memory/same.md"
git -C "$T/g-w" add -A && git -C "$T/g-w" commit -qm same && git -C "$T/g-w" push -q origin main
git -C "$P" fetch -q origin && mkdir -p "$P/memory" && printf 'same\n' > "$P/memory/same.md"
python3 "$C" "$P" origin/main > "$T/g.out" 2>&1
check "$(cat "$T/g.out")|$(cat "$P/memory/same.md")" "|same" "  <repo> <ref>: silent, the file kept"
python3 - "$C" "$P" > "$T/g.py.out" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("carried", sys.argv[1]); c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
print(c.settle(sys.argv[2], "origin/main", whole=True))
PY
check "$(cat "$T/g.py.out")|$(cat "$P/memory/same.md")" "[]|same" "  whole=True (sync.py): nothing settled, the file kept"

echo "a stash folder written under the old name (claude/carried/<stamp>/) stays readable where it is"
fixture h; P="$T/h"
mkdir -p "$P/.git/claude/carried/20261001-000000/docs" && printf 'old copy\n' > "$P/.git/claude/carried/20261001-000000/docs/d.md"
printf 'D1 q\n> Answer: no\n' > "$P/docs/d.md"
printf 'D1 q\n> Answer: no\n> **Done.** fine\n' > "$T/h-w/docs/d.md"
git -C "$T/h-w" commit -qam replies && git -C "$T/h-w" push -q origin main
pull h
check "$(on_origin h)" "$(origin_main h)" "  the primary fast-forwards"
check "$(cat "$P/.git/claude/carried/20261001-000000/docs/d.md")" "old copy" "  the old copy is where it was"
check "$(cat "$P"/.git/claude/carried-stash/*/docs/d.md)" "$(printf 'D1 q\n> Answer: no')" "  the new one under carried-stash"

echo "sync.py over a primary whose claude/carried is the old stash folder: moved aside once, then the merged worktree goes"
# (TODO.md carried-old-folder's fix, 2026-11-24) keep_carries wrote the record into that name and got
# "Is a directory", so every merged worktree was kept for good.
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import branches, carried
print(branches.CARRIED_STASH == carried.STASH_NAME)' "$M/hooks")" "True" "  branches.CARRIED_STASH is carried.py's STASH_NAME"
fixture sy; P="$T/sy"; X=claude/h/2026-11-01-x
git -C "$P" worktree add -q "$T/sy-x" -b $X main
printf 'x\n' > "$T/sy-x/x.md" && git -C "$T/sy-x" add -A && git -C "$T/sy-x" commit -qm x
git -C "$T/sy-x" push -q -u origin $X
git -C "$T/sy-w" fetch -q origin && git -C "$T/sy-w" merge -q --ff-only origin/$X
git -C "$T/sy-w" push -q origin main
git -C "$T/sy-w" push -q origin --delete $X
WGD=$(git -C "$T/sy-x" rev-parse --path-format=absolute --git-dir)
mkdir -p "$WGD/claude" && printf 'checkout %s claude/h/2026-10-30-src\n' "$(git -C "$P" rev-parse main)" > "$WGD/claude/carries"
mkdir -p "$P/.git/claude/carried/20261101-000000/docs" && printf 'old copy\n' > "$P/.git/claude/carried/20261101-000000/docs/d.md"
cat > "$T/sync_run.py" <<'PY'
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import sync
u, m = sync.sync(Path(sys.argv[2]), None)
print(json.dumps(u))
PY
syncrun() {  # one sync.py pass, as the session start runs it; its rate-limit marker removed first
  rm -f "$P/.git/claude/synced"
  HOME="$T/sy-home" CLAUDE_CONFIG_DIR="$T/sy-home/.claude" CLAUDE_HOOK_NO_GITHUB=1 CLAUDE_HOOK_NO_SHEEP=1 \
    python3 "$T/sync_run.py" "$M/hooks" "$P" > "$T/$1.out" 2> "$T/$1.err"
}
mkdir -p "$T/sy-home/.claude/sessions"
syncrun s1
check "$(test -d "$P/.git/claude/carried" && echo dir || { test -f "$P/.git/claude/carried" && echo file; })" "file" "  claude/carried is the carries record again, a file"
check "$(cat "$P"/.git/claude/carried-stash/legacy-*/20261101-000000/docs/d.md)" "old copy" "  the old folder moved whole to carried-stash/legacy-<stamp>/, its copy kept"
check "$(cut -d' ' -f1,2 "$P/.git/claude/carried" 2>/dev/null)" "$X checkout" "  the worktree's carries line is in the record"
check "$(if test -d "$T/sy-x"; then echo 0; else echo 1; fi)" 1 "  and the merged worktree is reaped"
grep -q "moved the old stash folder .git/claude/carried to .git/claude/carried-stash/legacy-" "$T/s1.out"; check $? 0 "  the pass says so"
cp "$P/.git/claude/carried" "$T/sy-record" 2>/dev/null; ls "$P/.git/claude/carried-stash" > "$T/sy-stash"
syncrun s2
ls "$P/.git/claude/carried-stash" | cmp -s - "$T/sy-stash"; check $? 0 "a second pass moves nothing: the stash folder is as it was"
cmp -s "$P/.git/claude/carried" "$T/sy-record"; check $? 0 "  the record untouched"
grep -q "old stash folder" "$T/s2.out"; check $? 1 "  and nothing said about it"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import branches
print(branches.free_carried(sys.argv[2]))' "$M/hooks" "$P" 2>&1)" "None" "  free_carried on a file there: None"
mkdir -p "$T/lnk/claude" "$T/lnk-target" && ln -s "$T/lnk-target" "$T/lnk/claude/carried"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import branches
print(branches.free_carried(None, sys.argv[2]))' "$M/hooks" "$T/lnk" 2>&1)|$(if test -L "$T/lnk/claude/carried"; then echo 0; else echo 1; fi)" "None|0" "  a link there is left as it is"

echo "a parallel start that moves the folder and writes the record inside this one's check and rename: the record stays"
mkdir -p "$T/race/claude/carried/20261101-000000" && printf 'old copy\n' > "$T/race/claude/carried/20261101-000000/d.md"
cat > "$T/race.py" <<'PY'
import sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import branches
common, real = Path(sys.argv[2]), time.strftime
def interleave(fmt, *a):  # the other start runs whole here, after this one's is_dir() and before its rename
    branches.time.strftime = real
    branches.free_carried(None, common)
    (common / "claude" / "carried").write_text("claude/h/x seed abc claude/h/src\n")
    return real(fmt, *a)
branches.time.strftime = interleave
print(branches.free_carried(None, common))
PY
check "$(python3 "$T/race.py" "$M/hooks" "$T/race" 2>&1)" "None" "  the later start returns None"
check "$(cat "$T/race/claude/carried" 2>&1)" "claude/h/x seed abc claude/h/src" "  the record is at its path, its line kept"
check "$(ls "$T/race/claude/carried-stash" | wc -l | tr -d ' ')|$(cat "$T"/race/claude/carried-stash/legacy-*/20261101-000000/d.md)" "1|old copy" "  one legacy folder, its copy kept"
echo "the same, inside this one's pick of a name and its rename (the other start takes that very name): the record stays"
# (build review, 2026-11-24) a bare rename either raised IsADirectoryError onto the other's folder, a false
# warning and a refused seed, or took the record into the stash; the folder-only rename fails ENOTDIR on it
mkdir -p "$T/race2/claude/carried/20261101-000000" && printf 'old copy\n' > "$T/race2/claude/carried/20261101-000000/d.md"
cat > "$T/race2.py" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import branches
common, real = Path(sys.argv[2]), branches.os.rename
def interleave(src, dst):  # the other start runs whole here, with this one's name already picked
    branches.os.rename = real
    branches.free_carried(None, common)
    (common / "claude" / "carried").write_text("claude/h/x seed abc claude/h/src\n")
    return real(src, dst)
branches.os.rename = interleave
print(branches.free_carried(None, common))
PY
check "$(python3 "$T/race2.py" "$M/hooks" "$T/race2" 2>&1)" "None" "  the later start returns None, no error"
check "$(cat "$T/race2/claude/carried" 2>&1)" "claude/h/x seed abc claude/h/src" "  the record is at its path, its line kept"
check "$(ls "$T/race2/claude/carried-stash" | wc -l | tr -d ' ')|$(cat "$T"/race2/claude/carried-stash/legacy-*/20261101-000000/d.md)" "1|old copy" "  one legacy folder, its copy kept"

echo "sync.py's fast-forward never overwrites an ignored in-place draft with origin's landed copy"
# (evolve-in-place-followups, 2026-11-29: 220labs' landing review reproduced it) a scope's knowledge home keeps
# dreams/ and evolve/ in place and git-ignored; the scope's pass lands a dream past the ignore line, while this
# primary still holds that day's draft. git's default overwrites an ignored file in silence.
fixture ig; P="$T/ig"
printf 'dreams/\nevolve/\n' > "$T/ig-w/.gitignore"; mkdir -p "$T/ig-w/.claude"
printf '{"checkpoint": true, "main": "main", "in_place": ["dreams/", "evolve/"]}\n' > "$T/ig-w/.claude/workflow.json"
git -C "$T/ig-w" add -A && git -C "$T/ig-w" commit -qm home && git -C "$T/ig-w" push -q origin main
git -C "$P" pull -q --ff-only origin main
mkdir -p "$T/ig-w/dreams" && printf 'landed\n' > "$T/ig-w/dreams/2026-11-29.md"
git -C "$T/ig-w" add -f dreams/2026-11-29.md && git -C "$T/ig-w" commit -qm dream && git -C "$T/ig-w" push -q origin main
mkdir -p "$P/dreams" && printf 'draft\n' > "$P/dreams/2026-11-29.md"
before=$(on_origin ig)
syncrun ig1
check "$(cat "$P/dreams/2026-11-29.md")|$(on_origin ig)" "draft|$before" "  the draft kept, main left where it was"
grep -q "could not fast-forward to origin .* origin.s main tracks dreams/2026-11-29.md, which this checkout holds untracked or git-ignored" "$T/ig1.out"; check $? 0 "  and the pass names the file in the way"
mv "$P/dreams/2026-11-29.md" "$T/ig-draft.md"; syncrun ig2
check "$(cat "$P/dreams/2026-11-29.md")|$(on_origin ig)" "landed|$(origin_main ig)" "  moved aside: the next pass fast-forwards"
# the landing review's pick A: only an in_place path with other bytes holds main; an ignored file outside in_place
# (sync's own info/exclude'd overlay) and a byte-identical copy go by git's default, as before the change
printf 'same\n' > "$T/ig-w/dreams/2026-11-30.md"; printf '{"x": 1}\n' > "$T/ig-w/.claude/settings.json"
git -C "$T/ig-w" add -f dreams/2026-11-30.md .claude/settings.json && git -C "$T/ig-w" commit -qm more && git -C "$T/ig-w" push -q origin main
printf 'same\n' > "$P/dreams/2026-11-30.md"; printf '{"mine": 1}\n' > "$P/.claude/settings.json"
printf '.claude/settings.json\n' >> "$P/.git/info/exclude"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import sync; from pathlib import Path
print(sync.ff_in_place_blockers(Path(sys.argv[2]), "origin/main"), sync.ff_in_place_blockers(Path(sys.argv[3]), "origin/main"),
      sync.ff_keep_ignored(None), sync.ff_keep_ignored([]))' "$M/hooks" "$P" "$T/a")" \
  "[] [] ['--no-overwrite-ignore'] []" "  a byte-identical in_place copy and an excluded file outside in_place hold nothing; the flag only where it cannot judge"
syncrun ig3
check "$(cat "$P/dreams/2026-11-30.md")|$(cat "$P/.claude/settings.json")|$(on_origin ig)" "same|{\"x\": 1}|$(origin_main ig)" \
  "  so the pass fast-forwards over them, as git's default did (the excluded overlay case of the review)"
# round 2: a name origin adds that is not UTF-8 never ends the hook, and the very link origin adds holds nothing
python3 -c 'import os, sys; open(os.path.join(sys.argv[1].encode(), b"caf\xe9.txt"), "wb").write(b"x\n")' "$T/ig-w"
ln -s 2026-11-30.md "$T/ig-w/dreams/latest"; ln -s 2026-11-30.md "$P/dreams/latest"
git -C "$T/ig-w" add -A && git -C "$T/ig-w" add -f dreams/latest && git -C "$T/ig-w" commit -qm odd && git -C "$T/ig-w" push -q origin main
git -C "$P" fetch -q origin
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import sync; from pathlib import Path
print(sync.ff_in_place_blockers(Path(sys.argv[2]), "origin/main"))' "$M/hooks" "$P" 2>&1)" "[]" \
  "  a non-UTF-8 name origin adds reads, and the same ignored link here holds nothing"
syncrun ig4
check "$(readlink "$P/dreams/latest")|$(on_origin ig)" "2026-11-30.md|$(origin_main ig)" "  so the pass fast-forwards past both, no hook failure"
ln -sfn 2026-11-29.md "$P/dreams/other"; ln -s 2026-11-30.md "$T/ig-w/dreams/other"
git -C "$T/ig-w" add -f dreams/other && git -C "$T/ig-w" commit -qm other && git -C "$T/ig-w" push -q origin main
git -C "$P" fetch -q origin
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import sync; from pathlib import Path
print(sync.ff_in_place_blockers(Path(sys.argv[2]), "origin/main"))' "$M/hooks" "$P" 2>&1)" "['dreams/other']" \
  "  a link here to another target still holds main"
# this landing's review: an ignored file standing where origin adds a folder is overwritten in silence too
rm -f "$P/dreams/other"; printf 'mine\n' > "$P/dreams/sub"
mkdir -p "$T/ig-w/dreams/sub" && printf 'landed\n' > "$T/ig-w/dreams/sub/f.md"
git -C "$T/ig-w" add -f dreams/sub/f.md && git -C "$T/ig-w" commit -qm sub && git -C "$T/ig-w" push -q origin main
git -C "$P" fetch -q origin
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import sync; from pathlib import Path
print(sync.ff_in_place_blockers(Path(sys.argv[2]), "origin/main"))' "$M/hooks" "$P" 2>&1)" "['dreams/sub']" \
  "  a file where origin adds a folder holds main, named by the file"
# evolve-in-place's landing review (2026-12-03): a scope pass's same-day re-record rewrites its tracked receipt in
# place and lands that copy through a records PR; the primary then holds origin's very bytes as local dirt, which
# git's ff refuses over. sync stages such a file first; a file with other bytes still holds main.
rm -f "$P/dreams/sub"; git -C "$P" fetch -q origin; git -C "$P" merge -q --ff-only origin/main
printf '{"at": 1}\n' > "$T/ig-w/dreams/r-receipt.json"
git -C "$T/ig-w" add -f dreams/r-receipt.json && git -C "$T/ig-w" commit -qm rec1 && git -C "$T/ig-w" push -q origin main
git -C "$P" pull -q --ff-only origin main
printf '{"at": 2}\n' > "$T/ig-w/dreams/r-receipt.json"
git -C "$T/ig-w" commit -qam rec2 && git -C "$T/ig-w" push -q origin main
printf '{"at": 2}\n' > "$P/dreams/r-receipt.json"
syncrun ig5
check "$(cat "$P/dreams/r-receipt.json")|$(git -C "$P" status --porcelain)|$(on_origin ig)" "{\"at\": 2}||$(origin_main ig)" \
  "  a tracked in_place record holding origin's bytes is staged and main fast-forwards"
grep -q "took in dreams/r-receipt.json" "$T/ig5.out"; check $? 0 "  and the pass says so"
printf '{"at": 3}\n' > "$T/ig-w/dreams/r-receipt.json"
git -C "$T/ig-w" commit -qam rec3 && git -C "$T/ig-w" push -q origin main
printf '{"at": 9}\n' > "$P/dreams/r-receipt.json"
before=$(on_origin ig); syncrun ig6
check "$(cat "$P/dreams/r-receipt.json")|$(on_origin ig)" "{\"at\": 9}|$before" "  other bytes stay, and main with them"
# the landing review's second round: the settle stages, never checks out, so a refused merge leaves origin's bytes and a
# glob-named file, a staged text or a mode-only change is never touched
cat > "$T/settle.py" <<'PY'
import os, subprocess, sys
sys.path.insert(0, sys.argv[1])
import sync
from pathlib import Path
T = Path(sys.argv[2])
def g(repo, *a):
    return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, check=True).stdout
def fresh(name, files):
    up, w = T / (name + "-up.git"), T / name
    g(T, "init", "-q", "--bare", str(up))
    g(T, "clone", "-q", str(up), str(w))
    for f, b in files.items():
        (w / f).parent.mkdir(parents=True, exist_ok=True)
        (w / f).write_text(b)
    g(w, "add", "-A")
    g(w, "commit", "-qm", "one")
    g(w, "push", "-q", "origin", "HEAD:main")
    return up, w
def land(up, name, files):
    o = T / (name + "-o")
    g(T, "clone", "-q", str(up), str(o))
    for f, b in files.items():
        (o / f).write_text(b)
    g(o, "commit", "-qam", "two")
    g(o, "push", "-q", "origin", "HEAD:main")
out = []
up, w = fresh("glob", {"dreams/[a].md": "one\n", "dreams/a.md": "one\n"})
land(up, "glob", {"dreams/[a].md": "two\n"})
g(w, "fetch", "-q")
(w / "dreams/[a].md").write_text("two\n")
(w / "dreams/a.md").write_text("mine\n")
out.append(sync.ff_settle_in_place(w, "origin/main", entries=["dreams"]) == ["dreams/[a].md"]
           and (w / "dreams/a.md").read_text() == "mine\n")
up, w = fresh("mixed", {"dreams/r.json": "1\n", "dreams/s.md": "1\n"})
land(up, "mixed", {"dreams/r.json": "2\n", "dreams/s.md": "2\n"})
g(w, "fetch", "-q")
(w / "dreams/r.json").write_text("2\n")
(w / "dreams/s.md").write_text("mine\n")
sync.ff_settle_in_place(w, "origin/main", entries=["dreams"])
refused = subprocess.run(["git", "-C", str(w), "merge", "-q", "--ff-only", "origin/main"], capture_output=True).returncode
back = sync.ff_unsettle_in_place(w, "origin/main", ["dreams/r.json"])
out.append(refused != 0 and back == ["dreams/r.json"] and g(w, "show", ":dreams/r.json") == "1\n"
           and (w / "dreams/r.json").read_text() == "2\n" and (w / "dreams/s.md").read_text() == "mine\n")
up, w = fresh("mm", {"dreams/m.json": "1\n"})
land(up, "mm", {"dreams/m.json": "2\n"})
g(w, "fetch", "-q")
(w / "dreams/m.json").write_text("staged\n")
g(w, "add", "dreams/m.json")
(w / "dreams/m.json").write_text("2\n")
out.append(sync.ff_settle_in_place(w, "origin/main", entries=["dreams"]) == []
           and g(w, "show", ":dreams/m.json") == "staged\n")
up, w = fresh("mode", {"dreams/tool.sh": "x\n", "other.txt": "1\n"})
land(up, "mode", {"other.txt": "2\n"})
g(w, "fetch", "-q")
os.chmod(w / "dreams/tool.sh", 0o755)
out.append(sync.ff_settle_in_place(w, "origin/main", entries=["dreams"]) == []
           and os.stat(w / "dreams/tool.sh").st_mode & 0o111 != 0)
up, w = fresh("st-xbit", {"dreams/r.sh": "1\n"})
o = T / "st-xbit-o"
g(T, "clone", "-q", str(up), str(o))
(o / "dreams/r.sh").write_text("2\n")
os.chmod(o / "dreams/r.sh", 0o755)
g(o, "commit", "-qam", "two")
g(o, "push", "-q", "origin", "HEAD:main")
g(w, "fetch", "-q")
(w / "dreams/r.sh").write_text("2\n")
os.chmod(w / "dreams/r.sh", 0o654)
out.append(sync.ff_settle_in_place(w, "origin/main", entries=["dreams"]) == [])
up, w = fresh("st-race", {"dreams/r.json": "1\n"})
land(up, "st-race", {"dreams/r.json": "2\n"})
g(w, "fetch", "-q")
(w / "dreams/r.json").write_text("2\n")
def racing(repo, *a, **kw):
    if "update-index" in a:
        (w / "dreams/r.json").write_text("3-racing\n")
    return sync.git_paths(repo, *a, **kw)
sync.ff_settle_in_place(w, "origin/main", run=racing, entries=["dreams"])
moved = subprocess.run(["git", "-C", str(w), "merge", "-q", "--ff-only", "origin/main"], capture_output=True).returncode
out.append(moved == 0 and (w / "dreams/r.json").read_text() == "3-racing\n")
# the fourth round: origin moves between the staging and the give-back; the record's blob, not the newer ref's, judges it
up, w = fresh("moved", {"dreams/r.json": "1\n", "dreams/s.md": "1\n"})
land(up, "moved", {"dreams/r.json": "2\n", "dreams/s.md": "2\n"})
g(w, "fetch", "-q")
tip2 = g(w, "rev-parse", "origin/main").strip()
(w / "dreams/r.json").write_text("2\n")
(w / "dreams/s.md").write_text("mine\n")
sync.ff_settle_in_place(w, tip2, entries=["dreams"])
o = T / "moved-o"
g(o, "pull", "-q")
(o / "dreams/r.json").write_text("3\n")
g(o, "commit", "-qam", "three")
g(o, "push", "-q", "origin", "HEAD:main")
g(w, "fetch", "-q")
refused = subprocess.run(["git", "-C", str(w), "merge", "-q", "--ff-only", tip2], capture_output=True).returncode
back = sync.ff_unsettle_in_place(w, "origin/main", ["dreams/r.json"])
out.append(refused != 0 and back == ["dreams/r.json"] and g(w, "show", ":dreams/r.json") == "1\n"
           and not sync.ff_settle_journal(w).exists())
# a pass killed after the staging: the next settle gives its leftover back before it judges
up, w = fresh("killed", {"dreams/r.json": "1\n"})
land(up, "killed", {"dreams/r.json": "2\n"})
g(w, "fetch", "-q")
(w / "dreams/r.json").write_text("2\n")
sync.ff_settle_in_place(w, "origin/main", entries=["dreams"])   # staged, and the pass dies before its merge
o = T / "killed-o"
g(o, "pull", "-q")
(o / "dreams/r.json").write_text("3\n")
g(o, "commit", "-qam", "three")
g(o, "push", "-q", "origin", "HEAD:main")
g(w, "fetch", "-q")
(w / "dreams/r.json").write_text("3\n")
again = sync.ff_settle_in_place(w, "origin/main", entries=["dreams"])
moved = subprocess.run(["git", "-C", str(w), "merge", "-q", "--ff-only", "origin/main"], capture_output=True).returncode
sync.ff_settle_forget(w)
out.append(again == ["dreams/r.json"] and moved == 0 and not g(w, "status", "--porcelain")
           and not sync.ff_settle_journal(w).exists())
# the finish review: a record that cannot be written stages nothing (a file where .git/claude would be, root too)
up, w = fresh("unrec", {"dreams/r.json": "1\n"})
land(up, "unrec", {"dreams/r.json": "2\n"})
g(w, "fetch", "-q")
(w / "dreams/r.json").write_text("2\n")
(w / ".git" / "claude").write_text("not a folder\n")
out.append(sync.ff_settle_in_place(w, "origin/main", entries=["dreams"]) == [] and g(w, "show", ":dreams/r.json") == "1\n")
# and an index read that does not answer (health's 124: a timeout, a failed fork) keeps the record for the next pass
up, w = fresh("unread", {"dreams/r.json": "1\n"})
land(up, "unread", {"dreams/r.json": "2\n"})
g(w, "fetch", "-q")
(w / "dreams/r.json").write_text("2\n")
sync.ff_settle_in_place(w, "origin/main", entries=["dreams"])
def stalled(repo, *a, **kw):
    if "rev-parse" in a and "--verify" in a:
        return subprocess.CompletedProcess(a, 124, "", "timed out")
    return sync.git_paths(repo, *a, **kw)
kept = sync.ff_unsettle_in_place(w, "origin/main", ["dreams/r.json"], run=stalled)
held = sync.ff_journal_read(sync.ff_settle_journal(w))
back = sync.ff_unsettle_in_place(w, "origin/main", [])
out.append(kept == [] and "dreams/r.json" in held and back == ["dreams/r.json"] and g(w, "show", ":dreams/r.json") == "1\n")
print(" ".join("ok" if x else "no" for x in out))
PY
check "$(python3 "$T/settle.py" "$M/hooks" "$T" 2>&1)" "ok ok ok ok ok ok ok ok ok ok" \
  "  a glob-named file, a refused merge (given back), a staged text, a mode-only change, a group-only x bit, a racing write, origin moved before the give-back, a killed pass's staging, an unwritable record, an unread give-back"
rm -f "$T/settle.py"
cat > "$T/itw.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import sync
mine = "error: The following untracked working tree files would be overwritten by merge:\n\tdreams/d.md\n\tevolve/e.md\nPlease move or remove them before you merge.\nAborting\n"
local = "error: Your local changes to the following files would be overwritten by merge:\n\tmemory/m.md\nPlease commit your changes or stash them before you merge.\nAborting\n"
print(sync.ignored_in_the_way(mine), sync.ignored_in_the_way(local), sync.ignored_in_the_way(local + mine))
PY
check "$(python3 "$T/itw.py" "$M/hooks")" "['dreams/d.md', 'evolve/e.md'] [] ['dreams/d.md', 'evolve/e.md']" \
  "  only git's untracked-files refusal names files: a tracked file modified here keeps the plain note (round 1's finding)"
rm -f "$T/itw.py"

[ "$fails" -eq 0 ] && echo "all passed" || { echo "$fails failed"; exit 1; }
