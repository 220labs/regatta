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
  export REGATTA_CONFIG="$d"
}
