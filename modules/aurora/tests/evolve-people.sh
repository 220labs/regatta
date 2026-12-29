#!/usr/bin/env bash
# evolve's lens 7: `evolve people` — who a scope's committed TODO.md and docs wait on, aged and oldest first, the
# undated counted, the done left out; `helm/people` read or said to be absent; what is not read said, never nothing
# waiting; a scope's items in that scope's own report alone. Synthetic names and repos under a scratch HOME, config
# dir and projects folder. No network, no `claude`.
#   bash modules/aurora/tests/evolve-people.sh
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
set -u
D="$(cd "$(dirname "$0")/.." && pwd -P)"
E="$D/bin/evolve"
T="$(mktemp -d)" && [ -n "$T" ] || exit 1
T="$(cd "$T" && pwd -P)"
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
trap 'rm -rf "$T"' EXIT
for v in $(env | sed -n 's/^\(REGATTA[A-Za-z0-9_]*\)=.*/\1/p; s/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(EVOLVE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(DISPATCH_[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset ACCOUNTS_FILE ASKS_STATE BEACON_CONFIG
export HOME="$T/h" REGATTA_CONFIG="$T/config" GIT_CONFIG_GLOBAL="$T/gitconfig"
printf '[user]\n\tname = t\n\temail = t\n[init]\n\tdefaultBranch = main\n' > "$GIT_CONFIG_GLOBAL"
P="$T/projects"; L="$T/log"; C="$(cfg_own)"
mkdir -p "$HOME" "$C/regatta" "$C/helm" "$P" "$L"
printf '%s\n' "$P" > "$C/regatta/projects"; printf '%s\n' "$L" > "$C/regatta/log-dir"; printf 'Olga\n' > "$C/regatta/owner"
export EVOLVE_STATE="$L/aurora/evolve" CLAUDE_REPOS_JSON="$C/repos.json"
fails=0
cat > "$T/j.py" <<'PY'
import json, sys
d = json.load(sys.stdin)
near = lambda n, want: want <= n <= want + 1   # midnight may pass between the fixture and the read
who = lambda: [w["who"] for w in d["dated"]]
print(eval(sys.argv[1]))
PY
j() { python3 "$T/j.py" "$1"; }
ago() { python3 -c 'import datetime as d, sys; print(d.date.today() - d.timedelta(days=int(sys.argv[1])))' "$1"; }
save() { git -C "$P/$1" add -A; git -C "$P/$1" commit -qm "$2"; }
for r in yard-app yard-docs other-app sealed-app; do mkdir -p "$P/$r"; git -C "$P/$r" init -q; printf '# %s\n' "$r" > "$P/$r/AGENTS.md"; save "$r" init; done
cat > "$C/repos.json" <<'J'
{"repos": {"yard-app": {}, "yard-docs": {}, "other-app": {}, "sealed-app": {}, "gone-app": {}},
 "scopes": {"yard": {"repos": ["yard-app", "yard-docs"]}, "other": {"repos": ["other-app"]},
            "wide": {"repos": ["other-app", "sealed-*"]}, "partly": {"repos": ["yard-app", "gone-app"]}, "gone": {"repos": ["gone-app"]},
            "sealed": {"repos": ["sealed-app"], "confidential": true}}}
J
D39=$(ago 39); D10=$(ago 10); D3=$(ago 3); AHEAD=$(ago -30)

echo "evolve people — one dated, one undated and one done item"
cat > "$P/yard-app/TODO.md" <<MD
# TODO

- [cable] **The rack cable** — waiting on Sam since $D39: he brings it.
- [keys] The spare keys wait for Sam.
- [x] The invoice waits on Sam since $D39.
MD
save yard-app todo
printf -- '- [desk] The desk waits on Rita since %s.\n' "$D10" > "$P/other-app/TODO.md"; save other-app todo
printf -- '- [ledger] The ledger waits on Quentin since %s.\n' "$D10" > "$P/sealed-app/TODO.md"; save sealed-app todo
out=$("$E" people --scope yard --json); rc=$?
check "$rc $(echo "$out" | j '[(w["who"], w["since"], near(w["days"], 39), w["repo"], w["path"], w["line"]) for w in d["dated"]], d["undated"]')" \
  "0 ([('Sam', '$D39', True, 'yard-app', 'TODO.md', 3)], 1)" "one aged line naming its place, one count, the done item in neither: exit 0"
check "$(echo "$out" | j 'd["helm_people"]["state"], d["helm_people"]["names"]')" "('absent', [])" "no helm/people: said to be absent"
txt=$("$E" people --scope yard)
check "$(printf '%s\n' "$txt" | grep -cE '^ +(39|40) d  since .* Sam \(not in helm/people\)  yard-app/TODO.md:3 ') $(printf '%s\n' "$txt" | grep -c 'helm/people: absent') $(printf '%s\n' "$txt" | grep -c '1 dated wait on a named person, 1 with no date (2 repos read)')" "1 1 1" "  the text form says the same three things"

echo "evolve people — a scope's items stay in its own report"
check "$(echo "$out$txt" | grep -c -i 'rita\|quentin')" 0 "another scope's items never appear"
out=$("$E" people --scope wide --json); rc=$?
check "$rc $(echo "$out" | j 'who()') $(echo "$out" | grep -c -i 'quentin\|sealed')" "0 ['Rita'] 0" "an open scope whose glob takes a confidential repo: that repo neither read nor named"
out=$("$E" people --scope sealed --json); rc=$?
check "$rc $(echo "$out" | j 'who(), d["scope"].startswith("confidential:")')" "0 (['Quentin'], True)" "the confidential scope's own report lists its item, under its marker"
check "$(find "$L" -type f | grep -c .)" 0 "nothing is recorded anywhere"

echo "evolve people — what is not read is said"
out=$("$E" people --scope partly --json); rc=$?
check "$rc $(echo "$out" | j 'd["state"], who(), d["not_read"]')" "1 ('observed', ['Sam'], ['gone-app: not on this host'])" "a repo not on this host is named: exit 1"
out=$("$E" people --scope gone); rc=$?
check "$rc $(echo "$out" | grep -c 'nothing is known of its waits') $(echo "$out" | grep -c '0 dated')" "1 1 0" "no repo read: never told as nothing waiting"
mkdir -p "$P/shut-dir/in"; chmod 000 "$P/shut-dir"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["scopes"]["walled"] = {"repos": ["yard-app", sys.argv[2]]}; json.dump(d, open(sys.argv[1], "w"))' "$(cfg_own repos.json)" "$P/shut-dir/in"
out=$("$E" people --scope walled --json); rc=$?; chmod 700 "$P/shut-dir"
check "$rc $(echo "$out" | j 'who(), len(d["not_read"])')" "1 (['Sam'], 1)" "a member this login may not look into: said as not read, the others read"
"$E" people --scope nobody > /dev/null 2>&1; check "$?" 2 "a scope the registry lacks: exit 2"

echo "evolve people — helm/people"
printf 'Olga\nSam\n' > "$(cfg_own helm/people)"
cat > "$P/yard-app/TODO.md" <<MD
- waits on sam since $D3
- @olga pays the bill ($D10)
- waits on Wanda since $D3
MD
save yard-app names
out=$("$E" people --scope yard --json)
check "$(echo "$out" | j '[(w["who"], w["listed"], w["owner"]) for w in d["dated"]], d["helm_people"]["state"], d["helm_people"]["waited_on"]')" \
  "([('Olga', True, True), ('Sam', True, False), ('Wanda', False, False)], 'read', ['Olga', 'Sam'])" "a listed name counts in any case and as an @tag, an unlisted one marked, the owner too, oldest first"
rm -f "$(cfg_own helm/people)"; mkdir "$(cfg_own helm/people)"
out=$("$E" people --scope yard --json); rc=$?
check "$rc $(echo "$out" | j 'd["helm_people"]["state"], who()')" "1 ('unread', ['Olga', 'Wanda'])" "a helm/people that does not read is unread, never absent (exit 1), and the waits still are: the owner by config, Wanda by shape"
rmdir "$(cfg_own helm/people)"
check "$("$E" people --scope yard --json | j '[(w["who"], w["listed"], w["owner"]) for w in d["dated"]], d["helm_people"]')" \
  "([('Olga', False, True), ('Wanda', False, False)], {'state': 'absent', 'names': [], 'waited_on': []})" "with no list the owner is still known, as helm has it"

echo "evolve people — committed text alone, and which text"
printf -- '- waits on Draft since %s\n' "$D3" >> "$P/yard-app/TODO.md"
mkdir -p "$P/yard-docs/docs/record" "$P/yard-docs/dreams"
cat > "$P/yard-docs/docs/plan.md" <<MD
# Plan
Status: open

The gate is blocked by Nadia since $D10, and nothing waits on Boris ($D10).

| step | state |
| --- | --- |
| S1 | awaiting Lena ($D3) |
| S2 | done | waits on Viktor ($D3) |

- Owed by Timur: the two switches (asked $D39),
  and also owed by Timur the rule (asked $D10).
- Kofi still owes the photos, by $AHEAD.
- Waiting-On: Priya $D3
- ~~waits on Struck since $D3~~
- waits on S3 and CI since $D3, and has to wait for Monday
- \`waits on Coded since $D3\`
- the parts ($D10)
  - wait: nothing
  - these wait for Mira

\`\`\`
waits on Fenced since $D3
\`\`\`
<!-- waits on Comment since $D3 -->

## Done
- waits on Closed since $D3
MD
printf 'Status: superseded\n\n- waits on Old since %s\n' "$D3" > "$P/yard-docs/docs/old.md"
printf -- '- waits on History since %s\n' "$D3" | tee "$P/yard-docs/docs/record/x.md" "$P/yard-docs/dreams/x.md" > "$P/yard-docs/CHANGELOG.md"
save yard-docs docs
out=$("$E" people --scope yard --json)
check "$(echo "$out" | j 'sorted((w["who"], w["since"]) for w in d["dated"] if w["repo"] == "yard-docs")')" \
  "[('Lena', '$D3'), ('Mira', '$D10'), ('Nadia', '$D10'), ('Priya', '$D3'), ('Timur', '$D39'), ('Timur', '$D10')]" \
  "each phrasing read; code, comments, struck, done and superseded text, records and changelogs left out; a sub-item takes its parent's date"
check "$(echo "$out" | j 'd["undated"], [w["days"] for w in d["dated"]] == sorted((w["days"] for w in d["dated"]), reverse=True), "Draft" in who()')" "(1, True, False)" \
  "a deadline ahead dates no wait (Kofi, counted), oldest first across repos, an uncommitted line unread"
check "$("$E" people --scope yard --limit 3 | grep -c '^ *[0-9]* d  since') $("$E" people --scope yard --limit 3 | grep -c '… 5 more, newer')" "3 1" "--limit says how many lines it leaves out"
git -C "$P/yard-docs" rm -q docs/plan.md; printf -- '- one\n\n  ```\n  open\n\n- waits on Sam since %s\n' "$D3" > "$P/yard-docs/docs/fence.md"; save yard-docs fence
check "$("$E" people --scope yard --json | j '[w["line"] for w in d["dated"] if w["repo"] == "yard-docs"]')" "[6]" "a fence left open in a list item ends with the item"

echo "evolve people — the shapes the reviews found misread"
cat > "$T/text.py" <<'PY'
"""The shapes the reviews found misread, straight through read_text: (dated [(who, month-day)], undated)."""
import datetime, sys, time
sys.path.insert(0, sys.argv[1])
import evolve_people as p
T, S, N, bad = datetime.date(2026, 12, 27), [("Sam", "12-01")], ([], 0), []


def t(src, want, names=(), todo=False):
    dated, undated = p.read_text(src, p.Names(names), T, todo)
    got = ([(x["who"], x["since"][5:]) for x in dated], undated)
    if got != want:
        bad.append((src, got, want))


def u(src, want, names=()):
    got = {x["who"] for x in p.read_text(src, p.Names(names), T)[0]}
    if got != want:
        bad.append((src, got, want))


t('- The invoice is not paid and waits on Sam since 2026-12-01.',(S,0))
t('- No quote yet waits on Sam since 2026-12-01',(S,0))
t('- not yet waiting on Sam since 2026-12-01',N)
t('- it no longer waits on Sam since 2026-12-01',N)
t('- no step waits on Sam (2026-12-01)',N)
t("- can't close and waiting for Sam since 2026-12-01",(S,0))
for f in ('Owed-By: Sam 2026-12-01','owed by Sam 2026-12-01','The gate is blocked by Sam 2026-12-01 (plan of 2026-10-01).'): t('- '+f,(S,0))
t('- waits on Sam, due Sat 2026-12-26',([],1))
t('- asked 2026-12-01: a long story here about it, waits on Sam, due on 2026-12-20',(S,0))
t('- waits on Sam, deadline 2026-12-20',([],1))
t('- [a] Fix\n  status: done\n- [b] waits on Sam since 2026-12-01',(S,0),todo=True)
t('- [a] Fix\n  status: done\n- [b] waits on Sam since 2026-12-01',(S,0))
t('# P\nStatus: building\n\n## Phase 1\nStatus: done\n\n- waits on Rita (2026-12-02)\n\n## Phase 2\nStatus: open\n\nIt waits on Sam since 2026-12-01.',(S,0))
t('# P\n```\nStatus: done\n```\nwaits on Sam since 2026-12-01',(S,0))
t('Status: open\n\n### S1\nstatus: done\n### S2\nwaits on Sam since 2026-12-01',(S,0))
for w in ('built — 3 of 3','completed','measured','superseded','**done**'): t('# D\nTask: x\nStatus: %s\n\n- waits on Sam since 2026-12-01'%w,N)
t('---\ntitle: x\nstatus: done\n---\n# D\n- waits on Sam since 2026-12-01',N)
t('---\ntitle: x\nstatus: open\n---\n# D\n- waits on Sam since 2026-12-01',(S,0))
t('## Completed\n- waits on Sam since 2026-12-01',N)
t('## Done 2026-12-02\n- waits on Sam since 2026-12-01',N)
t('## Done (all)\n### x\n- waits on Sam since 2026-12-01\n## Open\n- waits on Sam since 2026-12-01',(S,0))
for h in ('## Landed — and what is still open','# Done','## Done means','# Landed indicator — x'): t(h+'\n- waits on Sam since 2026-12-01',(S,0))
t('- Closed-beta invites wait on Sam since 2026-12-01',(S,0))
t('- Done - waits on Sam since 2026-12-01',N)
t('- **Built** 2026-12-01, waits on Sam to try it',(S,0))
t('| S | done 2026-12-01 | waits on V (2026-12-10) |\n| S2 | ✅ done | waits on Viktor (2026-12-10) |\n| S3 | done (x) | waits on Viktor (2026-12-10) |\n| S4 | open | waits on Sam (2026-12-01) |',(S,0))
t("- waits on O'Brien since 2026-12-01",([("O'Brien",'12-01')],0),["O'Brien"])
t("- waits on O'Brien since 2026-12-01",([("O'Brien",'12-01')],0))
t("- O'Brien still owes a quote since 2026-12-01",([("O'Brien",'12-01')],0),["O'Brien"])
t("- waits on mary ann's key since 2026-12-01",([("Mary Ann",'12-01')],0),["Mary Ann","Mary"])
t("- waits on Sam's key since 2026-12-01",(S,0))
t("- waits on Sam's key since 2026-12-01",(S,0),['Sam'])
t('- waits on [Sam](people/sam.md) since 2026-12-01',(S,0))
t('- waits on [[Sam]] since 2026-12-01',(S,0))
t('- [Sam](x.md) still owes it since 2026-12-01',(S,0))
t('- waits on **Sam** since 2026-12-01',(S,0))
u('- waits on Sam, Rita and Kofi since 2026-12-01',{'Sam','Rita','Kofi'})
u('- waits on Sam, Rita, and Kofi since 2026-12-01',{'Sam','Rita','Kofi'})
u('- waits on Sam and Rita since 2026-12-01',{'Sam','Rita'})
u('- waits on Sam, and Rita builds it since 2026-12-01',{'Sam'})
u('- waits on Sam, Rita (2026-12-01)',{'Sam','Rita'},['Rita'])
u('- waits on Sam, Then it goes (2026-12-01)',{'Sam'})
t('- [a] the pump <!-- note:\n  waits on Sam since 2026-12-01 -->',N)
t('- a <!-- x\n y --> waits on Sam since 2026-12-01',(S,0))
t('- see `<!--` here\n- waits on Sam since 2026-12-01\n- `-->`',(S,0))
t('<!-- a\n\nb -->\nwaits on Sam since 2026-12-01',(S,0))
t('- ~~Send~~\n  - waits on Sam since 2026-12-01',N)
t('- waits on Sam ~~since 2026-10-01~~ since 2026-12-01',(S,0))
t('- 2026-12-01 the thing waits on @Sam. Chased 2026-12-20',([('Sam','12-01')],0),['Sam'],True)
for line in ("Waits on: Sam since 2026-12-01", "**Waits on:** Sam, since 2026-12-01", "Waiting on: Sam (2026-12-01)", "blocked by: Sam 2026-12-01", "owed by: Sam 2026-12-01",
             "waits on Dr. Sam since 2026-12-01", "since 2026-12-01 this waits on Sam, chased 2026-12-20", "waits on Sam since 2026-12-01; PR status: closed",
             "**Done: the first part.** The second waits on Sam since 2026-12-01", "Nobody owes it; waits on Sam since 2026-12-01", "waits on Sam (chased 2026-12-20) since 2026-12-01"):
    t("- " + line, (S, 0))
for tail in ("Next check: 2026-12-20", "ETA 2026-12-20", "promised for 2026-12-20", "Expected 2026-12-20.", "deadline was 2026-12-20"):
    t("- waits on Sam. " + tail, ([], 1))
for line in ("it **no longer** waits on Sam since 2026-12-01", "it is **not** waiting on Sam since 2026-12-01", "Nobody owes the board anything (2026-12-01)", "waits on Monday since 2026-12-01",
             "[a] DONE 2026-12-10: waits on Sam since 2026-12-01", "Landed 2026-12-20, waits on Sam since 2026-12-01", "[a] The cable waits on Sam since 2026-12-01. Status: done"):
    t("- " + line, N)
R = [("Sam", "12-01"), ("Rita", "12-10")]
t("- waits on Sam since 2026-12-01 and on Rita since 2026-12-10", (R, 0))
t("- waits on Sam (2026-12-01) and Rita (2026-12-10)", (R, 0))
t("- waits on Sam (2026-12-01) and Rita builds it", (S, 0), ["Rita", "Sam"])
for line in ("Sam and on Rita since 2026-12-01", "Sam's cable and Rita's keys since 2026-12-01", "Sam/Rita since 2026-12-01", "Sam + Rita since 2026-12-01", "both Sam and Rita since 2026-12-01"):
    u("- waits on " + line, {"Sam", "Rita"})
for head in ("built, not deployed", "done except S4", "built. Some landings wait on the owner"):
    t("# D\nStatus: %s\n\n- waits on Sam since 2026-12-01" % head, (S, 0))
t("# D\nStatus: done, nothing left\n\n- waits on Sam since 2026-12-01", N)
t("## Done ✅\n- waits on Sam since 2026-12-01", N)
t("| step | built | live |\n| --- | --- | --- |\n| S1 | ✅ | waits on Sam since 2026-12-01 |\n| S2 | waits on Rita (2026-12-10) | ✅ |", (S, 0))
t("| step | part | state |\n| --- | --- | --- |\n| S1 | done | waits on Sam since 2026-12-01 |\n| S2 | waits on Rita (2026-12-10) | landed |\n| S3 | wait for Viktor | 2026-12-01 |", ([("Sam", "12-01"), ("Viktor", "12-01")], 0))
D1, D10, W = "2026-12-01", "2026-12-10", "waits on Sam since 2026-12-01"
RS = ["Rita", "Sam"]
# who a list names: a clause that starts with a name, another preposition and a thing's owner add nobody
for line in ("since 2026-12-01, for Acme", "(2026-12-01), from Berlin", "since 2026-12-01, Rita builds the rest", "since 2026-12-01, and Rita's branch is merged",
             "since 2026-12-01, Rita has the rest", "(2026-12-01) and Rita, who builds it, is here", "since 2026-12-01 and for Acme it matters"):
    t("- waits on Sam " + line, (S, 0), RS)
t("- blocked by Sam, from Globex, since 2026-12-01", (S, 0))
t("- waits on Sam, Rita builds the rest since 2026-12-01", (S, 0), RS)
t("- waits on CI and Sam since 2026-12-01", (S, 0))
for line in ("Sam 2026-12-01 and on Rita 2026-12-10", "**Sam** since 2026-12-01 and on **Rita** since 2026-12-10", "Sam since `2026-12-01` and on Rita since `2026-12-10`",
             "Sam `2026-12-01` and Rita `2026-12-10`", "Sam (2026-12-01), Rita (2026-12-10)", "**Sam since 2026-12-01** and **Rita since 2026-12-10**",
             "Sam (asked 2026-12-01) and Rita (asked 2026-12-10)", "Sam, 2026-12-01, and Rita, 2026-12-10"):
    t("- waits on " + line, (R, 0), RS)
for line in ("**Sam** and **Rita** since 2026-12-01", "Sam's PR and Rita's review since 2026-12-01", "Sam's PR and on Rita since 2026-12-01", "_Sam_ and _Rita_ since 2026-12-01",
             "Sam (the key) and Rita (the lock) since 2026-12-01", "Sam's key and Rita's, since 2026-12-01", "[Sam](a.md) and [Rita](b.md) since 2026-12-01"):
    u("- waits on " + line, {"Sam", "Rita"})
u("- waits on Sam, Rita, Kofi since 2026-12-01", {"Sam", "Rita", "Kofi"}, ["Sam", "Rita", "Kofi"])
# a status that says it is over, whatever word stands behind it, and one that names work left, on its line or the next
for line in ("- **S3 — The key** · %s · status: done 2026-12-10 claude/x — built, not deployed", "- %s · status: superseded — not built (2026-12-02)", "- %s - status: done", "- %s · status: done, 2026-12-10, not deployed",
             "- %s [status: done]", "- [cable] status: done\n  %s", "| S1 | %s | status: done |"):
    t(line % W, N if "cable" not in line else (S, 0))
t("- [cable] status: done\n  The cable was waiting on Sam since 2026-12-01", N)
t("- [cable] The rack\n  - %s\n- [b] status: done 2026-12-10\n  %s" % (W, W.replace("Sam", "Rita")), ([("Sam", "12-01"), ("Rita", "12-01")], 0))
for st in ("closed, not needed", "done, no work left", "dropped - not worth building", "superseded by plan-b.md, not built", "closed, no longer waiting", "done. No decision open",
           "closed. The cause did not hold", "done, nothing waits"):
    t("# D\nStatus: %s\n\n- %s" % (st, W), N)
    t("Status: open\n\n## S1\nStatus: %s\n\n- %s" % (st, W), N)
for st in ("built and checked on the branch,\nnot deployed", "built, checked;\nS4 waits on Rita", "done for S1 to S3,\nS4 is still open", "done.\nLeft: S4", "complete. It is live\nand proven. Left: the owner's look"):
    t("# D\nStatus: %s\n\n%s" % (st, W), (S, 0) if "Rita" not in st else (S, 1))
    t("Status: open\n\n## S1\nStatus: %s\n\n- %s" % (st, W), (S, 0) if "Rita" not in st else (S, 1))
# a table's own status column, and the cells of a row with an empty first one
for head, cells in (("ask | outcome | status", "asked | done"), ("ask | verdict | done", "yes | ✅"), ("ask | state | done", "asked | done"), ("step | result | status", "sent | ✅")):
    t("| %s |\n| --- | --- | --- |\n| %s | %s |" % (head, W, cells), N)
t("| ask | result | status |\n| --- | --- | --- |\n| %s | done | open |" % W, (S, 0))
t("| step | part | state |\n| --- | --- | --- |\n|| %s | done |" % W, N)
t("|| part | state |\n| --- | --- | --- |\n| S1 | %s | done |" % W, N)
# an item that opens as done: what follows is open only where it still waits on somebody
for line in ("✅ Contract signed. W%s." % W[1:], "**Done.** Was waiting on Sam since 2026-12-01; he sent it 2026-12-10.", "**Done** (2026-12-10): the key is in. It was waiting on Sam since 2026-12-01.",
             "Done: it %s. See the waiting list." % W, "Done. It has been waiting on Sam since 2026-12-01.", "Shipped. It no longer %s." % W):
    t("- " + line, N)
t("| S1 | %s | ✅ | fixed the await bug |" % W, N)
for line in ("Dropped (2026-12-10). The key %s" % W, "**Landed** 2026-12-10 on main; the deploy %s" % W, "Shipped 2026-12-10 to staging; %s to sign off" % W, "**Landed**; the deploy %s" % W,
             "Done: it waits on Rita since 2026-12-10. The rest %s" % W):
    t("- " + line, (S, 0))
# the date: the one right after the name, never a `since` that tells of another thing
SL = [("Sam", "12-20")]
for line in ("The bug, open since 2026-10-01, waits on Sam (2026-12-20)", "Live since 2026-10-01, the logo waits on Sam (2026-12-20)", "The site (live since 2026-10-01) waits on Sam, asked 2026-12-20",
             "The site (live since 2026-10-01) waits on Sam. Asked 2026-12-20", "Live since 2026-10-01 but waits on Sam 2026-12-20"):
    t("- " + line, (SL, 0))
t("| S1 | live since 2026-10-01 | waits on Sam (2026-12-20) |", (SL, 0))
t("- since 2026-12-01 this waits on Sam and on Rita (2026-12-10)", (R, 0))
t("- waits on Sam (2026-12-01) and Rita since 2026-12-10", (R, 0))
t("- Since 2026-12-01, the key waits on Sam, chased 2026-12-20", (S, 0))
t("- since 2026-12-01 this waits on Sam and @Rita, chased 2026-12-20", ([("Sam", "12-01"), ("Rita", "12-01")], 0), RS, True)
for tail in ("expected on 2026-12-20", "ETA was 2026-12-20", "promised on 2026-12-20", "next check on 2026-12-20", "ETA (2026-12-20)", "due date is 2026-12-20", "expected on Sat 2026-12-19"):
    t("- waits on Sam, " + tail, ([], 1))
t("- asked 2026-12-01, waits on Sam, expected on 2026-12-20", (S, 0))
t("- waits on Dr. Smith since 2026-12-01", ([("Dr. Smith", "12-01")], 0), ["Dr. Smith"])
t("- waits on Dr. Smith since 2026-12-01", ([("Smith", "12-01")], 0), ["Smith"])
for head in ("## Done?", "## Done? (asked)"):
    t(head + "\n- " + W, (S, 0))
# a review is a wait's own thing before it is a deadline, and a chase starts no wait anew
for line in ("waits on Sam's review (2026-12-01)", "waits on Sam to review (2026-12-01)", "in review (2026-12-01), waits on Sam", "Sent for review on 2026-12-01; waits on Sam",
             "2026-10-01 PR open. Awaiting Sam's review (2026-12-01)", "waits on Sam (chased 2026-12-20, asked 2026-12-01)", "asked 2026-12-01, waits on Sam (reminded 2026-12-20)",
             "2026-12-01: asked. Waits on Sam. 2026-12-20: chased.", "Blocked since 2026-12-01, waits on Sam (chased 2026-12-20)"):
    t("- " + line, (S, 0))
t("- waits on Sam, review by 2026-12-20", ([], 1))
t("- waits on Sam. Review: 2026-12-20", ([], 1))
t("- waits on Sam (chased 2026-12-20)", (SL, 0))
# a status column's cell is read as a status is
for cell in ("landed, PR 288 (1fde332a)", "done 12-14", "superseded by S12", "closed by D5", "done — he sent it", "landed #123", "done 2026-12-10, deployed", "✅ sent"):
    t("| step | what | status |\n| --- | --- | --- |\n| S1 | %s | %s |" % (W, cell), N)
for cell in ("done, not sent", "done-ish", "landed; S2 is open", "asked"):
    t("| step | what | status |\n| --- | --- | --- |\n| S1 | %s | %s |" % (W, cell), (S, 0))
# done, but: what follows is another matter
for line in ("**Landed** 2026-12-10 on main, but the deploy %s", "**Done** (2026-12-10), but the key still %s", "Shipped 2026-12-10, except the sign-off, which %s", "Done, but the invoice %s",
             "**Landed** 2026-12-10 — the deploy %s", "**S1** · status: done 2026-12-10 — the deploy %s"):
    t("- " + line % W, (S, 0))
t("- Done — still %s" % W, N)
for tail in (". Done 2026-12-10.", " — DONE 2026-12-10", " (done 2026-12-10)", " ✅ 2026-12-10", ", closed."):
    t("- [cable] " + W + tail, N)
for tail in (", to get it done", " (the first is done 2026-12-10, the second is open)", ". The other part is done."):
    t("- [cable] " + W + tail, (S, 0))
for line in ("Sam's key and Rita's lock, asked 2026-12-01", "Sam's quote and Rita, asked 2026-12-01", "Sam (design) and Rita (copy) — asked 2026-12-01", "Sam (design) and Rita (copy) for the page (2026-12-01)",
             "Sam's yes and Rita's yes: the contract is of 2026-12-01", "Sam Smith and Rita Jones since 2026-12-01"):
    u("- waits on " + line, {"Sam", "Rita"})
u("- waits on Sam's key and Rita builds the lock, asked 2026-12-01", {"Sam"})
# "Wait for Sam" is an open wait in a TODO.md, an instruction in a doc
for line in ("Wait for Sam's reply (asked 2026-12-01)", "**Wait for Sam** (asked 2026-12-01)"):
    t("- " + line, (S, 0), todo=True)
    t("- " + line, N)
# another line's "not" or "none", and what was
for head, tail in (("Status: not started", "Waiting-On: Sam 2026-12-01"), ("Built: no", "Waiting-On: Sam 2026-12-01"), ("Priority: none", "Owed-By: Sam 2026-12-01"),
                   ("Owner: nobody", "Blocked by: Sam (2026-12-01)"), ("Status: not started", W), ("Priority: none", "waiting on Sam since 2026-12-01")):
    t("- [cable] The rack\n  %s\n  %s" % (head, tail), (S, 0))
t("- not started while waiting on Sam since 2026-12-01", (S, 0))
t("- The rack is ready and is not\n  waiting on Sam since 2026-12-01", N)
for line in ("The cable was waiting on Sam since 2026-12-01; it came 2026-12-10.", "The cable was blocked by Sam 2026-12-01, now it is here.", "They were still waiting for Sam 2026-12-01",
             "Sam owes nothing since 2026-12-01", "Sam owes us nothing (2026-12-01)", "Sam owes no reply (2026-12-01)"):
    t("- " + line, N)
t("- The cable has been waiting on Sam since 2026-12-01", (S, 0))
for head in ("## Built — 2026-12-02, here (dispatched; not landed)", "## Done (S1), open (S2)"):
    t(head + "\n\n- " + W, (S, 0))
t("## Done 2026-12-02 — nothing left\n- " + W, N)
# a date somebody is expected at, or a table's due column, is no start of the wait
for tail in ("follow up on 2026-12-20", "will check back 2026-12-20", "no later than 2026-12-20", "target 2026-12-20", "(scheduled for 2026-12-20)", "who is back on 2026-12-20"):
    t("- asked 2026-12-01, waits on Sam, " + tail, (S, 0))
t("| ask | asked | due | state |\n| --- | --- | --- | --- |\n| quote | 2026-12-01 | 2026-12-20 | waits on Sam |", (S, 0))
t("- I asked back on 2026-12-01, waits on Sam", (S, 0))
for line in ("P5 has waited for Sam since 2026-12-01", "The two have long waited on Sam since 2026-12-01", "waits on Sam _since 2026-12-01_", "waits on Sam (_2026-12-01_)", "_2026-12-01_: waits on Sam",
             "waits on Sam since 2026-12-01T09:30Z", "2026-10-01 opened. Waiting on Sam since 2026-12-01T09:30:00+01:00"):
    t("- " + line, (S, 0))
for line in ("It has not waited for Sam since 2026-12-01", "It had waited for Sam since 2026-12-01", "It waited for Sam since 2026-12-01"):
    t("- " + line, N)
u("- waits on either Sam or Rita since 2026-12-01", {"Sam", "Rita"})
# an empty field takes no name from the next line's key
for field in ("Waiting-On:\n  Owner: Sam\n  Asked: 2026-12-01", "Waiting on:\n  Asked: 2026-12-01", "**Blocked by:**\n  **Priority:** high\n  **Created:** 2026-12-01", "Waiting on:\n  Asked by: Rita 2026-12-01"):
    t("- [id] Fix\n  " + field, N)
t("- [id] Fix\n  Owed-By:\n  Sam 2026-12-01", (S, 0))
# an item's last word on itself, and one on another thing
for tail in (". Done 2026-12-10: he sent it.", ". **Done 2026-12-10**, he sent it.", ". Closed 2026-12-10, see #12.", " — closed 2026-12-10 with his reply", "\n  Done 2026-12-10.", ". The PR is in. Done 2026-12-10."):
    t("- " + W + tail, N)
for tail in (". PR 12 merged ✅", " — our half, done", "\n  Cable: ordered ✅", ", PR 12 merged ✅", ". Done 2026-12-10: the draft; the rest is still open",
             ". Landed 2026-12-10, the first part. The sign-off is his."):
    t("- [ ] " + W + tail, (S, 0))
t("- [x] Order the rack\n  - [ ] %s\n  - %s" % (W, W.replace("Sam", "Rita")), (S, 0))
t("- **waits on Sam** since 2026-12-01, `status: done` is what the CLI prints", (S, 0))
t("- %s · status: `done`" % W, N)
for head in ("## 7. Built (2026-09-22, evening)", "## 3. Done", "## S3 — done", "### S3 (done 2026-12-10)", "## S3 ✅", "## Phase 2: done", "## S3: Done 2026-12-10"):
    t(head + "\n\n- " + W, N)
for head in ("## 7. Built (2026-09-22; not landed)", "## S3 — done?", "## The road today — measured", "## What is done when", "## 3. Done means", "## The door is done, the key open"):
    t(head + "\n\n- " + W, (S, 0))
big = []
got = p.read_text("- %s\n\n%s" % (W, "waiting for Sam 2026-12-01, a log line\n" * 3000), p.Names([]), T, False, big)
if (len(got[0]), big) != (1, [3]):
    bad.append(("a log paragraph is no item, and is said", len(got[0]), big))
# what a second look at those fixes found: whose word "done" is, and whose date
for tail in (" and goes out once his part is\n  done.", ", for the build we\n  shipped 2026-12-10 to staging", " to try S3 (landed 2026-12-10) on his machine.", " (closed 2026-12-24 to 2027-01-04)", "; closed 2027-01-15 at the latest"):
    t("- S4 " + W + tail, (S, 0))
for line in ("waits on Sam, asked 2026-12-01, done 2026-12-10", "waits on Sam — asked 2026-12-01 — done 2026-12-10", "waits on Sam, asked 2026-12-01 ✅", "waits on Sam (asked 2026-12-01, chased 2026-12-10) ✅"):
    t("- " + line, N)
for line in ("[cable] Order the cable, @Sam (asked 2026-12-01), done 2026-12-10", "Wait for Sam (asked 2026-12-01). Done 2026-12-10: he sent it."):
    t("- " + line, N, ["Sam"], True)
for line in ("The deploy should have waited for Sam's review (2026-12-01)", "We could have waited on Sam since 2026-12-01", "We have waited on Sam before (2026-10-01)"):
    t("- " + line, N)
for head in ("## 2 done (3 to go)", "## S4 ⏳, S3 ✅", "## S4 in progress; S3: done", "## Checklist (✅ / ⏳)", "## S3 ✅ 🚧", "## Items without a ✅"):
    t(head + "\n\n- " + W, (S, 0))
for line in ("Sent a follow-up 2026-12-01, waits on Sam", "Follow-up (2026-12-01): waits on Sam"):
    t("- " + line, (S, 0))
t("| step | ETA |\n| --- | --- |\n| S1 | %s |" % W, (S, 0))
# the wait's own bracket dates it, and a close stands behind a colon or an arrow too
for line in ("Order it (2026-12-01; waiting on Sam) — details of 2026-12-20", "Order it (2026-12-01; owner step — waiting on Sam to sign) once S3 of 2026-12-20 is in", "Order it (waiting on Sam; asked 2026-12-01), 2026-12-20",
             "Order it (2026-10-01 opened; waiting on Sam, asked 2026-12-01)", W + " to sign S3: done", W + ": done when he replies"):
    t("- " + line, (S, 0))
for tail in (": resolved 2026-12-10.", " → done 2026-12-10", " -> done"):
    t("- " + W + tail, N)
# a bare "wait": the state of a plural subject, of a TODO.md's item or with its own date; else an instruction, or a noun
for line in ("The two keys are cut and wait for Sam since 2026-12-01.", "Two cases, both green, wait for Sam since 2026-12-01", "S4: wait on Sam since 2026-12-01", "S4 (wait for Sam since 2026-12-01)", "S4 (wait for Sam, asked 2026-12-01)"):
    t("- " + line, (S, 0))
t("# D\nStatus: open — the versions are built (section 6) and wait for Sam's picks, D1-D5.", ([], 1))
for line in ("[cable] Order the cable — wait for Sam (2026-12-01)", "[bill] **Pay the invoice** (2026-12-01; wait for Sam)", "Cable: wait for Sam's reply, asked 2026-12-01"):
    t("- " + line, (S, 0), todo=True)
for line in ("Say what to press, wait for Sam's ready", "Say what will happen when the parts are in, and wait for Sam's ready", "B — wait for Sam's pick", "Wait for Sam's apply", "Print it and wait for Sam",
             "`sent` are the wall-clock of the wait for Sam, and a tool run", "The wait for Sam (2026-12-01) is over.", "The wait on Sam ended 2026-12-10.", "No long wait for Sam here"):
    t("- 2026-12-01: x. " + line, N, RS)
t("- The wait on Sam since 2026-12-01 blocks S4", (S, 0), RS)
for line in ("This waits on Sam since 2026-12-01", "S4 to S7 each wait on Sam since 2026-12-01"):
    t("- " + line, (S, 0))
# a person who stands second to a step or a number
for line in ("S4 and Sam since 2026-12-01", "S4 and on Sam since 2026-12-01", "#12 and Sam since 2026-12-01", "D3 and Sam's yes since 2026-12-01", "PR #12 and Sam (2026-12-01)", "S1, S2 and Sam since 2026-12-01"):
    t("- S9 waits on " + line, (S, 0))
for line in ("S4 and Sam builds it since 2026-12-01", "S4, Sam has the rest since 2026-12-01", "D3 and Sam's branch is merged (2026-12-01)", "S1 and S2 since 2026-12-01", "2026-12-01 and Sam"):
    t("- S9 waits on " + line, N)
# a stage that is done ends no row whose later stage waits, nor a landing the rest of which is somebody's
for cell in ("done", "landed 2026-12-10", "✅ done"):
    t("| step | build | review |\n| --- | --- | --- |\n| key | %s | %s |" % (cell, W), (S, 0))
t("- [cable] Landed 2026-12-10. @Sam tests it (asked 2026-12-01)", (S, 0), RS, True)
t("- [cable] status: done 2026-12-10. @Sam tests it (asked 2026-12-01)", (S, 0), RS, True)
t("- [cable] @Sam tests it (2026-12-01). status: done 2026-12-10", N, RS, True)
t("| step | built | live |\n| --- | --- | --- |\n| S1 | done | @Sam tests it (2026-12-01) |", (S, 0), RS, True)
t("- [cable] The key: @Sam/@Rita (2026-12-01)", ([("Sam", "12-01"), ("Rita", "12-01")], 0), RS, True)
t("- [cable] The key: mail it to a.b@Sam (2026-12-01)", N, RS, True)
for mark in ("**Waiting-On**: Sam 2026-12-01", "**Owed-By**: Sam (2026-12-01)", "*Waiting-On*: Sam 2026-12-01"):   # the colon outside the bold
    t("- [cable] The key\n  " + mark, (S, 0))
for line in ("- [arch] Archive: the old disk %s", "- **Archive** — %s", "- %s: archive"):   # a title, no word that it is done
    t(line % W, (S, 0))
t("- [arch] Archived: the old disk " + W, N)
for st in ("built, in review", "done for S1; S2 next", "done (S1), S2 in progress", "landed 2026-12-10 on main, S4 to come"):
    t("# D\nStatus: %s\n\n- %s" % (st, W), (S, 0))
for st in ("closed: superseded by next.md", "done, moved to the next plan"):
    t("# D\nStatus: %s\n\n- %s" % (st, W), N)
t("- deployed 2026-12-01. Owed by Sam: his `funnel` line (HTTPS certificates are on since 2026-11-29)", (S, 0))
t("- waits on Sam (the key is lost since 2026-12-01)", (S, 0))
t("- deployed 2026-12-01. Owed by Sam: his `funnel` line (HTTPS\n   certificates are on since 2026-11-29)", (S, 0))
# a wrap reads as the space it stands for
for line, want in (("waits on Sam, asked 2026-12-01, done 2026-12-10", N), ("waits on Sam (asked 2026-12-01, chased 2026-12-10) ✅", N), ("waits on Sam (asked 2026-12-01) and Rita (asked 2026-12-10)", (R, 0)),
                   ("asked 2026-12-01, waits on Sam, follow up on 2026-12-20", (S, 0)), ("asked 2026-12-01, waits on Sam, next check 2026-12-20", (S, 0)), ("S4 (wait for Sam, asked 2026-12-01)", (S, 0)),
                   ("The two keys are cut and wait for Sam since 2026-12-01", (S, 0)), ("waits on S4 and Sam since 2026-12-01", (S, 0)), ("waits on Sam since 2026-12-01: done 2026-12-10", N), ("Waiting since 2026-12-01 on Sam", (S, 0))):
    for k in [k for k, c in enumerate(line) if c == " "]:
        t("- " + line[:k] + "\n  " + line[k + 1:], want, RS)
        t("- a\n  - b\n    - c\n      - d\n        - e\n          - " + line[:k] + "\n            " + line[k + 1:], want, RS)
# the date before the preposition, a list of numbers before the name, more words for a due date, a second chase
for line in ("Waiting since 2026-12-01 for Sam's key", "Blocked since 2026-12-01 by Sam", "waiting (since 2026-12-01) for Sam", "waits on #12, #13 and Sam since 2026-12-01", "waits on #12 and on Sam since 2026-12-01",
             "asked 2026-12-01, waits on Sam, due back 2026-12-20", "asked 2026-12-01; waits on Sam (chased 2026-12-10, 2026-12-20)", "asked 2026-12-01; waits on Sam (chased 2026-12-10 and 2026-12-20)"):
    t("- " + line, (S, 0))
t("- owed since 2026-12-01 (the build that wrote it, Sam)", N)
for tail in ("due back 2026-12-20", "due the 2026-12-20", "ETA ~2026-12-20"):
    t("- waits on Sam, " + tail, ([], 1))
for head in ("next check", "review date", "Deadline (UTC)"):
    t("| what | asked | %s | state |\n| --- | --- | --- | --- |\n| key | 2026-12-01 | 2026-12-20 | waits on Sam |" % head, (S, 0))
# a status with a tick or in quotes, and a done word at the end
for head in ("# P\nStatus: ✅ done", "# P\nstatus: ✅", '---\nstatus: "done"\n---\n# P', "## S1\nStatus: ✅ done", "---\ntags:\n  - a\n---\n# P\nStatus: done"):
    t(head + "\n\n- " + W, N)
t("# P\nStatus: ✔ usable now · ◐ usable with a cut\n\n- " + W, (S, 0))
for tail in (" · status: ✅", " · status: ✅ done", " **DONE**", " DONE", " [done]"):
    t("- " + W + tail, N)
t("- waits on Sam [done]", N)
t("- **[cable]** ✅ " + W, N)
t("- " + W + " for the full check DONE", (S, 0))
# a later paragraph closes its item where it is all done, and a done word closes no wait that hangs under it
for tail in ("Status: done 2026-12-10.", "**Done** 2026-12-10: he sent it."):
    t("- [cable] The rack %s.\n\n  %s" % (W, tail), N)
for tail in ("**Done** 2026-12-10: the draft; the rest is still open", "Landed 2026-12-10: the first half. The rest is his.", "✅ the draft", "Landed the draft.", "Asked again 2026-12-20.", "Status: open"):
    t("- [cable] The rack %s.\n\n  %s" % (W, tail), (S, 0))
for head in ("**Landed** 2026-12-10 on main.", "Shipped 2026-12-10; left:", "Done, but:"):
    t("- %s\n  - the deploy %s" % (head, W), (S, 0))
    t("- %s\n  - the deploy\n    - %s" % (head, W), (S, 0))
for head in ("[x] The key", "✅ The key", "~~The key~~", "The key · status: done 2026-12-10"):
    t("- %s\n  - the deploy %s" % (head, W), N)
# what the fixes of that round misread in turn
for line in ("Owed since 2026-12-01 by Sam", "owed (since 2026-12-01) by Sam: the key", "It has waited since 2026-12-01 for Sam", "waiting (asked 2026-12-01) on Sam", "Waiting, since 2026-12-01, on Sam",
             "Waiting since 2026-12-01T09:30Z on Sam", "Waiting since **2026-12-01** on Sam", "S4: wait since 2026-12-01 on Sam", "S4 (wait since 2026-12-01 for Sam)", "The wait since 2026-12-01 on Sam blocks S4",
             "waits on Sam; chased twice, 2026-12-10 and 2026-12-20, asked 2026-12-01", "waits on Sam (chased 2026-12-20, 2026-12-01 first asked)", "waits on Sam, chased 2026-12-20 and 2026-12-01 asked"):
    t("- " + line, (S, 0), ["Sam"])
u("- Waiting since 2026-12-01 on Sam and Rita for the 2026-12-20 build", {"Sam", "Rita"}, RS)
t("- Waiting since 2026-12-01 on Sam and Rita for the 2026-12-20 build", ([("Sam", "12-01"), ("Rita", "12-01")], 0), RS)
for tail in ("\n\n  **Done** 2026-12-10: the mount is in.\n\n  - the deploy ", "\n\n  **Done.**\n\n  The deploy ", "\n\n  Status: done 2026-12-10.\n\n  The deploy "):
    t("- [cable] The rack." + tail + W, (S, 0))
# a closing paragraph ends the item, not what stood in it before: a limit the module names, on the side of listing
for body in ("\n\n  It %s.\n\n  **Done** 2026-12-10: he sent it.", "\n  - the key %s\n\n  Status: done 2026-12-10", "\n  - [ ] the key\n    - it %s\n\n  Status: done 2026-12-10"):
    t("- [cable] The rack" + body % W, (S, 0))
for head in ("[x] The rack", "✅ The rack", "~~The rack~~"):   # nor does it open what a tick or a strike closed
    t("- %s\n\n  **Done.**\n\n  - the deploy %s" % (head, W), N)
t("- [cable] **Dropped** 2026-12-10. The deploy " + W, (S, 0))
for tail in (": shipped 2026-12-10, he has to sign", "'s review: landed 2026-12-10 on the branch, he reads it this week", ": landed 2026-12-10 on staging for him to try"):
    t("- waits on Sam" + tail, ([("Sam", "12-10")], 0))
for tail in (" [S1, done]", " [the first half, done]", " [draft — done]"):
    t("- " + W + tail, (S, 0))
t("- [cable] status: done 2026-12-10 — " + "it is in and it works. " * 90 + "The deploy " + W, (S, 0))
for head in ("# P\nStatus: ✅\nstill open: the deploy ", "# P\nStatus: ✅\nThe deploy ", "## S1\nStatus: ✅\nbuilt, not deployed\n\n- "):
    t(head + W, (S, 0))
for st in ("✔\ufe0f done", "☑\ufe0f"):
    t("# P\nStatus: %s\n\n- %s" % (st, W), N)
for head in ("**Done** 2026-12-10 · status: done", "**Dropped** 2026-12-10: not worth it.", "Superseded: see S5", "Cancelled.", "Retired.", "[cable] **Dropped** 2026-12-10: not worth it.", "[cable] Superseded: see S5"):
    t("- %s\n  - the deploy %s" % (head, W), N)
b = time.time()
p.read_text("| due" + " " * 40000 + "x | a |\n| --- | --- |\n| b | %s |" % W, p.Names([]), T)
p.read_text("- waits on Sam, chased 2026-12-10 <!-- %s --> 2026-12-20" % ("x" * 40000), p.Names([]), T)
p.read_text("- x " + "status: done 2026-12-10 — waits on Sam\n  " * 2200, p.Names([]), T)
p.read_text("- rack waits on Sam\n" + "  - a\n" * 8000 + "\n  Done.\n\n" * 3000, p.Names([]), T)
p.read_text("- done" + " - " * 30000 + " waits on Sam", p.Names([]), T)
if time.time() - b > 8:
    bad.append(("an item of many statuses or dashes takes the square of its length", time.time() - b))
for line in ("asked 2026-12-01 and again 2026-12-20; waits on Sam", "Asked 2026-12-01, asked again 2026-12-20: waits on Sam", "waits on Sam (asked again 2026-12-20, first 2026-12-01)", "waits on Sam (last asked 2026-12-20, asked 2026-12-01)"):
    t("- " + line, (S, 0))
b = time.time()
p.read_text("## " + "#" * 80000 + "\n- " + W, p.Names([]), T)
big = []
p.read_text("- waits on " + "Sam, Rita, " * 8000, p.Names(RS), T, False, big)
if big != [1] or time.time() - b > 8:
    bad.append(("a long heading or a list of thousands of names takes the square of its length, or is not said", big, time.time() - b))
b = time.time()
p.read_text("- waits on Sam <!-- %s --> since 2026-12-01" % ("x" * 90000), p.Names([]), T)
p.read_text("- waits on Sam\n" + "  done 2026-12-01 step x\n" * 3500, p.Names([]), T)
if time.time() - b > 8:
    bad.append("a long comment or a list of done steps takes the square of its length")
b = time.time()
p.read_text("- waits on `%s` y" % ("x" * 20000), p.Names([]), T, True)
if time.time() - b > 5:
    bad.append("a long code span takes the square of its length")
a = time.time()
p.read_text("waits on Sam\n" + "x 2026-12-01 a line of a long log\n" * 2800, p.Names([]), T)
p.read_text("waits on Sam since 2026-12-01\n" * 3000, p.Names([]), T)
if time.time() - a > 8:
    bad.append("a long log takes minutes")
print("\n".join(map(str, bad)) or "all read right")
PY
check "$(python3 "$T/text.py" "$D/lib")" "all read right" "negation, deadlines, whose status it is, done headings and cells, names, lists, comments, strikes"
printf -- '- waits on Quill since %s\n' "$D3" > "$P/TODO.md"; mkdir -p "$P/other-app/inner"; printf 'x\n' > "$P/other-app/inner/x"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["scopes"]["nested"] = {"repos": ["other-app/inner"]}; json.dump(d, open(sys.argv[1], "w"))' "$(cfg_own repos.json)"
out=$("$E" people --scope nested --json); rc=$?
check "$rc $(echo "$out" | j 'who(), len(d["not_read"])')" "1 ([], 1)" "a member that is a folder of another repo: not read, never that repo's items"
rm -f "$P/TODO.md"
out=$(GIT_DIR="$P/other-app/.git" "$E" people --scope yard --json | j '"Rita" in who()')
check "$out" "False" "a caller's GIT_DIR: the scope's own repos are read all the same"

mkdir -p "$P/other-app/clients/qz-shut"; printf -- '- the merger waits on Quentin since %s\n' "$D3" > "$P/other-app/clients/qz-shut/plan.md"; save other-app nested
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["scopes"]["shut"] = {"repos": ["other-app/clients/qz-shut"], "confidential": True}; json.dump(d, open(sys.argv[1], "w"))' "$(cfg_own repos.json)"
out=$("$E" people --scope other --json; "$E" people --scope other); rc=$?
check "$rc $(printf '%s\n' "$out" | grep -c -i 'quentin\|qz-shut') $(printf '%s\n' "$out" | grep -c 'Rita') $(printf '%s\n' "$out" | grep -c 'left out: 1 Markdown file')" "0 0 4 1" "a confidential scope that is a folder of an open scope's repo: its files counted, never read or named"

for r in shut-new qz-new; do mkdir -p "$P/$r"; git -C "$P/$r" init -q; printf -- '- the deal waits on Quentin since %s\n' "$D3" > "$P/$r/TODO.md"; save "$r" todo; done
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["scopes"].update(vast={"repos": ["other-app", "shut-new", "qz-new"]}, s1={"repos": ["shut-new"], "confidential": True}, s2={"repos": ["qz-*"], "confidential": True}); json.dump(d, open(sys.argv[1], "w"))' "$(cfg_own repos.json)"
mkdir -p "$P/clients/acme"; git -C "$P/clients/acme" init -q; printf -- '- the deal waits on Quentin since %s\n' "$D3" > "$P/clients/acme/TODO.md"; save clients/acme todo
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["scopes"].update(inner={"repos": ["clients/acme"]}, s3={"repos": ["clients"], "confidential": True}); json.dump(d, open(sys.argv[1], "w"))' "$(cfg_own repos.json)"
check "$("$E" people --scope inner --json | grep -c -i 'quentin')" 0 "a repo inside a confidential scope's folder: not read"
out=$("$E" people --scope vast --json)
check "$(printf '%s\n' "$out" | grep -c -i 'quentin\|shut-new\|qz-new') $(printf '%s\n' "$out" | j 'who()')" "0 ['Rita']" "a confidential scope's repo the registry has no row for, by name or by glob: neither read nor named"

echo "evolve people — what is left out, or too big, is said"
mkdir -p "$P/yard-app/_secrets"; printf -- '- the code waits on Vera since %s\n' "$D3" > "$P/yard-app/_secrets/n.md"; save yard-app closed
out=$("$E" people --scope yard --json); rc=$?
check "$rc $(echo "$out" | j '"Vera" in who(), d["closed"]')" "0 (False, 1)" "a folder the secrets guard closes: never read, and counted"
check "$("$E" people --scope yard | grep -c "left out: 1 Markdown file in a folder the secrets guard or a scope's fence closes")" 1 "and the text says so"
printf -- '- waits on Rita since %s\n' "$D3" > "$P/yard-app/list.txt"; mkdir -p "$P/yard-app/lists"; printf -- '- Wait for Lena (asked %s)\n' "$D3" > "$P/yard-app/lists/todo.md"
rm -f "$P/yard-app/TODO.md"; ln -s lists/todo.md "$P/yard-app/TODO.md"; ln -s TODO.md "$P/yard-app/also.md"; ln -s lists/todo.md "$P/yard-app/same.md"; save yard-app links
out=$("$E" people --scope yard --json); rc=$?
check "$rc $(echo "$out" | j '"Lena" in who(), d["not_read"]')" "1 (True, ['yard-app: 1 Markdown file'])" "a linked TODO.md is its target, read by a TODO.md's rules; a link to another link is not read, and said"
rm -f "$P/yard-app/also.md"; ln -sf list.txt "$P/yard-app/TODO.md"; save yard-app linked
out=$("$E" people --scope yard --json); rc=$?
check "$rc $(echo "$out" | j '"Rita" in who(), d["not_read"]')" "1 (False, ['yard-app: 1 Markdown file'])" "a TODO.md that links to another kind of file: said as not read"
mkdir -p "$P/yard-app/.notes"; mv "$P/yard-app/lists/todo.md" "$P/yard-app/.notes/list.md"; ln -sf .notes/list.md "$P/yard-app/TODO.md"; rm -f "$P/yard-app/same.md"; save yard-app hidden
check "$("$E" people --scope yard --json | j 'd["not_read"]')" "['yard-app: 1 Markdown file']" "a TODO.md that links into a folder the reader leaves out: said as not read"
rm -f "$P/yard-app/TODO.md" "$P/yard-app/same.md"; save yard-app unlinked
blob=$(printf -- '- waits on Ana since %s\n' "$D3" | git -C "$P/yard-app" hash-object -w --stdin)   # by plumbing: a Mac's disk holds no such name
git -C "$P/yard-app" update-index --add --cacheinfo "100644,$blob,$(printf 'n\351.md')"; git -C "$P/yard-app" commit -qm name
check "$(PYTHONIOENCODING=utf-8:strict "$E" people --scope yard | grep -c 'Ana (not in helm/people)  yard-app/n')" 1 "a file whose name is no UTF-8: its line is printed all the same"
python3 -c 'print("a line of a log\n" * 150000)' > "$P/yard-app/log.md"; save yard-app big
out=$("$E" people --scope yard --json); rc=$?
check "$rc $(echo "$out" | j 'd["not_read"]')" "1 ['yard-app: 1 Markdown file']" "a file past the size limit: named as not read, exit 1"

if [ "$fails" = 0 ]; then echo "all passed"; else echo "$fails failed"; exit 1; fi
