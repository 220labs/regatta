#!/usr/bin/env bash
# The architect pair, and sextant's sounder on the same body: one method and output spec, four heads — three at `high` since 2026-10-04, `principal-architect` at `xhigh` since 2026-10-26 — (xhigh-design-test D1) (the owner, 2026-10-04: "I want
# to make sure architect and sr-architect are mostly the same, and any differences are
# intentional"). Everything from the `<!-- shared:` marker down must be byte-identical in all four (the pair, principal-architect and sextant's sounder);
# what differs sits above it, each difference with its reason. The same idea as the reviewer pair
# below (from bin/test_review_gate.sh until B5). And the D-item shape the shared body teaches is the one bin/keel
# reads and lints clean. The principal heads (docs/principal-tier-2026-10-26.md S2):
# principal-architect is a fourth head on the architects' body, principal-worker a second on sr-worker's, both at
# xhigh (D1-A), each with the Receipt its hand-back owes. No network, no model.
#   bash modules/wharf/tests/test_agents.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/.." && pwd)"   # the module (B6)
A="$B/agents"
# keel is a peer (its own module, or an overlay's legacy bin/): found through the core, its cases skipped without it.
KEEL=$(python3 "$B/../regatta/bin/regatta" which keel 2>/dev/null) || KEEL=""   # none: a line on stdout, exit 1
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fails=0

echo "agents: the architect pair has one body"
shared() { awk '/^<!-- shared:/{f=1} f' "$1"; }
check "$(grep -c '^<!-- shared:' "$A/architect.md") $(grep -c '^<!-- shared:' "$A/sr-architect.md")" "1 1" "one shared marker in each"
check "$(shared "$A/architect.md" | wc -l | tr -d ' ')" "$(shared "$A/sr-architect.md" | wc -l | tr -d ' ')" "the shared parts are the same length"
if shared "$A/architect.md" | diff -q - <(shared "$A/sr-architect.md") > /dev/null; then echo "  ok   the shared parts are identical"
else echo "  FAIL the shared parts differ — edit one, copy its shared part to the other:"; shared "$A/architect.md" | diff - <(shared "$A/sr-architect.md") | head -20; fails=$((fails+1)); fi
check "$(shared "$A/architect.md" | wc -l | tr -d ' ' | awk '{print ($1 > 40)}')" "1" "the shared part is the body, not a stub"
check "$(grep -c '^effort: high$' "$A/architect.md")" "1" "architect runs at high"
check "$(grep -c '^effort: high$' "$A/sr-architect.md")" "1" "sr-architect runs at high too (xhigh only as an escalation, docs/record/xhigh-design-test-2026-10-04.md D1)"
for f in architect sr-architect; do
  check "$(sed -n 's/^effort: //p' "$A/$f.md") $(grep -o '^- \*\*Effort `[a-z]*`' "$A/$f.md" | grep -o '`[a-z]*`' | tr -d '`')" "high high" "$f's body says the effort its frontmatter sets"
done
check "$(grep -h '^model:' "$A/architect.md" "$A/sr-architect.md" | sort -u)" "model: fable" "both on Fable"
check "$(grep -h '^tools:' "$A/architect.md" "$A/sr-architect.md" | sort -u | wc -l | tr -d ' ')" "1" "the same tools"
check "$(grep -c 'sr-architect' "$A/architect.md" | awk '{print ($1 > 0)}') $(grep -c '\[architect\](architect.md)' "$A/sr-architect.md")" "1 1" "each names the other where it says what differs"

echo "agents: principal-architect is a fourth head on the architects' body (principal tier S2)"
P="$A/principal-architect.md"
check "$(grep -c '^<!-- shared:' "$P")" "1" "one shared marker"
if shared "$A/architect.md" | diff -q - <(shared "$P") > /dev/null; then echo "  ok   its shared part is the architects'"
else echo "  FAIL principal-architect's shared part differs — copy architect.md's shared part to it:"; shared "$A/architect.md" | diff - <(shared "$P") | head -20; fails=$((fails+1)); fi
check "$(grep -c '^name: principal-architect$' "$P") $(sed -n 's/^model: //p' "$P") $(sed -n 's/^effort: //p' "$P")" "1 fable xhigh" "named principal-architect, on Fable at xhigh (D1-A)"
check "$(sed -n 's/^effort: //p' "$P") $(grep -o '^- \*\*Effort `[a-z]*`' "$P" | grep -o '`[a-z]*`' | tr -d '`')" "xhigh xhigh" "  …and its head says the effort its frontmatter sets"
check "$(grep -h '^tools:' "$A/architect.md" "$P" | sort -u | wc -l | tr -d ' ')" "1" "  …with the architects' tools"
phead=$(awk '/^<!-- shared:/{exit} {print}' "$P" | tr '\n' ' ' | tr -s ' ')
check "$(echo "$phead" | grep -c '`max` only after a named miss.*Receipt row names that miss')" "1" "  …max only after a named miss, which its Receipt row names"
check "$(echo "$phead" | grep -c 'At most 10 model invocations per doc" does not bind you')" "1" "  …no probe cap"
check "$(echo "$phead" | grep -c 'The Receipt is mandatory.*`## Receipt — who ran, at what, for how much`.*\*\*requested / observed\*\*.*`unknown`; never taken from the arm.s own word')" "1" "  …the Receipt line: requested / observed / unknown, read from ground truth"
check "$(echo "$phead" | grep -c '`complete`, `incomplete` (an arm failed, refused or hit a limit) or `complete with limitation`')" "1" "  …and its completion state"
check "$(echo "$phead" | grep -c "stays \`sounder\`'s, run at \`effort: xhigh\` beside the council")" "1" "  …a venture stays sounder's"
check "$(grep -c 'principal' <(sed -n 's/^description: //p' "$P") | awk '{print ($1 > 0)}') $(awk '/^<!-- shared:/{exit} {print}' "$P" | grep -c '/Users/')" "1 0" "  …its description says principal, its head names no absolute home path"
check "$(grep -c "agents/principal-architect.md" <(shared "$A/architect.md"))" "1" "the shared marker names the fourth file"

check "$(shared "$A/architect.md" | grep -c 'the step rule')" "1" "the shared architect body names the blueprint unit a step"
check "$(grep -c 'one-step ship' "$B/skills/todo/SKILL.md")" "1" "todo describes the seed as a one-step ship"

# A probe without these runs every user hook against the real repos (sync, the vault commit and
# push, the transcript archive) in auto mode, with Bash and the claude.ai connectors (Gmail send,
# Drive share). Probed 2026-10-04 on 2.1.289 (lessons/claude-code.md): this shape authenticates
# on the Max login with an empty tool list, no MCP server, no hook record, mode default.
check "$(shared "$A/architect.md" | grep -c "^claude -p --restricted --strict-mcp-config --settings '{\"disableAllHooks\":true}' --tools \"\" --model sonnet")" "1" "the probe shape: restricted, no MCP, every hook off, no tools"
check "$(shared "$A/architect.md" | tr '\n' ' ' | grep -c 'Forbidden: `--add-dir`, any bypass permission mode, `--dangerously-skip-permissions`')" "1" "…and names what a probe may never add"

# What an architect writes (the retrospective of 2026-10-26, docs/architect-outputs-2026-10-26.md:
# 110 docs, none with a figure file, every visual built by a later session). The doc and its own
# folder, what each subject owes there, and the skills read, never loaded — never "exactly one file" again.
S0="$B/../sextant/agents/sounder.md"
SK="$B/../sextant/skills/sounding/SKILL.md"
check "$(grep -l 'exactly one Markdown file\|The only file you write\|the one file to$' "$A/architect.md" "$A/sr-architect.md" "$A/principal-architect.md" "$S0" "$SK" 2>/dev/null | wc -l | tr -d ' ')" "0" "no architect is held to one file (principal-architect's and the sounder's heads and the /sounding brief too)"
check "$(shared "$A/architect.md" | grep -c '^\*\*What you write\.\*\* In a repo, the doc the parent names')" "1" "the body names the doc and its folder"
check "$(shared "$A/architect.md" | tr '\n' ' ' | tr -s ' ' | grep -c 'a clickable static prototype in `<stem>/prototype/`')" "1" "…a prototype for anything people look at"
check "$(shared "$A/architect.md" | tr '\n' ' ' | grep -c 'never a binary')" "1" "…text only in the repo"
body0=$(shared "$A/architect.md" | tr '\n' ' ' | tr -s ' ')
check "$(shared "$A/architect.md" | grep -c '^\*\*Skills\.\*\* Before writing, list the installed skills')" "1" "…and reads the skills that fit"
# A loaded skill pre-approves its allowed-tools (name's gh api, share's bulletin write), past the
# hard limits: the architects read a SKILL.md, never load one (the landing review, 2026-10-27).
check "$(grep -h '^tools:' "$A/architect.md" "$A/sr-architect.md" | grep -c 'Skill')" "0" "neither may call the Skill tool"
check "$(echo "$body0" | grep -c 'A set.s component docs are not in it: they sit beside the entry')" "1" "…component docs beside the entry, where keel list finds them"
check "$(echo "$body0" | grep -c '\*\*A claim one command could settle\*\*')" "1" "…a claim one command settles is run"
check "$(echo "$body0" | grep -c '\*\*Copy\*\* (voice, a page.s text, a name): the words in place')" "1" "…copy delivered in place"
check "$(echo "$body0" | grep -c 'No `git` that mutates.*no deploy or publish')" "1" "…no mutating git, no deploy or publish"
check "$(echo "$body0" | grep -c 'A script kept in the folder runs under the probes. rules')" "1" "…a kept script runs under the probes' rules"
check "$(echo "$body0" | grep -c 'never a private title, a session.s text or a live person.s data')" "1" "…kept output carries no private data"

# The Sounding (the proposer design's S1): every idea is sounded unless `firm:`, and every doc says
# what exists before it builds. keel lint --strict will refuse a doc without them (S2, not built yet).
echo "agents: the stance and the Landscape (Sounding S1)"
body=$(shared "$A/architect.md" | tr '\n' ' ' | tr -s ' ')
check "$(echo "$body" | grep -c '3a\. \*\*The stance — firm, or sounded\*\*.*A brief that starts `firm:` is taken as given')" "1" "3a: firm: fixes a brief, anything else is sounded"
check "$(echo "$body" | grep -c '`Verdict: validated | disproved | evolved | firm — <one sentence>` under `Status:`')" "1" "  …and a sounded doc carries a Verdict line"
check "$(echo "$body" | grep -c 'never used as the axis the options are scored on')" "1" "  …and its idea is a hypothesis, never the scoring axis"
check "$(echo "$body" | grep -c '4a\. \*\*The Landscape — what exists, before any build\*\*')" "1" "4a: the Landscape, before the first options table"
check "$(echo "$body" | grep -c 'At least three candidates linked (a web URL or an absolute path), or one line `Landscape: none, because …`')" "1" "  …three linked candidates, or none with a reason"
check "$(echo "$body" | grep -c 'sparks related "<the brief.s nouns>"')" "1" "  …and the ideas pool asked through sparks related"
check "$(shared "$A/architect.md" | grep -c '^\[Verdict: <validated | disproved | evolved | firm> — <one sentence>\]')" "1" "the skeleton has the Verdict line"
check "$(shared "$A/architect.md" | grep -A1 '^## Landscape — what exists ' | grep -c '^### Fundamental decisions')" "1" "  …and the Landscape heading before the D-items and the first component"

# The third head on the body (the proposer design's D1-B, D4-A): sextant's sounder, for an idea
# outside any repo. Its file sits in the sextant module; a checkout without it skips these cases.
S="$B/../sextant/agents/sounder.md"
echo "agents: the sounder is the third head on the same body"
if [ -f "$S" ]; then
  check "$(grep -c '^<!-- shared:' "$S")" "1" "one shared marker"
  # S4 replaced S1's stopgap link here with one link per module agent file in a config dir's
  # agents/: a sounder.md back in wharf would shadow sextant's file under the same name.
  [ ! -e "$A/sounder.md" ] && [ ! -L "$A/sounder.md" ]; check $? 0 "wharf's agents/ holds no sounder.md (sextant's is linked from its own module)"
  if shared "$A/architect.md" | diff -q - <(shared "$S") > /dev/null; then echo "  ok   its shared part is the architects'"
  else echo "  FAIL the sounder's shared part differs — copy architect.md's shared part to it:"; shared "$A/architect.md" | diff - <(shared "$S") | head -20; fails=$((fails+1)); fi
  check "$(grep -c '^name: sounder$' "$S") $(sed -n 's/^model: //p' "$S") $(sed -n 's/^effort: //p' "$S")" "1 fable high" "named sounder, on Fable at high"
  check "$(grep -h '^tools:' "$A/architect.md" "$S" | sort -u | wc -l | tr -d ' ')" "1" "  …with the architects' tools"
  head_=$(awk '/^<!-- shared:/{exit} {print}' "$S" | tr '\n' ' ' | tr -s ' ')
  check "$(echo "$head_" | grep -c 'Scope: an idea outside any repo\*\* — a venture, a film or content pitch, a marketing project')" "1" "its scope: an idea outside any repo"
  check "$(echo "$head_" | grep -c 'the gates its README names')" "1" "  …held to the gates the ventures README names"
  check "$(echo "$head_" | grep -ciE 'money flow|four gates|wallet')" "0" "  …and none of its own that assume a buyer"
  check "$(echo "$head_" | grep -c '## What keeps it going — who gives what.*## Smallest test — ')" "1" "  …with the two components every sounding has"
  check "$(echo "$head_" | grep -c "The Landscape's partner place leads")" "1" "  …and the partners first in its Landscape"
  check "$(echo "$head_" | grep -c 'it stays on its seeded `claude/\*` branch\|It stays on its seeded `claude/\*` branch')" "1" "  …and its doc on its own branch until answered"
  check "$(awk '/^<!-- shared:/{exit} {print}' "$S" | grep -c '/Users/')" "0" "its head names no absolute home path (the body's are the scrub's)"
else echo "  --   sextant's agents/sounder.md not in this checkout: its cases skipped"; fi

echo "agents: the reviewer pair has one body, two efforts"
# From bin/test_review_gate.sh, which went to regatta's wharf module with review-gate (B5); the
# agents stay here until B6 moves them, and their cases with them.
body() { awk 'f>=2{print} /^---$/{f++}' "$1"; }
check "$(body "$A/reviewer.md" | shasum)" "$(body "$A/reviewer-high.md" | shasum)" "reviewer-high has reviewer's body"
check "$(grep -c '^effort: high$' "$A/reviewer-high.md")" "1" "reviewer-high runs at high"
check "$(grep -c '^effort: xhigh$' "$A/reviewer.md")" "1" "reviewer runs at xhigh"
check "$(grep -c '^model: opus$' "$A/code-reviewer.md")" "1" "code-reviewer pinned to Opus"
check "$(ls "$A" | grep -c code-reviewer-high)" "0" "no code-reviewer-high: the level in args sets the effort"

echo "agents: the worker pair has one body, two efforts (principal tier S2)"
W="$A/principal-worker.md"
check "$(grep -c '^<!-- shared:' "$A/sr-worker.md") $(grep -c '^<!-- shared:' "$W")" "1 1" "one shared marker in each"
if shared "$A/sr-worker.md" | diff -q - <(shared "$W") > /dev/null; then echo "  ok   the shared parts are identical"
else echo "  FAIL the worker pair's shared parts differ — edit sr-worker.md, copy its shared part to principal-worker.md:"; shared "$A/sr-worker.md" | diff - <(shared "$W") | head -20; fails=$((fails+1)); fi
check "$(shared "$A/sr-worker.md" | grep -c '^\*\*Never\*\*, whatever the brief says') $(shared "$A/sr-worker.md" | grep -c '^\*\*Return\*\*, in this order')" "1 1" "the shared part holds the limits and the Return"
check "$(sed -n 's/^model: //p' "$A/sr-worker.md") $(sed -n 's/^effort: //p' "$A/sr-worker.md")" "opus high" "sr-worker runs on Opus at high"
check "$(grep -c '^name: principal-worker$' "$W") $(sed -n 's/^model: //p' "$W") $(sed -n 's/^effort: //p' "$W")" "1 opus xhigh" "principal-worker runs on Opus at xhigh (D1-A)"
check "$(grep -h '^disallowedTools:' "$A/sr-worker.md" "$W" | sort -u)" "disallowedTools: EnterWorktree, ExitWorktree" "  …with sr-worker's tool limits"
whead=$(awk '/^<!-- shared:/{exit} {print}' "$W" | tr '\n' ' ' | tr -s ' ')
check "$(echo "$whead" | grep -c 'Effort grants no authority.*the Never list below binds you word for word')" "1" "  …effort grants no authority"
check "$(echo "$whead" | grep -c '6\. A pre-mortem: .* 7\. A Receipt: the model and effort requested and observed .*else `unknown`, never assumed')" "1" "  …a pre-mortem and a Receipt in the hand-back"
check "$(grep -c '\[principal-worker\](principal-worker.md)' "$A/sr-worker.md") $(grep -c '\[sr-worker\](sr-worker.md)' "$W")" "1 1" "  …each names the other"
check "$(awk '/^<!-- shared:/{exit} {print}' "$W" | grep -c '/Users/')" "0" "  …its head names no absolute home path"

if [ -n "$KEEL" ]; then
echo "agents: the D-item shape they teach is the one memo reads"
{ echo "# Example"; echo; echo 'Written by `architect` (Fable 5.1, `high`) on 2026-10-04 for "a test".'; echo; echo "## Decisions"; echo
  shared "$A/architect.md" | awk '/^ *```$/{n++; next} n%2==1' | sed -n '/D3 —/,$p' | sed 's/^    //'
  echo "---"; echo; echo "## Open feedback"; } > "$T/shape.md"
check "$(python3 "$KEEL" parse "$T/shape.md" | python3 -c 'import json,sys; i=json.load(sys.stdin)["items"]; print(len(i), i[0]["id"], [o[0] for o in i[0]["options"]], i[0]["recommended"], repr(i[0]["answer"]), i[0]["shape"])')" \
  "1 D3 ['A', 'B', 'C'] B '' new" "the example parses: three options, Recommended B, an empty answer"
# …but for its placeholder `Reversible: yes|no`, which keel lint warns on until the architect picks (the Keel, 2026-10-15)
check "$(python3 "$KEEL" lint "$T/shape.md")" "$T/shape.md: warning: D3 (line 7): no \`Reversible: yes|no\` line — no default can ever take it (yolo, the stand sweep); mark it above \`➤ Recommended:\`" "…and lints clean (bullets, no pre-fill) but for the placeholder Reversible mark"
check "$(grep -c '^| [ABC] |' "$T/shape.md") $(grep -c '^| | Gets | Costs or risks | Outcome when |$' "$T/shape.md")" "3 1" \
  "…with its trade-offs table, a row per option and the outcome column, which keel lint asks for (d-tradeoffs)"
check "$(python3 "$KEEL" parse "$T/shape.md" | python3 -c 'import json,sys; print(json.load(sys.stdin)["items"][0]["reversible"])')" "None" \
  "…and its Reversible: mark is the placeholder, unmarked until the architect picks (E12)"
else echo "  --   keel not installed: the D-item shape cases skipped"; fi
check "$(shared "$A/architect.md" | tr '\n' ' ' | grep -c '`no` for anything physical, money, a new *dependency or a deletion')" "1" "…and says what is never reversible"
check "$(shared "$A/architect.md" | tr '\n' ' ' | tr -s ' ' | grep -c '\*\*Pick one, or pick any\.\*\* .*`Pick: any` on a line of its own above `Reversible:`')" "1" "…and teaches the Pick: any mark above Reversible:"
check "$(shared "$A/architect.md" | tr '\n' ' ' | tr -s ' ' | grep -c 'joined by a plus (`A + C`), or `none`; never the word "all"')" "1" "…and spells a recommended set with a plus or none, never all"

echo "every agent's frontmatter parses as YAML"
# A plain `description:` holding a colon and a space ("`Tier:` line") is a mapping YAML refuses: the principal
# heads landed so (principal tier S2), and every Mac's `bootstrap.sh --check` in the overlay failed on them,
# which stopped every overlay landing (2026-10-27). Quote such a value; PyYAML is on CI's runners and the Macs.
cat > "$T/fm.py" <<'PY'
import pathlib, sys
try:
    import yaml
except ImportError:
    print("no-yaml"); sys.exit(0)
bad = []
for f in sorted(pathlib.Path(sys.argv[1]).glob("*.md")):
    t = f.read_text(encoding="utf-8")
    if not t.startswith("---\n"):
        continue
    try:
        d = yaml.safe_load(t.split("---\n")[1])
        if not isinstance(d, dict) or not isinstance(d.get("description"), str):
            bad.append(f.name + ": no description")
    except yaml.YAMLError as e:
        bad.append(f.name + ": " + str(e).splitlines()[0])
print("; ".join(bad) or "ok")
PY
fm=$(python3 "$T/fm.py" "$A")
if [ "$fm" = no-yaml ]; then echo "  --   PyYAML not installed: the frontmatter parse skipped"
else check "$fm" "ok" "each agents/*.md's frontmatter parses, with a description"; fi

echo
if [ "$fails" = 0 ]; then echo "all green"; else echo "$fails failing"; exit 1; fi
