# Shared suite helpers: check, has, rm_own, sedi, dateat (code-quality S6).
# Sourced by module suites, never run; bash 3.2 safe. The bodies are byte-for-byte
# the majority copies, because a suite's output is its contract: a helper that prints
# differently stays local with a line saying why (defined after sourcing this file).
#   _SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"
#   [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2
#   . "$_SL"
# (Core suites under modules/regatta/tests/ source `$(dirname "${BASH_SOURCE[0]}")/lib/suite.sh`;
# wharf and wharf-runs use `../lib/core_path.py`.)
# The caller keeps `fails=0` and its own summary; nothing here exits or changes the environment on source.
[ -n "${_REGATTA_SUITE_LIB:-}" ] && return 0
_REGATTA_SUITE_LIB=1
# A call with other than three arguments, or no description, is a case whose arguments broke (bash 3.2
# brace-expanding a `{a, b}` inside "$(…)": a two-word expansion shifts every argument, a longer one
# leaves them empty) and would print a bare `ok`: it fails instead, and so does a `has` with an empty
# needle, which grep (or a `case` pattern) matches in any text (issue [keel-check-empty-ok]).
# `broke [--first] NAME ARGS…` is that rule, for these two and for every suite's own check, has, hasnt or
# lacks, whose body starts with it and counts the failure its own way (the core's check lints it,
# suite_helpers.py):
#   has() { broke has "$@" && { fails=$((fails+1)); return; }; …the suite's own body…; }
# It prints a FAIL line naming the rule that broke and is true when the call broke. Every NAME but check
# wants a needle. --first: the description comes first (label, got, want), as in a few suites; it goes
# before NAME, so no case's data is ever read as it.
broke() { local d=3 k=2 n why=; if [ "$1" = --first ]; then d=1 k=3; shift; fi; n="$1"; shift
  if [ $# -ne 3 ]; then why="got $# arguments, wants 3"
  elif [ -z "${!d}" ]; then why="no description"
  elif [ "$n" != check ] && [ -z "${!k}" ]; then why="an empty needle, which any text holds"
  else return 1; fi
  echo "  FAIL ($n: $why): $*"; return 0; }
check() { broke check "$@" && { fails=$((fails+1)); return; }; if [ "$1" = "$2" ]; then echo "  ok   $3"; else echo "  FAIL $3: expected [$2] got [$1]"; fails=$((fails+1)); fi; }
has() { broke has "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; fails=$((fails+1)); fi; }
rm_own() { local p; for p; do case "$p" in */..|*/../*|*//*) ;; "${T:?}"/?*) rm -rf -- "$p"; continue ;; esac; echo "rm_own: refused $p, outside $T" >&2; return 1; done; }
sedi() { local f="${!#}"; sed -i.bak "$@" && rm -f "$f.bak"; }
dateat() { date -r "$1" "$2" 2>/dev/null || date -d "@$1" "$2"; }
