# keel's suites' regatta config dir — sourced by each suite before any case moves HOME.
#   . "$(dirname "$0")/config.sh"; keel_config "$T/config"
# A scratch dir, never the caller's: the owner is `Sam`, the guarded repos `vault` and `archive`,
# the knowledge repos `layer` and `vault`, so no fixture names a real person or repo. The caller's
# `home` file is copied (the core is found through it from a plugin cache); no overlay marker, so the
# core asks for none of the overlay's keys, and every peer is found in modules/*/ (since B14b the
# core never looks in an overlay's checkout). With an empty config dir (CI) the same suite runs.
keel_git_config() {  # <dir>: no caller's Git discovery, config, identity or template hooks
  local d="$1" v
  # Do not ask git for its local environment names: a caller's malformed GIT_CONFIG_PARAMETERS
  # can refuse even that query. This suite creates and changes only repositories of its own.
  for v in $(env | sed -n 's/^\(GIT_[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
  mkdir -p "$d/template"
  printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$d/config"
  export GIT_CONFIG_GLOBAL="$d/config" GIT_CONFIG_NOSYSTEM=1 GIT_TEMPLATE_DIR="$d/template"
}

keel_midday() {  # a fixed TZ in which it is now 12:xx, so no suite's day changes under it (config_fixture.sh's pin_midday)
  TZ="MIDDAY$(printf '%+d' $((10#$(date -u +%H) - 12)))"; export TZ
}

keel_config() {  # <dir>
  local src="${REGATTA_CONFIG:-"$HOME"/.config/regatta}" d="$1"
  mkdir -p "$d/regatta" "$d/atlas"
  # the core's checkout: the caller's `home` file, else this one (install.sh's line), so a copy of
  # keel made outside the monorepo (paste-paths' isolated cases) still finds the core
  if [ -f "$src/home" ]; then cp "$src/home" "$d/home"
  else (cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd) > "$d/home"; fi
  printf 'Sam\n' > "$d/regatta/owner"
  printf 'vault\narchive\n' > "$d/regatta/guarded"
  printf 'layer\n%s\nATLAS_LAYER\n' "$d/layer" > "$d/atlas/layer"
  printf 'vault\n%s\nATLAS_VAULT\n' "$d/vault" > "$d/atlas/vault"
  # No keel suite reaches a live gate or the owner's logs (keel-letter-condition's review round 1): the core's table
  # with the keel.letter-condition row off (a case that judges brings its own GATE_TABLE or stand-in gate), the usage
  # logs under the scratch dir, and no Jev key in the environment
  python3 - "$(cat "$d/home")/modules/regatta/settings/models.json" \
    "$(dirname "${BASH_SOURCE[0]}")/../../regatta/settings/models.json" "$d/regatta/models.json" <<'PY'
import json, sys
t = None
for src in sys.argv[1:3]:
    try:
        t = json.load(open(src))
        break
    except (OSError, ValueError):
        pass
t = t if isinstance(t, dict) and isinstance(t.get("sites"), dict) else {"defaults": {}, "sites": {}}
t["sites"]["keel.letter-condition"] = {"kind": "classify", "provider": "off", "when_off": "skip"}
json.dump(t, open(sys.argv[3], "w"), indent=1)
PY
  printf '%s\n' "$d/logs" > "$d/regatta/log-dir"
  unset TYPESAFE_API_KEY
  export REGATTA_CONFIG="$d"
}
