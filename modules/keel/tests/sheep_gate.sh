#!/usr/bin/env bash
# Tests for hooks/sheep_gate.py's confidential scopes (knowledge-layers S1): a session in a repo
# of a scope flagged `"confidential": true` in the registry sends nothing to sessionpipe, nor does
# an event that names such a path; an open scope's, and every repo when no registry is found,
# send as before. The rest of the gate's cases are layer's hooks/test_hooks.sh, "sheep".
# A scratch HOME and config dir, a stub hook that records it ran. No network.
#   bash modules/keel/tests/sheep_gate.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
H="$(cd "$(dirname "$0")/../hooks" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
fails=0

unset CLAUDE_REPOS_JSON CLAUDE_PROJECT_DIR REGATTA_HOME ACCOUNTS_FILE CODEX_HOME GEMINI_CLI_HOME
unset PLAN_HARNESS REGATTA_COUNCIL_ARM REGATTA_UNATTENDED CLAUDE_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS
unset SESSIONPIPE_STATE SESSIONPIPE_CONFIG SESSIONPIPE_SOCKET SHEEP_POLICY_HOME
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR   # a git hook's: the fixtures' commits would land in its repository
unset BASH_ENV   # a CI job's PATH, re-read by every bash stub (keel.sh says why)
export HOME="$T/home" REGATTA_CONFIG="$T/config"
export XDG_STATE_HOME="$T/state" XDG_CONFIG_HOME="$T/xdg-config"
export SHEEP_CODEX="$T/no-codex"   # gate's Codex trust (hooks-everywhere): never this host's codex
P="$HOME/projects"; mkdir -p "$(cfg_own regatta)"; printf 'vault\n' > "$(cfg_own regatta/guarded)"; mkdir -p "$(cfg_own wharf)" "$P/know/.claude/worktrees/x" "$P/open"
printf '#!/bin/sh\ncat > "%s.in"; echo ran > "%s"\n' "$T/ran" "$T/ran" > "$T/hook"; chmod +x "$T/hook"
reg() {   # reg <confidential: true|false>
  printf '{"repos": {"know": {}, "open": {}},\n "scopes": {"sec": {"file": "s.code-workspace", "repos": ["know"], "confidential": %s},\n  "lab": {"file": "l.code-workspace", "repos": ["open"]}}}\n' "$1" > "$(cfg_own wharf/repos.json)"
}
sg() {    # sg <event json> [harness] → sent | dropped
  rm -f "$T/ran" "$T/ran.in"; printf '%s' "$1" > "$T/sg.in"
  (cd "$P/open" && python3 "$H/sheep_gate.py" "$T/hook" "${2:-claude-code}" "${3:-Stop}" < "$T/sg.in") >/dev/null 2>&1
  # status: the stub ran on a rewritten event (a status session's), never the bytes it was given
  if [ ! -f "$T/ran" ]; then echo dropped; elif cmp -s "$T/sg.in" "$T/ran.in"; then echo sent; else echo status; fi
}
slug() { printf '%s' "$1" | sed 's/[^A-Za-z0-9]/-/g'; }

reg true
check "$(sg "{\"cwd\":\"$P/know\"}")" status "a cwd in a confidential scope's repo: status only"
check "$(sg "{\"cwd\":\"$P/know/.claude/worktrees/x\"}")" status "…its worktree too"
check "$(sg "{\"cwd\":\"$P/open\"}")" sent "an open scope's repo: sent"
# events with a comma inside braces are built by printf: macOS bash 3.2 brace-expands `{a,b}`
# inside "$(…)" (AGENTS.md, Traps)
e1=$(printf '{"cwd":"%s","tool_input":{"file_path":"%s"}}' "$P/open" "$P/know/notes.md")
e2=$(printf '{"cwd":"%s","tool_input":{"command":"cat ~/projects/know/a"}}' "$P/open")
e3=$(printf '{"cwd":"/nowhere","transcript_path":"%s"}' "$HOME/.claude/projects/$(slug "$P/know")/s.jsonl")
e4=$(printf '{"cwd":"/nowhere","transcript_path":"%s"}' "$HOME/.claude/projects/$(slug "$P/open")/s.jsonl")
check "$(sg "$e1")" status "an open session's event that names a confidential path: status only"
check "$(sg "$e2")" status "…by its ~ form too"
check "$(sg "$e3")" status "a transcript filed under the confidential repo's slug: status only"
check "$(sg "$e4")" sent "…an open repo's slug: sent"
check "$(cd "$P/open" && python3 -c "import sys; sys.path.insert(0, '$H'); import sheep_gate as g; print(bool(g.private_reason('$P/know')), bool(g.private_reason('$P/open')))")" \
  "True False" "private_reason (bin/sheep's forget-private and audit) agrees"
check "$(python3 -c "import sys; sys.path.insert(0, '$H'); import sheep_gate as g; print(g.private_part('know'), g.private_part('$P/open/x'))")" \
  "know None" "private_part (keel's never_mirrored, helm's guarded) names a confidential repo by its folder"
mkdir -p "$P/nest/deep"; printf '{"repos": {"nest/deep": {}, "open": {}}, "scopes": {"n": {"file": "n", "repos": ["nest/deep"], "confidential": true}}}\n' > "$T/nest.json"
check "$(CLAUDE_REPOS_JSON="$T/nest.json" sg "{\"cwd\":\"$P/nest\"}")" status "a folder that holds a nested confidential repo: status only"
e5=$(printf '{"cwd":"%s","tool_input":{"file_path":"/x/orca/claude-profiles/p/home/projects/%s/memory/a.md"}}' "$P/open" "$(slug "$P/know")")
check "$(sg "$e5")" status "an event that names the confidential repo's slug under any login dir (an Orca profile's): status only"
# The sessions grant changes every path matcher; pages and board readers keep the default fence.
cp "$REGATTA_CONFIG/wharf/repos.json" "$T/closed.json"
allreg() {
  python3 - "$T/closed.json" "$(cfg_own wharf/repos.json)" "$1" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
r["scopes"]["sec"]["sheep"] = dict(publish=sys.argv[3], team="crew")
json.dump(r, open(sys.argv[2], "w"))
PY
}
allreg all
check "$(sg "{\"cwd\":\"$P/know\"}") $(sg "{\"cwd\":\"$P/know/.claude/worktrees/x\"}")" "sent sent" "all: cwd and worktree sent"
check "$(sg "$e1") $(sg "$e2") $(sg "$e3") $(sg "$e5")" "sent sent sent sent" "all: raw path, tilde, transcript slug and text slug sent"
check "$(sg "{\"cwd\":\"$P/vault\"}") $(sg "{\"cwd\":\"$P/transcripts\"}") $(sg "{\"cwd\":\"$P/know/_secrets\"}")" "dropped dropped dropped" "all never opens guarded names, transcripts or secrets"
check "$(python3 - "$H" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import sheep_gate as g
from importlib.machinery import SourceFileLoader
k = SourceFileLoader("keel", sys.argv[1] + "/../bin/keel").load_module()
print(g.private_part("know"), g.private_part("know", sessions=True), bool(k.never_mirrored("know", "docs/a.md")))
sys.path.insert(0, sys.argv[1] + "/../../helm/bin")
import helmlib
print(helmlib.guarded("know"))
PY
)" "$(printf 'know None True\nTrue')" "all: never_mirrored and the board remain fenced, only sessions open"
allreg pages
check "$(sg "{\"cwd\":\"$P/know\"}") $(sg "$e1") $(sg "$e3")" "status status status" "pages: cwd, text and slug send status only (the default)"
allreg invalid
check "$(sg "{\"cwd\":\"$P/know\"}") $(sg "$e1") $(sg "$e3")" "dropped status dropped" "invalid block: sessions remain closed; an open session that only names the repo is cut to status"
allreg all
sed 's/"team": "crew"/"team": ""/' "$REGATTA_CONFIG/wharf/repos.json" > "$T/bad-team.json"
check "$(CLAUDE_REPOS_JSON="$T/bad-team.json" sg "{\"cwd\":\"$P/know\"}")" dropped "all with an invalid Team is no sessions grant"
mv "$(cfg_own regatta/guarded)" "$T/guarded.saved"
ln -s "$T/missing-guarded" "$(cfg_own regatta/guarded)"
check "$(sg "{\"cwd\":\"$P/know\"}")" dropped "all: a dangling guarded list drops sessions without an overlay too"
rm "$(cfg_own regatta/guarded)"
mv "$T/guarded.saved" "$(cfg_own regatta/guarded)"
# The registry's own `guarded` list fences sessions too (guarded_raw's union), and one that is no
# list of strings reads as unread (the sheep-sessions-all landing review, 2026-11-17).
for g in '["know"]' '"know"' '[1]'; do
  python3 -c 'import json, sys
r = json.load(open(sys.argv[1])); r["guarded"] = json.loads(sys.argv[3])
json.dump(r, open(sys.argv[2], "w"))' "$REGATTA_CONFIG/wharf/repos.json" "$T/guarded-reg.json" "$g"
  check "$(CLAUDE_REPOS_JSON="$T/guarded-reg.json" sg "{\"cwd\":\"$P/know\"}") $(CLAUDE_REPOS_JSON="$T/guarded-reg.json" sg "$e1") $(CLAUDE_REPOS_JSON="$T/guarded-reg.json" sg "$e3")" \
    "dropped $([ "$g" = '["know"]' ] && echo status || echo dropped) dropped" "all: the registry's guarded $g fences cwd and slug, and its text cuts an open session to status (an unread list drops all)"
done
# …while the default road (pages, board, helm's guarded()) keeps its closed scopes named under it.
check "$(CLAUDE_REPOS_JSON="$T/guarded-reg.json" python3 - "$H" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import sheep_gate as g
sys.path.insert(0, sys.argv[1] + "/../../helm/bin")
import helmlib
print(g.private_part("know"), helmlib.guarded("know"))
PY
)" "know True" "a malformed registry guarded: the default road keeps know fenced"
# A slug's holder walk goes by the entry's real '/' parts: `acme` holds no `acme-billing`.
mkdir -p "$P/acme" "$P/acme-billing"
printf '{"repos": {"acme": {}, "acme-billing": {}, "nest/deep": {}}, "scopes": {"c": {"file": "c", "repos": ["acme-billing", "nest/deep"], "confidential": true}}}\n' > "$T/hyphen.json"
ha=$(printf '{"cwd":"/nowhere","transcript_path":"%s"}' "$HOME/.claude/projects/$(slug "$P/acme")/s.jsonl")
hb=$(printf '{"cwd":"/nowhere","transcript_path":"%s"}' "$HOME/.claude/projects/$(slug "$P/acme-billing")/s.jsonl")
hn=$(printf '{"cwd":"/nowhere","transcript_path":"%s"}' "$HOME/.claude/projects/$(slug "$P/nest")/s.jsonl")
check "$(CLAUDE_REPOS_JSON="$T/hyphen.json" sg "$ha") $(CLAUDE_REPOS_JSON="$T/hyphen.json" sg "$hb") $(CLAUDE_REPOS_JSON="$T/hyphen.json" sg "$hn")" \
  "sent status status" "slug: a hyphen-prefix sibling stays open; the entry and its folder holder stay fenced"
allreg all
python3 - "$(cfg_own wharf/repos.json)" <<'PY'
import json, sys
p = sys.argv[1]; r = json.load(open(p))
r["scopes"]["closed"] = dict(repos=["know"], confidential=True)
json.dump(r, open(p, "w"))
PY
check "$(sg "{\"cwd\":\"$P/know\"}") $(sg "$e1") $(sg "$e3")" "status status status" "one closed of two confidential scopes still fences cwd, text and slug"
for absolute in "$P/know" "$P/kn*"; do
  allreg all
  python3 - "$(cfg_own wharf/repos.json)" "$absolute" <<'PY'
import json, sys
p = sys.argv[1]; r = json.load(open(p))
r["scopes"]["closed"] = dict(repos=[sys.argv[2]], confidential=True)
json.dump(r, open(p, "w"))
PY
  check "$(sg "{\"cwd\":\"$P/know\"}") $(sg "$e1") $(sg "$e3")" "status status status" "a closed absolute entry ($absolute) overrides all by cwd, text and slug"
done
python3 - "$(cfg_own wharf/repos.json)" <<'PY'
import json, sys
r = dict(repos=dict(group={}, open={}), scopes=dict(
    shared=dict(repos=["group"], confidential=True, sheep=dict(publish="all", team="crew")),
    closed=dict(repos=["group/private*"], confidential=True)))
json.dump(r, open(sys.argv[1], "w"))
PY
mkdir -p "$P/group/private/.git" "$P/group/public"
unregistered_text=$(printf '{"cwd":"%s","tool_input":{"file_path":"%s"}}' "$P/open" "$P/group/private/file.md")
unregistered_slug=$(printf '{"cwd":"%s","transcript_path":"%s"}' "$P/open" "$HOME/.claude/projects/$(slug "$P/group/private")/s.jsonl")
check "$(sg "{\"cwd\":\"$P/group/private\"}") $(sg "$unregistered_text") $(sg "$unregistered_slug")" "status status status" "a closed glob fences an unregistered nested repo by cwd, raw path and slug"
for closed_entry in 'group/priva?e' 'group/[pq]rivate' 'group/private' "$P/group/private*"; do
  python3 - "$(cfg_own wharf/repos.json)" "$closed_entry" <<'PY'
import json, sys
p = sys.argv[1]; r = json.load(open(p))
r["scopes"]["closed"]["repos"] = [sys.argv[2]]
json.dump(r, open(p, "w"))
PY
  check "$(sg "{\"cwd\":\"$P/group/private\"}") $(sg "$unregistered_text") $(sg "$unregistered_slug")" "status status status" "unregistered repo: closed entry $closed_entry fences each representation"
done
check "$(sg "{\"cwd\":\"$P/group/public\"}")" sent "the all grant still opens an unregistered child outside that closed glob"
check "$(python3 - "$H" "$P" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import sheep_gate as g
print(bool(g.private_reason(sys.argv[2] + "/group/private", sessions=True)),
      bool(g.private_reason(sys.argv[2] + "/group", sessions=True)))
PY
)" "True True" "the private path and a control folder containing its closed pattern are fenced directly"
check "$(python3 - "$H" "$P" "$(cfg_own wharf/repos.json)" <<'PY'
import json, sys
p = sys.argv[3]; r = json.load(open(p))
r["scopes"]["closed"]["repos"] = ["group/privaßte*", "group/*/hidden*"]
json.dump(r, open(p, "w"))
sys.path.insert(0, sys.argv[1])
import sheep_gate as g
private = sys.argv[2] + "/group/privaßte"
assert g.private_reason(private, sessions=True)
assert g._text_reason(json.dumps(dict(tool_input=dict(file_path=private))), sessions=True)
assert g._slug_reason(g.slug(private), sessions=True)
assert g.private_reason(sys.argv[2] + "/group/one", sessions=True)
print("escaped paths, lossy slugs and wildcard parents stay fenced")
PY
)" "escaped paths, lossy slugs and wildcard parents stay fenced" "unregistered scope matching covers JSON escapes and a wildcard in a parent component"
python3 - "$(cfg_own wharf/repos.json)" <<'PY'
import json, sys
p = sys.argv[1]; r = json.load(open(p))
r["scopes"]["closed"]["repos"] = ["group/*/private"]
json.dump(r, open(p, "w"))
PY
deep_slug=$(printf '{"cwd":"%s","tool_input":{"file_path":"%s"}}' "$P/open" "$HOME/.claude/projects/$(slug "$P/group/one/private/docs")/s.jsonl")
deep_path=$(printf '{"cwd":"%s","tool_input":{"file_path":"%s"}}' "$P/open" "$P/group/one/private/docs/a.md")
path_sibling=$(printf '{"cwd":"%s","tool_input":{"file_path":"%s"}}' "$P/open" "$P/group/one/private-sibling/docs/a.md")
check "$(sg "$deep_slug") $(sg "$deep_path")" "status status" "a closed nested entry fences descendant slug text and ordinary descendant paths"
check "$(sg "$path_sibling")" sent "ordinary path text keeps its boundary: a hyphenated sibling stays open"
check "$(python3 - "$H" "$P" "$(cfg_own wharf/repos.json)" "$T/class-event.json" <<'PY'
import json, sys
p = sys.argv[3]; r = json.load(open(p))
r["scopes"]["closed"]["repos"] = ["group/[ß]ecret"]
json.dump(r, open(p, "w"))
sys.path.insert(0, sys.argv[1])
import sheep_gate as g
g.confidential_roots(True)
import common
assert common.entry_takes("group/[ß]ecret", "group/ßecret")
private = sys.argv[2] + "/group/ßecret"
assert g.private_reason(private, sessions=True), "original class membership must not be lost by folding"
assert g._text_reason(json.dumps(dict(tool_input=dict(file_path=private))), sessions=True)
json.dump(dict(cwd=private), open(sys.argv[4], "w"))
print("original character-class semantics stay fenced")
PY
)" "original character-class semantics stay fenced" "a multi-character case fold does not narrow the closed glob"
check "$(sg "$(cat "$T/class-event.json")" codex)" dropped "Codex: an all parent never opens a child selected by [ß]"
allreg all
check "$(python3 - "$H" "$P" <<'PY'
import json, sys
sys.path.insert(0, sys.argv[1])
import sheep_gate as gate
gate.confidential_roots(True)   # load the current core before replacing its callable
import common
current = common.confidential_roots
def legacy(path=None):   # the previous independent core signature and strict policy
    return current(path)
common.confidential_roots = legacy
gate.confidential_roots.cache_clear()
assert gate.confidential_roots(True) == tuple(current()), "legacy roots stay strict"
sent = []
class Sender:
    def __init__(self, argv, **kwargs): pass
    def communicate(self, data): sent.append(data)
gate.subprocess.Popen = Sender
for key in ("open", "know"):
    gate.main(["hook", "claude-code", "Stop"], json.dumps(dict(cwd=sys.argv[2] + "/" + key)).encode())
assert len(sent) == 1 and json.loads(sent[0])["cwd"].endswith("/open"), sent
def broken(path=None, *, sessions=False, reg=None):
    raise TypeError("policy evaluation failed")
common.confidential_roots = broken
gate.confidential_roots.cache_clear()
assert gate.confidential_roots(True) is None, "a modern TypeError must not trigger legacy fallback"
print("legacy: open sent, confidential fenced; modern errors stay closed")
PY
)" "legacy: open sent, confidential fenced; modern errors stay closed" "independently installed older core preserves open reporting without granting all"
cp "$T/closed.json" "$(cfg_own wharf/repos.json)"
# the fence fails closed when a registry is there but cannot be read (the /finish review of S1)
cp "$REGATTA_CONFIG/wharf/repos.json" "$T/good.json"; head -c 60 "$T/good.json" > "$(cfg_own wharf/repos.json)"
check "$(sg "{\"cwd\":\"$P/open\"}")" dropped "a torn registry: every event dropped, an open repo's too"
cp "$T/good.json" "$(cfg_own wharf/repos.json)"; mkdir -p "$(cfg_own regatta)"; echo "$T/nowhere" > "$(cfg_own regatta/overlay)"
check "$(sg "{\"cwd\":\"$P/open\"}")" dropped "a core that does not import beside a registry (config incomplete): every event dropped"
rm "$(cfg_own regatta/overlay)"
check "$(sg "{\"cwd\":\"$P/open\"}")" sent "…the config whole again: an open repo's sent"
reg false
check "$(sg "{\"cwd\":\"$P/know\"}")" sent "the flag off: the same repo is sent"
check "$(sg "$e1") $(sg "$e3")" "sent sent" "…and the events that name it"
rm "$(cfg_own wharf/repos.json)"
check "$(sg "{\"cwd\":\"$P/know\"}")" sent "no registry: as before the flag (PRIVATE_REPOS alone)"
check "$(sg "{\"cwd\":\"$P/vault\"}")" dropped "…and vault still dropped"

# a council arm (wharf's bin/council): its run dir's marker, or the variable its arm_env sets (the
# council's landing review, 2026-10-28)
CR="$T/council-1/arms/codex/copy"; mkdir -p "$CR/docs"; : > "$T/council-1/.council-run"; chmod 700 "$T/council-1"
mkdir -p "$T/stray/sub"; : > "$T/stray/.council-run"; chmod 755 "$T/stray"
check "$(sg "{\"cwd\":\"$T/stray/sub\"}")" sent "a marker in a dir open to others (no run dir council makes): sent, never silenced (round 6)"
check "$(sg "{\"cwd\":\"$CR/docs\"}")" dropped "an event from under a council run dir: dropped"
check "$(printf '{"workspacePaths":["file://%s"]}' "$T/council-1/arms/antigravity/empty" | (cd "$P/open" && rm -f "$T/ran"; python3 "$H/sheep_gate.py" "$T/hook" antigravity Stop >/dev/null 2>&1; [ -f "$T/ran" ] && echo sent || echo dropped))" \
  dropped "  antigravity's workspace there too"
check "$(REGATTA_COUNCIL_ARM=1 sg "{\"cwd\":\"$P/open\"}")" dropped "  an arm's hook (REGATTA_COUNCIL_ARM), wherever it runs"
check "$(sg "{\"cwd\":\"$T/council-1x\"}")" sent "  a sibling folder with no marker: sent"
# the marker's one home is the core's common (the council's third landing review, finding 24); the gate's own
# name is for a keel with no core beside it, and must be the same
check "$(python3 - "$H" <<'PY'
import sys, types
m = types.ModuleType("sg"); m.__file__ = sys.argv[1] + "/sheep_gate.py"
exec(compile(open(m.__file__).read(), m.__file__, "exec"), m.__dict__)
got = m.council_marker()   # it puts the core it found on sys.path
import common
print(got == common.COUNCIL_MARKER == m.COUNCIL_MARKER, common.__file__.startswith(sys.argv[1].rsplit("/modules/", 1)[0]))
PY
)" "True True" "  the marker read from the core's common.COUNCIL_MARKER (this checkout's), the gate's fallback the same name"

# sheep's GATE: REGATTA_HOME at a worktree resolves to its main checkout, never the worktree a
# /finish removes (B14a landing review, 2026-10-23)
R="$T/rg"; mkdir -p "$R/modules/keel/hooks"; : > "$R/modules/keel/hooks/sheep_gate.py"
git -C "$R" init -q && git -C "$R" add -A && git -C "$R" -c user.name=t -c user.email=t@t commit -qm x \
  && git -C "$R" worktree add -q "$T/rg-wt" 2>/dev/null
gate_at() { REGATTA_HOME="$1" SHEEP_GATE= python3 -c 'import importlib.machinery,sys; sys.argv=["sheep"]; print(importlib.machinery.SourceFileLoader("sheep", "'"$H"'/../bin/sheep").load_module().GATE)' 2>&1; }
check "$(gate_at "$T/rg-wt")" "$(cd "$R" && pwd -P)/modules/keel/hooks/sheep_gate.py" "sheep: REGATTA_HOME at a worktree gates at its main checkout"
check "$(gate_at "$R")" "$R/modules/keel/hooks/sheep_gate.py" "  …and the main checkout itself as given"

# sheep's claude_dirs: sessionpipe's own list plus each login dir the account registry names that
# holds a settings.json — an Orca profile sits outside the home folder's .claude* dirs (B14b: its entries kept the
# overlay's gate path after B14a's `gate`); a row whose dir has no settings.json is left out
SH="$T/sh"; mkdir -p "$SH/.claude" "$T/orca-prof" "$T/bare-prof"; echo '{}' > "$T/orca-prof/settings.json"
printf '{"accounts": [{"label": "a", "provider": "claude", "home": "%s"}, {"label": "b", "provider": "claude", "home": "%s"}, {"label": "c", "provider": "codex", "home": "%s"}]}\n' \
  "$T/orca-prof" "$T/bare-prof" "$T/orca-prof" > "$T/acc.json"
dirs_at() { HOME="$SH" ACCOUNTS_FILE="$1" CLAUDE_CONFIG_DIR= python3 -c 'import importlib.machinery,sys; sys.argv=["sheep"]; print(" ".join(str(d) for d in importlib.machinery.SourceFileLoader("sheep", "'"$H"'/../bin/sheep").load_module().claude_dirs()))' 2>&1; }
check "$(dirs_at "$T/acc.json")" "$(cd "$SH/.claude" && pwd -P) $(cd "$T/orca-prof" && pwd -P)" "sheep: claude_dirs adds a registry row's login dir that holds a settings.json"
check "$(dirs_at "$T/none.json")" "$(cd "$SH/.claude" && pwd -P)" "  no registry: sessionpipe's own list, as before"
# is_gated: the overlay's shim no longer counts (B14b deleted it); only this gate file does
check "$(SHEEP_GATE="$R/modules/keel/hooks/sheep_gate.py" python3 -c 'import importlib.machinery,sys; sys.argv=["sheep"]; s = importlib.machinery.SourceFileLoader("sheep", "'"$H"'/../bin/sheep").load_module()
print(s.is_gated(s.gated("node x.js claude-code Stop")), s.is_gated("python3 \"/old/overlay/hooks/sheep_gate.py\" node x.js claude-code Stop"))' 2>&1)" "True False" \
  "sheep: is_gated takes this gate's path, never the overlay's old shim"

# Codex and Antigravity behind the same gate (2026-10-26). Codex's event carries `cwd`; Antigravity's
# carries `workspacePaths` (file:// URIs). On agy 1.5.2 silence allows the tool,
# while sessionpipe's own `{}` denies it: discard the sender's stdout on every path.
reg true
sgh() {   # sgh <harness> <event> <event json> → "sent|dropped <stdout>"
  rm -f "$T/ran"; o=$(printf '%s' "$3" | (cd "$P/open" && python3 "$H/sheep_gate.py" "$T/hook" "$1" "$2") 2>/dev/null)
  echo "$([ -f "$T/ran" ] && echo sent || echo dropped) $o"
}
check "$(sgh codex Stop "{\"cwd\":\"$P/know\"}")" "dropped " "codex: a confidential cwd dropped, nothing printed"
e6=$(printf '{"cwd":"%s","transcript_path":"%s"}' "$P/open" "$HOME/.codex/sessions/2026/10/26/rollout-x.jsonl")
check "$(sgh codex Stop "$e6")" "sent " "codex: an open cwd sent (its rollout path is not read as a slug)"
check "$(sgh antigravity PreToolUse "{\"workspacePaths\":[\"file://$P/know\"]}")" "dropped " \
  "antigravity: a confidential reporting event dropped without denying the tool"
e7=$(printf '{"workspacePaths":["file://%s","file://%s"]}' "$P/open" "$P/kn%6Fw")
check "$(sgh antigravity Stop "$e7")" "dropped " \
  "antigravity: any confidential workspace drops it, a URI's escapes decoded"
check "$(sgh antigravity Stop "{\"workspacePaths\":[\"file://$P/open\"]}")" "sent " \
  "antigravity: an open workspace sent with empty stdout"
check "$(sgh antigravity Stop '{}')" "sent " "antigravity: no workspaces judges the process's cwd (open here)"
check "$(sgh antigravity Stop 'not json')" "dropped " "antigravity: malformed stdin prints nothing"
printf '#!/bin/sh\ncat > /dev/null; echo ran > "%s"; echo '"'"'{"decision":"allow"}'"'"'\n' "$T/ran" > "$T/hook"
check "$(sgh antigravity PreToolUse "{\"workspacePaths\":[\"$P/open\"]}")" 'sent ' \
  "antigravity: sessionpipe's stdout dropped (a plain path in workspacePaths too)"
check "$(python3 - "$H/sheep_gate.py" "$T/hook" "$P/open" <<'PY'
import json, subprocess, sys
gate, hook, folder = sys.argv[1:]
p = subprocess.run([sys.executable, gate, hook, "antigravity", "PreToolUse"],
                   input=json.dumps({"workspacePaths": [folder]}).encode(),
                   capture_output=True, cwd=folder)
print(p.returncode == 0 and p.stdout == b"")
PY
)" True "antigravity: allow stdout has zero bytes, including no newline"
printf '#!/bin/sh\ncat > /dev/null; echo ran > "%s"; echo oops\n' "$T/ran" > "$T/hook"
check "$(sgh antigravity PreToolUse "{\"workspacePaths\":[\"$P/open\"]}")" "sent " "antigravity: a non-JSON answer never reaches it"
check "$(sgh codex PreToolUse "{\"cwd\":\"$P/open\"}")" "sent oops" "codex: sessionpipe's stdout still passes through"
rm -f "$T/hook"
check "$(sgh antigravity Stop "{\"workspacePaths\":[\"$P/open\"]}")" "dropped " "antigravity: a hook that cannot run still prints nothing"
printf '#!/bin/sh\ncat > /dev/null; echo ran > "%s"\n' "$T/ran" > "$T/hook"; chmod +x "$T/hook"

# sheep writes the gated entries into Codex's and Antigravity's hooks.json beside Orca's, keeps
# them current, counts them, and forgets their private outbox sessions by harness.
X="$T/hx"; mkdir -p "$X/.claude/projects" "$X/.codex" "$X/.gemini/config" "$X/state"
L="$X/sessionpipe-hook"; printf '#!/bin/sh\n' > "$L"; chmod +x "$L"; G="$H/sheep_gate.py"
printf '{"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "python3 \\"%s\\" \\"%s\\" claude-code Stop"}]}]}}\n' "$G" "$L" > "$X/.claude/settings.json"
printf '{"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "orca codex"}]}]}}\n' > "$X/.codex/hooks.json"
printf '{"orca-status": {"Stop": [{"type": "command", "command": "orca ag"}]}}\n' > "$X/.gemini/config/hooks.json"
shp() { HOME="$X" SHEEP_GATE="$G" SESSIONPIPE_STATE="$X/state" CLAUDE_CONFIG_DIR= ACCOUNTS_FILE="$T/none.json" python3 -c 'import importlib.machinery,sys,json; sys.argv=["sheep"]
s = importlib.machinery.SourceFileLoader("sheep", "'"$H"'/../bin/sheep").load_module()
'"$1" 2>&1; }
check "$(shp 'print(s.seed_command() == "\"'"$L"'\"", [n for n, p in s.harness_files()])')" "True ['codex', 'antigravity']" \
  "sheep: the seed is Claude Code's command; both harness folders found"
check "$(shp 'print(" ".join(str(p.name) for p in s.hook_totals()[4]))')" "hooks.json hooks.json" \
  "  check: both hooks files dark before the gate"
check "$(shp 'seed = s.seed_command(); print(*(len(s.gate_harness(n, p, False, seed)[0]) for n, p in s.harness_files()))')" "12 5" \
  "  gate adds Codex's 12 events and Antigravity's 5"
check "$(shp 'print(all(all(g in json.load(open(p))["hooks"][ev] for ev, gs in s.builder_hooks(n)["hooks"].items() for g in gs) if n == "codex" else json.load(open(p))[s.AG_KEY] == s.builder_hooks(n)[s.AG_KEY] for n, p in s.harness_files()))')" True \
  "  builder trust entries are exactly the groups gate writes for both harnesses"
check "$(python3 -c 'import json,sys; h=json.load(open(sys.argv[1]))["hooks"]; ss=h["SessionStart"]; print(len(h), ss[0]["hooks"][0]["command"], ss[1]["hooks"][0]["command"].endswith("codex SessionStart"), ss[1]["hooks"][0]["command"].startswith("python3 \""), "matcher" in ss[1], h["PreToolUse"][0]["matcher"] == "", ss[1]["hooks"][0]["timeout"])' "$X/.codex/hooks.json")" \
  "12 orca codex True True False True 5" "  codex: Orca's group kept first, ours gated after it, matcher \"\" on tool events only, timeout 5"
check "$(python3 -c 'import json,sys; c=json.load(open(sys.argv[1])); e=c["sessionpipe"]; print(c["orca-status"]["Stop"][0]["command"], e["enabled"], e["PreToolUse"][0]["matcher"], e["PreToolUse"][0]["hooks"][0]["timeout"], e["Stop"][0]["command"].endswith("antigravity Stop"), e["Stop"][0]["timeout"])' "$X/.gemini/config/hooks.json")" \
  "orca ag True * 15 True 15" "  antigravity: Orca's key untouched, ours sessionpipe's own shape, gated, timeout 15"
mkdir -p "$X/cc/projects"
check "$(shp 'import pathlib; p = pathlib.Path("'"$X"'/cc/settings.json"); s.gate_file(p, False, s.seed_command()); h = json.load(open(p))["hooks"]; print(h["PreToolUse"][0]["hooks"][0]["timeout"], h["PermissionRequest"][0]["hooks"][0]["timeout"])')" \
  "5 130" "  claude-code: PreToolUse stays timeout 5, PermissionRequest 130"
rm -rf "$X/cc"
check "$(shp 'seed = s.seed_command(); print(*(len(s.gate_harness(n, p, False, seed)[0]) for n, p in s.harness_files()), s.counts(s.harness_survey("codex", json.load(open(s.harness_files()[0][1])))))')" \
  "0 0 {'gated': 12, 'ungated': 0, 'absent': 0}" "  a second gate changes nothing; every Codex event gated"
# Codex's /hooks lists a handler by its statusMessage, "Unnamed hook" without one (codex-agy-gaps, vendor-hooks-names)
check "$(python3 -c 'import json,sys; h=json.load(open(sys.argv[1]))["hooks"]; print(h["SessionStart"][1]["hooks"][0]["statusMessage"], "|", h["PreToolUse"][0]["hooks"][0]["statusMessage"], "|", "statusMessage" in h["SessionStart"][0]["hooks"][0])' "$X/.codex/hooks.json")" \
  "regatta sheep: sessionpipe SessionStart | regatta sheep: sessionpipe PreToolUse | False" \
  "  codex: each of our entries named for its event; Orca's left unnamed"
check "$(python3 -c 'import json,sys; c=json.load(open(sys.argv[1])); print(any("statusMessage" in h for gs in c["hooks"].values() for g in gs for h in g["hooks"]))' "$X/.claude/settings.json")" \
  "False" "  claude-code: no statusMessage (it would be a spinner line on every event)"
# entries written before the name: gate names each of ours, nothing else, and builder trust holds again; Orca's
# group and a foreign named handler (regatta's guards, in a group of its own and in one shared with ours) keep theirs
cp "$X/.codex/hooks.json" "$X/named.bak"
cat > "$X/unname.py" <<'PY'
import json, sys
p = sys.argv[1]; c = json.load(open(p)); h = c["hooks"]
for gs in h.values():
    for g in gs:
        for x in g["hooks"]:
            x.pop("statusMessage", None)
guard = {"type": "command", "command": 'python3 -I -c "import x" "/r/vendor_hook.py" codex guards', "timeout": 30,
         "statusMessage": "regatta guards: secrets, checkpoint, trailer"}
h["PreToolUse"].append({"matcher": "", "hooks": [dict(guard)]})
h["Stop"][0]["hooks"].insert(0, dict(guard, statusMessage="a hand name"))
json.dump(c, open(p, "w"))
PY
python3 "$X/unname.py" "$X/.codex/hooks.json"
check "$(shp 'f = s.harness_files()[0][1]; d = s.gate_file(f, True, s.seed_command(), "codex")[0]; print(len(d), "regatta sheep" in open(f).read())')" \
  "12 False" "  a dry run reports 12 to name and writes none"
check "$(shp 'f = s.harness_files()[0][1]; ch = s.gate_file(f, False, s.seed_command(), "codex")[0]; h = json.load(open(f))["hooks"]; print(len(ch), sorted(set(c.split()[0] for c in ch)), h["Stop"][0]["hooks"][0]["statusMessage"], "|", h["Stop"][0]["hooks"][1]["statusMessage"], "|", h["PreToolUse"][1]["hooks"][0]["statusMessage"], "|", "statusMessage" in h["SessionStart"][0]["hooks"][0])')" \
  "12 ['named'] a hand name | regatta sheep: sessionpipe Stop | regatta guards: secrets, checkpoint, trailer | False" \
  "  gate names our 12, and only ours: the guards' names and Orca's unnamed group untouched"
check "$(shp 'f = s.harness_files()[0][1]; c = json.load(open(f))["hooks"]; print(all(all(g in c[ev] for g in gs) for ev, gs in s.builder_hooks("codex")["hooks"].items() if ev != "Stop"), len(s.gate_file(f, False, s.seed_command(), "codex")[0]))')" \
  "True 0" "  …so builder trust holds again (bar Stop, the group shared by hand), and a second gate changes nothing"
python3 -c 'import json,sys; p=sys.argv[1]; c=json.load(open(p)); c["hooks"]["Stop"][0]["hooks"][1]["statusMessage"]="old"; json.dump(c,open(p,"w"))' "$X/.codex/hooks.json"
check "$(shp 'print(s.gate_file(s.harness_files()[0][1], False, s.seed_command(), "codex")[0])')" "['named Stop']" \
  "  a stale name on one of ours is named again"
cp "$X/named.bak" "$X/.codex/hooks.json"; rm -f "$X/named.bak" "$X/unname.py"
check "$(shp 't = s.hook_totals(); print(t[0], len(t[4]))')" "{'gated': 18, 'ungated': 0, 'absent': 13} 0" \
  "  check: the harness files count with the Claude dir, none dark"
# sessionpipe's own install writes them ungated (R1): gate puts the gate back in front
python3 -c 'import json,sys; p=sys.argv[1]; c=json.load(open(p)); h=c["sessionpipe"]["Stop"][0]; h["command"]=h["command"].split("\" ",1)[1]; json.dump(c,open(p,"w"))' "$X/.gemini/config/hooks.json"
check "$(shp 'print(s.hook_totals()[0]["ungated"], s.gate_harness("antigravity", s.harness_files()[1][1], False, None)[0], s.hook_totals()[0]["ungated"])')" \
  "1 ['gated Stop'] 0" "  an ungated Antigravity entry counts, and gate (no seed needed) gates it again"
printf '[hooks.state."%s:session_start:1:0"]\nenabled = true\ntrusted_hash = "sha256:x"\n\n[hooks.state."%s:stop:0:0"]\nenabled = true\n' \
  "$X/.codex/hooks.json" "$X/.codex/hooks.json" > "$X/.codex/config.toml"
check "$(shp 'print(s.codex_unreviewed(s.harness_files()[0][1]))')" "11" \
  "  codex_unreviewed: 11 of our 12 entries have no trusted_hash (Orca's entry is not ours)"
# an owner's `enabled: false` stays: hooked (not dark), and gate keeps it off
python3 -c 'import json,sys; p=sys.argv[1]; c=json.load(open(p)); c["sessionpipe"]["enabled"]=False; json.dump(c,open(p,"w"))' "$X/.gemini/config/hooks.json"
check "$(shp 'f = s.harness_files()[1][1]; print(len(s.hook_totals()[4]), s.gate_harness("antigravity", f, False, s.seed_command())[0], json.load(open(f))["sessionpipe"]["enabled"])')" \
  "0 [] False" "  a disabled Antigravity entry is hooked, not dark, and gate leaves it disabled"
# a notify sessionpipe's own install wrote runs ungated: counted, at the top level only
cp "$X/.codex/config.toml" "$X/toml.bak"
{ printf 'notify = ["%s", "codex", "notify"]\n\n' "$L"; cat "$X/toml.bak"; } > "$X/.codex/config.toml"
check "$(shp 'print(s.codex_notify(s.harness_files()[0][1]), s.hook_totals()[0]["ungated"])')" "True 1" \
  "  codex: sessionpipe in notify is one ungated entry"
{ printf 'notify = ["/x/SkyComputerUseClient", "turn-ended", "--previous-notify", "[\\"%s\\",\\"codex\\",\\"notify\\"]"]\n' "$L"; cat "$X/toml.bak"; } > "$X/.codex/config.toml"
check "$(shp 'print(s.codex_notify(s.harness_files()[0][1]))')" "True" "  …chained behind Computer Use's --previous-notify too"
{ cat "$X/toml.bak"; printf '\n[x]\nnotify = ["%s", "codex", "notify"]\n' "$L"; } > "$X/.codex/config.toml"
check "$(shp 'print(s.codex_notify(s.harness_files()[0][1]))')" "False" "  …but not inside a [table], where Codex never reads it"
cp "$X/toml.bak" "$X/.codex/config.toml"
# Gemini CLI: gate never writes it, so any sessionpipe entry there is ungated (a bare install's)
printf '{"hooks": {"AfterAgent": [{"hooks": [{"type": "command", "command": "\\"%s\\" gemini-cli AfterAgent"}]}]}}\n' "$L" > "$X/.gemini/settings.json"
check "$(shp 'print(s.gemini_cli_ungated(), s.hook_totals()[0]["ungated"])')" "1 1" "  gemini-cli: a sessionpipe entry in its settings counts ungated"
# agy's home is vendor-hooks' rule (agy-linux-host): on Linux the home folder's .gemini whatever GEMINI_CLI_HOME says
# (agy ignores it there), elsewhere the variable's folder; Gemini CLI's settings.json follows the variable everywhere
mkdir -p "$T/ag-named/config"
case "$(uname -s)" in Linux) agw="$X/.gemini" ;; *) agw="$T/ag-named" ;; esac
check "$(GEMINI_CLI_HOME="$T/ag-named" shp 'print(s.gemini_home(), dict(s.harness_files())["antigravity"].parent.parent, s.gemini_cli_file().parent, s.gemini_cli_ungated())')" \
  "$agw $agw $T/ag-named 0" \
  "  agy's home: GEMINI_CLI_HOME read on a Mac, the home folder's .gemini on Linux; Gemini CLI's settings follow the variable"
cp "$X/.gemini/settings.json" "$T/ag-named/settings.json"
check "$(GEMINI_CLI_HOME="$T/ag-named" shp 'print(s.gemini_cli_ungated())')" "1" "  …so a bare install's ungated Gemini CLI entry there is counted on every system"
rm "$X/.gemini/settings.json"
# a sessionpipe that moved (a reinstall elsewhere): Claude Code's entry, the seed, names the new launcher, and the
# harness files' entries move onto it, so builder_hooks (the seed's) still matches what gate wrote (builder-reporting)
L2="$X/moved/sessionpipe-hook"; mkdir -p "$X/moved"; printf '#!/bin/sh\n' > "$L2"; chmod +x "$L2"
cp "$X/.claude/settings.json" "$X/settings.bak"; cp "$X/.codex/hooks.json" "$X/codex.bak"; cp "$X/.gemini/config/hooks.json" "$X/ag.bak"
python3 -c 'import json,sys; p=sys.argv[1]; c=json.load(open(p)); c["sessionpipe"]["enabled"]=True; json.dump(c,open(p,"w"))' "$X/.gemini/config/hooks.json"
printf '{"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "python3 \\"%s\\" \\"%s\\" claude-code Stop"}]}]}}\n' "$G" "$L2" > "$X/.claude/settings.json"
check "$(shp 'seed = s.seed_command(); r = [s.gate_harness(n, p, False, seed)[0] for n, p in s.harness_files()]; print(len(r[0]), r[0][0].split()[0], len(r[1]), r[1][0].split()[0])')" \
  "12 moved 5 rewrote" "  a moved seed: Codex's 12 entries move onto it, Antigravity's entry is rewritten on it"
check "$(shp 'print(all(all(g in json.load(open(p))["hooks"][ev] for ev, gs in s.builder_hooks(n)["hooks"].items() for g in gs) if n == "codex" else json.load(open(p))[s.AG_KEY] == s.builder_hooks(n)[s.AG_KEY] for n, p in s.harness_files()), "'"$L"'" in open(s.harness_files()[0][1]).read() + open(s.harness_files()[1][1]).read())')" \
  "True False" "  …so builder trust still holds, and no entry keeps the old launcher"
check "$(shp 'seed = s.seed_command(); print(*(len(s.gate_harness(n, p, False, seed)[0]) for n, p in s.harness_files()))')" "0 0" \
  "  …and a second gate changes nothing"
# …only sessionpipe's own commands move: regatta's guard in a group it shares with one (a hand edit, another writer)
# comes through byte for byte, though its tail reads `codex guards`; and an entry at an old base moves even where the
# file's first entry already sits at the seed (the build review of builder-reporting, round 1)
mkdir -p "$X/shared"
cat > "$X/shared.py" <<'PY'
import json, sys
f, gate, old, new = sys.argv[1:]
guard = 'python3 -I -c "import x" "/r/modules/lighthouse/hooks/vendor_hook.py" codex guards'
sp = lambda base, ev: 'python3 "%s" "%s" codex %s' % (gate, base, ev)
json.dump({"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": sp(new, "SessionStart")}]}],
                     "PreToolUse": [{"matcher": "", "hooks": [{"type": "command", "command": guard},
                                                              {"type": "command", "command": sp(old, "PreToolUse")}]}]}},
          open(f, "w"))
print(guard)
PY
GUARD=$(python3 "$X/shared.py" "$X/shared/hooks.json" "$G" "$L" "$L2")
check "$(shp 'import pathlib; f = pathlib.Path("'"$X"'/shared/hooks.json"); ch = s.gate_file(f, False, s.seed_command(), "codex")[0]; h = json.load(open(f))["hooks"]["PreToolUse"][0]["hooks"]; print(ch.count("moved PreToolUse"), h[0]["command"] == """'"$GUARD"'""", h[1]["command"].endswith("'"$L2"'\" codex PreToolUse"), "'"$L"'" in open(f).read())')" \
  "1 True True False" "  a group shared with regatta's guard: the guard kept byte for byte, only sessionpipe's entry moved, from the second entry on"
rm -rf "$X/shared" "$X/shared.py"
cp "$X/settings.bak" "$X/.claude/settings.json"; cp "$X/codex.bak" "$X/.codex/hooks.json"; cp "$X/ag.bak" "$X/.gemini/config/hooks.json"
rm -rf "$X/moved" "$X/settings.bak" "$X/codex.bak" "$X/ag.bak"
mkdir -p "$X/odd"; printf '{"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "\\"%s\\" gemini-cli Stop"}]}]}}\n' "$L" > "$X/odd/hooks.json"
check "$(shp 'import pathlib
try: s.gate_file(pathlib.Path("'"$X"'/odd/hooks.json"), True, None, "codex")
except s.Refused as e: print("refused:", str(e).split(" —")[0])')" "refused: no sessionpipe command of codex's or Claude Code's to copy" \
  "  nothing to copy a command from: refused, not a crash"
mkdir -p "$X/state/outbox/codex" "$X/state/outbox/antigravity"
printf '{"session":{"id":"c1","cwd":"%s"}}\n' "$P/know" > "$X/state/outbox/codex/c1.jsonl"
printf '{"session":{"id":"a1","cwd":"%s"}}\n' "$P/open" > "$X/state/outbox/antigravity/a1.jsonl"
check "$(shp 'print([k for k, _ in s.private_sessions()], s.split_key("codex:c1"), s.split_key("abc-1"))')" \
  "['codex:c1'] ('codex', 'c1') ('claude-code', 'abc-1')" \
  "  forget-private: a Codex session in a confidential repo found, forgotten by its harness"
allreg all
check "$(shp 'import contextlib, io
s.board_sessions = lambda: [dict(cwd="'"$P"'/know")]
with contextlib.redirect_stdout(io.StringIO()): result = s.cmd_audit()
print(s.private_sessions(), result)')" "[] 0" "all: forget-private and audit treat the session as open"
allreg pages
check "$(shp 'print([k for k, _ in s.private_sessions()])')" "['codex:c1']" "pages: forget-private still finds the confidential session"
# A status scope's Claude Code session is sent as status by the gate: forget-private keeps an outbox of status
# alone and forgets one that holds more (a transcript sent before the status road); audit counts it, no hit.
mkdir -p "$X/state/outbox/claude-code"
printf '{"type":"session.started","session":{"id":"k1","cwd":"%s","title":"t"},"data":{"source":"startup"}}\n{"type":"turn.started","session":{"id":"k1"},"data":{"turn_id":"p1"}}\n{"type":"attention.needed","session":{"id":"k1"},"data":{"attention_id":"n1","kind":"idle"}}\n{"type":"turn.ended","session":{"id":"k1"},"data":{"turn_id":"p1","reason":"stop"}}\n' "$P/know" \
  > "$X/state/outbox/claude-code/k1.jsonl"
printf '{"type":"session.started","session":{"id":"k2","cwd":"%s"},"data":{"source":"startup"}}\n{"type":"turn.transcript","session":{"id":"k2"},"data":{"user":"u","assistant":"a"}}\n' "$P/know" \
  > "$X/state/outbox/claude-code/k2.jsonl"
printf '{"type":"session.started","session":{"id":"k3","cwd":"%s"},"data":{"source":"startup"}}\n{"type":"turn.started","session":{"id":"k3"},"data":{"turn_id":"p1","prompt_chars":12}}\n' "$P/know" \
  > "$X/state/outbox/claude-code/k3.jsonl"
check "$(shp 'import contextlib, io
s.board_sessions = lambda: [dict(source="claude-code", cwd="'"$P"'/know"), dict(source="claude-code", cwd="'"$P"'/open")]
out = io.StringIO()
with contextlib.redirect_stdout(out): result = s.cmd_audit()
print(sorted(k for k, _ in s.private_sessions()), result, "1 of a status scope" in out.getvalue())')" \
  "['codex:c1', 'k2', 'k3'] 0 True" \
  "pages (status): forget-private keeps a status-only outbox, forgets a transcript or a prompt's size; audit counts, no hit"
check "$(shp 'import contextlib, io
s.board_sessions = lambda: [dict(source="codex", cwd="'"$P"'/know"), dict(source="antigravity", cwd="'"$P"'/know"), dict(source="claude-code", cwd="'"$P"'/know")]
out = io.StringIO()
with contextlib.redirect_stdout(out): result = s.cmd_audit()
t = out.getvalue()
print(result, t.count("PRIVATE on the board: codex:") + t.count("PRIVATE on the board: antigravity:"), "1 of a status scope" in t)')" \
  "1 2 True" "  …but a Codex or Antigravity row of a status scope is a hit (no status road: it leaked)"
allreg invalid
check "$(shp 'import contextlib, io
s.board_sessions = lambda: [dict(cwd="'"$P"'/know")]
with contextlib.redirect_stdout(io.StringIO()): result = s.cmd_audit()
print(sorted(k for k, _ in s.private_sessions()), result)')" "['codex:c1', 'k1', 'k2', 'k3'] 1" \
  "an invalid block (dark): forget-private forgets even a status-only outbox, and audit hits"
rm -rf "$X/state/outbox/claude-code"
allreg pages
# A registry `guarded` that is no list of strings leaves the sessions policy unread: check fails naming it, and
# forget-private and audit refuse rather than read the closed scope's session as open (the fix round's D1-A, 2026-11-17).
python3 -c 'import json, sys
r = json.load(open(sys.argv[1])); r["guarded"] = [1]; json.dump(r, open(sys.argv[2], "w"))' "$REGATTA_CONFIG/wharf/repos.json" "$T/g1.json"
check "$(CLAUDE_REPOS_JSON="$T/g1.json" shp 'import contextlib, io
s.board_sessions = lambda: [dict(cwd="'"$P"'/know")]
out = io.StringIO()
with contextlib.redirect_stdout(out): rc = (s.cmd_check(), s.cmd_forget(False), s.cmd_forget(True), s.cmd_audit())
t = out.getvalue()
print(s.policy_unread(), rc, "private policy UNREAD" in t.splitlines()[0], t.count("refused: the private policy does not read"),
      "  outbox: the private policy does not read" in t, "board:" in t)')" \
  "True (1, 1, 1, 1) True 3 True False" \
  "guarded [1]: check fails naming the unread policy; forget-private (and its dry run) and audit refuse, the board unread"
check "$(ls "$X/state/outbox/codex")" "c1.jsonl" "  …and the confidential session's outbox file is left for a forget once the policy reads"
check "$(CLAUDE_REPOS_JSON="$T/g1.json" shp 'import contextlib, io
s.ensure_sink = lambda dry: "sink: would be added"
out = io.StringIO()
with contextlib.redirect_stdout(out): rc = s.cmd_gate(True, False, False)
t = out.getvalue()
print(rc, "would be added" in t, "sink: not written — the private policy does not read" in t)')" "1 False True" \
  "  …and gate --dry previews no sink the real gate refuses, saying why"
# A core from before read_registry (2026-10-22 to -24: confidential_roots and registry_unreadable only) keeps
# main's road: every closed scope fenced on both roads, an unreadable registry unread (the fix round's build review).
cat > "$T/oldcore.py" <<'PY'
import sys, types
from pathlib import Path
sys.path.insert(0, sys.argv[1])
torn = sys.argv[3] == "torn"
m = types.ModuleType("common")
m.PROJECTS = Path(sys.argv[2])
m.confidential_roots = lambda path=None: [m.PROJECTS / "know"]
m.registry_unreadable = lambda path=None: torn
m.config_line = lambda key: None
sys.modules["common"] = m
import sheep_gate as g
if torn:
    print(g.confidential_roots(True), g.confidential_roots())
else:
    print(g.confidential_roots(True) == (m.PROJECTS / "know",), g.private_reason(cwd=sys.argv[2] + "/know", sessions=True) is not None)
PY
check "$(python3 "$T/oldcore.py" "$H" "$P" ok) $(python3 "$T/oldcore.py" "$H" "$P" torn)" "True True None None" \
  "a core without read_registry: its closed scopes stay fenced, a torn registry reads unread"

# A stand-in for sessionpipe 0.5.0: each instance has facts with a per-session line
# cursor, and Stop/Interrupt/SessionEnd read every transcript line after it (worker.js).
# It validates the harness/event/identity it consumes; no real sender or HOME is used.
# These cases are the full drop's lasting fence, so `know`'s scope carries a block that does not read (a
# dark scope: nothing leaves); a status scope's cursor cases follow them.
reg true
sed 's/"confidential": true}/"confidential": true, "sheep": {"publish": "none", "team": "crew"}}/' \
  "$(cfg_own wharf/repos.json)" > "$T/dark.json" && cp "$T/dark.json" "$(cfg_own wharf/repos.json)"
cat > "$T/pipe.js" <<'JS'
// Identity and filename spelling from sessionpipe 0.5.0's worker.js, in its own
// language: a Python copy would hide differences in JS truthiness and UTF-16.
const fs = require('node:fs'), path = require('node:path'), assert = require('node:assert');
const [name, event] = process.argv.slice(2);
assert(['claude-code', 'codex', 'antigravity'].includes(name));
assert(['Stop', 'Interrupt', 'SessionEnd', 'PreToolUse', 'UserPromptSubmit', 'SessionStart'].includes(event));
const s = JSON.parse(fs.readFileSync(0, 'utf8'));
const id = name === 'antigravity' ? s.conversationId ?? s.session_id ?? s.sessionId
         : name === 'claude-code' ? s.session_id ?? s.sessionId : s.session_id;
if (!id) process.exit(0);
const state = process.env.SESSIONPIPE_STATE;
fs.mkdirSync(state, {recursive: true});
fs.appendFileSync(path.join(state, 'calls'), event + '\n');
if (!['Stop', 'Interrupt', 'SessionEnd'].includes(event)) process.exit(0);
const safeId = (s) => String(s).replace(/[^A-Za-z0-9_.-]/g, '_').slice(0, 160);
// fromHook sets a transcript only from a string transcript_path, and runJob reads turns only from one: an end that
// names no file reads none, whatever cursor is kept (worker.js, 0.5.0 and 0.22.0).
if (typeof s.transcript_path !== 'string') {
  fs.mkdirSync(path.join(state, 'outbox'), {recursive: true});   // shared with the end's private view, as jobs is not
  fs.appendFileSync(path.join(state, 'outbox', 'ends'), JSON.stringify({name, event, payload: s}) + '\n');
  process.exit(0);
}
const facts = path.join(state, 'facts', safeId(name), safeId(id) + '.json');
fs.mkdirSync(path.dirname(facts), {recursive: true});
const cur = fs.existsSync(facts) ? JSON.parse(fs.readFileSync(facts, 'utf8')) : {};
const lines = fs.readFileSync(s.transcript_path, 'utf8').trimEnd().split('\n');
fs.appendFileSync(path.join(state, 'sent'), lines.slice(Number(cur.transcript_line) || 0).map(l => l + '\n').join(''));
fs.writeFileSync(facts, JSON.stringify({transcript_line: lines.length}));
JS
cat > "$T/cursor.py" <<'PY'
import hashlib, importlib.util, json, os, shutil, stat, subprocess, sys
from pathlib import Path
t, hooks, projects = map(Path, sys.argv[1:])
env = dict(os.environ, SESSIONPIPE_STATE=str(t / "instance-a"))
registry = Path(env["REGATTA_CONFIG"]) / "wharf/repos.json"
good = registry.read_text()
failures = 0
node = shutil.which("node")
assert node, "sessionpipe requires Node"
def check(ok, label):
    global failures
    print(("  ok   " if ok else "  FAIL ") + label, flush=True)
    failures += not ok
def send(sid, cwd="open", event="Stop", text=None, name="claude-code", field="session_id", transcript=None):
    transcript = transcript or t / (str(sid) + ".jsonl")
    if text is not None:
        with transcript.open("a") as f:
            f.write(text + "\n")
    payload = {field: sid, "cwd": str(projects / cwd), "transcript_path": str(transcript)}
    if name == "antigravity":
        payload["workspacePaths"] = [str(projects / cwd)]
    for home in (t / "state", Path(env["HOME"]) / ".local/state"):   # the second: a relative XDG_STATE_HOME's
        for rec in (home / "regatta/sheep-sent").glob("*.json"):
            os.utime(rec, (0, 0))   # long settled, so a fence's end goes at once (sheep_row.sh has the wait)
    p = subprocess.run([sys.executable, str(hooks / "sheep_gate.py"), node,
                        str(t / "pipe.js"), name, event], input=json.dumps(payload).encode(),
                       env=env, cwd=projects / cwd, capture_output=True)
    check(p.returncode == 0 and not p.stderr and p.stdout == b"",
          str(sid) + ": hook succeeds with expected stdout and no stub errors")
def sent():
    return "".join(p.read_text() for p in sorted(t.glob("instance-*/sent")))

# Reproduce the cursor leak directly against the stand-in: dropping an event alone
# leaves transcript_line behind, so the next allowed Stop sends the dropped turn too.
repro_tx = t / "repro.jsonl"
repro_tx.write_text("open-turn-1\n")
subprocess.run([node, str(t / "pipe.js"), "claude-code", "Stop"],
               input=json.dumps(dict(session_id="repro", cwd=str(projects / "open"),
                                     transcript_path=str(repro_tx))).encode(), env=env, check=True)
with repro_tx.open("a") as f:
    f.write("dropped-confidential-turn\nopen-turn-2\n")
subprocess.run([node, str(t / "pipe.js"), "claude-code", "Stop"],
               input=json.dumps(dict(session_id="repro", cwd=str(projects / "open"),
                                     transcript_path=str(repro_tx))).encode(), env=env, check=True)
def marked(store, sid):
    return (Path(env["XDG_STATE_HOME"]) / "regatta" / store / hashlib.sha256(("claude-code/" + sid).encode()).hexdigest()).is_dir()
def ends():
    return [json.loads(l) for p in sorted(t.glob("instance-*/outbox/ends")) for l in p.read_text().splitlines()]
check(sent() == "open-turn-1\ndropped-confidential-turn\nopen-turn-2\n",
      "stand-in reproduces the cursor leak when an intermediate turn's event was dropped alone")
before = sent()

send("cross", text="open-before")
send("cross", "know", "PreToolUse", "confidential-turn")
send("cross", text="open-after")
check(sent() == before + "open-before\n", "open -> confidential -> open never replays dropped turns")
before = sent()
send("clean", text="clean-one")
send("clean", text="clean-two")
check(sent() == before + "clean-one\nclean-two\n", "a never-dropped session sends every turn once")

before = sent()
registry.write_text('{"scopes":')
send("torn", text="unreadable-registry-turn")
check(sent() == before, "a torn registry drops everything")
registry.write_text(good)
send("torn", text="repaired-registry-turn")
check(sent() == before + "unreadable-registry-turn\nrepaired-registry-turn\n",
      "B: registry repair sends the next event; cursor replay during the gap is accepted")

before = sent()
cfg = Path(env["REGATTA_CONFIG"]) / "regatta"
guarded = cfg / "guarded"
guarded_text = guarded.read_text()
guarded.unlink()
guarded.mkdir()   # unreadable as text, even for root
(cfg / "overlay").write_text(str(t / "overlay"))
send("guarded-unread", text="guarded-unreadable-turn")
check(sent() == before, "an unreadable guarded key drops the event")
guarded.rmdir()
guarded.write_text(guarded_text)
(cfg / "overlay").unlink()
send("guarded-unread", text="guarded-repaired-turn")
check(sent() == before + "guarded-unreadable-turn\nguarded-repaired-turn\n",
      "B: repairing guarded sends the next event without a lasting marker")

before = sent()
(cfg / "overlay").write_text(str(t / "incomplete-overlay"))
send("core-unread", text="core-unreadable-turn")
check(sent() == before, "a core import failure drops the event")
(cfg / "overlay").unlink()
send("core-unread", text="core-repaired-turn")
check(sent() == before + "core-unreadable-turn\ncore-repaired-turn\n",
      "B: a repaired core sends the next event without a lasting marker")
before = sent()

env["SESSIONPIPE_STATE"] = str(t / "instance-b")
env["SESSIONPIPE_CONFIG"] = str(t / "second-config.json")
send("cross", event="SessionEnd", text="end-after-switch")
check(sent() == before, "a second instance cannot replay the session at SessionEnd")
registry.write_text(good.replace('"confidential": true', '"confidential": false'))
send("cross", event="SessionStart")
send("cross", text="scope-now-open")
check(sent() == before, "resume and a scope switch to open keep the old session fenced")
send("new-open", "know", text="new-session-in-open-scope")
check(sent() == before + "new-session-in-open-scope\n", "a new session follows the current scope flag")
registry.write_text(good)
before = sent()
send("new-open", "know", text="scope-private-again")
registry.write_text(good.replace('"confidential": true', '"confidential": false'))
send("new-open", "know", text="scope-open-again")
check(sent() == before, "switching the scope private and back cannot replay the private interval")
registry.write_text(good)
for name, field in (("codex", "session_id"), ("antigravity", "conversationId"),
                    ("antigravity", "sessionId"), ("claude-code", "sessionId")):
    sid = name + "-" + field
    before = sent()
    send(sid, text="before-" + sid, name=name, field=field)
    check(sent() == before + "before-" + sid + "\n", name + ": an open Stop with " + field + " is sent")
    before = sent()
    send(sid, "know", "PreToolUse", "private-" + sid, name, field)
    send(sid, text="after-" + sid, name=name, field=field)
    check(sent() == before, name + ": dropped session remains fenced with " + field)

# A tool event may be dropped for its text while the session stays in an open cwd.
# No transcript field is needed to remember the denial; it may not exist yet.
before = sent()
payload = dict(session_id="text-drop", cwd=str(projects / "open"),
               tool_input=dict(file_path=str(projects / "know" / "notes.md")))
subprocess.run([sys.executable, str(hooks / "sheep_gate.py"), node,
                str(t / "pipe.js"), "claude-code", "PreToolUse"],
               input=json.dumps(payload).encode(), env=env, cwd=projects / "open", check=True)
send("text-drop", text="turn-after-private-tool")
check("turn-after-private-tool" not in sent() and marked("sheep-cut", "text-drop") and not marked("sheep-gate", "text-drop"),
      "a private path in the text alone, with no transcript named: the later Stop sends no turn, and the session is not dark")
before = sent()

# Marker contents are never parsed: even a damaged entry is a denial. The store
# itself failing to open also denies, and restoring it keeps earlier denials.
root = Path(env["XDG_STATE_HOME"]) / "regatta/sheep-gate"
marker = root / hashlib.sha256(b"claude-code/cross").hexdigest()
marker.rmdir()
marker.symlink_to(root / "absent")
send("cross", text="damaged-marker")
check(sent() == before, "a dangling marker still denies the session")
saved = root.with_name("saved-gate")
root.rename(saved)
root.write_text("not a directory")
send("unavailable", text="gate-store-unavailable")
check(sent() == before, "an unavailable gate store fails closed")
root.unlink()
root.symlink_to(saved)
send("symlink-store", text="gate-store-symlink")
check(sent() == before, "a symlinked gate store fails closed")
root.unlink()
saved.rename(root)
send("cross", text="store-restored")
check(sent() == before, "restoring the store preserves an existing denial")
send("codex-int", text="before-int", name="codex")
check(sent() == before + "before-int\n", "codex Interrupt case: the initial open Stop is sent")
before = sent()
send("codex-int", "know", "PreToolUse", "private-int", "codex")
send("codex-int", event="Interrupt", text="after-int", name="codex")
check(sent() == before, "codex: Interrupt on a dropped session cannot replay private turns")
for bad_id in ({}, [], 123, True):
    send(bad_id, "know", "PreToolUse", "private-nonstring", transcript=t / "nonstring.jsonl")
    send(bad_id, text="public-nonstring", transcript=t / "nonstring.jsonl")
check(sent() == before, "non-string session ids (truthy in JS) are dropped")
send("readonly", text="before-readonly")
check(sent() == before + "before-readonly\n", "read-only case: the initial open Stop is sent")
before = sent()
root.chmod(0o500)
send("readonly", "know", "PreToolUse", "private-readonly")
root.chmod(0o700)
send("readonly", text="public-readonly")
check(sent() == before, "a drop in a read-only store stays fenced after mode 0700 is restored")
check((root / hashlib.sha256(b"claude-code/readonly").hexdigest()).is_dir(),
      "the read-only store was repaired and the verified drop recorded")
send("same_fact", text="before-alias")
check(sent() == before + "before-alias\n", "alias case: the initial open Stop is sent")
before = sent()
send("same:fact", "know", "PreToolUse", "private-alias")
send("same_fact", text="public-alias")
check(sent() == before, "ids sharing a sessionpipe facts filename share a denial")

# Case-insensitive filesystems also alias safe ids that differ only in case.
# Use one explicit transcript so this replay regression runs on Linux as well.
for name, field in (("claude-code", "session_id"), ("claude-code", "sessionId"),
                    ("codex", "session_id"), ("antigravity", "conversationId"),
                    ("antigravity", "session_id"), ("antigravity", "sessionId")):
    for private_id, alias in (("ABC", "abc"), ("def", "DEF")):
        prefix = name + "-" + field + "-case-"
        private_id, alias = prefix + private_id, prefix + alias
        transcript = t / (alias + ".jsonl")
        before = sent()
        send(alias, text="before-case-alias", name=name, field=field, transcript=transcript)
        check(sent() == before + "before-case-alias\n", name + ": the initial case-alias Stop is sent")
        before = sent()
        send(private_id, "know", "PreToolUse", "private-case-alias", name, field, transcript)
        for event in ("Stop", "SessionEnd"):
            send(alias, event=event, text="after-case-alias", name=name, field=field, transcript=transcript)
            check(sent() == before, name + ": " + event + " with a case alias cannot replay private turns (" + field + ")")

before = sent()
for private_id, alias in (("astral😀", "astral__"), ("u" * 159 + "😀", "u" * 159 + "_")):
    send(alias, text="before-unicode-alias")
    check(sent() == before + "before-unicode-alias\n", "Unicode alias: the initial open Stop is sent")
    before = sent()
    send(private_id, "know", "PreToolUse", "private-unicode")
    send(alias, text="public-unicode")
    check(sent() == before, "UTF-16 replacements and truncation share sessionpipe's marker")

# XDG's relative values must not make the marker store depend on the process cwd.
env["XDG_STATE_HOME"] = "relative-state"
send("relative-state", text="before-relative-state")
check(sent() == before + "before-relative-state\n", "relative XDG: the initial open Stop is sent")
before = sent()
send("relative-state", "know", "PreToolUse", "private-relative-state")
send("relative-state", text="after-relative-state")
check(sent() == before, "a relative XDG value uses the home fallback for the lasting denial")
check((Path(env["HOME"]) / ".local/state/regatta/sheep-gate" /
       hashlib.sha256(b"claude-code/relative-state").hexdigest()).is_dir(), "relative XDG marker is at the home fallback")
env["XDG_STATE_HOME"] = str(t / "state")

send("prefix", text="before-prefix")
check(sent() == before + "before-prefix\n", "prefix case: the initial open Stop is sent")
before = sent()
payload = dict(session_id="prefix", cwd=str(projects / "open"),
               tool_input=dict(command="cat " + str(projects / "knowledge-base" / "notes.md")))
subprocess.run([sys.executable, str(hooks / "sheep_gate.py"), node, str(t / "pipe.js"), "claude-code", "PreToolUse"],
               input=json.dumps(payload).encode(), env=env, cwd=projects / "open", check=True)
send("prefix", text="after-prefix")
check(sent() == before + "after-prefix\n", "a sibling path named in a tool input with the confidential root as a prefix does not fence a session")

# A root named only as a prefix (`know.`, `know-wt/…`, a Codex cwd `know-topic`) is main's
# substring denial: that event is dropped, with no lasting marker.
def calls():
    return "".join(p.read_text() for p in sorted(t.glob("instance-*/calls")))
for tag, text in (("wt", "cat " + str(projects / "know-wt" / "secret.md")),
                  ("dot", "see " + str(projects / "know") + "."),
                  ("bak", "cat " + str(projects / "know.bak" / "notes.md")),
                  ("tilde", "see ~/" + str((projects / "know").relative_to(Path(env["HOME"]))) + ".")):
    sid = "loose-" + tag
    payload = dict(session_id=sid, cwd=str(projects / "open"), tool_input=dict(command=text))
    c0 = calls()
    subprocess.run([sys.executable, str(hooks / "sheep_gate.py"), node, str(t / "pipe.js"), "claude-code", "PreToolUse"],
                   input=json.dumps(payload).encode(), env=env, cwd=projects / "open", check=True)
    check(calls() == c0, tag + ": a prefix-only name drops the event, as main did")
    check(not (root / hashlib.sha256(("claude-code/" + sid).encode()).hexdigest()).exists(),
          tag + ": a prefix-only name leaves no lasting marker")
before = sent()
(projects / "know-topic").mkdir(exist_ok=True)
c0 = calls()
send("codex-know-topic", "know-topic", text="codex-outside-worktree", name="codex")
check(sent() == before and calls() == c0, "codex: a cwd named <root>-<topic> is dropped, as main did")

# Check policy exceptions and the fast path independently of the sender stub.
spec = importlib.util.spec_from_file_location("gate", hooks / "sheep_gate.py")
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
def unread(*args):
    reads.append(True)
    raise OSError("policy read failed")
reads = []
policy = g.confidential_roots
g.confidential_roots = unread
g.main(["unused", "claude-code", "Stop"], json.dumps(dict(session_id="cross")).encode())
check(not reads, "an existing marker is checked before a broken policy")
g.main(["unused", "claude-code", "Stop"], json.dumps(dict(session_id="policy-exception")).encode())
check(not (root / hashlib.sha256(b"claude-code/policy-exception").hexdigest()).exists(),
      "a policy exception leaves no lasting marker")
g.confidential_roots = policy
send("policy-exception", text="after-policy-exception")
check(sent() == before + "after-policy-exception\n", "the event after a policy exception is sent")

payload = dict(session_id="concurrent-drop", cwd=str(projects / "open"))
recorded = []
def fence_during_policy(raw, sessions=False):
    g.session_dropped("claude-code", payload, True)
    recorded.append(True)
    return None
text_reason = g._text_reason
g._text_reason = fence_during_policy
check(g.confidential_roots() is not None, "the concurrent-drop case starts with readable policy")
forwarded = []
class Sender:
    def __init__(self, argv, *args, **kwargs):
        forwarded.append(argv[-1])
    def communicate(self, raw):
        if forwarded[-1] == "PreToolUse":
            g.session_dropped("codex", codex_payload, True)
popen = g.subprocess.Popen
g.subprocess.Popen = Sender
try:
    g.main(["unused", "claude-code", "Stop"], json.dumps(payload).encode())
    check(recorded and not forwarded, "a denial recorded during policy evaluation is rechecked before forwarding")
    g._text_reason = text_reason
    codex_payload = dict(session_id="concurrent-codex", turn_id="t1", cwd=str(projects / "open"))
    g.main(["unused", "codex", "PreToolUse"], json.dumps(codex_payload).encode())
    check(forwarded == ["PreToolUse"],
          "a denial recorded while PreToolUse sends blocks Codex's synthetic UserPromptSubmit")
finally:
    g.subprocess.Popen = popen
    g._text_reason = text_reason

# A store that does not exist and cannot be made holds no marker: open sessions still send.
locked = t / "locked-state"
locked.mkdir()
locked.chmod(0o500)
env["XDG_STATE_HOME"] = str(locked)
before = sent()
send("no-store", text="open-without-store")
check(os.geteuid() == 0 or sent() == before + "open-without-store\n",
      "a store that cannot be created does not silence an open session")
locked.chmod(0o700)
# A file in the store's path makes the store impossible: no marker, open sessions send.
(t / "state-file").write_text("not a directory")
env["XDG_STATE_HOME"] = str(t / "state-file")
before = sent()
send("file-in-path", text="open-file-in-path")
check(sent() == before + "open-file-in-path\n", "a file in the store's path does not silence an open session")
env["XDG_STATE_HOME"] = str(t / "state")
# The owner's store at 0600 is repaired on read: open sessions send, fences still hold.
root.chmod(0o600)
before = sent()
send("unsearchable", text="open-unsearchable")
check(sent() == before + "open-unsearchable\n", "an unsearchable owner store is repaired and does not silence an open session")
check(os.geteuid() == 0 or stat.S_IMODE(root.stat().st_mode) & 0o700 == 0o700, "the unsearchable store's owner mode is repaired")
send("cross", text="cross-after-repair")
check(sent() == before + "open-unsearchable\n", "the repaired store keeps an existing denial")
# Every end the fences above sent (sheep_row.sh reads one through the adapters): text-free, and one per session.
rows = ends()
check(len(rows) > 5 and all(set(r["payload"]) <= {"session_id", "sessionId", "conversationId", "cwd", "hook_event_name",
                                                  "workspacePaths"} and "know" not in json.dumps(r) for r in rows),
      "each fence of a session that had sent an event sends an end with its id and open folder alone")
ids = [json.dumps([r["name"]] + [v for k, v in r["payload"].items() if k.endswith("Id") or k == "session_id"]) for r in rows]
check(len(ids) == len(set(ids)), "  never two for one session")
sys.exit(bool(failures))
PY
python3 "$T/cursor.py" "$T" "$H" "$P" || fails=$((fails+1))

# sessionpipe 0.5.0's Codex adapter accepts these hook names, not `heartbeat` or
# `attention.cleared`. A peer stub must validate its argv (AGENTS.md, Traps).
export SP_LOG="$T/sp.jsonl"
cat > "$T/sessionpipe-hook" <<'PY'
#!/usr/bin/env python3
import json, os, sys
allowed = {
    "codex": {"SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PermissionRequest",
              "Stop", "Interrupt", "SubagentStart", "SubagentStop", "PreCompact", "PostCompact", "SessionEnd"},
    "claude-code": {"PreToolUse", "PostToolUse", "PermissionRequest"},
    "antigravity": {"PreToolUse", "PostToolUse"},
}
if len(sys.argv) != 3 or sys.argv[2] not in allowed.get(sys.argv[1], set()):
    with open(os.environ["SP_LOG"], "a") as f:
        f.write(json.dumps({"bad_argv": sys.argv[1:]}) + "\n")
    sys.exit(2)
raw = sys.stdin.read()
with open(os.environ["SP_LOG"], "a") as f:
    f.write(json.dumps({"harness": sys.argv[1], "event": sys.argv[2], "payload": json.loads(raw), "raw": raw}) + "\n")
if sys.argv[2] == "PermissionRequest":
    print('{"fixture":"permission answer"}')
elif sys.argv[2] == "UserPromptSubmit":
    print("activity output must be discarded")
PY
chmod +x "$T/sessionpipe-hook"
export XDG_STATE_HOME="$T/state"
sp_run() {   # the hook's stdout is kept too: telemetry must never answer an approval
  : > "$SP_LOG"
  [ -n "${KEEP_BEATS:-}" ] || rm -rf "$T/state/keel"              # each case starts unthrottled
  # and unfenced, with nothing sent before it, unless testing persistence
  [ -n "${KEEP_GATES:-}" ] || rm -rf "$T/state/regatta/sheep-gate" "$T/state/regatta/sheep-sent"
  # its last sent event long settled: a fence's end goes at once, not from a child SETTLE_S on (sheep_row.sh has that)
  [ ! -d "$T/state/regatta/sheep-sent" ] || find "$T/state/regatta/sheep-sent" -type f -exec touch -t 202601010000 {} +
  printf '%s' "$3" | (cd "$P/open" && python3 "$H/sheep_gate.py" "$T/sessionpipe-hook" "$1" "$2") > "$T/sp.stdout"
  python3 -c 'import json,sys; print(" ".join(x.get("event", "BAD_ARGV") for x in map(json.loads, open(sys.argv[1]))))' "$SP_LOG"
}
sp_payload() {
  printf '{"session_id":"build-1","turn_id":"turn-1","cwd":"%s","model":"model-a","tool_name":"exec_command","tool_use_id":"call-1","tool_input":{"command":"%s"},"prompt":"never copy this","transcript_path":"/rollout.jsonl"}' "$1" "${2:-echo ok}"
}
ce=$(sp_payload "$P/open")
check "$(sp_run codex PreToolUse "$ce")" "PreToolUse UserPromptSubmit" \
  "codex: tool start kept, then a supported tier-0 activity signal"
check "$(python3 -c 'import json,sys; a,b=map(json.loads,open(sys.argv[1])); print(a["raw"]==sys.argv[2], b["payload"]==dict(session_id="build-1",turn_id="turn-1",cwd=sys.argv[3],model="model-a"))' "$SP_LOG" "$ce" "$P/open")" \
  "True True" "  original bytes intact; activity has the same session and turn, no prompt, tool text or transcript"
check "$(wc -c < "$T/sp.stdout" | tr -d ' ')" 0 "  synthetic activity's stdout never reaches the CLI"
check "$(sp_run codex PostToolUse "$ce")" PostToolUse \
  "codex: tool end sends no activity (its job could land a turn.started after Stop's turn.ended)"
check "$(PLAN_HARNESS=codex sp_run codex PreToolUse "$ce")" "PreToolUse UserPromptSubmit" \
  "codex: a harness run's tools still refresh activity"
sp_run codex PreToolUse "$ce" > /dev/null
check "$(KEEP_BEATS=1 sp_run codex PreToolUse "$ce")" PreToolUse "codex: a second tool within a minute sends no second signal"
other=$(printf '%s' "$ce" | sed 's/"build-1"/"build-2"/')
check "$(KEEP_BEATS=1 sp_run codex PreToolUse "$other")" "PreToolUse UserPromptSubmit" "  another session has its own minute"
for f in "$T"/state/keel/sheep-beats/*; do touch -t 202001010000 "$f"; done
check "$(KEEP_BEATS=1 sp_run codex PreToolUse "$ce")" "PreToolUse UserPromptSubmit" "  a minute on, the signal is due again"
chmod 500 "$T/state/keel/sheep-beats"; rm -f "$T"/state/keel/sheep-beats/* 2>/dev/null
if [ -w "$T/state/keel/sheep-beats" ]; then echo "  skip unwritable stamp (running as root)"; else
  check "$(KEEP_BEATS=1 sp_run codex PreToolUse "$ce")" PreToolUse "  a stamp that will not write sends nothing"; fi
chmod 700 "$T/state/keel/sheep-beats"
check "$(PLAN_HARNESS=codex sp_run codex PermissionRequest "$ce")" "" \
  "codex: harness exec uses --approve-for-me, so no owner attention is sent"
check "$(wc -c < "$T/sp.stdout" | tr -d ' ')" 0 "  suppression prints no approval decision"
check "$(sp_run codex PermissionRequest "$ce")" PermissionRequest "codex: a hand-started session still reports owner attention"
check "$(REGATTA_UNATTENDED=1 sp_run codex PermissionRequest "$ce")" PermissionRequest \
  "  unattended alone does not mean auto-approved"
check "$(PLAN_HARNESS=other sp_run codex PermissionRequest "$ce")" PermissionRequest "  another harness marker suppresses nothing"
check "$(PLAN_HARNESS=codex sp_run claude-code PermissionRequest "$ce")" PermissionRequest \
  "claude-code: its permission/control path stays intact, even with a Codex marker"
check "$(cat "$T/sp.stdout")" '{"fixture":"permission answer"}' "  its answer still passes through (sessionpipe answers claude-code only)"
check "$(sp_run claude-code PreToolUse "$ce")" PreToolUse "claude-code: no synthetic activity"
check "$(sp_run antigravity PostToolUse "$ce")" PostToolUse "antigravity: no synthetic activity"
for ev in Stop Interrupt SessionEnd; do
  check "$(sp_run codex "$ev" "$ce")" "$ev" "codex: $ev stays terminal, no synthetic working signal"
done
minimal=$(printf '{"session_id":"build-1","cwd":"%s","tool_name":"exec_command"}' "$P/open")
check "$(sp_run codex PreToolUse "$minimal")" PreToolUse "codex: no turn_id, no activity (it would read as a new prompt)"
check "$(sp_run codex PreToolUse '{}')" PreToolUse "codex: missing session/tool makes no activity"
slashtool=$(printf '{"session_id":"build-1","turn_id":"turn-1","cwd":"%s","tool_name":"mcp/some tool"}' "$P/open")
check "$(sp_run codex PreToolUse "$slashtool")" "PreToolUse UserPromptSubmit" "codex: any tool name refreshes activity (the signal names no tool)"
for ev in PreToolUse PostToolUse PermissionRequest; do
  check "$(PLAN_HARNESS=codex sp_run codex "$ev" "$(sp_payload "$P/know")")" "" \
    "codex: confidential cwd drops $ev and any synthetic event"
done
check "$(sp_run codex PreToolUse "$(sp_payload "$P/open" "cat $P/know/notes.md")")" "" \
  "codex: private tool text drops the activity signal too"
check "$(sp_run codex PreToolUse "$(sp_payload "$CR/docs")")" "" "codex: council run sends no activity"
check "$(REGATTA_COUNCIL_ARM=1 sp_run codex PreToolUse "$ce")" "" "codex: council arm marker sends no activity"
check "$(sp_run codex PreToolUse 'not json')" "" "codex: malformed input sends no activity"
fenced_open=$(printf '%s' "$ce" | sed 's/"build-1"/"build-fenced"/')
fenced_know=$(sp_payload "$P/know" | sed 's/"build-1"/"build-fenced"/')
check "$(KEEP_GATES=1 sp_run codex PreToolUse "$fenced_open")" "PreToolUse UserPromptSubmit" \
  "codex fence: open tool and activity send before any confidential drop"
check "$(KEEP_GATES=1 sp_run codex PreToolUse "$fenced_know")" SessionEnd \
  "  confidential tool drops, records the session marker and ends the row (sheep_row.sh reads that end)"
check "$(KEEP_GATES=1 sp_run codex PreToolUse "$fenced_open")" "" \
  "  after returning to open, neither PreToolUse nor synthetic UserPromptSubmit sends"
check "$(KEEP_GATES=1 sp_run codex Stop "$fenced_open")" "" \
  "  nor does a later open Stop"
perm_open=$(printf '%s' "$ce" | sed 's/"build-1"/"build-perm"/')
perm_know=$(sp_payload "$P/know" | sed 's/"build-1"/"build-perm"/')
check "$(KEEP_GATES=1 PLAN_HARNESS=codex sp_run codex PermissionRequest "$perm_open")" "" \
  "  auto-approved open PermissionRequest suppresses attention without fencing the session"
check "$(KEEP_GATES=1 PLAN_HARNESS=codex sp_run codex PreToolUse "$perm_open")" "PreToolUse UserPromptSubmit" \
  "  …next open tool and activity still send"
check "$(KEEP_GATES=1 PLAN_HARNESS=codex sp_run codex PermissionRequest "$perm_know")" SessionEnd \
  "  confidential PermissionRequest under PLAN_HARNESS=codex records the session marker and ends the row"
check "$(KEEP_GATES=1 PLAN_HARNESS=codex sp_run codex PreToolUse "$perm_open")" "" \
  "  …and blocks later open tools and activity"
torn_ce=$(printf '%s' "$ce" | sed 's/"build-1"/"build-torn"/')
cp "$REGATTA_CONFIG/wharf/repos.json" "$T/sp-good.json"
printf '{"scopes":' > "$(cfg_own wharf/repos.json)"
check "$(KEEP_GATES=1 sp_run codex PreToolUse "$torn_ce")" "" "codex: torn registry drops original and synthetic activity"
rm "$(cfg_own wharf/repos.json)"
ln -s "$T/missing-registry.json" "$(cfg_own wharf/repos.json)"
check "$(KEEP_GATES=1 sp_run codex PreToolUse "$torn_ce")" "" "codex: dangling registry link drops original and synthetic activity"
rm "$(cfg_own wharf/repos.json)"
cp "$T/sp-good.json" "$(cfg_own wharf/repos.json)"
check "$(KEEP_GATES=1 sp_run codex PreToolUse "$torn_ce")" "PreToolUse UserPromptSubmit" \
  "  B: once the registry reads again, the session's tool and activity send"

echo "the turn's own text (cr-s2-redo S7): an open session whose words name a private path"
reg true
rm -rf "$T/state/regatta" "$T/state/keel"
cat > "$T/turn.py" <<'PY'
import json, os, subprocess, sys, time
from pathlib import Path
T, hooks, projects = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
home, gate = Path.home(), hooks / "sheep_gate.py"
sys.path.insert(0, str(hooks))
import sheep_gate as g
know, mode, failures, count = str(projects / "know"), sys.argv[4], 0, 0
folder = home / ".claude" / "projects" / g.slug(projects / "open")
folder.mkdir(parents=True, exist_ok=True)

def check(ok, label):
    global failures
    print("  ok   " + label if ok else "  FAIL " + label)
    failures += not ok

def user(content, **extra):
    return json.dumps(dict(type="user", cwd=str(projects / "open"), message=dict(role="user", content=content), **extra))

def text(words):
    return dict(type="text", text=words)

def said(words, **extra):
    return json.dumps(dict(type="assistant", message=dict(role="assistant", content=[text(words)]), **extra))

def result(words):
    return user([dict(type="tool_result", tool_use_id="t", content=words)])

def run(rows, event="Stop", *, sid=None, path=None, tail="\n", code=None, extra=None):
    """sent | status | dropped for one event over a transcript of ROWS, and the session's id."""
    global count
    count += 1
    sid = sid or "turn-%s-%d" % (mode, count)
    path = path or folder / (sid + ".jsonl")
    if rows is not None:
        path.write_bytes(("\n".join(rows) + tail).encode())
    data = json.dumps(dict(cwd=str(projects / "open"), session_id=sid, transcript_path=str(path), **(extra or {}))).encode()
    for f in (T / "ran", T / "ran.in"):
        f.unlink(missing_ok=True)
    argv = [sys.executable, str(gate)] if code is None else [sys.executable, "-c", code, str(hooks)]
    p = subprocess.run([*argv, str(T / "hook"), "claude-code", event], input=data, cwd=str(projects / "open"), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert p.returncode == 0, p
    if not (T / "ran").exists():
        return "dropped"
    return "sent" if (T / "ran.in").read_bytes() == data else "status"

def marked(sid):
    key = __import__("hashlib").sha256(("claude-code/" + sid).encode()).hexdigest()
    return [s for s in ("sheep-gate", "sheep-status") if (Path(os.environ["XDG_STATE_HOME"]) / "regatta" / s / key).exists()]

slow = ("import sys; sys.path.insert(0, sys.argv[1]); import sheep_gate as g, time\n"
        "%s\ng.main(sys.argv[2:], sys.stdin.buffer.read())")
patient = slow % "g.TURN_SECONDS = 20"   # a verdict, not the time it took on a loaded runner
deep = slow % """real = g.json.loads
def loads(text, *a, **k):
    if "deeprow" in str(text):
        raise RecursionError
    return real(text, *a, **k)
g.json.loads = loads"""
ok, ask = said("all fine"), user("what is next?")
if mode == "status":
    naming = [ask, said("I read %s/plan.md" % know)]
    for event in ("Stop", "StopFailure", "SessionEnd"):
        check(run(naming, event) == "status", event + ": a reply that names the confidential path sends status only")
    check(run(naming, "SubagentStop", sid="turn-sub") == "dropped" and marked("turn-sub") == ["sheep-status"],
          "SubagentStop: the same reply sends nothing, and the session is marked")
    check(run([ask, ok], "Stop", sid="turn-sub") == "status", "  …for good: its next clean Stop is status only")
    for event in ("UserPromptSubmit", "SessionStart", "Notification", "PreCompact", "PostCompact", "PostToolUse",
                  "PostToolUseFailure", "PermissionRequest", "SubagentStart"):
        check(run(naming, event) == ("status" if event in g.STATUS_EVENTS else "dropped"),
              event + ": sessionpipe can send the transcript's text there too, so it is judged there too")
    check(run(naming, "PreToolUse") == "sent", "PreToolUse: sessionpipe reads no turn there, nor does the gate: sent")
    check(run([user("see ~/projects/know/plan.md"), ok]) == "status", "the person's own words, by the ~ form")
    check(run([ask, said("filed under %s" % g.slug(know))]) == "status", "the repo's transcript slug in a reply")
    check([run([ask, said("in %s%s" % (g.slug(know), more))]) for more in ("/memory", "--claude-worktrees-x", ".", "\uc5d0")] == ["status"] * 4
          and run([ask, said("logs are under %sledge-base" % g.slug(know))]) == "sent",
          "  …before a slash, a worktree's part, a full stop or a letter no slug holds; a longer sibling's slug is sent")
    check(run([ask, said("I read %s/plan.md" % know.upper())]) == "status", "another case")
    solidus = said("I read %s/plan.md" % know).replace("/", "\\/")
    coded = said("I read %s/plan.md" % know).replace("know", "\\u006bnow")
    check(run([ask, solidus]) == "status" and run([ask, coded]) == "status", "the path in escaped JSON (\\/ and \\u006b)")
    check(run([ask, said('he said "%s"' % know)]) == "status", "the path in quotes")
    ends = ["it is in ~/projects/know.", "it is in %s. Next step?" % know, "it is in %s.\n\nNext" % know, "in %s..." % know]
    check([run([ask, said(words)]) for words in ends] == ["status"] * 4, "the folder at a sentence's end")
    check(run([ask, said(ends[0])], sid="turn-end", extra=dict(last_assistant_message=ends[0])) == "status"
          and marked("turn-end") == ["sheep-status"], "  …in the Stop's own last message too: status, for good")
    note = "<task-notification>it is in %s.</task-notification>" % know
    for event, key, words in (("SubagentStop", "last_assistant_message", ends[0]), ("UserPromptSubmit", "prompt", note)):
        sid = "turn-unsent-" + event
        run([ask, ok], event, sid=sid, extra={key: words})
        check(marked(sid) == [] and run([ask, ok], sid=sid) == "sent", "  …but in an event's words the worker never sends: no marker")
    held = ["_%s_" % know, "see __%s__." % know, "filed under _%s_" % g.slug(know), "_I read %s._" % know, "__see %s.__" % know]
    check([run([ask, said(words)]) for words in held] == ["status"] * 5, "the folder in Markdown's underscore emphasis")
    kelvin = said("see %s/a" % know.replace("know", "\u212anow"))
    check(run([ask, kelvin]) == "status" and run([ask, kelvin.replace("\\u212a", "\u212a")]) == "status",
          "a letter that only case-folding reads (the Kelvin sign), escaped or not")
    check(run([ask, said("see %s/a" % know, isCompactSummary=True)]) == "status", "a reply flagged as a summary, which sessionpipe sends")
    buried = json.dumps(dict(type="assistant", message=dict(model="deeprow", content=[text("\u212a %s/a" % know)])))
    check([run([ask, row, ok], code=deep) for row in (buried, buried.replace("know", "\\u006bnow"), buried.replace("/", "\\/"))]
          == ["status"] * 3 and run([ask, said("deeprow \u212a"), ok], code=deep) == "sent",
          "a row nested past Python's reader: judged as it stands, and the session's events still go")
    check(run([ask, ok, user([dict(type="tool_result", tool_use_id="t", content="x"), text("also %s/a" % know)])]) == "status",
          "the person's text beside a tool result")
    check(run([user("<note> see %s/a" % know), ok]) == "status", "a prompt that only opens with a tag is the person's")
    odd = ["<a>see %s/a</a>\u0085", "<a>see %s/a</a>\x1c", "<!--\u0085 %s/a", "<\u017fa>%s/a</\u017fa>"]
    check([run([user(words % know), ok]) for words in odd] == ["status"] * 4
          and [run([user(words % know), ok]) for words in ("<a>see %s/a</a>\u00a0", "<!--\u00a0%s/a -->", "<a see %s/a</a>")] == ["sent"] * 3,
          "  …also where only Python's reading would call it a note")
    check(run([ask, json.dumps(dict(type="attachment", attachment=dict(type="queued_command", prompt="and %s/a?" % know)))]) == "status",
          "a prompt typed while the turn ran (a queued command)")
    check(run([user("look at %s/a" % know, origin=dict(kind="peer")), ok]) == "status"
          and run([user("a message", origin=dict(kind="peer", body="look at %s/a" % know)), ok]) == "status",
          "another session's message, in its row or in its origin's body")
    check(run([user("<channel>look at %s/a</channel>" % know, origin=dict(kind="channel"), isMeta=True), ok]) == "status",
          "a channel's message")
    asked = "(Asked by a peer on this machine with sessionpipe ask. Answer here in full.)"
    for label, words in (("a message", "Message via x.example (sessionpipe control, signed on the sender's device):\n\nsee %s/a" % know),
                         ("a question", "see %s/a\n\n%s" % (know, asked))):
        check(run([ask, ok, user("Stop hook feedback:\n" + words, isMeta=True), ok]) == "status",
              label + " sessionpipe delivered by answering a Stop")
    check(run([ask, user("Stop hook feedback:\nsee %s/a\n\n  %s" % (know, asked), isMeta=True), ok]) == "status",
          "  …its frame after white space, which the worker trims")
    began = time.monotonic()
    check(run([ask, user("Stop hook feedback:\n" + "\n" * 100000 + know + "/a", isMeta=True), ok], code=patient) == "sent"
          and time.monotonic() - began < 15, "  …and a hook's feedback with 100000 blank lines is read in time")
    check(run([ask, said("see %s/a" % know)[:-1] + ', "n": %s}' % ("9" * 5000), ok]) == "status",
          "a reply in a row with a number Python's int() refuses")
    check(run([ask, said("see %s/a" % know)], tail="") == "status", "the last line, whole with no newline yet")
    pad = result("x" * (1 << 20))
    check(run([ask, said("see %s/a" % know)] + [pad] * 12, code=patient) == "status", "a turn with 12 MB of tool results after the words")
    # passes
    dark = [("the name only in a tool result", [ask, result("cat %s/plan.md" % know), ok]),
            ("…only in a tool's input", [ask, json.dumps(dict(type="assistant", message=dict(content=[
                dict(type="tool_use", id="t", name="Read", input=dict(file_path=know + "/a"))]))), ok]),
            ("a longer sibling name", [ask, said("see %s-wt/a.md and %s.md" % (know, know))]),
            ("an injected system note", [user("<system-reminder>\nsee %s/a\n</system-reminder>" % know), ok]),
            ("an isMeta entry", [user("a skill at %s/a" % know, isMeta=True), ok]),
            ("a longer name after an underscore", [ask, said("see %s_old/a, %s_-x, _%s_.md, %s._x/a and %s.__init__" % ((know,) * 5))]),
            ("a longer name after a full stop", [ask, said("see %s.md, %s.old/a, %s.{md,txt} and %s-wt." % (know, know, know, know))]),
            ("a queued shell line", [ask, json.dumps(dict(type="attachment", attachment=dict(
                type="queued_command", commandMode="bash", prompt="ls %s/a" % know))), ok]),
            ("a slash command's row", [user("<command-name>/x</command-name> %s/a" % know), ok]),
            ("a hook's own feedback", [user("Stop hook feedback:\nfix %s/a" % know, isMeta=True), ok]),
            ("a subagent's report", [user("read %s/a" % know, origin=dict(kind="peer", handback=True)), ok]),
            ("a subagent's report, queued", [ask, json.dumps(dict(type="attachment", attachment=dict(
                type="queued_command", prompt="read %s/a" % know, origin=dict(kind="peer", senderTaskId="t"))))]),
            ("a task notification", [user("done: %s/a" % know, origin=dict(kind="task-notification")), ok]),
            ("a compaction summary", [user("we read %s/a" % know, isCompactSummary=True), ok]),
            ("a subagent's row", [ask, said("see %s/a" % know, isSidechain=True), ok]),
            ("a prompt snapshot", [ask, json.dumps(dict(type="attachment", attachment=dict(type="prompt_snapshot",
                                                                                           content=know + "/a"))), ok]),
            ("rows of odd shapes", ["[]", "3", "{", json.dumps(dict(type="user", message=know)),
                                    json.dumps(dict(type="assistant", message=dict(content=know))),
                                    json.dumps(dict(type="attachment", attachment=know)),
                                    json.dumps(dict(type="user", origin=know, message=dict(content=[know, dict(type="text", text=3)]))), ok]),
            ("an ordinary turn", [ask, ok])]
    for label, rows in dark:
        sid = "turn-pass-%d" % count
        check(run(rows, sid=sid) == "sent" and marked(sid) == [], label + ": sent byte for byte, no marker")
    check(run(None) == "sent" and run(None, path=folder) == "sent", "a missing transcript, or one that is a folder: as before")
    stuck = slow % "g.TURN_SECONDS = 0.2\ng._spoken = lambda row: time.sleep(20)"
    began = time.monotonic()
    check(run(naming, sid="turn-slow", code=stuck) == "status" and marked("turn-slow") == [] and time.monotonic() - began < 10
          and set(json.loads((T / "ran.in").read_bytes())) == {"cwd", "session_id"} and run(naming, "PostToolUse", code=stuck) == "dropped",
          "a transcript not read in time: this event held back (a Stop's bare form goes), the session unmarked")
    check(run([ask, ok], sid="turn-slow") == "sent", "  …and its next event is judged afresh")
    swallowed = slow % ("g.TURN_SECONDS = 0.2\nreal = g.os.path.realpath\n"
                        "g._spoken = lambda row: setattr(g.os.path, 'realpath', lambda p: time.sleep(20) or real(p)) or (g._real('/x'), '%s/a')[1]" % know)
    began = time.monotonic()
    check(run(naming, "PostToolUse", sid="turn-slow2", code=swallowed) == "dropped" and marked("turn-slow2") == [] and time.monotonic() - began < 10,
          "  …also where a path lookup's own handler catches every Exception")
    check(run(naming, "PostToolUse", sid="turn-slow3", code=stuck, extra=dict(tool_input=dict(file_path=know + "/a"))) == "dropped"
          and marked("turn-slow3") == ["sheep-status"] and run([ask, ok], sid="turn-slow3") == "status"
          and run(naming, sid="turn-slow3", code=stuck) == "status",
          "  …but an event that itself names the path still marks the session, and a status session's events still go")
    many = slow % """roots = tuple(g.policy_home() / "projects" / ("zz-%d" % i) for i in range(20))
g.TURN_SECONDS = 20
g._confidential_policy = lambda s=False: (roots, (g.policy_home() / "projects" / "yy*",), ())"""
    sibling = said("see %s and %s/projects/x/memory/a" % (projects / "zz-1-wt" / "a.md", projects))
    check(run([ask] + [sibling] * 1500 + [ok], code=many) == "sent", "1500 replies near a private name, 20 private repos: judged in one pass")
    near = [b"/projects/zz-%d" % i for i in range(300)] + [b"-projects-zz-%d" % i for i in range(300)]
    lines = [b"/projects/zz", b"in /projects/ZZ-299/a", b"x /projects/yy", b"-projects-zz-7", b"/srv/memory", b"plain /memory"]
    check(g._rows(b"\n".join(lines), near + [b"/memory"]) == [lines[i] for i in (1, 3, 4, 5)],
          "600 names that share two starts, and one that shares none: each line that holds one is picked")
    small = slow % "g.TURN_BYTES = 4096"
    check(run([ask, said("see %s/a" % know), result("x" * 9000), ok], code=small) == "sent"
          and run([ask, result("x" * 9000), said("see %s/a" % know)], code=small) == "status",
          "a transcript past the limit is judged on its end alone")
    late = T / "late-hook"
    late.write_text("#!/bin/sh\ncat > /dev/null; sleep 3; echo answered\n")
    late.chmod(0o755)
    p = subprocess.run([sys.executable, "-c", slow % "", str(hooks), str(late), "claude-code", "PermissionRequest"],
                       input=json.dumps(dict(cwd=str(projects / "open"), session_id="turn-late",
                                             transcript_path=str(folder / "turn-slow.jsonl"))).encode(),
                       cwd=str(projects / "open"), stdout=subprocess.PIPE)
    check(p.returncode == 0 and p.stdout == b"answered\n", "a sender slower than the read's limit: its answer still arrives")
elif mode == "dark":
    secret, vault = home / "x" / "_secrets" / "k", projects / "vault"
    for label, words in (("a guarded repo", "see %s/a.md" % vault), ("a vault's _secrets", "the key is in %s" % secret),
                         ("a memory file", "wrote %s/.claude/projects/-x-open/memory/a.md" % home),
                         ("  …in another case", "wrote %s/.claude/Projects/-x-open/Memory/a.md" % home)):
        sid = "turn-dark-%d" % count
        check(run([ask, said(words)], sid=sid) == "status" and marked(sid) == ["sheep-status"], label + " in a reply: status, for good")
    folder_last = "deeprow, notes are in %s/.claude/projects/-x-open/memory" % home
    check(run([ask, said(folder_last)]) == run([ask, said(folder_last)], code=deep) == "status",
          "the memory folder as a reply's last word, also in a row nested past Python's reader")
    check(run([ask, said("the word memory, and a secrets note")]) == "sent", "the plain words: sent")
    mine = "%s/.claude/projects/%s/memory" % (home, g.slug(projects / "open"))
    for label, words in (("a file in it", "wrote %s/a.md" % mine), ("the folder as the last word", "deeprow, notes are in %s" % mine)):
        sid = "turn-own-%d" % count
        check(run([ask, said(words)], sid=sid) == run([ask, said(words)], sid=sid, code=deep) == "sent" and marked(sid) == [],
              "the session's own memory folder in a reply, %s: no hit" % label)
    for label, words in (("a guarded path", "%s/a.md and %s/a.md" % (mine, vault)), ("another project's", "%s/a.md, %s/a.md" % (mine, mine.replace("open", "x"))),
                         ("a way up", "%s/../../x" % mine)):
        check(run([ask, said(words)]) == "status", "  …and %s beside it: status" % label)
elif mode == "glob":
    bare = slow % """g.os.chdir("/"); g._confidential_policy = lambda s=False: ((), (g.Path("*klondike"),), ())"""
    check(run([ask, said("see klondike")], code=bare) == "status" and run([ask, ok], code=bare) == "sent",
          "an entry with no literal start: every line is parsed")
    check(run([ask, said("see %s/klondike/a" % projects)]) == "status", "a repo that a glob entry takes")
    check(run([ask, said("see %s/open/a" % projects)]) == "sent", "  …and one it does not: sent")
    last = "it is in ~/projects/klondike. Next step?"
    check([run([ask, ok], event, sid="turn-own-" + key, extra={key: last}) for event, key in
           (("Stop", "last_assistant_message"), ("UserPromptSubmit", "prompt"))] == ["status"] * 2
          and marked("turn-own-prompt") == marked("turn-own-last_assistant_message") == ["sheep-status"],
          "  …named at a sentence's end in the event's own words, before the transcript holds them")
    check(run(None, "UserPromptSubmit", extra=dict(prompt=last)) == "status", "  …also with no transcript yet")
    check(run([ask, ok], "UserPromptSubmit", extra=dict(prompt="open ~/projects/open. Next step?")) == "sent", "  …an open one there: sent")
elif mode == "suffix":
    spoken = "I changed %s/open/a.py.\n\nI think it is done"
    check(run([ask, said(spoken % projects)], sid="turn-word") == "sent" and marked("turn-word") == [],
          "a glob with a suffix (*ink) does not run on to a later word")
    check([run([ask, said(w % projects)]) for w in ("see %s/blink/a", "it is in %s/blink.", "in `%s/blink`")] == ["status"] * 3,
          "  …and still takes its repo")
    paths, limit = ["%s/open/f%d.py" % (projects, i) for i in range(6000)], slow % "g.TURN_SECONDS = 8"
    check([run([user(sep.join(paths)), ok], code=limit) for sep in ("\n", ",")] == ["sent"] * 2,
          "  …a prompt that lists 6000 open paths, by the line or with commas alone: judged in time")
    stars = slow % ("g.TURN_SECONDS = 8; g._confidential_policy = lambda s=False: "
                    "((), tuple(g.policy_home() / 'projects' / e for e in ('*-*-*ink', '*-?*-?*elm', '*-[a-c]*-jet')), ())")
    dashed = ",".join("%s/open/my-docs/a-file-%d.py" % (projects, i) for i in range(3000))
    check(run([user(dashed), ok], code=stars) == "sent"
          and [run([user(dashed + ",%s/%s/x" % (projects, repo)), ok], code=stars) for repo in ("a-b-blink", "a-bc-delm", "q-bz-jet")]
          == ["status"] * 3, "  …also for entries with more than one star inside, which still take their repos")
elif mode == "open":
    check(run([ask, said("I read %s/plan.md" % know)]) == "sent", "no confidential scope: the same reply is sent")
elif mode == "torn":
    check(run([ask, ok]) == "dropped", "a torn registry: dropped as every event")
sys.exit(bool(failures))
PY
printf '#!/bin/sh\ncat > "%s.in"; echo ran > "%s"\n' "$T/ran" "$T/ran" > "$T/hook"; chmod +x "$T/hook"
turn() { python3 "$T/turn.py" "$T" "$H" "$P" "$1" || fails=$((fails+1)); }
turn status; turn dark
treg() { printf '{"repos": {"open": {}}, "scopes": {"sec": {"file": "s", "repos": ["%s"], "confidential": true}}}\n' "$1" > "$(cfg_own wharf/repos.json)"; }
treg 'klon*'; turn glob
treg '*ink'; turn suffix
reg false; turn open
printf '{"scopes":' > "$(cfg_own wharf/repos.json)"; turn torn
reg true

# A status session (sheep_gate's docstring, "Status"): a Claude Code session in a closed confidential scope
# whose block reads (none, pages or status) sends its state, never a prompt, an assistant's text, a tool event
# or a transcript turn, and nothing on stdout. The stub records what sessionpipe would have been given.
cat > "$T/sp-status" <<'PY'
#!/usr/bin/env python3
import json, os, sys
raw = sys.stdin.read()
with open(os.environ["SP_LOG"], "a") as f:
    f.write(json.dumps({"event": sys.argv[2], "payload": json.loads(raw),
                        "host_id": os.environ.get("CLAUDE_CODE_HOST_SESSION_ID")}) + "\n")
print("Session tab: hold sessionpipe wait --session claude-code:x")
PY
chmod +x "$T/sp-status"
cat > "$T/status.py" <<'PY'
import hashlib, json, os, subprocess, sys
from pathlib import Path
t, hooks, projects, mode = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
home, state = Path(os.environ["HOME"]), Path(os.environ["XDG_STATE_HOME"])
log = Path(os.environ["SP_LOG"])
failures = 0
def check(ok, label):
    global failures
    print(("  ok   " if ok else "  FAIL ") + label, flush=True)
    failures += not ok
slug = lambda p: "".join(c if c.isalnum() and c.isascii() else "-" for c in str(p))
made = set()
def transcript(sid, repo="know"):
    f = home / ".claude" / "projects" / slug(projects / repo) / (sid + ".jsonl")
    if f not in made:   # fresh once per run: a later event of the same run sees its appends
        made.add(f)
        f.parent.mkdir(parents=True, exist_ok=True)
        rows = [dict(type="user", message=dict(role="user", content="SECRET-PROMPT"), cwd=str(projects / repo),
                     gitBranch="feat-x", version="2.1.0", sessionId=sid, timestamp="2026-11-23T10:00:00Z"),
                dict(type="assistant", message=dict(model="claude-x", content=[dict(type="text", text="SECRET-ANSWER")]),
                     timestamp="2026-11-23T10:00:05Z"),
                dict(type="custom-title", customTitle="The feature", sessionId=sid),
                dict(type="ai-title", aiTitle="An AI title", sessionId=sid)]
        f.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return f
FULL = dict(prompt="SECRET-PROMPT", last_assistant_message="SECRET-ANSWER", message="SECRET-NOTE",
            error="SECRET-ERROR", tool_name="Bash", tool_input=dict(command="echo SECRET-TOOL"),
            tool_response="SECRET-OUT", notification_type="idle_prompt", source="startup", reason="exit",
            model="claude-x", prompt_id="p1", stop_hook_active=False, permission_mode="default")
def run(event, sid, repo="know", name="claude-code", extra=None, env=None):
    log.write_text("")
    payload = dict(FULL, session_id=sid, cwd=str(projects / repo), hook_event_name=event,
                   transcript_path=str(transcript(sid, repo)))
    payload.update(extra or {})
    e = dict(os.environ, CLAUDE_CODE_HOST_SESSION_ID="desktop-1", **(env or {}))
    p = subprocess.run([sys.executable, str(hooks / "sheep_gate.py"), str(t / "sp-status"), name, event],
                       input=json.dumps(payload).encode(), env=e, cwd=projects / "open", capture_output=True)
    rows = [json.loads(l) for l in log.read_text().splitlines()]
    return p, rows
def marker(store, sid, name="claude-code"):
    return (state / "regatta" / store / hashlib.sha256((name + "/" + sid.lower()).encode()).hexdigest()).exists()

if mode == "status":
    for ev in ("SessionStart", "UserPromptSubmit", "Stop", "StopFailure", "Notification", "SessionEnd"):
        p, rows = run(ev, "st-" + ev)
        got = rows[0]["payload"] if rows else {}
        check(len(rows) == 1 and rows[0]["event"] == ev and p.stdout == b"" and "SECRET" not in json.dumps(got),
              ev + ": sent with no prompt, assistant text, notification text, error or tool text; stdout discarded")
        check(set(got) <= {"session_id", "cwd", "model", "prompt_id", "hook_event_name", "source", "reason",
                           "notification_type", "transcript_path"} and got.get("cwd") == str(projects / "know"),
              "  " + ev + ": only the status keys, the real cwd among them")
        check(bool(rows) and rows[0]["host_id"] is None, "  " + ev + ": no desktop link id reaches sessionpipe")
    for ev in ("PreToolUse", "PostToolUse", "PostToolUseFailure", "PermissionRequest", "SubagentStart",
               "SubagentStop", "PreCompact", "PostCompact"):
        p, rows = run(ev, "st-" + ev)
        check(rows == [] and p.stdout == b"", ev + ": a status session sends no tool, permission, subagent or compaction event")
    p, rows = run("Stop", "st-shadow")
    shadow = Path(rows[0]["payload"]["transcript_path"])
    text = shadow.read_text()
    lines = [json.loads(l) for l in text.splitlines()]
    check(state in shadow.parents and shadow.parent.parent.name == "projects" and shadow.name == "st-shadow.jsonl",
          "the transcript is a shadow under keel's state folder, filed as <dir>/projects/<slug>/<id>.jsonl")
    check(not any(r.get("type") == "user" for r in lines) and "SECRET" not in text
          and all(r.get("type") != "assistant" or (r.get("isSidechain") is True and r["message"].get("content") == [])
                  for r in lines),
          "  the shadow holds no user row, no assistant text, no secret")
    check([r.get("customTitle") or r.get("aiTitle") for r in lines if "title" in r.get("type", "")] == ["The feature", "An AI title"]
          and any(r.get("cwd") == str(projects / "know") and r.get("gitBranch") == "feat-x" and r.get("version") == "2.1.0"
                  for r in lines)
          and any((r.get("message") or {}).get("model") == "claude-x" for r in lines),
          "  …and the title rows, the start cwd and branch, the version and the model")
    with transcript("st-shadow").open("a") as f:   # a /rename after the first event
        f.write(json.dumps(dict(type="custom-title", customTitle="Renamed", sessionId="st-shadow")) + "\n")
    run("Stop", "st-shadow")
    check("Renamed" in shadow.read_text() and "The feature" not in shadow.read_text(),
          "  a later /rename reaches the shadow on the next event (the newest title only)")
    check(marker("sheep-status", "st-Stop") and not marker("sheep-gate", "st-Stop"),
          "a status session leaves a status marker, never a full-drop one")
    p, rows = run("Stop", "st-Stop", repo="open")
    check(len(rows) == 1 and "SECRET" not in json.dumps(rows[0]["payload"])
          and state in Path(rows[0]["payload"]["transcript_path"]).parents,
          "  …so the session back in an open folder still sends status only, its transcript never read")
    p, rows = run("Stop", "st-dark", extra=dict(prompt="cat " + str(projects / "vault" / "a.md")))
    check(rows == [] and marker("sheep-gate", "st-dark"), "a status session that names a guarded path is dropped for good")
    p, rows = run("Stop", "st-dark")
    check(rows == [], "  …and its later status events send nothing")
    p, rows = run("Stop", "fresh-open", repo="open")
    check(len(rows) == 1 and rows[0]["payload"].get("prompt") == "SECRET-PROMPT", "an open session sends its event as it was")
    p, rows = run("Stop", "st-codex", name="codex")
    check(rows == [] and marker("sheep-gate", "st-codex", "codex"), "codex: no status road, a status scope's session sends nothing")
    p, rows = run("Stop", "st-vault", repo="vault")
    check(rows == [], "a guarded repo's session sends nothing (no status)")
    p, rows = run("Stop", "st-council", env=dict(REGATTA_COUNCIL_ARM="1"))
    check(rows == [], "a council arm sends nothing (no status)")
    p, rows = run("Stop", "st-nul", extra=dict(transcript_path="/x/a\u0000b.jsonl"))
    check(len(rows) == 1 and p.stderr == b"" and state in Path(rows[0]["payload"].get("transcript_path", str(state / "x"))).parents,
          "a transcript path that cannot be read (a NUL): status goes, its shadow empty or none, no crash")
    import sys as _s; _s.path.insert(0, str(hooks)); import sheep_gate as g
    tx = transcript("st-upto")
    c = g._scan_transcript(str(tx), {"path": str(tx), "upto": -5, "custom": "stale"})
    check(c.get("custom") == "The feature" and c["upto"] == tx.stat().st_size,
          "a scan cache with a negative upto reads from the start again")
    p, rows = run("Stop", "st-nosid", extra=dict(session_id=None, transcript_path=None))
    check(len(rows) == 1 and "transcript_path" not in rows[0]["payload"] and "SECRET" not in json.dumps(rows[0]["payload"]),
          "no session id: status keys only, no transcript at all")
elif mode in ("dark", "torn"):
    for ev in ("SessionStart", "Stop"):
        p, rows = run(ev, mode + "-" + ev)
        check(rows == [], mode + ": " + ev + " sends nothing, not even status")
elif mode == "all":
    p, rows = run("Stop", "all-Stop")
    check(len(rows) == 1 and rows[0]["payload"].get("last_assistant_message") == "SECRET-ANSWER"
          and rows[0]["payload"]["transcript_path"].startswith(str(home)),
          "all: the session sends its whole event and its own transcript, as before")
sys.exit(bool(failures))
PY
export SP_LOG="$T/sp-status.jsonl"
mkdir -p "$P/vault"
rm -rf "$T/state/regatta" "$T/state/keel"
reg true
python3 "$T/status.py" "$T" "$H" "$P" status || fails=$((fails+1))
for block in status pages; do
  rm -rf "$T/state/regatta" "$T/state/keel"
  allreg "$block"
  python3 "$T/status.py" "$T" "$H" "$P" status > "$T/status-$block.out" 2>&1 \
    && echo "  ok   a $block block's sessions send status as the default does" || { cat "$T/status-$block.out"; fails=$((fails+1)); }
done
allreg invalid
python3 "$T/status.py" "$T" "$H" "$P" dark || fails=$((fails+1))
allreg all
python3 "$T/status.py" "$T" "$H" "$P" all || fails=$((fails+1))
printf '{"scopes":' > "$(cfg_own wharf/repos.json)"
python3 "$T/status.py" "$T" "$H" "$P" torn || fails=$((fails+1))
reg true

[ $fails -eq 0 ] && echo "sheep_gate: all ok" || { echo "sheep_gate: $fails failing"; exit 1; }
