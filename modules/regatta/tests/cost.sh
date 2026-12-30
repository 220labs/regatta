#!/usr/bin/env bash
# Tests for bin/cost and hooks/common.py's cost_text, bare_costs and real_money_effective — a scratch ratio file with made-up
# numbers, no network. The overlay's test_cost.sh until coding-scope S5 (2026-12-24).
#   bash modules/regatta/tests/cost.sh
set -u
. "$(dirname "${BASH_SOURCE[0]}")/lib/suite.sh"
M="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="$(cd "$M/../.." && pwd)"
B="$M/bin"
T=$(mktemp -d) && [ -n "$T" ] || exit 2
trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
for v in $(env | sed -n 's/^\(REGATTA[A-Za-z0-9_]*\)=.*/\1/p; s/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
# a config dir of this suite's own: the core is this checkout's, the owner and the guarded sources are made up
export HOME="$T/h" REGATTA_CONFIG="$T/config"; mkdir -p "$HOME" "$(cfg_own)/regatta"
printf '%s\n' "$ROOT" > "$(cfg_own)/home"; echo Sam > "$(cfg_own)/regatta/owner"
printf '%s\n' letters _vault resume > "$(cfg_own)/regatta/guarded"
fails=0

export COST_RATIO="$T/cost-ratio.json"
echo "format"
check "$("$B/cost" 1.33)" '$1.33 (effective unknown: no ratio)' "no ratio file: no made-up effective number"
cat > "$COST_RATIO" <<'EOF'
{"providers": {"anthropic": {"ratio": 0.02, "week_ending": "2026-01-04", "plan": "Max 20x", "plan_usd_week": 46.0, "list_usd_week": 2000}}}
EOF
check "$("$B/cost" 1.33)" '$1.33 ($0.027 effective)' "list first, effective in brackets"
check "$("$B/cost" 2500)" '$2,500 ($50 effective)' "whole dollars from \$10"
check "$("$B/cost" 0.0005)" '$0.00050 ($0.000010 effective)' "two significant digits below 10 cents"
check "$("$B/cost" 0.003 --provider typesafe 2>/dev/null)" '$0.0030 ($0.0030 effective)' "a provider not in the file is pay-per-use"
check "$("$B/cost" 0.003 --provider typesafe 2>&1 >/dev/null | grep -c 'pay-per-use')" "1" "…and says so, so a misspelt provider is seen"
check "$("$B/cost" 1 --provider Claude)" '$1.00 ($0.020 effective)' "provider names: any case, claude = anthropic"
check "$("$B/cost" 1 2 | wc -l | tr -d ' ')" "2" "one line per amount"
check "$("$B/cost" '$1,250')" '$1,250 ($25 effective)' "a quoted \$ and thousands commas are fine"
"$B/cost" .33 > /dev/null 2>&1; check "$?" "2" "\`cost \$1.33\` arrives as .33: refused, not priced"
check "$(python3 -c "import sys; sys.path.insert(0, '$B/../hooks'); import common as c; print(c.usd(-0.5), c.usd(9.996), c.usd(0.0999))")" '-$0.50 $10 $0.10' "usd: a sign, and the bucket after rounding"
check "$("$B/cost" ratio)" 'Anthropic list × 0.0200, week ending 2026-01-04 (Max 20x $46.00 a week over $2,000 of list spend); other providers: pay-per-use, × 1' "ratio says its week and method"
for bad in '{"providers":{"anthropic":"x"}}' '{"providers":{"anthropic":{"ratio":"abc"}}}' '[]' 'null' '{"providers":[]}'; do
  echo "$bad" > "$T/bad.json"
  check "$(COST_RATIO="$T/bad.json" "$B/cost" 1 2>&1)" '$1.00 (effective unknown: no ratio)' "a ratio file shaped $bad reads as none"
done

echo "lint"
cat > "$T/doc.md" <<'EOF'
A run costs $1.33.
A run costs $1.33 ($0.027 effective).

| Model | List | Effective |
| --- | --- | --- |
| Opus | $4 | $0.08 |

| Model | $ |
| --- | --- |
| Opus | $4 |

```
echo $1
```
A domain is $12 a year (list-only).
Run `echo $1` in the shell.

> | Model | List | Effective |
> | --- | --- | --- |
> | Opus | $4 | $0.08 |
Opus $5 ($0.10 effective), Sonnet $3 a run.
This effective approach costs $5.
A wrapped line: the review cost $1.33 ($0.027
effective) at the time.
| Model | `Effective` |
| --- | --- |
| Opus | $4 ($0.08) |
EOF
"$B/cost" lint "$T/doc.md" > "$T/lint.out"; rc=$?
check "$rc" "1" "a bare amount fails the lint"
check "$(cut -d: -f2 "$T/lint.out" | tr '\n' ' ')" "1 10 21 22 " "bare: a plain line, a table without an effective column, one bare amount beside a paired one, the English word; passing: inline code, a quoted table, a wrapped pair, a code-span header"
printf 'Costs $1.33 ($0.02 effective).\n' > "$T/ok.md"
"$B/cost" lint "$T/ok.md" > /dev/null; check "$?" "0" "a clean doc passes"

echo "lint: effective applies to Claude prices, not real money (the owner, 2026-10-18)"
# one case per file, so each verdict is its own exit code and output
lintcase() {  # $1 line, $2 expected exit, $3 label, $4 expected output fragment (optional)
  printf '%s\n' "$1" > "$T/case.md"
  out=$("$B/cost" lint "$T/case.md"); rc=$?
  check "$rc" "$2" "$3"
  if [ -n "${4:-}" ]; then check "$(printf '%s' "$out" | grep -c -F -- "$4")" "1" "…and says: $4"; fi
}
lintcase 'The run was $0.' 0 'a $0 amount needs no effective figure'
lintcase 'The run was $0.00 on the plan.' 0 'a $0.00 amount needs no effective figure'
lintcase 'The run was $0.05.' 1 'a small non-zero amount still does'
lintcase 'The run was $0.0001.' 1 'a tiny non-zero amount still does'
lintcase 'A build step costs $10 ($0.19 effective).' 0 'a model cost with its effective figure passes'
lintcase 'Spacesheep is $44 a month (list-only).' 0 'a real-money line, plain and list-only, passes'
lintcase 'Spacesheep is $44 ($0.84 effective) a month.' 1 'an effective figure on a monthly bill warns' 'effective figure on real money — write it plain with `list-only` (the owner'\''s rule, 2026-10-18)'
lintcase 'Spacesheep is $44 ($0.84 effective) a month.' 1 '…with its line number in the output' "case.md:1:"
lintcase 'The invoice is $44 ($0.84 effective) list-only.' 1 'an effective figure beside list-only warns'
for w in 'a month' '/mo' '/month' 'per month' 'monthly' 'a year' '/yr' 'per year' 'yearly' 'annually' 'a user a month'; do
  lintcase "A thing costs \$12 (\$0.23 effective) $w." 1 "a cadence right after the figure [$w] warns"
done
for w in 'rent' 'subscription' 'domain'; do
  lintcase "The $w is \$12 (\$0.23 effective)." 1 "[$w] just before the amount warns"
done
# the marker must touch the figure: these real doc lines carry a Claude figure and, elsewhere on the
# line, real money written plain — the convention, not a slip (review 2026-10-18: 6 false of 7)
lintcase 'Wharf on the laptop is at no rent; a build step averages $10 ($0.19 effective) and D1-B $44 a month (list-only).' 0 'docs/linux-vm-hosts L142: a plain bill beside a Claude figure passes'
lintcase 'Five build steps: $90 ($1.73 effective), plus rent per D1.' 0 'docs/linux-vm-hosts L158: rent after the figure, not on it, passes'
lintcase 'The week ran $2,597 ($46 effective) a week of list, on a plan of $200 a month (list-only, real money).' 0 'docs/work-account L35: a weekly Claude figure beside the plan price passes'
lintcase 'Sonnet $3 / $15 per Mtok (list-only); the run cost $1.20 ($0.02 effective).' 0 'vendor token prices list-only beside a run cost pass'
lintcase 'It writes the domain `settings` row; each call is $0.40 ($0.01 effective).' 0 'docs/orchestration-orca L55: a sqlite domain far from the figure passes'
lintcase 'The Pro account is $4.50 ($4.50 effective) a month.' 1 'docs/memo-on-spacesheep L51, the one true hit, still warns'
lintcase 'The current parent differs: $10 ($0.19 effective).' 0 'rent inside a word (current, parent) is not rent'
lintcase 'Run `echo $1 ($0.2 effective) a month` in the shell.' 0 'real money inside inline code is not read'
printf '```\n$44 ($0.84 effective) a month\n```\n' > "$T/case.md"
"$B/cost" lint "$T/case.md" > /dev/null; check "$?" "0" 'real money inside fenced code is not read'
python3 - "$B" <<'PY'
import sys; sys.path.insert(0, sys.argv[1] + "/../hooks")
import common as c
# the zero rule is the regex's: bare_costs, the shared lint (keel's hand-over uses it), agrees
assert c.bare_costs("$0 and $0.00.") == [], "zero"
assert c.bare_costs("$0.50") != [] and c.bare_costs("$100") != [] and c.bare_costs("$0.10") != [], "non-zero"
PY
check "$?" "0" "bare_costs: zero amounts pass, \$0.50 \$100 \$0.10 do not"

echo "memo"
python3 - "$B/../../keel/bin" "$T/doc.md" > "$T/memo.out" <<'PY'   # keel's module, beside the core's
import sys, importlib.machinery, importlib.util
from pathlib import Path
loader = importlib.machinery.SourceFileLoader("memo", sys.argv[1] + "/keel")
spec = importlib.util.spec_from_loader("memo", loader); m = importlib.util.module_from_spec(spec); loader.exec_module(m)
p = Path(sys.argv[2]); m.handover_lint(p.read_text(), p)
PY
check "$(grep -c 'without its effective cost' "$T/memo.out")" "4" "the hand-over lint names each bare line"
python3 "$B/../../keel/bin/keel" lint "$T/doc.md" > "$T/memolint.out" 2>&1
check "$(grep -c 'without its effective cost' "$T/memolint.out")" "4" "…and so does \`memo lint\`"
printf 'Spacesheep is $44 ($0.84 effective) a month.\n' > "$T/real.md"
python3 "$B/../../keel/bin/keel" lint "$T/real.md" > "$T/reallint.out" 2>&1
check "$(grep -c 'effective figure on real money' "$T/reallint.out")" "1" "\`memo lint\` names an effective figure on real money too"

if [ "$fails" = 0 ]; then echo "all green"; else echo "$fails failing"; exit 1; fi
