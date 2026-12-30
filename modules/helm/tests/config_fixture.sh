# Sourced by helm's suites before HOME moves: `fixture_config <dir>` makes <dir> the suite's own
# regatta config dir (wharf-runs' tests/config_fixture.sh is the pattern). Never the caller's: a
# Mac's ~/.config/regatta is that login's live state, and a CI job hands an empty one
# (REGATTA_CONFIG=$(mktemp -d)). The cases assume one synthetic setup: the owner Sam, a second
# person Alex (`helm/people`), the laptop `laptop` and one peer `buildbox` it reads over ssh
# (`wharf-runs/ssh`), and `transcripts` the guarded repo — the one name keel's gate keeps beside the
# config's list, so the cases hold before and after keel's scrub. `home` is this checkout, the code
# under test. No overlay marker: a peer is found in modules/*/ alone, as in CI.
# SUITE_OVERLAY is the caller's overlay checkout, read before the switch, for a case whose input is
# the overlay's own shim; "" where the caller has none (CI), and such a case says it is skipped.
# cfg_own: a suite's write into its config dir (the core's tests/own_config.py; suite-config-writes)
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
fixture_config() {
  # refused, REGATTA_CONFIG names no dir at all, so the tools a pasted block runs next never meet the caller's live one
  case "$1" in ("${T:-/}"/?*) ;; (*) echo "fixture_config: refused $1, not a dir under the suite's own T=${T:-(unset)}" >&2
    export REGATTA_CONFIG=/dev/null/refused; return 1;; esac
  SUITE_OVERLAY="$(head -1 "${REGATTA_CONFIG:-$HOME/.config/regatta}/regatta/overlay" 2>/dev/null)"
  case "$SUITE_OVERLAY" in "~"*) SUITE_OVERLAY="$HOME${SUITE_OVERLAY#\~}";; esac
  [ -d "$SUITE_OVERLAY" ] || SUITE_OVERLAY=""
  export SUITE_OVERLAY REGATTA_CONFIG="$1"
  mkdir -p "$1/regatta" "$1/helm" "$1/wharf-runs"
  (cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd -P) > "$1/home"
  echo laptop > "$1/regatta/laptop"
  echo Sam > "$1/regatta/owner"
  echo transcripts > "$1/regatta/guarded"
  printf 'Sam\nAlex\n' > "$1/helm/people"
  # Alex reads the shared board too, so it strips a guarded repo's cards (K6); a case for the owner's own board,
  # which shows them whole (helmlib.board_strips), removes the key
  echo strip > "$1/helm/board-guarded"
  echo buildbox:buildbox-ssh > "$1/wharf-runs/ssh"
  # no detached `hosts sample` from a case's claim or sweep (dispatch-queue's sample_soon): it would push a
  # hosts row to the case's queue home and outlive the suite; lighthouse's tests/hosts.sh runs the sampler
  echo off > "$1/wharf-runs/hosts-sample"
  export HELM_DAY_JOB=0   # the board's day job (day_brief.py) asks a model: never from a case
  unset REGATTA_LAPTOP REGATTA_LAPTOPS CLAUDE_REPOS_JSON
  # a dispatched run's own DISPATCH_* (its skipper, ship, task) would reach a case that asserts none is
  # handed down (test_helm's skipper start): the suite is run from such runs, so they go here
  for v in $(env | sed -n 's/^\(DISPATCH_[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
}
