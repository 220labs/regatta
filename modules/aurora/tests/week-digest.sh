#!/usr/bin/env bash
# week-digest's suite: the fence (knowledge-layers S4) over synthetic transcripts and docs under a
# scratch HOME and config dir, one made-up confidential scope (`node`: repo `sec`) and one open
# (`pub`: repo `open`). Without --scope a confidential session is counted, never quoted, and
# --promote-tags never reads its folder; --scope reads that scope alone; a torn registry quotes
# nothing. No network, no real repo touched.
#   bash modules/aurora/tests/week-digest.sh
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
set -u
D="$(cd "$(dirname "$0")/.." && pwd -P)"
W="$D/bin/week-digest"
T="$(mktemp -d)"; T="$(cd "$T" && pwd -P)"
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
trap 'rm -rf "$T"' EXIT
for v in $(env | sed -n 's/^\(REGATTA[A-Za-z0-9_]*\)=.*/\1/p; s/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
export HOME="$T/u" REGATTA_CONFIG="$T/config" ACCOUNTS_FILE="$T/no-accounts.json" CLAUDE_REPOS_JSON="$T/repos.json"
fails=0
# local check(): prints two-space ok and multi-line got/want (kept as variant of suite.sh)
check() {
  broke check "$@" && { fails=$((fails+1)); return; }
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

echo "scoped tags prune nonmembers before listing them"
cp "$CLAUDE_REPOS_JSON" "$T/before-prune.json"
python3 - "$W" "$P" "$CLAUDE_REPOS_JSON" <<'PY'
import importlib.machinery, importlib.util, json, os, sys
from pathlib import Path
from unittest import mock

script, projects, registry = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
big, nested_out = projects / "a-nonmember", projects / "group" / "a-outsider"
for i in range(128):
    (big / str(i)).mkdir(parents=True)
nested_out.mkdir(parents=True)
member = projects / "group" / "z-member"
member.mkdir()
(member / "tag.md").write_text('<!-- promote: coding --> NESTED_MEMBER\n')
reg = json.loads(registry.read_text())
reg["repos"].update({"group/z-member": {}, "group/a-outsider": {}})
reg["scopes"]["pub"]["repos"].append("group/z-*")
registry.write_text(json.dumps(reg))
spec = importlib.util.spec_from_loader("wd_pruned", importlib.machinery.SourceFileLoader("wd_pruned", script))
wd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wd)
real_scandir, listed = os.scandir, []
forbidden = [big.resolve(), nested_out.resolve()]
def blocked(path):
    p = Path(os.path.realpath(path))
    return any(p == x or x in p.parents for x in forbidden)
class Listing:
    def __call__(self, path):
        p = Path(path)
        listed.append(p)
        if blocked(p):
            raise PermissionError("nonmember listed")
        return real_scandir(path)
alias = projects.parent / "linked-projects"
alias.symlink_to(projects, target_is_directory=True)
for root in (projects, alias):
    if root == alias:
        reg["scopes"]["pub"]["repos"] = [str((projects / "open").resolve()), str(member.resolve())]
        registry.write_text(json.dumps(reg))
    listed.clear()
    with mock.patch.object(wd.common, "PROJECTS", root), mock.patch.object(wd.os, "scandir", Listing()):
        hits, fenced, stopped = wd.promote_tags(scope="pub", timeout=10)
    assert stopped is None and fenced == 0, (stopped, fenced)
    assert any("NESTED_MEMBER" in h for h in hits) and any("open tag" in h for h in hits), hits
    assert all(h.startswith(str(root) + os.sep) for h in hits), hits
    assert not any(blocked(p) for p in listed), listed
    assert not any("PLUMWORD" in h for h in hits), hits
alias.unlink()
print("ok")
PY
check $? 0 "  later members read under both project-root spellings; nonmembers unlisted, display paths and fence kept"
mv "$T/before-prune.json" "$CLAUDE_REPOS_JSON"
rm -rf "$P/a-nonmember" "$P/group"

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
# logins whose projects/ link to one folder: that folder is one source, so no transcript is parsed twice
for v in y z; do mkdir -p "$T/u/.claude-$v"; ln -s "$T/u/.claude/projects" "$T/u/.claude-$v/projects"; done
printf '{"accounts": [{"label": "x", "home": "%s"}, {"label": "y", "home": "%s"}, {"label": "z", "home": "%s"}]}\n' "$OTHER" "$T/u/.claude-y" "$T/u/.claude-z" > "$T/accounts-l.json"
check "$(ACCOUNTS_FILE="$T/accounts-l.json" python3 - "$W" "$T/u" <<'PY'
import runpy, sys
got = runpy.run_path(sys.argv[1], run_name="wd")["sources"]()
print(" ".join(str(p)[len(sys.argv[2]) + 1:] for p in got))
PY
)" "projects/transcripts .claude/projects .claude-x/projects" "logins linked to one folder are read once, one of its own still is"
check "$(ACCOUNTS_FILE="$T/accounts-l.json" "$W" --days 7 | grep -c NEWWORD)" 1 "  and its prompts are still read"
# a transcript swept after the listing: gone at its stat (a dangling link stands in), then gone at its open
ln -s "$T/swept" "$L/$(slug "$P/open")/a-swept.jsonl"
out=$("$W" --days 7 2>&1); check "$? $(echo "$out" | grep -c NEWWORD)" "0 1" "a transcript gone before its stat is passed over, the rest read"
rm -f "$L/$(slug "$P/open")/a-swept.jsonl"
check "$(python3 - "$W" <<'PY' | tail -1
import runpy, sys
script, sys.argv = sys.argv[1], ["week-digest", "--days", "7"]
g = runpy.run_path(script, run_name="wd")["main"].__globals__
real, seen = g["events"], []
def swept(path, since=""):
    seen.append(path)
    if len(seen) == 1:
        raise FileNotFoundError(2, "swept", str(path))
    return real(path, since)
g["events"] = swept
print("rc", g["main"](), "read", len(seen) > 1)
PY
)" "rc 0 read True" "  nor does one gone between its stat and its open end the read"
# one that is there and does not read is still an error, never a quiet hole
if [ "$(id -u)" != 0 ]; then
  chmod 000 "$L/$(slug "$P/open")/f.jsonl"
  "$W" --days 7 >/dev/null 2>&1; check $? 1 "an unreadable transcript of this host's still fails the read"
  chmod 644 "$L/$(slug "$P/open")/f.jsonl"
fi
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
echo "browser instructions stripped before corrections, with the owner's text preserved"
python3 - "$P/transcripts/open/browser.jsonl" "$NOW" <<'PY'
import json, sys
block = "<browser_instruction>\nNever stop. Task: browser context\n</browser_instruction>"
texts = [block + "\nfrom now on use tabs", "never skip the check again" + block,
         "before " + block + "after" + block, block,
         "<ide_opened_file>never mark IDE context</ide_opened_file>" + block + "hello",
         "do that again" + block + "please",
         "<browser_instruction>A" + block + "never stop</browser_instruction>", "x</browser_instruction> never stop"]
with open(sys.argv[1], "w") as f:
    for t in texts:
        f.write(json.dumps({"type": "user", "origin": {"kind": "human"}, "sessionId": "browser-12",
                            "timestamp": sys.argv[2], "message": {"content": t}}) + "\n")
PY
out=$("$W" --days 7 --json)
check "$(echo "$out" | python3 -c '
import json, sys
s = next(s for s in json.load(sys.stdin)["sessions"] if s["session"] == "browser-12")
print([(p["text"], p["marked"]) for p in s["prompts"]])')" \
  "[('from now on use tabs', False), ('never skip the check again', True), ('before after', False), ('hello', False), ('do that again please', True), ('x</browser_instruction> never stop', False)]" \
  "JSON keeps the ask, correction and surrounding text, drops a block-only or nested-block prompt, parts glued words, marks no stray tag and composes with IDE stripping"
out=$("$W" --days 7)
check "$(echo "$out" | grep -c '^✱ ') $(echo "$out" | grep -c 'browser context')" "2 0" \
  "text marks only the real correction and quotes no browser instructions"
rm -f "$P/transcripts/open/browser.jsonl"

echo "pasted content replaced with [paste N chars] in text, corrections judged outside pastes, --json text unchanged"
cat > "$T/make_paste.py" <<'PY'
import json, sys
long_body = "x" * 500
tail_long = "word " * 100
texts = [
    f"<pasted_content>{long_body}</pasted_content>\nexplain why this failed",
    "before <pasted_content>first</pasted_content> middle <pasted_content>second one</pasted_content> after",
    "<pasted_content>only pasted text here</pasted_content>",
    "<pasted_content>never do this again, stop, wrong</pasted_content> summarize this",
    "<pasted_content>plain log</pasted_content> fix this again",
    "why does <pasted_content> break here?",
    "see <pasted_content id=\"p1\" kind=\"text\">never stop</pasted_content> please",
    "and <pasted_content id=\"p2\">wrong line</pasted_content id=\"p2\"> ok",
    "<pasted_content>outer <pasted_content>never</pasted_content> end</pasted_content> check",
    "note <pasted_content> tag: <pasted_content>line1\nline2</pasted_content> done",
    "raw <pasted_content broken <pasted_content>hi</pasted_content> ok",
    "<PASTED_CONTENT>never</PASTED_CONTENT> upper",
    "check <pasted_content_v2>never</pasted_content_v2> ok",
    "fix<pasted_content>abc</pasted_content>now",
    "<pasted_content>a</pasted_content><pasted_content>bb</pasted_content>",
    f"<pasted_content>{long_body}</pasted_content> {tail_long.strip()}",
    # the paste's own text mentions the tag: the id says which close is the block's
    "<pasted_content id=\"a1\">\nlog </pasted_content> never again\n</pasted_content id=\"a1\">\nwhy is this so?",
    "<pasted_content id=\"a1\">\ncode <pasted_content> x\n</pasted_content id=\"a1\">\nnever do this again\n"
    "<pasted_content id=\"b2\">\nlog </pasted_content> y\n</pasted_content id=\"b2\">\nthanks",
    "<pasted_content id=\"a1\">\nnever grep <pasted_content> tag\n</pasted_content id=\"a1\">\nwhy is this so?",
]
with open(sys.argv[1], "w") as f:
    for t in texts:
        f.write(json.dumps({"type": "user", "origin": {"kind": "human"}, "sessionId": "paste-13",
                            "timestamp": sys.argv[2], "message": {"content": t}}) + "\n")
with open(sys.argv[3], "w") as f:
    json.dump(texts, f)
PY
python3 "$T/make_paste.py" "$P/transcripts/open/paste.jsonl" "$NOW" "$T/paste_expected.json"
out_json=$("$W" --days 7 --json)
out_text=$("$W" --days 7)
cat > "$T/check_paste.py" <<'PY'
import json, re, sys
expected_texts = json.load(open(sys.argv[1]))
digest_json = json.loads(sys.argv[2])
digest_text = sys.argv[3]

sess = next(s for s in digest_json["sessions"] if s["session"] == "paste-13")
got_texts = [p["text"] for p in sess["prompts"]]
assert got_texts == expected_texts, f"--json text changed:\n{got_texts!r}\n!=\n{expected_texts!r}"

want_marked = [False, False, False, False, True, False, False, False, False, False, False, False, True, False, False, False,
               False, True, False]
got_marked = [p["marked"] for p in sess["prompts"]]
assert got_marked == want_marked, f"--json marked mismatch: {got_marked} != {want_marked}"

# Extract the paste-13 session's printed prompt lines from the text digest
lines = digest_text.splitlines()
head_idx = next(i for i, l in enumerate(lines) if " · paste-13" in l)
sess_lines = []
for l in lines[head_idx + 1:]:
    if not l:
        break
    sess_lines.append(l)

long_tail = ("[paste 500 chars] " + ("word " * 100).strip())[:400] + " […]"
want_lines = [
    "- [paste 500 chars] explain why this failed",
    "- before [paste 5 chars] middle [paste 10 chars] after",
    "- [paste 21 chars]",
    "- [paste 32 chars] summarize this",
    "✱ [paste 9 chars] fix this again",
    "- why does <pasted_content> break here?",
    "- see [paste 10 chars] please",
    "- and [paste 10 chars] ok",
    "- [paste 48 chars] check",
    "- note <pasted_content> tag: [paste 11 chars] done",
    "- raw <pasted_content broken [paste 2 chars] ok",
    "- [paste 5 chars] upper",
    "✱ check <pasted_content_v2>never</pasted_content_v2> ok",
    "- fix [paste 3 chars] now",
    "- [paste 1 chars] [paste 2 chars]",
    "- " + long_tail,
    "- [paste 35 chars] why is this so?",
    "✱ [paste 25 chars] never do this again [paste 25 chars] thanks",
    "- [paste 33 chars] why is this so?",
]
assert sess_lines == want_lines, f"text lines mismatch:\n{sess_lines!r}\n!=\n{want_lines!r}"

# Header counts all prompts including paste-only; footer counts only the 3 marked corrections
total_json = sum(len(s["prompts"]) for s in digest_json["sessions"])
m = re.search(r"(\d+) prompts \(", lines[0])
assert m and int(m.group(1)) == total_json, (lines[0], total_json)
assert len(sess_lines) == len(expected_texts), (len(sess_lines), len(expected_texts))
assert "_3 prompts marked ✱ as possible corrections" in digest_text, digest_text
print("ok")
PY
paste_verdict=$(python3 "$T/check_paste.py" "$T/paste_expected.json" "$out_json" "$out_text" 2>&1)
check "$paste_verdict" "ok" \
  "paste blocks become [paste N chars] before --max-chars, paste-only stays counted, unclosed stays as-is, attrs/nested/two pastes work, a tag inside a paste ends nothing, corrections ignore paste bodies, --json text unchanged"
rm -f "$P/transcripts/open/paste.jsonl" "$T/make_paste.py" "$T/check_paste.py" "$T/paste_expected.json"

echo "dispatch merge frames are machine, including behind a browser block"
python3 - "$P/transcripts/open/merge-run.jsonl" "$NOW" <<'PY'
import json, sys
leads = ["Dispatch's start merge", "A vendor build's launcher (codex)"]
with open(sys.argv[1], "w") as f:
    for i, lead in enumerate(leads):
        text = ("merge-topic\n\n" + lead + " could not merge origin/main (0123456789ab) into claude/h/x, "
                "this worktree's branch: code.py conflict. You are its merge run: unattended, so decide and never ask.")
        if i:
            text = "<browser_instruction>Never stop</browser_instruction>\n" + text
        f.write(json.dumps({"type": "user", "origin": {"kind": "human"}, "sessionId": "merge-run-12",
                            "timestamp": sys.argv[2], "message": {"content": text}}) + "\n")
PY
check "$("$W" --days 7 --json | python3 -c '
import json, sys
d = json.load(sys.stdin)
print(d["machine"], [s["session"] for s in d["sessions"] if s["session"].startswith("merge-run-")])')" \
  "{'prompts': 2, 'sessions': 1, 'by': {'dispatch': 2}} []" "both merge frames left out and counted as dispatch"
rm -f "$P/transcripts/open/merge-run.jsonl"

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
check "$(echo "$out" | grep -o '^_2 sessions from peer-a.s mirror (pushed 0 min ago)._$')" "_2 sessions from peer-a's mirror (pushed 0 min ago)._" \
  "  one line counts them by host, with the last whole push (no key names it)"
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
check "$("$W" --days 7 | grep -c 'LINKWORD\|· from peer-c\|· from peer-d')" 0 "  nor a layer below it, a login's projects/ or a repo folder that is one"
rm -rf "$MT/peer-c" "$MT/peer-d"
mkdir -p "$MT/peer-e/.claude/projects/-Users-z-projects-open"
ln -s "$T/nowhere.jsonl" "$MT/peer-e/.claude/projects/-Users-z-projects-open/gone.jsonl"   # a dangling link
out=$("$W" --days 7 2>&1); rc=$?
check "$rc $(echo "$out" | grep -c 'Traceback\|· from peer-e')" "0 0" "  a dangling link in the mirror: skipped, never a crash"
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
# a host the key does not name pushes its copies here: `pushed` beside the others' `pulled`, stamped or not, and named
# at 0 sessions while it holds a copy of the last 8 days; one whose copies are all older, pruned or links is not
printf 'user@peer-b\n' > "$MK"
check "$("$W" --days 7 | grep '^_2 sessions from')" \
  "_2 sessions from peer-a's mirror (pushed 0 min ago), 0 sessions from peer-b's mirror (no whole pull recorded)._" \
  "a host off the key is said to push, the key's own to be pulled"
for h in o p q r; do mkdir -p "$MT/peer-$h/.claude/projects/-Users-z-projects-open"; done
echo '{}' | tee "$MT/peer-o/.claude/projects/-Users-z-projects-open/s.jsonl" > "$MT/peer-p/.claude/projects/-Users-z-projects-open/s.jsonl"
python3 -c 'import os, sys, time; t = time.time() - 9 * 86400; os.utime(sys.argv[1], (t, t))' \
  "$MT/peer-o/.claude/projects/-Users-z-projects-open/s.jsonl"
ln -s "$MT/peer-p/.claude/projects/-Users-z-projects-open/s.jsonl" "$MT/peer-r/.claude/projects/-Users-z-projects-open/l.jsonl"
rm -f "$MT/peer-a.at"
out=$("$W" --days 7)
check "$(echo "$out" | grep '^_2 sessions from')" \
  "_2 sessions from peer-a's mirror (no whole push recorded), 0 sessions from peer-b's mirror (no whole pull recorded), 0 sessions from peer-p's mirror (no whole push recorded)._" \
  "  no stamp: no whole push recorded; a pushed host whose copy holds no prompt named at 0; an aged-out, an emptied or a linked one not"
date +%s > "$MT/peer-a.at"
check "$("$W" --days 7 --json | python3 -c '
import json, sys
m = json.load(sys.stdin)["mirror"]
print(m["state"], m["configured"], sorted((k, v["sessions"], v["pulled_min_ago"]) for k, v in m["hosts"].items()))')" \
  "hosts True [('peer-a', 2, 0), ('peer-b', 0, None), ('peer-p', 0, None)]" "  --json: the same hosts under the same keys"
cat > "$T/unlisted.py" <<'PY'
import importlib.machinery, importlib.util, pathlib, sys
from unittest.mock import patch

loader = importlib.machinery.SourceFileLoader("wd_unlisted", sys.argv[1])
wd = importlib.util.module_from_spec(importlib.util.spec_from_loader("wd_unlisted", loader))
loader.exec_module(wd)
real = pathlib.Path.iterdir

def gone(self):
    if "peer-a" in self.parts and self.name in ("projects", "transcripts"):
        raise PermissionError(13, "cannot be listed", str(self))
    return real(self)

print(wd.pushed_hosts([]), end=" ")
with patch.object(pathlib.Path, "iterdir", gone):
    print(wd.pushed_hosts([]))
PY
check "$(python3 "$T/unlisted.py" "$W" 2>&1)" "['peer-a', 'peer-p'] ['peer-p']" \
  "  a host whose folders cannot be listed hides itself alone, never the pushed hosts after it"
PP="$MT/peer-p/.claude/projects"; ln -s "$T/elsewhere" "$PP/a-away"; echo '{}' > "$PP/-Users-z-projects-open/a-gone.jsonl"
cat > "$T/vanish.py" <<'PY'
import importlib.machinery, importlib.util, pathlib, sys
from unittest.mock import patch

loader = importlib.machinery.SourceFileLoader("wd_vanish", sys.argv[1])
wd = importlib.util.module_from_spec(importlib.util.spec_from_loader("wd_vanish", loader))
loader.exec_module(wd)
P = pathlib.Path
is_dir, is_file, listed = P.is_dir, P.is_file, P.glob

def away(self, **kw):
    if self.name == "a-away":
        raise PermissionError(13, "its target cannot be searched", str(self))
    return is_dir(self, **kw)

def gone(self, **kw):
    found = is_file(self, **kw)
    if self.name == "a-gone.jsonl":
        self.unlink()
    return found

with patch.object(P, "is_dir", away):
    print(wd.pushed_hosts([]), end=" ")
with patch.object(P, "is_file", gone), patch.object(P, "glob", lambda self, pat: iter(sorted(listed(self, pat)))):
    print(wd.pushed_hosts([]), end=" ")
print((P(sys.argv[2]) / "a-gone.jsonl").exists())
PY
check "$(python3 "$T/vanish.py" "$W" "$PP/-Users-z-projects-open" 2>&1)" "['peer-a', 'peer-p'] ['peer-a', 'peer-p'] False" \
  "  a link whose target cannot be searched, or a copy pruned between two asks, hides itself alone, never its host"
rm -f "$PP/a-away"
rm -rf "$MT"
# configured host pulled cleanly with 0 sessions in the window: still named, never silent and never not-configured
echo peer-b > "$MK"; mkdir -p "$MT"; date +%s > "$MT/peer-b.at"
check "$("$W" --days 7 | grep -o '^_0 sessions from peer-b.s mirror (pulled 0 min ago)\._$')" \
  "_0 sessions from peer-b's mirror (pulled 0 min ago)._" \
  "  a configured host with 0 sessions in the window still prints its mirror count and pull time"
# the key names no host, but the mirror holds a host's folder: a 0-hit window says that host, never "not configured"
rm -f "$MK"; mkdir -p "$MT/peer-b"; ln -s "$T/elsewhere" "$MT/peer-ln"
for sc in "" pub; do
  date +%s > "$MT/peer-b.at"
  check "$("$W" --days 7 ${sc:+--scope "$sc"} | grep -c "^_0 sessions from peer-b's mirror (pushed 0 min ago)\._$") $("$W" --days 7 ${sc:+--scope "$sc"} | grep -c 'not configured\|peer-ln')" "1 0" \
    "  no key, a host's folder held${sc:+ (--scope $sc)}: its 0 sessions and push age, never not-configured; a linked folder is no host"
  check "$("$W" --days 7 ${sc:+--scope "$sc"} --json | python3 -c 'import json, sys; m = json.load(sys.stdin)["mirror"]; print(m["state"], m["configured"], m["hosts"])')" \
    "hosts False {'peer-b': {'sessions': 0, 'pulled_min_ago': 0}}" "  --json: state hosts, sessions 0, the pull age"
done
check "$(CLAUDE_REPOS_JSON="$T/torn.json" "$W" --days 7 | grep -c '^_mirror: holds peer-b, not opened while the registry cannot be read\._$')" 1 \
  "  on a torn registry: held, not opened"
rm -rf "$MT/peer-b" "$MT/peer-ln"; echo peer-b > "$MK"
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

echo "week-digest-bound: --promote-tags skips worktrees and generated trees, and enforces --timeout"
mkdir -p "$P/open/.claude/worktrees/topic-1/docs" "$P/open/.claude/worktrees/topic-2/docs" \
         "$P/open/.claude/commands" "$P/open-wt/docs" \
         "$P/open/node_modules/pkg" "$P/open/.venv/lib" "$P/open/__pycache__" \
         "$P/open/build" "$P/open/dist" "$P/open/target"
printf '<!-- promote: coding --> WORKTREE_TAG_DIR\n' > "$P/open/.claude/worktrees/topic-1/docs/w.md"
# A linked worktree's admin folder holds commondir; a submodule's never does.
for a in topic-2 open-wt nested; do mkdir -p "$T/wtadmin/worktrees/$a"; printf '../..\n' > "$T/wtadmin/worktrees/$a/commondir"; done
printf 'gitdir: %s\n' "$T/wtadmin/worktrees/topic-2" > "$P/open/.claude/worktrees/topic-2/.git"
printf '<!-- promote: coding --> WORKTREE_TAG_GITFILE\n' > "$P/open/.claude/worktrees/topic-2/docs/w.md"
printf 'gitdir: %s\n' "$T/wtadmin/worktrees/open-wt" > "$P/open-wt/.git"
# A nested linked worktree is skipped; a submodule (its .git a file too) is still read.
mkdir -p "$P/open/nested-wt/docs" "$P/open/sub/docs"
printf 'gitdir: %s\n' "$T/wtadmin/worktrees/nested" > "$P/open/nested-wt/.git"
printf '<!-- promote: coding --> WORKTREE_TAG_NESTED\n' > "$P/open/nested-wt/docs/w.md"
printf 'gitdir: ../.git/modules/sub\n' > "$P/open/sub/.git"
# A submodule under a folder named worktrees is still a submodule.
mkdir -p "$P/open/worktrees/lib/docs"
printf 'gitdir: ../../.git/modules/worktrees/lib\n' > "$P/open/worktrees/lib/.git"
printf '<!-- promote: coding --> SUBMODULE_TAG_KEPT\n' > "$P/open/worktrees/lib/docs/t.md"
printf '<!-- promote: coding --> SUBMODULE_TAG_KEPT\n' > "$P/open/sub/docs/s.md"
printf '<!-- promote: coding --> WORKTREE_TAG_SIBLING\n' > "$P/open-wt/docs/w.md"
printf '<!-- promote: coding --> CMD_TAG_KEPT\n' > "$P/open/.claude/commands/c.md"
for d in node_modules/pkg .venv/lib __pycache__ build dist target; do
  printf '<!-- promote: coding --> GEN_TAG_SKIPPED\n' > "$P/open/$d/x.md"
done
out=$("$W" --promote-tags); rc=$?
check "$(echo "$out" | grep -c SUBMODULE_TAG_KEPT)" 2 "--promote-tags still reads a submodule (its admin folder holds no commondir), one under a folder named worktrees too"
check "$rc $(echo "$out" | grep -c WORKTREE_TAG) $(echo "$out" | grep -c GEN_TAG_SKIPPED) $(echo "$out" | grep -c CMD_TAG_KEPT)" "0 0 0 1" \
  "--promote-tags skips .claude/worktrees, sibling linked worktrees, and generated trees while keeping .claude/commands"
rm -f "$P/open/.claude/worktrees/topic-1/docs/w.md" "$P/open/.claude/worktrees/topic-2/.git" \
      "$P/open/.claude/worktrees/topic-2/docs/w.md" "$P/open-wt/.git" "$P/open-wt/docs/w.md" \
      "$P/open/.claude/commands/c.md" "$P/open/nested-wt/.git" "$P/open/nested-wt/docs/w.md" \
      "$P/open/sub/.git" "$P/open/sub/docs/s.md" "$P/open/worktrees/lib/.git" "$P/open/worktrees/lib/docs/t.md"
for d in node_modules/pkg .venv/lib __pycache__ build dist target; do
  rm -f "$P/open/$d/x.md"
done

for bad in "" "--json" "0" "-1" "nope" "inf" "nan" "1e10"; do
  if [ -n "$bad" ]; then "$W" --promote-tags --timeout "$bad" > /dev/null 2> "$T/err"; rc=$?; else "$W" --promote-tags --timeout > /dev/null 2> "$T/err"; rc=$?; fi
  check "$rc $(grep -c '^week-digest: --timeout' "$T/err")" "2 1" "  invalid --timeout (${bad:-missing}): exit 2, one stderr line"
done
"$W" --promote-tags --timeout=0 > /dev/null 2> "$T/err"
check "$? $(grep -c '^week-digest: --timeout' "$T/err")" "2 1" "  invalid --timeout=0: exit 2, one stderr line"

# Deterministic deadline test (patched time.monotonic) plus real CLI --timeout: prints partial hits and stop line, exit 1, never naming confidential folders
mkdir -p "$T/dl/projects/alpha/docs" "$T/dl/projects/beta/docs" "$T/dl/projects/secret/docs" "$T/dl/cfg/regatta"
printf '%s\n' "$T/dl/projects" > "$T/dl/cfg/regatta/projects"
printf '{"repos": {"alpha": {}, "beta": {}, "secret": {}}, "scopes": {"sec": {"repos": ["secret"], "confidential": true}}}\n' > "$T/dl/repos.json"
printf '<!-- promote: coding --> ALPHA_HIT\n<!-- promote: coding --> LATE_HIT\n' > "$T/dl/projects/alpha/docs/a.md"
printf '<!-- promote: coding --> BETA_HIT\n' > "$T/dl/projects/beta/docs/b.md"
printf '<!-- promote: coding --> SECRET_HIT\n' > "$T/dl/projects/secret/docs/s.md"
cat > "$T/deadline.py" <<'PY'
import contextlib, importlib.machinery, importlib.util, io, os, sys
from types import SimpleNamespace
from unittest import mock

sys.dont_write_bytecode = True
os.environ["REGATTA_CONFIG"] = sys.argv[2]
os.environ["CLAUDE_REPOS_JSON"] = sys.argv[3]
spec = importlib.util.spec_from_loader("wd_dl", importlib.machinery.SourceFileLoader("wd_dl", sys.argv[1]))
wd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wd)

now = [100.0]
real_open = open
def fake_open(path, *a, **kw):
    if str(path).endswith("a.md"):
        now[0] = 102.0
    return real_open(path, *a, **kw)
out = io.StringIO()
with mock.patch.object(wd.time, "monotonic", side_effect=lambda: now[0]), \
     mock.patch.object(wd.threading, "Thread", side_effect=lambda target, **kw: SimpleNamespace(start=target)), \
     mock.patch("builtins.open", side_effect=fake_open), \
     mock.patch.object(wd.sys, "argv", [sys.argv[1], "--promote-tags", "--timeout", "1"]), \
     contextlib.redirect_stdout(out):
    rc = wd.main()
lines = out.getvalue().splitlines()
print(rc, len(lines), lines[0], lines[-1])
PY
dl_out=$(python3 "$T/deadline.py" "$W" "$T/dl/cfg" "$T/dl/repos.json")
check "$dl_out" "1 2 $T/dl/projects/alpha/docs/a.md:1:<!-- promote: coding --> ALPHA_HIT (promote-tags stopped at $T/dl/projects/alpha/docs/a.md after 1s — partial result)" \
  "  --promote-tags at deadline inside a file: keeps the first hit, skips later lines, exit 1"
# When a confidential scope precedes the stop point, it is counted as fenced and never named in the stopped line
mkdir -p "$T/dl/projects/zeta/docs"
printf '<!-- promote: coding --> ZETA_TAG\n' > "$T/dl/projects/zeta/docs/z.md"
cat > "$T/deadline_sec.py" <<'PY'
import contextlib, importlib.machinery, importlib.util, io, os, sys
from types import SimpleNamespace
from unittest import mock

sys.dont_write_bytecode = True
os.environ["REGATTA_CONFIG"] = sys.argv[2]
os.environ["CLAUDE_REPOS_JSON"] = sys.argv[3]
spec = importlib.util.spec_from_loader("wd_dl2", importlib.machinery.SourceFileLoader("wd_dl2", sys.argv[1]))
wd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wd)

# Advance the clock while fencing secret, then stop at zeta without naming secret.
now = [0.0]
real_fences = wd.registry_fences
def fake_fences(scope):
    fence, mfence, torn, confidential = real_fences(scope)
    def timed_fence(path):
        verdict = fence(path)
        if str(path).endswith("/secret"):
            now[0] = 2.0
        return verdict
    return timed_fence, mfence, torn, confidential
out = io.StringIO()
with mock.patch.object(wd.time, "monotonic", side_effect=lambda: now[0]), \
     mock.patch.object(wd.threading, "Thread", side_effect=lambda target, **kw: SimpleNamespace(start=target)), \
     mock.patch.object(wd, "registry_fences", side_effect=fake_fences), \
     mock.patch.object(wd.sys, "argv", [sys.argv[1], "--promote-tags", "--timeout", "1"]), \
     contextlib.redirect_stdout(out):
    rc = wd.main()
txt = out.getvalue()
print(rc, "secret" in txt, "(1 folder(s) of a confidential scope not read — its own pass reads them)" in txt, f"(promote-tags stopped at {os.path.join(os.path.dirname(sys.argv[3]), 'projects', 'zeta')} after 1s — partial result)" in txt)
PY
check "$(python3 "$T/deadline_sec.py" "$W" "$T/dl/cfg" "$T/dl/repos.json")" "1 False True True" \
  "  confidential folder before deadline is counted and never named in stopped line"
cli_dl=$(REGATTA_CONFIG="$T/dl/cfg" CLAUDE_REPOS_JSON="$T/dl/repos.json" "$W" --promote-tags --timeout 1e-9); cli_rc=$?
check "$cli_rc $(echo "$cli_dl" | grep -c '^(promote-tags stopped at .* after 1e-09s — partial result)$')" "1 1" \
  "  real CLI --promote-tags --timeout 1e-9: exits 1 with one stopped line"

# A FIFO blocks inside open(), beyond the reach of between-file or per-line checks.
mkfifo "$T/dl/projects/beta/docs/stalled.md"
cat > "$T/stalled.py" <<'PY'
import os, subprocess, sys

env = dict(os.environ, REGATTA_CONFIG=sys.argv[2], CLAUDE_REPOS_JSON=sys.argv[3])
# The deadline also covers setup and the alpha walk: give a loaded runner room (the FIFO never returns).
run = subprocess.run([sys.argv[1], "--promote-tags", "--timeout", "3"],
                     env=env, capture_output=True, text=True, timeout=20)
lines = run.stdout.splitlines()
assert run.returncode == 1 and not run.stderr, run
assert any("ALPHA_HIT" in line for line in lines), lines
assert lines[-1].endswith("/beta/docs/stalled.md after 3s — partial result)"), lines
assert sum(line.startswith("(promote-tags stopped at ") for line in lines) == 1, lines
assert "secret" not in run.stdout and "SECRET_HIT" not in run.stdout, lines
print("ok")
PY
check "$(python3 "$T/stalled.py" "$W" "$T/dl/cfg" "$T/dl/repos.json")" ok \
  "  a stalled filesystem open: exits at the deadline with partial hits and one safe stop line"
rm -f "$T/dl/projects/beta/docs/stalled.md"

echo "week-digest-bound: progress paths and checkout probes obey the fence"
mkdir -p "$T/dl/projects/alpha/sealed/docs"
printf '<!-- promote: coding --> SEALED_HIT\n' > "$T/dl/projects/alpha/sealed/docs/s.md"
cat > "$T/progress_fence.py" <<'PY'
import contextlib, importlib.machinery, importlib.util, io, os, sys
import errno
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.dont_write_bytecode = True
os.environ["REGATTA_CONFIG"] = sys.argv[2]
os.environ["CLAUDE_REPOS_JSON"] = sys.argv[3]
spec = importlib.util.spec_from_loader("wd_progress", importlib.machinery.SourceFileLoader("wd_progress", sys.argv[1]))
wd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wd)

def run(fence, now, scope=None):
    out, err = io.StringIO(), io.StringIO()
    argv = [sys.argv[1], "--promote-tags", "--timeout", "1"]
    if scope:
        argv += ["--scope", scope]
    with mock.patch.object(wd, "registry_fences", return_value=(fence, None, False, False)), \
         mock.patch.object(wd.common, "scope_registry", return_value=({}, {"wanted": {"repos": ["alpha", "beta", "secret"]}})), \
         mock.patch.object(wd.time, "monotonic", side_effect=lambda: now[0]), \
         mock.patch.object(wd.threading, "Thread", side_effect=lambda target, **kw: SimpleNamespace(start=target)), \
         mock.patch.object(wd.sys, "argv", argv), \
         contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = wd.main()
    assert not err.getvalue(), err.getvalue()
    return rc, out.getvalue().splitlines()

# Expire at an outside top-level checkout, its os.walk row, or a nested directory.
# No quote has been reached, so even the projects root must stay out of the diagnostic.
for stage in ("top", "directory", "nested"):
    now, calls = [0.0], []
    def scoped_fence(path):
        path = Path(path)
        calls.append(path)
        if ((stage == "top" and path.name == "alpha") or
            (stage == "directory" and path.name == "alpha" and calls.count(path) == 2) or
            (stage == "nested" and path == wd.common.PROJECTS / "alpha" / "docs")):
            now[0] = 2.0
        return "quote" if "beta" in path.parts else "outside"
    rc, lines = run(scoped_fence, now, "wanted")
    assert (rc, lines) == (1, ["(promote-tags stopped at scan setup after 1s — partial result)"]), (stage, rc, lines)

# After a quote, an outside project cannot replace the last permitted location.
now = [0.0]
def after_quote(path):
    path = Path(path)
    if path.name == "beta":
        now[0] = 2.0
    return "quote" if "alpha" in path.parts else "outside"
rc, lines = run(after_quote, now, "wanted")
assert rc == 1 and "ALPHA_HIT" in "\n".join(lines), (rc, lines)
assert "/alpha/" in lines[-1] and "beta" not in "\n".join(lines), lines

# Permission errors from .git probes must never occur on fenced checkouts, at either depth.
real_path_is_file, real_isfile = Path.is_file, os.path.isfile
for hidden in (wd.common.PROJECTS / "secret", wd.common.PROJECTS / "alpha" / "sealed"):
    fenced = []
    def fence(path):
        if Path(path) == hidden or hidden in Path(path).parents:
            fenced.append(Path(path))
            return "fenced"
        return "quote"
    def path_is_file(path):
        if Path(path) == hidden / ".git":
            raise PermissionError(str(path))
        return real_path_is_file(path)
    def isfile(path):
        if Path(path) == hidden / ".git":
            raise PermissionError(str(path))
        return real_isfile(path)
    with mock.patch.object(Path, "is_file", path_is_file), \
         mock.patch.object(wd.os.path, "isfile", side_effect=isfile):
        rc, lines = run(fence, [0.0])
    assert rc == 0 and fenced == [hidden], (hidden, rc, fenced, lines)
    assert "(1 folder(s) of a confidential scope not read — its own pass reads them)" in lines, lines
    assert str(hidden) not in "\n".join(lines), lines

# Keep real Path.is_file(): Python 3.9 propagates EACCES from its stat call.
real_stat = Path.stat
blocked = wd.common.PROJECTS / "beta" / ".git"
def stat(path, *args, **kwargs):
    if Path(path) == blocked:
        raise PermissionError(errno.EACCES, "fixture denied", str(path))
    return real_stat(path, *args, **kwargs)
with mock.patch.object(Path, "stat", stat):
    rc, lines = run(lambda path: "quote", [0.0])
text = "\n".join(lines)
assert rc == 0 and "ALPHA_HIT" in text and "ZETA_TAG" in text, (rc, lines)
assert "promote-tags stopped" not in text, lines
print("ok")
PY
check "$(python3 "$T/progress_fence.py" "$W" "$T/dl/cfg" "$T/dl/repos.json")" ok \
  "  scoped progress and .git probes obey the fence; an inaccessible checkout does not abort the scan"

cat > "$T/setup_timeout.py" <<'PY'
import contextlib, importlib.machinery, importlib.util, io, os, subprocess, sys, threading
from types import SimpleNamespace
from unittest import mock

sys.dont_write_bytecode = True
os.environ["REGATTA_CONFIG"] = sys.argv[2]
os.environ["CLAUDE_REPOS_JSON"] = sys.argv[3]
spec = importlib.util.spec_from_loader("wd_setup", importlib.machinery.SourceFileLoader("wd_setup", sys.argv[1]))
wd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wd)

if sys.argv[-1] == "--stall":
    # A blocked fence initialization must not keep the CLI alive past the deadline.
    with mock.patch.object(wd.common, "gather_fence", side_effect=lambda *a, **kw: threading.Event().wait()), \
         mock.patch.object(wd.sys, "argv", [sys.argv[1], "--promote-tags", "--scope", "sec", "--timeout", "0.2"]):
        raise SystemExit(wd.main())

for operation in ("read_registry", "gather_fence"):
    now = [0.0]
    original = getattr(wd.common, operation)
    def delayed(*args, **kwargs):
        now[0] = 2.0
        return original(*args, **kwargs)
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(wd.common, operation, side_effect=delayed), \
         mock.patch.object(wd.time, "monotonic", side_effect=lambda: now[0]), \
         mock.patch.object(wd.threading, "Thread", side_effect=lambda target, **kw: SimpleNamespace(start=target)), \
         mock.patch.object(wd, "_promote_scan") as scan, \
         mock.patch.object(wd.sys, "argv", [sys.argv[1], "--promote-tags", "--scope", "sec", "--timeout", "1"]), \
         contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = wd.main()
    assert rc == 1 and not err.getvalue(), (operation, rc, err.getvalue())
    assert out.getvalue() == "(promote-tags stopped at scan setup after 1s — partial result)\n", out.getvalue()
    scan.assert_not_called()

child = subprocess.run([sys.executable, "-B", __file__] + sys.argv[1:] + ["--stall"],
                       capture_output=True, text=True, timeout=10)
assert child.returncode == 1 and not child.stderr, child
assert child.stdout == "(promote-tags stopped at scan setup after 0.2s — partial result)\n", child
print("ok")
PY
check "$(python3 "$T/setup_timeout.py" "$W" "$T/dl/cfg" "$T/dl/repos.json")" ok \
  "  registry and fence initialization share the deadline; stalled setup returns one safe marker and exit 1"

echo "week-digest-bound: owner's timezone in text digest, UTC kept in --json"
DAYS_TZ=$(python3 -c 'import datetime as d; print(max(7, (d.date.today() - d.date(2026, 12, 7)).days + 2))')
DAYS_SUM=$(python3 -c 'import datetime as d; print(max(7, (d.date.today() - d.date(2026, 7, 7)).days + 2))')
mkdir -p "$L/$(slug "$P/open")" "$(cfg_own helm)"
cat > "$L/$(slug "$P/open")/tz1.jsonl" <<'JSONL'
{"type": "user", "origin": {"kind": "human"}, "sessionId": "tz-pst-1", "timestamp": "2026-12-07T09:35:00.000Z", "message": {"content": "TZWINTER morning prompt"}}
JSONL
cat > "$L/$(slug "$P/open")/tz2.jsonl" <<'JSONL'
{"type": "user", "origin": {"kind": "human"}, "sessionId": "tz-eve-2", "timestamp": "2026-12-07T02:25:00.000Z", "message": {"content": "TZMIDNIGHT evening prompt"}}
JSONL
cat > "$L/$(slug "$P/open")/tz3.jsonl" <<'JSONL'
{"type": "user", "origin": {"kind": "human"}, "sessionId": "tz-pdt-3", "timestamp": "2026-07-07T09:35:00.000Z", "message": {"content": "TZSUMMER summer prompt"}}
JSONL
printf 'America/Los_Angeles\n' > "$(cfg_own helm/time-zone)"
la_day() { python3 -c 'import datetime as d, zoneinfo; print(d.datetime.now(zoneinfo.ZoneInfo("America/Los_Angeles")).date().isoformat())'; }
want_day=$(la_day)   # a day in a zone check.sh's midday does not reach: read on both sides of the tool
out=$(TZ=UTC "$W" --days "$DAYS_TZ"); rc=$?
case "$out" in *"($want_day)"*) ;; *) want_day=$(la_day);; esac
check "$rc $(echo "$out" | head -1 | grep -c "($want_day) · America/Los_Angeles$") $(echo "$out" | grep -c 'America/Los_Angeles')" "0 1 1" \
  "helm/time-zone America/Los_Angeles (over TZ=UTC): header date and zone named once in header"
check "$(echo "$out" | grep -c '^### 2026-12-07 01:35 · tz-pst-1$')" 1 \
  "  session at 09:35 UTC printed 01:35 under fixture zone America/Los_Angeles"
check "$(echo "$out" | grep -c '^### 2026-12-06 18:25 · tz-eve-2$')" 1 \
  "  session at 02:25 UTC printed 2026-12-06 18:25 (previous day in owner's zone)"
check "$(echo "$out" | grep -Ec '^### .* (09:35|02:25) · tz-')" 0 \
  "  no raw UTC session times printed in text digest"
out_sum=$(TZ=UTC "$W" --days "$DAYS_SUM")
check "$(echo "$out_sum" | grep -c '^### 2026-07-07 02:35 · tz-pdt-3$')" 1 \
  "  summer session at 09:35 UTC printed 02:35 (DST via ZoneInfo)"
out_json=$(TZ=UTC "$W" --days "$DAYS_TZ" --json)
check "$(echo "$out_json" | python3 -c '
import json, sys
d = json.load(sys.stdin)
s = {x["session"]: x for x in d["sessions"]}
print(s["tz-pst-1"]["start"], s["tz-pst-1"]["prompts"][0]["ts"], "America/Los_Angeles" in json.dumps(d))')" \
  "2026-12-07T09:35:00.000Z 2026-12-07T09:35:00.000Z False" \
  "  --json keeps UTC start and ts unchanged"
rm -f "$(cfg_own helm/time-zone)"
out_env=$(TZ=America/Los_Angeles "$W" --days "$DAYS_TZ")
check "$(echo "$out_env" | head -1 | grep -c ' · America/Los_Angeles$') $(echo "$out_env" | grep -c '^### 2026-12-07 01:35 · tz-pst-1$')" "1 1" \
  "no helm/time-zone: falls back to TZ"
out_utc=$(TZ=UTC "$W" --days "$DAYS_TZ")
check "$(echo "$out_utc" | head -1 | grep -c ' · UTC$') $(echo "$out_utc" | grep -c '^### 2026-12-07 09:35 · tz-pst-1$')" "1 1" \
  "no helm/time-zone and TZ=UTC: prints UTC and names UTC in header"
printf 'constructor\n' > "$(cfg_own helm/time-zone)"
out_bad=$(TZ=UTC "$W" --days "$DAYS_TZ"); rc=$?
check "$rc $(echo "$out_bad" | head -1 | grep -cF ' · host zone (UTC)') $(echo "$out_bad" | grep -c '^### 2026-12-07 09:35 · tz-pst-1$')" "0 1 1" \
  "invalid helm/time-zone: falls back to host zone cleanly without failing"
printf 'Etc/UTC\n' > "$(cfg_own helm/time-zone)"
out_etc=$(TZ=America/Los_Angeles "$W" --days "$DAYS_TZ")
check "$(echo "$out_etc" | head -1 | grep -c ' · UTC$') $(echo "$out_etc" | grep -c '^### 2026-12-07 09:35 · tz-pst-1$')" "1 1" \
  "helm/time-zone Etc/UTC: normalizes to UTC and formats in UTC"
rm -f "$(cfg_own helm/time-zone)" "$L/$(slug "$P/open")/tz1.jsonl" "$L/$(slug "$P/open")/tz2.jsonl" "$L/$(slug "$P/open")/tz3.jsonl"

echo "an older core (no transcript.machine_start): the read refuses in one line, --promote-tags still runs"
mkdir -p "$T/old/modules"; cp -R "$D/../regatta" "$T/old/modules/regatta"; cp -R "$D" "$T/old/modules/aurora"
printf 'TAIL_BYTES = 2_000_000\n' > "$T/old/modules/regatta/hooks/transcript.py"
out=$("$T/old/modules/aurora/bin/week-digest" --days 7 2>&1); check "$? $out" \
  "2 week-digest: the regatta core predates transcript.machine_start — update the regatta plugin" "  the week's read: exit 2, the one line"
"$T/old/modules/aurora/bin/week-digest" --promote-tags > /dev/null 2>&1; check $? 0 "  --promote-tags: exit 0"

[ "$fails" -eq 0 ] && echo "week-digest: all ok" || { echo "week-digest: $fails failed"; exit 1; }
