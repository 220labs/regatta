#!/usr/bin/env bash
# keel's check: the D-list suite (alone first: it races under load), then side by side the Stop-hook
# lint's, owed's, the lookout's (crosstalk S3) and sheep_gate's confidential scopes. Scratch paths only; no
# network. On a Mac some cases read the overlay's peers (atlas's docs-index, helm's helm_render
# (plan_render before rename S5), plumb's knowledge-numbers) through the core's tool().
#   bash modules/keel/tests/check.sh
# The stand sweep shares modules/wharf-runs/bin/autofinish's records rule: changes there reach this suite.
set -u
D="$(cd "$(dirname "$0")" && pwd)"
rc=0
# The module's own validate, beside the repo's (its marketplace row lands with the scrub).
if command -v claude >/dev/null 2>&1; then
  # captured, never on the job's own fds: the CLI leaves the pipes it was given O_NONBLOCK, and every later
  # write of this suite could then fail EAGAIN on a loaded runner (docs/runner-interference-2026-11-02.md)
  out=$(claude plugin validate --strict "$D/.." 2>&1 </dev/null) || { echo "plugin.json: claude plugin validate --strict fails"; printf '%s\n' "$out"; rc=1; }
fi
# Full Google Chrome dies on a Mac builder login with no display session (renderrelay's note): fall back to render_shell.
if [ -z "${KEEL_CHROME:-}" ] && [ "$(uname -s)" = Darwin ]; then
  kc=$(python3 -c 'import importlib.machinery as M, importlib.util as U, subprocess, sys
s = U.spec_from_loader("m", M.SourceFileLoader("m", sys.argv[1])); m = U.module_from_spec(s); s.loader.exec_module(m); c = m.chrome_path(); ok = not c
try: ok = ok or b"</html>" in subprocess.run([c, "--headless=new", "--disable-gpu", "--no-first-run", "--use-mock-keychain", "--dump-dom", "about:blank"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30).stdout
except (OSError, subprocess.TimeoutExpired): pass
print("" if ok else (m.render_shell() or "/nonexistent/no-chrome"))' "$D/../bin/keel" 2>/dev/null) && [ -n "$kc" ] && export KEEL_CHROME="$kc"
fi
echo "== landing lint"; bash "$D/landing.sh" || rc=1
echo "== overruled"; bash "$D/overruled.sh" || rc=1
echo "== plan merge"; bash "$D/plan_merge.sh" || rc=1
echo "== keel"; bash "$D/keel.sh" || rc=1
# the other four share nothing (each its own mktemp dir and state dirs): side by side once keel.sh
# is done, each printed whole in this order once it ends (suite-time, 2026-10-23)
O=$(mktemp -d); pids=()
# cut short (Ctrl-C, check's TERM, CI's timeout): the suites are ended too — background jobs ignore
# SIGINT — and what each printed so far is shown, not deleted unseen with $O (landing review)
halt() { kill ${pids[@]+"${pids[@]}"} 2>/dev/null
  for f in "$O"/*; do [ -s "$f" ] && { echo "== $(basename "$f") (cut short)"; cat "$f"; }; done; exit "$1"; }
trap 'rm -rf "$O"' EXIT; trap 'halt 130' INT; trap 'halt 143' TERM
for s in paste-paths owed test_lookout sheep_gate; do bash "$D/$s.sh" > "$O/$s" 2>&1 & pids+=($!); done
i=0
for s in paste-paths owed test_lookout sheep_gate; do
  wait "${pids[$i]}" || rc=1; i=$((i+1))
  echo "== $s"; cat "$O/$s"; rm -f "$O/$s"
done
# sheep_control and routed (S2) came after that audit, ui (helm-ui S10), decision (S8), picks (rabbit-holes S3) and
# course (S9) after them, watch_job (lookout-realtime S5), then scope_pages (sheep-teams S4), sheep_trust (hooks-everywhere)
# beside sheep_control: alone, until someone shows they share nothing with the four
for s in sheep_control sheep_trust routed ui decision picks course watch_job scope_pages; do echo "== $s"; bash "$D/$s.sh" || rc=1; done
exit $rc
