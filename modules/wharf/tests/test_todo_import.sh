#!/usr/bin/env bash
# Tests for `todo-md manifest` and `move` (the issue loop's S15, lib/todo_import.py): the dry sort through the gate
# against a stand-in claude, the move against helm's stand-in for `gh api`. Scratch repos only; no network, no model.
#   bash modules/wharf/tests/test_todo_import.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"
TM="$B/todo-md"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fails=0
# local has(): matches output text rather than a file (kept as a variant of suite.sh).
has() { broke has "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  ok   $3";; *) echo "  FAIL $3: [$2] not in [$1]"; fails=$((fails+1));; esac; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  FAIL $3: [$2] found in [$1]"; fails=$((fails+1));; *) echo "  ok   $3";; esac; }
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$T/gitconfig"
export GIT_CONFIG_GLOBAL="$T/gitconfig" GIT_CONFIG_NOSYSTEM=1
C="TODO.md"   # a citation in a fixture is spelled through $C, so this file holds none the repo's lint would judge
I="issue"   # synthetic issue citations follow the same rule, including expected rewritten text

STUB="$B/../../helm/tests/gh_bug_stub.py"
if [ ! -f "$STUB" ] || [ ! -f "$B/../../helm/bin/ask" ]; then
  echo "  --   skipped: helm is not in this checkout (its ask is the writer, its tests/gh_bug_stub.py the stand-in)"
  echo "todo-import: all passed"; exit 0
fi
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
H="$T/home"; P="$H/projects"; mkdir -p "$P"
export REGATTA_HOME="$(cd "$B/../../.." && pwd)" REGATTA_CONFIG="$T/config" HOME="$H" CLAUDE_REPOS_JSON="$T/repos.json" \
  ASK_GH_API="$STUB" ASK_GH_WRITE_GAP=0 GH_STUB_STATE="$T/gh.json" GH_STUB_CALLS="$T/calls" REGATTA_BUG_OUTBOX="$T/outbox" \
  BEACON_CONFIG="$T/beacon.json" CLAUDE_BIN="$T/claude" STUB_MODEL_LOG="$T/model.log" GATE_LOG="$T/gate.jsonl"
unset XDG_STATE_HOME CLAUDE_PROJECT_DIR GH_TOKEN GITHUB_TOKEN CLAUDECODE CLAUDE_CODE_SESSION_ID CLAUDE_CONFIG_DIR \
  CODEX_THREAD_ID CODEX_SESSION_ID CODEX_CI AGY_SESSION_ID AGY_CLI GEMINI_SESSION_ID GEMINI_CLI GEMINI_CLI_HOME \
  PLAN_HARNESS CLAUDE_UNATTENDED REGATTA_UNATTENDED GATE_TABLE
while IFS= read -r _v; do [ -n "$_v" ] && unset "$_v"; done <<< "$(compgen -v ANTIGRAVITY_)"
mkdir -p "$(cfg_own helm)" "$(cfg_own regatta)"
echo synthetic/logbook > "$(cfg_own helm/logbook-repo)"; echo '@sam' > "$(cfg_own helm/mention)"
printf '{}\n' > "$BEACON_CONFIG"
printf '%s\n' '{"repos": {"open": {"issues": "logbook"}, "off": {}}, "scopes": {}}' > "$T/repos.json"

# The stand-in model: a label an id, from words in that id's own line. It refuses a call without a schema.
cat > "$T/claude" <<'PY'
#!/usr/bin/env python3
import json, os, re, sys
argv = sys.argv[1:]
schema = json.loads(argv[argv.index("--json-schema") + 1])
prompt = sys.stdin.read()
kind = "Whose is this TODO item?" in prompt
with open(os.environ["STUB_MODEL_LOG"], "a") as f:
    f.write("%s %d\n" % ("kind" if kind else "class", len(schema["required"])))
n = sum(1 for _ in open(os.environ["STUB_MODEL_LOG"]))
out = {}
for i in schema["required"]:
    line = re.search(r"^%s: (.*)$" % i, prompt, re.M).group(1)
    if kind:
        label = ("owner" if "OWNERWORD" in line else "task" if "TASKWORD" in line else
                 ("task" if n % 2 else "bug-auto") if "SPLITWORD" in line else
                 "bug-held" if "HELDWORD" in line else "bug-auto")
    else:
        label = "a" if "CLASSAWORD" in line else "b"
    out[i] = label
print(json.dumps({"is_error": False, "structured_output": out, "total_cost_usd": 0.01}))
PY
chmod +x "$T/claude"

# the repo: six items, each sort's case, and live and record citations in every shape the lint reads
R="$P/open"; git init -q "$R"; mkdir -p "$R/docs" "$R/src" "$R/modules/x/bin"; : > "$R/modules/x/bin/tool"
# a live move's manifest lies in a folder of its repo that git does not ignore, or lint never reads its record
M="$R/mv"; mkdir -p "$M"; printf '.m/\n' > "$R/.gitignore"
st() { git status --porcelain -- . ':(exclude)mv'; }   # the repo bar the move's own folder
LONG=$(python3 -c 'print("; ".join("(%d) the finding number %d goes wrong in a way that takes a whole long line to say, CLASSAWORD" % (i, i) for i in range(1, 41)))')
LONG="$LONG (41) it shares a note with $C [eta], CLASSAWORD"
{
  printf '# TODO\n\n'
  printf -- '- [alpha] **Alpha breaks** (`modules/x/bin/tool`, `modules/x/bin/gone`) — it reads 2 where 3 are since #418 and stranger/tool#31, not `#9`, CLASSAWORD.\n\n'
  printf -- '- [beta-2] **Beta** — OWNERWORD, a pick between two.\n\n'
  printf -- '- [gamma] **Gamma** — TASKWORD: build the thing; it follows %s [alpha].\n\n' "$C"
  printf -- '- [delta] **Delta left after %s [alpha]** %s\n\n' "$C" "$LONG"
  printf -- '- [epsilon] **Epsilon** — **Decide:** which of two, then fix it.\n\n'
  printf -- '- [zeta] **Zeta** — SPLITWORD, perhaps a defect.\n\n'
  printf -- '- [eta] **Eta** — HELDWORD, only on a live system.\n'
} > "$R/TODO.md"
printf 'TODO.md merge=union\nCHANGELOG.md merge=union\n' > "$R/.gitattributes"
printf '# see %s [alpha]\n# and `%s` [alpha], `%s [alpha]`, %s\n    [alpha]; %s [gamma] stays\n' "$C" "$C" "$C" "$C" "$C" > "$R/src/code.py"
printf 'x = "%s [delta]"\n' "$C" > "$R/src/other.py"
printf 'see %s [alpha]\n' "$C" > "$R/docs/old-2026-10-01.md"
git -C "$R" add -A && git -C "$R" commit -qm base
cd "$R" || exit 1
gh_reset() {
  printf '{"repos": {"synthetic/logbook": {"private": true, "visibility": "private", "has_issues": true, "archived": false, "permissions": {"push": true}}}%s}\n' "${1:-}" > "$T/gh.json"
  : > "$T/calls"
}
gh_set() { python3 -c 'import json,sys; p=sys.argv[1]; d=json.load(open(p)); d[sys.argv[2]]=int(sys.argv[3]); json.dump(d,open(p,"w"))' "$T/gh.json" "$@"; }
q() { python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); i=d["repos"]["synthetic/logbook"].get("issues",{}); I="issue"; print(eval(sys.argv[2]))' "$T/gh.json" "$1"; }
m() { python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); e={x["id"]: x for x in d["items"]}; print(eval(sys.argv[2]))' "$M/manifest.json" "$1"; }
creates() { grep -c '"method": "POST", "path": "/repos/synthetic/logbook/issues"' "$T/calls" | tr -d ' '; }
gh_reset; : > "$T/model.log"

echo "== manifest: the dry sort"
before=$(st; cat TODO.md src/code.py)
out=$("$TM" manifest --out "$M/manifest.json" --report "$T/manifest.md" 2>&1); check "$?" 0 "manifest sorts every item"
check "$(st; cat TODO.md src/code.py)" "$before" "  the repo untouched"
check "$(wc -l < "$T/calls" | tr -d ' ')" 0 "  nothing asked of GitHub"
n0=$(wc -l < "$T/model.log" | tr -d ' '); out=$("$TM" manifest --out "$T/no-such/manifest.json" 2>&1)
check "$?|$(wc -l < "$T/model.log" | tr -d ' ')" "2|$n0" "a manifest whose folder is missing: refused before any model call"
has "$out" "make it first, nothing was sorted" "  said"
check "$(m '" ".join("%s=%s" % (x["id"], x["decision"]) for x in d["items"])')" \
  "alpha=file beta-2=owner gamma=task delta=file epsilon=owner zeta=split eta=file" \
  "  owner by either sort or a mark, a split vote stays, a defect item by both moves"
check "$(m '[(e[k]["class"], e[k]["size"], e[k]["auto"] == "yes", e[k]["reversible"]) for k in ("alpha","delta","eta")]')" \
  "[('A', 's', True, 'yes'), ('A', 'l', False, 'unknown'), ('B', 's', False, 'unknown')]" \
  "  the head: class from the findings, a bundle and a held item take no run"
check "$(m '(len(e["delta"]["finding_classes"]), e["alpha"]["cited"], e["alpha"]["missing"])')" \
  "(41, 4, ['modules/x/bin/gone'])" "  findings classed one by one, citations counted, paths read against main"
check "$(grep -c '^kind' "$T/model.log" | tr -d ' ')" 2 "  two item sorts"
has "$(cat "$T/manifest.md")" "to file: 3 (class A 2, class B 1; Auto yes 1, a run could not take 2)" "  the report counts them"
hasnt "$(cat "$T/manifest.md")" "reads 2 where 3" "  and holds no item's text"
: > "$T/model.log"; "$TM" manifest --out "$M/manifest.json" >/dev/null 2>&1
check "$?|$(wc -l < "$T/model.log" | tr -d ' ')" "0|0" "a second run asks no model about an unchanged item"

cp "$M/manifest.json" "$T/manifest.sorted"   # a move restamps the manifest; a restored TODO.md takes the sorted one back
echo "== move: dry"
out=$("$TM" move --manifest "$M/manifest.json" --dry-run 2>&1); check "$?" 0 "move --dry-run"
has "$out" "would file 3 issues in synthetic/logbook (1 with a first comment, 2 of cited ids first); nothing written" "  said"
check "$(grep -c '"method": "GET"' "$T/calls" | tr -d ' ')|$(grep -vc '"method": "GET"' "$T/calls" | tr -d ' ')|$(st)" \
  "2|0|" "  the destination and the logbook read as the real run reads them, nothing written, no edit"
cp "$M/manifest.json" "$T/outside.json"; : > "$T/calls"
out=$("$TM" move --manifest "$T/outside.json" 2>&1); check "$?|$(wc -l < "$T/calls" | tr -d ' ')" "2|0" "a live move's manifest outside the repo: refused, no call"
has "$out" "a move's record goes beside its manifest, where lint reads it" "  said"
mkdir -p .m && cp "$M/manifest.json" .m/manifest.json; : > "$T/calls"
out=$("$TM" move --manifest .m/manifest.json 2>&1); check "$?|$(wc -l < "$T/calls" | tr -d ' ')" "2|0" "a live move's manifest in an ignored folder: refused, no call"
has "$out" "lies in a folder git ignores" "  said"; rm -rf .m
printf '{"alpha": 1}\n<<<<<<< HEAD\n' > "$M/todo-moved.json"; : > "$T/calls"
out=$("$TM" move --manifest "$M/manifest.json" 2>&1); check "$?|$(wc -l < "$T/calls" | tr -d ' ')" "3|0" "a move record that does not read: refused, never written over"
has "$out" "does not read as {id: issue number}" "  said"; rm -f "$M/todo-moved.json"

echo "== move: a refused write stops it"
gh_reset; gh_set fail_create 1
out=$("$TM" move --manifest "$M/manifest.json" 2>&1); check "$?" 3 "the first create refused: exit 3"
has "$out" "STOPPED at the first write the logbook refused — alpha: the issue's create:" "  named"
check "$(creates)|$(q 'len(i)')|$(st)" "1|0|" "  no later write tried, TODO.md as it was"
gh_reset; gh_set fail_comment 1
out=$("$TM" move --manifest "$M/manifest.json" 2>&1); check "$?" 3 "a refused comment stops it too"
has "$out" "delta: #2's first comment:" "  named"
check "$("$TM" list | cut -f1 | tr '\n' ' ')" "beta-2 gamma delta epsilon zeta eta " "  what was filed is moved, the rest stays"
check "$(q 'len(i)')" 2 "  delta's issue is made and its item stays until its comment is"
: > "$T/calls"
out=$("$TM" move --manifest "$M/manifest.json" 2>&1); check "$?" 0 "move again finishes"
has "$out" "filed 1 issues in synthetic/logbook, 1 more found already filed" "  the issue the first run made is not counted as filed again"
check "$(creates)|$(q 'len(i)')|$(q 'len(i["2"]["comments"])')" "1|3|1" "  one create, none twice, the comment on delta's own issue"
check "$(q 'i["2"]["title"]')" "open: Delta left after item [alpha] [delta]" "  an item the first run rewrote is still the same item"

echo "== move: what it filed and what it wrote"
check "$(q '[i[k]["title"] for k in sorted(i)]')" \
  "['open: Alpha breaks [alpha]', 'open: Delta left after item [alpha] [delta]', 'open: Eta [eta]']" "cited ids first, then the list's order"
check "$(q 'sorted({tuple(sorted(x["labels"])) for x in i.values()})')" "[('bug', 'imported')]" "  labelled bug and imported"
a=$(q 'i["1"]["body"]')
for w in "Repo: open" "Where: modules/x/bin/tool" "Class: A" "Size: s" "Auto: yes" "Reversible: yes" "Key: alpha" \
         "Findings (1):" "it reads 2 where 3 are" "Paths it names that main lacked: modules/x/bin/gone"; do
  has "$a" "$w" "  alpha's issue holds $w"
done
check "$(q 'i["1"]["body"].count("@sam")')" 0 "  and mentions nobody"
check "$(q '(__import__("re").findall(r"(?<!`)#[0-9]", i["1"]["title"] + i["1"]["body"]), "`#9`" in i["1"]["body"], "418" in i["1"]["body"])')" \
  "([], True, True)" "  no #N of the item's links to a logbook issue; one in a code span is left"
check "$(q '(len(i["2"]["body"]) <= 4000, i["2"]["body"].count("\n") <= 60, "finding number 1 goes" in i["2"]["body"])')" \
  "(True, True, True)" "a long item's body lists its findings within the brief caps"
check "$(q '"finding number 40 goes wrong" in i["2"]["comments"][0]["body"]')" True "  and its first comment holds it whole"
check "$("$TM" list | cut -f1 | tr '\n' ' ')" "beta-2 gamma epsilon zeta " "TODO.md keeps the owner's items, the tasks and the split vote"
has "$(cat TODO.md)" "it follows $I [alpha]." "  an item that cites a moved one now cites its issue"
check "$(cat src/code.py)" "$(printf '# see %s [alpha]\n# and %s [alpha], `%s [alpha]`, %s\n    [alpha]; %s [gamma] stays' "$I" "$I" "$I" "$I" "$C")" \
  "live citations rewritten in each shape, another item's kept"
check "$(cat src/other.py)" "x = \"$I [delta]\"" "  in every live file"
check "$(cat docs/old-2026-10-01.md)" "see $C [alpha]" "  a record keeps its own"
check "$(python3 -c 'import json,sys; print(sorted(json.load(open(sys.argv[1])).items()))' "$M/todo-moved.json")" \
  "[('alpha', 1), ('delta', 2), ('eta', 3)]" "  and todo-moved.json says which issue each item became"

echo "== move: another filer holds the outbox"
git checkout -q -- . ; gh_reset; cp "$T/manifest.sorted" "$M/manifest.json"
mkdir -p "$T/outbox"
python3 -c 'import fcntl,sys,time; f=open(sys.argv[1],"a+"); fcntl.flock(f, fcntl.LOCK_EX); open(sys.argv[2],"w").close(); time.sleep(60)' "$T/outbox/.lock" "$T/held" &
holder=$!
for _ in $(seq 100); do [ -e "$T/held" ] && break; sleep 0.1; done
out=$(REGATTA_BUG_LOCK_WAIT=1 "$TM" move --manifest "$M/manifest.json" 2>&1); check "$?" 3 "a held outbox stops the move: exit 3"
has "$out" "STOPPED" "  said, not a crash"
check "$(creates)|$(st)" "0|" "  nothing filed, TODO.md as it was"
kill "$holder" 2>/dev/null; wait "$holder" 2>/dev/null

echo "== move: what it leaves"
git checkout -q -- . ; gh_reset; cp "$T/manifest.sorted" "$M/manifest.json"; rm -f "$M/todo-moved.json"
sed -i.bak 's/reads 2 where 3 are/reads 1 where 3 are/' TODO.md && rm TODO.md.bak
python3 - "$T/gh.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
d["repos"]["synthetic/logbook"]["issues"] = {"1": {"number": 1, "title": "open: another defect [eta]", "body": "x",
    "state": "closed", "labels": ["bug"], "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z", "comments": []}}
json.dump(d, open(sys.argv[1], "w"))
PY
out=$("$TM" move --manifest "$M/manifest.json" --dry-run 2>&1); check "$?" 3 "the dry run sees the held key: exit 3"
has "$out" "would leave, the key is another defect's: eta (#1)" "  said"
out=$("$TM" move --manifest "$M/manifest.json" 2>&1); check "$?" 3 "an edited item and a held key are left: exit 3"
has "$out" "left, edited since the sort (run manifest again): alpha" "  the edited item said"
has "$out" "left, the key is another defect's: eta (#1)" "  the held key said"
check "$("$TM" list | cut -f1 | tr '\n' ' ')" "alpha beta-2 gamma epsilon zeta eta " "  both stay in the list"
check "$(q '[("item [alpha]" in c["body"], "item [eta]" in c["body"], I + " [eta]" in c["body"]) for c in i["2"]["comments"]]')" \
  "[(True, True, False)]" "  and an issue cites neither of them as an issue"

echo "== move: an issue retitled between two runs"
git checkout -q -- . ; gh_reset; cp "$T/manifest.sorted" "$M/manifest.json"; rm -f "$M/todo-moved.json"
gh_set fail_comment 1; "$TM" move --manifest "$M/manifest.json" >/dev/null 2>&1
python3 -c 'import json,sys; p=sys.argv[1]; d=json.load(open(p)); d["repos"]["synthetic/logbook"]["issues"]["2"]["title"]="a person renamed this"; json.dump(d,open(p,"w"))' "$T/gh.json"
: > "$T/calls"; "$TM" move --manifest "$M/manifest.json" >/dev/null 2>&1
check "$?|$(creates)|$(q 'len(i)')" "0|1|3" "its marker finds it: only the item never filed is created"

echo "== move: an item retitled and sorted again between two runs"
git checkout -q -- . ; gh_reset; cp "$T/manifest.sorted" "$M/manifest.json"; rm -f "$M/todo-moved.json"
gh_set fail_comment 1; "$TM" move --manifest "$M/manifest.json" >/dev/null 2>&1
sed -i.bak 's/\*\*Delta left after/**Delta still left after/' TODO.md && rm TODO.md.bak
"$TM" manifest --out "$M/manifest.json" >/dev/null 2>&1
: > "$T/calls"; out=$("$TM" move --manifest "$M/manifest.json" 2>&1)
check "$?|$(creates)|$(q 'len(i)')|$(q 'len(i["2"]["comments"])')" "0|1|3|1" "its own issue is finished, none made twice"
hasnt "$out" "another defect's" "  and never held as another defect's"
git checkout -q -- . ; gh_reset; cp "$T/manifest.sorted" "$M/manifest.json"; rm -f "$M/todo-moved.json"
"$TM" move --manifest "$M/manifest.json" >/dev/null 2>&1

echo "== move: a short item edited after its issue was filed"
git checkout -q -- .   # the list as it was: every item's issue is filed already
sed -i.bak 's/only on a live system\./only on a live system; NEWFINDING a second defect added later./' TODO.md && rm TODO.md.bak
"$TM" manifest --out "$M/manifest.json" >/dev/null 2>&1
: > "$T/calls"; out=$("$TM" move --manifest "$M/manifest.json" 2>&1); rc=$?
check "$rc|$(creates)|$(q '[len(i[k]["comments"]) for k in ("1", "3")]')" "0|0|[0, 1]" "its issue takes the new text as a comment, nothing made twice"
has "$(q 'i["3"]["comments"][0]["body"]')" "NEWFINDING a second defect added later" "  the words the list loses are in the logbook"
"$TM" move --manifest "$M/manifest.json" >/dev/null 2>&1
check "$?|$(q 'len(i["3"]["comments"])')" "0|1" "  a run after it posts it once"
git checkout -q -- . ; cp "$T/manifest.sorted" "$M/manifest.json"; "$TM" move --manifest "$M/manifest.json" >/dev/null 2>&1

echo "== move: a citation the first run could not rewrite"
printf 'x = "%s [alpha]"\n' "$C" > src/other.py   # as a run that died before reaching this file left it
"$TM" move --manifest "$M/manifest.json" >/dev/null 2>&1
check "$?|$(cat src/other.py)" "0|x = \"$I [alpha]\"" "the next run rewrites it from todo-moved.json"

echo "== move: another defect filed under a key while it waits for the outbox"
git checkout -q -- . ; gh_reset; cp "$T/manifest.sorted" "$M/manifest.json"; rm -f "$M/todo-moved.json" "$T/held"
python3 -c 'import fcntl,os,sys,time; f=open(sys.argv[1],"a+"); fcntl.flock(f, fcntl.LOCK_EX); open(sys.argv[2],"w").close()
for _ in range(900):
    if os.path.exists(sys.argv[3]): break
    time.sleep(0.1)' "$T/outbox/.lock" "$T/held" "$T/release" &
holder=$!
for _ in $(seq 100); do [ -e "$T/held" ] && break; sleep 0.1; done
REGATTA_BUG_LOCK_WAIT=60 "$TM" move --manifest "$M/manifest.json" > "$T/move.out" 2>&1 &
mover=$!
for _ in $(seq 300); do grep -q 'state=all' "$T/calls" 2>/dev/null && break; sleep 0.1; done
sleep 1
python3 -c 'import json,sys,datetime as d; p=sys.argv[1]; s=json.load(open(p)); now=d.datetime.now(d.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
s["repos"]["synthetic/logbook"].setdefault("issues",{})["9"]={"number":9,"title":"open: another defect [eta]","body":"x","state":"open","labels":["bug"],"created_at":now,"updated_at":now,"comments":[]}
s["repos"]["synthetic/logbook"]["next"]=10
json.dump(s,open(p,"w"))' "$T/gh.json"
: > "$T/release"; wait "$mover"; rc=$?; wait "$holder"
check "$rc" 3 "the key filed meanwhile is held: exit 3"
has "$(cat "$T/move.out")" "left, the key is another defect's: eta (#9)" "  said"
git checkout -q -- . ; gh_reset; cp "$T/manifest.sorted" "$M/manifest.json"; rm -f "$M/todo-moved.json"
mkdir -p "$P/off" && git init -q "$P/off" && cp TODO.md "$P/off/"
out=$("$TM" move "$P/off" --manifest "$M/manifest.json" 2>&1); check "$?" 1 "a repo with filing off: the TODO.md road, nothing written"
check "$(wc -l < "$T/calls" | tr -d ' ')" 0 "  no call"
"$TM" move >/dev/null 2>&1; check "$?" 2 "move with no manifest: usage"

echo "== move: TODO.md stops reading after a create"
git checkout -q -- . ; gh_reset; cp "$T/manifest.sorted" "$M/manifest.json"; rm -f "$M/todo-moved.json"
cat > "$T/nulgh" <<NUL
#!/bin/sh
"$STUB" "\$@"; rc=\$?
case "\$*" in *"POST /repos/synthetic/logbook/issues "*) printf '\\0' >> "$R/TODO.md";; esac
exit \$rc
NUL
chmod +x "$T/nulgh"
out=$(ASK_GH_API="$T/nulgh" "$TM" move --manifest "$M/manifest.json" 2>&1); check "$?" 3 "exit 3, never the nothing-written 1"
has "$out" "run move again" "  said"

echo "== move: an item edited while the move runs"
git checkout -q -- . ; gh_reset; cp "$T/manifest.sorted" "$M/manifest.json"; rm -f "$M/todo-moved.json" "$T/edited"
cat > "$T/editgh" <<EDIT
#!/bin/sh
"$STUB" "\$@"; rc=\$?
case "\$*" in *"POST /repos/synthetic/logbook/issues "*) [ -e "$T/edited" ] || { : > "$T/edited"; sed -i.bak 's/only on a live system\./only on a live system, NEWWORDS./' "$R/TODO.md" && rm -f "$R/TODO.md.bak"; };; esac
exit \$rc
EDIT
chmod +x "$T/editgh"
out=$(ASK_GH_API="$T/editgh" "$TM" move --manifest "$M/manifest.json" 2>&1); check "$?" 3 "exit 3"
has "$out" "left, edited while the move ran: [eta] stays in TODO.md" "  named"
check "$("$TM" list | cut -f1 | tr '\n' ' ')|$(grep -c NEWWORDS TODO.md)" "beta-2 gamma epsilon zeta eta |1" "  the item and its new words stay; the others move"
check "$(python3 -c 'import json,sys; print(sorted(json.load(open(sys.argv[1]))))' "$M/todo-moved.json")" "['alpha', 'delta']" \
  "  and the record names only what left the list, so lint does not read eta as brought back"

echo "== move: a refusal of GitHub's rate limit"
git checkout -q -- . ; gh_reset; cp "$T/manifest.sorted" "$M/manifest.json"; rm -f "$M/todo-moved.json"
cat > "$T/limitgh" <<LIMIT
#!/bin/sh
case "\$*" in *"POST /repos/synthetic/logbook/issues "*) echo 'gh: You have exceeded a secondary rate limit (HTTP 403)' >&2; exit 1;; esac
exec "$STUB" "\$@"
LIMIT
chmod +x "$T/limitgh"
out=$(ASK_GH_API="$T/limitgh" "$TM" move --manifest "$M/manifest.json" 2>&1); check "$?" 3 "exit 3"
has "$out" "after a wait of a minute or more" "  the stop says to wait"

echo "== move: --limit counts what can be filed"
git checkout -q -- . ; gh_reset; cp "$T/manifest.sorted" "$M/manifest.json"; rm -f "$M/todo-moved.json"
python3 - "$T/gh.json" <<'PY2'
import json, sys
d = json.load(open(sys.argv[1]))
d["repos"]["synthetic/logbook"]["issues"] = {"1": {"number": 1, "title": "open: another defect [alpha]", "body": "x",
    "state": "open", "labels": ["bug"], "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z", "comments": []}}
json.dump(d, open(sys.argv[1], "w"))
PY2
: > "$T/calls"; out=$("$TM" move --manifest "$M/manifest.json" --limit 1 2>&1)
check "$(creates)|$(q 'sorted(x["title"] for x in i.values())')" "1|['open: Delta left after item [alpha] [delta]', 'open: another defect [alpha]']" \
  "a held key at the head takes no place: --limit 1 files one"

echo "== move: a mention the rewrite cannot read"
git checkout -q -- . ; gh_reset; cp "$T/manifest.sorted" "$M/manifest.json"; rm -f "$M/todo-moved.json"
printf 'x = "%s " "[eta]"\n' "$C" > src/split.py
printf 'echo "case [eta] a fixture id"\n' > src/fixture.sh
printf 'y = ("%s " \\\n     "[eta]")\n' "$C" > src/split2.py
printf '# TODO [eta]: re-check on Linux\n[eta]: https://example.com/eta\n' > src/colon.py
out=$("$TM" move --manifest "$M/manifest.json" 2>&1); check "$?" 3 "a mention left by hand: exit 3, never 0"
has "$out" "left by hand, a mention the rewrite does not read: src/split.py:1 [eta]" "  named"
hasnt "$out" "src/fixture.sh" "  an id with no TODO word before it is no citation"
has "$out" "src/split2.py:2 [eta]" "  a line joined by one backslash is named"
has "$out" "src/colon.py:1 [eta]" "  a colon after the id is named"
hasnt "$out" "src/colon.py:2" "  a reference-link definition is not"
rm -f src/split.py src/split2.py src/colon.py src/fixture.sh

echo "== lint: a moved item a merge brought back"
git checkout -q -- . ; mkdir -p docs/move && printf '{"alpha": 1}\n' > docs/move/todo-moved.json
out=$("$TM" lint 2>&1); check "$?" 1 "the lint fails it"
has "$out" "[alpha] was moved into the logbook" "  named"
rm -rf docs/move
mkdir -p docs/move && printf '{"alpha": 1}\n=======\n' > docs/move/todo-moved.json
out=$("$TM" lint 2>&1); check "$?" 1 "a move record that does not read fails the lint"
has "$out" "docs/move/todo-moved.json: a move record that does not read" "  named"
rm -rf docs/move

echo "== the pieces: findings, head, citations"
cat > "$T/unit.py" <<'PY'
import importlib.util, importlib.machinery, sys
loader = importlib.machinery.SourceFileLoader("tm", sys.argv[1])
tm = importlib.util.module_from_spec(importlib.util.spec_from_loader("tm", loader))
loader.exec_module(tm)
ti = tm.importer()
cite = "TODO" ".md"
print(len(ti.split_findings("- [xx] **T** the call f(a) returns a wrong value when the list is empty, every time")))
h = ti.head_of({"kinds": ["bug-auto", "bug-auto"], "finding_classes": ["a", "none", "none", "none"]})
print(h["size"], h["auto"])
print(ti.head_of({"kinds": ["bug-auto", "bug-auto"], "finding_classes": ["d", "none"]})["note"])
print(ti.cite_issue(tm, "see `the %s` [alpha] x" % cite, {"alpha"}))
old = "- [xx] old, see %s [alpha]" % cite
I = "issue"
for now in (f"- [xx] old, see {I} [alpha]", f"- [xx] old, see {I} [alpha], and a person's new words"):
    ti.blocks_of = lambda tm, repo, now=now: [{"id": "xx", "sha": ti.sha_of(now), "block": now}]
    doc = {"items": [{"id": "xx", "sha": ti.sha_of(old)}]}
    print(ti.restamp(tm, ".", doc, {"xx": {"sha": ti.sha_of(old), "block": old}}, {"alpha"}))
print(ti.left_cites(tm, sys.argv[2], {"alpha"}))
name = tm.core().OWNER_NAME
tail = " goes wrong in a way that takes a whole line to say"
stray = "- [xx] **T** (1) we don`t%s (2) two%s (3) three%s (4) four%s" % ((tail,) * 4)
smile = "- [xx] **T** one :(%s; two%s; three%s; four%s" % ((tail,) * 4)
print(len(ti.split_findings(stray)), len(ti.split_findings(smile)))
print(ti.owner_marked("- [xx] **Sam:** pick one", name), ti.owner_marked("- [xx] **the owner:** pick one", name))
marked = "- [xx] **T** (a) one%s; (b) two%s (j) ten%s" % ((tail,) * 3)
print(" ".join(f.split()[0] for f in ti.split_findings(marked)))
ranged = "- [xx] **T** , named, not fixed; the review's (a)–(e) are fixed in the next step, each with its case (i) one%s" % tail
got = ti.split_findings(ranged)
print(len(got), got[0].startswith(", named, not fixed; the review's (a)–(e) are"), got[-1].startswith("(i) one"))
print(ti.split_findings("- [xx] **T** all short; (a) too"))
piece = "it breaks, see %s [ab], " % cite
piece += "x" * (41 - len(piece))
block = "- [xx] **T** (1) the first finding goes wrong in a long long way; (2) %s; (3) the third finding goes wrong in a long way too" % piece
a, _ = tm.ask()
entry = {"id": "xx", "sha": ti.sha_of(block), "found": [], "missing": [], "class": "A", "size": "m", "auto": "no, a test",
         "reversible": "unknown", "note": ""}
body = ti.issue_of(tm, a, "synthetic/logbook", "open", entry, block, "abc")[1]
print(ti.neutral(tm, "see %s [ab], (`issue\n  [ab]` reads #12)" % cite) == "see item [ab], (`issue\n  [ab]` reads #12)")
print(ti.unlinked("see #12\n```\ngrep -n '#12' f\n```\nand `#3`") == "see #\u200b12\n```\ngrep -n '#12' f\n```\nand `#3`")
n = len(ti.split_findings(ti.neutral(tm, block)))
print(n == len(ti.split_findings(ti.neutral(tm, ti.cite_issue(tm, block, {"ab"})))), "Findings (%d):" % n in body, "item [ab]" in body, ti.TEXT_NOTE % ti.sha_of(ti.neutral(tm, block)) in body)
print(ti.neutral(tm, "don`t; see %s [ab] and later `x` y" % cite) == "don`t; see item [ab] and later `x` y")
print(ti.unlinked("https://h/a#12 [l](https://h/p#3) #4\n~~~\ngrep '#5' f\n~~~\n") == "https://h/a#12 [l](https://h/p#3) #\u200b4\n~~~\ngrep '#5' f\n~~~\n")
PY
U="$P/units"; git init -q "$U"; mkdir -p "$U/src"
printf '# see (%s\n# [alpha]) and TODO [alpha]\n# once [alpha] lands; %s [alpha] stays\n' "$C" "$I" > "$U/src/a.py"
git -C "$U" add -A
echo Sam > "$(cfg_own regatta/owner)"
got=$(python3 "$T/unit.py" "$TM" "$U" 2>&1)
rm -f "$(cfg_own regatta/owner)"
cat > "$T/want" <<'OUT'
1
s yes
no finding classed A or B (B is the logbook's lowest)
see `the issue` [alpha] x
True
False
['src/a.py:2 [alpha]', 'src/a.py:2 [alpha]']
4 4
True True
(a) (b) (j)
2 True True
['all short; (a) too']
True
True
True True True True
True
True
OUT
check "$got" "$(cat "$T/want")" "a call is no finding mark; a piece classed none is no finding; a code span closes; restamp takes the rewrite alone; leftovers are named; the owner's name is the config's; a finding keeps its mark, a range cuts nothing, a short first piece leads into the next; an issue lists the findings the manifest classed, its text's sha on it; a fenced block keeps its #N; a quoted citation stays as quoted; a stray backtick opens no span; a URL and a ~~~ fence keep their #N"
python3 - "$B/../../regatta/settings/models.json" "$T/off.json" <<'PY'
import json, sys
t = json.load(open(sys.argv[1]))
t["sites"]["todo.kind"]["provider"] = "off"
json.dump(t, open(sys.argv[2], "w"))
PY
out=$(GATE_TABLE="$T/off.json" "$TM" manifest --out "$T/off-manifest.json" 2>&1); check "$?" 3 "a sort's row off: exit 3"
has "$out" "no sort, so no manifest" "  said"

python3 - "$TM" "$T" "$B/../tests/test_todo_import.sh" "$B/../../helm/tests/test_backlog.py" "$B/../../keel/tests/paste-paths.sh" <<'PY'
import importlib.machinery, importlib.util, sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
ld = importlib.machinery.SourceFileLoader("online_todo", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(m)
c = SimpleNamespace(read_registry=lambda: ({"repos": {}}, False), git_checkout=lambda r: r, repo_key=lambda r: "open")
rows = [{"number": 1, "title": "open: fixed [alpha]", "body": "Repo: open", "state": "closed"},
        {"number": 2, "title": "foreign: fixed [beta]", "body": "Repo: foreign\nKey: beta"},
        {"number": 3, "title": "open: PR [gamma]", "body": "Repo: open\nKey: gamma", "pull_request": {}}]
calls = []
def pages(dest, query, pages=30):
    assert (dest, query) == ("synthetic/logbook", "state=all")
    assert pages * 100 > 3000, "the online read is bounded past ask's 3,000-row lookup"
    calls.append(1)
    return rows, None
a = SimpleNamespace(issue_pages=pages)
with patch.object(m, "cmd_lint", return_value=0) as lint:
    assert m.main(["lint", sys.argv[2], "--online"]) == 0
    assert lint.call_args.args[-1] is True
with patch.object(m, "core", return_value=c), patch.object(m, "issues_value", return_value=("logbook", None)), \
     patch.object(m, "session_places", return_value=([sys.argv[2]], None)), \
     patch.object(m, "route_of", return_value=("synthetic/logbook", None)), patch.object(m, "ask", return_value=(a, None)):
    assert m.online_keys(sys.argv[2], {"alpha"}) == []
    assert len(m.online_keys(sys.argv[2], {"beta", "gamma"})) == 2
    with patch.object(m, "issues_value", return_value=(None, "no `issues` key for it")):
        assert m.online_keys(sys.argv[2], {"missing"}) == []
    with patch.object(m, "route_of", return_value=(None, "filing is off: a guarded repo's bugs are never filed")):
        assert m.online_keys(sys.argv[2], {"missing"}) == [], "a route off by policy keeps the offline road"
    guarded_session = lambda repo, places, to=None: (None, "filing is off: a guarded repo, or a session in one, files nothing") \
        if places else ("synthetic/logbook", None)
    with patch.object(m, "route_of", side_effect=guarded_session):
        assert "unread route" in m.online_keys(sys.argv[2], {"alpha"})[0], "a session's own fence never passes a repo's lint"
    with patch.object(m, "route_of", return_value=(None, "filing is off: the session's scope cannot be judged")):
        assert "unread route" in m.online_keys(sys.argv[2], {"alpha"})[0], "an off that is a failed read stays unread"
    with patch.object(m, "session_places", return_value=(None, "the session's scope did not read")):
        assert "unread route" in m.online_keys(sys.argv[2], {"alpha"})[0], "a session that cannot be judged is unread"
    assert len(calls) == 2
    rows[0].update(title="renamed by a person", body="Repo: open\nKey: alpha")
    assert m.online_keys(sys.argv[2], {"alpha"}) == []
    rows[0].update(body="Repo: open\r\nKey: alpha\r\n")   # a body edited on github.com keeps CRLF
    assert m.online_keys(sys.argv[2], {"alpha"}) == []
    assert len(m.online_keys(sys.argv[2], {"beta", "gamma"})) == 2
    with patch.object(a, "issue_pages", return_value=(None, "page 2 failed")):
        assert "unread" in m.online_keys(sys.argv[2], {"alpha"})[0]
    with patch.object(c, "read_registry", return_value=(None, True)):
        assert "unread registry" in m.online_keys(sys.argv[2], {"alpha"})[0]
    rows.clear()
    for arg in sys.argv[3:]:
        source = Path(arg).resolve()
        if not source.is_file():
            print("skipped absent peer fixture:", source.name)
            continue
        with patch.object(m, "repo_files", return_value=[source.name]):
            assert m.cmd_lint(str(source.parent), online=True) == 0, "synthetic issue citations in " + source.name
print("S17: online lint checks closed issues, repo identity and complete reads; filing off reads no issues")
PY
check "$?" 0 "S17: online issue keys"
[ "$fails" -eq 0 ] && echo "todo-import: all passed" || echo "todo-import: $fails failed"
[ "$fails" -eq 0 ]
