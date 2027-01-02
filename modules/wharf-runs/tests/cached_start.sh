# Sourced by config_fixture.sh, and by a suite that has no use for that file: every Python tool of this checkout a case starts by its path runs from
# Python's bytecode cache instead of being compiled again (cached_start/sitecustomize.py says how, and what it leaves alone).
# WHARF_RUNS_CACHED_START=off starts them as a plain run does: to tell a case's own failure from this road's.
_CS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
if [ "${WHARF_RUNS_CACHED_START:-on}" != off ] && [ -f "$_CS/cached_start/sitecustomize.py" ]; then
  WHARF_RUNS_CACHED_MODULES="$(cd "$_CS/../.." && pwd -P)"
  case ":${PYTHONPATH:-}:" in *":$_CS/cached_start:"*) ;; *) PYTHONPATH="$_CS/cached_start${PYTHONPATH:+:$PYTHONPATH}";; esac
  export WHARF_RUNS_CACHED_MODULES PYTHONPATH
  # filled once here: a case that turns bytecode writing off reads the cache and never fills it, so a fresh checkout's
  # every start compiled every import too. A suite that names a PYTHONPYCACHEPREFIX of its own names it before this line.
  python3 "$_CS/cached_start/prime.py" "$WHARF_RUNS_CACHED_MODULES" < /dev/null
else
  unset WHARF_RUNS_CACHED_MODULES   # a caller that sourced this left it set, and the hook does nothing without it
fi
