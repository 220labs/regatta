#!/usr/bin/env bash
# Tests for bin/secrets — a scratch projects folder and a scratch _secrets; no Drive, no network,
# nothing outside a scratch dir. The overlay's test_secrets.sh until coding-scope S5 (2026-12-24).
#   bash modules/regatta/tests/secrets.sh
set -u
. "$(dirname "${BASH_SOURCE[0]}")/lib/suite.sh"
M="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="$(cd "$M/../.." && pwd)"
B="$M/bin"
T=$(mktemp -d) && [ -n "$T" ] && T=$(cd "$T" && pwd -P) || exit 2
trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
for v in $(env | sed -n 's/^\(REGATTA[A-Za-z0-9_]*\)=.*/\1/p; s/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
# a config dir of this suite's own: the core is this checkout's, the owner and the guarded sources are made up
export HOME="$T/h" REGATTA_CONFIG="$T/config"; mkdir -p "$HOME" "$(cfg_own)/regatta"
printf '%s\n' "$ROOT" > "$(cfg_own)/home"; echo Sam > "$(cfg_own)/regatta/owner"
printf '%s\n' letters _vault resume > "$(cfg_own)/regatta/guarded"
fails=0
lacks() { broke lacks "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: found [$2]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }

export SECRETS_DIR="$T/_secrets" SECRETS_PROJECTS="$T/projects" SECRETS_HOST=testhost
S="$T/_secrets"; P="$T/projects"; R="$P/repo"
mkdir -p "$S" "$R"
old() { touch -t 202601010000 "$@"; }      # older than the two-minute quiet window
run() { "$B/secrets" "$@" > "$T/out" 2>&1; echo $?; }
cat > "$R/.env.example" <<'EOF'
# the token
TOKEN=xxx
# a second shared key
SECOND=
# per-host — the keys below live in <name>.<host>.env
# where the key lives
KEY_PATH=~/.ssh/key
EOF

echo "a real .env, not yet linked"
printf 'TOKEN=abc\nSECOND=\nEXTRA=1\n' > "$R/.env"; old "$R/.env"
check "$(run check repo)" "0" "exit 0: a real file is waiting, not failing"
has "$T/out" "-- repo: .env is a real file" "…and says so"
has "$T/out" "-- .env: 1 key waiting for a value — SECOND" "an empty shared key is waiting"
has "$T/out" "-- repo: per-host keys unset — KEY_PATH" "a per-host key unset in a real .env"
has "$T/out" "-- repo: 1 name not in .env.example" "a key the example lacks is reported"
lacks "$T/out" "abc" "no value is printed"
check "$(run check repo --fix)" "0" "--fix on a real .env"
lacks "$R/.env" "KEY_PATH" "…never writes a real .env"
rm "$R/.env"

echo "no .env"
check "$(run check repo)" "1" "no .env and no Drive file: fails"
has "$T/out" "!! repo: .env is missing and _secrets has no repo.env" "…named"
printf '# the token\nTOKEN=abc\n' > "$S/repo.env"; old "$S/repo.env"
check "$(run check repo)" "1" "no .env, a Drive file: fails without --fix"
has "$T/out" "--fix links it" "…and names the fix"
check "$(run check repo --fix)" "0" "--fix links it"
check "$(readlink "$R/.env")" "$S/repo.env" "…to _secrets/repo.env"
has "$T/out" "-- repo.env: added SECOND — waiting for a value" "the missing shared key is appended"
has "$T/out" "-- repo.testhost.env: created with KEY_PATH" "the host file is created with the per-host key"
check "$(tail -2 "$S/repo.env" | tr '\n' '|')" "# a second shared key|SECOND=|" "…under its own comment"
check "$(tr '\n' '|' < "$S/repo.testhost.env")" "# where the key lives|KEY_PATH=|" "host file: the comment and an empty key"
check "$(stat -c %a "$S/repo.testhost.env" 2>/dev/null || stat -f %Lp "$S/repo.testhost.env")" "600" "host file mode 600"

echo "second run"
check "$(run check repo --fix)" "0" "clean"
has "$T/out" "-- repo.env: 1 key waiting for a value — SECOND" "the shared key still waiting"
has "$T/out" "-- repo.testhost.env: empty on this host — KEY_PATH" "an empty per-host key: empty on this host"
lacks "$T/out" "added" "nothing appended twice"
printf 'KEY_PATH=~/.ssh/key\n' > "$S/repo.testhost.env"; printf 'SECOND=2\n' >> "$S/repo.env"
check "$(run check repo)" "0" "all filled"
check "$(cat "$T/out")" "ok repo: 3 keys" "…one ok line and nothing else"

echo "the guards"
printf '# the token\nTOKEN=abc\n' > "$S/repo.env"
check "$(run check repo --fix)" "1" "a file changed within 2 minutes is not appended to"
has "$T/out" "changed in the last 2 minutes" "…and says why"
lacks "$S/repo.env" "SECOND" "…nothing written"
rm "$S/repo.env"
check "$(run check repo)" "1" "a dangling link fails"
has "$T/out" "!! repo: .env → $S/repo.env is missing" "…named"
has "$T/out" "Drive for desktop" "…with the cause"

echo "discovery"
mkdir -p "$P/deep/one" "$P/x/.claude"
printf 'A=\n' > "$P/deep/one/.env.example"; printf 'A=1\n' > "$S/deep-one.env"; old "$S/deep-one.env"
ln -s "$S/deep-one.env" "$P/deep/one/.env"
printf 'B=\n' > "$P/x/.claude/.env.example"
printf '# the token\nTOKEN=abc\nSECOND=2\n' > "$S/repo.env"; old "$S/repo.env"
check "$(run check)" "0" "no args: every repo with a .env.example"
has "$T/out" "ok deep-one: 1 key" "a nested repo, named with a dash"
has "$T/out" "ok repo: 3 keys" "…and the flat one"
lacks "$T/out" "x" "…never a .claude folder"
check "$(run check nothere)" "0" "an explicit repo without .env.example: a note, exit 0"
has "$T/out" "-- nothere: no .env.example" "…"
check "$(run)" "2" "no verb: usage, exit 2"

echo "a public twin"
mkdir -p "$T/projects/oss/tw"; printf 'TOKEN=\n' > "$T/projects/oss/tw/.env.example"
printf '{"repos": {"oss/tw": {"twin_of": "repo"}}}' > "$T/repos.json"
SECRETS_REPOS="$T/repos.json" run check >/dev/null
lacks "$T/out" "oss-tw" "a twin_of entry is not walked"

echo
if [ $fails -eq 0 ]; then echo "all green"; else echo "$fails FAILED"; fi
exit $((fails > 0))
