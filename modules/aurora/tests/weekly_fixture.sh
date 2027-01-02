# weekly_fixture.sh: the scratch fleet that weekly-run.sh and pass-claim.sh share. Source it after the suite library, with D the
# module's folder: a home, a config dir, four knowledge repos with their origins, stand-ins for the commit, the pull request and
# `claude`, and `put`, a pass another host recorded. `$T/pass.sh` is what a session of FAKE_PASS=both|dream|torn|apart does.
# shellcheck shell=bash disable=SC2034  # the suites read what is set here
S="$D/bin/scope-pass"; W="$D/bin/weekly-run"; E="$D/bin/evolve"
T="$(mktemp -d)" && [ -n "$T" ] && T="$(cd "$T" && pwd -P)" || exit 2
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
trap 'rm -rf "$T"' EXIT
for v in $(env | sed -nE 's/^((REGATTA|CLAUDE|ATLAS|WEEKLY|AURORA|EVOLVE|SCOPE_PASS|DISPATCH|GATE_|HARNESS|SOUNDINGS|USAGE)[A-Za-z0-9_]*)=.*/\1/p'); do unset "$v"; done
export HOME="$T/u" REGATTA_CONFIG="$T/config" ACCOUNTS_FILE="$T/no-accounts.json" CLAUDE_REPOS_JSON="$T/repos.json" \
       WEEKLY_LOG_DIR="$T/logs" SCOPE_PASS_COMMIT="$T/kc" SCOPE_PASS_PR="$T/pr" GIT_CONFIG_GLOBAL="$T/gitconfig" \
       EVOLVE_STATE="$T/state" GATE_ACCOUNT="" PYTHONDONTWRITEBYTECODE=1
# the days below are read again by the tools: check.sh pins a zone where it is midday; run alone, never start in a day's last minutes
while [ "$(date +%H%M)" -ge 2357 ]; do sleep 5; done
fails=0
P="$T/u/projects"; V="$P/vault"; O="$T/origins"
mkdir -p "$P" "$O" "$T/u/.claude/projects" "$(cfg_own atlas)" "$(cfg_own aurora/scopes)" "$(cfg_own regatta)" "$(cfg_own sextant)"
printf '[user]\n\tname = t\n\temail = t@example.invalid\n[init]\n\tdefaultBranch = main\n[maintenance]\n\tauto = false\n' > "$GIT_CONFIG_GLOBAL"
host=$(python3 -c "import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.host_name())" "$D/../regatta/hooks")
printf '%s\n' "$host" > "$(cfg_own aurora/host)"
printf 'vlt\n%s\n' "$V" > "$(cfg_own atlas/vault)"; printf 'layer\n%s\n' "$P/layer" > "$(cfg_own atlas/layer)"
printf '{"goals": [{"id": "g1"}]}\n' > "$(cfg_own sextant/north-star.json)"
cat > "$CLAUDE_REPOS_JSON" <<'J'
{"repos": {"layer": {}, "fleet-knowledge": {}, "seal-knowledge": {}},
 "scopes": {"fleet": {"repos": ["fleet-knowledge"]}, "atlas": {"repos": ["layer"]},
            "seal": {"repos": ["seal-knowledge"], "confidential": true}}}
J
printf '#!/bin/sh\nshift; shift; m=$1; shift\ngit add -- "$@" && { git diff --cached --quiet || git commit -qm "$m"; } && { [ -n "${KC_UNSENT:-}" ] || git push -q origin main; }\n' > "$T/kc"
printf '#!/bin/sh\necho "$1" >> "%s/pr.log"\ncat "%s/pr-says" 2>/dev/null || echo "ready https://example.invalid/pr/1"\n' "$T" "$T" > "$T/pr"
# a git and a python3 to put first on PATH: `$T/on-git <args>` runs before each git, and python3 says a line on stderr first
mkdir "$T/gitdir" "$T/pydir"
printf '#!/bin/sh\n. "%s/on-git"\nexec "%s" "$@"\n' "$T" "$(command -v git)" > "$T/gitdir/git"
printf '#!/bin/sh\necho "notice: from the host" >&2\nexec "%s" "$@"\n' "$(command -v python3)" > "$T/pydir/python3"
chmod +x "$T/gitdir/git" "$T/pydir/python3"
cat > "$T/fake-claude" <<EOF
#!/bin/sh
echo "session cycle=\${WEEKLY_CYCLE:-none}" >> "$T/sessions.log"
echo "\${WEEKLY_CLAIM:-none}" >> "$T/claims.log"
[ -z "\${FAKE_PASS:-}" ] || sh "$T/pass.sh"
EOF
chmod +x "$T/kc" "$T/pr" "$T/fake-claude"; : > "$T/sessions.log"
export WEEKLY_CLAUDE="$T/fake-claude"
for r in vault layer fleet-knowledge seal-knowledge; do
  git init -q "$P/$r"; mkdir -p "$P/$r/.claude"
  printf '{"main": "main", "in_place": ["dreams/", "evolve/", "inbox/", "log.md"], "records": ["dreams/"]}\n' > "$P/$r/.claude/workflow.json"
  printf '# %s\n' "$r" > "$P/$r/AGENTS.md"
  [ "$r" = seal-knowledge ] && printf 'SEALWORD\n' > "$P/$r/.claude/words.txt"
  git -C "$P/$r" add -A; git -C "$P/$r" commit -qm init
  git clone -q --bare "$P/$r" "$O/$r.git"; git -C "$P/$r" remote add origin "$O/$r.git"; git -C "$P/$r" fetch -q origin
done

# put.py <origins> <repo> <host> <scope label> <day> <cycle or -> <dream|evolve|both|inbox> [key=value…] — a pass another host recorded:
# its receipts on that host's records branch at the origin (host `main`: on main), and, for a dream, the inbox file its
# receipt certifies on the vault's origin main (`inbox`: that file alone). rev=<judge revision>, line=<the upstream line>, receipt=<word>.
cat > "$T/put.py" <<'PY'
import hashlib, json, os, subprocess, sys, tempfile
org, repo, host, label, day, cycle, what = sys.argv[1:8]
kw = dict(a.split("=", 1) for a in sys.argv[8:])

def git(d, *a):
    return subprocess.run(["git", "-C", d, *a], check=True, capture_output=True, text=True).stdout

def commit(repo, branch, files):
    with tempfile.TemporaryDirectory() as t:
        subprocess.run(["git", "clone", "-q", "%s/%s.git" % (org, repo), t], check=True)
        there = git(t, "ls-remote", "--heads", "origin", branch).strip()
        git(t, "checkout", "-q", *(["-B", branch, "origin/" + branch] if there else ["-b", branch]))
        for rel, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(t, rel)), exist_ok=True)
            open(os.path.join(t, rel), "w", encoding="utf-8").write(text)
        git(t, "add", "-A")
        git(t, "commit", "--allow-empty", "-qm", "a pass of %s" % day)
        git(t, "push", "-q", "origin", branch)

body = "# Upstream — %s\n\nU1. %s — rules/x.md\n" % (day, kw.get("line", "a line of %s" % day))
rc = {"receipt": kw.get("receipt", "complete"), "scope": label, "day": day, "time": kw.get("time", day + "T07:00:00+00:00")}
if cycle != "-":
    rc["cycle"] = cycle
files = {}
if what == "inbox":
    commit("vault", "main", {"inbox/upstream/%s.md" % kw.get("name", label): body})
    sys.exit(0)
if what in ("dream", "both"):
    dream = dict(rc, sha256=hashlib.sha256(body.encode()).hexdigest(), judge="clean" if "rev" in kw else None, judge_rev=kw.get("rev"),
                 records_ref=kw.get("ref"))
    files["dreams/%s.md" % day] = "# Dream\n"
    files["dreams/%s-receipt%s.json" % (day, kw.get("beside", ""))] = json.dumps(dream)
    if "unsent" not in kw:
        commit("vault", "main", {"inbox/upstream/%s.md" % kw.get("name", label): body})
if what in ("evolve", "both"):
    files["evolve/%s-receipt.json" % day] = json.dumps(rc)
commit(repo, "main" if host == "main" else "claude/%s/%s-scope-pass" % (host, day), files)
PY
put() { python3 "$T/put.py" "$O" "$@" || { echo "  FAIL put $*"; fails=$((fails + 1)); }; }
proof() { "$S" proof "$@" 2>/dev/null; echo "rc $?"; }          # its line, then its exit code
said() { printf '%s' "$1" | awk 'NR==1 {w=$1} /^rc / {print w, $2}'; }   # "<WORD> <exit>"
reset_repo() {   # reset_repo <repo> — its origin and this host's clone as they were made
  rm_own "$P/$1" "$O/$1.git"; cp -R "$T/keep/$1" "$P/$1"; cp -R "$T/keep/$1.git" "$O/$1.git"
}
mkdir "$T/keep"; for r in vault layer fleet-knowledge seal-knowledge; do cp -R "$P/$r" "$T/keep/$r"; cp -R "$O/$r.git" "$T/keep/$r.git"; done
# land <repo> <branch>: the branch merged into the origin's main and is gone there, as the anchor's automerge leaves it
cat > "$T/land" <<EOF
#!/bin/sh
o="$O/\$1.git"; git -C "\$o" update-ref refs/heads/main "\$(git -C "\$o" rev-parse "refs/heads/\$2")"
EOF
chmod +x "$T/land"
seal="confidential:$(python3 -c 'import hashlib; print(hashlib.sha256(b"seal").hexdigest()[:8])')"
C=2026-W10
sessions() { wc -l < "$T/sessions.log" | tr -d ' '; }
fresh() { reset_repo fleet-knowledge; reset_repo vault; mkdir -p "$V/inbox/upstream"; printf '# Log\n\n' > "$V/log.md"; }
A="$P/fleet-knowledge"
cat > "$T/pass.sh" <<EOF
d=\$(date +%F); mkdir -p "$A/dreams" "$A/evolve"
printf '# Dream — fleet — %s\n\nP1. x — AGENTS.md\n' "\$d" > "$A/dreams/\$d.md"
printf '# Upstream — fleet — %s (1 lines)\n\nU1. a line — rules/x.md\n' "\$d" > "$A/dreams/\$d-upstream.md"
if [ "\$FAKE_PASS" = dream ]; then "$S" record fleet; exit; fi
printf '{"version": 1, "scope": "fleet", "cycle": "%s", "cutoff": "%sT21:00:00+00:00", "findings": []}\n' "\$WEEKLY_CYCLE" "\$d" > "$A/evolve/\$d.findings.json"
printf '# Evolve\n\nNothing.\n' > "$A/evolve/\$d.md"
EOF
