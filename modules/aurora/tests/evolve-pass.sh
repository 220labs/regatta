#!/usr/bin/env bash
# evolve's S5 suite: sections/evolve-scope.md (<= 180 lines, dream --scope aliased), scope profiles and the
# knowledge-layer refusal, evolve where/open/critic/record (quiet earned vs refused, atlas staged outside the
# vault and committed into <vault>/evolve/, confidential export gate, open-scope $ASKS_FINDINGS export into
# plumb's asks), templates/meeting.md + evolve meetings (repo-committed notes only), hidden-future replay with
# canary leak detection, and shadow passes on regatta, atlas and film. Scratch paths only; no network, no live claude.
#   bash modules/aurora/tests/evolve-pass.sh
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
set -u
D="$(cd "$(dirname "$0")/.." && pwd -P)"
E="$D/bin/evolve"
SP="$D/bin/scope-pass"
ASKS="$D/../plumb/bin/asks"
T="$(mktemp -d)"; T="$(cd "$T" && pwd -P)"
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
trap '[ -n "${KEEP:-}" ] || rm -rf "$T"' EXIT; [ -n "${KEEP:-}" ] && echo "scratch $T"
for v in $(env | sed -n 's/^\(REGATTA[A-Za-z0-9_]*\)=.*/\1/p; s/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(EVOLVE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(GATE_[A-Za-z0-9_]*\)=.*/\1/p; s/^\(ATLAS_[A-Za-z0-9_]*\)=.*/\1/p; s/^\(ASKS_[A-Za-z0-9_]*\)=.*/\1/p; s/^\(SCOPE_PASS_[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset ACCOUNTS_FILE
export GATE_ACCOUNT=""   # the gate's login walk stays off: these cases judge the critic, not the pick (token_children.py)

export HOME="$T/h" REGATTA_CONFIG="$T/config" GIT_CONFIG_GLOBAL="$T/gitconfig"
mkdir -p "$T/h/.claude/projects" "$(cfg_own regatta)" "$(cfg_own aurora/scopes)" "$(cfg_own atlas)" "$(cfg_own sextant)" "$(cfg_own helm)"
printf '[user]\n\tname = t\n\temail = t@example.invalid\n[init]\n\tdefaultBranch = main\n' > "$GIT_CONFIG_GLOBAL"
P="$T/projects"; L="$T/log"
mkdir -p "$P" "$L"
printf '%s\n' "$P" > "$(cfg_own regatta/projects)"
printf '%s\n' "$L" > "$(cfg_own regatta/log-dir)"
printf 'testhost\n' > "$(cfg_own regatta/host-name)"
export USAGE_DATA="$L" USAGE_CONFIG="$T/usage.json" USAGE_HOST=testhost
export EVOLVE_STATE="$L/aurora/evolve" ASKS_FINDINGS="$L/evolve/findings" CLAUDE_REPOS_JSON="$(cfg_own repos.json)"

fails=0
# local check(): prints two-space ok and multi-line got/want (kept as variant of suite.sh)
check() {
  broke check "$@" && { fails=$((fails+1)); return; }
  if [ "$1" = "$2" ]; then echo "  ok  $3"; else echo "  FAIL $3"; echo "       got:  $1"; echo "       want: $2"; fails=$((fails + 1)); fi
}
cat > "$T/j.py" <<'PY'
import json, sys
d = json.load(sys.stdin)
print(eval(sys.argv[1]))
PY
j() { python3 "$T/j.py" "$1"; }
now() { python3 -c 'import datetime as d, sys; print((d.datetime.now(d.timezone.utc) + d.timedelta(days=float(sys.argv[1]))).isoformat(timespec="seconds"))' "${1:-0}"; }
mkrepo() { mkdir -p "$P/$1"; git -C "$P/$1" init -q; printf '# %s\n' "$1" > "$P/$1/AGENTS.md"; git -C "$P/$1" add -A; git -C "$P/$1" commit -qm init; }

# ---- Setup: layer, vault, regatta, atlas, film, and confidential scope -------------------------------------
mkrepo layer-repo; mkrepo vault-repo; mkrepo regatta-repo; mkrepo film-prod; mkrepo secret-node
printf 'layer\n%s\n' "$P/layer-repo" > "$(cfg_own atlas/layer)"
printf 'vault\n%s\n' "$P/vault-repo" > "$(cfg_own atlas/vault)"
# the overlay is a repo of its own (coding-scope D1-A): the layer is atlas/layer's alone, and every case below reads it there
mkdir -p "$P/overlay-repo"; printf '%s\n' "$P/overlay-repo" > "$(cfg_own regatta/overlay)"
printf 'owner\n' > "$(cfg_own regatta/owner)"
: > "$(cfg_own regatta/guarded)"
: > "$(cfg_own regatta/orca-deny)"
mkdir -p "$P/vault-repo/inbox/upstream" "$P/vault-repo/dreams" "$P/vault-repo/evolve"
printf '# Log\n\n' > "$P/vault-repo/log.md"
git -C "$P/vault-repo" add -A; git -C "$P/vault-repo" commit -qm "vault init"

mkdir -p "$P/regatta-repo/.claude" "$P/regatta-repo/dreams" "$P/regatta-repo/evolve"
printf '{"main": "main", "in_place": ["dreams/"]}\n' > "$P/regatta-repo/.claude/workflow.json"
printf '# Principles\n- Every routed finding carries a dated benefit check.\n' > "$P/regatta-repo/PRINCIPLES.md"
printf '# TODO\n' > "$P/regatta-repo/TODO.md"
git -C "$P/regatta-repo" add -A; git -C "$P/regatta-repo" commit -qm "regatta workflow without evolve/"

mkdir -p "$P/film-prod/.claude" "$P/film-prod/cuts"
printf 'Read `cut-notes`.\n' > "$P/film-prod/.claude/scope-pass.md"
printf '{"time": "%s"}\n' "$(now)" > "$P/film-prod/cuts/notes.jsonl"
cat > "$P/film-prod/.claude/evolve-scope.json" <<'J'
{"sources": [{"id": "cut-notes", "lens": "product", "kind": "path", "at": "{anchor}/cuts/notes.jsonl", "fresh_days": 14, "reader": "pass"}],
 "outcome_classes": {"festival_cut": {"observation_days": 21, "about": "festival cut locked"}},
 "observation_windows": {"product": 21},
 "bars": {"product": "zero dropped reels per cut"},
 "not_applicable": ["commercial"],
 "radar_queries": ["aces color pipeline 2026"]}
J
git -C "$P/film-prod" add -A; git -C "$P/film-prod" commit -qm "film anchor profile"

mkdir -p "$P/secret-node/.claude" "$P/secret-node/dreams" "$P/secret-node/evolve"
printf 'ACMECORP\nPROJECTZETA\n' > "$P/secret-node/.claude/words.txt"
cat > "$(cfg_own aurora/scopes/clientx.json)" <<'J'
{"outcome_classes": {"secret_milestone": {"observation_days": 14}}}
J
git -C "$P/secret-node" add -A; git -C "$P/secret-node" commit -qm "secret init"

cat > "$CLAUDE_REPOS_JSON" <<'J'
{"repos": {"layer-repo": {}, "regatta-repo": {}, "film-prod": {}, "secret-node": {}},
 "scopes": {"regatta": {"repos": ["regatta-repo"]},
            "atlas": {"repos": ["layer-repo"]},
            "film": {"repos": ["film-prod"]},
            "umbrella": {"repos": ["secret-node", "regatta-repo"]},
            "clientx": {"repos": ["secret-node"], "confidential": true}}}
J

printf '{"goals": [{"id": "g1"}]}\n' > "$(cfg_own sextant/north-star.json)"
printf '{"time": "%s"}\n' "$(now)" > "$L/ops.jsonl"
printf '{"time": "%s"}\n' "$(now)" > "$L/ops-verdicts.jsonl"
printf '%s\tregatta\tBash\n' "$(now)" > "$L/fence.log"

# Simple git-commit stand-in for SCOPE_PASS_COMMIT (validates vault name and commits requested paths on main)
cat > "$T/vcommit.sh" <<'SH'
#!/usr/bin/env bash
set -eu
vname="$1"; shift
[ "$vname" = "vault" ] || { echo "bad vault $vname" >&2; exit 2; }
[ "$1" = "-m" ] || { echo "expected -m" >&2; exit 2; }
msg="$2"; shift 2
git add -- "$@"
git diff --cached --quiet || git commit -qm "$msg"
SH
chmod +x "$T/vcommit.sh"
export SCOPE_PASS_COMMIT="$T/vcommit.sh"

# ---- 1. Section file size, aliases, and real pass-reader coverage ------------------------------------------
echo "sections/evolve-scope.md — Ring 1 cap, aliases, and zero unread pass sources"
lines=$(wc -l < "$D/skills/aurora/sections/evolve-scope.md" | tr -d ' ')
check "$(grep -c '`scope-pass where` prints `vault-records yes`' "$D/skills/aurora/sections/evolve-scope.md")" 1 \
  "a vault-records scope is ready by evolve where's word, as weekly-run asks it"
check "$([ "$lines" -le 180 ] && echo ok || echo "over:$lines")" "ok" "evolve-scope.md is <= 180 lines ($lines)"
check "$(grep -c 'evolve-scope.md' "$D/skills/aurora/SKILL.md") $(grep -c 'evolve-scope.md' "$D/skills/aurora/sections/dream-scope.md") $(grep -c 'evolve-scope.md' "$D/skills/aurora/sections/dream.md")" \
  "2 3 1" "SKILL.md, dream-scope.md and dream.md alias dream --scope to evolve-scope.md"
# Scope dream answers belong to the owner; branches.md deliberately pre-fills its verdict instead.
python3 - "$D/skills/aurora/sections" <<'PY'
import re, sys
from pathlib import Path

sections = Path(sys.argv[1])
for name in ("dream-scope.md", "evolve-scope.md"):
    text = (sections / name).read_text(encoding="utf-8")
    assert "`➤ Recommended: <pick>`" in text and "empty `➤ Answer:`" in text, name
    assert "only the owner fills" in text, name
    answers = re.findall(r"^[ \t]*➤ Answer:([^\n]*)$", text, re.M)
    assert all(not answer.strip() for answer in answers), name + ": pre-filled answer"
dream = (sections / "dream-scope.md").read_text(encoding="utf-8")
for kind in ("P", "Q"):
    item = dream.split("\n" + kind + "1.", 1)[1].split("\n## ", 1)[0]
    assert re.search(r"\n    ➤ Recommended: [^\n]+\n    ➤ Answer:\n", item), kind
PY
check "$?" 0 "scope dream P/Q templates separate recommendations from empty owner answers"
check "$(tr '\n' ' ' < "$D/skills/aurora/sections/evolve-scope.md" | tr -s ' ' | grep -cF 'A pass on Antigravity or Codex reads the goals with `<regatta> sextant north-star show --json`, never by opening the file')" 1 \
  "a vendor's pass is told to read the goals through sextant: the guard closes the vault to it"
cov=$("$E" coverage --scope regatta --json --no-record)
check "$(echo "$cov" | j '[c["source"] for c in d["scopes"][0]["cells"] if c["reader"] == "pass" and c["state"] == "unread"]')" "[]" \
  "every reader=pass source in lenses.json is read by the real evolve-scope.md"

# ---- 2. Scope profiles: config dir, anchor fallback, knowledge-layer refusal, fenced anchor ----------------
echo "scope profiles — config dir first, anchor fallback, layer refusal, custom outcome_classes"
cov_f=$("$E" coverage --scope film --json --no-record)
check "$(echo "$cov_f" | j 'd["scopes"][0]["profile_error"], [c["state"] for c in d["scopes"][0]["cells"] if c["source"] == "cut-notes"]')" \
  "(False, ['observed'])" "film loads <anchor>/.claude/evolve-scope.json when no config-dir profile exists"
cov_u=$("$E" coverage --scope umbrella --json --no-record)
check "$(echo "$cov_u" | j 'd["scopes"][0]["profile_error"]')" "False" \
  "open scope whose first repo is confidential never opens that anchor's evolve-scope.json"
mkdir -p "$P/layer-repo/.claude"
printf '{"not_applicable": ["commercial"]}\n' > "$P/layer-repo/.claude/evolve-scope.json"
cov_a=$("$E" coverage --scope atlas --json --no-record)
check "$(echo "$cov_a" | j 'd["scopes"][0]["profile_error"], any("knowledge layer" in w for w in d["scopes"][0]["manifest"]["why"])')" \
  "(True, True)" "a profile placed inside the knowledge layer is refused (profile_error, never quiet)"
"$E" where atlas > "$T/where-bad.txt"; check "$? $(grep -c '^ready no — .*knowledge layer' "$T/where-bad.txt")" "1 1" \
  "  evolve where atlas reports ready no naming the knowledge-layer refusal"
rm -f "$P/layer-repo/.claude/evolve-scope.json"
printf '{"not_applicable": ["commercial", "meetings"]}\n' > "$(cfg_own aurora/scopes/atlas.json)"
"$E" where atlas > "$T/where-atlas.txt"; check "$? $(grep -c '^ready yes$' "$T/where-atlas.txt") $(grep -c '^vault-records true$' "$T/where-atlas.txt")" "0 1 1" \
  "  once moved to <config>/aurora/scopes/atlas.json, atlas is ready and targets vault-records"

# Validate custom outcome_class from film's anchor profile
cat > "$T/mk_finding.py" <<'PY'
import json, sys
sys.path.insert(0, sys.argv[1])
import evolve_schema as s
sc, oc, day, cyc, out = sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6]
f = {"id": "%s-cut-cadence" % sc.replace(":", "-"), "theme_id": "cut-cadence", "scope": sc, "cycle": cyc, "date": day,
     "need": "keep cut feedback fresh before lock", "process_revision": "evolve-scope@s5",
     "kind": "gap", "level": "UX", "lens": "product", "goal_ref": None,
     "evidence_refs": [{"source": "todo", "count": 3}], "source_freshness": {"todo": 1.0},
     "observation": "3 reels lacked cut notes", "hypothesis": "notes written after review",
     "counterevidence": "Reel 1 shipped cleanly without notes last cycle.", "p_success": 0.75,
     "intervention": "Require cut-notes entry before cut lock", "alternatives": ["park"],
     "smallest_test": "one reel", "acceptance_check": "evolve coverage --scope film --json exits 0",
     "benefit_check": {"check": "0 reels missing notes", "due": "2026-12-04"}, "observation_window": 21,
     "outcome_class": oc, "reversible": True, "auto_constructible": True, "auto_activatable": False,
     "size": "s", "est_list_usd": 3.0, "owner_minutes": 2, "maintenance_cost": None,
     "proposed_route": "build", "privacy_class": "open", "cooldown": 14, "prior_ids": [], "supersedes": None,
     "found_by": "pass", "also_found_by": [], "status": {"proposal": "proposed", "execution": None, "outcome": None},
     "action_version": 1, "target_scope": sc}
f["action_id"] = s.action_id(f["id"], 1, sc)
wrap = {"version": 1, "scope": sc, "cycle": cyc, "cutoff": day + "T21:00:00+00:00", "findings": [f]}
json.dump(wrap, open(out, "w"), indent=1)
PY
python3 "$T/mk_finding.py" "$D/lib" film festival_cut 2026-11-06 2026-W45 "$T/film-f.json"
"$E" validate findings "$T/film-f.json" --quiet; check "$?" 0 "evolve validate accepts a custom outcome_class declared in the scope's profile"
python3 "$T/mk_finding.py" "$D/lib" regatta festival_cut 2026-11-06 2026-W45 "$T/reg-bad-oc.json"
"$E" validate findings "$T/reg-bad-oc.json" --quiet > /dev/null; check "$?" 1 "  and refuses that outcome_class on another scope whose profile did not declare it"

# The findings cap: 5 unless the profile's findings_max widens it (1..20; the owner, 2026-12-19)
echo "findings cap — the default 5, a profile's findings_max, the cap enforced by validate and critic"
python3 "$T/mk_finding.py" "$D/lib" regatta code 2026-11-06 2026-W45 "$T/reg-one.json"
cat > "$T/n_findings.py" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
d["findings"] = d["findings"] * int(sys.argv[2])
json.dump(d, open(sys.argv[3], "w"))
PY
for n in 5 6 10 11; do python3 "$T/n_findings.py" "$T/reg-one.json" "$n" "$T/reg-$n.json"; done
cap_of() { "$E" coverage --scope regatta --json --no-record | j 'd["scopes"][0]["profile_error"], d["scopes"][0]["manifest"]["findings_cap"]'; }
check "$(cap_of)" "(False, {'max': 5, 'source': 'default'})" "no findings_max: the manifest states the default cap 5"
"$E" validate findings "$T/reg-5.json" --scope regatta --quiet; check "$?" 0 "  5 findings hold at the default cap"
out=$("$E" validate findings "$T/reg-6.json" --scope regatta); rc=$?
check "$rc $(printf '%s\n' "$out" | grep -c "^findings: 6 above the scope's findings cap 5 (the default")" "1 1" "  6 refused, naming the cap and its source"
printf '{"findings_max": 10}\n' > "$P/regatta-repo/.claude/evolve-scope.json"
check "$(cap_of)" "(False, {'max': 10, 'source': 'profile'})" "an anchor profile holding only findings_max: 10 is accepted, and the manifest states it"
"$E" validate findings "$T/reg-10.json" --scope regatta --quiet; check "$?" 0 "  10 findings hold at cap 10"
out=$("$E" validate findings "$T/reg-11.json" --scope regatta); rc=$?
check "$rc $(printf '%s\n' "$out" | grep -c "^findings: 11 above the scope's findings cap 10 (the profile's findings_max)$")" "1 1" "  11 refused at cap 10, naming the profile"
out=$("$E" validate findings "$T/reg-11.json"); rc=$?
check "$rc $(printf '%s\n' "$out" | grep -c "cap 10 (the profile")" "1 1" "  the file's own scope sets the cap when --scope is not given"
crit=$(GATE_EVOLVE_CRITIC_PROVIDER=off "$E" critic "$T/reg-11.json" --scope regatta --json)
check "$(echo "$crit" | j 'd["ok"], sum("findings cap 10" in x for x in d["deterministic"])')" "(False, 1)" \
  "  the record gate's deterministic checks refuse 11 too (critic, record)"
for bad in 0 21 '"10"' true 2.5; do
  printf '{"findings_max": %s}\n' "$bad" > "$P/regatta-repo/.claude/evolve-scope.json"
  got=$("$E" coverage --scope regatta --json --no-record | j 'd["scopes"][0]["profile_error"], any("findings_max is no whole number from 1 to 20" in w for w in d["scopes"][0]["manifest"]["why"])')
  check "$got" "(True, True)" "  findings_max $bad: a profile error naming the key (held, never quiet)"
done
"$E" validate findings "$T/reg-5.json" --scope regatta > /dev/null 2>&1; check "$?" 2 "  and validate --scope refuses to judge against a bad profile"
out=$("$E" validate findings "$T/reg-6.json"); rc=$?
check "$rc $(printf '%s\n' "$out" | grep -c "cap 5 (the default: the scope's profile cannot be read)$")" "1 1" \
  "  without --scope, a bad profile is judged at the default and named as the profile's fault"
rm -f "$P/regatta-repo/.claude/evolve-scope.json"
check "$(cap_of)" "(False, {'max': 5, 'source': 'default'})" "  the profile gone: back to the default cap"

# ---- 3. evolve where readiness on workflow.json in_place ---------------------------------------------------
echo "evolve where — workflow.json requires both dreams/ and evolve/ in in_place"
"$E" where regatta --day 2026-11-06 > "$T/w-reg1.txt"; rc=$?
check "$rc $(grep -c 'evolve/ not in the anchor.s in_place' "$T/w-reg1.txt")" "1 1" "missing evolve/ in .claude/workflow.json -> ready no (exit 1)"
printf '{"main": "main", "in_place": ["dreams/", "evolve/"]}\n' > "$P/regatta-repo/.claude/workflow.json"
git -C "$P/regatta-repo" commit -qam "add evolve/ to in_place"
"$E" where regatta --day 2026-11-06 > "$T/w-reg2.txt"; rc=$?
check "$rc $(grep -c '^ready yes$' "$T/w-reg2.txt")" "0 1" "with dreams/ and evolve/ in in_place -> ready yes (exit 0)"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["scopes"]["zz-nul"] = {"repos": ["/srv/a\0b"], "confidential": True}; json.dump(d, open(sys.argv[2], "w"))' \
  "$CLAUDE_REPOS_JSON" "$T/nul-repos.json"
CLAUDE_REPOS_JSON="$T/nul-repos.json" "$E" where regatta --day 2026-11-06 > "$T/w-nul.txt" 2>&1; rc=$?
check "$rc $(grep -c '^ready no — no records branch can be named' "$T/w-nul.txt") $(grep -c 'Traceback\|/srv/a' "$T/w-nul.txt")" "1 1 0" \
  "another scope's entry that cannot be judged -> ready no (exit 1), the entry not named"

# ---- 4. evolve open: rotating deep lens, research status, quiet earned vs refused --------------------------
echo "evolve open — rotating deep lens, outside: stale vs complete, quiet receipt earned and refused"
op1=$("$E" open regatta --day 2026-11-02 --quiet-exit --json); rc1=$?
check "$rc1 $(echo "$op1" | j 'd["outside"], d["quiet_ok"]')" "0 ('stale', False)" \
  "first open with no research artefact: outside=stale, not quiet (exit 0)"
check "$(echo "$op1" | j 'd["findings_cap"]') $(j 'd["findings_cap"]' < "$EVOLVE_STATE/manifests/regatta.opening.json")" \
  "{'max': 5, 'source': 'default'} {'max': 5, 'source': 'default'}" "  open states the scope's findings cap in its JSON and the opening manifest"
dl_w1=$(echo "$op1" | j 'd["deep_lens"]')
dl_w2=$("$E" open regatta --day 2026-11-09 --json | j 'd["deep_lens"]')
dl_film_w1=$("$E" open film --day 2026-11-02 --json | j 'd["deep_lens"]')
check "$([ "$dl_w1" != "$dl_w2" ] && [ "$dl_w1" != "$dl_film_w1" ] && echo rotated)" "rotated" \
  "deep lens rotates across consecutive weeks ($dl_w1 -> $dl_w2) and across scopes ($dl_film_w1)"
mkdir -p "$L/sextant"
printf '{"status": "incomplete", "time": "%s"}\n' "$(now)" > "$L/sextant/2026-11-06-research.json"
check "$("$E" open regatta --day 2026-11-06 --json | j 'd["outside"]')" "stale" "an incomplete research artefact still records outside: stale"
printf '{"status": "complete", "time": "%s"}\n' "$(now)" > "$L/sextant/2026-11-06-research.json"
check "$("$E" open regatta --day 2026-11-06 --json | j 'd["outside"]')" "complete" "a complete research artefact of the night records outside: complete"

# ---- 5. evolve critic: deterministic cold checks + blinded model critic on gate evolve.critic --------------
echo "evolve critic — deterministic cold checks, blinded model critic, and confidential vendor guard"
cat > "$T/claude-stub.py" <<'PY'
#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
prompt = sys.stdin.read()
log_f = os.environ.get("STUB_LOG")
if log_f:
    open(log_f, "w").write(json.dumps({"args": args, "prompt": prompt}))
assert "-p" in args and "--output-format" in args and "--json-schema" in args, f"missing flags: {args}"
assert "--tools" in args and "--no-session-persistence" in args, f"missing isolation flags: {args}"
schema = json.loads(args[args.index("--json-schema") + 1])
if "UPSTREAM" in prompt or "confidential project" in prompt:
    # scope.upstream classify call
    out = {"items": {k: "clean" for k in schema.get("properties", {}).get("items", {}).get("properties", {})}}
    if not out["items"]:
        out = {k: "clean" for k in schema.get("required", [])}
else:
    # evolve.critic generate call
    mode = os.environ.get("CRITIC_MODE", "pass")
    if mode == "error":   # a spent login: the CLI's own error reply
        print(json.dumps({"is_error": True, "result": "You've hit your weekly limit"})); sys.exit(1)
    if mode == "empty":   # a CLI that starts and says nothing on stdout
        print("not signed in", file=sys.stderr); sys.exit(1)
    out = {fid: {"verdict": mode, "reason": "acceptance check does not test intervention" if mode == "drop" else "sound"}
           for fid in schema.get("required", [])}
print(json.dumps({"is_error": False, "total_cost_usd": 0.012, "structured_output": out}))
PY
chmod +x "$T/claude-stub.py"

python3 "$T/mk_finding.py" "$D/lib" regatta code 2026-11-06 2026-W45 "$T/reg-good.json"
CLAUDE_BIN="$T/claude-stub.py" STUB_LOG="$T/critic-call.json" "$E" critic "$T/reg-good.json" --scope regatta --require-model --json > "$T/critic-ok.json"; check "$?" 0 \
  "evolve critic passes a sound finding through deterministic checks and gate evolve.critic"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print("--model" in d["args"], "sonnet" in d["args"], "owner_minutes" in d["prompt"])' "$T/critic-call.json")" \
  "True True False" "  uses sonnet from models.json and strips owner_minutes preferences from the cold packet"
CLAUDE_BIN="$T/claude-stub.py" CRITIC_MODE=drop "$E" critic "$T/reg-good.json" --scope regatta --json > "$T/critic-drop.json"; check "$?" 1 \
  "  a finding dropped by the blinded critic exits 1 and names its reason"
for m in error empty; do
  out=$(CLAUDE_BIN="$T/claude-stub.py" CRITIC_MODE=$m "$E" critic "$T/reg-good.json" --scope regatta 2>&1); rc=$?
  check "$rc $(printf '%s' "$out" | grep -c 'critic: skipped, the model did not run') $(printf '%s' "$out" | grep -c clean)" "2 1 0" \
    "  a failing model ($m) exits 2 and says skipped, never clean"
done
CLAUDE_BIN="$T/claude-stub.py" CRITIC_MODE=error "$E" critic "$T/reg-good.json" --scope regatta --json > "$T/critic-fail.json"; rc=$?
check "$rc $(j 'd["ok"], d["meta"]["gate"], d["meta"].get("failed")' < "$T/critic-fail.json")" "2 (False, 'skipped', True)" \
  "  --json: ok false, the gate skipped and failed"
GATE_LOG="$T/gate-empty.jsonl" CLAUDE_BIN="$T/claude-stub.py" CRITIC_MODE=empty "$E" critic "$T/reg-good.json" --scope regatta > /dev/null 2>&1
check "$(grep -c 'not signed in' "$T/gate-empty.jsonl" 2>/dev/null)" 1 "  an open scope's gate row carries what the CLI said instead of JSON"
GATE_LOG="$T/gate-error.jsonl" CLAUDE_BIN="$T/claude-stub.py" CRITIC_MODE=error "$E" critic "$T/reg-good.json" --scope regatta > /dev/null 2>&1
check "$(grep -c 'claude -p: You.ve hit your weekly limit' "$T/gate-error.jsonl" 2>/dev/null)" 1 "  …and the CLI's own error reply (a spent login), never a bare parse error"
# a launchd job's bare PATH, this python3 first (the stub's `env python3` finds it), and no claude
mkdir -p "$T/py-only" && ln -sf "$(command -v python3)" "$T/py-only/python3"
if PATH=/usr/bin:/bin command -v claude > /dev/null 2>&1; then
  echo "skip no claude anywhere: this host has one in /usr/bin or /bin"
else
  out=$(PATH="$T/py-only:/usr/bin:/bin" "$T/py-only/python3" "$E" critic "$T/reg-good.json" --scope regatta 2>&1); rc=$?
  check "$rc $(printf '%s' "$out" | grep -c 'claude not installed')" "2 1" "  no claude anywhere: exit 2, skipped (claude not installed)"
  # the same guard: a claude in /usr/bin would come before the home folder's link
  mkdir -p "$T/h/.local/bin" && cp "$T/claude-stub.py" "$T/h/.local/bin/claude" && chmod +x "$T/h/.local/bin/claude"
  PATH="$T/py-only:/usr/bin:/bin" STUB_LOG="$T/critic-local.json" "$T/py-only/python3" "$E" critic "$T/reg-good.json" --scope regatta > /dev/null 2>&1; rc=$?
  check "$rc $([ -f "$T/critic-local.json" ] && echo sent || echo unsent)" "0 sent" \
    "  claude absent from PATH, present in the home folder's .local/bin: found, the critic runs"
  rm -f "$T/h/.local/bin/claude"
fi

# Deterministic refusals: blind_spot without sensor, strength with n < 5, missing counterevidence on build
python3 -c '
import json, sys
d = json.load(open(sys.argv[1]))
f = d["findings"][0]
f["kind"] = "blind_spot"
f["intervention"] = "Remind people in prose"
f["acceptance_check"] = "looks better"
f["counterevidence"] = ""
json.dump(d, open(sys.argv[2], "w"))
' "$T/reg-good.json" "$T/reg-bad-critic.json"
GATE_EVOLVE_CRITIC_PROVIDER=off "$E" critic "$T/reg-bad-critic.json" --scope regatta --json > "$T/det-bad.json"; rc=$?
check "$rc $(j 'len(d["deterministic"]) >= 2' < "$T/det-bad.json")" "1 True" \
  "  deterministic checks catch a blind_spot without a sensor and a build without counterevidence even when the model is off"

# Confidential vendor guard on evolve.critic
MARK="confidential:$(printf clientx | python3 -c 'import hashlib,sys; print(hashlib.sha256(sys.stdin.read().encode()).hexdigest()[:8])')"
python3 "$T/mk_finding.py" "$D/lib" "$MARK" secret_milestone 2026-11-06 2026-W45 "$T/conf-good.json"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["findings"][0]["privacy_class"]="confidential"; json.dump(d, open(sys.argv[1],"w"))' "$T/conf-good.json"
GATE_EVOLVE_CRITIC_PROVIDER=codex CLAUDE_BIN="$T/claude-stub.py" "$E" critic "$T/conf-good.json" --scope clientx > /dev/null 2>&1
check "$?" 2 "  non-claude provider on evolve.critic is refused (exit 2) for a confidential scope"

# ---- 6. evolve record: regatta records branch + plumb export, quiet earned, due benefit check wake ---------
echo 'evolve record — open scope records branch, $ASKS_FINDINGS -> plumb asks, quiet earned and due-check wake'
"$E" open regatta --day 2026-11-06 > "$T/open-reg.txt"
check "$(grep -c '^findings cap: 5 (default)$' "$T/open-reg.txt")" 1 "open's text names the findings cap the pass works to"
mkdir -p "$P/regatta-repo/evolve"
cp "$T/reg-good.json" "$P/regatta-repo/evolve/2026-11-06.findings.json"
printf '# Evolve — regatta — 2026-11-06\n\nOne validated finding.\n' > "$P/regatta-repo/evolve/2026-11-06.md"
CLAUDE_REPOS_JSON="$T/nul-repos.json" "$E" record regatta --day 2026-11-06 --cost 0.42 > "$T/rec-nul.txt" 2>&1; rc=$?
check "$rc $(grep -c 'no records branch can be named' "$T/rec-nul.txt") $([ -e "$P/regatta-repo/evolve/2026-11-06-receipt.json" ] && echo wrote)" "1 1 " \
  "evolve record where no records branch can be named: refused before anything is written"
"$E" record regatta --day 2026-11-06 --cost 0.42 > "$T/rec-reg.txt"; check "$?" 0 "evolve record regatta lands complete (exit 0)"
br=$("$E" where regatta --day 2026-11-06 | sed -n 's/^records-branch //p')
check "$(git -C "$P/regatta-repo" cat-file -t "$br:evolve/2026-11-06.findings.json") $([ ! -e "$P/regatta-repo/evolve/2026-11-06.findings.json" ] && echo cleaned)" \
  "blob cleaned" "  committed on records-branch via git plumbing and untracked working-tree copy removed"
git -C "$P/regatta-repo" show "$br:evolve/2026-11-06-receipt.json" > "$T/reg-rc.json"
# baseline REPO REF DAY: the committed manifest as the next pass takes it: its hash the receipt's, no why, no repo or host
cat > "$T/baseline.py" <<'PY'
import hashlib, json, subprocess, sys
repo, ref, day = sys.argv[1:4]
rc, m = (json.loads(subprocess.run(["git", "-C", repo, "show", "%s:evolve/%s-%s.json" % (ref, day, k)], capture_output=True, check=True).stdout)
         for k in ("receipt", "manifest"))
sha = hashlib.sha256(json.dumps(m, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
print(sha == rc["manifest_sha"], "why" in m, [w for w in ("testhost", "-repo", "film-prod") if w in json.dumps(m)])
PY
adopted() {   # SCOPE: what its next opening run says of a baseline with this host's own copy gone
  mv "$EVOLVE_STATE/manifests/$1.complete.json" "$T/own-copy.json"
  "$E" coverage --scope "$1" --json --no-record | j '[w for w in d["scopes"][0]["manifest"]["changed"] if "yet" in w], [w for w in d["scopes"][0]["manifest"]["why"] if "no commit" in w]'
  mv "$T/own-copy.json" "$EVOLVE_STATE/manifests/$1.complete.json"
}
check "$(python3 "$T/baseline.py" "$P/regatta-repo" "$br" 2026-11-06) $([ ! -e "$P/regatta-repo/evolve/2026-11-06-manifest.json" ] && echo cleaned)" \
  "True False [] cleaned" "  the pass's manifest is committed beside it, by the hash the receipt names"
check "$(adopted regatta)" "([], [])" "  and read back from the records branch where this host keeps no copy"
"$E" validate receipt "$T/reg-rc.json" --quiet; check "$?" 0 "  committed evolve/<day>-receipt.json validates against RECEIPT schema"
check "$([ -f "$ASKS_FINDINGS/regatta-2026-11-06.json" ] && echo exported)" "exported" "  open scope findings exported to \$ASKS_FINDINGS"
# carried findings read off the records branch the complete receipt names (Evolve 2026-12-19: 0 while on an open PR)
cat > "$T/carried.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1] + "/lib")
import find_core
sys.path.insert(0, find_core.hooks())
import common
ev = common.load_source("evolve_carried", sys.argv[1] + "/bin/evolve")
_, sc, fence, *_ = ev.resolve_scope_one(sys.argv[2])
print(ev.reconcile_carried(sc, sys.argv[3], fence)["carried_total"])
PY
carried() { python3 "$T/carried.py" "$D" regatta "$1"; }
check "$(ls "$P/regatta-repo/evolve" | grep -c findings) $(carried 2026-11-07) $(carried 2026-11-06)" "0 1 0" \
  "  findings only on the records branch are carried the next day (carried_total 1), never on their own day"
git -C "$P/regatta-repo" update-ref "refs/remotes/origin/$br" "$br"; git -C "$P/regatta-repo" update-ref -d "refs/heads/$br"
check "$(carried 2026-11-07)" "1" "  with no local branch, origin's copy of it is read"
git -C "$P/regatta-repo" update-ref "refs/heads/$br" "refs/remotes/origin/$br"; git -C "$P/regatta-repo" update-ref -d "refs/remotes/origin/$br"
# Verify plumb's asks load_findings() reads the exported file and formats 3-family status
check "$(ASKS_FINDINGS="$ASKS_FINDINGS" ASKS_STATE="$T/asks-st" python3 -c '
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("asks", "'"$ASKS"'").load_module()
fs = m.load_findings()
st = fs[0]["status"]
st_word = (st.get("proposal") or "proposed") if isinstance(st, dict) else st
print(len(fs), fs[0]["id"], st_word)
')" "1 regatta-cut-cadence proposed" "  plumb/bin/asks loads the exported S5 finding list and reads its 3-family status"

# Quiet receipt earned on unchanged scope
"$E" open regatta --day 2026-11-07 --quiet-exit --json > "$T/q-earned.json"; check "$?" 3 \
  "unchanged scope with fresh collector receipts and 0 due checks earns quiet at \$0 (exit 3)"
check "$(j 'd["receipt"]["receipt"], d["receipt"]["cost_usd"]' < "$T/q-earned.json") $(grep -c '2026-11-07 evolve --scope regatta: quiet' "$P/vault-repo/log.md")" \
  "('quiet', 0.0) 1" "  writes valid quiet receipt at cost 0.0 and logs quiet in vault/log.md"

# a quiet re-run on the day a pass completed keeps that day's complete receipt: it names the records branch
cat > "$T/quiet-over.py" <<'PY'
import json, sys, types
sys.path.insert(0, sys.argv[1] + "/lib")
import find_core
sys.path.insert(0, find_core.hooks())
import common
ev = common.load_source("evolve_quiet_over", sys.argv[1] + "/bin/evolve")
sc = types.SimpleNamespace(label="quiet-over")
got = []
for kind in ("quiet", "complete", "quiet"):
    wrote = ev._write_state_receipt(sc, "2026-11-08", {"receipt": kind})
    p = ev.state_dir() / "receipts" / "quiet-over" / "2026-11-08-receipt.json"
    got.append("%s:%s" % (json.load(open(p, encoding="utf-8"))["receipt"], wrote))
print(" ".join(got))
PY
check "$(python3 "$T/quiet-over.py" "$D")" "quiet:True complete:True complete:False" "a quiet receipt never replaces the same day's complete one, and says it was not written"
qr="$EVOLVE_STATE/receipts/regatta/2026-11-07-receipt.json"; cp "$qr" "$T/q-keep.json"
printf '{"receipt": "complete", "day": "2026-11-07"}\n' > "$qr"
check "$("$E" open regatta --day 2026-11-07 --quiet-exit --json | j 'd["receipt"]["receipt"]')|$("$E" record regatta --day 2026-11-07 --quiet)" \
  "complete|evolve record regatta: the complete receipt of 2026-11-07 is kept" "  and open and record say the complete one was kept, never that quiet was earned"
check "$(WEEKLY_AGAIN=1 "$E" open regatta --day 2026-11-07 --quiet-exit | grep -c 'quiet earned$'; echo "${PIPESTATUS[0]}")" "1
0" "  with WEEKLY_AGAIN=1, a pass asked for on purpose: no quiet exit"
# weekly-run's own lines for that exit 3, over what open really prints (its RECEIPT case, run as it stands there)
sed -n '/^      case "\$out" in$/,/^      esac$/p' "$D/bin/weekly-run" > "$T/receipt-case.sh"
said() { (scope=regatta day=2026-11-07; out=$("$E" open regatta --day 2026-11-07 --quiet-exit 2>&1); . "$T/receipt-case.sh"); }
kept_line=$(said); cp "$T/q-keep.json" "$qr"
check "$(echo "$kept_line" | cut -d: -f1)|$(said | cut -d: -f1)" "RECEIPT complete|RECEIPT quiet" "  the night's log says kept over the complete one, quiet where one was written"
hashes() { (scope=regatta day=2026-11-07 claim_quiet=""; out=$("$E" open regatta --day 2026-11-07 --quiet-exit 2>&1); . "$T/receipt-case.sh" > /dev/null; echo "$claim_quiet"); }
check "$(hashes | grep -cE '^--manifest [0-9a-f]{64} --baseline [0-9a-f]{64}$')" 1 "  and takes both of the line's hashes for the claim's end (evolve-any-node S3)"
# a findings read off git that did not finish may hide a due check: never quiet
cat > "$T/unread.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1] + "/lib")
import find_core
sys.path.insert(0, find_core.hooks())
import common
ev = common.load_source("evolve_unread", sys.argv[1] + "/bin/evolve")
ev.carried_recs = lambda sc, home, before, unread=None: unread.append("HEAD:evolve/x") or {}
sys.exit(ev.main(sys.argv[2:]))
PY
python3 "$T/unread.py" "$D" open regatta --day 2026-11-07 --quiet-exit --json > "$T/unread.json"; urc=$?
check "$urc $(j 'd["quiet_ok"], d["why"]' < "$T/unread.json")" "0 (False, ['a carried findings read did not finish'])" "a carried read that did not finish: open is not quiet, and says why"
python3 "$T/unread.py" "$D" record regatta --day 2026-11-07 --quiet > /dev/null 2> "$T/unread.err"; urc=$?
check "$urc $(grep -c 'a carried findings read did not finish' "$T/unread.err")" "1 1" "  and record --quiet refuses"
# each git read of the carry, killed: HEAD's listing as much as a file's own bytes
cat > "$T/killed.py" <<'PY'
import datetime as dt, pathlib, subprocess, sys, types
sys.path.insert(0, sys.argv[1] + "/lib")
import find_core
sys.path.insert(0, find_core.hooks())
import common
ev = common.load_source("evolve_killed", sys.argv[1] + "/bin/evolve")
home = pathlib.Path(sys.argv[2])
real, verb = subprocess.run, [None]
def run(cmd, *a, **k):
    return subprocess.CompletedProcess(cmd, -9, b"", b"") if verb[0] in cmd else real(cmd, *a, **k)
subprocess.run = run
sc = types.SimpleNamespace(label="killed", vault_records=False, anchor=home, records_home=None)
now = dt.datetime.now().astimezone()
for v in (None, "ls-tree", "show"):
    verb[0], unread = v, []
    got = ev.carried_recs(sc, home, ev.LATER, unread)
    print(v, sorted(got), unread, ev._sense_carried(sc, lambda p: False, now, 8)["state"])
# an old record in hand while a newer one's read was cut: never graded by the old one's age
ev.carried_recs = lambda s, h, b, unread=None: unread.append("x:y") or {"2020-01-01": {}}
print(ev._sense_carried(sc, lambda p: False, now, 8)["state"])
PY
mkdir -p "$T/killed/evolve"; git -C "$T/killed" init -q
kd=$(python3 -c 'import datetime as d; print(d.date.today().isoformat())'); printf '{"findings": []}\n' > "$T/killed/evolve/$kd.findings.json"
git -C "$T/killed" add -A; git -C "$T/killed" commit -qm f; rm "$T/killed/evolve/$kd.findings.json"
check "$(python3 "$T/killed.py" "$D" "$T/killed" | tr '\n' '|')" \
  "None ['$kd'] [] observed|ls-tree [] ['HEAD:evolve/'] inaccessible|show [] ['HEAD:evolve/$kd.findings.json'] inaccessible|inaccessible|" \
  "a killed ls-tree or show is an unfinished read, never no findings, and an old record in hand never stands for the newest"

python3 "$D/tests/evolve-wakes.py" "$D" "$T" "$P" "$L" || fails=$((fails + 1))

# Merge a routed finding with due benefit_check <= 2026-12-05 and verify quiet is refused on 2026-12-05
# first as GitHub and sync.py leave it: the head gone, the merge on origin's main (or the archive), this HEAD behind
brsha=$(git -C "$P/regatta-repo" rev-parse "$br"); git -C "$P/regatta-repo" branch -q -D "$br"
for at in "refs/remotes/origin/main" "refs/archive/$br"; do
  was=$(git -C "$P/regatta-repo" rev-parse -q --verify "$at"); git -C "$P/regatta-repo" update-ref "$at" "$brsha"
  check "$(carried 2026-11-07 2>&1)" "1" "  merged, its branch deleted and this checkout behind: carried from ${at%%/main*}"
  if [ -n "$was" ]; then git -C "$P/regatta-repo" update-ref "$at" "$was"; else git -C "$P/regatta-repo" update-ref -d "$at"; fi
done
# origin's default is another branch and the workflow names none: the records PR went to main all the same
git -C "$P/regatta-repo" update-ref refs/remotes/origin/develop HEAD; wasm=$(git -C "$P/regatta-repo" rev-parse -q --verify refs/remotes/origin/main)
git -C "$P/regatta-repo" symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/develop; git -C "$P/regatta-repo" update-ref refs/remotes/origin/main "$brsha"
check "$(carried 2026-11-07 2>&1)" "1" "  origin's default another branch: origin's main is read too, as reconcile reads it"
git -C "$P/regatta-repo" symbolic-ref -d refs/remotes/origin/HEAD; git -C "$P/regatta-repo" update-ref -d refs/remotes/origin/develop
if [ -n "$wasm" ]; then git -C "$P/regatta-repo" update-ref refs/remotes/origin/main "$wasm"; else git -C "$P/regatta-repo" update-ref -d refs/remotes/origin/main; fi
git -C "$P/regatta-repo" merge -q --no-edit "$brsha"   # the wake cases landed baselines on main since
check "$(carried 2026-11-07 2>&1)" "1" "  merged and its branch deleted: still carried once (from main), the gone branch no error"
python3 -c '
import json, sys
p = sys.argv[1]
d = json.load(open(p))
d["findings"][0]["status"] = {"proposal": "routed", "execution": "shipped", "outcome": "pending"}
d["findings"][0]["benefit_check"] = {"check": "0 broken reels", "due": "2026-12-04"}
json.dump(d, open(p, "w"), indent=1)
' "$P/regatta-repo/evolve/2026-11-06.findings.json"
git -C "$P/regatta-repo" commit -qam "routed finding shipped"
"$E" open regatta --day 2026-11-08 > /dev/null
"$E" coverage --scope regatta --promote > /dev/null
python3 "$D/tests/land_baseline.py" "$EVOLVE_STATE/manifests/regatta.complete.json" "$P/regatta-repo" 2026-11-08
printf '{"time": "%s"}\n' "$(now)" > "$EVOLVE_STATE/receipts/regatta/week-digest.json"
op_due=$("$E" open regatta --day 2026-12-05 --quiet-exit --json); rc_due=$?
check "$rc_due $(echo "$op_due" | j 'len(d["reconciled"]["due_checks"]), d["quiet_ok"]')" "0 (1, False)" \
  "a due benefit_check wakes the pass: quiet refused (exit 0, not 3) and reconciled lists the due check"

# ---- 7. atlas records: staged outside <vault> and <layer>, committed into <vault>/evolve/ ------------------
echo "atlas pass — staged outside <vault>, committed into <vault>/evolve/, <layer> untouched"
stg_a=$("$E" where atlas --day 2026-11-06 | sed -n 's/^staging //p')
stg_loc=outside
case "$stg_a" in
  "$P/vault-repo"*|"$P/layer-repo"*) stg_loc=bad ;;
esac
check "$stg_loc" "outside" \
  "atlas staging dir sits outside both <vault> and <layer>"
mkdir -p "$stg_a/evolve"
"$E" open atlas --day 2026-11-06 > /dev/null
python3 "$T/mk_finding.py" "$D/lib" atlas code 2026-11-06 2026-W45 "$stg_a/evolve/2026-11-06.findings.json"
printf '# Evolve — atlas — 2026-11-06\n\nKnowledge pass.\n' > "$stg_a/evolve/2026-11-06.md"
layer_head_before=$(git -C "$P/layer-repo" rev-parse HEAD)
"$E" record atlas --day 2026-11-06 > /dev/null; check "$?" 0 "evolve record atlas commits into <vault>/evolve/ (exit 0)"
check "$(git -C "$P/vault-repo" cat-file -t HEAD:evolve/2026-11-06.findings.json) $([ ! -d "$stg_a" ] && echo cleaned) $(git -C "$P/layer-repo" status --porcelain | wc -l | tr -d ' ')" \
  "blob cleaned 0" "  committed on <vault> main, staging cleaned, <layer> completely untouched ($([ "$(git -C "$P/layer-repo" rev-parse HEAD)" = "$layer_head_before" ] && echo same-head))"

check "$(python3 "$T/baseline.py" "$P/vault-repo" HEAD 2026-11-06)" "True False []" "  its manifest beside it, the vault being its records home"
check "$(adopted atlas)" "([], [])" "  and the vault's is the next pass's baseline"
# a half pass recorded late, another day's pass opened since: that manifest has seen what the half pass did not
"$E" open atlas --day 2026-11-10 > /dev/null
stg_b=$("$E" where atlas --day 2026-11-09 | sed -n 's/^staging //p'); mkdir -p "$stg_b/evolve"
python3 "$T/mk_finding.py" "$D/lib" atlas code 2026-11-09 2026-W45 "$stg_b/evolve/2026-11-09.findings.json"
printf '# Evolve — atlas — 2026-11-09\n\nKnowledge pass.\n' > "$stg_b/evolve/2026-11-09.md"
"$E" record atlas --day 2026-11-09 > /dev/null 2> "$T/late.txt"; rc=$?
check "$rc $(grep -c "the opening manifest is the pass of 2026-11-10's" "$T/late.txt") $(git -C "$P/vault-repo" ls-tree --name-only HEAD evolve/ | grep -c 2026-11-09-)" "0 1 1" \
  "  recorded over another day's opening: complete, its receipt alone committed, and it says so"
# drafts an earlier try left, then a later opening of the same day whose session died: it saw what the drafts' pass did not
stg_d=$("$E" where atlas --day 2026-11-08 | sed -n 's/^staging //p'); mkdir -p "$stg_d/evolve"
python3 "$T/mk_finding.py" "$D/lib" atlas code 2026-11-08 2026-W45 "$stg_d/evolve/2026-11-08.findings.json"
printf '# Evolve — atlas — 2026-11-08\n\nKnowledge pass.\n' > "$stg_d/evolve/2026-11-08.md"
python3 -c 'import os, sys, time; os.utime(sys.argv[1], (time.time() - 60,) * 2)' "$stg_d/evolve/2026-11-08.findings.json"
"$E" open atlas --day 2026-11-08 > /dev/null
"$E" record atlas --day 2026-11-08 --if-drafted > /dev/null 2> "$T/late.txt"; rc=$?
check "$rc $(grep -c "a later run's: the findings were written before it" "$T/late.txt") $(git -C "$P/vault-repo" ls-tree --name-only HEAD evolve/ | grep -c 2026-11-08-)" "0 1 1" \
  "  recorded over a later opening of its own day: its receipt alone committed too"
# no pass opened: a record that stopped for its drafts leaves a manifest of its own, never the retry's baseline
rm -f "$EVOLVE_STATE"/manifests/atlas.opening*.json; "$E" record atlas --day 2026-11-11 > /dev/null 2>&1; rc1=$?
stg_c=$("$E" where atlas --day 2026-11-11 | sed -n 's/^staging //p'); mkdir -p "$stg_c/evolve"
python3 "$T/mk_finding.py" "$D/lib" atlas code 2026-11-11 2026-W46 "$stg_c/evolve/2026-11-11.findings.json"
printf '# Evolve — atlas — 2026-11-11\n\nKnowledge pass.\n' > "$stg_c/evolve/2026-11-11.md"
"$E" record atlas --day 2026-11-11 > /dev/null 2> "$T/late.txt"; rc=$?
check "$rc1 $rc $(grep -c "the pass opened none" "$T/late.txt") $(git -C "$P/vault-repo" ls-tree --name-only HEAD evolve/ | grep -c 2026-11-11-)" "1 0 1 1" \
  "  recorded with no opening, at the second try: its receipt alone committed too"

# ---- 8. Confidential scope: export gate required, held on leak, never exported to $ASKS_FINDINGS -----------
echo "confidential scope — export gate enforced, held on words.txt hit, never exported to \$ASKS_FINDINGS"
mkdir -p "$P/secret-node/evolve"
# drafted by the name `open` gives the pass; what record commits is conf-good.json, on the marker (names-open S8)
python3 - "$D/lib" "$T/conf-good.json" "$P/secret-node/evolve/2026-11-06.findings.json" <<'PY'
import json, sys
sys.path.insert(0, sys.argv[1])
import evolve_schema as s
d = json.load(open(sys.argv[2])); f = d["findings"][0]
d["scope"] = f["scope"] = f["target_scope"] = "clientx"
f["action_id"] = s.action_id(f["id"], f["action_version"], "clientx")
json.dump(d, open(sys.argv[3], "w"))
open(sys.argv[3].replace(".findings.json", ".md"), "w").write("# Evolve — confidential — 2026-11-06\n\nAction %s waits.\n" % f["action_id"])
PY
"$E" record clientx --day 2026-11-06 > /dev/null 2>&1; check "$?" 1 \
  "confidential scope without dreams/<day>-upstream.md is refused (never bypasses scope-pass export gate)"
printf '# Dream — 2026-11-06\nInternal note on ACMECORP.\n' > "$P/secret-node/dreams/2026-11-06.md"
printf '# Upstream — 2026-11-06\n\nU1. ACMECORP taught us to fence paths — rules/engineering.md\n' > "$P/secret-node/dreams/2026-11-06-upstream.md"
CLAUDE_BIN="$T/claude-stub.py" "$E" record clientx --day 2026-11-06 > /dev/null 2>&1; check "$?" 3 \
  "confidential upstream draft naming a words.txt term exits 3 (held)"
check "$(ls "$ASKS_FINDINGS" | grep -ic 'clientx\|secret\|confidential')" 0 "  held confidential pass writes nothing to \$ASKS_FINDINGS"
printf '# Upstream — 2026-11-06\n\nU1. Validate schemas before export — rules/engineering.md\n' > "$P/secret-node/dreams/2026-11-06-upstream.md"
CLAUDE_BIN="$T/claude-stub.py" "$E" record clientx --day 2026-11-06 > /dev/null; check "$?" 0 \
  "clean confidential draft passes scan + scope.upstream judge and records complete (exit 0)"
c=$(git -C "$P/secret-node" log --all -1 --format=%H -- evolve/2026-11-06.findings.json)
git -C "$P/secret-node" show "$c:evolve/2026-11-06.findings.json" > "$T/conf-stored.json"
check "$(python3 -c 'import json,sys; a, b = (json.load(open(p)) for p in sys.argv[1:]); print(a == b, a["findings"][0]["action_id"] == b["findings"][0]["action_id"])' "$T/conf-stored.json" "$T/conf-good.json")" "True True" \
  "  drafted by the scope's name, stored on its marker: scope, target_scope and action_id as before names opened"
id=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["findings"][0]["action_id"])' "$T/conf-stored.json")
check "$(git -C "$P/secret-node" show "$c:evolve/2026-11-06.md" | grep -c "^Action $id waits")" 1 "  the day's text quotes the id as stored"
check "$(ls "$ASKS_FINDINGS" | grep -ic 'clientx\|secret\|confidential')" 0 "  completed confidential pass STILL writes nothing to \$ASKS_FINDINGS"

# ---- 9. templates/meeting.md & evolve meetings (committed notes only) --------------------------------------
echo "evolve meetings — templates/meeting.md, committed notes only, recordings refused"
check "$([ -f "$D/skills/aurora/templates/meeting.md" ] && echo present)" "present" "templates/meeting.md exists"
mkdir -p "$P/layer-repo/meetings"
cp "$D/skills/aurora/templates/meeting.md" "$P/layer-repo/meetings/untracked.md"
sed -i.bak 's/Read before: no/Read before: yes/' "$P/layer-repo/meetings/untracked.md"; rm -f "$P/layer-repo/meetings/untracked.md.bak"
m0=$("$E" meetings --scope atlas --json); rc_m0=$?
check "$rc_m0 $(echo "$m0" | j 'd["state"], d["meetings"], d["uncommitted_ignored"]')" "1 ('source_missing', 0, 1)" \
  "uncommitted meeting note is ignored (source_missing, never read before commit)"
rm -f "$P/layer-repo/meetings/untracked.md"
cat > "$P/layer-repo/meetings/2026-11-04-sync.md" <<'MD'
# Meeting — 2026-11-04 — Architecture sync
Date: 2026-11-04
Read before: no

## Pre-brief
- **Outcome needed:** settle schema fields

## After-action
- **Settled:** 3-family status

## Commitments
- If coverage shows unread cells, then wire the source in evolve-scope.md — due: none · Confirmed: pending
- If shadow wall time exceeds 2400s, then split lenses into two sessions — due: 2026-11-15 · Confirmed: yes
MD
git -C "$P/layer-repo" add meetings/2026-11-04-sync.md; git -C "$P/layer-repo" commit -qm "commit meeting note"
m1=$("$E" meetings --scope atlas --json); rc_m1=$?
check "$rc_m1 $(echo "$m1" | j 'd["meetings"], d["prebriefs_read"], d["commitments"], d["undated_commitments"], d["unconfirmed_commitments"]')" \
  "1 (1, 0, 2, 1, 1)" "committed note parsed: 1 meeting, 0 pre-briefs read, 1 undated and 1 unconfirmed commitment (exit 1)"
sed -i.bak 's/Read before: no/Read before: yes/; s/due: none/due: 2026-11-10/' "$P/layer-repo/meetings/2026-11-04-sync.md"
rm -f "$P/layer-repo/meetings/2026-11-04-sync.md.bak"
git -C "$P/layer-repo" commit -qam "read pre-brief and date commitment"
"$E" meetings --scope atlas --json > "$T/m2.json"; check "$?" 0 "pre-brief read and all commitments dated -> exit 0"
printf 'audio\n' > "$P/layer-repo/meetings/call.m4a"
"$E" meetings --scope atlas --json > "$T/m3.json"; rc_m3=$?
rm -f "$P/layer-repo/meetings/call.m4a"
check "$rc_m3 $(j 'd["recordings_refused"]' < "$T/m3.json")" "1 1" "a recording file (.m4a) in meetings/ is refused without opening"

# ---- 10. Hidden-future replay & canary leak detection ------------------------------------------------------
echo "evolve replay — future masking, E recall + negative lead_days, N/J separation, canary leak detection"
cat > "$T/replay-asks.jsonl" <<'JL'
{"id": "a0", "date": "2026-10-25", "ts": "2026-10-25T10:00:00Z", "week": "2026-W43", "project": "regatta-repo", "session": "s0", "sieve": "ask", "target": "system", "detect": "E", "theme": "cut-cadence"}
{"id": "a1", "date": "2026-11-11", "ts": "2026-11-11T10:00:00Z", "week": "2026-W46", "project": "regatta-repo", "session": "s1", "sieve": "ask", "target": "system", "detect": "E", "theme": "cut-cadence"}
{"id": "a2", "date": "2026-11-14", "ts": "2026-11-14T10:00:00Z", "week": "2026-W46", "project": "regatta-repo", "session": "s2", "sieve": "ask", "target": "system", "detect": "E", "theme": "unseen-gap"}
{"id": "a3", "date": "2026-11-15", "ts": "2026-11-15T10:00:00Z", "week": "2026-W46", "project": "regatta-repo", "session": "s3", "sieve": "ask", "target": "system", "detect": "N", "theme": "backlog-item"}
{"id": "a4", "date": "2026-11-16", "ts": "2026-11-16T10:00:00Z", "week": "2026-W46", "project": "regatta-repo", "session": "s4", "sieve": "ask", "target": "system", "detect": "J", "theme": "taste-call"}
JL
rep=$("$E" replay --cutoff 2026-11-06 --asks "$T/replay-asks.jsonl" --findings "$T/reg-good.json" --window 28 --json); rc_r=$?
check "$rc_r $(echo "$rep" | j 'd["canary_leak"], d["past_asks_visible"], d["future_e_asks"], d["anticipated_e"], d["recall_e"], d["backlog_n"], d["excluded_j"], d["median_lead_days"]')" \
  "0 (False, 1, 2, 1, 0.5, 1, 1, -5)" \
  "replay at 2026-11-06: 1/2 E anticipated (recall 0.5, lead -5d), 1 N backlog, 1 J excluded, canary_leak=False"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["findings"][0]["evidence_refs"][0]["time"]="2026-11-12T00:00:00Z"; json.dump(d,open(sys.argv[2],"w"))' "$T/reg-good.json" "$T/reg-leak.json"
"$E" replay --cutoff 2026-11-06 --asks "$T/replay-asks.jsonl" --findings "$T/reg-leak.json" --json > "$T/rep-leak.json"; rc_lk=$?
check "$rc_lk $(j 'd["canary_leak"]' < "$T/rep-leak.json")" "1 True" "post-cutoff evidence timestamp in a finding is caught as canary_leak (exit 1)"

# ---- 11. Shadow runs on regatta (code), atlas (knowledge/vault) and film (non-code) ------------------------
echo "evolve shadow — regatta, atlas and film non-destructive shadow passes"
printf '{"not_applicable": ["commercial"]}\n' > "$(cfg_own aurora/scopes/atlas.json)"
for sc in regatta atlas film; do
  GATE_EVOLVE_CRITIC_PROVIDER=off "$E" shadow --scope "$sc" --day 2026-11-06 --out "$T/sh-$sc" --json > "$T/sh-$sc.json"; rc_s=$?
  "$E" validate findings "$T/sh-$sc/evolve/2026-11-06.findings.json" --scope "$sc" --quiet; rc_v=$?
  check "$rc_s $rc_v $(j 'd["split_needed"], d["findings_count"] == d["findings_with_check"] and d["findings_count"] <= 5' < "$T/sh-$sc.json")" \
    "0 0 (False, True)" "shadow pass on $sc: valid findings (<= 5, every one with a runnable check), split_needed=False"
done
printf '{"findings_max": 1}\n' > "$P/regatta-repo/.claude/evolve-scope.json"
GATE_EVOLVE_CRITIC_PROVIDER=off "$E" shadow --scope regatta --day 2026-11-06 --out "$T/sh-cap1" --json > "$T/sh-cap1.json"; rc_s=$?
rm -f "$P/regatta-repo/.claude/evolve-scope.json"
check "$rc_s $(j 'd["findings_count"]' < "$T/sh-cap1.json") $(j 'd["findings_count"] > 1' < "$T/sh-regatta.json")" "0 1 True" \
  "  the shadow synthesiser stops at the scope's cap (findings_max 1; more than one at the default)"

# ---- 12. The landing review's fixes (S5's finish, 2026-11-07) ----------------------------------------------
echo "landing review — own session from the environment, --if-drafted, guarded critic, global runs, confidential receipt"
CLAUDE_CODE_SESSION_ID=pass-s5-env "$E" open film --day 2026-11-20 --json > /dev/null
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("pass_session"))' "$EVOLVE_STATE/manifests/film.opening.json")" \
  "pass-s5-env" "open takes the pass's own session from CLAUDE_CODE_SESSION_ID, so its transcript never wakes next week"
out=$("$E" record film --day 2026-12-04 --if-drafted 2>&1); rc=$?
check "$rc $(printf '%s' "$out" | grep -c 'nothing drafted')" "0 1" "record --if-drafted with nothing drafted: exit 0, one line (weekly-run's fallback)"

cp "$REGATTA_CONFIG/regatta/guarded" "$T/guarded.keep"
printf 'regatta-repo\n' > "$(cfg_own regatta/guarded)"
rm -f "$T/critic-guarded.json"
CLAUDE_BIN="$T/claude-stub.py" STUB_LOG="$T/critic-guarded.json" "$E" critic "$T/reg-good.json" --scope regatta --json > "$T/crit-g.json"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["meta"]["gate"])' "$T/crit-g.json" 2>/dev/null) $([ -f "$T/critic-guarded.json" ] && echo sent || echo unsent)" \
  "skipped unsent" "a guarded scope's findings never reach the critic's model without the owner's quote (gate.vet, every vendor)"
CLAUDE_BIN="$T/claude-stub.py" "$E" critic "$T/reg-good.json" --scope regatta --require-model > /dev/null 2>&1
check "$?" 2 "  with --require-model the guarded scope is refused"
rm -f "$T/critic-guarded2.json"
CLAUDE_BIN="$T/claude-stub.py" STUB_LOG="$T/critic-guarded2.json" "$E" critic "$T/reg-good.json" --json > /dev/null
check "$([ -f "$T/critic-guarded2.json" ] && echo sent || echo unsent)" unsent "  with no --scope the file's own scope is judged, and its guarded source is not sent"
CLAUDE_BIN="$T/claude-stub.py" "$E" critic "$T/reg-good.json" --scope film --json > /dev/null 2>&1
check "$?" 2 "  a --scope other than the file's own is refused"
cp "$T/guarded.keep" "$(cfg_own regatta/guarded)"
GATE_LOG="$T/gate-critic.jsonl" CLAUDE_BIN="$T/claude-stub.py" "$E" critic "$T/reg-good.json" --scope regatta --json > /dev/null
check "$(grep -c '"site": "evolve.critic"' "$T/gate-critic.jsonl" 2>/dev/null)" 1 "  each critic call writes one gate.jsonl row, so the meters see its spend"

# a confidential scope's profile is the config dir's alone, in every run (the round-2 leak: a global run that
# skipped the anchor's copy left its {log} file unfenced and named it). Declared there, the file is fenced, never named;
# a torn copy in the anchor is never read, by the scope's own run either.
cp "$REGATTA_CONFIG/aurora/scopes/clientx.json" "$T/clientx-prof.keep"
cat > "$(cfg_own aurora/scopes/clientx.json)" <<'J'
{"outcome_classes": {"secret_milestone": {"observation_days": 14}},
 "sources": [{"id": "secret-ledger", "lens": "product", "kind": "path", "at": "{log}/ACMECORP-ledger.jsonl", "fresh_days": 14, "reader": "pass"}]}
J
printf '{"time": "%s"}\n' "$(now)" > "$L/ACMECORP-ledger.jsonl"
"$E" coverage --no-record > "$T/glob-cov.txt" 2>&1
check "$(grep -c ACMECORP "$T/glob-cov.txt")" 0 "a global coverage run fences, never names, a file a confidential scope's profile declares"
printf '{"sources": "not a list"}\n' > "$P/secret-node/.claude/evolve-scope.json"
"$E" coverage --scope clientx --no-record > "$T/own-cov.txt" 2>&1
check "$(grep -c 'cannot be read' "$T/own-cov.txt")" 0 "  a torn profile in the confidential anchor is never read, by its own run either"
rm -f "$P/secret-node/.claude/evolve-scope.json" "$L/ACMECORP-ledger.jsonl"
cp "$T/clientx-prof.keep" "$(cfg_own aurora/scopes/clientx.json)"

cat > "$T/vcommit-noop.sh" <<'SH'
#!/usr/bin/env bash
exit 0
SH
chmod +x "$T/vcommit-noop.sh"
python3 "$T/mk_finding.py" "$D/lib" "$MARK" secret_milestone 2026-11-13 2026-W46 "$P/secret-node/evolve/2026-11-13.findings.json"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["findings"][0]["privacy_class"]="confidential"; json.dump(d, open(sys.argv[1],"w"))' "$P/secret-node/evolve/2026-11-13.findings.json"
printf '# Evolve — confidential — 2026-11-13\n' > "$P/secret-node/evolve/2026-11-13.md"
printf '# Dream — 2026-11-13\nA note.\n' > "$P/secret-node/dreams/2026-11-13.md"
printf '# Upstream — 2026-11-13\n\nU1. Validate schemas before export — rules/engineering.md\n' > "$P/secret-node/dreams/2026-11-13-upstream.md"
out=$(SCOPE_PASS_COMMIT="$T/vcommit-noop.sh" CLAUDE_BIN="$T/claude-stub.py" "$E" record clientx --day 2026-11-13 2>&1); rc=$?
printf '%s\n' "$out" > "$T/conf-noop.out"
check "$rc $(printf '%s' "$out" | grep -c 'does not verify')" "1 1" "a confidential scope whose export receipt does not verify is never recorded complete"
check "$([ -f "$EVOLVE_STATE/receipts/$(printf '%s' "$MARK" | tr ':' '-')/2026-11-13-receipt.json" ] && echo written || echo none)" none \
  "  and no receipt is written for it"

check "$(python3 "$D/tests/host_word_records.py" "$D/bin" "$D/../regatta/hooks" "$T" 2>&1 | tail -1)" "ok" \
  "a host named after a confidential scope: a stand-in on an open anchor's records branch, itself in the scope's own (scope-host-names)"

echo; [ "$fails" -eq 0 ] && echo "evolve-pass: all ok" || { echo "evolve-pass: $fails failed"; exit 1; }
