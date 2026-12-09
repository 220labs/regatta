#!/usr/bin/env bash
# week-digest's suite: the fence (knowledge-layers S4) over synthetic transcripts and docs under a
# scratch HOME and config dir, one made-up confidential scope (`node`: repo `sec`) and one open
# (`pub`: repo `open`). Without --scope a confidential session is counted, never quoted, and
# --promote-tags never reads its folder; --scope reads that scope alone; a torn registry quotes
# nothing. No network, no real repo touched.
#   bash modules/aurora/tests/week-digest.sh
set -u
D="$(cd "$(dirname "$0")/.." && pwd -P)"
W="$D/bin/week-digest"
T="$(mktemp -d)"; T="$(cd "$T" && pwd -P)"
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
trap 'rm -rf "$T"' EXIT
for v in $(env | sed -n 's/^\(REGATTA[A-Za-z0-9_]*\)=.*/\1/p; s/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
export HOME="$T/u" REGATTA_CONFIG="$T/config" ACCOUNTS_FILE="$T/no-accounts.json" CLAUDE_REPOS_JSON="$T/repos.json"
fails=0
check() {
  if [ "$1" = "$2" ]; then echo "  ok  $3"; else echo "  FAIL $3"; echo "       got:  $1"; echo "       want: $2"; fails=$((fails + 1)); fi
}
P="$T/u/projects"; L="$T/u/.claude/projects"
mkdir -p "$(cfg_own)" "$P/sec/docs" "$P/open/docs" "$P/transcripts/sec" "$P/transcripts/open"
printf '{"repos": {"sec": {}, "open": {}},\n "scopes": {"node": {"file": "n", "repos": ["sec"], "confidential": true},\n  "pub": {"file": "p", "repos": ["open"]}}}\n' > "$CLAUDE_REPOS_JSON"
slug() { printf '%s' "$1" | sed 's/[^A-Za-z0-9]/-/g'; }
NOW=$(python3 -c 'import datetime as d; print(d.datetime.now(d.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"))')
session() {   # session <file> <id> <prompt>
  mkdir -p "$(dirname "$1")"
  printf '{"type": "user", "origin": {"kind": "human"}, "sessionId": "%s", "timestamp": "%s", "message": {"content": "%s"}}\n' "$2" "$NOW" "$3" > "$1"
}
session "$L/$(slug "$P/sec")/a.jsonl" sec-live-1 "PLUMWORD in the live folder"
session "$L/$(slug "$P/sec")--claude-worktrees-gone/b.jsonl" sec-tree-2 "PLUMWORD from a removed worktree"
session "$P/transcripts/sec/c.jsonl" sec-arch-3 "PLUMWORD in the archive"
session "$L/$(slug "$P/open")/d.jsonl" open-live-4 "open words here"
session "$P/transcripts/open/e.jsonl" open-arch-5 "open words archived"
printf 'x\n<!-- promote: coding --> PLUMWORD tag\n' > "$P/sec/docs/a.md"
printf '<!-- promote: coding --> open tag\n' > "$P/open/docs/b.md"
printf '<!-- promote: coding --> not markdown\n' > "$P/open/docs/c.txt"

echo "no --scope: a confidential scope's sessions counted, never quoted"
out=$("$W" --days 7); check $? 0 "exit 0"
check "$(echo "$out" | grep -c PLUMWORD)" 0 "  no line of the confidential scope's"
check "$(echo "$out" | grep -c 'open words')" 2 "  the open scope's prompts, live and archived"
check "$(echo "$out" | head -1 | grep -o '2 sessions, 2 prompts')" "2 sessions, 2 prompts" "  the heading counts the two it read"
check "$(echo "$out" | grep -o '^_3 sessions of a confidential scope: counted, never opened')" "_3 sessions of a confidential scope: counted, never opened" \
  "  one line says three were counted by name, not opened (live, a removed worktree's, the archive)"
check "$(echo "$out" | grep -o '^_mirror: not configured (wharf/transcript-mirror) — this host.s transcripts only\._$')" \
  "_mirror: not configured (wharf/transcript-mirror) — this host's transcripts only._" \
  "  no mirror configured: one line says so instead of silently reading this host alone"

echo "--scope"
out=$("$W" --days 7 --scope node)
check "$(echo "$out" | grep -c PLUMWORD) $(echo "$out" | grep -c 'open words') $(echo "$out" | grep -c 'mirror:')" "3 0 0" \
  "the confidential scope's own pass reads it, and nothing else (tend never mirrors confidential scopes)"
check "$(echo "$out" | head -1 | grep -o '3 sessions, 3 prompts.*scope node')" "3 sessions, 3 prompts ($(date +%F)) — scope node" "  the heading names the scope"
out=$("$W" --days 7 --scope pub)
check "$(echo "$out" | grep -c PLUMWORD) $(echo "$out" | grep -c 'open words') $(echo "$out" | grep -c 'confidential') $(echo "$out" | grep -c '^_mirror: not configured')" "0 2 0 1" \
  "an open scope: its own, the confidential one not even counted, and the unconfigured mirror named"
"$W" --scope nope > /dev/null 2> "$T/err"; check "$? $(cat "$T/err")" "2 week-digest: no scope 'nope' in the registry" "an unknown scope: exit 2, one line"

echo "--promote-tags"
out=$("$W" --promote-tags)
check "$out" "$P/open/docs/b.md:1:<!-- promote: coding --> open tag
(2 folder(s) of a confidential scope not read — its own pass reads them)" "grep -rn's lines, the confidential checkout and archive never read"
check "$("$W" --promote-tags --scope pub)" "$P/open/docs/b.md:1:<!-- promote: coding --> open tag" "  --scope pub: the confidential folders not even counted"
"$W" --promote-tags --scope > /dev/null 2> "$T/err"; check "$? $(cat "$T/err")" "2 week-digest: --scope needs a scope's name" "  --scope with no name: exit 2, one line"
check "$("$W" --promote-tags --scope node)" "$P/sec/docs/a.md:2:<!-- promote: coding --> PLUMWORD tag" "  --scope: that scope's tags alone"

echo "a torn registry: nothing quoted"
head -c 30 "$T/repos.json" > "$T/torn.json"
out=$(CLAUDE_REPOS_JSON="$T/torn.json" "$W" --days 7)
check "$(echo "$out" | grep -c 'PLUMWORD\|open words') $(echo "$out" | grep -o '^_5 sessions')" "0 _5 sessions" "every session counted by name, none opened (fails closed)"
check "$(echo "$out" | grep -c '^_mirror: not configured (wharf/transcript-mirror) — not opened while the registry cannot be read\._$') $(echo "$out" | grep -c 'transcripts only')" "1 0" \
  "  the mirror line says nothing was opened, never this host's transcripts only"
check "$(CLAUDE_REPOS_JSON="$T/torn.json" "$W" --days 7 --json | python3 -c 'import json, sys; m = json.load(sys.stdin)["mirror"]; print(m["state"], m["configured"])')" \
  "not-opened False" "  --json: state not-opened"
CLAUDE_REPOS_JSON="$T/torn.json" "$W" --scope pub > /dev/null 2>&1; check $? 2 "  and a scope asked of it refused"
check "$(CLAUDE_REPOS_JSON="$T/none.json" "$W" --days 7 | grep -c 'PLUMWORD')" 3 "no registry at all: no scope is confidential, all quoted (as before S4)"

echo "evolve S1: the fence before open, the window by a prompt's own time, every login, forks, --json"
# a fenced transcript is never opened: a file that is not JSON at all, in a confidential folder, counts and breaks nothing
printf 'not json at all\n' > "$L/$(slug "$P/sec")/junk.jsonl"
out=$("$W" --days 7); check "$(echo "$out" | grep -o '^_4 sessions of a confidential')" "_4 sessions of a confidential" "a fenced file is counted by name"
# a fenced file made unreadable is still counted: nothing opens it
chmod 000 "$L/$(slug "$P/sec")/junk.jsonl"
out=$("$W" --days 7 2>&1); check "$(echo "$out" | grep -o '^_4 sessions of a confidential')" "_4 sessions of a confidential" "  and an unreadable one: it is never opened"
chmod 644 "$L/$(slug "$P/sec")/junk.jsonl"; rm -f "$L/$(slug "$P/sec")/junk.jsonl"
# the window is the prompt's own time: a fresh file (mtime now) holding an old prompt and a new one
OLD=$(python3 -c 'import datetime as d; print((d.datetime.now(d.timezone.utc)-d.timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%S.000Z"))')
mkdir -p "$L/$(slug "$P/open")"
printf '{"type": "user", "origin": {"kind": "human"}, "sessionId": "mix-6", "timestamp": "%s", "message": {"content": "OLDWORD from last month"}}\n{"type": "user", "origin": {"kind": "human"}, "sessionId": "mix-6", "timestamp": "%s", "message": {"content": "NEWWORD this week"}}\n' "$OLD" "$NOW" > "$L/$(slug "$P/open")/f.jsonl"
out=$("$W" --days 7); check "$(echo "$out" | grep -c OLDWORD) $(echo "$out" | grep -c NEWWORD)" "0 1" "an old prompt in a fresh file is outside the window"
# another login dir's transcripts are read
OTHER="$T/u/.claude-x"; mkdir -p "$OTHER/projects"
printf '{"accounts": [{"label": "x", "home": "%s"}]}\n' "$OTHER" > "$T/accounts.json"
session "$OTHER/projects/$(slug "$P/open")/g.jsonl" other-login-7 "OTHERLOGIN prompt"
check "$(ACCOUNTS_FILE="$T/accounts.json" "$W" --days 7 | grep -c OTHERLOGIN) $("$W" --days 7 | grep -c OTHERLOGIN)" "1 0" "a second login dir is read once the registry lists it"
# a fork that copied a prompt without a forked-from record is not counted twice
session "$L/$(slug "$P/open")/h.jsonl" fork-8 "open words here"
check "$("$W" --days 7 | grep -c 'open words here')" 1 "a prompt another session holds, same time and words, counts once"
echo "--json"
out=$("$W" --days 7 --json); check $? 0 "exit 0"
check "$(echo "$out" | python3 -c '
import json, sys
d = json.load(sys.stdin)
p = [x for s in d["sessions"] for x in s["prompts"]]
print(len(d["sessions"]), len(p), d["fenced"]["sessions"], any("PLUMWORD" in x["text"] for x in p), sorted(p[0]))')" \
  "3 3 3 False ['marked', 'text', 'ts']" "sessions, prompts, fenced counted; no fenced word; each prompt ts, text, marked"
long=$(python3 -c 'print("LONG " * 200)')
session "$L/$(slug "$P/open")/i.jsonl" long-9 "$long"
check "$("$W" --days 7 --json | python3 -c '
import json, sys
d = json.load(sys.stdin)
print(max(len(x["text"]) for s in d["sessions"] for x in s["prompts"]))')" 999 "the text is whole, not cut to --max-chars"
check "$("$W" --days 7 | grep -c '\[…\]')" 1 "  and the text interface still cuts"
check "$("$W" --days 7 --json --scope node | python3 -c '
import json, sys
d = json.load(sys.stdin); print(d["scope"], len(d["sessions"]), d["fenced"]["sessions"])')" "node 3 0" "--scope reads its own confidential sessions"

echo "evolve S11: a session's archive and live copies merged by event uuid, the newest kept"
# the archive copy is older and holds u1 (old words) and u2; the live copy holds u1 (edited) and u3 and not u2
ev() {   # ev <id> <uuid> <timestamp> <words>
  printf '{"type": "user", "origin": {"kind": "human"}, "sessionId": "%s", "uuid": "%s", "timestamp": "%s", "message": {"content": "%s"}}\n' "$1" "$2" "$3" "$4"
}
T1=$(python3 -c 'import datetime as d; print((d.datetime.now(d.timezone.utc)-d.timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%S.000Z"))')
T2=$(python3 -c 'import datetime as d; print((d.datetime.now(d.timezone.utc)-d.timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%S.000Z"))')
T3=$(python3 -c 'import datetime as d; print((d.datetime.now(d.timezone.utc)-d.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S.000Z"))')
mkdir -p "$P/transcripts/open" "$L/$(slug "$P/open")"
{ ev merge-10 u1 "$T1" "MERGEOLD first words"; ev merge-10 u2 "$T2" "MERGEARCH only the archive has this"; } > "$P/transcripts/open/m.jsonl"
{ ev merge-10 u1 "$T1" "MERGENEW first words, the live copy"; ev merge-10 u3 "$T3" "MERGELIVE only the live copy has this"; } > "$L/$(slug "$P/open")/m.jsonl"
ago() { python3 -c 'import os, sys, time; t = time.time() - float(sys.argv[2]) * 3600; os.utime(sys.argv[1], (t, t))' "$1" "$2"; }   # portable: BSD touch has no -d "2 hours ago"
ago "$P/transcripts/open/m.jsonl" 2
out=$("$W" --days 7 --json)
check "$(echo "$out" | python3 -c '
import json, sys
d = json.load(sys.stdin)
s = [x for x in d["sessions"] if x["session"] == "merge-10"]
print(len(s), [p["text"].split()[0] for p in s[0]["prompts"]], s[0]["source"])')" \
  "1 ['MERGENEW', 'MERGEARCH', 'MERGELIVE'] live" "one session, three events (the uuid u1 once, from the newer file), oldest first"
out=$("$W" --days 7)
check "$(echo "$out" | grep -c MERGE) $(echo "$out" | grep -c MERGEOLD)" "3 0" "  the text form counts them the same"
# the other way round: the archive copy is the newer file, and wins u1
ago "$P/transcripts/open/m.jsonl" 1; ago "$L/$(slug "$P/open")/m.jsonl" 2
check "$("$W" --days 7 | grep -c MERGEOLD) $("$W" --days 7 | grep -c MERGENEW)" "1 0" "the newest file wins, whichever folder it is in"
# a line with no uuid is keyed by its time and words: two copies of it count once
{ printf '{"type": "user", "origin": {"kind": "human"}, "sessionId": "nouuid-11", "timestamp": "%s", "message": {"content": "NOUUID words"}}\n' "$T1"; } > "$P/transcripts/open/n.jsonl"
cp "$P/transcripts/open/n.jsonl" "$L/$(slug "$P/open")/n.jsonl"
check "$("$W" --days 7 | grep -c NOUUID)" 1 "a line with no uuid in both copies counts once"
rm -f "$P/transcripts/open/m.jsonl" "$L/$(slug "$P/open")/m.jsonl" "$P/transcripts/open/n.jsonl" "$L/$(slug "$P/open")/n.jsonl"

echo "evolve-readers: a launcher's prompt is not the owner's (the core's transcript.machine_start)"
M="$T/u/.claude-m/projects/$(slug "$P/open")"; mkdir -p "$M"
printf '{"accounts": [{"label": "m", "home": "%s"}]}\n' "$T/u/.claude-m" > "$T/accounts-m.json"
mline() {   # mline <session> <text as a JSON string>
  printf '{"type": "user", "origin": {"kind": "human"}, "sessionId": "%s", "timestamp": "%s", "message": {"content": %s}}\n' "$1" "$NOW" "$2"
}
mline disp-1 '"You are an unattended session started by dispatch on host-a at 2026-11-03 21:59 UTC; nobody is watching. MACHWORD"' > "$M/m1.jsonl"
{ mline disp-2 '"You are an unattended session started by dispatch on host-a; MACHWORD"'; mline disp-2 '"OWNERWORD typed over Remote Control"'; } > "$M/m2.jsonl"
mline land-3 '"<command-message>finish is running…</command-message>\n<command-name>/finish</command-name>\n<command-args>claude/h/2026-11-01-x --unattended --merge</command-args>"' > "$M/m3.jsonl"
mline seed-4 "\"/pickup 'claude/h/2026-10-31-seed' --fresh\"" > "$M/m4.jsonl"
{ mline own-5 '"You are a great help, OWNERWORD: add a rule for this"'; mline own-5 '"<command-message>finish</command-message>\n<command-name>/finish</command-name>"'; } > "$M/m5.jsonl"
cp "$M/m1.jsonl" "$P/transcripts/open/m1-copy.jsonl"   # the archive's copy of a launcher's session: one session, counted once
out=$(ACCOUNTS_FILE="$T/accounts-m.json" "$W" --days 7)
check "$(echo "$out" | grep -c MACHWORD) $(echo "$out" | grep -c OWNERWORD) $(echo "$out" | grep -c 'claude/h/2026-1')" "0 2 0" \
  "a dispatch brief, autofinish-run's launch and a seed's pickup tab are left out; the owner's prompts stay"
check "$(echo "$out" | grep -c '^- /finish$')" 1 "  a /finish the owner typed is the owner's"
check "$(echo "$out" | grep -o '^_4 prompts a launcher typed, in 4 sessions (autofinish 1, dispatch 2, pickup 1)')" \
  "_4 prompts a launcher typed, in 4 sessions (autofinish 1, dispatch 2, pickup 1)" "  one line counts them by launcher, the archive's copy once"
check "$(ACCOUNTS_FILE="$T/accounts-m.json" "$W" --days 7 --json | python3 -c '
import json, sys
d = json.load(sys.stdin)
p = [x["text"] for s in d["sessions"] for x in s["prompts"]]
print(d["machine"], sum("MACHWORD" in t for t in p), sum("OWNERWORD" in t for t in p), sorted(s["session"] for s in d["sessions"] if s["session"][:4] in ("disp", "land", "seed", "own-")))')" \
  "{'prompts': 4, 'sessions': 4, 'by': {'autofinish': 1, 'dispatch': 2, 'pickup': 1}} 0 2 ['disp-2', 'own-5']" \
  "--json: the machine counts; a launcher's session with an owner's prompt keeps that prompt alone"
check "$("$W" --days 7 --json | python3 -c 'import json, sys; print(json.load(sys.stdin)["machine"])')" \
  "{'prompts': 1, 'sessions': 1, 'by': {'dispatch': 1}}" "  the archive's copy alone, without the login that ran it: the same session"
check "$("$W" --days 7 --json --scope node | python3 -c 'import json, sys; print(json.load(sys.stdin)["machine"])')" \
  "{'prompts': 0, 'sessions': 0, 'by': {}}" "  none read: zero, never absent"
# a session relaunched after it was archived: the archive holds one launch, the live copy that and a second
LATER=$(python3 -c 'import datetime as d; print((d.datetime.now(d.timezone.utc)+d.timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%S.000Z"))')
mline land-7 '"/finish claude/h/2026-11-01-y --unattended"' > "$P/transcripts/open/m7.jsonl"
{ mline land-7 '"/finish claude/h/2026-11-01-y --unattended"'
  printf '{"type": "user", "origin": {"kind": "human"}, "sessionId": "land-7", "timestamp": "%s", "message": {"content": "/finish claude/h/2026-11-01-y --unattended --merge"}}\n' "$LATER"; } > "$M/m7.jsonl"
cp "$M/m1.jsonl" "$M/m8.jsonl"; sed -i.bak 's/disp-1/fork-8/' "$M/m8.jsonl"; rm -f "$M/m8.jsonl.bak"   # a fork's copy of a brief, another id
check "$(ACCOUNTS_FILE="$T/accounts-m.json" "$W" --days 7 --json | python3 -c 'import json, sys; print(json.load(sys.stdin)["machine"])')" \
  "{'prompts': 6, 'sessions': 5, 'by': {'autofinish': 3, 'dispatch': 2, 'pickup': 1}}" \
  "  the archive's older copy and the live one merge (both launches counted), and a fork's copy of a brief counts once"
# a repo the archive names by its folder (`_x`) and the live slug by its tail (`-x`): one session, one brief
mkdir -p "$P/_x" "$P/transcripts/_x" "$T/u/.claude-m/projects/$(slug "$P/_x")"
mline disp-9 '"You are an unattended session started by dispatch on host-a; in _x"' > "$P/transcripts/_x/m9.jsonl"
cp "$P/transcripts/_x/m9.jsonl" "$T/u/.claude-m/projects/$(slug "$P/_x")/m9.jsonl"
check "$(ACCOUNTS_FILE="$T/accounts-m.json" "$W" --days 7 --json | python3 -c 'import json, sys; print(json.load(sys.stdin)["machine"])')" \
  "{'prompts': 7, 'sessions': 6, 'by': {'autofinish': 3, 'dispatch': 3, 'pickup': 1}}" \
  "  a repo whose archive name differs from its live slug: its brief counts once"

# weekly-run's and sextant-run's `claude -p "/aurora <section>"`, raw as Claude Code records it: the launcher's, one rule with asks
mline wk-10 '"<command-message>aurora</command-message>\n<command-name>/aurora</command-name>\n<command-args>dream</command-args>"' > "$M/m10.jsonl"
mline wk-11 '"/sextant"' > "$M/m11.jsonl"
check "$(ACCOUNTS_FILE="$T/accounts-m.json" "$W" --days 7 --json | python3 -c '
import json, sys
d = json.load(sys.stdin)
print(d["machine"]["by"].get("weekly"), [s["session"] for s in d["sessions"] if s["session"].startswith("wk-")])')" "2 []" \
  "  weekly-run's /aurora and sextant-run's /sextant are a launcher's, as asks' sieve reads them"

echo "transcript-mirror: another host's transcripts, pulled into the config dir, a second source labelled by host"
MT="$(cfg_own wharf/transcripts)"; MR="$MT/peer-a"
session "$MR/projects/transcripts/open/r1.jsonl" mir-arch-1 "MIRRORWORD archived on the other host"
session "$MR/.claude-f/projects/-Users-z-projects-open--claude-worktrees-t/r2.jsonl" mir-live-2 "MIRRORWORD live on the other host"
session "$MR/.claude/projects/-Users-z-projects-Sec/r3.jsonl" mir-sec-3 "PLUMWORD mirrored by mistake"
session "$MR/projects/transcripts/sec/r4.jsonl" mir-sec-4 "PLUMWORD archived there"
session "$MR/.claude/projects/-Users-z-work-q/r5.jsonl" mir-odd-5 "ODDWORD in no projects folder"
date +%s > "$MT/peer-a.at"
out=$("$W" --days 7); check $? 0 "exit 0"
check "$(echo "$out" | grep -c MIRRORWORD) $(echo "$out" | grep -c PLUMWORD) $(echo "$out" | grep -c ODDWORD)" "2 0 0" \
  "the mirror's open sessions quoted; a confidential scope's folder (in another case) and an unknown layout never"
check "$(echo "$out" | grep -c '^### .* · mir-[a-z]* · from peer-a$')" 2 "  each mirrored session labelled by its host"
check "$(echo "$out" | grep -o '^_2 sessions from peer-a.s mirror (pulled 0 min ago)._$')" "_2 sessions from peer-a's mirror (pulled 0 min ago)._" \
  "  one line counts them by host, with the last whole pull"
check "$(echo "$out" | grep -o '^_5 sessions of a confidential')" "_5 sessions of a confidential" \
  "  the mirror's fenced files counted by name with this host's; the unknown layout's not counted as a scope's"
check "$("$W" --days 7 --json | python3 -c '
import json, sys
d = json.load(sys.stdin)
print(sorted((s["session"], s["host"]) for s in d["sessions"] if s["host"]), sum(1 for s in d["sessions"] if s["host"] is None) > 0)')" \
  "[('mir-arch-1', 'peer-a'), ('mir-live-2', 'peer-a')] True" "--json: host, null for this host's sessions"
out=$("$W" --days 7 --scope pub)
check "$(echo "$out" | grep -c MIRRORWORD) $(echo "$out" | grep -c PLUMWORD) $(echo "$out" | grep -c ODDWORD)" "2 0 0" "--scope pub: its mirrored sessions, nothing else"
out=$("$W" --days 7 --scope node)
check "$(echo "$out" | grep -c MIRRORWORD) $(echo "$out" | grep -c PLUMWORD)" "0 5" "--scope node: the scope's own pass reads its mirrored folders too"
out=$(CLAUDE_REPOS_JSON="$T/torn.json" "$W" --days 7)
check "$(echo "$out" | grep -c 'MIRRORWORD\|PLUMWORD') $(echo "$out" | grep -c 'from peer-a')" "0 0" "a torn registry: no mirrored line quoted either"
session "$T/elsewhere/projects/transcripts/open/l1.jsonl" link-1 "LINKWORD through a link"
ln -s "$T/elsewhere" "$MT/linked"
check "$("$W" --days 7 | grep -c 'LINKWORD\|from linked')" 0 "a host folder that is a link is never read"
rm -f "$MT/linked"
mkdir -p "$MT/peer-c/.claude-l" "$MT/peer-d/.claude"
ln -s "$T/elsewhere/projects" "$MT/peer-c/projects"   # a layer below the host folder: its archive
session "$T/elsewhere/live/-Users-z-projects-open/l2.jsonl" link-2 "LINKWORD live through a link"
ln -s "$T/elsewhere/live" "$MT/peer-c/.claude-l/projects"   # a login's projects/
ln -s "$T/elsewhere/live/-Users-z-projects-open" "$MT/peer-d/.claude/projects"   # a repo folder (one level in)
mkdir -p "$MT/peer-d/.claude/x"; rm -f "$MT/peer-d/.claude/projects"; mkdir -p "$MT/peer-d/.claude/projects"
ln -s "$T/elsewhere/live/-Users-z-projects-open" "$MT/peer-d/.claude/projects/-Users-z-projects-open"
check "$("$W" --days 7 | grep -c 'LINKWORD\|from peer-c\|from peer-d')" 0 "  nor a layer below it, a login's projects/ or a repo folder that is one"
rm -rf "$MT/peer-c" "$MT/peer-d"
mkdir -p "$MT/peer-e/.claude/projects/-Users-z-projects-open"
ln -s "$T/nowhere.jsonl" "$MT/peer-e/.claude/projects/-Users-z-projects-open/gone.jsonl"   # a dangling link
out=$("$W" --days 7 2>&1); rc=$?
check "$rc $(echo "$out" | grep -c 'Traceback\|from peer-e')" "0 0" "  a dangling link in the mirror: skipped, never a crash"
rm -rf "$MT/peer-e"
mkdir -p "$T/old2/modules"; cp -R "$D/../regatta" "$T/old2/modules/regatta"; cp -R "$D" "$T/old2/modules/aurora"
sed -i.bak 's/^def mirror_fence(/def mirror_fence_gone(/' "$T/old2/modules/regatta/hooks/common.py" && rm -f "$T/old2/modules/regatta/hooks/common.py.bak"
out=$("$T/old2/modules/aurora/bin/week-digest" --days 7 2>&1)
check "$? $(echo "$out" | grep -c MIRRORWORD) $(echo "$out" | grep -c '^_the transcript mirror not read: the regatta core predates mirror_fence')" "0 0 1" \
  "a core without the mirror's fence: the mirror not read, said in one line"

echo "transcript-mirror config: wharf/transcript-mirror names the hosts read, or mirror: not configured"
mkdir -p "$(cfg_own wharf)" "$(cfg_own wharf-runs)"
MK="$(cfg_own wharf/transcript-mirror)"
echo here > "$(cfg_own wharf-runs/host)"
# configured with peer-a (pulled, 2 sessions), user@peer-b (never pulled, 0 sessions), this host (skipped), and a one-word-per-line note
printf 'peer-a\nuser@peer-b\nhere\nHere.org\n#\nthe\nother\nhost\n' > "$MK"
out=$("$W" --days 7); rc=$?
check "$rc $(echo "$out" | grep -c 'mirror: not configured') $(echo "$out" | grep -c 'here.s mirror\|the.s mirror\|other.s mirror\|host.s mirror')" "0 0 0" \
  "configured mirror: no not-configured line, this host skipped, and a split # note ends the list"
check "$(echo "$out" | grep -o '^_2 sessions from peer-a.s mirror (pulled 0 min ago), 0 sessions from peer-b.s mirror (no whole pull recorded)\._$')" \
  "_2 sessions from peer-a's mirror (pulled 0 min ago), 0 sessions from peer-b's mirror (no whole pull recorded)._" \
  "  names every configured host, including one with 0 sessions and no pull yet"
check "$("$W" --days 7 --json | python3 -c '
import json, sys
m = json.load(sys.stdin)["mirror"]
print(m["state"], m["configured"], sorted((k, v["sessions"], v["pulled_min_ago"] is not None) for k, v in m["hosts"].items()))')" \
  "hosts True [('peer-a', 2, True), ('peer-b', 0, False)]" "  --json: state hosts, configured true, both hosts and their pull stamps"
rm -rf "$MT"
# configured host pulled cleanly with 0 sessions in the window: still named, never silent and never not-configured
echo peer-b > "$MK"; mkdir -p "$MT"; date +%s > "$MT/peer-b.at"
check "$("$W" --days 7 | grep -o '^_0 sessions from peer-b.s mirror (pulled 0 min ago)\._$')" \
  "_0 sessions from peer-b's mirror (pulled 0 min ago)._" \
  "  a configured host with 0 sessions in the window still prints its mirror count and pull time"
# confidential --scope never claims 0 sessions from a peer (tend excludes confidential scopes)
check "$("$W" --days 7 --scope node | grep -c 'peer-b\|mirror:')" 0 \
  "  --scope on a confidential scope: no false 0-session peer line"
check "$("$W" --days 7 --scope node --json | python3 -c 'import json, sys; m = json.load(sys.stdin)["mirror"]; print(m["state"], m["hosts"], "problems" in m)')" \
  "scoped {} False" "  --json under it: state scoped, no host, no key problem (the text is silent)"
# torn registry with a configured mirror: says configured and not opened, never 0 sessions from peer-b
out=$(CLAUDE_REPOS_JSON="$T/torn.json" "$W" --days 7)
check "$(echo "$out" | grep -c 'from peer-b') $(echo "$out" | grep -c '^_mirror: configured (peer-b), not opened while the registry cannot be read\._$')" \
  "0 1" "  torn registry with a configured mirror: says not opened, never 0 sessions"
check "$(CLAUDE_REPOS_JSON="$T/torn.json" "$W" --days 7 --json | python3 -c 'import json, sys; m = json.load(sys.stdin)["mirror"]; print(m["state"], m["configured"], m["hosts"])')" \
  "not-opened True {}" "  --json: state not-opened, configured, no host counted"
# one read_registry() snapshot per run: a concurrent tear or write mid-call cannot split fences and footer
session "$MT/peer-b/projects/transcripts/open/s1.jsonl" snap-open-1 "SNAPOPEN from peer-b"
session "$MT/peer-b/projects/transcripts/sec/s2.jsonl" snap-sec-2 "SNAPSEC from peer-b"
cat > "$T/single_reg.py" <<'PY'
import contextlib, importlib.machinery, importlib.util, io, json, sys
from unittest.mock import patch

path, reg_path = sys.argv[1], sys.argv[2]
loader = importlib.machinery.SourceFileLoader("wd_snap", path)
spec = importlib.util.spec_from_loader("wd_snap", loader)
wd = importlib.util.module_from_spec(spec)
loader.exec_module(wd)
valid = json.loads(open(reg_path, encoding="utf-8").read())

def run(seq, argv):
    it = iter(seq)
    calls = []
    def fake_read(p=None):
        calls.append(1)
        return next(it)
    out, err = io.StringIO(), io.StringIO()
    with patch.object(wd.common, "read_registry", side_effect=fake_read), \
         patch.object(sys, "argv", ["week-digest"] + argv), \
         contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = wd.main()
    return rc, len(calls), out.getvalue(), err.getvalue()

r1, n1, o1, _ = run([(valid, False), (None, True)], ["--days", "7"])
assert (r1, n1) == (0, 1) and "SNAPOPEN" in o1 and "SNAPSEC" not in o1, (r1, n1, o1)
assert "_1 sessions from peer-b's mirror (pulled 0 min ago)._" in o1 and "not opened while" not in o1, o1

r2, n2, o2, _ = run([(None, True), (valid, False)], ["--days", "7"])
assert (r2, n2) == (0, 1) and "SNAPOPEN" not in o2 and "SNAPSEC" not in o2 and "from peer-b" not in o2, (r2, n2, o2)
assert "_mirror: configured (peer-b), not opened while the registry cannot be read._" in o2, o2

r3, n3, o3, e3 = run([(None, True), (valid, False)], ["--days", "7", "--scope", "node"])
assert (r3, n3, o3) == (2, 1, "") and "cannot be read, so no scope can be" in e3, (r3, n3, o3, e3)
print("ok")
PY
check "$(python3 "$T/single_reg.py" "$W" "$CLAUDE_REPOS_JSON")" "ok" \
  "  one read_registry() snapshot judges tear, fences and confidential scope together"
rm -rf "$MT"
# only this host listed (or empty): no peer configured -> mirror: not configured
printf 'here\nHere.org\n' > "$MK"
check "$("$W" --days 7 | grep -c '^_mirror: not configured (wharf/transcript-mirror)')" 1 \
  "  a key naming only this host: mirror: not configured"
check "$("$W" --days 7 --json | python3 -c 'import json, sys; m = json.load(sys.stdin)["mirror"]; print(m["configured"], m["hosts"])')" \
  "False {}" "  --json: configured false, hosts empty"
# a key opening with a note: tend reads no host, and week-digest says mirror: not configured with why
printf '#\nhosts\npeer-a\n' > "$MK"
check "$("$W" --days 7 | grep -c '^_mirror: not configured (.*opens with a note — no host read, nothing pulled)')" 1 \
  "  a key opening with a note: mirror: not configured, naming the reason"
# a bad word beside a valid host: the host and the problem both said
printf 'peer-b\n-oProxyCommand=x\n' > "$MK"
out=$("$W" --days 7)
check "$(echo "$out" | grep -c '^_0 sessions from peer-b.s mirror') $(echo "$out" | grep -c 'is no ssh destination — not pulled')" "1 1" \
  "  a bad destination beside a host: both the host and the problem said"
# an unreadable key file: reported, never silent and never called unconfigured
chmod 000 "$MK"
out=$("$W" --days 7)
if [ "$(id -u)" -ne 0 ]; then
  check "$(echo "$out" | grep -c '^_mirror: .*transcript-mirror .* — this host.s transcripts only\._$') $(echo "$out" | grep -c 'mirror: not configured')" "1 0" \
    "  an unreadable key file: its read error said, not called unconfigured"
  check "$("$W" --days 7 --json | python3 -c 'import json, sys; m = json.load(sys.stdin)["mirror"]; print(m["state"], m["configured"], len(m["problems"]))')" \
    "unreadable None 1" "  --json: state unreadable, configured unknown, the read error in problems"
  check "$(CLAUDE_REPOS_JSON="$T/torn.json" "$W" --days 7 --json | python3 -c 'import json, sys; m = json.load(sys.stdin)["mirror"]; print(m["state"], m["configured"])')" \
    "not-opened None" "  unreadable on a torn registry: state not-opened, as the text says"
  check "$("$W" --days 7 --scope node --json | python3 -c 'import json, sys; m = json.load(sys.stdin)["mirror"]; print(m["state"], "problems" in m)')" \
    "scoped False" "  unreadable under a confidential --scope: state scoped, nothing of the key"
else
  echo "  skip: running as root, chmod 000 does not stop a read (the unreadable-key cases)"
fi
chmod 644 "$MK"; rm -f "$MK" "$(cfg_own wharf-runs/host)"

echo "an older core (no transcript.machine_start): the read refuses in one line, --promote-tags still runs"
mkdir -p "$T/old/modules"; cp -R "$D/../regatta" "$T/old/modules/regatta"; cp -R "$D" "$T/old/modules/aurora"
printf 'TAIL_BYTES = 2_000_000\n' > "$T/old/modules/regatta/hooks/transcript.py"
out=$("$T/old/modules/aurora/bin/week-digest" --days 7 2>&1); check "$? $out" \
  "2 week-digest: the regatta core predates transcript.machine_start — update the regatta plugin" "  the week's read: exit 2, the one line"
"$T/old/modules/aurora/bin/week-digest" --promote-tags > /dev/null 2>&1; check $? 0 "  --promote-tags: exit 0"

[ "$fails" -eq 0 ] && echo "week-digest: all ok" || { echo "week-digest: $fails failed"; exit 1; }
