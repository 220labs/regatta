#!/usr/bin/env bash
# Tests for bin/quality — the code-quality gate (code-quality S2, S3): the diff ratchet's staged sets, markers
# and WAIVER lines, new-giant, the trap lint, /bin/bash -n, the trap-bullet rule, --base auto's three
# bases (a session, a pull request's merge commit, a shallow checkout), ruff and shellcheck through stand-ins
# on PATH (a hit, a clean run, a missing binary where linux-tools.sh ran and anywhere else), the tool dir, --fetch-tools and
# sync.py's fetch from file:// fixtures (never the network). Scratch repos only.
#   bash modules/wharf/tests/test_quality.sh
# The fixtures' trap shapes and markers are spelled through variables ($CQ, $SED, …), so this file holds
# none the gate would read as a hit or a marker of its own.
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"
QB="$B/quality"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fails=0
has() { broke has "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  ok   $3" ;; *) echo "  FAIL $3: [$2] not in output:"; printf '%s\n' "$1" | sed 's/^/      /'; fails=$((fails+1)) ;; esac; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  FAIL $3: [$2] in output"; fails=$((fails+1)) ;; *) echo "  ok   $3" ;; esac; }
# git's identity in a file of the suite's own (a moved or bare runner has none; AGENTS.md's Traps)
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$T/gitconfig"
export GIT_CONFIG_GLOBAL="$T/gitconfig" GIT_CONFIG_NOSYSTEM=1
# a pull request's CI sets GITHUB_EVENT_NAME, which --base auto reads: each case sets it where it means to
unset GITHUB_EVENT_NAME CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_SESSION_ID CLAUDE_CODE_DISABLE_BACKGROUND_TASKS
for v in $(env | sed -n 's/^\(DISPATCH_[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
CQ="cq" SED="sed" EQ="=======" LT="<<<<<<<" SCD="shellcheck disable" NQ="noqa"
# ruff and shellcheck: stand-ins first on PATH, clean unless a line holds their hit word; the real tool dir never
# read (QUALITY_TOOLS names an empty one), and no OS, machine or table override from the caller
# LINUX_TOOLS=1 is the Linux share's (each suite step exports it): a case sets it where it means to
unset GITHUB_SHA GITHUB_BASE_REF LINUX_TOOLS QUALITY_OS QUALITY_MACHINE QUALITY_TOOLS_JSON REGATTA_TOOLS_FETCH CLAUDE_HOOK_NO_GITHUB
export REGATTA_CONFIG="$T/cfg" QUALITY_TOOLS="$T/no-tools"
mkdir -p "$T/stub" "$T/sc-only"
# each stand-in checks the arguments the gate passes, as the real binary would refuse others (AGENTS.md's Traps)
cat > "$T/stub/ruff" <<'EOF'
#!/usr/bin/env python3
import os, sys
a = sys.argv[1:]
want = ["check", "--no-cache", "--isolated", "--ignore-noqa", "--select", "F821,F811,F841,F504,B006,B008,B034,E722,PLE",
        "--target-version", "py39", "--output-format", "concise", "--"]
if a[:len(want)] != want:
    sys.stderr.write("ruff stand-in: unexpected arguments %r\n" % a)
    sys.exit(2)
word, hits = os.environ.get("RUFF_STUB_WORD", "RUFF_HIT"), 0
for f in a[len(want):]:
    if not os.path.isfile(f):
        sys.stderr.write("ruff stand-in: no file %s\n" % f)
        sys.exit(2)
    for i, line in enumerate(open(f, encoding="utf-8"), 1):
        if word in line:
            print("%s:%d:5: F841 Local variable `x` is assigned to but never used" % (f, i))
            hits += 1
sys.exit(1 if hits else 0)
EOF
cat > "$T/stub/shellcheck" <<'EOF'
#!/usr/bin/env python3
import json, os, signal, sys
a = sys.argv[1:]
rest = a[6:]
if rest[:1] == ["--shell=bash"]:
    rest = rest[1:]
if a[:5] != ["-f", "json1", "-S", "warning", "--norc"] or a[5:6] not in (["--extended-analysis=true"], ["--extended-analysis=false"]) or len(rest) != 1 or not os.path.isfile(rest[0]):
    sys.stderr.write("shellcheck stand-in: unexpected arguments %r\n" % a)
    sys.exit(2)
full = a[5] == "--extended-analysis=true"
text = open(rest[0], encoding="utf-8").read()
if os.environ.get("SC_STUB_LOG"):
    with open(os.environ["SC_STUB_LOG"], "a") as log:
        log.write("%s %s %s\n" % (os.path.basename(rest[0]), full, "base" if "SC_BASE" in text else "head"))
if os.environ.get("SC_STUB_OOM_LOG") and os.path.isfile("/proc/self/oom_score_adj"):
    with open(os.environ["SC_STUB_OOM_LOG"], "a") as log:
        adj = open("/proc/self/oom_score_adj", encoding="utf-8").read().strip()
        log.write("%s %s %s\n" % (os.path.basename(rest[0]), full, adj))
if "SC_KILL_ALWAYS" in text or (full and "SC_KILL" in text):
    # Even complete JSON from a killed process must not be trusted as a clean verdict.
    print('{"comments": []}', flush=True)
    os.kill(os.getpid(), signal.SIGKILL)
if "SC_TERM" in text:
    os.kill(os.getpid(), signal.SIGTERM)
if "SC_BAD_EXIT" in text:
    print('{"comments": []}')
    sys.exit(2)
if "SC_BAD_JSON" in text:
    print("not JSON")
    sys.exit(0)
out = []
for i, line in enumerate(text.splitlines(), 1):
    for word, level, code in (("SC_HIT", "warning", 2319), ("SC_ERR", "error", 1073), ("SC_WARN", "warning", 2086)):
        if word in line and (code != 2319 or full):
            out.append({"file": rest[0], "line": i, "level": level, "code": code, "message": "a stand-in finding"})
print(json.dumps({"comments": out}))
sys.exit(1 if out else 0)
EOF
chmod +x "$T/stub/ruff" "$T/stub/shellcheck"; cp "$T/stub/shellcheck" "$T/sc-only/"
export PATH="$T/stub:$PATH"
# a PATH of python3 and git alone: a hosted ubuntu image ships /usr/bin/shellcheck, so /usr/bin is no "missing" road
mkdir -p "$T/min"; ln -s "$(python3 -c 'import sys; print(sys.executable)')" "$T/min/python3"; ln -s "$(command -v git)" "$T/min/git"
NOPATH="$T/sc-only:$T/min"   # git, python3 and a shellcheck stand-in, but no ruff

# repo <dir>: a git repo with an origin whose main holds a tool, a suite and AGENTS.md's Traps; HEAD on a
# topic branch at main, so a case commits its change and runs --base auto (origin/main).
repo() {
  local R="$1"
  mkdir -p "$T/origins"; git init -q --bare "$T/origins/${R##*/}.git"
  mkdir -p "$R/modules/m/bin" "$R/modules/m/tests"
  cat > "$R/modules/m/bin/tool.py" <<'EOF'
import subprocess


def one(x):
    try:
        return subprocess.run(["true"], timeout=5)
    except OSError:
        return None
EOF
  printf '#!/usr/bin/env bash\necho ok\n' > "$R/modules/m/tests/check.sh"
  printf '# AGENTS\n\n## Traps\n\n- **An old trap.** Symptom: x. Cause: y.\n  More of it.\n\n## After\n' > "$R/AGENTS.md"
  git -C "$R" init -q && git -C "$R" add -A && git -C "$R" commit -qm base
  git -C "$R" remote add origin "$T/origins/${R##*/}.git" && git -C "$R" push -q origin main 2>/dev/null
  git -C "$R" fetch -q origin && git -C "$R" checkout -q -b topic
}
commit() { git -C "$1" add -A && git -C "$1" commit -qm change; }
publish() { git -C "$1" push -q origin topic:main 2>/dev/null && git -C "$1" fetch -q origin; }   # origin's main to the topic
q() { (cd "$1" && shift && python3 "$QB" . "$@" 2>&1); }

echo "== the ratchet: a staged FAIL metric, a marker, a reported one"
R="$T/r1"; repo "$R"
printf '\n\ndef two():\n    try:\n        pass\n    except Exception:\n        return 1\n' >> "$R/modules/m/bin/tool.py"; commit "$R"
out=$(q "$R" --base auto); rc=$?
check "$rc" 1 "a new broad handler fails"
has "$out" "FAIL broad-except rose by 1" "  naming the metric"
has "$out" "modules/m/bin/tool.py (0 -> 1)" "  and the file, before and after"
has "$out" "quality: auto: a session's base, origin/main" "  --base auto in a session: origin/main"
sed -i.bak "s/    except Exception:/    except Exception:  # $CQ: broad-except a boundary the caller reads/" "$R/modules/m/bin/tool.py" && rm -f "$R/modules/m/bin/tool.py.bak"; commit "$R"
out=$(q "$R" --base auto); rc=$?
check "$rc" 0 "the same handler with a marker passes"
has "$out" "WAIVER modules/m/bin/tool.py:" "  and prints the marker for the landing review"
has "$out" "cq: broad-except a boundary the caller reads" "  with its reason"
has "$out" "WARN unannotated rose by 1" "a reported metric (unannotated) rises: a WARN line"
hasnt "$out" "FAIL" "  never a FAIL"

R="$T/r1s"; repo "$R"
printf '\n\ndef two():\n    try:\n        pass\n    except Exception:  # %s: broad-silent the cleanup may fail quietly\n        pass\n' "$CQ" >> "$R/modules/m/bin/tool.py"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a broad-and-silent handler marked broad-silent clears broad-except too"

echo "== markers: a short reason, an unknown name"
R="$T/r2"; repo "$R"
printf 'x = 1  # %s: broad-except too short\n' "$CQ" >> "$R/modules/m/bin/tool.py"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a marker with a two-word reason fails"
has "$out" "its reason is under three words" "  saying why"
R="$T/r3"; repo "$R"
printf 'x = 1  # %s: no-such-rule but a long enough reason\n' "$CQ" >> "$R/modules/m/bin/tool.py"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a marker naming no metric or rule fails"
has "$out" "names no metric or rule quality knows (no-such-rule)" "  naming it"

echo "== moved code is neutral; new-giant fails, an old giant's growth is reported"
R="$T/r4"; repo "$R"
python3 - "$R" <<'PY'
import sys
r = sys.argv[1]
body = "".join("def f%d():\n    try:\n        return %d\n    except Exception:\n        return 0\n\n\n" % (i, i) for i in range(3))
open(r + "/modules/m/bin/a.py", "w").write(body)
open(r + "/modules/m/bin/old_giant.py", "w").write("x = 1\n" * 3100)
open(r + "/modules/m/bin/near.py", "w").write("x = 1\n" * 2990)
PY
git -C "$R" add -A && git -C "$R" commit -qm more && git -C "$R" push -q origin topic:main 2>/dev/null && git -C "$R" fetch -q origin
git -C "$R" mv modules/m/bin/a.py modules/m/bin/b.py
printf 'x = 2\n%.0s' $(seq 20) >> "$R/modules/m/bin/old_giant.py"
printf 'x = 2\n%.0s' $(seq 20) >> "$R/modules/m/bin/near.py"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a file crossing 3000 lines fails"
has "$out" "FAIL new-giant modules/m/bin/near.py crossed 3000 lines (2990 -> 3010)" "  as new-giant, with its lines"
has "$out" "modules/m/bin/old_giant.py (100 -> 120)" "an old giant's growth is a WARN line"
hasnt "$out" "broad-except rose" "three handlers moved to another file: neutral"
printf '# %s: new-giant split is the next step, S7\n' "$CQ" >> "$R/modules/m/bin/near.py"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a marked new giant passes"

echo "== the trap lint"
R="$T/r5"; repo "$R"
printf '#!/usr/bin/env bash\n%s -i %s s/a/b/ f\n' "$SED" "''" > "$R/modules/m/bin/edit.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a hard rule's hit in a changed file fails"
has "$out" "FAIL lint sed-i modules/m/bin/edit.sh:2:" "  naming rule, file and line"
has "$out" "Traps: \`sed -i\` with an empty suffix" "  and the trap by its lead words"
printf '#!/usr/bin/env bash\n%s -i %s s/a/b/ f  # %s: sed-i a Darwin-only tool, by design\n' "$SED" "''" "$CQ" > "$R/modules/m/bin/edit.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "the hit marked on its line passes"
# a heredoc of data holds no marker: its opening line may carry it for the body
printf '#!/usr/bin/env bash\ncat > f <<'"'"'J'"'"'  # %s: sed-i fixture data a case feeds\n%s -i %s s/a/b/ f\nJ\n' "$CQ" "$SED" "''" > "$R/modules/m/bin/edit.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a heredoc's opener marks the hits in its body"
printf '#!/usr/bin/env bash\nv=$(cat f | cut -c1-4)\n' > "$R/modules/m/bin/cut.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "cut-c is advisory: never a failure"
has "$(q "$R" --base auto --advisory)" "ADVISORY cut-c modules/m/bin/cut.sh:2" "  --advisory prints its hits"
# endless-pipe: an unbounded reader of the device fails; a bounded one (the trap's fix), redirect or not, passes
UR=/dev/urandom
printf '#!/usr/bin/env bash\nv=$(tr -dc a-z <%s | head -c 8)\n' "$UR" > "$R/modules/m/bin/rand.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "endless-pipe: tr reading the device through a redirect fails"
has "$out" "FAIL lint endless-pipe modules/m/bin/rand.sh:2" "  naming the line"
printf '#!/usr/bin/env bash\nv=$(head -c 64 <%s | tr -dc a-z | head -c 8)\nw=$(head -c 64 %s | tr -dc a-z)\nx=$(dd bs=1 count=64 <%s 2>/dev/null | tr -dc a-z)\n' "$UR" "$UR" "$UR" > "$R/modules/m/bin/rand.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "endless-pipe: head -c or dd count= reading the device passes"
printf '#!/usr/bin/env bash\nf() {\n  head -c 64 <%s | tr -dc a-z > k\n}\nv=$( head -c 64 <%s | tr -dc a-z)\nmkdir -p x; head -c 64 <%s | tr -dc a-z > k\n' "$UR" "$UR" "$UR" > "$R/modules/m/bin/rand.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "  indented, \$( head and ; head are bounded too"
printf '#!/usr/bin/env bash\nv=$(head -n 1 <%s | wc -c)\n' /dev/zero > "$R/modules/m/bin/rand.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "  head -n of /dev/zero never ends: still a hit"
# patsub-amp: an & in a global substitution's pattern is no replacement's & (spelled through variables: this file is linted)
AMP='&'; PS='//'
printf '#!/usr/bin/env bash\nq=${url%s%s/%%26}\n' "$PS" "$AMP" > "$R/modules/m/bin/rand.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "patsub-amp: \${url//&/%26} passes (the & is the pattern's)"
printf '#!/usr/bin/env bash\nq=${s%sa/%s}\n' "$PS" "$AMP" > "$R/modules/m/bin/rand.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "  an & in the replacement still fails"
printf '#!/usr/bin/env bash\necho ok\n' > "$R/modules/m/bin/rand.sh"; commit "$R"
# git-floor in Python: --merge-base is merge-tree's (2.40), git diff's is 2.30
MT=merge-tree
printf 'def f(git):\n    return git("/r", "diff", "--merge-base", "origin/main")\n' > "$R/modules/m/bin/mb.py"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "git-floor: git diff --merge-base in Python passes"
printf 'def f(git):\n    return git("/r", "%s", "--merge-base", "a", "b", "c")\n' "$MT" > "$R/modules/m/bin/mb.py"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "  beside merge-tree it fails"
printf 'def f(git):\n    return None\n' > "$R/modules/m/bin/mb.py"; commit "$R"
# a waiver's reason counts words as a noqa's does: a dash is no word
printf '#!/usr/bin/env bash\nx=1  # %s: sed-i — — —\n' "$CQ" > "$R/modules/m/bin/w2.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a waiver reason of dashes alone is under three words"
has "$out" "its reason is under three words" "  saying why"
rm -f "$R/modules/m/bin/w2.sh"; commit "$R"
printf 'def f():\n    """Not a call: git patch-id %s --stable is named here."""\n' "" > "$R/modules/m/bin/doc.py"
printf 'import re\nprint(re.split("a", "b", 1))\n' > "$R/modules/m/bin/split.py"; commit "$R"
out=$(q "$R" --base auto)
hasnt "$out" "patch-id-stable modules/m/bin/doc.py" "a docstring that names a shell form is prose, not a hit"
has "$out" "FAIL lint maxsplit modules/m/bin/split.py:2" "a positional maxsplit fails (ast)"
printf 'M = "claude-opus-5-6"\nP = {"claude-opus-5-5": 1}\nQ = P["claude-opus-5-5"]\nA = "opus"\nC = ["--model", "claude-opus-5-6"]\n' > "$R/modules/m/bin/pin.py"
printf '#!/bin/bash\nclaude -p --model claude-sonnet-5-6 x\nclaude -p --model sonnet x\nJUDGE_MODEL=claude-opus-5-6\nm="${M:-claude-opus-5-6}"\n' > "$R/modules/m/bin/pin.sh"
mkdir -p "$R/modules/m/settings"; printf '{"a": {"model": "opus"},\n "b": {"model": "claude-opus-5-6"}}\n' > "$R/modules/m/settings/models.json"
mkdir -p "$R/modules/m/tests"; printf 'M = "claude-opus-5-6"\n' > "$R/modules/m/tests/pin.py"; commit "$R"
out=$(q "$R" --base auto)
has "$out" "FAIL lint model-pin modules/m/bin/pin.py:1" "a Claude version id asked for in live code fails (model-aliases)"
hasnt "$out" "model-pin modules/m/bin/pin.py:2" "  a price table's key is a lookup, no hit"
hasnt "$out" "model-pin modules/m/bin/pin.py:3" "  nor its index"
has "$out" "FAIL lint model-pin modules/m/bin/pin.py:5" "  the last item of an argv list is no index: it fails"
has "$out" "FAIL lint model-pin modules/m/bin/pin.sh:4" "  a shell NAME= fails"
has "$out" "FAIL lint model-pin modules/m/bin/pin.sh:5" "  a :- default fails"
has "$out" "FAIL lint model-pin modules/m/settings/models.json:2" "  a settings row fails"
hasnt "$out" "model-pin modules/m/settings/models.json:1" "  a settings row by alias passes"
has "$out" "FAIL lint model-pin modules/m/bin/pin.sh:2" "  --model with a version id in a script fails"
hasnt "$out" "model-pin modules/m/bin/pin.sh:3" "  the alias passes"
hasnt "$out" "model-pin modules/m/tests/pin.py" "  a test's fixture is no live code"
R="$T/r6"; repo "$R"
printf 'a\n%s\n' "$EQ" > "$R/modules/m/notes.txt"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a lone ======= line is a conflict marker (AGENTS.md's grep)"
has "$out" "FAIL lint conflict-marker modules/m/notes.txt:2" "  named"
R="$T/r7"; repo "$R"
printf '%s HEAD\nx\n' "$LT" > "$R/README.md"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a conflict marker outside modules/ fails too"
R="$T/r7b"; repo "$R"
printf 'Title\n%s\n\ntext\n' "$EQ" > "$R/docs-note.md"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a Markdown setext underline of seven = is a heading, not a conflict marker"
printf '%s HEAD\na\n%s\nb\n' "$LT" "$EQ" > "$R/docs-note.md"; commit "$R"
out=$(q "$R" --base auto); has "$out" "FAIL lint conflict-marker docs-note.md:3" "  inside an open <<<<<<< block it is one, in Markdown too"

echo "== registry-fails-open reads calls, never a comment's word"
R="$T/r8"; repo "$R"
printf 'import common\n# registry_unreadable() is asked elsewhere\nreg = common.scope_registry()\n' > "$R/modules/m/bin/reg.py"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "scope_registry() with only a comment naming the ask fails"
has "$out" "FAIL lint registry-fails-open modules/m/bin/reg.py:1" "  as a whole-file finding"
printf 'import common\nreg, torn = common.read_registry()\nreg2 = common.scope_registry()\n' > "$R/modules/m/bin/reg.py"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "read_registry() beside it is the ask, by name"

echo "== unset-pair: a suite that clears one marker clears the other"
R="$T/r9"; repo "$R"
printf '#!/usr/bin/env bash\nunset %s\n' CLAUDE_UNATTENDED > "$R/modules/m/tests/s.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a suite unsetting CLAUDE_UNATTENDED alone fails"
printf '#!/usr/bin/env bash\nunset %s %s\n' CLAUDE_UNATTENDED REGATTA_UNATTENDED > "$R/modules/m/tests/s.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "both: passes"
printf '#!/usr/bin/env bash\nexport T=1; unset %s\n{ unset %s; }\n' CLAUDE_UNATTENDED REGATTA_UNATTENDED > "$R/modules/m/tests/s.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "  each after a ; or a { on its line: passes"
printf '#!/usr/bin/env bash\nunset %s\nx="$(unset %s; true)"\n' CLAUDE_UNATTENDED REGATTA_UNATTENDED > "$R/modules/m/tests/s.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "  one cleared inside \$(…) alone, a subshell's own: fails"
printf '#!/usr/bin/env bash\nunset %s\nenv -u %s true\n' CLAUDE_UNATTENDED REGATTA_UNATTENDED > "$R/modules/m/tests/s.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "  one by env -u: passes"
printf '#!/usr/bin/env bash\nunset %s; echo %s\n' CLAUDE_UNATTENDED REGATTA_UNATTENDED > "$R/modules/m/tests/s.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "  a name after the unset's own command ends is no unset: fails"
for kw in "then" "do" "else"; do
  case $kw in
    "then") body='if true; then unset %s; fi' ;;
    "do") body='for i in 1; do unset %s; done' ;;
    "else") body='if false; then :; else unset %s; fi' ;;
  esac
  printf "#!/usr/bin/env bash\nunset %s\n$body\n" CLAUDE_UNATTENDED REGATTA_UNATTENDED > "$R/modules/m/tests/s.sh"; commit "$R"
  out=$(q "$R" --base auto); check "$?" 0 "  one cleared after \`$kw\`: passes"
done
printf '#!/usr/bin/env bash\nunset %s\nx="$(if true; then unset %s; fi)"\n' CLAUDE_UNATTENDED REGATTA_UNATTENDED > "$R/modules/m/tests/s.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "  one cleared after then inside \$(…), a subshell's own: fails"
printf '#!/usr/bin/env bash\nunset %s\n( for i in 1; do unset %s; done )\n' CLAUDE_UNATTENDED REGATTA_UNATTENDED > "$R/modules/m/tests/s.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "  one cleared after do inside ( … ): fails"
printf '#!/usr/bin/env bash\nunset %s\necho "then unset %s"\n' CLAUDE_UNATTENDED REGATTA_UNATTENDED > "$R/modules/m/tests/s.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "  an unset quoted in a string is text: fails"
loop="'s/^\\(CLAUDE_[A-Za-z0-9_]*\\)=.*/\\1/p'"
printf '#!/usr/bin/env bash\nfor v in $(env | sed -n %s); do unset "$v"; done\nunset %s\n' "$loop" REGATTA_UNATTENDED > "$R/modules/m/tests/s.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "  a reset loop over CLAUDE_[…] beside the other's unset: passes"
printf '#!/usr/bin/env bash\nfor v in $(env | sed -n %s); do unset "$v"; done\nunset %s\n' "$(echo "$loop" | sed s/CLAUDE_/REGATTA_/)" CLAUDE_UNATTENDED > "$R/modules/m/tests/s.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "  a reset loop over REGATTA_[…] beside the other's unset: passes"
printf '#!/usr/bin/env bash\nfor v in $(env | sed -n %s); do unset "$v"; done\nexport %s=1\nunset %s\n' "$loop" X CLAUDE_UNATTENDED > "$R/modules/m/tests/s.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "  the CLAUDE_[…] loop with no clear of the other marker: fails"
for grp in "(CLAUDE|REGATTA)" "(DISPATCH|CLAUDE|REGATTA)" "(DISPATCH|REGATTA|CLAUDE)"; do
  printf '#!/usr/bin/env bash\nfor v in $(env | sed -nE %s); do unset "$v"; done\n' "'s/^(${grp}_[A-Za-z0-9_]*)=.*/\\1/p'" > "$R/modules/m/tests/s.sh"; commit "$R"
  out=$(q "$R" --base auto); check "$?" 0 "  an ERE group loop ${grp}_[…] clears both, whatever the order: passes"
done
printf '#!/usr/bin/env bash\nfor v in $(env | sed -n %s); do unset "$v"; done\n' "'s/^\\(\\(CLAUDE\\|REGATTA\\)_[A-Za-z0-9_]*\\)=.*/\\1/p'" > "$R/modules/m/tests/s.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "  a BRE group loop \\(CLAUDE\\|REGATTA\\)_[…]: passes"
printf '#!/usr/bin/env bash\nfor v in $(env | sed -nE %s); do unset "$v"; done\n' "'s/^((DISPATCH|CLAUDE)_[A-Za-z0-9_]*)=.*/\\1/p'" > "$R/modules/m/tests/s.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "  a group loop naming one marker's prefix alone: fails"

echo "== /bin/bash -n on the change's shell files"
R="$T/r10"; repo "$R"
printf '#!/usr/bin/env bash\nif true; then\n  echo x\n' > "$R/modules/m/bin/broken.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a shell file /bin/bash cannot parse fails"
has "$out" "FAIL bash -n modules/m/bin/broken.sh:" "  named"
has "$out" "bash -n 1 files under /bin/bash" "  and the summary says which bash"

echo "== the trap-bullet rule"
R="$T/r11"; repo "$R"
python3 - "$R/AGENTS.md" <<'PY'
import sys
p = sys.argv[1]
s = open(p).read().replace("\n## After", "- **A new trap.** Symptom: z. Cause: w.\n\n## After")
open(p, "w").write(s)
PY
commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a new trap bullet with no rule: or prose: fails"
has "$out" "a new trap (A new trap.) names no \`rule: <name>\`" "  naming it"
sed -i.bak 's/Cause: w\./Cause: w. prose: a timing that no scan sees./' "$R/AGENTS.md" && rm -f "$R/AGENTS.md.bak"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "the bullet with a prose: line passes"
R="$T/r12"; repo "$R"
sed -i.bak 's/Cause: y\./Cause: y, reworded./' "$R/AGENTS.md" && rm -f "$R/AGENTS.md.bak"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "an old bullet edited is not a new trap"
# traps-scoped: the bullets move to .claude/rules/traps-*.md (frontmatter paths, unindented here on purpose: a
# YAML item at column 0 is no bullet), and AGENTS.md's Traps becomes their index
R="$T/r15"; repo "$R"; mkdir -p "$R/.claude/rules"
printf -- '---\npaths:\n- "modules/**"\n---\n\n# Traps: m\n\n- **An old trap.** Symptom: x. Cause: y.\n  More of it.\n' > "$R/.claude/rules/traps-m.md"
printf '# AGENTS\n\n## Traps\n\nThe traps live in files.\n\n| File | Loads with |\n| --- | --- |\n| `.claude/rules/traps-m.md` | `modules/**` |\n\n## After\n' > "$R/AGENTS.md"
commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a bullet moved from AGENTS.md's Traps into a trap file is no new trap"
hasnt "$out" "FAIL trap" "  and no frontmatter path reads as a bullet"
publish "$R"
printf -- '- **A newer trap.** Symptom: z. Cause: w.\n' >> "$R/.claude/rules/traps-m.md"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a new bullet in a trap file with no rule: or prose: fails"
has "$out" "trap .claude/rules/traps-m.md:10: a new trap (A newer trap.) names no" "  naming the file and its line"
sed -i.bak 's/Cause: w\./Cause: w. prose: a timing that no scan sees./' "$R/.claude/rules/traps-m.md" && rm -f "$R/.claude/rules/traps-m.md.bak"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "the trap file's bullet with a prose: line passes"
publish "$R"
python3 - "$R/AGENTS.md" <<'PY'
import sys
p = sys.argv[1]
s = open(p).read().replace("\n## After", "- **A stray trap.** Symptom: v. prose: a race.\n\n## After")
open(p, "w").write(s)
PY
commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a bullet added under AGENTS.md's Traps once it is the index fails, mechanism or not"
has "$out" "a new trap (A stray trap.) goes in the \`.claude/rules/traps-*.md\` file" "  pointing at the files"

# the rule's edges (traps-followups, 2026-12-09): each shape fails, one FAIL line a bullet
# trapsrepo R: a published repo whose Traps are the index of one trap file (the r15 shape), on a topic branch
trapsrepo() {
  local R="$1"; repo "$R"; mkdir -p "$R/.claude/rules"
  printf -- '---\npaths:\n- "modules/**"\n---\n\n# Traps: m\n\n- **An old trap.** Symptom: x. Cause: y.\n  More of it.\n' > "$R/.claude/rules/traps-m.md"
  printf '# AGENTS\n\n## Traps\n\nThe traps live in files.\n\n| File | Loads with |\n| --- | --- |\n| `.claude/rules/traps-m.md` | `modules/**` |\n\n## After\n' > "$R/AGENTS.md"
  commit "$R"; publish "$R"
}
# an index row for traps-n.md after traps-m.md's
# (python, not sed: a `\n` in sed's replacement is a newline to GNU sed and not to every BSD one)
addrow() {
  python3 - "$1/AGENTS.md" <<'PY'
import sys
p = sys.argv[1]
row = "| `.claude/rules/traps-m.md` | `modules/**` |\n"
s = open(p).read()
assert row in s, "no traps-m.md row"
open(p, "w").write(s.replace(row, row + "| `.claude/rules/traps-n.md` | `modules/**` |\n", 1))
PY
}
echo "== the trap rule's edges"
# a bullet with no mechanism under the index: one FAIL, not two
R="$T/te16"; trapsrepo "$R"
python3 - "$R/AGENTS.md" <<'PY'
import sys
p = sys.argv[1]
s = open(p).read().replace("\n## After", "- **A bare trap.** Symptom: v.\n\n## After")
open(p, "w").write(s)
PY
commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a mechanism-free bullet added under the index fails"
check "$(printf '%s\n' "$out" | grep -c 'A bare trap')" 1 "  with one FAIL line, not one a rule"
# 1: a branch that deletes the index and the trap file cannot turn the section back into a place for bullets
R="$T/te17"; trapsrepo "$R"
rm -f "$R/.claude/rules/traps-m.md"
printf '# AGENTS\n\n## Traps\n\n- **A sneaky trap.** Symptom: v. prose: a race.\n\n## After\n' > "$R/AGENTS.md"
commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "bullets under Traps after the branch deleted the index rows and the file fail (base's index names the files)"
has "$out" "a new trap (A sneaky trap.) goes in the" "  pointing at the files"
# 2: a rules file that is no top-level trap file is refused, wherever it sits
R="$T/te18"; trapsrepo "$R"; mkdir -p "$R/.claude/rules/sub"
printf -- '---\npaths:\n- "modules/**"\n---\n\n- **A loose trap.** Symptom: v. prose: a race.\n' > "$R/.claude/rules/foo.md"
cp "$R/.claude/rules/foo.md" "$R/.claude/rules/sub/traps-x.md"
commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a new .md under .claude/rules/ that is no top-level trap file fails"
has "$out" "FAIL trap .claude/rules/foo.md: a new rule file" "  foo.md"
has "$out" "FAIL trap .claude/rules/sub/traps-x.md: a new rule file" "  and sub/traps-x.md"
# 3: a trap file with no paths: frontmatter, and one with no index row
R="$T/te19"; trapsrepo "$R"
printf -- '# Traps: n\n\n- **A bare file trap.** Symptom: v. prose: a race.\n' > "$R/.claude/rules/traps-n.md"
addrow "$R"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a trap file with no frontmatter fails"
has "$out" "FAIL trap .claude/rules/traps-n.md: no \`---\` frontmatter" "  naming it"
R="$T/te20"; trapsrepo "$R"
printf -- '---\npaths:\n- "modules/**"\n---\n\n# Traps: n\n\n- **An unlisted trap.** Symptom: v. prose: a race.\n' > "$R/.claude/rules/traps-n.md"
commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a trap file with no row in AGENTS.md's index fails"
has "$out" "FAIL trap .claude/rules/traps-n.md: no row in AGENTS.md's Traps index" "  naming it"
R="$T/te21"; trapsrepo "$R"
printf -- '---\npaths:\n---\n\n# Traps: n\n\n- **An unscoped trap.** Symptom: v. prose: a race.\n' > "$R/.claude/rules/traps-n.md"
addrow "$R"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a trap file whose paths: holds no entry fails"
has "$out" "names no non-empty \`paths:\` entry" "  saying why"
# an index row dropped while the file stays: the file is unchanged, the branch still fails
R="$T/te22"; trapsrepo "$R"
printf '# AGENTS\n\n## Traps\n\nThe traps live in files.\n\n## After\n' > "$R/AGENTS.md"
commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a branch that drops an index row fails on the file it left unchanged"
has "$out" "FAIL trap .claude/rules/traps-m.md: no row in AGENTS.md's Traps index" "  naming it"
# 4: a frontmatter that never closes does not hide the bullets above a later horizontal rule
R="$T/te23"; trapsrepo "$R"
printf -- '---\npaths:\n- "modules/**"\n\n# Traps: n\n\n- **An unclosed trap.** Symptom: v.\n\n---\n\nText.\n' > "$R/.claude/rules/traps-n.md"
addrow "$R"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a frontmatter that never closes fails"
has "$out" "FAIL trap .claude/rules/traps-n.md: the \`---\` frontmatter never closes" "  as a form problem"
has "$out" "a new trap (An unclosed trap.) names no" "  and its bullet above the later rule is still read"
hasnt "$out" 'a new trap ("modules' "  while its frontmatter's paths item is no bullet"
check "$(printf '%s\n' "$out" | grep -c '^FAIL')" 2 "  two FAIL lines, no more"
# the whole shape, closed and indexed, passes
R="$T/te24"; trapsrepo "$R"
printf -- '---\npaths:\n- "modules/**"\n---\n\n# Traps: n\n\n- **A fine trap.** Symptom: v. prose: a race.\n' > "$R/.claude/rules/traps-n.md"
addrow "$R"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a closed, scoped, indexed trap file with a prose: bullet passes"
# 1, the base's files alone: its AGENTS.md never names the files, yet the base holds one
R="$T/te25"; repo "$R"; mkdir -p "$R/.claude/rules"
printf -- '---\npaths:\n- "modules/**"\n---\n\n# Traps: m\n\n- **An old trap.** Symptom: x. Cause: y.\n' > "$R/.claude/rules/traps-m.md"
printf '# AGENTS\n\n## Traps\n\nThe traps live in files.\n\n## After\n' > "$R/AGENTS.md"
commit "$R"; publish "$R"
rm -f "$R/.claude/rules/traps-m.md"
printf '# AGENTS\n\n## Traps\n\n- **A base-file trap.** Symptom: v. prose: a race.\n\n## After\n' > "$R/AGENTS.md"
commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "bullets under Traps fail where the base holds a trap file its index text never named"
has "$out" "a new trap (A base-file trap.) goes in the" "  pointing at the files"
# a YAML comment in the frontmatter, and one after an item, close it as YAML does
R="$T/te26"; trapsrepo "$R"
printf -- '---\n# scoped to the modules\npaths:\n- "modules/**" # every module\n---\n\n# Traps: n\n\n- **A commented trap.** Symptom: v. prose: a race.\n' > "$R/.claude/rules/traps-n.md"
addrow "$R"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a frontmatter holding YAML comments closes and passes"
# a ` #` inside a quoted glob is no comment
R="$T/te26q"; trapsrepo "$R"
printf -- '---\npaths:\n- "docs/a #b/**"\n---\n\n# Traps: n\n\n- **A hashed trap.** Symptom: v. prose: a race.\n' > "$R/.claude/rules/traps-n.md"
addrow "$R"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a quoted glob holding ' #' passes"
# paths that name nothing: an empty flow list, an empty string, null, an item that is empty
for v in "paths: []" 'paths: ""' "paths: null" "paths: ~" 'paths:\n- ""'; do
  R="$T/te27-$(printf '%s' "$v" | cksum | cut -d' ' -f1)"; trapsrepo "$R"
  printf -- "---\n$v\n---\n\n# Traps: n\n\n- **An empty-paths trap.** Symptom: v. prose: a race.\n" > "$R/.claude/rules/traps-n.md"
  addrow "$R"; commit "$R"
  out=$(q "$R" --base auto); check "$?" 1 "a trap file whose frontmatter reads [$v] fails"
  has "$out" "names no non-empty \`paths:\` entry" "  saying why"
done
# 2: a stray file of plain bullets is refused too (the rule counts any `- ` line as a trap)
R="$T/te28"; trapsrepo "$R"
printf -- '---\npaths:\n- "docs/**"\n---\n\n# Notes\n\n- A sneaky race. Symptom: v. Cause: w.\n' > "$R/.claude/rules/notes.md"
commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a new rules file of plain-bullet traps fails"
has "$out" "FAIL trap .claude/rules/notes.md: a new rule file" "  naming it"
# a blank line inside a frontmatter fails as unclosed, on purpose
R="$T/te30"; trapsrepo "$R"
printf -- '---\npaths:\n- "modules/**"\n\n---\n\n# Traps: n\n\n- **A gapped trap.** Symptom: v. prose: a race.\n' > "$R/.claude/rules/traps-n.md"
addrow "$R"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a blank line inside a trap file's frontmatter fails"
has "$out" "FAIL trap .claude/rules/traps-n.md: the \`---\` frontmatter never closes (a blank line" "  saying why"
# a second paths key fails: parsers differ (some keep the last, some refuse the frontmatter)
R="$T/te31"; trapsrepo "$R"
printf -- '---\npaths: "modules/**"\npaths : []\n---\n\n# Traps: n\n\n- **A twice-keyed trap.** Symptom: v. prose: a race.\n' > "$R/.claude/rules/traps-n.md"
addrow "$R"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a duplicate paths key fails"
has "$out" "names \`paths:\` more than once" "  saying why"
# a value this reader cannot resolve (a block scalar, an anchor, a tag, a mapping, a complex key), an item on the
# key's line, a quote or a flow list left open, or a blank quoted value: each fails, saying why
te33() {
  R="$T/te33-$(printf '%s' "$1" | cksum | cut -d' ' -f1)"; trapsrepo "$R"
  printf -- "---\n$1\n---\n\n# Traps: n\n\n- **An indicated trap.** Symptom: v. prose: a race.\n" > "$R/.claude/rules/traps-n.md"
  addrow "$R"; commit "$R"
  out=$(q "$R" --base auto); check "$?" 1 "a trap file whose paths reads [$1] fails"
  has "$out" "$2" "  saying why"
}
for v in 'paths: |\n  modules/**' "paths: &a" "paths: !!seq" "paths: &g []" "paths: {}" "paths: ? x" 'paths:\n- {}'; do
  te33 "$v" "holds a YAML indicator"
done
te33 'paths: - "x"' "holds a list item on its own line"
te33 'paths: "modules/**' "holds a quote that does not close"
te33 'paths: ["modules/**"' "is a flow list that does not close"
te33 'paths: "  "' "names no non-empty \`paths:\` entry"
te33 'paths: false' "a boolean or a number to YAML"
te33 'paths:\n- 0' "a boolean or a number to YAML"
# no space after the colon: one plain string to YAML, no paths key
R="$T/te34"; trapsrepo "$R"
printf -- '---\npaths:"modules/**"\n---\n\n# Traps: n\n\n- **A glued trap.** Symptom: v. prose: a race.\n' > "$R/.claude/rules/traps-n.md"
addrow "$R"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "paths:\"…\" with no space after the colon fails"
has "$out" "names no non-empty \`paths:\` entry" "  saying why"
# a repo that keeps no trap files owns its .claude/rules/: a plain rules file passes there
R="$T/te32"; repo "$R"; mkdir -p "$R/.claude/rules"
printf -- '---\npaths:\n- "docs/**"\n---\n\n# Style\n\n- Write short sentences.\n' > "$R/.claude/rules/style.md"
commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a rules file in a repo with no trap files passes"
hasnt "$out" "FAIL trap" "  with no trap line"
# the branch that adds the repo's first trap file keeps them in files: a stray beside it fails (HEAD's tree decides)
R="$T/te35"; repo "$R"; mkdir -p "$R/.claude/rules"
printf -- '---\npaths:\n- "modules/**"\n---\n\n# Traps: m\n\n- **A first trap.** Symptom: x. prose: a race.\n' > "$R/.claude/rules/traps-m.md"
printf '# AGENTS\n\n## Traps\n\n| File | Loads with |\n| --- | --- |\n| `.claude/rules/traps-m.md` | `modules/**` |\n' > "$R/AGENTS.md"
printf -- '---\npaths:\n- "docs/**"\n---\n\n# Style\n\n- Write short sentences.\n' > "$R/.claude/rules/style.md"
commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a stray beside the repo's first trap file fails"
has "$out" "FAIL trap .claude/rules/style.md: a new rule file" "  naming it"
# an AGENTS.md Traps index alone (no trap file in either tree) keeps them in files too
R="$T/te36"; repo "$R"; mkdir -p "$R/.claude/rules"
printf '# AGENTS\n\n## Traps\n\n| File | Loads with |\n| --- | --- |\n| `.claude/rules/traps-m.md` | `modules/**` |\n' > "$R/AGENTS.md"
commit "$R"; publish "$R"
printf -- '---\npaths:\n- "docs/**"\n---\n\n# Style\n\n- Write short sentences.\n' > "$R/.claude/rules/style.md"
commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a stray where only the Traps index names trap files fails"
has "$out" "FAIL trap .claude/rules/style.md: a new rule file" "  naming it"
# an index row naming a file the tree lacks
R="$T/te29"; trapsrepo "$R"
addrow "$R"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "an index row naming a missing trap file fails"
has "$out" "FAIL trap .claude/rules/traps-n.md: AGENTS.md's Traps index names it, and the tree holds no such file" "  naming it"

echo "== --base auto: a pull request's merge commit, a shallow checkout, no origin/main"
R="$T/r13"; repo "$R"
printf '\n\ndef two():\n    try:\n        pass\n    except Exception:\n        return 1\n' >> "$R/modules/m/bin/tool.py"; commit "$R"
git -C "$R" checkout -q main && git -C "$R" merge -q --no-ff -m pr topic && git -C "$R" push -q origin main:pr-merge 2>/dev/null
# CI's shape: the merge commit checked out at depth 2, a shallow clone holding both parents
git clone -q --depth 2 --branch pr-merge "file://$T/origins/r13.git" "$T/pr2" 2>/dev/null
out=$(GITHUB_EVENT_NAME=pull_request GITHUB_SHA="$(git -C "$T/pr2" rev-parse HEAD)" q "$T/pr2" --base auto); check "$?" 1 "a pull request's merge commit (depth 2, as CI): the change since HEAD^1 is judged"
has "$out" "auto: a pull request's merge commit, its base HEAD^1" "  saying so"
has "$out" "FAIL broad-except rose by 1" "  and its rise fails"
git clone -q --depth 1 "file://$T/origins/r13.git" "$T/shallow" 2>/dev/null
printf '#!/usr/bin/env bash\n%s -i %s s/a/b/ f\n' "$SED" "''" > "$T/shallow/modules/m/bin/edit.sh"
git -C "$T/shallow" add -A && git -C "$T/shallow" commit -qm hit
out=$(q "$T/shallow" --base auto); check "$?" 1 "a shallow checkout: hard rules over the whole tree, which fail on a hit"
has "$out" "a shallow checkout (a push or the nightly at depth 1) has no base: hard rules only" "  saying so in one line"
hasnt "$out" "rose by" "  and no ratchet"
R="$T/r14"; mkdir -p "$R/modules/m"; printf 'x = 1\n' > "$R/modules/m/a.py"; printf '# AGENTS\n' > "$R/AGENTS.md"
git -C "$R" init -q && git -C "$R" add -A && git -C "$R" commit -qm only
out=$(q "$R" --base auto); check "$?" 0 "no origin/main: hard rules only, a clean tree passes"
has "$out" "auto: no origin/main to compare against" "  saying why"
out=$(q "$R" --base no-such-ref); check "$?" 2 "an explicit base that cannot be read: exit 2"
out=$(python3 "$QB" 2>&1); check "$?" 2 "no arguments: usage, exit 2"

echo "== the public twin: a published copy (no AGENTS.md) is judged by its tree, never its publish's diff"
R="$T/r16"; repo "$R"
git -C "$R" rm -q AGENTS.md && commit "$R" && git -C "$R" push -q origin topic:main 2>/dev/null && git -C "$R" fetch -q origin
git -C "$R" checkout -q -b publish
printf '\n\ndef two():\n    try:\n        pass\n    except Exception:\n        return 1\n' >> "$R/modules/m/bin/tool.py"; commit "$R"
git -C "$R" checkout -q topic && git -C "$R" merge -q --no-ff -m publish publish
out=$(GITHUB_EVENT_NAME=pull_request GITHUB_SHA="$(git -C "$R" rev-parse HEAD)" q "$R" --base auto); check "$?" 0 "a twin-shaped pull request: a publish's handlers are no rise"
has "$out" "a published copy (no AGENTS.md at HEAD)" "  saying why it runs the tree's hard rules"

echo "== the reviews' shapes: a copied marker, a path that became a directory, a shift, a renamed giant, a timeout"
R="$T/r17"; repo "$R"
printf '\n\ndef two():\n    try:\n        pass\n    except Exception:  # %s: broad-except a boundary the caller reads\n        return 1\n' "$CQ" >> "$R/modules/m/bin/tool.py"
commit "$R" && git -C "$R" push -q origin topic:main 2>/dev/null && git -C "$R" fetch -q origin
printf '\n\ndef three():\n    try:\n        pass\n    except Exception:  # %s: broad-except a boundary the caller reads\n        return 1\n' "$CQ" >> "$R/modules/m/bin/tool.py"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a marker copied beside an old one with the same words passes…"
check "$(printf '%s\n' "$out" | grep -c '^WAIVER modules/m/bin/tool.py:')" 1 "  …and prints as WAIVER, once"
R="$T/r18"; repo "$R"
printf 'x = 1\n' > "$R/modules/m/a"; commit "$R" && git -C "$R" push -q origin topic:main 2>/dev/null && git -C "$R" fetch -q origin
git -C "$R" rm -q modules/m/a && mkdir -p "$R/modules/m/a" && printf 'y = 1\n' > "$R/modules/m/a/b.py"
printf 'import subprocess\nsubprocess.run(["true"])\n' > "$R/modules/m/z.py"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a path that became a directory: the files read after it still count"
has "$out" "modules/m/z.py (0 -> 1)" "  the untimed call in z.py named"
R="$T/r19"; repo "$R"
printf '#!/usr/bin/env bash\nx=$((1<<n))  # %s: sed-i a shift line here\n%s -i %s s/a/b/ f\n' "$CQ" "$SED" "''" > "$R/modules/m/bin/shift.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a marker on an arithmetic shift covers no later line"
has "$out" "FAIL lint sed-i modules/m/bin/shift.sh:3" "  the hit after it named"
R="$T/r20"; repo "$R"
python3 -c 'import sys; open(sys.argv[1], "w").write("x = 1\n" * 3100)' "$R/modules/m/bin/big.py"
commit "$R" && git -C "$R" push -q origin topic:main 2>/dev/null && git -C "$R" fetch -q origin
git -C "$R" mv modules/m/bin/big.py modules/m/bin/big2.py; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a giant renamed is no new giant"
hasnt "$out" "new-giant" "  and says none"
R="$T/r21"; repo "$R"
out=$(cd "$R" && python3 -c 'import runpy, sys; sys.path.insert(0, sys.argv[1]); import qualitylib; qualitylib.GIT_TIMEOUT = 1e-6; tool = sys.argv[2]; sys.argv = ["quality", ".", "--base", "origin/main"]; runpy.run_path(tool, run_name="__main__")' "$B/../lib" "$QB" 2>&1); check "$?" 2 "a git read past its deadline: exit 2, never a finding"
has "$out" "quality: cannot read the change" "  saying so"

echo "== round 2's shapes: a path with one space, an unrelated deleted giant, a stray <<word, a subdirectory"
R="$T/r22"; repo "$R"
mkdir -p "$R/docs"; printf 'x\n' > "$R/docs/meeting notes.md"; printf 'x = 1\n' > "$R/modules/m/bin/a b.py"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a path with one space, added: read, never a crash"
git -C "$R" rm -q "docs/meeting notes.md" && commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "…and deleted"
R="$T/r23"; repo "$R"
mkdir -p "$R/modules/m/golden"; python3 -c 'import sys; open(sys.argv[1], "w").write("{}\n" * 3100)' "$R/modules/m/golden/big.json"
commit "$R" && git -C "$R" push -q origin topic:main 2>/dev/null && git -C "$R" fetch -q origin
git -C "$R" rm -q modules/m/golden/big.json
python3 -c 'import sys; open(sys.argv[1], "w").write("x = 1\n" * 3200)' "$R/modules/m/bin/grown.py"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a giant deleted elsewhere excuses no new giant"
has "$out" "FAIL new-giant modules/m/bin/grown.py" "  named"
R="$T/r24"; repo "$R"
printf '#!/usr/bin/env bash\necho "use a <<tag to open one"\ncat > f <<EOF  # %s: sed-i fixture text for a case\n%s -i %s s/a/b/ f\nEOF\n' "$CQ" "$SED" "''" > "$R/modules/m/tests/t.sh"
printf 'unset %s %s\n' CLAUDE_UNATTENDED REGATTA_UNATTENDED >> "$R/modules/m/tests/t.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a stray <<word opens nothing: a later heredoc's opener still marks its body"
printf '#!/usr/bin/env bash\necho "run python3 <<NOPE to start one"\npython3 - <<%s\nimport re\nprint(re.split("a", "b", 1))\nPYX\n' "'PYX'" > "$R/modules/m/bin/py.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "…and a Python heredoc after one is still parsed"
has "$out" "FAIL lint maxsplit modules/m/bin/py.sh:5" "  its maxsplit named"
R="$T/r25"; repo "$R"
printf '#!/usr/bin/env bash\n%s -i %s s/a/b/ f\n' "$SED" "''" > "$R/modules/m/bin/edit.sh"; commit "$R"
out=$(cd "$R/modules" && python3 "$QB" . --whole 2>&1); check "$?" 1 "--whole from a subdirectory reads the whole checkout"

echo "== round 3's shapes: a quoted <<TAG, a move that leaves a shim, a missing root, no checkout"
R="$T/r26"; repo "$R"
printf '#!/usr/bin/env bash\necho "run python3 <<PY to start one"\npython3 - <<%s\nimport re\nprint(re.split("a", "b", 1))\nPY\n' "'PY'" > "$R/modules/m/bin/q.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a quoted <<TAG pairs with nothing: the real Python heredoc after it is parsed"
has "$out" "FAIL lint maxsplit modules/m/bin/q.sh:5" "  its maxsplit named"
R="$T/r27"; repo "$R"
printf '#!/usr/bin/env bash\nv="$(printf %s)"\ncat > f <<EOF  # %s: sed-i fixture text for a case\n%s -i %s s/a/b/ f\nEOF\n' "'cat > .env <<EOF\\nX=1\\nEOF'" "$CQ" "$SED" "''" > "$R/modules/m/bin/w.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a quoted <<EOF above a marked fixture: the fixture's own opener marks its body"
R="$T/r28"; repo "$R"
python3 -c 'import sys; open(sys.argv[1], "w").write("x = 1\n" * 3100)' "$R/modules/m/bin/big.py"
commit "$R" && publish "$R"
git -C "$R" mv modules/m/bin/big.py modules/m/bin/big_core.py && printf 'from big_core import *\n' > "$R/modules/m/bin/big.py"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a giant moved with a shim left at its old path is no new giant"
out=$(python3 "$QB" "$T/no-such-dir" --base auto 2>&1); check "$?" 2 "a root that does not exist: exit 2, never a pass"
mkdir -p "$T/plain/modules/m"; printf '#!/usr/bin/env bash\n%s -i %s s/a/b/ f\n' "$SED" "''" > "$T/plain/modules/m/e.sh"
out=$(q "$T/plain" --base auto); check "$?" 1 "no git checkout: the tree's hard rules, which fail a hit"
has "$out" "auto: not a git checkout" "  saying so"

echo "== ruff (S3): over every Python file under modules/, in both modes"
R="$T/s1"; repo "$R"
printf 'def f():\n    x = 1  # RUFF_HIT\n' > "$R/modules/m/bin/r.py"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a ruff hit in a changed file fails"
has "$out" "FAIL ruff modules/m/bin/r.py:2: F841 Local variable" "  naming file, line and code"
publish "$R"; printf 'y = 2\n' > "$R/modules/m/bin/other.py"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "  ruff reads the whole tree, the unchanged file's hit too"
out=$(q "$R" --whole); check "$?" 1 "  and --whole fails on it"
R="$T/s2"; repo "$R"
printf 'y = 2\n' > "$R/modules/m/bin/clean.py"; printf '#!/usr/bin/env python3\nz = 3\n' > "$R/modules/m/bin/tool2"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a clean run passes"
has "$out" "ruff 3 files, 0 hits" "  counting every Python file under modules/, an extension-less one by its #! line"
printf 'x = 1  # RUFF_HIT\n' > "$R/notes.py"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "  a Python file outside modules/ is not ruff's"
out=$(PATH="$NOPATH" LINUX_TOOLS=1 q "$R" --base auto); check "$?" 1 "no ruff where linux-tools.sh ran (LINUX_TOOLS=1): fails"
has "$out" "FAIL ruff: no ruff in $T/no-tools or on PATH, where linux-tools.sh ran" "  saying where it looked"
out=$(PATH="$NOPATH" q "$R" --base auto); check "$?" 0 "no ruff anywhere else (a Mac, a Linux session host): passes…"
has "$out" "SKIP ruff: no ruff in" "  …printing SKIP ruff"
mkdir -p "$T/fakehome"; printf '%s\n' "$NOPATH" > "$T/fakehome/.linux-path"
out=$(HOME="$T/fakehome" PATH="$NOPATH" q "$R" --base auto); check "$?" 0 "  a .linux-path in HOME alone is no LINUX_TOOLS: still SKIP"
out=$(PATH="$NOPATH" LINUX_TOOLS=1 q "$R" --whole); check "$?" 1 "  --whole with LINUX_TOOLS=1 fails without it too"
out=$(PATH="$NOPATH" LINUX_TOOLS=0 q "$R" --base auto); check "$?" 0 "  LINUX_TOOLS other than 1: SKIP"
RV=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["tools"]["ruff"]["version"])' "$B/../settings/tools.json")
mkdir -p "$T/tooldir/ruff-$RV"
printf '#!/bin/sh\nRUFF_STUB_WORD=y exec "%s" "$@"\n' "$T/stub/ruff" > "$T/tooldir/ruff-$RV/ruff"; chmod +x "$T/tooldir/ruff-$RV/ruff"
out=$(QUALITY_TOOLS="$T/tooldir" q "$R" --base auto); check "$?" 1 "the tool dir's pinned copy is found before PATH's"
has "$out" "FAIL ruff modules/m/bin/clean.py:1:" "  its hit named"
out=$(REGATTA_CONFIG="$T/cfg2" QUALITY_TOOLS= q "$R" --base auto); check "$?" 0 "  QUALITY_TOOLS unset: the config dir's tools/, here empty, then PATH"
mkdir -p "$T/cfg3/tools"; cp -R "$T/tooldir/ruff-$RV" "$T/cfg3/tools/"
out=$(REGATTA_CONFIG="$T/cfg3" QUALITY_TOOLS= q "$R" --base auto); check "$?" 1 "  …and a copy there is found first"
TL='~'; mkdir -p "$T/tildehome/.config/regatta/tools"; cp -R "$T/tooldir/ruff-$RV" "$T/tildehome/.config/regatta/tools/"
out=$(HOME="$T/tildehome" REGATTA_CONFIG="$TL/.config/regatta" QUALITY_TOOLS= q "$R" --base auto); check "$?" 1 "  a literal ~ in REGATTA_CONFIG reads against HOME, as the core's readers do"
out=$(HOME="$T/tildehome" QUALITY_TOOLS="$TL/.config/regatta/tools" q "$R" --base auto); check "$?" 1 "  a literal ~ in QUALITY_TOOLS the same"

echo "== shellcheck (S3): a ratchet on the change's shell files"
R="$T/s3"; repo "$R"
printf '#!/usr/bin/env bash\ntrue; echo $?  # SC_HIT\n' > "$R/modules/m/bin/old.sh"; commit "$R" && publish "$R"
printf '#!/usr/bin/env bash\ntrue; echo $?  # SC_HIT\necho more\n' > "$R/modules/m/bin/old.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a file holding a finding, edited elsewhere: no rise, passes"
has "$out" "shellcheck 1 files, 1 errors and SC2319 at HEAD (1 at the base of the 1 that hold any)" "  counted at both ends"
printf 'f() { [ -f x ]; echo $?; }  # SC_HIT\nwarn $x  # SC_WARN\n' >> "$R/modules/m/bin/old.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "one more SC2319: fails"
has "$out" "FAIL shellcheck modules/m/bin/old.sh: SC2319 rose 1 -> 2 (4: SC2319 warning" "  naming the new one's line, never the old one's"
hasnt "$out" "SC2086" "  a plain warning is not counted"
printf '#!/usr/bin/env bash\nif [ x ]  # SC_ERR\n' > "$R/modules/m/tests/new.sh"; commit "$R"
out=$(q "$R" --base auto)
has "$out" "FAIL shellcheck modules/m/tests/new.sh: SC1073 rose 0 -> 1" "a new file's error: from 0"
R="$T/s4"; repo "$R"
printf '#!/usr/bin/env bash\ntrue; echo $?  # SC_HIT\n' > "$R/modules/m/bin/a.sh"; commit "$R" && publish "$R"
git -C "$R" mv modules/m/bin/a.sh modules/m/bin/b.sh; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a renamed file keeps its source's findings as its base"
mkdir -p "$R/tools"; printf '#!/usr/bin/env bash\n# shellcheck disable=SC2086\ntrue; echo $?  # SC_HIT\n' > "$R/tools/in.sh"; commit "$R" && publish "$R"
git -C "$R" mv tools/in.sh modules/m/bin/in.sh; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "  a file moved in from outside modules/: its source is still its base, its old directive no new marker"
R="$T/s4py"; repo "$R"; mkdir -p "$R/tools"
printf 'import subprocess\ntry:\n    subprocess.run(["true"])\nexcept Exception:\n    pass\n' > "$R/tools/t.py"; commit "$R" && publish "$R"
git -C "$R" mv tools/t.py modules/m/bin/t.py; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "  a .py moved in from outside modules/: its source's handlers and calls are its base, no rise"
printf '#!/usr/bin/env bash\necho ok\n' > "$R/modules/m/bin/c.sh"; commit "$R"
mkdir -p "$T/ruff-only"; cp "$T/stub/ruff" "$T/ruff-only/"
out=$(PATH="$T/ruff-only:$T/min" LINUX_TOOLS=1 q "$R" --base auto); check "$?" 1 "no shellcheck where linux-tools.sh ran, a shell file changed: fails"
has "$out" "FAIL shellcheck: no shellcheck in" "  saying so"
out=$(PATH="$T/ruff-only:$T/min" q "$R" --base auto)
has "$out" "SKIP shellcheck: no shellcheck in" "no shellcheck anywhere else: SKIP shellcheck"
hasnt "$out" "FAIL shellcheck" "  and no shellcheck finding"
R="$T/s5"; repo "$R"
printf 'x = 1\n' > "$R/modules/m/bin/only.py"; commit "$R"
out=$(PATH="$T/ruff-only:$T/min" LINUX_TOOLS=1 q "$R" --base auto); check "$?" 0 "no shell file changed: shellcheck is not needed, even with LINUX_TOOLS=1"
has "$out" "shellcheck: no shell file changed" "  saying so"

echo "== --whole --base auto: the Linux share's call reaches shellcheck's ratchet"
R="$T/s6"; repo "$R"
printf '#!/usr/bin/env bash\ntrue; echo $?  # SC_HIT\n' > "$R/modules/m/bin/w.sh"; commit "$R"
out=$(q "$R" --whole --base auto); check "$?" 1 "--whole --base auto: the change's new finding fails"
has "$out" "quality: --whole; shellcheck's ratchet: auto: a session's base, origin/main" "  saying which base"
out=$(q "$R" --whole); check "$?" 0 "--whole alone judges no change"
git clone -q --depth 1 "file://$T/origins/s6.git" "$T/s6-shallow" 2>/dev/null
out=$(q "$T/s6-shallow" --whole --base auto); check "$?" 0 "  a shallow checkout: no base, no ratchet"
has "$out" "shellcheck's ratchet: auto: a shallow checkout" "  saying why"

echo "== --shellcheck-all: the tree, reported by file, never failed"
out=$(q "$R" --whole --shellcheck-all); check "$?" 0 "a finding in the tree passes"
has "$out" "SHELLCHECK modules/m/bin/w.sh:2: SC2319 warning" "  and is printed"
has "$out" "shellcheck-all 2 files, 1 findings (SC2319 1)" "  counted by code"
out=$(PATH="$T/ruff-only:$T/min" LINUX_TOOLS=1 q "$R" --whole --shellcheck-all); check "$?" 1 "  no shellcheck with LINUX_TOOLS=1: fails"

# Run the core suite's actual reporting statements and check helper, without running its other cases.
# Both slice boundaries are required, and even this small block runs under a scratch HOME (AGENTS.md's Traps).
core_quality_report() {
  python3 - "$B/../../regatta/tests/check.sh" "$1" "$2" "$T" <<'PY'
import os, shlex, subprocess, sys, tempfile
from pathlib import Path
lines = Path(sys.argv[1]).read_text().splitlines()
start = next(i for i, line in enumerate(lines) if line.startswith('  check "$r" 0 "quality --whole --base auto:'))
end = next(i for i in range(start + 1, len(lines)) if lines[i].startswith('  # the call proved:'))
# check() is the core's own, or the shared suite library's it sources (code-quality S6); the library is sourced
# whole, since its check calls its broke (issue [suite-local-helpers])
suite_lib = Path(sys.argv[1]).parent / "lib" / "suite.sh"
own = [line for line in lines if line.startswith('check() { ')]
check_fn = own[0] if own else ". %s" % shlex.quote(str(suite_lib))
script = 'set -u\nfails=0\nout=$QUALITY_REPORT_OUTPUT\nr=$QUALITY_REPORT_STATUS\n' + check_fn + '\n'
script += '\n'.join(lines[start:end]) + '\nexit "$fails"\n'
with tempfile.TemporaryDirectory(prefix="quality-report-", dir=sys.argv[4]) as scratch:
    env = dict(os.environ, HOME=scratch, REGATTA_CONFIG=scratch,
               QUALITY_REPORT_OUTPUT=sys.argv[2], QUALITY_REPORT_STATUS=sys.argv[3])
    result = subprocess.run(["/bin/bash", "-c", script], env=env, timeout=15)
sys.exit(result.returncode)
PY
}

echo "== shellcheck: bounded extended analysis and a visible retry after SIGKILL"
R="$T/sc-oom"; repo "$R"
SCREL="modules/m/bin/killed.sh"
printf '#!/usr/bin/env bash\ntrue # SC_KILL\n' > "$R/$SCREL"; commit "$R"
out=$(SC_STUB_OOM_LOG="$T/sc-oom-kill.log" q "$R" --base auto); check "$?" 0 "a killed extended pass retries successfully"
has "$out" "WAIVER shellcheck $SCREL:" "  names the file for the landing review"
has "$out" "killed by SIGKILL" "  names the reason"
has "$out" "--extended-analysis=false (SC2319 unavailable)" "  says which analysis was unavailable"
if [ "$(uname -s)" = Linux ] && [ -r /proc/self/oom_score_adj ]; then
  has "$(cat "$T/sc-oom-kill.log")" "killed.sh True 1000" "  the killed extended shellcheck child carried oom_score_adj=1000"
  has "$(cat "$T/sc-oom-kill.log")" "killed.sh False 1000" "  and its basic fallback retry carried oom_score_adj=1000 too"
fi
out=$(q "$R" --whole --base auto); r=$?; check "$r" 0 "the core suite's --whole --base auto call retries too"
has "$out" "WAIVER shellcheck $SCREL:" "  keeps the notice in --whole"
reported=$(core_quality_report "$out" "$r"); check "$?" 0 "the core suite reports the successful quality result"
has "$reported" "WAIVER shellcheck $SCREL:" "  the core's CI output retains the fallback and affected file on success"
out=$(q "$R" --whole --shellcheck-all); check "$?" 0 "the advisory tree scan uses the same fallback"
has "$out" "WAIVER shellcheck $SCREL:" "  advisory mode also names the file"
printf '#!/usr/bin/env bash\ntrue # SC_KILL SC_ERR\n' > "$R/$SCREL"; commit "$R"
out=$(q "$R" --base auto); r=$?; check "$r" 1 "a real error from the basic retry still fails"
has "$out" "FAIL shellcheck $SCREL: SC1073 rose 0 -> 1" "  the retry's error is counted"
reported=$(core_quality_report "$out" "$r"); check "$?" 1 "the core suite counts a quality lint failure"
has "$reported" "WAIVER shellcheck $SCREL:" "  the core's CI output retains the fallback and affected file on exit 1"
has "$reported" "FAIL shellcheck $SCREL: SC1073 rose 0 -> 1" "  the core still prints lint failures"
printf '#!/usr/bin/env bash\ntrue # SC_KILL\n' > "$R/$SCREL"
printf '#!/usr/bin/env bash\ntrue # SC_HIT\n' > "$R/modules/m/bin/other.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "another file's SC2319 still fails beside a fallback"
has "$out" "FAIL shellcheck modules/m/bin/other.sh: SC2319 rose 0 -> 1" "  the fallback stays per file"
rm "$R/modules/m/bin/other.sh"
printf '#!/usr/bin/env bash\ntrue # SC_KILL_ALWAYS\n' > "$R/$SCREL"; commit "$R"
out=$(q "$R" --base auto); r=$?; check "$r" 2 "a basic retry that is killed cannot judge the change"
has "$out" "WAIVER shellcheck $SCREL:" "  the retry notice survives the failure"
has "$out" "shellcheck on $SCREL exited -9" "  even complete JSON from the killed retry is refused"
reported=$(core_quality_report "$out" "$r"); check "$?" 1 "the core suite counts a quality tool failure"
has "$reported" "WAIVER shellcheck $SCREL:" "  the core's CI output retains the fallback and affected file on exit 2"
for word in SC_TERM SC_BAD_EXIT SC_BAD_JSON; do
  printf '#!/usr/bin/env bash\ntrue # %s\n' "$word" > "$R/$SCREL"; commit "$R"
  out=$(q "$R" --base auto); check "$?" 2 "$word is a tool failure, never a clean lint result"
  hasnt "$out" "WAIVER shellcheck" "  no fallback on an unrelated failure"
done

echo "== shellcheck: HEAD and base use the same analysis mode"
R="$T/sc-pair"; repo "$R"
printf '#!/usr/bin/env bash\ntrue # SC_KILL SC_ERR SC_HIT SC_BASE\n' > "$R/$SCREL"; commit "$R" && publish "$R"
printf '#!/usr/bin/env bash\ntrue # SC_ERR SC_HIT\n' > "$R/$SCREL"; commit "$R"
out=$(SC_STUB_LOG="$T/sc-pair.log" q "$R" --base auto); check "$?" 0 "a killed base reruns HEAD in basic mode, avoiding a false SC2319 rise"
has "$out" "WAIVER shellcheck $SCREL:" "  a base fallback is visible"
has "$out" "shellcheck 1 files, 1 errors and SC2319 at HEAD (1 at the base" "  both sides' basic errors still count"
has "$(cat "$T/sc-pair.log")" "killed.sh False head" "  HEAD was read again without extended analysis"
printf '#!/usr/bin/env bash\ntrue # SC_ERR SC_HIT SC_BASE\n' > "$R/$SCREL"; commit "$R" && publish "$R"
printf '#!/usr/bin/env bash\ntrue # SC_KILL SC_ERR SC_HIT\n' > "$R/$SCREL"; commit "$R"
out=$(SC_STUB_LOG="$T/sc-head.log" q "$R" --base auto); check "$?" 0 "a killed HEAD compares its basic errors with the base's basic errors"
has "$(cat "$T/sc-head.log")" "killed.sh False base" "  the base inherits HEAD's basic mode"
hasnt "$(cat "$T/sc-head.log")" "killed.sh True base" "  no extended base read after HEAD fell back"
printf 'true # SC_ERR\n' >> "$R/$SCREL"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a new basic error still fails against an existing basic error"
has "$out" "SC1073 rose 1 -> 2" "  no unchanged finding can excuse a new one"

echo "== shellcheck: large inputs avoid the expensive pass on both sides"
R="$T/sc-size"; repo "$R"
printf '#!/usr/bin/env bash\ntrue # SC_ERR\n' > "$R/$SCREL"; commit "$R" && publish "$R"
python3 - "$R/$SCREL" <<'PY'
import sys
with open(sys.argv[1], "a") as f:
    f.write("# " + "x" * (256 * 1024) + "\n")
PY
commit "$R"
out=$(SC_STUB_LOG="$T/sc-size.log" q "$R" --base auto); check "$?" 0 "a large HEAD compares unchanged errors without extended analysis"
has "$out" "WAIVER shellcheck $SCREL: HEAD or base exceeds the 262144-byte" "  the size limit and file are visible"
hasnt "$(cat "$T/sc-size.log")" " True " "  neither side starts extended analysis"
out=$(SC_STUB_LOG="$T/sc-size-all.log" q "$R" --whole --shellcheck-all); check "$?" 0 "the advisory scan also bounds extended input"
has "$out" "checking with --extended-analysis=false" "  and prints its fallback"
has "$out" "SHELLCHECK $SCREL:2: SC1073 error" "  its real errors remain in the advisory report"
publish "$R"
printf '#!/usr/bin/env bash\ntrue # SC_ERR\n' > "$R/$SCREL"; commit "$R"
out=$(SC_STUB_LOG="$T/sc-size-base.log" q "$R" --base auto); check "$?" 0 "a large base selects basic analysis for the small HEAD too"
hasnt "$(cat "$T/sc-size-base.log")" " True " "  no extended pass at either end of a size boundary"
printf 'true # SC_ERR\n' >> "$R/$SCREL"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a new error in a size-limited comparison fails"
has "$out" "SC1073 rose 1 -> 2" "  the size limit never excuses a real error"

echo "== shellcheck: Linux child raises oom_score_adj before exec, macOS unchanged"
out=$(python3 - "$B/../lib" "$T/stub/shellcheck" "$T" <<'PY'
import os, sys, unittest.mock
sys.path.insert(0, sys.argv[1])
import qualitylib as Q

stub, root = sys.argv[2], sys.argv[3]
# macOS (and any non-Linux platform) leaves the argv untouched
with unittest.mock.patch.object(Q.sys, "platform", "darwin"):
    plain = [stub, "-f", "json1", "-S", "warning"]
    assert Q._shellcheck_cmd(plain) == plain, Q._shellcheck_cmd(plain)

# Linux wrapper writes 1000 to SC_OOM_ADJ_PATH and ignores write failures, even under PATH=/nonexistent
direct = os.path.join(root, "sc-direct")
with open(stub, encoding="utf-8") as fh:
    body = fh.read().split("\n", 1)[1]
with open(direct, "w", encoding="utf-8") as fh:
    fh.write("#!%s\n%s" % (sys.executable, body))
os.chmod(direct, 0o755)
adj_file = os.path.join(root, "oom-adj-target")
ro_file = os.path.join(root, "oom-adj-ro")
open(ro_file, "w", encoding="utf-8").close()
os.chmod(ro_file, 0o444)
missing_file = os.path.join(root, "no-such-dir", "oom_score_adj")
with unittest.mock.patch.object(Q.sys, "platform", "linux"):
    with unittest.mock.patch.object(Q, "SC_OOM_ADJ_PATH", adj_file), \
         unittest.mock.patch.dict(os.environ, {"PATH": "/nonexistent"}):
        hits, ext = Q.shellcheck_hits(direct, "modules/m/bin/a.sh", "#!/usr/bin/env bash\ntrue # SC_ERR\n")
        assert ext and len(hits) == 1 and hits[0][1].startswith("SC1073 "), (hits, ext)
        assert open(adj_file, encoding="utf-8").read().strip() == "1000"
    for bad in (missing_file, ro_file, root):
        with unittest.mock.patch.object(Q, "SC_OOM_ADJ_PATH", bad):
            hits, ext = Q.shellcheck_hits(direct, "modules/m/bin/a.sh", "#!/usr/bin/env bash\ntrue # SC_ERR\n")
            assert ext and len(hits) == 1 and hits[0][1].startswith("SC1073 "), (bad, hits, ext)

# On real Linux, prove the child gets 1000 while this parent keeps its original oom_score_adj
if sys.platform.startswith("linux") and os.path.isfile("/proc/self/oom_score_adj"):
    parent_before = open("/proc/self/oom_score_adj", encoding="utf-8").read().strip()
    log1 = os.path.join(root, "real-oom-1.log")
    with unittest.mock.patch.dict(os.environ, {"SC_STUB_OOM_LOG": log1}):
        hits, ext = Q.shellcheck_hits(stub, "modules/m/bin/ok.sh", "#!/usr/bin/env bash\ntrue\n")
        assert hits == [] and ext is True
    assert open(log1, encoding="utf-8").read().strip() == "ok.sh True 1000"
    assert open("/proc/self/oom_score_adj", encoding="utf-8").read().strip() == parent_before
    log2 = os.path.join(root, "real-oom-2.log")
    with unittest.mock.patch.object(Q, "SC_OOM_ADJ_PATH", missing_file), \
         unittest.mock.patch.dict(os.environ, {"SC_STUB_OOM_LOG": log2}):
        hits, ext = Q.shellcheck_hits(stub, "modules/m/bin/ok.sh", "#!/usr/bin/env bash\ntrue\n")
        assert hits == [] and ext is True
    assert open(log2, encoding="utf-8").read().strip() == "ok.sh True %s" % parent_before
    assert open("/proc/self/oom_score_adj", encoding="utf-8").read().strip() == parent_before
print("ok")
PY
)
check "$out" "ok" "shellcheck raises oom_score_adj=1000 in the Linux child alone, ignores write failures, and leaves macOS unchanged"

echo "== a new noqa or shellcheck directive: WAIVER with a reason, FAIL without"
R="$T/s7"; repo "$R"
printf 'def f():\n    x = 1  # %s: F841 the debugger reads it\n' "$NQ" > "$R/modules/m/bin/n.py"
printf '#!/usr/bin/env bash\n# %s=SC2319 # the status is read on purpose\ntrue\n' "$SCD" > "$R/modules/m/bin/d.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "each with a reason passes"
has "$out" "WAIVER modules/m/bin/n.py:2 $NQ: F841 the debugger reads it" "  the noqa printed for the landing review"
has "$out" "WAIVER modules/m/bin/d.sh:2 $SCD=SC2319 the status is read on purpose" "  the shellcheck directive too"
printf 'import os  # %s: E402\ny = 1  # %s: F841\n' "$NQ" "$NQ" > "$R/modules/m/bin/m.py"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a noqa naming ruff's select with no reason fails"
has "$out" "FAIL waiver modules/m/bin/m.py:2: $NQ: F841 — say why" "  named"
hasnt "$out" "m.py:1" "  a noqa for a code outside the select is not the gate's"

echo "== --fetch-tools and sync.py's fetch: by sum, from file:// fixtures"
mkdir -p "$T/rel"
python3 - "$T/rel" <<'EOF'
import hashlib, io, json, os, sys, tarfile
d = sys.argv[1]
def pack(name, member):
    path = os.path.join(d, name)
    with tarfile.open(path, "w:gz") as tf:
        data = b"#!/bin/sh\necho stand-in\n"
        info = tarfile.TarInfo(member)
        info.size, info.mode = len(data), 0o755
        tf.addfile(info, io.BytesIO(data))
    return "file://" + path, hashlib.sha256(open(path, "rb").read()).hexdigest()
ru, rs = pack("ruff.tar.gz", "ruff-x/ruff")
su, ss = pack("sc.tar.gz", "sc-x/shellcheck")
plat = lambda u, h: {k: {"url": u, "sha256": h} for k in ("darwin-arm64", "darwin-x86_64", "linux-arm64", "linux-x86_64")}
good = {"tools": {"ruff": {"version": "1.0", "sync": ["darwin", "linux"], "assets": plat(ru, rs)},
                  "shellcheck": {"version": "2.0", "sync": ["linux"], "assets": plat(su, ss)}}}
json.dump(good, open(os.path.join(d, "good.json"), "w"))
bad = json.loads(json.dumps(good))
for a in bad["tools"]["ruff"]["assets"].values():
    a["sha256"] = "0" * 64
json.dump(bad, open(os.path.join(d, "bad.json"), "w"))
EOF
out=$(QUALITY_TOOLS_JSON="$T/rel/good.json" python3 "$QB" --fetch-tools "$T/ft" 2>&1); check "$?" 0 "--fetch-tools: every tool fetched"
check "$out" "$T/ft/ruff-1.0
$T/ft/shellcheck-2.0" "  each one's folder printed, for a PATH"
check "$("$T/ft/ruff-1.0/ruff")" "stand-in" "  the member unpacked, executable"
out=$(QUALITY_TOOLS_JSON="$T/rel/bad.json" python3 "$QB" --fetch-tools "$T/ft2" ruff 2>&1); check "$?" 1 "a sum that differs: exit 1"
has "$out" "tools.json pins 0000" "  saying both sums"
check "$(ls -A "$T/ft2" 2>/dev/null)" "" "  and nothing left at the pinned path, nor beside it"
out=$(QUALITY_TOOLS_JSON="$T/rel/good.json" QUALITY_OS=plan9 python3 "$QB" --fetch-tools "$T/ft3" ruff 2>&1); check "$?" 1 "a platform with no asset: exit 1"
has "$out" "no asset for plan9-" "  named"
QUALITY_TOOLS_JSON="$T/rel/good.json" python3 "$QB" --fetch-tools "$T/ft" ruff >/dev/null 2>&1 && check "$(ls -A "$T/ft" | tr '\n' ' ')" "ruff-1.0 shellcheck-2.0 " "a second fetch keeps the whole first one, nothing beside it"
sy() { (cd "$T" && QUALITY_TOOLS_JSON="$T/rel/$1" REGATTA_CONFIG="$T/sycfg" QUALITY_TOOLS= QUALITY_OS="$2" REGATTA_TOOLS_FETCH="${3-inline}" \
  python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import sync; sync.spawn_tools(); print(sync.tools_notes())' "$B/../hooks" 2>&1); }
out=$(sy good.json darwin); check "$out" "[]" "sync.py on a Mac: fetched, nothing to say"
check "$(ls "$T/sycfg/tools" | tr '\n' ' ')" "ruff-1.0 " "  ruff only (shellcheck's sync names Linux alone), in the config dir's tools/"
mkdir -p "$T/sycfg/tools/ruff-0.9"; out=$(sy good.json linux); check "$(ls "$T/sycfg/tools" | tr '\n' ' ')" "ruff-0.9 ruff-1.0 shellcheck-2.0 " "on Linux: shellcheck too; a ruff already whole is not fetched again"
rm -rf "$T/sycfg"; mkdir -p "$T/sycfg/tools/ruff-0.9"
out=$(sy good.json darwin); check "$(ls "$T/sycfg/tools" | tr '\n' ' ')" "ruff-1.0 " "  a fetch drops the tool's other versions"
rm -rf "$T/sycfg"
out=$(sy bad.json darwin); has "$out" "quality tools: ✗ ruff 1.0 not fetched:" "a failed fetch: one line at the next start…"
check "$(sy bad.json darwin)" "[]" "  …said once"
rm -rf "$T/sycfg"
out=$(CLAUDE_HOOK_NO_GITHUB=1 sy good.json darwin); check "$(ls -A "$T/sycfg/tools" 2>/dev/null)" "" "hooks kept offline: nothing fetched"
out=$(sy good.json darwin off); check "$(ls -A "$T/sycfg/tools" 2>/dev/null)" "" "REGATTA_TOOLS_FETCH=off: nothing fetched"
due() { python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import sync; print(sync.fetch_due(sys.argv[2]))' "$B/../hooks" "$1" 2>&1; }
check "$(due "$T/duecfg")" "True" "a detached fetch: due when none started, and the start stamped"
check "$(due "$T/duecfg")" "False" "  not again within the hour (a failing or running fetch is not forked at every start)"
touch -t 202001010000 "$T/duecfg/fetch-started"
check "$(due "$T/duecfg")" "True" "  due again once the stamp is an hour old"
want() { (cd "$T" && REGATTA_CONFIG="$T/wantcfg" QUALITY_TOOLS= QUALITY_OS="$1" python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import sync; print(sync.tools_wanted()[2])' "$B/../hooks" 2>&1); }
check "$(want darwin)" "['ruff']" "the real tools.json: a Mac's session start fetches ruff alone"
check "$(want linux)" "[]" "  a Linux session host nothing (its quality prints SKIP; linux-tools.sh fetches in CI)"

echo "== a noqa reason that opens with a step's name keeps it"
R="$T/r9n"; repo "$R"
printf 'def f():\n    x = 1  # %s: F841 S1 keeps the name\n' "$NQ" > "$R/modules/m/bin/n2.py"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a reason starting S1 is three words, not a code and two"
has "$out" "WAIVER modules/m/bin/n2.py:2 $NQ: F841 S1 keeps the name" "  printed whole, S1 in the reason"
printf 'import os\n\n\ndef g(a=os.getcwd()):  # %s: F841 S1 B008 binds it here\n    return a\n' "$NQ" > "$R/modules/m/bin/n3.py"; commit "$R"
out=$(q "$R" --base auto); has "$out" "WAIVER modules/m/bin/n3.py:4 $NQ: F841,S1,B008 binds it here" "a select code after a step's name stays a code"
printf 'def f():\n    x = 1  # %s: F841 S1 — ok\n' "$NQ" > "$R/modules/m/bin/n4.py"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a dash is no word: two words fail"

echo "== round 1's shapes: a head that merged main, a rename's markers, every noqa form, a code's own rise, YAML openers"
R="$T/s8"; repo "$R"
printf '\n\ndef two():\n    try:\n        pass\n    except Exception:\n        return 1\n' >> "$R/modules/m/bin/tool.py"; commit "$R"
git -C "$R" checkout -q main && printf 'x\n' > "$R/README.md" && commit "$R" && git -C "$R" push -q origin main 2>/dev/null && git -C "$R" fetch -q origin
git -C "$R" checkout -q topic && git -C "$R" merge -q --no-ff -m "merge main" main
out=$(GITHUB_EVENT_NAME=pull_request GITHUB_SHA=0123abc q "$R" --base auto); check "$?" 1 "a head checkout whose tip merged main in (GITHUB_SHA another commit): judged since origin/main"
has "$out" "FAIL broad-except rose by 1" "  the branch's own rise named"
hasnt "$out" "its base HEAD^1" "  never HEAD^1, main's side"
# a head checkout of a pull request into another branch: GITHUB_BASE_REF names its base, whose own rise is not the change's
R="$T/s8b"; repo "$R"
printf '\n\ndef two():\n    try:\n        pass\n    except Exception:\n        return 1\n' >> "$R/modules/m/bin/tool.py"; commit "$R"
git -C "$R" push -q origin topic:parent 2>/dev/null && git -C "$R" fetch -q origin
printf 'x\n' > "$R/README.md"; commit "$R"
out=$(GITHUB_EVENT_NAME=pull_request GITHUB_SHA=0123abc GITHUB_BASE_REF=parent q "$R" --base auto); check "$?" 0 "a head checkout into another branch: judged since origin/<its base>"
has "$out" "its base origin/parent" "  naming it"
out=$(GITHUB_EVENT_NAME=pull_request GITHUB_SHA=0123abc GITHUB_BASE_REF=main q "$R" --base auto); check "$?" 1 "  into main: since origin/main, the parent's rise counted"
R="$T/s9"; repo "$R"
printf '#!/usr/bin/env bash\n# %s=SC2086\necho $x  # %s: sed-i a reason long enough\n' "$SCD" "$CQ" > "$R/modules/m/tests/a.sh"; commit "$R" && publish "$R"
git -C "$R" mv modules/m/tests/a.sh modules/m/tests/b.sh; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a renamed file's old directive, reason or none, is no new marker"
hasnt "$out" "WAIVER modules/m/tests/b.sh" "  and nothing reprints as WAIVER"
R="$T/s10"; repo "$R"
printf 'x = 1  # RUFF_HIT  # %s\ny = 1  # RUFF_HIT  # %s: F841\n' "$NQ" "$(echo "$NQ" | tr a-z A-Z)" > "$R/modules/m/bin/bare.py"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a bare noqa, an upper-case one: no hit cleared (ruff runs --ignore-noqa)"
check "$(printf '%s\n' "$out" | grep -c '^FAIL ruff modules/m/bin/bare.py')" 2 "  both hits named"
printf 'x = 1  # RUFF_HIT  # %s: F841 OK by the design here\n' "$NQ" > "$R/modules/m/bin/bare.py"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a noqa naming the hit's code clears it, its reason whole (a capital word is no code)"
has "$out" "WAIVER modules/m/bin/bare.py:1 $NQ: F841 OK by the design here" "  printed for the landing review"
printf 'x = 1  # RUFF_HIT  # %s: B006 not this hit at all\n' "$NQ" > "$R/modules/m/bin/bare.py"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "  a noqa naming another code clears nothing"
R="$T/s11"; repo "$R"
printf '#!/usr/bin/env bash\ntrue; echo $?  # SC_HIT\ntrue; echo $?  # SC_HIT\n' > "$R/modules/m/bin/p.sh"; commit "$R" && publish "$R"
printf '#!/usr/bin/env bash\ntrue; echo $?  # SC_HIT\nif [ x ]  # SC_ERR\n' > "$R/modules/m/bin/p.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "one code's fall pays for no other's rise (2 -> 2 in all)"
has "$out" "FAIL shellcheck modules/m/bin/p.sh: SC1073 rose 0 -> 1 (3: SC1073 error" "  the risen code named, with its line"
R="$T/s12"; repo "$R"
printf '#!/usr/bin/env bash\n# %s=all with a reason long enough\ntrue\n' "$SCD" > "$R/modules/m/bin/all.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "disable=all fails whatever its reason"
has "$out" "turns checks off by the hundred" "  saying so"
printf '#!/usr/bin/env bash\n# %s source=/dev/null disable=sc2319\ntrue\n' "${SCD% *}" > "$R/modules/m/bin/all.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a directive after another key, in lower case, is read: no reason fails"
has "$out" "FAIL waiver modules/m/bin/all.sh:2: $SCD=sc2319" "  named"
R="$T/s13"; repo "$R"; mkdir -p "$R/.github/workflows"
printf 'jobs:\n  x:\n    steps:\n      - run: |\n          cat > f <<EOF  # %s: sed-i fixture text for a case\n          %s -i %s s/a/b/ f\n          EOF\n' "$CQ" "$SED" "''" > "$R/.github/workflows/x.yml"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a workflow run block's heredoc: its opener marks its body"

echo "== round 2's shapes: a range directive, a dotted Python tool, a stub opened before its redirect, a lost binary, a string's noqa"
R="$T/s14"; repo "$R"
for range in SC1000-SC9999 1000-9999; do
  printf '#!/usr/bin/env bash\n# %s=%s # quiet the whole file here\ntrue\n' "$SCD" "$range" > "$R/modules/m/bin/r.sh"; commit "$R"
  out=$(q "$R" --base auto); check "$?" 1 "a range directive ($range) fails as disable=all does"
  has "$out" "turns checks off by the hundred" "  saying so"
done
R="$T/s15"; repo "$R"
printf '#!/usr/bin/env bash\nif then\n' > "$R/modules/m/bin/broken.sh"; commit "$R"
out=$(q "$R" --base auto)
has "$out" "FAIL bash -n modules/m/bin/broken.sh: line 2:" "bash -n's message keeps its line, never /bin/line"
R="$T/s16"; repo "$R"
printf '#!/usr/bin/env python3\nx = 1  # RUFF_HIT\n' > "$R/modules/m/bin/tool.v2"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a dotted Python tool (python #! line) is ruff's in a diff, as in --whole"
has "$out" "FAIL ruff modules/m/bin/tool.v2:2" "  named"
R="$T/s17"; repo "$R"
printf '#!/usr/bin/env bash\ncat <<%s > "$T/stub"\n#!/bin/sh\nwhile [ $%s -lt 5 ]; do sleep 1; done\nEOF\n' "'EOF'" SECONDS > "$R/modules/m/tests/st.sh"
printf 'unset %s %s\n' CLAUDE_UNATTENDED REGATTA_UNATTENDED >> "$R/modules/m/tests/st.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a #!/bin/sh stub opened as cat <<'EOF' > file still gets the stub rules"
has "$out" "FAIL lint seconds-in-sh modules/m/tests/st.sh:4" "  named"
QUALITY_TOOLS_JSON="$T/rel/good.json" python3 "$QB" --fetch-tools "$T/ft4" ruff >/dev/null 2>&1; rm -f "$T/ft4/ruff-1.0/ruff"
out=$(QUALITY_TOOLS_JSON="$T/rel/good.json" python3 "$QB" --fetch-tools "$T/ft4" ruff 2>&1); check "$?" 0 "a kept marker whose binary is gone: fetched again"
check "$("$T/ft4/ruff-1.0/ruff")" "stand-in" "  the binary back"
R="$T/s18"; repo "$R"
printf 's = "# %s: F841"\n' "$NQ" > "$R/modules/m/tests/t.py"
printf 'x = 1\nprint(x, "# %s: F841 because of the reasons")  # RUFF_HIT\n' "$NQ" > "$R/modules/m/bin/u.py"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a noqa inside a string: no marker, and it clears no hit"
hasnt "$out" "waiver modules/m/tests/t.py" "  no reasonless-waiver failure for a string"
has "$out" "FAIL ruff modules/m/bin/u.py:2" "  the hit on the string's own line kept"
hasnt "$out" "WAIVER modules/m/bin/u.py" "  and no WAIVER line"

echo "== round 3's shapes: quoted and repeated disable keys, an escaped quote, a copy's markers, a file that became Python, YAML's Python, an edited trap lead"
R="$T/s19"; repo "$R"
for d in 'disable="all"' "disable='SC1000-SC9999' # quiet the whole file here" 'disable=SC2034 disable=all # the file is generated by a tool' \
  'disable=SC2034disable=all # keys back to back, as Parser.hs reads them' 'disable="SC2034"disable=all # a quoted value then a key'; do
  printf '#!/usr/bin/env bash\n# %s %s\ntrue\n' "${SCD% *}" "$d" > "$R/modules/m/bin/q.sh"; commit "$R"
  out=$(q "$R" --base auto); check "$?" 1 "a directive shellcheck reads as all or a range fails: $d"
  has "$out" "turns checks off by the hundred" "  saying so"
done
printf '#!/usr/bin/env bash\n# %s "disable=SC2319"\ntrue\n' "${SCD% *}" | sed 's/ "disable=/ disable="/' > "$R/modules/m/bin/q.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a quoted single code with no reason fails as a bare one does"
has "$out" "FAIL waiver modules/m/bin/q.sh:2: $SCD=SC2319" "  named"
R="$T/s20"; repo "$R"
q1="x = 'it\\'s'"   # valid Python: an escaped quote inside a single-quoted string
printf 'def f():\n    %s  # %s: F841 kept on purpose here  # RUFF_HIT\n' "$q1" "$NQ" > "$R/modules/m/bin/esc.py"; commit "$R"
python3 -c 'import ast, sys; ast.parse(open(sys.argv[1]).read())' "$R/modules/m/bin/esc.py"; check "$?" 0 "  (the fixture parses, so the tokenizer reads it)"
out=$(q "$R" --base auto); check "$?" 0 "a noqa after an escaped quote in a Python string is a comment: it clears its hit"
has "$out" "WAIVER modules/m/bin/esc.py:2 $NQ: F841 kept on purpose here" "  and prints"
R="$T/s21"; repo "$R"
python3 - "$R/modules/m/tests/big.sh" "$SCD" <<'EOF'
import sys
open(sys.argv[1], "w").write("#!/usr/bin/env bash\n# %s=SC2086\n" % sys.argv[2] + "".join("echo line %d\n" % i for i in range(40)))
EOF
commit "$R" && publish "$R"
cp "$R/modules/m/tests/big.sh" "$R/modules/m/tests/copy.sh"
printf '#!/usr/bin/env bash\n# %s=SC2086\n. ./copy.sh\n' "$SCD" > "$R/modules/m/tests/big.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a split that keeps a reasonless directive in both halves: the base's one excuses one"
has "$out" "say why on the line" "  the other half's named"
R="$T/s22"; repo "$R"; mkdir -p "$R/modules/m/lib"
printf 'def a():\n    try:\n        pass\n    except Exception:\n        return 1\n' > "$R/modules/m/lib/helper"; commit "$R" && publish "$R"
printf '#!/usr/bin/env python3\n' | cat - "$R/modules/m/lib/helper" > "$R/h.tmp" && mv "$R/h.tmp" "$R/modules/m/lib/helper"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a #! line that makes an old helper Python is no rise"
hasnt "$out" "broad-except rose" "  its old handler not charged"
git -C "$R" mv modules/m/lib/helper modules/m/lib/helper.py; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "  nor a rename to .py"
R="$T/s23"; repo "$R"; mkdir -p "$R/.github/workflows"
printf 'jobs:\n  x:\n    steps:\n      - run: |\n          python3 - <<%s\n          import re\n          print(re.split("a", "b", 1))\n          PY\n' "'PY'" > "$R/.github/workflows/p.yml"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a workflow run block's Python heredoc, indented, is parsed"
has "$out" "FAIL lint maxsplit .github/workflows/p.yml:7" "  its maxsplit named"
R="$T/s24"; repo "$R"
sed -i.bak 's/An old trap\./An old trap, its lead reworded./' "$R/AGENTS.md" && rm -f "$R/AGENTS.md.bak"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "an old trap's lead edited is no new trap"

echo "== the narrow round's shapes: a shim left where a tool moved, a rename's noqa, a quoted directive text, a reason's own words, a form feed"
R="$T/s25"; repo "$R"
python3 - "$R/modules/m/bin/runner" <<'EOF'
import sys
open(sys.argv[1], "w").write("#!/usr/bin/env python3\n" + "".join("def f%d():\n    try:\n        return %d\n    except Exception:\n        return 0\n\n\n" % (i, i) for i in range(3)))
EOF
commit "$R" && publish "$R"
git -C "$R" mv modules/m/bin/runner modules/m/bin/runner.py
printf '#!/usr/bin/env bash\nexec python3 "$(dirname "$0")/runner.py" "$@"\n' > "$R/modules/m/bin/runner"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a tool moved to .py with a bash shim left: its old handlers are no rise"
hasnt "$out" "broad-except rose" "  none charged"
R="$T/s26"; repo "$R"; mkdir -p "$R/modules/m/lib"
printf 'y = 1  # %s: F841\n' "$NQ" > "$R/modules/m/lib/helper"; commit "$R" && publish "$R"
git -C "$R" mv modules/m/lib/helper modules/m/lib/helper.py; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a rename to .py: the file's old noqa is no new marker"
R="$T/s27"; repo "$R"
printf '#!/usr/bin/env bash\nif grep -q "# %s" f; then # %s=all\n  true\nfi\n' "$SCD" "$SCD" > "$R/modules/m/bin/g.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a quoted directive text before a real one hides nothing"
has "$out" "turns checks off by the hundred" "  the real one fails"
printf '#!/usr/bin/env bash\nif [ %s = x ]; then # %s=all\n  true\nfi\n' "\$'it\\'s'" "$SCD" > "$R/modules/m/bin/g.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "  nor an ANSI-C string's escaped quote before it"
printf '#!/usr/bin/env bash\n# %s=SC2034 # not %s=all, only this one\nx=1\n' "$SCD" "${SCD#* }" > "$R/modules/m/bin/g.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a reason that names disable=all is a reason: shellcheck reads keys to the comment"
has "$out" "WAIVER modules/m/bin/g.sh:2 $SCD=SC2034 not ${SCD#* }=all, only this one" "  its words whole"
printf '#!/usr/bin/env bash\n# %s="all SC2034" # the reason is long enough\nx=1\n' "$SCD" > "$R/modules/m/bin/g.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a quoted value is read to its first space: \"all SC2034\" is all"
R="$T/s28"; repo "$R"; mkdir -p "$R/modules/m/lib"
printf 'x = 1\n\f\n\n\ndef f() -> None:\n    y = 1  # %s: F841 kept on purpose here  # RUFF_HIT\n' "$NQ" > "$R/modules/m/lib/ff.py"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a form feed above a noqa leaves its line where it is"
has "$out" "WAIVER modules/m/lib/ff.py:6" "  printed at its line"

echo "== pasted-helper (S6): a FAIL metric, waived with a reason, and suite.sh itself exempt"
R="$T/s6ph"; repo "$R"
printf '#!/usr/bin/env bash\n%s() { echo ok; }\n' check > "$R/modules/m/tests/p.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 1 "a new pasted helper in a suite fails (S6)"
has "$out" "FAIL pasted-helper rose by 1" "  naming pasted-helper"
has "$out" "modules/m/tests/p.sh (0 -> 1)" "  and the suite file"
printf '#!/usr/bin/env bash\n%s() { echo ok; }  # %s: pasted-helper this variant prints differently\n' check "$CQ" > "$R/modules/m/tests/p.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "a pasted helper with a waiver passes"
has "$out" "WAIVER modules/m/tests/p.sh:2 cq: pasted-helper this variant prints differently" "  printing the waiver"
mkdir -p "$R/modules/regatta/tests/lib"
printf '# shared lib\n%s() { echo ok; }\n%s() { echo ok; }\n' check has > "$R/modules/regatta/tests/lib/suite.sh"; commit "$R"
out=$(q "$R" --base auto); check "$?" 0 "modules/regatta/tests/lib/suite.sh itself is exempt from pasted-helper"
hasnt "$out" "pasted-helper rose" "  counting no rise"

echo "== --whole: every marker's form, every hit"
R="$T/r15"; repo "$R"
printf '#!/usr/bin/env bash\nx=1  # %s: sed-i short\n' "$CQ" > "$R/modules/m/bin/w.sh"; commit "$R"
out=$(q "$R" --whole); check "$?" 1 "--whole fails a marker's bad form anywhere in the tree"
printf '#!/usr/bin/env bash\nx=1  # %s: sed-i a reason long enough\n' "$CQ" > "$R/modules/m/bin/w.sh"; commit "$R"
out=$(q "$R" --whole); check "$?" 0 "--whole passes a clean tree"
has "$out" "1 markers in the tree (sed-i 1)" "  counting markers by rule"
has "$(q "$R" --whole --waivers)" "WAIVER modules/m/bin/w.sh:2 cq: sed-i a reason long enough" "  --waivers prints each"

echo "== types.yml: advisory nightly pyright workflow (code-quality S14)"
ROOT_DIR="$(cd "$B/../../.." && pwd)"
WF_TYPES="$ROOT_DIR/.github/workflows/types.yml"
if [ -f "$WF_TYPES" ]; then
  out=$(python3 - "$WF_TYPES" "$ROOT_DIR/.github/main-protection.json" <<'PY'
import json, sys, yaml

wf_path, prot_path = sys.argv[1], sys.argv[2]
doc = yaml.safe_load(open(wf_path, encoding="utf-8"))
on = doc.get("on", doc.get(True, {}))
assert set(on) == {"schedule", "workflow_dispatch"}, "unexpected triggers: %r" % (list(on),)
job = doc["jobs"]["types"]
assert "vars.CI_RUNS_ON_FULL" in job["runs-on"], job["runs-on"]
assert len(doc["jobs"]) == 1, list(doc["jobs"])
steps = {s.get("name"): s for s in job["steps"] if s.get("name")}
fetch_env = steps["fetch pinned pyright"]["env"]
assert fetch_env["PYRIGHT_VERSION"] in fetch_env["PYRIGHT_TARBALL"], fetch_env
assert fetch_env["PYRIGHT_INTEGRITY"].startswith("sha512-"), fetch_env
up = steps["upload pyright JSON"]
assert up["uses"].startswith("actions/upload-artifact@"), up
assert up["with"]["retention-days"] == 35, up["with"]
assert "pyright.json" in up["with"]["path"], up["with"]
if sys.argv[2] and __import__("os").path.isfile(prot_path):
    ctxs = [c["context"] for c in json.load(open(prot_path))["required_status_checks"]["checks"]]
    assert "types" not in ctxs, ctxs
print("ok")
PY
  )
  check "$out" "ok" "types.yml triggers, CI_RUNS_ON_FULL, pin, 35-day artifact, not required"

  mkdir -p "$T/ty_scripts" "$T/ty_node" "$T/ty_repo/modules/wharf/lib" "$T/ty_repo/modules/alpha" "$T/ty_repo/modules/beta"
  python3 - "$WF_TYPES" "$T/ty_scripts" <<'PY'
import re, sys, textwrap, yaml

doc = yaml.safe_load(open(sys.argv[1], encoding="utf-8"))
steps = {s.get("name"): s["run"] for s in doc["jobs"]["types"]["steps"] if s.get("name") and "run" in s}
for key, out_name in (("fetch pinned pyright", "fetch.py"), ("run pyright", "run.py")):
    m = re.search(r"<<'PY'\n(.*?)\nPY\s*$", steps[key], re.S)
    assert m, "missing PY heredoc in %s" % key
    open("%s/%s" % (sys.argv[2], out_name), "w", encoding="utf-8").write(textwrap.dedent(m.group(1)) + "\n")
PY

  python3 - "$T/ty_scripts/fetch.py" "$T/ty_fetch" <<'PY'
import base64, hashlib, io, os, subprocess, sys, tarfile

fetch_py, base = sys.argv[1], sys.argv[2]
os.makedirs(base, exist_ok=True)
good_tgz = os.path.join(base, "good.tgz")
with tarfile.open(good_tgz, "w:gz") as tf:
    data = b"console.log('ok');\n"
    info = tarfile.TarInfo("package/index.js")
    info.size = len(data)
    tf.addfile(info, io.BytesIO(data))
good_sum = "sha512-" + base64.b64encode(hashlib.sha512(open(good_tgz, "rb").read()).digest()).decode("ascii")
r1 = subprocess.run([sys.executable, fetch_py, good_tgz, good_sum, os.path.join(base, "out1")], capture_output=True, text=True)
assert r1.returncode == 0, r1.stderr
assert os.path.isfile(os.path.join(base, "out1", "package", "index.js"))
r2 = subprocess.run([sys.executable, fetch_py, good_tgz, "sha512-" + "A" * 88, os.path.join(base, "out2")], capture_output=True, text=True)
assert r2.returncode != 0 and "integrity mismatch" in r2.stderr, (r2.returncode, r2.stderr)
sym_tgz = os.path.join(base, "sym.tgz")
with tarfile.open(sym_tgz, "w:gz") as tf:
    info = tarfile.TarInfo("package/link")
    info.type = tarfile.SYMTYPE
    info.linkname = "/etc/passwd"
    tf.addfile(info)
sym_sum = "sha512-" + base64.b64encode(hashlib.sha512(open(sym_tgz, "rb").read()).digest()).decode("ascii")
r3 = subprocess.run([sys.executable, fetch_py, sym_tgz, sym_sum, os.path.join(base, "out3")], capture_output=True, text=True)
assert r3.returncode != 0 and "unexpected link" in r3.stderr, (r3.returncode, r3.stderr)
PY
  check "$?" 0 "types.yml fetch step checks sha512 integrity and rejects links"

  cp "$B/../lib/qualitylib.py" "$T/ty_repo/modules/wharf/lib/qualitylib.py"
  printf 'x: int = 1\n' > "$T/ty_repo/modules/alpha/a.py"
  printf '#!/usr/bin/env python3\ny = 2\n' > "$T/ty_repo/modules/beta/tool"
  printf '#!/usr/bin/env bash\necho hi\n' > "$T/ty_repo/modules/beta/helper.sh"
  git -C "$T/ty_repo" init -q && git -C "$T/ty_repo" add -A && git -C "$T/ty_repo" commit -qm init

  cat > "$T/ty_node/node" <<'EOF'
#!/usr/bin/env python3
import json, os, sys

a = sys.argv[1:]
if len(a) != 4 or a[1] != "-p" or a[3] != "--outputjson":
    sys.stderr.write("bad args: %r\n" % (a,))
    sys.exit(9)
cfg = json.load(open(a[2], encoding="utf-8"))
assert cfg["typeCheckingMode"] == "basic" and cfg["pythonVersion"] == "3.9", cfg
inc = set(cfg["include"])
mode = os.environ["TY_STUB_MODE"]
assert ("modules/alpha/a.py" in inc) == (mode != "skip"), inc
assert "modules/beta/tool" in inc and "modules/beta/helper.sh" not in inc, inc
if mode == "skip":
    print(json.dumps({"version": "1.1.414", "generalDiagnostics": [], "summary": {"filesAnalyzed": len(inc), "errorCount": 0}}))
    sys.exit(0)
if mode == "hang":
    import time
    time.sleep(30)
if mode == "errors":
    out = {
        "version": "1.1.414",
        "generalDiagnostics": [
            {"file": os.path.abspath("modules/alpha/a.py"), "severity": "error", "rule": "reportArgumentType", "message": "x"},
            {"file": os.path.abspath("modules/beta/tool"), "severity": "error", "rule": "reportOptionalMemberAccess", "message": "y"},
        ],
        "summary": {"filesAnalyzed": len(inc), "errorCount": 2, "warningCount": 0, "timeInSec": 1.2},
    }
    print(json.dumps(out))
    sys.exit(1)
if mode == "short":
    print(json.dumps({"generalDiagnostics": [], "summary": {"filesAnalyzed": len(inc) - 1, "errorCount": 0}}))
    sys.exit(0)
if mode == "crash":
    sys.stderr.write("fatal error\n")
    sys.exit(2)
if mode == "badjson":
    print("not json")
    sys.exit(0)
EOF
  chmod +x "$T/ty_node/node"

  out=$(cd "$T/ty_repo" && PATH="$T/ty_node:$PATH" TY_STUB_MODE=errors GITHUB_STEP_SUMMARY="$T/ty_sum" \
    python3 "$T/ty_scripts/run.py" "$T/ty_node/index.js" "$T/ty_out.json" "1.1.414" 2>&1)
  check "$?" 0 "types.yml run stays green when pyright exits 1 with errors and all files analyzed"
  check "$([ -e "$T/ty_repo/pyrightconfig.json" ] && echo left || echo clean)" "clean" "  pyrightconfig.json is removed after the run"
  check "$([ -f "$T/ty_out.json" ] && echo yes || echo no)" "yes" "  JSON output is written for the artifact"
  sum_line=$(cat "$T/ty_sum")
  check "$(wc -l < "$T/ty_sum" | tr -d ' ')" "1" "  summary writes one line to GITHUB_STEP_SUMMARY"
  has "$sum_line" "3/3 files, 2 errors" "  summary reports file and error counts"
  has "$sum_line" "by rule: reportArgumentType=1, reportOptionalMemberAccess=1" "  summary reports errors by rule"
  has "$sum_line" "by module: alpha=1, beta=1" "  summary reports errors by module"

  out=$(cd "$T/ty_repo" && PATH="$T/ty_node:$PATH" TY_STUB_MODE=short GITHUB_STEP_SUMMARY="$T/ty_sum2" \
    python3 "$T/ty_scripts/run.py" "$T/ty_node/index.js" "$T/ty_out2.json" "1.1.414" 2>&1)
  check "$?" 1 "types.yml fails when summary.filesAnalyzed is below the list length"
  has "$out" "expected at least 3" "  naming the shortfall"

  out=$(cd "$T/ty_repo" && PATH="$T/ty_node:$PATH" TY_STUB_MODE=crash GITHUB_STEP_SUMMARY="$T/ty_sum3" \
    python3 "$T/ty_scripts/run.py" "$T/ty_node/index.js" "$T/ty_out3.json" "1.1.414" 2>&1)
  check "$?" 1 "types.yml fails when pyright exits with a fatal code"
  has "$out" "exit 2" "  naming the exit code"

  out=$(cd "$T/ty_repo" && PATH="$T/ty_node:$PATH" TY_STUB_MODE=badjson GITHUB_STEP_SUMMARY="$T/ty_sum4" \
    python3 "$T/ty_scripts/run.py" "$T/ty_node/index.js" "$T/ty_out4.json" "1.1.414" 2>&1)
  check "$?" 1 "types.yml fails when pyright emits unreadable JSON"
  has "$out" "unreadable JSON" "  saying why"

  out=$(cd "$T/ty_repo" && PATH="$T/ty_node:$PATH" TY_STUB_MODE=skip PYRIGHT_SKIP="modules/alpha/a.py modules/gone.py" GITHUB_STEP_SUMMARY="$T/ty_sum5" \
    python3 "$T/ty_scripts/run.py" "$T/ty_node/index.js" "$T/ty_out5.json" "1.1.414" 2>&1)
  check "$?" 0 "types.yml leaves a PYRIGHT_SKIP file out of the list and the expected count"
  has "$(cat "$T/ty_sum5")" "2/2 files, 0 errors" "  the count is the list's without it"
  has "$(cat "$T/ty_sum5")" "| skipped: modules/alpha/a.py" "  and the summary names it (a named file not in the tree is not)"

  out=$(cd "$T/ty_repo" && PATH="$T/ty_node:$PATH" TY_STUB_MODE=hang PYRIGHT_TIMEOUT=1 GITHUB_STEP_SUMMARY="$T/ty_sum6" \
    python3 "$T/ty_scripts/run.py" "$T/ty_node/index.js" "$T/ty_out6.json" "1.1.414" 2>&1)
  check "$?" 1 "types.yml fails with a message, not a traceback, when pyright runs past PYRIGHT_TIMEOUT"
  has "$out" "did not finish within 1 s" "  naming the bound"
  hasnt "$out" "Traceback" "  no traceback"
  check "$([ -e "$T/ty_repo/pyrightconfig.json" ] && echo left || echo clean)" "clean" "  pyrightconfig.json is removed after a timeout too"
  grep -q 'PYRIGHT_SKIP:' "$WF_TYPES"; check "$?" 0 "types.yml's run step names its PYRIGHT_SKIP list"
else
  echo "  FAIL types.yml missing at $WF_TYPES: its cases cannot run"; fails=$((fails+1))
fi

echo "== shellcheck: one run at a time, whatever the pool"
SCS="$T/sc-one"; mkdir -p "$SCS"
cat > "$SCS/shellcheck" <<EOF
#!/bin/sh
if mkdir "$SCS/held" 2>/dev/null; then sleep 0.3; rmdir "$SCS/held"; else touch "$SCS/overlap"; fi
echo '{"comments": []}'
EOF
chmod +x "$SCS/shellcheck"
out=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import qualitylib
from concurrent.futures import ThreadPoolExecutor
with ThreadPoolExecutor(max_workers=4) as pool:
    print(sum(len(x[0]) for x in pool.map(lambda i: qualitylib.shellcheck_hits(sys.argv[2], "f%d.sh" % i, "x=1\n"), range(4))))' "$B/../lib" "$SCS/shellcheck" 2>&1)
check "$out" 0 "four threads' shellcheck runs each answer"
check "$([ -e "$SCS/overlap" ] && echo overlapped || echo one-at-a-time)" one-at-a-time "  and never two at once"

echo "$fails quality test(s) failed"
[ "$fails" -eq 0 ]
