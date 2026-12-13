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
check() { if [ "$1" = "$2" ]; then echo "  ok   $3"; else echo "  FAIL $3: expected [$2] got [$1]"; fails=$((fails+1)); fi; }
has() { if grep -qF -- "$2" "$1"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; fails=$((fails+1)); fi; }
rm_own() { local p; for p; do case "$p" in */..|*/../*|*//*) ;; "${T:?}"/?*) rm -rf -- "$p"; continue ;; esac; echo "rm_own: refused $p, outside $T" >&2; return 1; done; }
sedi() { local f="${!#}"; sed -i.bak "$@" && rm -f "$f.bak"; }
dateat() { date -r "$1" "$2" 2>/dev/null || date -d "@$1" "$2"; }
